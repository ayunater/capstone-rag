"""One place that talks to the local Ollama HTTP API.

Embedding and answering both need the base URL from settings, a timeout, and an
error a human can act on. Keeping that in one module stops the two paths from
drifting, and gives the UI a single thing to health-check.

Ollama runs on this machine, so "unavailable" usually means the server is
stopped or a model runner dropped a request, not a network outage.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request


class OllamaError(Exception):
    """Anything that stops a model call, with a message meant for a human."""


class OllamaUnavailable(OllamaError):
    """The server or its runner dropped the request; retrying may work."""


def looks_transient(detail: str) -> bool:
    text = detail.lower()
    return any(
        marker in text
        for marker in ("connection", "reset", "closed", "eof", "device lost", "broken pipe")
    )


def post_json(url: str, payload: dict, timeout: float) -> dict:
    body = json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(
        url,
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace").strip()
        message = f"{url} returned HTTP {exc.code}: {detail[:300]}"
        if exc.code >= 500 or looks_transient(detail):
            raise OllamaUnavailable(message) from exc
        raise OllamaError(message) from exc
    except urllib.error.URLError as exc:
        raise OllamaUnavailable(
            f"cannot reach Ollama at {url} ({exc.reason}). Is `ollama serve` running?"
        ) from exc
    except json.JSONDecodeError as exc:
        raise OllamaError(f"{url} returned something that is not JSON: {exc}") from exc


def list_models(base_url: str, timeout: float = 3.0) -> list[str]:
    """The model names Ollama has locally, for the Settings test button.

    A missing server or a non-JSON reply becomes an ``OllamaError`` with the
    same human-readable style as the chat path, so the UI has one error shape.
    """
    url = f"{base_url.rstrip('/')}/api/tags"
    try:
        with urllib.request.urlopen(url, timeout=timeout) as response:
            payload = json.loads(response.read() or b"{}")
    except urllib.error.HTTPError as exc:
        raise OllamaError(f"{url} returned HTTP {exc.code}") from exc
    except urllib.error.URLError as exc:
        raise OllamaUnavailable(
            f"cannot reach Ollama at {url} ({exc.reason}). Is `ollama serve` running?"
        ) from exc
    except json.JSONDecodeError as exc:
        raise OllamaError(f"{url} returned something that is not JSON: {exc}") from exc

    names = []
    for item in payload.get("models", []) if isinstance(payload, dict) else []:
        if isinstance(item, dict):
            name = item.get("name") or item.get("model")
            if isinstance(name, str) and name:
                names.append(name)
    return sorted(set(names))


def chat(
    messages: list[dict],
    *,
    model: str,
    base_url: str,
    timeout: float,
    options: dict | None = None,
    think: bool = False,
) -> str:
    """One non-streaming chat completion; returns the reply text only.

    ``think=False`` matters for the 4B Qwen model: its reasoning trace is
    returned separately and costs seconds, neither of which a grounded answer
    needs. The reply content is unaffected.
    """
    payload: dict = {
        "model": model,
        "messages": messages,
        "stream": False,
        "think": think,
    }
    if options:
        payload["options"] = options

    reply = post_json(f"{base_url.rstrip('/')}/api/chat", payload, timeout)
    message = reply.get("message")
    content = message.get("content") if isinstance(message, dict) else None
    if not isinstance(content, str) or not content.strip():
        raise OllamaError(f"{model!r} returned an empty reply")
    return content.strip()


def chat_stream(
    messages: list[dict],
    *,
    model: str,
    base_url: str,
    timeout: float,
    options: dict | None = None,
    think: bool = False,
):
    """Yield reply text as it arrives, one piece at a time.

    Ollama answers a streaming request with one JSON object per line; each
    carries the next piece of the message. The first piece arrives after the
    prompt is processed, which is why the cursor still pauses before the text
    starts even though the wait after that is visible.

    Errors use the same mapping as :func:`post_json`: a dropped runner is
    retryable, a bad request is not.
    """
    payload: dict = {
        "model": model,
        "messages": messages,
        "stream": True,
        "think": think,
    }
    if options:
        payload["options"] = options

    url = f"{base_url.rstrip('/')}/api/chat"
    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            for raw in response:
                line = raw.decode("utf-8", "replace").strip()
                if not line:
                    continue
                try:
                    event = json.loads(line)
                except json.JSONDecodeError as exc:
                    raise OllamaError(
                        f"{url} streamed a line that is not JSON: {exc}"
                    ) from exc

                detail = event.get("error")
                if detail:
                    message = f"{url} returned an error: {str(detail)[:300]}"
                    if looks_transient(str(detail)):
                        raise OllamaUnavailable(message)
                    raise OllamaError(message)

                piece = (event.get("message") or {}).get("content")
                if isinstance(piece, str) and piece:
                    yield piece
                if event.get("done"):
                    break
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace").strip()
        message = f"{url} returned HTTP {exc.code}: {detail[:300]}"
        if exc.code >= 500 or looks_transient(detail):
            raise OllamaUnavailable(message) from exc
        raise OllamaError(message) from exc
    except urllib.error.URLError as exc:
        raise OllamaUnavailable(
            f"cannot reach Ollama at {url} ({exc.reason}). Is `ollama serve` running?"
        ) from exc
