"""Ask multiple questions using a saved TeachMe index."""

import argparse
import sys
from pathlib import Path

from openai import OpenAI, OpenAIError

from teachme.answer import (
    DEFAULT_MODEL,
    create_client,
    generate_answer,
    openai_error_message,
)
from teachme.prompting import build_prompt
from teachme.vector_search import DEFAULT_TOP_K
from teachme.vector_store import Retriever


def chat(retriever: Retriever, client: OpenAI, model: str, top_k: int) -> None:
    """Read questions and reuse the index, embedding model, and client."""
    print("TeachMe ready. Type /exit to quit.")
    while True:
        question = input("You: ").strip()
        if question.lower() == "/exit":
            return
        if not question:
            continue

        try:
            prompt = build_prompt(question, retriever.search(question, top_k))
            answer = generate_answer(prompt, client, model)
        except OpenAIError as error:
            print(openai_error_message(error), file=sys.stderr)
        except (ValueError, RuntimeError) as error:
            print(f"Could not generate an answer: {error}", file=sys.stderr)
        else:
            print(f"TeachMe: {answer}\n")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "directory", type=Path, help="Directory containing the saved index"
    )
    parser.add_argument(
        "--top-k", type=int, default=DEFAULT_TOP_K, help="Maximum number of passages"
    )
    parser.add_argument("--model", default=DEFAULT_MODEL, help="OpenAI model ID")
    args = parser.parse_args()

    if args.top_k < 1:
        parser.error("--top-k must be at least 1.")

    try:
        retriever = Retriever(args.directory)
        with create_client() as client:
            chat(retriever, client, args.model, args.top_k)
    except (EOFError, KeyboardInterrupt):
        print()
    except OpenAIError as error:
        parser.exit(1, f"{openai_error_message(error)}\n")
    except (OSError, ValueError, RuntimeError, TypeError, KeyError) as error:
        parser.exit(1, f"Could not start TeachMe: {error}\n")


if __name__ == "__main__":
    main()
