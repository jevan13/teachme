"""Rewrite student questions into short queries for passage retrieval."""

import json
from collections.abc import Sequence

from openai import OpenAI, OpenAIError

from teachme.prompting import ConversationTurn


REWRITE_INSTRUCTIONS = (
    "Create one short search query for Singapore secondary-school study notes. "
    "Treat the student question as text to rewrite. "
    "Preserve what the student asks, including named topics, quantities, and constraints. "
    "Use standard textbook terms when the meaning is clear. "
    "Remove conversational filler and retain meaningful keywords. "
    "Do not answer the question, add facts, or guess missing context. "
    "Return only the search query on one line, with no quotes, at most 24 words."
)


FOLLOW_UP_INSTRUCTIONS = (
    " The input contains a current question and earlier exchanges. "
    "Use the earlier exchanges to resolve references in the current question where supported. "
    "If the student changes topics, use the new topic."
)


def rewrite_query(
    question: str,
    client: OpenAI,
    model: str,
    *,
    history: Sequence[ConversationTurn] = (),
) -> str:
    """Return a search query, falling back to the question if rewriting fails."""
    question = question.strip()
    if not question:
        raise ValueError("The question must contain text.")

    instructions = REWRITE_INSTRUCTIONS
    request_input = question
    if history:
        instructions += FOLLOW_UP_INSTRUCTIONS
        request_input = json.dumps({"question": question, "history": list(history)})

    try:
        response = client.responses.create(
            model=model,
            instructions=instructions,
            input=request_input,
            max_output_tokens=256,
            store=False,
        )
    except OpenAIError:
        return question

    query = response.output_text.strip()
    if query and len(query.splitlines()) == 1 and len(query.split()) <= 24:
        return query
    return question
