"""Answer a question using a saved TeachMe index and OpenAI."""

import argparse
import json
from collections.abc import Sequence
from unicodedata import normalize

from dotenv import load_dotenv
from openai import APIConnectionError, APIStatusError, OpenAI, OpenAIError
from pydantic import BaseModel, ValidationInfo, field_validator

from teachme.observability import observation, openai_usage
from teachme.prompting import AnswerPrompt, PromptPassage, retrieve_prompt
from teachme.query_rewriting import rewrite_query
from teachme.question_trace import record_citations
from teachme.vector_search import DEFAULT_TOP_K
from teachme.vector_store import add_retrieval_source

DEFAULT_MODEL = "gpt-6-luna"
INSUFFICIENT_EVIDENCE = (
    "I couldn't find an answer in the study notes. Try rephrasing your question "
    "or checking the subject and chapter filters."
)


class SupportingExcerpt(BaseModel):
    passage_id: int
    quote: str


class GroundedAnswer(BaseModel):
    supported: bool
    answer: str
    evidence: list[SupportingExcerpt]


class AnswerResult(BaseModel):
    supported: bool
    answer: str
    citations: list[str]

    @field_validator("answer")
    @classmethod
    def display_unsupported_answer(cls, answer: str, info: ValidationInfo) -> str:
        # Apply the current wording to restored conversations as well as new answers.
        return answer if info.data.get("supported") is not False else INSUFFICIENT_EVIDENCE


def abstained_answer() -> AnswerResult:
    return AnswerResult(supported=False, answer=INSUFFICIENT_EVIDENCE, citations=[])


def create_client() -> OpenAI:
    """Load local configuration and create the API client."""
    load_dotenv()
    return OpenAI()


def openai_error_message(error: OpenAIError) -> str:
    """Describe API failures without printing request or credential details."""
    if isinstance(error, APIStatusError):
        return f"OpenAI rejected the request (HTTP {error.status_code})."
    if isinstance(error, APIConnectionError):
        return "Could not connect to OpenAI."
    return "OpenAI could not complete the operation. Check OPENAI_API_KEY in .env."


def generate_answer_result(
    prompt: AnswerPrompt, client: OpenAI, model: str = DEFAULT_MODEL
) -> AnswerResult:
    """Display an answer only when it cites verifiable excerpts from the prompt."""
    passages = json.loads(prompt["input"])["passages"]
    if not passages:
        return abstained_answer()

    with observation("openai-answer", "generation", model=model):
        response = client.responses.parse(
            model=model, store=False, text_format=GroundedAnswer, **prompt
        )
        openai_usage(response)
    result = response.output_parsed
    if result is None or not result.supported or not result.evidence:
        return abstained_answer()

    answer = result.answer.strip()
    if not answer:
        return abstained_answer()

    citations = verify_citations(passages, result.evidence)
    if not citations:
        return abstained_answer()
    return AnswerResult(supported=True, answer=answer, citations=citations)


def normalized_excerpt(text: str) -> str:
    return " ".join(normalize("NFC", text).split())


def verify_citations(
    passages: Sequence[PromptPassage], evidence: Sequence[SupportingExcerpt]
) -> list[str]:
    """Return citations only when every supplied quote appears in its named passage."""
    citations: dict[str, None] = {}
    verified = []
    for excerpt in evidence:
        if not 1 <= excerpt.passage_id <= len(passages):
            return []
        passage = passages[excerpt.passage_id - 1]
        quote = normalized_excerpt(excerpt.quote)
        if not quote or quote not in normalized_excerpt(passage["text"]):
            return []
        citations[passage["citation"]] = None
        verified.append({"citation": passage["citation"], "quote": excerpt.quote, "text": passage["text"]})
    record_citations(verified)
    return list(citations)


def generate_answer(
    prompt: AnswerPrompt, client: OpenAI, model: str = DEFAULT_MODEL
) -> str:
    """Format the shared answer result for the terminal."""
    result = generate_answer_result(prompt, client, model)
    if result.citations:
        return f"{result.answer}\n\nSources: {' '.join(result.citations)}"
    return result.answer


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    add_retrieval_source(parser)
    parser.add_argument("question", help="Student question")
    parser.add_argument(
        "--top-k", type=int, default=DEFAULT_TOP_K, help="Maximum number of passages"
    )
    parser.add_argument("--model", default=DEFAULT_MODEL, help="OpenAI model ID")
    parser.add_argument(
        "--rewrite", action="store_true", help="Rewrite the question for retrieval"
    )
    args = parser.parse_args()

    try:
        with create_client() as client:
            search_query = (
                rewrite_query(args.question, client, args.model) if args.rewrite else None
            )
            prompt = retrieve_prompt(
                args.directory,
                args.question,
                args.top_k,
                collection=args.collection,
                chapter=args.chapter,
                source=args.source,
                page=args.page,
                mode=args.mode,
                rerank=args.rerank,
                search_query=search_query,
            )
            answer = generate_answer(prompt, client, args.model)
    except OpenAIError as error:
        parser.exit(1, f"{openai_error_message(error)}\n")
    except (OSError, ValueError, RuntimeError, TypeError, KeyError) as error:
        parser.exit(1, f"Could not generate an answer: {error}\n")

    print(answer)


if __name__ == "__main__":
    main()
