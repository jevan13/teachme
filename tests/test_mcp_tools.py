"""Test the real MCP tool interfaces, validation and workflow handoffs."""

import asyncio
from unittest import IsolatedAsyncioTestCase
from unittest.mock import Mock, patch
from uuid import uuid4

from mcp import Client

from teachme.mcp_client import MCPConnection, MCPRetriever
from teachme.mcp_server import server
from teachme.study_models import QuizDraft, QuizVerification, SearchScope

TOOL_NAMES = {
    "search_materials", "list_subjects", "list_chapters", "get_exam_format",
    "generate_practice_quiz", "generate_exam", "mark_exam",
}
HIT = {
    "source": "catalysts.pdf", "page": 3,
    "text": "A catalyst provides an alternative pathway with lower activation energy.", "score": 1.0,
}


class MCPToolTests(IsolatedAsyncioTestCase):
    async def test_tools_are_discoverable_with_structured_schemas_and_annotations(self) -> None:
        async with Client(server) as client:
            result = await client.list_tools()
        tools = {tool.name: tool for tool in result.tools}
        self.assertEqual(set(tools), TOOL_NAMES)
        for tool in tools.values():
            self.assertTrue(tool.description)
            self.assertEqual(tool.output_schema["type"], "object")
        self.assertEqual(tools["search_materials"].input_schema["properties"]["top_k"]["maximum"], 20)
        self.assertTrue(tools["list_chapters"].annotations.read_only_hint)
        self.assertFalse(tools["generate_exam"].annotations.idempotent_hint)
        self.assertTrue(tools["mark_exam"].annotations.idempotent_hint)

    async def test_search_passes_all_filters_and_keeps_citation_metadata(self) -> None:
        with patch("teachme.mcp_server.PostgresRetriever") as retriever:
            retriever.return_value.search.return_value = [HIT]
            async with Client(server) as client:
                result = await client.call_tool("search_materials", {
                    "query": "How does it work?", "collection": "sec-2027-chemistry", "chapter": "10",
                    "mode": "hybrid", "rerank": True, "top_k": 2, "search_query": "catalysts activation energy",
                })
                invalid = await client.call_tool("search_materials", {"query": "catalysts", "top_k": 21})
        self.assertFalse(result.is_error)
        self.assertEqual(result.structured_content, {"passages": [HIT]})
        self.assertTrue(invalid.is_error)
        retriever.assert_called_once_with("sec-2027-chemistry", "10", mode="hybrid", rerank=True)
        retriever.return_value.search.assert_called_once_with(
            "How does it work?", 2, search_query="catalysts activation energy",
        )

    async def test_exam_format_keeps_marks_and_section_b_choice(self) -> None:
        async with Client(server) as client:
            result = await client.call_tool("get_exam_format", {"subject": "physics", "paper": 2})
            invalid = await client.call_tool("get_exam_format", {"subject": "physics", "paper": 3})
        self.assertFalse(result.is_error)
        format_data = result.structured_content
        self.assertEqual((format_data["duration_minutes"], format_data["max_marks"]), (105, 80))
        self.assertEqual([slot["number"] for slot in format_data["questions"] if slot["optional"]], [10, 11])
        self.assertTrue(invalid.is_error)

    async def test_ai_quiz_runs_examiner_and_verifier_and_hides_the_key(self) -> None:
        draft = QuizDraft(
            question="How does a catalyst change the activation energy?",
            model_answer="A catalyst lowers the activation energy.",
            criteria=[{"description": "States activation energy is lowered.", "marks": 1}],
            evidence=[{"passage_id": 1, "quote": "lower activation energy"}],
        )
        approved = QuizVerification(approved=True, reason="The question and rubric are supported.")
        quiz_id = uuid4()
        with (
            patch("teachme.study_workflow.retriever_for", return_value=Mock(search=Mock(return_value=[HIT]))),
            patch("teachme.study_workflow.model_step", side_effect=[draft, approved]) as model,
            patch("teachme.study_workflow.save_quiz", return_value=quiz_id) as save,
        ):
            async with Client(server) as client:
                result = await client.call_tool("generate_practice_quiz", {
                    "topic": "catalysts", "collection": "sec-2027-chemistry", "chapter": "10",
                })
        self.assertFalse(result.is_error)
        self.assertEqual(result.structured_content, {
            "quiz_id": str(quiz_id), "question": draft.question, "max_marks": 1,
        })
        self.assertEqual([entry.args[0] for entry in model.call_args_list], [QuizDraft, QuizVerification])
        self.assertEqual(save.call_args.args[0].citations, ["[catalysts.pdf, p. 3]"])

    async def test_tutor_falls_back_to_direct_retrieval_on_transport_failure(self) -> None:
        retriever = MCPRetriever(MCPConnection(Mock(), asyncio.get_running_loop()), SearchScope(mode="keyword"))
        with (
            patch.object(MCPRetriever, "call_search", side_effect=RuntimeError("Connection closed")),
            patch("teachme.mcp_client.direct_retriever", return_value=Mock(search=Mock(return_value=[HIT]))) as direct,
            self.assertLogs("teachme.mcp_client", level="WARNING"),
        ):
            result = await asyncio.to_thread(retriever.search, "catalysts", 1)
        self.assertEqual(result, [HIT])
        direct.return_value.search.assert_called_once_with("catalysts", 1, search_query=None)
