"""The loopback API: routes, streaming events, page bytes and static files."""

from __future__ import annotations

import http.client
import json
import tempfile
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock
from urllib.parse import quote

from src.answer import Answer, Source
from src import llm, settings
from src.library import LibraryError
from src.pageimage import PageImageError, render_page
from src.server import Api, ApiError, ClientGone, document_overview, serve
from src.suggestions import Suggestion
from tests.helpers import make_pdf


class FakeSession:
    def __init__(self, doc_id=None, index=None) -> None:
        self.doc_id = doc_id
        self.index = index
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
            load=lambda: SimpleNamespace(documents=lambda: {"doc-a": 3}),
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
        self.assertEqual(
            json.loads(data),
            {"ok": True, "app": "capstone-rag", "version": "0.2"},
        )
        # The packaged window is same-origin; a wildcard would let any page
        # in the user's browser call this API.
        self.assertNotIn("Access-Control-Allow-Origin", headers)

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

    def test_suggestions_skip_documents_not_in_the_index(self) -> None:
        api = Api(
            session_factory=FakeSession,
            overview=lambda: [{"id": "doc-a", "pages": 3}],
            suggestions=lambda: [
                Suggestion("definition", "What is a process?", "doc-a"),
                Suggestion("figure", "Where is the missing document?", "doc-b"),
            ],
        )
        self.assertEqual(
            api.suggestions(),
            [{"tag": "definition", "question": "What is a process?", "doc_id": "doc-a"}],
        )

    # -- settings --------------------------------------------------------

    def test_settings_read_reports_the_defaults_and_file_paths(self) -> None:
        with mock.patch(
            "src.server.settings.load", return_value=dict(settings.DEFAULTS)
        ):
            status, _, data = self.request("GET", "/api/settings")

        self.assertEqual(status, 200)
        payload = json.loads(data)
        self.assertEqual(payload["values"]["top_k"], 5)
        self.assertEqual(payload["read_only"], [])
        self.assertEqual(
            [item["id"] for item in payload["providers"]],
            ["lmstudio", "ollama", "openvino", "openai"],
        )
        self.assertIn("settings.json", payload["settings_file"])
        self.assertTrue(payload["log_file"].endswith("app.log"))

    def test_settings_write_saves_only_the_changed_keys(self) -> None:
        saved: dict = {}

        def fake_save(changes):
            saved.update(changes)

        with mock.patch("src.server.settings.save", side_effect=fake_save) as save, mock.patch(
            "src.server.settings.load",
            side_effect=lambda: {**settings.DEFAULTS, **saved},
        ):
            status, _, data = self.request(
                "POST",
                "/api/settings",
                {"changes": {"top_k": 3, "hybrid": False}},
            )

        self.assertEqual(status, 200)
        self.assertEqual(saved, {"top_k": 3, "hybrid": False})
        save.assert_called_once()
        self.assertEqual(json.loads(data)["values"]["top_k"], 3)

    def test_settings_write_accepts_provider_and_embedding_model(self) -> None:
        saved: dict = {}

        def fake_save(changes):
            saved.update(changes)

        with mock.patch("src.server.settings.save", side_effect=fake_save), mock.patch(
            "src.server.settings.load",
            side_effect=lambda: {
                **settings.DEFAULTS,
                "provider": "ollama",
                "base_url": "http://127.0.0.1:11434/v1",
                "embed_model": "nomic-embed-text",
            },
        ):
            status, _, data = self.request(
                "POST",
                "/api/settings",
                {
                    "changes": {
                        "provider": "Ollama",
                        "base_url": "http://127.0.0.1:11434/v1/",
                        "embed_model": "nomic-embed-text",
                    }
                },
            )

        self.assertEqual(status, 200)
        self.assertEqual(
            saved,
            {
                "provider": "ollama",
                "base_url": "http://127.0.0.1:11434/v1",
                "embed_model": "nomic-embed-text",
            },
        )
        self.assertEqual(json.loads(data)["values"]["provider"], "ollama")

    def test_ollama_route_gets_its_own_labels_and_hints(self) -> None:
        config = {
            **settings.DEFAULTS,
            "provider": "ollama",
            "base_url": "http://127.0.0.1:11434/v1",
            "embed_model": "nomic-embed-text",
            "answer_model": "qwen3.5:4b",
        }
        with mock.patch(
            "src.server.settings.load", return_value=config
        ), mock.patch(
            "src.server.llm.list_models",
            return_value=["nomic-embed-text", "qwen3.5:4b"],
        ) as listed:
            _, _, data = self.request("GET", "/api/setup")

        payload = json.loads(data)
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["provider"], "ollama")
        self.assertEqual(payload["provider_label"], "Ollama")
        self.assertEqual(payload["hint"], "Ollama is ready.")
        self.assertEqual(listed.call_args.kwargs["provider"], "ollama")

        with mock.patch(
            "src.server.settings.load", return_value=config
        ), mock.patch(
            "src.server.llm.list_models",
            side_effect=llm.LLMUnavailable("cannot reach Ollama at http://127.0.0.1:11434/v1"),
        ):
            _, _, data = self.request("GET", "/api/setup")
        payload = json.loads(data)
        self.assertFalse(payload["reachable"])
        self.assertEqual(payload["provider_label"], "Ollama")
        self.assertIn("Start Ollama", payload["hint"])

    def test_settings_write_rejects_bad_keys_and_types(self) -> None:
        cases = [
            ({"topk": 3}, 400),  # a typo must not be written and ignored
            ({"top_k": 99}, 400),
            ({"hybrid": "yes"}, 400),
            ({"base_url": "not a url"}, 400),
            ({"provider": "cloud"}, 400),
            ({"embed_model": ""}, 400),
            ({}, 400),
        ]
        with mock.patch("src.server.settings.save") as save:
            for changes, expected in cases:
                with self.subTest(changes=changes):
                    status, _, _ = self.request(
                        "POST", "/api/settings", {"changes": changes}
                    )
                    self.assertEqual(status, expected)
        save.assert_not_called()

    def test_test_endpoint_reports_installed_and_missing_models(self) -> None:
        defaults = dict(settings.DEFAULTS)
        with mock.patch(
            "src.server.settings.load", return_value=defaults
        ), mock.patch(
            "src.server.llm.list_models",
            return_value=[defaults["answer_model"], defaults["embed_model"]],
        ):
            _, _, data = self.request("POST", "/api/test", {})

        payload = json.loads(data)
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["missing"], [])

        with mock.patch(
            "src.server.settings.load", return_value=defaults
        ), mock.patch(
            "src.server.llm.list_models", return_value=[defaults["answer_model"]]
        ):
            _, _, data = self.request("POST", "/api/test", {})

        payload = json.loads(data)
        self.assertFalse(payload["ok"])
        self.assertEqual(payload["missing"], [defaults["embed_model"]])
        self.assertIn("Download the missing model", payload["hint"])

    def test_test_endpoint_survives_a_stopped_lmstudio(self) -> None:
        with mock.patch(
            "src.server.settings.load", return_value=dict(settings.DEFAULTS)
        ), mock.patch(
            "src.server.llm.list_models",
            side_effect=llm.LLMUnavailable("cannot reach LM Studio"),
        ):
            status, _, data = self.request("POST", "/api/test", {})

        self.assertEqual(status, 200)
        payload = json.loads(data)
        self.assertFalse(payload["ok"])
        self.assertIn("cannot reach LM Studio", payload["message"])
        self.assertIn("Start the LM Studio local server", payload["hint"])

    def test_setup_probe_is_a_get_with_no_token(self) -> None:
        # The window asks on launch, before the user has changed anything, so
        # the probe must work as a plain GET; it is read-only and loopback-only.
        defaults = dict(settings.DEFAULTS)
        with mock.patch(
            "src.server.settings.load", return_value=defaults
        ), mock.patch(
            "src.server.llm.list_models",
            return_value=[defaults["answer_model"], defaults["embed_model"]],
        ):
            status, headers, data = self.request("GET", "/api/setup")

        self.assertEqual(status, 200)
        payload = json.loads(data)
        self.assertTrue(payload["ok"])
        self.assertTrue(payload["reachable"])
        self.assertEqual(payload["missing"], [])
        self.assertEqual(payload["hint"], "LM Studio is ready.")
        self.assertEqual(payload["provider"], "lmstudio")
        self.assertEqual(payload["provider_label"], "LM Studio")

    def test_setup_probe_reports_a_stopped_lmstudio(self) -> None:
        defaults = dict(settings.DEFAULTS)
        with mock.patch(
            "src.server.settings.load", return_value=defaults
        ), mock.patch(
            "src.server.llm.list_models",
            side_effect=llm.LLMUnavailable("cannot reach LM Studio"),
        ):
            status, _, data = self.request("GET", "/api/setup")

        self.assertEqual(status, 200)
        payload = json.loads(data)
        self.assertFalse(payload["ok"])
        self.assertFalse(payload["reachable"])
        self.assertIn("cannot reach LM Studio", payload["message"])
        self.assertEqual(
            payload["missing"], [defaults["answer_model"], defaults["embed_model"]]
        )
        self.assertIn("Start the LM Studio local server", payload["hint"])

    def test_log_folder_endpoint_returns_the_path(self) -> None:
        with mock.patch(
            "src.server.logs.open_folder", return_value="C:/logs/capstone-rag"
        ):
            status, _, data = self.request("POST", "/api/logs/open", {})

        self.assertEqual(status, 200)
        self.assertEqual(json.loads(data), {"path": "C:/logs/capstone-rag"})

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
        connection.request(
            "POST",
            "/api/ask",
            body=b"{not json",
            headers={"Content-Type": "application/json"},
        )
        response = connection.getresponse()
        self.assertEqual(response.status, 400)
        response.read()
        connection.close()

    def test_health_does_not_load_the_index(self) -> None:
        api = Api(
            overview=mock.Mock(side_effect=AssertionError("index loaded")),
            load=mock.Mock(side_effect=AssertionError("index loaded")),
        )
        self.assertEqual(
            api.health(),
            {"ok": True, "app": "capstone-rag", "version": "0.2"},
        )
        api._overview.assert_not_called()
        api._load.assert_not_called()

    def test_documents_are_cached_until_the_library_changes(self) -> None:
        calls = []

        def overview():
            calls.append(1)
            return [{"id": "doc-a", "pages": 3}]

        uploads = tempfile.TemporaryDirectory()
        self.addCleanup(uploads.cleanup)
        api = Api(
            overview=overview,
            add=lambda path: (
                SimpleNamespace(doc_id="my-paper", page_count=1),
                1,
                "built",
            ),
            uploads=lambda: Path(uploads.name),
            load=lambda: SimpleNamespace(),
        )
        self.assertEqual(api.documents(), [{"id": "doc-a", "pages": 3}])
        api.documents()
        self.assertEqual(len(calls), 1)

        api.upload("paper.pdf", b"%PDF-1.7\nx\n")
        api.documents()
        self.assertEqual(len(calls), 2)

    def test_sessions_share_one_index_and_are_capped(self) -> None:
        loads = []

        def load():
            loads.append(1)
            return SimpleNamespace(name="index")

        api = Api(
            session_factory=FakeSession,
            overview=lambda: [],
            load=load,
        )
        first = api.session("one", None)
        second = api.session("two", None)
        self.assertIs(first.index, second.index)
        self.assertEqual(loads, [1])

        for number in range(30):
            api.session(f"s{number}", None)
        self.assertLessEqual(len(api._sessions), 20)

    def test_upload_swaps_the_index_under_an_open_session(self) -> None:
        indexes = [SimpleNamespace(name="before"), SimpleNamespace(name="after")]
        uploads = tempfile.TemporaryDirectory()
        self.addCleanup(uploads.cleanup)
        api = Api(
            session_factory=FakeSession,
            overview=lambda: [],
            add=lambda path: (
                SimpleNamespace(doc_id="my-paper", page_count=1),
                1,
                "built",
            ),
            uploads=lambda: Path(uploads.name),
            load=lambda: indexes.pop(0),
        )
        session = api.session("one", None)
        before = session.index
        api.upload("paper.pdf", b"%PDF-1.7\nx\n")
        self.assertIsNot(session.index, before)
        self.assertEqual(session.index.name, "after")

    # -- upload ----------------------------------------------------------

    def upload_server(self, add):
        uploads = tempfile.TemporaryDirectory()
        self.addCleanup(uploads.cleanup)
        api = Api(
            session_factory=FakeSession,
            overview=lambda: [],
            add=add,
            uploads=lambda: Path(uploads.name),
            load=lambda: SimpleNamespace(),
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

    def get_json(self, port: int, path: str):
        connection = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
        connection.request("GET", path)
        response = connection.getresponse()
        payload = json.loads(response.read() or b"{}")
        connection.close()
        return response.status, payload

    def post_json(self, port: int, path: str, body: dict):
        connection = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
        connection.request(
            "POST",
            path,
            body=json.dumps(body),
            headers={"Content-Type": "application/json"},
        )
        response = connection.getresponse()
        payload = json.loads(response.read() or b"{}")
        connection.close()
        return response.status, payload

    def wait_upload(self, port: int, job: str, timeout: float = 5.0) -> dict:
        deadline = time.monotonic() + timeout
        snapshot: dict = {}
        while time.monotonic() < deadline:
            status, snapshot = self.get_json(port, f"/api/upload/status?job={job}")
            self.assertEqual(status, 200)
            if snapshot.get("state") != "running":
                return snapshot
            time.sleep(0.02)
        self.fail(f"upload job did not finish: {snapshot}")

    def test_upload_saves_the_pdf_then_indexes_that_copy(self) -> None:
        seen: list[Path] = []

        def add(path: Path, progress=None):
            seen.append(Path(path))
            return SimpleNamespace(doc_id="my-paper", page_count=4), 9, "built"

        port, uploads = self.upload_server(add)
        status, payload = self.post_upload(
            port, "..\\my paper.pdf", b"%PDF-1.7\nfake body\n"
        )
        self.assertEqual(status, 202)
        self.assertIn("job", payload)
        final = self.wait_upload(port, payload["job"])
        self.assertEqual(final["state"], "done")
        self.assertEqual(
            final["result"],
            {"id": "my-paper", "pages": 4, "chunks": 9, "status": "built"},
        )
        self.assertEqual(len(seen), 1)
        self.assertEqual(seen[0].parent, uploads)
        self.assertEqual(seen[0].name, "my paper.pdf")
        self.assertTrue(seen[0].is_file())

        # A second file with the same name must not overwrite the first one.
        status, payload = self.post_upload(port, "my paper.pdf", b"%PDF-1.7\nanother\n")
        self.assertEqual(status, 202)
        final = self.wait_upload(port, payload["job"])
        self.assertEqual(final["state"], "done")
        self.assertEqual(seen[1].name, "my paper (2).pdf")

    def test_upload_reports_progress_and_refuses_a_second_job(self) -> None:
        release = threading.Event()
        started = threading.Event()

        def add(path: Path, progress=None):
            progress(1, 4)
            started.set()
            self.assertTrue(release.wait(5))
            progress(4, 4)
            return SimpleNamespace(doc_id="my-paper", page_count=2), 4, "built"

        port, uploads = self.upload_server(add)
        status, payload = self.post_upload(port, "big.pdf", b"%PDF-1.7\nx\n")
        self.assertEqual(status, 202)
        job = payload["job"]
        self.assertTrue(started.wait(5))

        # Polling answers while the worker is still blocked inside add().
        status, snapshot = self.get_json(port, f"/api/upload/status?job={job}")
        self.assertEqual(status, 200)
        self.assertEqual(snapshot["state"], "running")
        self.assertEqual(snapshot["stage"], "embedding")
        self.assertEqual(
            (snapshot["done"], snapshot["total"], snapshot["percent"]), (1,4,25)
        )

        # Only one job may index at a time.
        status, payload = self.post_upload(port, "other.pdf", b"%PDF-1.7\ny\n")
        self.assertEqual(status, 409)
        self.assertIn("still indexing", payload["error"])
        self.assertFalse((uploads / "other.pdf").exists())

        release.set()
        final = self.wait_upload(port, job)
        self.assertEqual(final["state"], "done")
        self.assertEqual(final["percent"], 100)
        self.assertEqual(
            final["result"],
            {"id": "my-paper", "pages": 2, "chunks": 4, "status": "built"},
        )
        # The gate is released before "done" becomes visible, so the next
        # upload starts immediately.
        status, payload = self.post_upload(port, "other.pdf", b"%PDF-1.7\ny\n")
        self.assertEqual(status, 202)
        self.assertEqual(self.wait_upload(port, payload["job"])["state"], "done")

    def test_cancel_stops_indexing_and_removes_the_saved_copy(self) -> None:
        def add(path: Path, progress=None):
            for done in range(1, 201):
                progress(done, 200)
                time.sleep(0.02)
            return SimpleNamespace(doc_id="slow-paper", page_count=3), 200, "built"

        port, uploads = self.upload_server(add)
        status, payload = self.post_upload(port, "slow.pdf", b"%PDF-1.7\nslow\n")
        self.assertEqual(status, 202)
        job = payload["job"]

        # Wait until indexing has actually started (first batch reported).
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            _, snapshot = self.get_json(port, f"/api/upload/status?job={job}")
            if snapshot.get("done", 0) >= 1:
                break
            time.sleep(0.01)

        status, cancelled = self.post_json(port, "/api/upload/cancel", {"job": job})
        self.assertEqual(status, 200)
        self.assertEqual(cancelled["job"], job)
        self.assertEqual(cancelled["state"], "running")
        self.assertTrue(cancelled["cancelling"])

        final = self.wait_upload(port, job, timeout=5)
        self.assertEqual(final["state"], "cancelled")
        self.assertIsNone(final["result"])
        self.assertEqual(list(uploads.iterdir()), [])

        # Cancelling a finished job is a harmless no-op.
        status, again = self.post_json(port, "/api/upload/cancel", {"job": job})
        self.assertEqual(status, 200)
        self.assertEqual(again["state"], "cancelled")
        status, missing = self.post_json(port, "/api/upload/cancel", {"job": "nope"})
        self.assertEqual(status, 404)
        self.assertIn("no such upload job", missing["error"])

    def test_upload_refuses_a_non_pdf_and_removes_a_failed_copy(self) -> None:
        def add(path: Path, progress=None):
            raise LibraryError("no extractable text")

        port, uploads = self.upload_server(add)
        status, payload = self.post_upload(port, "notes.pdf", b"not a pdf")
        self.assertEqual(status, 415)
        self.assertIn("not a PDF", payload["error"])

        status, payload = self.post_upload(port, "notes.pdf", b"%PDF-1.7\nempty\n")
        self.assertEqual(status, 202)
        final = self.wait_upload(port, payload["job"])
        self.assertEqual(final["state"], "error")
        self.assertIn("extractable text", final["error"])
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

    # -- request hardening ----------------------------------------------

    def test_host_header_must_name_loopback(self) -> None:
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        connection.request("GET", "/api/health", headers={"Host": "evil.example"})
        response = connection.getresponse()
        self.assertEqual(response.status, 403)
        response.read()
        connection.close()

    def test_ask_requires_json_and_a_small_body(self) -> None:
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        connection.request(
            "POST", "/api/ask", body=b"question=hi",
            headers={"Content-Type": "text/plain"},
        )
        response = connection.getresponse()
        self.assertEqual(response.status, 415)
        response.read()
        connection.close()

        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        with mock.patch("src.server.MAX_JSON", 20):
            connection.request(
                "POST",
                "/api/ask",
                body=b'{"question":"' + b"x" * 40 + b'"}',
                headers={"Content-Type": "application/json"},
            )
            response = connection.getresponse()
            self.assertEqual(response.status, 413)
            response.read()
        connection.close()

    def test_token_is_injected_into_the_page_and_required_on_posts(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            dist = Path(tmp)
            (dist / "index.html").write_text(
                "<html><head></head><body>hi</body></html>", encoding="utf-8"
            )
            api = Api(
                session_factory=FakeSession,
                overview=lambda: [],
                load=lambda: SimpleNamespace(),
            )
            httpd = serve(api, port=0, static_dir=dist, token="secret")
            thread = threading.Thread(target=httpd.serve_forever, daemon=True)
            thread.start()
            self.addCleanup(httpd.server_close)
            self.addCleanup(httpd.shutdown)
            port = httpd.server_address[1]

            connection = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
            connection.request("GET", "/")
            response = connection.getresponse()
            page = response.read().decode()
            self.assertIn('name="api-token" content="secret"', page)
            connection.close()

            body = json.dumps({"question": "hi", "session": "s"}).encode()
            connection = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
            connection.request(
                "POST", "/api/ask", body=body,
                headers={"Content-Type": "application/json"},
            )
            response = connection.getresponse()
            self.assertEqual(response.status, 403)
            response.read()
            connection.close()

            connection = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
            connection.request(
                "POST", "/api/ask", body=body,
                headers={
                    "Content-Type": "application/json",
                    "X-API-Token": "secret",
                },
            )
            response = connection.getresponse()
            self.assertEqual(response.status, 200)
            response.read()
            connection.close()

    def test_a_client_hangup_is_not_logged_as_an_error(self) -> None:
        httpd = serve(Api(overview=lambda: []), port=0, static_dir=None)
        self.addCleanup(httpd.server_close)

        with mock.patch("src.server.log.exception") as logged:
            try:
                raise ConnectionResetError("client went away")
            except ConnectionResetError:
                httpd.handle_error(None, ("127.0.0.1", 9999))
            logged.assert_not_called()

            try:
                raise ValueError("a real bug")
            except ValueError:
                httpd.handle_error(None, ("127.0.0.1", 9999))
            logged.assert_called_once()

    def test_cors_is_only_for_an_allowed_dev_origin(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "index.html").write_text("<h1>hi</h1>", encoding="utf-8")
            httpd = serve(
                Api(overview=lambda: []),
                port=0,
                static_dir=Path(tmp),
                origins=("http://127.0.0.1:5173",),
            )
            thread = threading.Thread(target=httpd.serve_forever, daemon=True)
            thread.start()
            self.addCleanup(httpd.server_close)
            self.addCleanup(httpd.shutdown)
            port = httpd.server_address[1]

            connection = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
            connection.request(
                "GET",
                "/api/health",
                headers={"Origin": "http://127.0.0.1:5173"},
            )
            response = connection.getresponse()
            self.assertEqual(
                response.getheader("Access-Control-Allow-Origin"),
                "http://127.0.0.1:5173",
            )
            response.read()

            connection.request(
                "GET", "/api/health", headers={"Origin": "https://evil.example"}
            )
            response = connection.getresponse()
            self.assertIsNone(response.getheader("Access-Control-Allow-Origin"))
            response.read()
            connection.close()

    # -- removal ---------------------------------------------------------

    def test_remove_deletes_the_saved_copy_only(self) -> None:
        uploads = tempfile.TemporaryDirectory()
        self.addCleanup(uploads.cleanup)
        original = tempfile.TemporaryDirectory()
        self.addCleanup(original.cleanup)
        inside = Path(uploads.name) / "paper.pdf"
        inside.write_bytes(b"%PDF-1.7\n")
        outside = Path(original.name) / "original.pdf"
        outside.write_bytes(b"%PDF-1.7\n")
        removed = []
        api = Api(
            overview=lambda: [],
            remove=lambda doc_id: removed.append(doc_id) or doc_id,
            uploads=lambda: Path(uploads.name),
            load=lambda: SimpleNamespace(),
        )

        with mock.patch(
            "src.server.library.read_registry",
            return_value={"paper": {"path": str(inside)}},
        ):
            self.assertEqual(api.remove("paper"), {"id": "paper", "removed": True})
        self.assertFalse(inside.exists())
        self.assertEqual(removed, ["paper"])

        with mock.patch(
            "src.server.library.read_registry",
            return_value={"paper": {"path": str(outside)}},
        ):
            api.remove("paper")
        self.assertTrue(outside.exists())

    def test_remove_refuses_a_demo_document(self) -> None:
        def remove(doc_id):
            raise LibraryError(f"{doc_id!r} was not added through src.library")

        api = Api(
            overview=lambda: [],
            remove=remove,
            uploads=lambda: "/nowhere",
        )
        with self.assertRaises(ApiError) as caught:
            api.remove("ostep-cpu-intro")
        self.assertIn("was not added", str(caught.exception))

    def test_remove_endpoint_reports_the_refusal(self) -> None:
        def remove(doc_id):
            raise LibraryError("that is a bundled document")

        api = Api(overview=lambda: [], remove=remove, uploads=lambda: "/nowhere")
        httpd = serve(api, port=0, static_dir=None)
        thread = threading.Thread(target=httpd.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(httpd.server_close)
        self.addCleanup(httpd.shutdown)
        connection = http.client.HTTPConnection(
            "127.0.0.1", httpd.server_address[1], timeout=10
        )
        connection.request("DELETE", "/api/documents?doc=ostep-cpu-intro")
        response = connection.getresponse()
        payload = json.loads(response.read())
        self.assertEqual(response.status, 400)
        self.assertIn("bundled", payload["error"])
        connection.close()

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


class ClientGoneTest(unittest.TestCase):
    """Stop must cancel generation, not be reported as a failed question."""

    def setUp(self) -> None:
        self.api = Api(
            session_factory=FakeSession,
            overview=lambda: [{"id": "doc-a", "pages": 3}],
            suggestions=lambda: [],
            load=lambda: SimpleNamespace(documents=lambda: {}),
        )

    def test_a_write_failure_stops_the_stream_instead_of_erroring(self) -> None:
        emitted = []

        def emit(event: dict) -> None:
            emitted.append(event)
            raise ClientGone()

        with self.assertRaises(ClientGone):
            self.api.ask(session_id="s", question="q", doc_id=None, emit=emit)

        # The first piece went out; the second was never generated, and no
        # "error" event was faked for a reader that had already left.
        self.assertEqual(emitted, [{"type": "piece", "text": "Half "}])


if __name__ == "__main__":
    unittest.main()
