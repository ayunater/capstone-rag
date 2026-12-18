"""Local model routes pixeloPDF can talk to over an OpenAI-compatible API.

LM Studio stays the default and the measured route. Ollama, OpenVINO Model
Server and a generic OpenAI-compatible server are optional: each keeps the same
base-URL + model-id shape, so the transport, retrieval cache and UI validation
stay one path. Provider metadata lives here so error text, Setup/Settings hints
and the API expose the same labels instead of scattering "LM Studio" strings.
"""

from __future__ import annotations

DEFAULT_PROVIDER = "lmstudio"

PROVIDERS: dict[str, dict[str, object]] = {
    "lmstudio": {
        "id": "lmstudio",
        "label": "LM Studio",
        "short_label": "LM Studio",
        "base_url": "http://127.0.0.1:1234/v1",
        "embed_model": "text-embedding-nomic-embed-text-v1.5",
        "answer_model": "qwen3.5-4b",
        "section_hint": "the local server both models use",
        "test_title": "Ask LM Studio which models are available",
        "test_label": "Test LM Studio",
        "answer_hint": (
            "The installed default is qwen3.5-4b. The id must match the model "
            "list in LM Studio, and a different model must be downloaded first."
        ),
        "embed_hint": (
            "Default text-embedding-nomic-embed-text-v1.5 (768 dimensions). "
            "The saved vectors record this model name; rebuild the text index "
            "after changing it."
        ),
        "base_url_hint": (
            "Default http://127.0.0.1:1234/v1. Start the server from "
            "Developer -> Local Server. Changing this does not copy any model."
        ),
        "start_hint": (
            "Start the LM Studio local server (Developer -> Local Server), "
            "then check again."
        ),
        "missing_hint": (
            "Download the missing model in LM Studio (My Models), then "
            "check again."
        ),
        "note": "LM Studio serves both models from one local OpenAI-compatible endpoint.",
        # LM Studio and Ollama both understand this flag to disable reasoning.
        "reasoning_effort": True,
    },
    "ollama": {
        "id": "ollama",
        "label": "Ollama",
        "short_label": "Ollama",
        "base_url": "http://127.0.0.1:11434/v1",
        "embed_model": "nomic-embed-text",
        "answer_model": "qwen3.5:4b",
        "section_hint": "Ollama's OpenAI-compatible endpoint",
        "test_title": "Ask Ollama which models are available",
        "test_label": "Test Ollama",
        "answer_hint": (
            "Use the Ollama tag, e.g. qwen3.5:4b. Run `ollama list` in a "
            "terminal to see downloaded tags."
        ),
        "embed_hint": (
            "Use the Ollama tag, e.g. nomic-embed-text. The saved vectors "
            "record this model name; rebuild the text index after changing it."
        ),
        "base_url_hint": (
            "Default http://127.0.0.1:11434/v1. Start Ollama with `ollama serve` "
            "or the tray app. Context length is an Ollama model setting, not a "
            "per-request option."
        ),
        "start_hint": "Start Ollama (`ollama serve` or the Ollama app), then check again.",
        "missing_hint": (
            "Pull the missing model in a terminal (`ollama pull <model>`), "
            "then check again."
        ),
        "note": (
            "Ollama's /v1 compatibility API serves models, embeddings and chat. "
            "Model names must be exact Ollama tags."
        ),
        "reasoning_effort": True,
    },
    "openvino": {
        "id": "openvino",
        "label": "OpenVINO Model Server",
        "short_label": "OpenVINO",
        "base_url": "http://127.0.0.1:8000/v3",
        "embed_model": None,
        "answer_model": None,
        "section_hint": "OpenVINO Model Server's OpenAI-compatible endpoint",
        "test_title": "Ask OpenVINO Model Server which models are available",
        "test_label": "Test OpenVINO",
        "answer_hint": (
            "Use the model name from your OVMS config.json; the Test button "
            "lists the exact ids the server exposes."
        ),
        "embed_hint": (
            "Use the embedding model name from OVMS. The saved vectors record "
            "this model name; rebuild the text index after changing it."
        ),
        "base_url_hint": (
            "Default http://127.0.0.1:8000/v3 (OVMS OpenAI-compatible API). "
            "Model names come from OVMS config.json."
        ),
        "start_hint": (
            "Start OpenVINO Model Server with your models/config.json, "
            "then check again."
        ),
        "missing_hint": (
            "Load the missing model in the OVMS config.json, then check again."
        ),
        "note": (
            "OpenVINO Model Server exposes OpenAI-compatible endpoints under "
            "/v3. Model ids are whatever names your OVMS config.json defines."
        ),
        # OVMS accepts standard OpenAI payloads, but reasoning_effort is not
        # documented for every served model, so leave it out for compatibility.
        "reasoning_effort": False,
    },
    "openai": {
        "id": "openai",
        "label": "OpenAI-compatible server",
        "short_label": "OpenAI API",
        "base_url": "http://127.0.0.1:8000/v1",
        "embed_model": None,
        "answer_model": None,
        "section_hint": "a custom OpenAI-compatible endpoint",
        "test_title": "Ask this OpenAI-compatible server which models are available",
        "test_label": "Test server",
        "answer_hint": (
            "Use the exact model id reported by your server's /models endpoint."
        ),
        "embed_hint": (
            "Use the embedding model id reported by your server. The saved "
            "vectors record this model name; rebuild the text index after "
            "changing it."
        ),
        "base_url_hint": (
            "Base URL of a local OpenAI-compatible server exposing /models, "
            "/embeddings and /chat/completions under this prefix."
        ),
        "start_hint": "Start your OpenAI-compatible server, then check again.",
        "missing_hint": "Load the missing model on the server, then check again.",
        "note": (
            "Any local OpenAI-compatible server works. Model ids and context "
            "limits are defined by that server."
        ),
        # Generic servers may reject an optional reasoning_effort field.
        "reasoning_effort": False,
    },
}


def ids() -> tuple[str, ...]:
    return tuple(PROVIDERS)


def get(provider: str | None) -> dict[str, object]:
    """Metadata for ``provider``, falling back to the default for old files."""
    return PROVIDERS.get(str(provider or "").strip().lower(), PROVIDERS[DEFAULT_PROVIDER])


def label(provider: str | None) -> str:
    return str(get(provider)["label"])


def short_label(provider: str | None) -> str:
    return str(get(provider)["short_label"])


def supports_reasoning_effort(provider: str | None) -> bool:
    return bool(get(provider)["reasoning_effort"])


def choices() -> list[dict[str, object]]:
    """Provider metadata for the Settings page."""
    return [dict(PROVIDERS[key]) for key in ids()]
