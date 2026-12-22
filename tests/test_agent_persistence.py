"""Opt-in agent integration tests against FastAPI and local PostgreSQL."""

import os
from unittest import TestCase, skipUnless
from unittest.mock import MagicMock, Mock, patch
from uuid import UUID, uuid4, uuid5

from fastapi.testclient import TestClient

from teachme.answer import AnswerResult
from teachme.query_rewriting import ContextualQuery
from teachme.api import app
from teachme.checkpointing import checkpoint_saver
from teachme.postgres_store import database
from teachme.quiz_store import save_quiz
from teachme.study_workflow import velocity_formula_passages


@skipUnless(os.getenv("TEACHME_TEST_POSTGRES") == "1", "Set TEACHME_TEST_POSTGRES=1 for PostgreSQL integration.")
class AgentPersistenceTests(TestCase):
    def setUp(self) -> None:
        self.chats: list[UUID] = []
        self.runs: list[UUID] = []
        self.addCleanup(self.remove_test_records)
        self.client = self.enterContext(TestClient(app))
        self.model = self.enterContext(patch(
            "teachme.study_workflow.create_client", side_effect=AssertionError("Unexpected OpenAI call"),
        ))
        self.enterContext(patch(
            "teachme.question_workflow.create_client", side_effect=AssertionError("Unexpected OpenAI call"),
        ))

    def remove_test_records(self) -> None:
        if self.runs:
            with checkpoint_saver() as saver:
                for run_id in self.runs:
                    saver.delete_thread(str(run_id))
                    saver.delete_thread(f"{run_id}:question")
        if self.chats or self.runs:
            with database() as connection:
                connection.execute("DELETE FROM teachme_conversations WHERE id = ANY(%s)", (self.chats,))
                connection.execute("DELETE FROM teachme_quizzes WHERE id = ANY(%s)", (self.runs,))

    def check(self, response, expected: int = 200) -> dict:
        self.assertEqual(response.status_code, expected, response.text)
        return response.json()

    def new_chat(self) -> UUID:
        result = self.check(self.client.post("/conversations"), 201)
        chat = UUID(result["id"])
        self.chats.append(chat)
        return chat

    def message(self, chat: UUID, question: str) -> dict:
        turn = uuid4()
        self.runs.append(uuid5(chat, str(turn)))
        return {"id": str(turn), "question": question, "collection": "sec-2027-physics", "chapter": "02"}

    def send(self, chat: UUID, message: dict, *, client: TestClient | None = None, expected: int = 200) -> dict:
        active_client = client or self.client
        return self.check(active_client.post(f"/conversations/{chat}/turns", json=message), expected)

    def test_persisted_quiz_topic_hint_and_mark_cross_real_api_requests(self) -> None:
        chat = self.new_chat()
        clarification = self.send(chat, self.message(chat, "Start a quiz"))
        self.assertEqual(clarification["result"]["reason"], "quiz_topic")

        with TestClient(app) as resumed_client:
            result = self.send(
                chat, self.message(chat, "Average velocity using displacement and time"), client=resumed_client,
            )["result"]
            self.assertEqual(result["max_marks"], 2)
            self.assertNotIn("model_answer", result)
            hint = self.send(chat, self.message(chat, "Give me a hint"), client=resumed_client)["result"]
            self.assertIn("displacement divided by elapsed time", hint["answer"])
            self.assertNotIn("5 m/s", hint["answer"])
            self.assertTrue(hint["citations"])

            submission = {"action": "submit_answer", "quiz_id": result["quiz_id"], "submission": "5 m/s east"}
            grade = self.check(resumed_client.post("/study", json=submission))
            self.assertEqual((grade["marks"], grade["max_marks"]), (2, 2))
            self.assertEqual(self.check(resumed_client.post("/study", json=submission)), grade)
            different_submission = {**submission, "submission": "4 m/s east"}
            self.check(resumed_client.post("/study", json=different_submission), 409)

        transcript = self.check(self.client.get(f"/conversations/{chat}"))
        self.assertEqual(len(transcript["turns"]), 3)
        self.assertEqual(transcript["turns"][1]["result"]["quiz_id"], result["quiz_id"])
        self.assertEqual(self.check(self.client.get(f"/conversations/{self.new_chat()}"))["turns"], [])
        self.model.assert_not_called()

    def test_checkpoint_recovers_a_saved_quiz_after_interruption_without_duplication(self) -> None:
        chat = self.new_chat()
        message = self.message(chat, "Quiz me on average velocity")
        run_id = self.runs[-1]

        def save_then_interrupt(quiz, *, quiz_id=None):
            save_quiz(quiz, quiz_id=quiz_id)
            raise RuntimeError("Test interruption after quiz commit")

        with patch("teachme.study_workflow.velocity_formula_passages", wraps=velocity_formula_passages) as passages:
            with (
                patch("teachme.study_workflow.save_quiz", side_effect=save_then_interrupt) as save,
                self.assertLogs("teachme.api", level="WARNING") as interruption,
            ):
                self.send(chat, message, expected=503)
            self.assertIn("Test interruption after quiz commit", interruption.output[0])
            pending = self.check(self.client.get(f"/conversations/{chat}"))
            self.assertEqual(pending["pending"]["id"], message["id"])
            self.assertEqual(pending["turns"], [])
            with TestClient(app) as resumed_client:
                completed = self.send(chat, message, client=resumed_client)
                self.assertEqual(self.send(chat, message, client=resumed_client), completed)
        self.assertEqual(completed["result"]["quiz_id"], str(run_id))
        passages.assert_called_once()
        save.assert_called_once()
        transcript = self.check(self.client.get(f"/conversations/{chat}"))
        self.assertEqual(transcript["turns"], [completed])
        self.assertIsNone(transcript["pending"])
        with database() as connection:
            self.assertEqual(connection.execute(
                "SELECT count(*) FROM teachme_quizzes WHERE id = %s", (run_id,),
            ).fetchone()[0], 1)

    def test_nested_tutor_resume_reuses_rewrite_and_retrieval_with_saved_history(self) -> None:
        chat = self.new_chat()
        first = self.send(chat, self.message(
            chat, "What is the formula for velocity in terms of displacement and time?",
        ))["result"]
        follow_up = self.message(chat, "What if it takes four seconds?")
        retrieve = Mock(return_value=[{
            "source": "kinematics-test.pdf", "page": 1,
            "text": "Average velocity is displacement divided by elapsed time.", "score": 1.0,
        }])
        answer = AnswerResult(
            supported=True, answer="Divide the displacement by four.", citations=["[kinematics-test.pdf, p. 1]"],
        )
        with (
            patch("teachme.study_workflow.retriever_for", return_value=Mock(search=retrieve)),
            patch("teachme.question_workflow.create_client", return_value=MagicMock()),
            patch("teachme.question_workflow.resolve_follow_up", return_value=ContextualQuery(
                resolved_question="How do I calculate average velocity if the elapsed time is four seconds?",
                search_query="average velocity displacement time",
            )) as rewrite,
            patch("teachme.question_workflow.generate_answer_result",
                  side_effect=[RuntimeError("Test interruption after retrieval"), answer]) as generate,
        ):
            with self.assertLogs("teachme.api", level="WARNING") as interruption:
                self.send(chat, follow_up, expected=503)
            self.assertIn("Test interruption after retrieval", interruption.output[0])
            with TestClient(app) as resumed_client:
                result = self.send(chat, follow_up, client=resumed_client)["result"]
        self.assertEqual(result, answer.model_dump())
        self.assertEqual(generate.call_count, 2)
        self.assertEqual(rewrite.call_count, 1)
        self.assertEqual(rewrite.call_args.kwargs["history"][-1]["answer"], first["answer"])
        retrieve.assert_called_once()
