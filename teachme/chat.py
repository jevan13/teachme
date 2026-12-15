"""Ask multiple questions using a saved TeachMe index."""

import argparse
import sys
from collections import deque

from openai import OpenAI, OpenAIError

from teachme.answer import (
    DEFAULT_MODEL,
    create_client,
    generate_answer,
    openai_error_message,
)
from teachme.prompting import ConversationTurn, build_retrieved_prompt
from teachme.query_rewriting import rewrite_query
from teachme.vector_search import DEFAULT_TOP_K
from teachme.vector_store import PassageRetriever, add_retrieval_source, open_retriever


HISTORY_TURNS = 5


def chat(
    retriever: PassageRetriever,
    client: OpenAI,
    model: str,
    top_k: int,
    *,
    rewrite: bool = False,
) -> None:
    """Answer questions using the most recent exchanges in this session."""
    history: deque[ConversationTurn] = deque(maxlen=HISTORY_TURNS)
    print("TeachMe ready. Type /clear to reset history or /exit to quit.")
    while True:
        question = input("You: ").strip()
        command = question.casefold()
        if command == "/exit":
            return
        if command == "/clear":
            history.clear()
            print("Conversation history cleared.\n")
            continue
        if not question:
            continue

        try:
            recent_turns = list(history)
            search_query = (
                rewrite_query(question, client, model, history=recent_turns)
                if rewrite or recent_turns
                else None
            )
            prompt = build_retrieved_prompt(
                retriever, question, top_k, search_query, history=recent_turns
            )
            answer = generate_answer(prompt, client, model)
        except OpenAIError as error:
            print(openai_error_message(error), file=sys.stderr)
        except (ValueError, RuntimeError) as error:
            print(f"Could not generate an answer: {error}", file=sys.stderr)
        else:
            history.append({"question": question, "answer": answer})
            print(f"TeachMe: {answer}\n")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    add_retrieval_source(parser)
    parser.add_argument(
        "--top-k", type=int, default=DEFAULT_TOP_K, help="Maximum number of passages"
    )
    parser.add_argument("--model", default=DEFAULT_MODEL, help="OpenAI model ID")
    parser.add_argument(
        "--rewrite", action="store_true", help="Also rewrite the first question after starting or clearing a chat"
    )
    args = parser.parse_args()

    if args.top_k < 1:
        parser.error("--top-k must be at least 1.")

    try:
        retriever = open_retriever(
            args.directory,
            args.collection,
            args.chapter,
            source=args.source,
            page=args.page,
            mode=args.mode,
            rerank=args.rerank,
        )
        with create_client() as client:
            chat(retriever, client, args.model, args.top_k, rewrite=args.rewrite)
    except (EOFError, KeyboardInterrupt):
        print()
    except OpenAIError as error:
        parser.exit(1, f"{openai_error_message(error)}\n")
    except (OSError, ValueError, RuntimeError, TypeError, KeyError) as error:
        parser.exit(1, f"Could not start TeachMe: {error}\n")


if __name__ == "__main__":
    main()
