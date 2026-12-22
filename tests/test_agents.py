"""Verify each study agent and the real LangGraph handoffs with controlled model replies."""

import json
from contextlib import nullcontext
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch
from uuid import uuid4

from teachme.answer import AnswerResult, GroundedAnswer, abstained_answer
from teachme.query_rewriting import ContextualQuery
from teachme.exam_models import ExamDefaults
from teachme.prompting import format_passages
from teachme.study_models import (
    AutoStudyRequest,
    ExamRequest,
    MarkDraft,
    MarkRequest,
    QuizDraft,
    QuizVerification,
    RouteDecision,
    StoredQuiz,
    TutorRequest,
    VerificationDecision,
)
from teachme.study_workflow import (
    StudyVerificationError,
    classify_request,
    examiner,
    marker,
    run_study,
    supervise,
    tutor,
    verify_marks,
    verify_quiz,
)

TEXT = "A catalyst increases reaction rate by providing a pathway with lower activation energy."
SOURCE = "[catalysts.pdf, p. 3]"
HIT = {"source": "catalysts.pdf", "page": 3, "text": TEXT, "score": 1.0}
QUESTION = "How does a catalyst affect reaction rate and activation energy?"
SUBMISSION = "It increases the reaction rate."
GROUNDED = GroundedAnswer(
    supported=True, answer="It lowers the activation energy.",
    evidence=[{"passage_id": 1, "quote": "lower activation energy"}],
)


def quiz_draft(quote: str = "lower activation energy") -> QuizDraft:
    return QuizDraft(
        question=QUESTION,
        model_answer="A catalyst increases the reaction rate by providing a pathway with lower activation energy.",
        criteria=[
            {"description": "States that the reaction rate increases.", "marks": 1},
            {"description": "Identifies lower activation energy.", "marks": 1},
        ],
        evidence=[{"passage_id": 1, "quote": quote}],
    )


def proposed_marks() -> MarkDraft:
    return MarkDraft(awards=[
        {
            "criterion_number": 1, "marks": 1,
            "feedback": "Correctly identifies the effect on reaction rate.", "submission_quote": SUBMISSION,
        },
        {
            "criterion_number": 2, "marks": 0,
            "feedback": "Include the lower activation energy.", "submission_quote": "",
        },
    ])


class IndividualAgentTests(TestCase):
    def test_supervisor_dispatches_each_action(self) -> None:
        requests = [
            AutoStudyRequest(action="auto", question="Quiz me on catalysts"),
            TutorRequest(action="ask", question="What does a catalyst do?"),
            ExamRequest(action="start_quiz", topic="catalysts"),
            MarkRequest(action="submit_answer", quiz_id=uuid4(), submission=SUBMISSION),
        ]
        for request in requests:
            with self.subTest(action=request.action):
                self.assertEqual(supervise({"request": request}), request.action)

    def test_supervisor_routes_a_follow_up_using_history(self) -> None:
        question = "What does a catalyst do?"
        request = AutoStudyRequest(
            action="auto", question="Test me on what we just covered",
            collection="sec-2027-chemistry", chapter="10",
            history=[{"question": question, "answer": TEXT}],
        )
        with patch("teachme.study_workflow.model_step", return_value=RouteDecision(
            intent="start_quiz", topic="catalysts",
        )) as classify:
            result = classify_request({"request": request})
        self.assertIsInstance(result["request"], ExamRequest)
        routed = result["request"]
        self.assertEqual((routed.topic, routed.collection, routed.chapter), ("catalysts", request.collection, "10"))
        self.assertEqual(classify.call_args.args[2]["history"], [{"question": question, "answer": TEXT}])

    def test_tutor_passes_the_quiz_question_to_hint_generation(self) -> None:
        quiz_id = uuid4()
        request = TutorRequest(action="ask", question="Give me a hint", quiz_id=quiz_id)
        with (
            patch("teachme.study_workflow.load_quiz_context", return_value=(QUESTION, None, [SOURCE])) as quiz,
            patch("teachme.study_workflow.retriever_for"),
            patch("teachme.study_workflow.run_question", return_value=abstained_answer()) as answer,
        ):
            tutor({"request": request, "hint_only": True})
        quiz.assert_called_once_with(quiz_id)
        self.assertTrue(answer.call_args.kwargs["hint_only"])
        self.assertEqual(answer.call_args.kwargs["history"][-1]["answer"], QUESTION)
        self.assertNotIn(quiz_draft().model_answer, str(answer.call_args.kwargs["history"]))

    def test_examiner_passes_sources_and_retry_feedback_to_the_model(self) -> None:
        request = ExamRequest(action="start_quiz", topic="catalysts")
        passages = format_passages([HIT])
        draft = quiz_draft()
        with (
            patch("teachme.study_workflow.retriever_for") as retrieve,
            patch("teachme.study_workflow.model_step", return_value=draft) as model,
        ):
            state = examiner({
                "request": request, "exam_passages": passages,
                "quiz_attempt": 1, "quiz_feedback": "Separate the two criteria.",
            })
        retrieve.assert_not_called()
        self.assertIs(state["quiz_draft"], draft)
        self.assertEqual(state["quiz_attempt"], 2)
        self.assertEqual(model.call_args.args[2], {
            "question": "catalysts", "passages": passages, "previous_draft_feedback": "Separate the two criteria.",
        })

    def test_examiner_fails_clearly_when_no_notes_match(self) -> None:
        with (
            patch("teachme.study_workflow.retriever_for", return_value=Mock(search=Mock(return_value=[]))),
            patch("teachme.study_workflow.model_step") as model,
        ):
            with self.assertRaisesRegex(ValueError, "No study notes matched"):
                examiner({"request": ExamRequest(action="start_quiz", topic="catalysts")})
        model.assert_not_called()

    def test_quiz_verifier_rejects_false_evidence_or_an_invalid_rubric(self) -> None:
        invalid_rubric = quiz_draft()
        invalid_rubric.criteria[0].marks = 4
        request = ExamRequest(action="start_quiz", topic="catalysts")
        with (
            patch("teachme.study_workflow.model_step") as model,
            patch("teachme.study_workflow.save_quiz") as save,
        ):
            for draft in (quiz_draft("words absent from the notes"), invalid_rubric):
                with self.subTest(draft=draft):
                    result = verify_quiz({
                        "request": request, "quiz_attempt": 1,
                        "quiz_draft": draft, "exam_passages": format_passages([HIT]),
                    })
                    self.assertIn("quiz_feedback", result)
        model.assert_not_called()
        save.assert_not_called()

    def test_marker_sends_the_saved_rubric_and_student_answer(self) -> None:
        request = MarkRequest(action="submit_answer", quiz_id=uuid4(), submission=SUBMISSION)
        quiz = StoredQuiz(draft=quiz_draft(), citations=[SOURCE])
        draft = proposed_marks()
        with (
            patch("teachme.study_workflow.load_attempt", return_value=(quiz, None)) as load,
            patch("teachme.study_workflow.model_step", return_value=draft) as model,
            patch("teachme.study_workflow.save_marks") as save,
        ):
            result = marker({"request": request})
        load.assert_called_once_with(request.quiz_id, SUBMISSION)
        self.assertIs(result["mark_draft"], draft)
        payload = model.call_args.args[2]
        self.assertEqual([criterion["criterion_number"] for criterion in payload["criteria"]], [1, 2])
        self.assertEqual(payload["student_answer"], SUBMISSION)
        self.assertEqual(payload["model_answer"], quiz.draft.model_answer)
        save.assert_not_called()

    def test_mark_verifier_rejects_missing_awards_overmarks_or_invented_quotes(self) -> None:
        request = MarkRequest(action="submit_answer", quiz_id=uuid4(), submission=SUBMISSION)
        quiz = StoredQuiz(draft=quiz_draft(), citations=[SOURCE])
        missing, overmarked, invented = (proposed_marks() for _ in range(3))
        missing.awards.pop()
        overmarked.awards[0].marks = 2
        invented.awards[0].submission_quote = "It lowers the activation energy."
        with (
            patch("teachme.study_workflow.model_step") as model,
            patch("teachme.study_workflow.save_marks") as save,
        ):
            for draft in (missing, overmarked, invented):
                with self.subTest(draft=draft), self.assertRaises(StudyVerificationError):
                    verify_marks({
                        "request": request, "stored_quiz": quiz, "mark_draft": draft, "marking_input": {},
                    })
        model.assert_not_called()
        save.assert_not_called()


class AgentWorkflowTests(TestCase):
    def setUp(self) -> None:
        self.provider = Mock()
        self.enterContext(patch(
            "teachme.study_workflow.create_client",
            side_effect=lambda: nullcontext(self.provider),
        ))
        self.enterContext(patch(
            "teachme.question_workflow.create_client",
            side_effect=lambda: nullcontext(self.provider),
        ))
        self.search = Mock(return_value=[HIT])
        self.enterContext(patch("teachme.study_workflow.retriever_for", return_value=Mock(search=self.search)))

    def replies(self, *replies) -> None:
        self.provider.responses.parse.side_effect = [SimpleNamespace(output_parsed=reply) for reply in replies]

    def schemas(self) -> list[type]:
        return [entry.kwargs["text_format"] for entry in self.provider.responses.parse.call_args_list]

    def test_tutor_rewrites_a_follow_up_and_returns_a_verified_page_citation(self) -> None:
        history = [{"question": "What affects reaction rate?", "answer": "Using a catalyst can affect it."}]
        question = "How does it do that?"
        query = "catalyst lower activation energy"
        resolved = "How does a catalyst affect reaction rate?"
        self.replies(ContextualQuery(resolved_question=resolved, search_query=query), GROUNDED)

        result = run_study(AutoStudyRequest(action="auto", question=question, history=history))

        self.assertTrue(result.supported)
        self.assertEqual((result.answer, result.citations), (GROUNDED.answer, [SOURCE]))
        self.search.assert_called_once_with(query, 3)
        rewrite, answer = self.provider.responses.parse.call_args_list
        rewrite_input = json.loads(rewrite.kwargs["input"])
        self.assertEqual(rewrite_input["history"], history)
        answer_input = json.loads(answer.kwargs["input"])
        self.assertEqual(answer_input["question"], resolved)
        self.assertEqual(answer_input["passages"], format_passages([HIT]))

    def test_tutor_abstains_before_model_call_when_retrieval_is_empty(self) -> None:
        self.search.return_value = []
        result = run_study(TutorRequest(action="ask", question="What does a catalyst do?"))
        self.assertFalse(result.supported)
        self.assertEqual(result.citations, [])
        self.assertEqual(
            result.answer,
            "I couldn't find an answer in the study notes. Try rephrasing your question "
            "or checking the subject and chapter filters.",
        )
        self.provider.responses.parse.assert_not_called()
        self.provider.responses.create.assert_not_called()

    def test_saved_unsupported_reply_uses_current_wording(self) -> None:
        previous = AnswerResult.model_validate({
            "supported": False,
            "answer": "The retrieved passages do not provide enough information to answer.",
            "citations": [],
        })

        self.assertEqual(previous, abstained_answer())

    def test_tutor_abstains_when_the_proposed_citation_is_invented(self) -> None:
        fake = GROUNDED.model_copy(update={
            "evidence": [GROUNDED.evidence[0].model_copy(update={"quote": "Raises the activation energy."})],
        })
        self.replies(fake)
        self.assertEqual(run_study(TutorRequest(action="ask", question="What does a catalyst do?")), abstained_answer())
        self.assertEqual(self.schemas(), [GroundedAnswer])

    def test_supervisor_examiner_verifier_and_marker_share_the_correct_state(self) -> None:
        quiz_id = uuid4()
        rejected = QuizVerification(approved=False, reason="Separate the effects on rate and energy.")
        approved = QuizVerification(approved=True, reason="Both rubric criteria are supported.")
        self.replies(quiz_draft(), rejected, quiz_draft(), approved, proposed_marks(), VerificationDecision(approved=True))

        with patch("teachme.study_workflow.save_quiz", return_value=quiz_id) as save_quiz:
            quiz = run_study(AutoStudyRequest(action="auto", question="Quiz me on catalysts"))
        self.assertEqual((quiz.quiz_id, quiz.question, quiz.max_marks), (quiz_id, QUESTION, 2))
        self.assertNotIn("model_answer", quiz.model_dump())
        self.search.assert_called_once_with("catalysts", 6)
        self.assertEqual(self.schemas(), [QuizDraft, QuizVerification, QuizDraft, QuizVerification])
        retry = json.loads(self.provider.responses.parse.call_args_list[2].kwargs["input"])
        self.assertEqual(retry["previous_draft_feedback"], rejected.reason)
        stored_quiz = save_quiz.call_args.args[0]
        self.assertEqual(stored_quiz.citations, [SOURCE])

        with (
            patch("teachme.study_workflow.load_attempt", return_value=(stored_quiz, None)),
            patch("teachme.study_workflow.save_marks", side_effect=lambda _id, _answer, grade: grade) as save_marks,
        ):
            result = run_study(MarkRequest(action="submit_answer", quiz_id=quiz_id, submission=SUBMISSION))
        self.assertEqual(self.schemas()[-2:], [MarkDraft, VerificationDecision])
        self.assertEqual((result.marks, result.max_marks, result.citations), (1, 2, [SOURCE]))
        save_marks.assert_called_once_with(quiz_id, SUBMISSION, result)

    def test_two_quiz_rejections_stop_the_loop_without_saving(self) -> None:
        rejected = QuizVerification(approved=False, reason="The wording gives away the answer.")
        self.replies(quiz_draft(), rejected, quiz_draft(), rejected)
        with patch("teachme.study_workflow.save_quiz") as save, self.assertRaises(StudyVerificationError):
            run_study(ExamRequest(action="start_quiz", topic="catalysts"))
        self.assertEqual(self.schemas(), [QuizDraft, QuizVerification, QuizDraft, QuizVerification])
        self.search.assert_called_once()
        save.assert_not_called()

    def test_verifier_rejection_stops_marking_without_saving_a_grade(self) -> None:
        self.replies(proposed_marks(), VerificationDecision(approved=False))
        stored = StoredQuiz(draft=quiz_draft(), citations=[SOURCE])
        with (
            patch("teachme.study_workflow.load_attempt", return_value=(stored, None)),
            patch("teachme.study_workflow.save_marks") as save,
            self.assertRaises(StudyVerificationError),
        ):
            run_study(MarkRequest(action="submit_answer", quiz_id=uuid4(), submission=SUBMISSION))
        self.assertEqual(self.schemas(), [MarkDraft, VerificationDecision])
        save.assert_not_called()

    def test_exam_setup_route_preserves_subject_and_paper_without_generation(self) -> None:
        with patch("teachme.study_workflow.generate_paper") as generate:
            result = run_study(AutoStudyRequest(
                action="auto", question="Create a Chemistry exam Paper 2", open_exam_workspace=True,
            ))
        self.assertEqual(result, ExamDefaults(subject="chemistry", paper=2))
        generate.assert_not_called()
        self.assertEqual(self.provider.mock_calls, [])
