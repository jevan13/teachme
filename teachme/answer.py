"""Answer a question using a saved TeachMe index and OpenAI."""

import argparse
from pathlib import Path

from dotenv import load_dotenv
from openai import APIConnectionError, APIStatusError, OpenAI, OpenAIError

from teachme.prompting import AnswerPrompt, retrieve_prompt
from teachme.vector_search import DEFAULT_TOP_K

DEFAULT_MODEL = "gpt-6-luna"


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


def generate_answer(
    prompt: AnswerPrompt, client: OpenAI, model: str = DEFAULT_MODEL
) -> str:
    """Send the grounded prompt to OpenAI and return its answer text."""
    response = client.responses.create(model=model, store=False, **prompt)
    answer = response.output_text.strip()
    if not answer:
        raise ValueError("OpenAI returned no answer text.")
    return answer


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "directory", type=Path, help="Directory containing the saved index"
    )
    parser.add_argument("question", help="Student question")
    parser.add_argument(
        "--top-k", type=int, default=DEFAULT_TOP_K, help="Maximum number of passages"
    )
    parser.add_argument("--model", default=DEFAULT_MODEL, help="OpenAI model ID")
    args = parser.parse_args()

    try:
        with create_client() as client:
            prompt = retrieve_prompt(args.directory, args.question, args.top_k)
            answer = generate_answer(prompt, client, args.model)
    except OpenAIError as error:
        parser.exit(1, f"{openai_error_message(error)}\n")
    except (OSError, ValueError, RuntimeError, TypeError, KeyError) as error:
        parser.exit(1, f"Could not generate an answer: {error}\n")

    print(answer)


if __name__ == "__main__":
    main()
