"""Opt-in compatibility checks across real stdio, PostgreSQL and the web API."""

import asyncio
import os
from unittest import IsolatedAsyncioTestCase, TestCase, skipUnless
from unittest.mock import patch
from uuid import UUID

from fastapi.testclient import TestClient
from mcp import Client

from teachme.api import app
from teachme.mcp_client import MCPRetriever, local_server_parameters
from teachme.postgres_store import PostgresRetriever, database

POSTGRES_ENABLED = os.getenv("TEACHME_TEST_POSTGRES") == "1"


@skipUnless(POSTGRES_ENABLED, "Set TEACHME_TEST_POSTGRES=1 for PostgreSQL integration.")
class MCPStdioTests(IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.exams: list[UUID] = []
        self.quizzes: list[UUID] = []
        self.addCleanup(self.remove_test_records)

    def remove_test_records(self) -> None:
        if self.exams or self.quizzes:
            with database() as connection:
                connection.execute("DELETE FROM teachme_exams WHERE id = ANY(%s)", (self.exams,))
                connection.execute("DELETE FROM teachme_quizzes WHERE id = ANY(%s)", (self.quizzes,))

    async def call(self, client: Client, name: str, arguments: dict) -> dict:
        result = await client.call_tool(name, arguments)
        self.assertFalse(result.is_error, result.content)
        return result.structured_content

    async def test_all_seven_tools_work_over_stdio(self) -> None:
        async with Client(local_server_parameters(), read_timeout_seconds=90) as client:
            discovered = await client.list_tools()
            self.assertEqual(len(discovered.tools), 7)

            subjects = await self.call(client, "list_subjects", {})
            expected = {"a-math", "e-math", "physics", "chemistry", "biology"}
            self.assertTrue({f"sec-2027-{subject}" for subject in expected}.issubset(
                row["collection"] for row in subjects["subjects"]
            ))
            physics = {"collection": "sec-2027-physics"}
            chapters = await self.call(client, "list_chapters", physics)
            self.assertIn({"code": "02", "title": "Kinematics"}, chapters["chapters"])
            wrong_chapter = await client.call_tool("list_chapters", {"collection": "unknown-test-subject"})
            self.assertTrue(wrong_chapter.is_error)

            scope = {**physics, "chapter": "02", "top_k": 2, "mode": "keyword"}
            search = await self.call(client, "search_materials", {**scope, "query": "displacement"})
            direct_hits = await asyncio.to_thread(
                lambda: PostgresRetriever(physics["collection"], "02", mode="keyword").search("displacement", 2),
            )
            expected_hits = [
                {key: hit[key] for key in ("source", "page", "text", "score")} for hit in direct_hits
            ]
            self.assertTrue(expected_hits)
            self.assertEqual(search["passages"], expected_hits)
            empty = await self.call(client, "search_materials", {**scope, "query": "zzq-none-012378"})
            self.assertEqual(empty["passages"], [])
            hybrid = await self.call(client, "search_materials", {
                **scope, "query": "What does acceleration measure?", "mode": "hybrid",
            })
            self.assertTrue(hybrid["passages"])

            format_data = await self.call(client, "get_exam_format", {"subject": "physics", "paper": 1})
            self.assertEqual((format_data["max_marks"], len(format_data["questions"])), (40, 40))
            quiz = await self.call(client, "generate_practice_quiz", {
                **physics, "chapter": "02", "topic": "Average velocity using displacement and time",
            })
            self.quizzes.append(UUID(quiz["quiz_id"]))
            self.assertEqual(quiz["max_marks"], 2)
            self.assertNotIn("model_answer", quiz)

            for subject, paper_number in (("physics", 1), ("e-math", 2)):
                with self.subTest(subject=subject):
                    await self.generate_and_mark(client, subject, paper_number)

    async def test_legacy_stdio_client_can_discover_tools_and_read_an_exam_format(self) -> None:
        async with Client(local_server_parameters(), mode="legacy", read_timeout_seconds=90) as client:
            tools = (await client.list_tools()).tools
            self.assertEqual({tool.name for tool in tools}, {
                "search_materials", "list_subjects", "list_chapters", "get_exam_format",
                "generate_practice_quiz", "generate_exam", "mark_exam",
            })
            paper = await self.call(client, "get_exam_format", {"subject": "physics", "paper": 2})
        self.assertEqual(paper["max_marks"], 80)

    async def generate_and_mark(self, client: Client, subject: str, paper_number: int) -> None:
        paper = await self.call(client, "generate_exam", {"subject": subject, "paper": paper_number})
        exam_id = UUID(paper["exam_id"])
        self.exams.append(exam_id)
        self.assertNotIn("key", paper)
        self.assertNotIn("correct_option", paper["questions"][0])
        with database() as connection:
            first = connection.execute(
                "SELECT exam #> '{key,1}' FROM teachme_exams WHERE id = %s", (exam_id,),
            ).fetchone()[0]

        if paper_number == 1:
            answer = first["draft"]["correct_option"]
            wrong = "B" if answer == "A" else "A"
            expected = 1
        else:
            part = first["parts"][0]
            answer = {"a": part["accepted"][0]}
            wrong = {"a": "unrelated answer"}
            expected = part["marks"]
        submission = {"exam_id": str(exam_id), "answers": {"1": answer}}
        marked = await self.call(client, "mark_exam", submission)
        self.assertEqual((marked["marks"], marked["max_marks"]), (expected, paper["max_marks"]))
        self.assertEqual(await self.call(client, "mark_exam", submission), marked)
        conflict = await client.call_tool("mark_exam", {**submission, "answers": {"1": wrong}})
        self.assertTrue(conflict.is_error)


@skipUnless(POSTGRES_ENABLED, "Set TEACHME_TEST_POSTGRES=1 for PostgreSQL integration.")
class MCPWebTests(TestCase):
    def test_tutor_uses_the_stdio_search_tool_when_enabled(self) -> None:
        with (
            patch.dict(os.environ, {"TEACHME_MCP_RETRIEVAL": "1"}),
            patch("teachme.mcp_client.direct_retriever", side_effect=AssertionError("Unexpected local fallback")),
            patch.object(MCPRetriever, "call_search", autospec=True, side_effect=MCPRetriever.call_search) as search,
            TestClient(app) as client,
        ):
            result = client.post("/ask", json={
                "question": "What is the formula for average velocity?",
                "collection": "sec-2027-physics", "chapter": "02",
            })
            catalogue = client.get("/documents")
            formats = client.get("/exams/formats")
        self.assertEqual(catalogue.status_code, 200, catalogue.text)
        physics = next(item for item in catalogue.json() if item["id"] == "sec-2027-physics")
        self.assertEqual(physics["chapter_titles"]["02"], "Kinematics")
        self.assertEqual(formats.status_code, 200, formats.text)
        self.assertEqual(formats.json()["physics"]["2"], {
            "format": "Answer 10 of 11 written questions", "duration_minutes": 105, "marks": 80,
        })
        self.assertEqual(result.status_code, 200, result.text)
        self.assertEqual(result.json()["answer"], "Velocity is displacement divided by elapsed time.")
        self.assertTrue(result.json()["citations"])
        search.assert_called_once()
