"""The loopback API: routes, streaming events, page bytes and static files."""

from __future__ import annotations

import http.client
import json
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock
from urllib.parse import quote

from src.answer import Answer, Source
from src.library import LibraryError
from src.pageimage import PageImageError, render_page
from src.server import Api, document_overview, serve
from src.suggestions import Suggestion
from tests.helpers import make_pdf


class FakeSession:
    def __init__(self, doc_id=None) -> None:
        self.doc_id = doc_id
        self.calls: list[tuple[str, str | None]] = []

    def ask(self, question: str, *, on_text=None) -> Answer:
        self.calls.append((question, self.doc_id))
        if on_text is not None:
            on_text("Half ")
            on_text("an answer.")
        return Answer(
            question=question,
            text="Half an answer.",
            sources=[
                Source(
                    marker=1,
                    chunk_id="c1",
                    doc_id="doc-a",
                    page=2,
                    score=0.5,
                )
            ],
            model="fake-model",
        )


class ServerTest(unittest.TestCase):
    def setUp(self) -> None:
        self.api = Api(
            session_factory=FakeSession,
            overview=lambda: [{"id": "doc-a", "pages": 3}],
            suggestions=lambda: [
                Suggestion("definition", "What is a process?", "doc-a")
            ],
        )
        self.httpd = serve(self.api, port=0, static_dir=None)
        self.thread = threading.Thread(
            target=self.httpd.serve_forever, daemon=True
        )
        self.thread.start()
        self.addCleanup(self.httpd.server_close)
        self.addCleanup(self.httpd.shutdown)
        self.port = self.httpd.server_address[1]

    def request(self, method: str, path: str, body: dict | None = None):
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        headers = {"Content-Type": "application/json"} if body is not None else {}
        payload = json.dumps(body).encode() if body is not None else None
        connection.request(method, path, body=payload, headers=headers)
        response = connection.getresponse()
        data = response.read()
        headers_out = dict(response.getheaders())
        connection.close()
        return response.status, headers_out, data

    def events(self, body: dict) -> list[dict]:
        status, _, data = self.request("POST", "/api/ask", body)
        self.assertEqual(status, 200)
        return [json.loads(line) for line in data.decode().splitlines() if line]

    # -- reads -----------------------------------------------------------

    def test_health_documents_and_suggestions(self) -> None:
        status, headers, data = self.request("GET", "/api/health")
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(data), {"ok": True, "documents": 1})
        self.assertEqual(headers["Access-Control-Allow-Origin"], "*")

        _, _, data = self.request("GET", "/api/documents")
        self.assertEqual(json.loads(data), [{"id": "doc-a", "pages": 3}])

        _, _, data = self.request("GET", "/api/suggestions")
        self.assertEqual(
            json.loads(data),
            [
                {
                    "tag": "definition",
                    "question": "What is a process?",
                    "doc_id": "doc-a",
                }
            ],
        )

    # -- ask -------------------------------------------------------------

    def test_ask_streams_pieces_then_answer_then_page(self) -> None:
        events = self.events(
            {"question": "What is a process?", "doc": "doc-a", "session": "s1"}
        )
        self.assertEqual(
            [event["type"] for event in events],
            ["piece", "piece", "answer", "page"],
        )
        self.assertEqual(events[0]["text"], "Half ")
        self.assertEqual(events[2]["model"], "fake-model")
        self.assertEqual(events[2]["sources"][0]["page"], 2)
        self.assertEqual(
            events[2]["sources"][0]["thumb"],
            "/api/page?doc=doc-a&page=2&dpi=40",
        )
        self.assertEqual(events[3]["url"], "/api/page?doc=doc-a&page=2")

    def test_follow_up_reuses_the_session_and_updates_scope(self) -> None:
        self.events({"question": "first", "doc": "doc-a", "session": "s1"})
        self.events({"question": "second", "doc": None, "session": "s1"})

        session = self.api._sessions["s1"]
        self.assertEqual(
            session.calls, [("first", "doc-a"), ("second", None)]
        )

    def test_empty_question_is_an_error_event(self) -> None:
        events = self.events({"question": "   ", "session": "s1"})
        self.assertEqual(events[0]["type"], "error")
        self.assertIn("empty", events[0]["message"])

    def test_speaks_http_11_so_chunked_streaming_is_decoded(self) -> None:
        # HTTP/1.0 made browsers ignore Transfer-Encoding: chunked, so the hex
        # chunk length arrived as the first body line and broke the NDJSON read.
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        connection.request("GET", "/api/health")
        response = connection.getresponse()
        self.assertEqual(response.version, 11)
        response.read()
        connection.close()

    def test_bad_json_is_a_400(self) -> None:
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        connection.request("POST", "/api/ask", body=b"{not json")
        response = connection.getresponse()
        self.assertEqual(response.status, 400)
        response.read()
        connection.close()

    # -- upload ----------------------------------------------------------

    def upload_server(self, add):
        uploads = tempfile.TemporaryDirectory()
        self.addCleanup(uploads.cleanup)
        api = Api(
            session_factory=FakeSession,
            overview=lambda: [],
            add=add,
            uploads=lambda: Path(uploads.name),
        )
        httpd = serve(api, port=0, static_dir=None)
        thread = threading.Thread(target=httpd.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(httpd.server_close)
        self.addCleanup(httpd.shutdown)
        return httpd.server_address[1], Path(uploads.name)

    def post_upload(self, port: int, name: str, data: bytes):
        connection = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
        connection.request(
            "POST",
            f"/api/upload?name={quote(name)}",
            body=data,
            headers={"Content-Type": "application/pdf"},
        )
        response = connection.getresponse()
        payload = json.loads(response.read() or b"{}")
        connection.close()
        return response.status, payload

    def test_upload_saves_the_pdf_then_indexes_that_copy(self) -> None:
        seen: list[Path] = []

        def add(path: Path):
            seen.append(Path(path))
            return SimpleNamespace(doc_id="my-paper", page_count=4), 9, "built"

        port, uploads = self.upload_server(add)
        status, payload = self.post_upload(
            port, "..\\my paper.pdf", b"%PDF-1.7\nfake body\n"
        )
        self.assertEqual(status, 201)
        self.assertEqual(
            payload,
            {"id": "my-paper", "pages": 4, "chunks": 9, "status": "built"},
        )
        self.assertEqual(len(seen), 1)
        self.assertEqual(seen[0].parent, uploads)
        self.assertEqual(seen[0].name, "my paper.pdf")
        self.assertTrue(seen[0].is_file())

        # A second file with the same name must not overwrite the first one.
        status, _ = self.post_upload(port, "my paper.pdf", b"%PDF-1.7\nanother\n")
        self.assertEqual(status, 201)
        self.assertEqual(seen[1].name, "my paper (2).pdf")

    def test_upload_refuses_a_non_pdf_and_removes_a_failed_copy(self) -> None:
        def add(path: Path):
            raise LibraryError("no extractable text")

        port, uploads = self.upload_server(add)
        status, payload = self.post_upload(port, "notes.pdf", b"not a pdf")
        self.assertEqual(status, 415)
        self.assertIn("not a PDF", payload["error"])

        status, payload = self.post_upload(port, "notes.pdf", b"%PDF-1.7\nempty\n")
        self.assertEqual(status, 400)
        self.assertIn("extractable text", payload["error"])
        self.assertEqual(list(uploads.iterdir()), [])

        status, payload = self.post_upload(port, "notes.txt", b"%PDF-1.7\nx\n")
        self.assertEqual(status, 400)
        self.assertIn(".pdf", payload["error"])

    def test_upload_size_cap_is_checked_before_reading(self) -> None:
        port, _ = self.upload_server(lambda path: None)
        with mock.patch("src.server.MAX_UPLOAD", 10):
            status, payload = self.post_upload(port, "big.pdf", b"%PDF-" + b"x" * 20)
        self.assertEqual(status, 413)
        self.assertIn("96 MB", payload["error"])

    def test_overview_marks_the_bundled_corpus(self) -> None:
        index = SimpleNamespace(
            records=[
                {"doc_id": "demo-a", "page": 1},
                {"doc_id": "demo-a", "page": 2},
                {"doc_id": "my-paper", "page": 1},
            ]
        )
        with mock.patch("src.server.load_index", return_value=index):
            with mock.patch(
                "src.server.library.read_registry",
                return_value={"my-paper": {"path": "x"}},
            ):
                self.assertEqual(
                    document_overview(),
                    [
                        {"id": "demo-a", "pages": 2, "demo": True},
                        {"id": "my-paper", "pages": 1, "demo": False},
                    ],
                )

    # -- page images -----------------------------------------------------

    def test_page_returns_png_bytes_and_404s_for_unknown(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            pdf = make_pdf(Path(tmp) / "notes.pdf", ["one", "two", "three"])
            cache = Path(tmp) / "pages"
            def resolve(doc_id: str) -> Path:
                if doc_id != "doc-a":
                    raise PageImageError(f"no PDF for {doc_id}")
                return pdf

            api = Api(
                session_factory=FakeSession,
                resolve=resolve,
                render=lambda path, page, doc_id, dpi=120: render_page(
                    path, page, cache_dir=cache, doc_id=doc_id, dpi=dpi
                ),
            )
            httpd = serve(api, port=0, static_dir=None)
            thread = threading.Thread(target=httpd.serve_forever, daemon=True)
            thread.start()
            self.addCleanup(httpd.server_close)
            self.addCleanup(httpd.shutdown)
            port = httpd.server_address[1]

            connection = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
            connection.request("GET", "/api/page?doc=doc-a&page=2")
            response = connection.getresponse()
            data = response.read()
            self.assertEqual(response.status, 200)
            self.assertEqual(response.getheader("Content-Type"), "image/png")
            self.assertTrue(data.startswith(b"\x89PNG"))

            full_page = data

            connection.request("GET", "/api/page?doc=doc-a&page=2&dpi=40")
            response = connection.getresponse()
            thumb = response.read()
            self.assertEqual(response.status, 200)
            self.assertTrue(thumb.startswith(b"\x89PNG"))
            self.assertLess(len(thumb), len(full_page))

            connection.request("GET", "/api/page?doc=doc-a&page=2&dpi=x")
            response = connection.getresponse()
            self.assertEqual(response.status, 400)
            response.read()

            connection.request("GET", "/api/page?doc=missing&page=2")
            response = connection.getresponse()
            self.assertEqual(response.status, 404)
            response.read()
            connection.close()

    def test_page_requires_a_numeric_page(self) -> None:
        status, _, data = self.request("GET", "/api/page?doc=doc-a&page=x")
        self.assertEqual(status, 400)
        self.assertIn("numeric", json.loads(data)["error"])

    # -- static files ----------------------------------------------------

    def test_static_serves_index_and_refuses_traversal(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            dist = Path(tmp)
            (dist / "index.html").write_text("<h1>hi</h1>", encoding="utf-8")
            (dist / "app.js").write_text("console.log(1)", encoding="utf-8")
            httpd = serve(Api(), port=0, static_dir=dist)
            thread = threading.Thread(target=httpd.serve_forever, daemon=True)
            thread.start()
            self.addCleanup(httpd.server_close)
            self.addCleanup(httpd.shutdown)
            port = httpd.server_address[1]

            connection = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
            connection.request("GET", "/")
            response = connection.getresponse()
            self.assertEqual(response.status, 200)
            self.assertIn(b"hi", response.read())

            connection.request("GET", "/app.js")
            response = connection.getresponse()
            self.assertEqual(response.status, 200)
            self.assertIn("javascript", response.getheader("Content-Type"))
            response.read()

            connection.request("GET", "/%2e%2e/secret.txt")
            response = connection.getresponse()
            self.assertEqual(response.status, 403)
            response.read()
            connection.close()


if __name__ == "__main__":
    unittest.main()
