"""Prompt shape, citation mapping and refusal - all without loading the 4B model."""

from __future__ import annotations

import unittest
from unittest import mock

from src import ollama
from src.answer import NOT_FOUND, ask, build_messages
from src.search import SearchHit


HITS = [
    SearchHit(
        chunk_id="ostep-cpu-intro:10:1",
        doc_id="ostep-cpu-intro",
        page=10,
        text="The process is the major OS abstraction of a running program.",
        score=0.785,
    ),
    SearchHit(
        chunk_id="ostep-cpu-intro:1:1",
        doc_id="ostep-cpu-intro",
        page=1,
        text="In this chapter, we discuss the process abstraction.",
        score=0.759,
    ),
]


class AnswerTest(unittest.TestCase):
    def test_prompt_numbers_sources_and_states_pages(self) -> None:
        messages = build_messages("What is a process?", HITS)

        self.assertEqual(messages[0]["role"], "system")
        self.assertIn(NOT_FOUND, messages[0]["content"])
        user = messages[1]["content"]
        self.assertIn("[1] ostep-cpu-intro, page 10", user)
        self.assertIn("[2] ostep-cpu-intro, page 1", user)
        self.assertIn("Question: What is a process?", user)
        self.assertIn("major OS abstraction", user)

    def test_answer_keeps_the_reply_and_maps_citations_to_pages(self) -> None:
        with mock.patch(
            "src.answer.ollama.chat",
            return_value="A process is a running program [1].",
        ):
            answer = ask("What is a process?", hits=HITS)

        self.assertEqual(answer.text, "A process is a running program [1].")
        self.assertFalse(answer.refused)
        self.assertEqual([source.marker for source in answer.sources], [1, 2])
        self.assertEqual([source.page for source in answer.sources], [10, 1])
        self.assertEqual(answer.model, "qwen3.5:4b")

    def test_refusal_is_normalised_to_one_string(self) -> None:
        with mock.patch(
            "src.answer.ollama.chat",
            return_value="Not in the documents. The sources do not mention it.",
        ):
            answer = ask("What is the capital of France?", hits=HITS)

        self.assertEqual(answer.text, NOT_FOUND)
        self.assertTrue(answer.refused)

    def test_no_sources_means_no_model_call(self) -> None:
        with mock.patch("src.answer.ollama.chat") as chat:
            answer = ask("Anything?", hits=[])

        chat.assert_not_called()
        self.assertEqual(answer.text, NOT_FOUND)
        self.assertEqual(answer.sources, [])

    def test_a_model_failure_is_not_hidden(self) -> None:
        with mock.patch(
            "src.answer.ollama.chat", side_effect=ollama.OllamaError("server down")
        ):
            with self.assertRaises(ollama.OllamaError):
                ask("What is a process?", hits=HITS)

    def test_sources_are_truncated_per_chunk(self) -> None:
        long_hit = SearchHit(
            chunk_id="doc:1:1",
            doc_id="doc",
            page=1,
            text="x" * 5000,
            score=0.5,
        )
        messages = build_messages("q", [long_hit])
        source_block = messages[1]["content"]
        self.assertLess(source_block.count("x"), 2000)

    def test_normal_mode_keeps_five_sources(self) -> None:
        with mock.patch("src.answer.search", return_value=HITS) as search:
            with mock.patch("src.answer.ollama.chat", return_value="x [1]"):
                ask("What is a process?")

        self.assertEqual(search.call_args.kwargs["k"], 5)

    def test_detailed_mode_retrieves_six_sources_and_a_wider_context(self) -> None:
        with mock.patch("src.answer.search", return_value=HITS) as search:
            with mock.patch("src.answer.ollama.chat", return_value="x [1]") as chat:
                ask("What is a process?", detailed=True)

        self.assertEqual(search.call_args.kwargs["k"], 6)
        self.assertEqual(chat.call_args.kwargs["options"]["num_ctx"], 16384)

    def test_detailed_mode_asks_for_depth_and_allows_longer_excerpts(self) -> None:
        long_hit = SearchHit(
            chunk_id="doc:1:1",
            doc_id="doc",
            page=1,
            text="y" * 6000,
            score=0.5,
        )
        messages = build_messages("q", [long_hit], detailed=True)

        self.assertIn("Answer thoroughly", messages[0]["content"])
        self.assertEqual(messages[1]["content"].count("y"), 3000)

    def test_an_explicit_k_wins_over_the_detailed_default(self) -> None:
        with mock.patch("src.answer.search", return_value=HITS) as search:
            with mock.patch("src.answer.ollama.chat", return_value="x [1]"):
                ask("q", k=3, detailed=True)

        self.assertEqual(search.call_args.kwargs["k"], 3)


if __name__ == "__main__":
    unittest.main()
