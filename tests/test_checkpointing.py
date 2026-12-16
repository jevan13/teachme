"""Regression checks for resuming a checkpointed graph after a failed node."""

from contextlib import nullcontext
from unittest import TestCase
from unittest.mock import Mock, patch

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph

from teachme.checkpointing import run_checkpointed


class CheckpointTests(TestCase):
    def test_resumed_turn_reuses_completed_node_and_completed_result(self) -> None:
        draft_call = Mock(return_value={"question": "A saved draft"})
        verify_call = Mock(side_effect=[RuntimeError("interrupted"), {"result": "approved"}])

        def draft(state):
            return draft_call(state)

        def verify(state):
            return verify_call(state)

        builder = (
            StateGraph(dict)
            .add_node("draft", draft)
            .add_node("verify", verify)
            .add_edge(START, "draft")
            .add_edge("draft", "verify")
            .add_edge("verify", END)
        )
        saver = InMemorySaver()
        with patch("teachme.checkpointing.checkpoint_saver", side_effect=lambda: nullcontext(saver)):
            with self.assertRaisesRegex(RuntimeError, "interrupted"):
                run_checkpointed(builder, "turn", {"question": "Initial input"})
            self.assertEqual(run_checkpointed(builder, "turn", {})["result"], "approved")
            self.assertEqual(run_checkpointed(builder, "turn", {})["result"], "approved")
        draft_call.assert_called_once()
        self.assertEqual(verify_call.call_count, 2)
        self.assertEqual(verify_call.call_args.args[0], {"question": "A saved draft"})
