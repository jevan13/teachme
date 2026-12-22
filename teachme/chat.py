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
from teachme.local_model import local_client, local_tutor_model
from teachme.prompting import ConversationTurn, build_retrieved_prompt
from teachme.query_rewriting import power_rule_query, resolve_follow_up, rewrite_query, standalone_comparison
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
    local: bool = False,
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
            standalone = standalone_comparison(question)
            recent_turns = [] if standalone else list(history)
            answer_question = question
            search_query = power_rule_query(question)
            if not search_query and recent_turns:
                resolved = resolve_follow_up(question, client, model, history=recent_turns, local=local)
                answer_question, search_query = resolved.resolved_question, resolved.search_query
            elif not search_query and rewrite and not standalone:
                search_query = rewrite_query(question, client, model, local=local)
            prompt = build_retrieved_prompt(
                retriever, answer_question, top_k, search_query,
                history=recent_turns if answer_question == question else (),
            )
            answer = generate_answer(prompt, client, model, local=local)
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
    parser.add_argument("--model", help="Override the configured tutor model ID")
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
        local_model = local_tutor_model()
        model = args.model or local_model or DEFAULT_MODEL
        with (local_client() if local_model else create_client()) as client:
            chat(retriever, client, model, args.top_k, rewrite=args.rewrite, local=bool(local_model))
    except (EOFError, KeyboardInterrupt):
        print()
    except OpenAIError as error:
        parser.exit(1, f"{openai_error_message(error)}\n")
    except (OSError, ValueError, RuntimeError, TypeError, KeyError) as error:
        parser.exit(1, f"Could not start TeachMe: {error}\n")


if __name__ == "__main__":
    main()
