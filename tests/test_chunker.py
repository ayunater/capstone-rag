"""The chunker's product is a citation, so its invariants are worth locking down."""

from __future__ import annotations

import unittest

from src import paths
from src.chunker import (
    chunk_document,
    index_path,
    is_table_page,
    parse_pages,
    split_page,
)
from tests.helpers import make_document


class ChunkingTest(unittest.TestCase):
    def test_chunks_never_mix_two_pages(self) -> None:
        document = make_document(["alpha " * 400, "beta " * 400])
        chunks = chunk_document(document, max_chars=300, overlap=50)

        self.assertEqual({chunk.page for chunk in chunks}, {1, 2})
        for chunk in chunks:
            foreign = "beta" if chunk.page == 1 else "alpha"
            self.assertNotIn(foreign, chunk.text)
            self.assertEqual(chunk.text, chunk.text.strip())

    def test_short_page_is_its_own_chunk_not_merged_across_pages(self) -> None:
        document = make_document(["word " * 300, "PIECES"])
        chunks = chunk_document(document)

        second_page = [chunk for chunk in chunks if chunk.page == 2]
        first_page = "\n".join(chunk.text for chunk in chunks if chunk.page == 1)
        self.assertEqual(len(second_page), 1)
        self.assertEqual(second_page[0].text, "PIECES")
        self.assertNotIn("PIECES", first_page)

    def test_chunk_ids_are_page_and_ordinal(self) -> None:
        document = make_document(["alpha " * 400, "beta " * 200], doc_id="ostep")
        chunks = chunk_document(document, max_chars=300)

        for chunk in chunks:
            self.assertEqual(chunk.chunk_id, f"ostep:{chunk.page}:{chunk.ordinal}")
            self.assertEqual(chunk.doc_id, "ostep")

        for page in {chunk.page for chunk in chunks}:
            ordinals = [chunk.ordinal for chunk in chunks if chunk.page == page]
            self.assertEqual(ordinals, list(range(1, len(ordinals) + 1)))

    def test_repeated_edge_lines_are_removed_but_body_survives(self) -> None:
        # Six pages is the minimum the detector trusts; a repeated line must reach
        # 5% of pages (here 6 of 6) before it is called furniture.
        pages = []
        for number, tag in enumerate("abcdef", start=1):
            body = f"Real content {tag} " * 30
            pages.append(f"RP2040 Datasheet\n{body}\nPage {number}")
        document = make_document(pages)
        chunks = chunk_document(document)

        self.assertTrue(chunks)
        joined = "\n".join(chunk.text for chunk in chunks)
        self.assertNotIn("RP2040 Datasheet", joined)  # running header
        self.assertNotIn("Page ", joined)  # running footer, digits masked
        self.assertEqual({chunk.page for chunk in chunks}, {1, 2, 3, 4, 5, 6})

    def test_a_short_final_paragraph_is_folded_back_in(self) -> None:
        pieces = split_page("a" * 800 + "\n\nshort", max_chars=800, overlap=100)
        self.assertEqual(len(pieces), 1)
        self.assertTrue(pieces[0].endswith("short"))

    def test_table_page_stays_whole(self) -> None:
        rows = [f"GPIO{index:<2}     0x40014000     reset value 0x00" for index in range(40)]
        text = "\n".join(rows)
        self.assertTrue(is_table_page(text))
        self.assertEqual(split_page(text, max_chars=800), [text])

    def test_parse_pages_handles_ranges_and_clamps(self) -> None:
        self.assertEqual(parse_pages("", 10), list(range(1, 11)))
        self.assertEqual(parse_pages("2-4,9", 10), [2, 3, 4, 9])
        self.assertEqual(parse_pages("0-2", 10), [1, 2])
        self.assertEqual(parse_pages("8-20", 10), [8, 9, 10])

    def test_index_path_is_hash_named_and_project_relative(self) -> None:
        document = make_document(["text"], sha256="b" * 64)
        path = index_path(document)
        self.assertEqual(path.parent, paths.chunks_dir())
        self.assertEqual(path.name, "bbbbbbbbbbbb.jsonl")


if __name__ == "__main__":
    unittest.main()
