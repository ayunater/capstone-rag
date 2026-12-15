"""Version and packaging honesty: one version string, no non-redistributable PDFs."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from src import packaging, version
from src.server import SERVER_VERSION


class VersionTest(unittest.TestCase):
    def test_read_version_trims_and_falls_back(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "VERSION").write_text("1.2.3\n", encoding="utf-8")
            self.assertEqual(version.read_version(root), "1.2.3")
            self.assertEqual(version.read_version(root / "missing"), "0.0")
            (root / "VERSION").write_text("   \n", encoding="utf-8")
            self.assertEqual(version.read_version(root), "0.0")

    def test_server_and_installer_read_the_root_version_file(self) -> None:
        root = Path(__file__).resolve().parent.parent
        expected = (root / "VERSION").read_text(encoding="utf-8").strip()
        self.assertEqual(SERVER_VERSION, expected)
        installer = (root / "installer.iss").read_text(encoding="utf-8")
        self.assertIn('FileOpen("VERSION")', installer)
        self.assertNotIn('#define AppVersion "', installer)


class PackagingTest(unittest.TestCase):
    def make_tree(self, root: Path) -> None:
        (root / "web" / "dist").mkdir(parents=True)
        (root / "web" / "dist" / "index.html").write_text("<html></html>", encoding="utf-8")
        (root / "VERSION").write_text("9.9\n", encoding="utf-8")
        (root / "data" / "pdfs").mkdir(parents=True)
        (root / "data" / "sources.json").write_text(
            json.dumps(
                {
                    "sources": [
                        {"file": "keep.pdf", "title": "Keep", "licence": "CC BY",
                         "topic": "test", "pages": "", "bundle": True},
                        {"file": "closed.pdf", "title": "Closed", "licence": "free PDF",
                         "topic": "test", "pages": "", "bundle": False},
                    ]
                }
            ),
            encoding="utf-8",
        )
        (root / "data" / "pdfs" / "keep.pdf").write_bytes(b"%PDF-keep")
        (root / "data" / "pdfs" / "closed.pdf").write_bytes(b"%PDF-closed")
        (root / "data" / "questions.jsonl").write_text("{}\n", encoding="utf-8")
        (root / "index" / "chunks").mkdir(parents=True)
        (root / "index" / "vectors").mkdir(parents=True)
        for name, doc_id in (("aaa", "keep"), ("bbb", "closed")):
            (root / "index" / "chunks" / f"{name}.jsonl").write_text(
                json.dumps({"doc_id": doc_id}) + "\n", encoding="utf-8"
            )
            (root / "index" / "vectors" / f"{name}.npz").write_bytes(b"vectors")

    def test_bundled_datas_skips_non_bundled_pdf_and_its_index(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.make_tree(root)
            datas = packaging.bundled_datas(root)
            sources = [Path(src) for src, _ in datas]
            names = {p.name for p in sources}
            self.assertIn("keep.pdf", names)
            self.assertIn("VERSION", names)
            self.assertIn("questions.jsonl", names)
            self.assertIn("aaa.jsonl", names)
            self.assertIn("aaa.npz", names)
            self.assertNotIn("closed.pdf", names)
            self.assertNotIn("bbb.jsonl", names)
            self.assertNotIn("bbb.npz", names)
            # The built window ships as a folder; each file lands under the folder the app expects.
            self.assertIn((str(root / "web" / "dist"), "web/dist"), datas)
            by_name = {Path(src).name: dest for src, dest in datas if Path(src).is_file()}
            self.assertEqual(by_name["keep.pdf"], "data/pdfs")
            self.assertEqual(by_name["VERSION"], ".")
            self.assertEqual(by_name["aaa.npz"], "index/vectors")

    def test_real_manifest_excludes_ostep_from_the_bundle(self) -> None:
        root = Path(__file__).resolve().parent.parent
        bundled = packaging.bundled_doc_ids(root)
        self.assertFalse(any(doc.startswith("ostep-") for doc in bundled))
        self.assertTrue({"liec-dc", "liec-digital", "cn-systems-approach", "rp2040-datasheet"} <= bundled)


if __name__ == "__main__":
    unittest.main()
