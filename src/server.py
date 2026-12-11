"""Local HTTP API and static host for the React desktop window.

The window is a browser view (Edge WebView2 through pywebview), so the React
front end cannot import Python. This module is the seam: four JSON endpoints and
one streaming endpoint that drives the same ``ChatSession`` the terminal uses.

    python -m src.server                 # serve web/dist on 127.0.0.1:8765
    python -m src.server --port 8765

Why stdlib: the API is one process on loopback with no authentication needs.
FastAPI would add a dependency and a second server model for no capability the
window uses. The streaming reply is newline-delimited JSON, which ``fetch``
reads with a ``ReadableStream`` and the browser displays piece by piece.
"""

from __future__ import annotations

import argparse
import json
import mimetypes
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, unquote, urlparse

from src import embed, library, paths
from src.chat import ChatSession
from src.loader import PdfError
from src.pageimage import PageImageError, document_path, render_page
from src.search import SearchError, load_index
from src.suggestions import sample_questions

DEFAULT_PORT = 8765
WEB_DIST = paths.web_dist()
MAX_UPLOAD = 96 * 1024 * 1024


class ApiError(Exception):
    """A request the API refuses; ``status`` becomes the HTTP code."""

    def __init__(self, message: str, status: int = 400) -> None:
        super().__init__(message)
        self.status = status


def document_overview() -> list[dict]:
    """Indexed documents with the number of distinct pages in the index.

    ``demo`` marks the bundled corpus. Anything in ``library.json`` was added
    from the window (or the CLI) and can be removed without editing the
    manifest; the demo library is not removable from the UI.
    """
    try:
        index = load_index()
    except SearchError:
        return []

    try:
        imported = library.read_registry()
    except library.LibraryError:
        imported = {}

    pages: dict[str, set[int]] = {}
    for record in index.records:
        pages.setdefault(record["doc_id"], set()).add(int(record["page"]))
    return [
        {
            "id": doc_id,
            "pages": len(found),
            "demo": doc_id not in imported,
        }
        for doc_id, found in sorted(pages.items())
    ]


_RESERVED = {
    "CON", "PRN", "AUX", "NUL",
    *(f"COM{n}" for n in range(1, 10)),
    *(f"LPT{n}" for n in range(1, 10)),
}


def _safe_pdf_name(filename: str) -> str:
    """A bare, ordinary .pdf name; browsers can send paths or odd characters."""
    name = (filename or "").replace("\\", "/").rsplit("/", 1)[-1].strip()
    name = "".join(ch for ch in name if ch.isprintable() and ch not in '<>:"|?*')
    if not name.lower().endswith(".pdf"):
        return ""
    stem = name[:-4].strip(" .")[:100] or "upload"
    if stem.upper() in _RESERVED:
        stem = f"{stem}-upload"
    return f"{stem}.pdf"


def _free_name(target: Path) -> Path:
    """Do not overwrite a PDF already sitting in the uploads folder."""
    if not target.exists():
        return target
    for number in range(2, 1000):
        candidate = target.with_name(f"{target.stem} ({number}).pdf")
        if not candidate.exists():
            return candidate
    raise ApiError("too many uploads with that name", status=409)


def page_url(doc_id: str, page: int) -> str:
    return f"/api/page?doc={quote(doc_id)}&page={int(page)}"


def thumb_url(doc_id: str, page: int) -> str:
    """A small render for the source row; the full page is fetched for the pane."""
    return f"{page_url(doc_id, page)}&dpi=40"


class Api:
    """The endpoints, with the pipeline injected so tests need no model."""

    def __init__(
        self,
        *,
        session_factory=ChatSession,
        overview=document_overview,
        suggestions=sample_questions,
        resolve=document_path,
        render=render_page,
        add=library.add_pdf,
        uploads=paths.uploads_dir,
    ) -> None:
        self._session_factory = session_factory
        self._overview = overview
        self._suggestions = suggestions
        self._resolve = resolve
        self._render = render
        self._add = add
        self._uploads = uploads
        self._sessions: dict[str, ChatSession] = {}
        self._lock = threading.Lock()

    # -- reads -----------------------------------------------------------

    def health(self) -> dict:
        return {"ok": True, "documents": len(self._overview())}

    def documents(self) -> list[dict]:
        return self._overview()

    def suggestions(self) -> list[dict]:
        return [
            {"tag": item.tag, "question": item.question, "doc_id": item.doc_id}
            for item in self._suggestions()
        ]

    def upload(self, filename: str, data: bytes) -> dict:
        """Save a browser upload and index it beside the demo library.

        The file is stored under ``index/uploads`` before it is embedded, because
        ``add_pdf`` records the path it was given and page rendering reopens that
        path later. Nothing in the demo corpus is touched: ``add_pdf`` only adds
        a chunk file and a registry entry.
        """
        if not data:
            raise ApiError("the uploaded file is empty", status=400)
        if b"%PDF-" not in data[:1024]:
            raise ApiError("that file is not a PDF", status=415)

        name = _safe_pdf_name(filename)
        if not name:
            raise ApiError("the upload needs a .pdf filename", status=400)

        uploads = paths.ensure(Path(self._uploads()))
        target = _free_name(uploads / name)
        target.write_bytes(data)
        try:
            document, chunks, status = self._add(target)
        except (library.LibraryError, PdfError, embed.EmbedError) as exc:
            target.unlink(missing_ok=True)
            raise ApiError(str(exc), status=400) from exc

        return {
            "id": document.doc_id,
            "pages": document.page_count,
            "chunks": chunks,
            "status": status,
        }

    def page(self, doc_id: str, page: int, dpi: int | None = None) -> bytes:
        try:
            pdf = self._resolve(doc_id)
            if dpi is None:
                rendered = self._render(pdf, page, doc_id=doc_id)
            else:
                rendered = self._render(pdf, page, doc_id=doc_id, dpi=dpi)
            return Path(rendered.path).read_bytes()
        except PageImageError as exc:
            raise ApiError(str(exc), status=404) from exc

    # -- the conversation ------------------------------------------------

    def session(self, session_id: str | None, doc_id: str | None):
        """One ``ChatSession`` per browser tab, so follow-ups keep their turns."""
        key = session_id or "default"
        with self._lock:
            session = self._sessions.get(key)
            if session is None:
                session = self._session_factory(doc_id=doc_id)
                self._sessions[key] = session
            else:
                session.doc_id = doc_id or None
        return session

    def ask(
        self,
        *,
        session_id: str | None,
        question: str,
        doc_id: str | None,
        emit,
    ) -> None:
        """Run one question, reporting pieces, the answer and each page URL.

        ``emit`` is called from this thread only; the HTTP handler turns each
        dict into one NDJSON line, so the browser paints text as it arrives.
        """
        question = (question or "").strip()
        if not question:
            raise ApiError("the question is empty", status=422)

        session = self.session(session_id, doc_id)
        try:
            answer = session.ask(
                question,
                on_text=lambda piece: emit({"type": "piece", "text": piece}),
            )
        except Exception as exc:  # surfaced as an event, never a dead socket
            emit({"type": "error", "message": f"{type(exc).__name__}: {exc}"})
            return

        emit(
            {
                "type": "answer",
                "text": answer.text,
                "model": answer.model,
                "sources": [
                    {
                        "marker": source.marker,
                        "doc_id": source.doc_id,
                        "page": int(source.page),
                        "thumb": thumb_url(source.doc_id, int(source.page)),
                    }
                    for source in answer.sources
                ],
            }
        )
        for source in answer.sources:
            emit(
                {
                    "type": "page",
                    "doc_id": source.doc_id,
                    "page": int(source.page),
                    "url": page_url(source.doc_id, int(source.page)),
                }
            )


def make_handler(api: Api, static_dir: Path | None = None):
    class Handler(BaseHTTPRequestHandler):
        server_version = "capstone-rag/0.2"
        # HTTP/1.0 makes browsers ignore Transfer-Encoding: chunked, so the hex
        # chunk length leaked into the NDJSON body. The stream is chunked by
        # hand below, which requires 1.1.
        protocol_version = "HTTP/1.1"

        def log_message(self, fmt, *args) -> None:  # quiet loopback server
            pass

        # -- helpers -----------------------------------------------------

        def _cors(self) -> None:
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Headers", "content-type")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")

        def _json(self, payload, status: int = 200) -> None:
            body = json.dumps(payload).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self._cors()
            self.end_headers()
            self.wfile.write(body)

        def _not_found(self, message: str = "not found") -> None:
            self._json({"error": message}, status=404)

        # -- routes ------------------------------------------------------

        def do_OPTIONS(self) -> None:  # noqa: N802 - BaseHTTPRequestHandler API
            self.send_response(204)
            self._cors()
            self.end_headers()

        def do_GET(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            path = parsed.path

            try:
                if path == "/api/health":
                    self._json(api.health())
                    return
                if path == "/api/documents":
                    self._json(api.documents())
                    return
                if path == "/api/suggestions":
                    self._json(api.suggestions())
                    return
                if path == "/api/page":
                    query = parse_qs(parsed.query)
                    doc_id = (query.get("doc") or [""])[0]
                    raw_page = (query.get("page") or [""])[0]
                    raw_dpi = (query.get("dpi") or [""])[0]
                    if not doc_id or not raw_page.isdigit():
                        raise ApiError("doc and a numeric page are required")
                    if raw_dpi and not raw_dpi.isdigit():
                        raise ApiError("dpi must be a number")
                    data = api.page(
                        doc_id,
                        int(raw_page),
                        int(raw_dpi) if raw_dpi else None,
                    )
                    self.send_response(200)
                    self.send_header("Content-Type", "image/png")
                    self.send_header("Content-Length", str(len(data)))
                    self.send_header("Cache-Control", "no-cache")
                    self._cors()
                    self.end_headers()
                    self.wfile.write(data)
                    return
            except ApiError as exc:
                self._json({"error": str(exc)}, status=exc.status)
                return

            self._static(path)

        def do_POST(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            if parsed.path == "/api/upload":
                self._upload(parsed)
                return
            if parsed.path != "/api/ask":
                self._not_found()
                return

            try:
                length = int(self.headers.get("Content-Length") or 0)
                payload = json.loads(self.rfile.read(length) or b"{}")
                if not isinstance(payload, dict):
                    raise ApiError("body must be a JSON object")
            except (ValueError, ApiError) as exc:
                self._json({"error": f"bad JSON body: {exc}"}, status=400)
                return

            self.send_response(200)
            self.send_header("Content-Type", "application/x-ndjson; charset=utf-8")
            self.send_header("Cache-Control", "no-cache")
            self.send_header("Transfer-Encoding", "chunked")
            self._cors()
            self.end_headers()

            def emit(event: dict) -> None:
                data = (json.dumps(event) + "\n").encode("utf-8")
                try:
                    self.wfile.write(f"{len(data):X}\r\n".encode("ascii"))
                    self.wfile.write(data)
                    self.wfile.write(b"\r\n")
                    self.wfile.flush()
                except (BrokenPipeError, ConnectionResetError):
                    pass

            try:
                api.ask(
                    session_id=payload.get("session"),
                    question=str(payload.get("question") or ""),
                    doc_id=payload.get("doc") or None,
                    emit=emit,
                )
            except ApiError as exc:
                emit({"type": "error", "message": str(exc)})
            except Exception as exc:  # a bug in the handler still ends the stream
                emit({"type": "error", "message": f"{type(exc).__name__}: {exc}"})
            finally:
                try:
                    self.wfile.write(b"0\r\n\r\n")
                    self.wfile.flush()
                except (BrokenPipeError, ConnectionResetError):
                    pass

        def _upload(self, parsed) -> None:
            query = parse_qs(parsed.query)
            name = (query.get("name") or ["upload.pdf"])[0]
            try:
                length = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                length = 0
            if length <= 0:
                self._json({"error": "the uploaded file is empty"}, status=400)
                return
            if length > MAX_UPLOAD:
                # The body is not read, so this connection cannot be reused.
                self.close_connection = True
                self._json(
                    {"error": "that PDF is larger than 96 MB"}, status=413
                )
                return

            data = self.rfile.read(length)
            if len(data) != length:
                self.close_connection = True
                self._json({"error": "the upload was cut short"}, status=400)
                return

            try:
                payload = api.upload(name, data)
            except ApiError as exc:
                self._json({"error": str(exc)}, status=exc.status)
                return
            self._json(payload, status=201)

        def _static(self, path: str) -> None:
            if static_dir is None:
                self._json(
                    {"error": "web/dist is not built; run npm run build in web/"},
                    status=404,
                )
                return

            relative = unquote(path).lstrip("/") or "index.html"
            target = (static_dir / relative).resolve()
            if static_dir.resolve() not in target.parents and target != static_dir.resolve():
                self._json({"error": "forbidden"}, status=403)
                return
            if target.is_dir():
                target = target / "index.html"
            if not target.exists():
                self._not_found()
                return

            data = target.read_bytes()
            content_type = mimetypes.guess_type(str(target))[0] or "application/octet-stream"
            if target.suffix in (".html", ".js", ".css"):
                content_type += "; charset=utf-8"
            self.send_response(200)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-cache")
            self._cors()
            self.end_headers()
            self.wfile.write(data)

    return Handler


def serve(
    api: Api | None = None,
    *,
    port: int = DEFAULT_PORT,
    host: str = "127.0.0.1",
    static_dir: Path | None = WEB_DIST,
) -> ThreadingHTTPServer:
    """Bind the server without blocking; the caller runs ``serve_forever``."""
    handler = make_handler(api or Api(), static_dir)
    return ThreadingHTTPServer((host, port), handler)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Serve the RAG API and web build.")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument(
        "--no-static",
        action="store_true",
        help="API only, for a Vite dev server with a proxy",
    )
    args = parser.parse_args(argv)

    server = serve(port=args.port, static_dir=None if args.no_static else WEB_DIST)
    host, port = server.server_address[:2]
    print(f"Serving on http://{host}:{port}/  (Ctrl+C to stop)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
