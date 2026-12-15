"""One place that talks to the local LM Studio server.

LM Studio serves an OpenAI-compatible API, so this module speaks that shape and
nothing else: ``GET /v1/models``, ``POST /v1/embeddings`` and
``POST /v1/chat/completions``. Embedding and answering both need the base URL
from settings, a timeout, and an error a human can act on. Keeping that in one
module stops the two paths from drifting and gives the UI one thing to check.

The server runs on this machine. "Unavailable" therefore usually means LM Studio
is closed, its local server is stopped, or the selected model is not loaded yet,
not a network outage. The error text says which of those to check.

LM Studio's chat template can keep a reasoning model thinking before it writes a
single answer token. We ask for ``reasoning_effort: "none"`` by default because a
grounded answer needs the sources, not the trace, and thinking costs seconds on
every question. ``think=True`` leaves the provider's default in place.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request


class LLMError(Exception):
    """Anything that stops a model call, with a message meant for a human."""


class LLMUnavailable(LLMError):
    """The server dropped the request or is not listening; retrying may work."""


def looks_transient(detail: str) -> bool:
    text = detail.lower()
    return any(
        marker in text
        for marker in ("connection", "reset", "closed", "eof", "device lost", "broken pipe")
    )


def _unreachable(base_url: str, reason: object) -> LLMUnavailable:
    if isinstance(reason, TimeoutError):
        return _timed_out(base_url, 0)
    return LLMUnavailable(
        f"cannot reach LM Studio at {base_url} ({reason})."
    )


def _timed_out(url: str, timeout: float) -> LLMUnavailable:
    """A read that ran past the setting, said in the words of the setting.

    socket timeouts surface either raw or wrapped in ``URLError``; the UI shows
    this text in the error box, so it names the knob instead of a traceback.
    """
    seconds = f" within {timeout:g} s" if timeout else ""
    return LLMUnavailable(
        f"LM Studio did not finish{seconds} ({url}). "
        "The model may still be loading, or the machine is busy; "
        "raise Request timeout on the Settings page and try again."
    )


def get_json(url: str, timeout: float = 3.0) -> dict:
    """GET one JSON object, with the same error shape as the POST path."""
    try:
        with urllib.request.urlopen(url, timeout=timeout) as response:
            body = response.read()
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace").strip()
        raise LLMError(f"{url} returned HTTP {exc.code}: {detail[:300]}") from exc
    except urllib.error.URLError as exc:
        raise _unreachable(url, exc.reason) from exc
    except TimeoutError as exc:
        raise _timed_out(url, timeout) from exc
    try:
        return json.loads(body or b"{}")
    except json.JSONDecodeError as exc:
        raise LLMError(f"{url} returned something that is not JSON: {exc}") from exc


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
            raise LLMUnavailable(message) from exc
        raise LLMError(message) from exc
    except urllib.error.URLError as exc:
        raise _unreachable(url, exc.reason) from exc
    except TimeoutError as exc:
        raise _timed_out(url, timeout) from exc
    except json.JSONDecodeError as exc:
        raise LLMError(f"{url} returned something that is not JSON: {exc}") from exc


def list_models(base_url: str, timeout: float = 3.0) -> list[str]:
    """The model ids LM Studio has downloaded, for the Test and setup checks.

    A missing server or a non-JSON reply becomes an ``LLMError`` with the same
    human-readable style as the chat path, so the UI has one error shape.
    """
    url = f"{base_url.rstrip('/')}/models"
    payload = get_json(url, timeout=timeout)
    items = payload.get("data", []) if isinstance(payload, dict) else payload
    names = []
    for item in items if isinstance(items, list) else []:
        if isinstance(item, dict):
            name = item.get("id") or item.get("model")
            if isinstance(name, str) and name:
                names.append(name)
    return sorted(set(names))


def _payload(
    messages: list[dict],
    *,
    model: str,
    stream: bool,
    options: dict | None,
    think: bool,
) -> dict:
    # LM Studio takes temperature and output length at the top level, not in an
    # Ollama-style ``options`` bag. ``num_ctx`` is a model-load setting there, so
    # it is deliberately not forwarded per request.
    payload: dict = {
        "model": model,
        "messages": messages,
        "stream": stream,
    }
    if not think:
        payload["reasoning_effort"] = "none"
    if options:
        if "temperature" in options:
            payload["temperature"] = options["temperature"]
        if "num_predict" in options:
            payload["max_tokens"] = options["num_predict"]
    return payload


def chat(
    messages: list[dict],
    *,
    model: str,
    base_url: str,
    timeout: float,
    options: dict | None = None,
    think: bool = False,
) -> str:
    """One non-streaming chat completion; returns the reply text only."""
    reply = post_json(
        f"{base_url.rstrip('/')}/chat/completions",
        _payload(messages, model=model, stream=False, options=options, think=think),
        timeout,
    )
    choices = reply.get("choices")
    message = choices[0].get("message") if isinstance(choices, list) and choices else None
    content = message.get("content") if isinstance(message, dict) else None
    if not isinstance(content, str) or not content.strip():
        raise LLMError(f"{model!r} returned an empty reply")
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

    OpenAI-compatible streaming is Server-Sent Events: each event is a line
    starting ``data:`` and holding one JSON object, and the stream ends with
    ``data: [DONE]``. Reasoning text, when enabled, arrives in
    ``delta.reasoning_content`` and is not part of the answer.

    Errors use the same mapping as :func:`post_json`: a dropped runner is
    retryable, a bad request is not.
    """
    url = f"{base_url.rstrip('/')}/chat/completions"
    request = urllib.request.Request(
        url,
        data=json.dumps(
            _payload(messages, model=model, stream=True, options=options, think=think)
        ).encode("utf-8"),
        headers={"Content-Type": "application/json", "Accept": "text/event-stream"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            for raw in response:
                line = raw.decode("utf-8", "replace").strip()
                if not line.startswith("data:"):
                    continue
                data = line[5:].strip()
                if data == "[DONE]":
                    break
                try:
                    event = json.loads(data)
                except json.JSONDecodeError as exc:
                    raise LLMError(
                        f"{url} streamed a data line that is not JSON: {exc}"
                    ) from exc

                detail = event.get("error")
                if detail:
                    message = f"{url} returned an error: {str(detail)[:300]}"
                    if looks_transient(str(detail)):
                        raise LLMUnavailable(message)
                    raise LLMError(message)

                choices = event.get("choices")
                delta = choices[0].get("delta") if isinstance(choices, list) and choices else None
                piece = delta.get("content") if isinstance(delta, dict) else None
                if isinstance(piece, str) and piece:
                    yield piece
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace").strip()
        message = f"{url} returned HTTP {exc.code}: {detail[:300]}"
        if exc.code >= 500 or looks_transient(detail):
            raise LLMUnavailable(message) from exc
        raise LLMError(message) from exc
    except urllib.error.URLError as exc:
        raise _unreachable(url, exc.reason) from exc
    except TimeoutError as exc:
        raise _timed_out(url, timeout) from exc
