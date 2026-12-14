"""The one place that reads and writes ``settings.json``.

Every module and every Settings widget goes through this file, so there is one
format, one set of defaults and one failure behaviour. Readora's ``AppSettings``
makes the same choice for the same reason: two screens each writing their own
``Properties`` object is how settings get lost.

Priority, highest first:

1. **Environment variables** - development, CI, or a one-off demo without
   touching the user's saved settings. A `.env` file in the project is read
   once at import, so it behaves like environment variables without polluting
   the shell; it is git-ignored.
2. **``settings.json``** in the per-user app-data folder (see ``src.paths``).
3. **``DEFAULTS``** below.

The file is read on each ``load()``: it is a few hundred bytes, and it means the
Settings page takes effect without restarting the app. Read once per operation.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

from src import paths

# Values already exported in the shell win; .env only fills the gaps.
load_dotenv(paths.project_root() / ".env", override=False)

# Every key the app understands, with the value used before the user chooses.
DEFAULTS: dict[str, Any] = {
    "provider": "lmstudio",
    "base_url": "http://127.0.0.1:1234/v1",
    "embed_model": "text-embedding-nomic-embed-text-v1.5",
    # The imported 4.2B Qwen3.5 GGUF, as LM Studio lists it.
    "answer_model": "qwen3.5-4b",
    "top_k": 5,
    # Cosine + BM25 fusion with the repeated-term gate (docs/hybrid-ranking.md).
    # `--no-hybrid` or CAPSTONE_RAG_HYBRID=0 restores the cosine-only ranking.
    "hybrid": True,
    # Seconds; a 4B model on CPU can take a while for the first token.
    "request_timeout": 120,
}

# Environment variables are for development overrides, not for secrets: an API
# key must never be written into this file, which is plain text and backed up.
ENV_KEYS: dict[str, str] = {
    "provider": "CAPSTONE_RAG_PROVIDER",
    "base_url": "CAPSTONE_RAG_BASE_URL",
    "embed_model": "CAPSTONE_RAG_EMBED_MODEL",
    "answer_model": "CAPSTONE_RAG_ANSWER_MODEL",
    "top_k": "CAPSTONE_RAG_TOP_K",
    "hybrid": "CAPSTONE_RAG_HYBRID",
    "request_timeout": "CAPSTONE_RAG_REQUEST_TIMEOUT",
}

_MISSING = object()


def _coerce(value: Any, default: Any) -> Any:
    """Turn an environment string into the type its default has.

    ``bool`` is checked before ``int`` because ``bool`` is a subclass of ``int``.
    """
    if isinstance(default, bool):
        if isinstance(value, str):
            lowered = value.strip().lower()
            if lowered in {"1", "true", "yes", "on"}:
                return True
            if lowered in {"0", "false", "no", "off"}:
                return False
            raise ValueError(f"not a boolean: {value!r}")
        return bool(value)
    if isinstance(default, int):
        return int(str(value).strip())
    if isinstance(default, float):
        return float(str(value).strip())
    return str(value).strip()


def _quarantine(path: Path) -> None:
    """Keep a corrupt file for inspection instead of silently overwriting it."""
    try:
        os.replace(path, path.with_name(path.name + ".bad"))
    except OSError:
        pass


def _read_file() -> dict[str, Any]:
    path = paths.settings_file()
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        _quarantine(path)
        return {}
    return raw if isinstance(raw, dict) else {}


def load() -> dict[str, Any]:
    """Defaults, then the file, then environment overrides."""
    values: dict[str, Any] = dict(DEFAULTS)
    values.update(_read_file())

    for key, env_name in ENV_KEYS.items():
        raw = os.environ.get(env_name)
        if raw is None or raw == "":
            continue
        try:
            values[key] = _coerce(raw, DEFAULTS[key])
        except (TypeError, ValueError):
            # A typo in a shell variable must not stop the app from starting.
            continue
    return values


def get(key: str, default: Any = _MISSING) -> Any:
    """One value, with the same precedence as ``load()``."""
    values = load()
    if key in values:
        return values[key]
    if default is _MISSING:
        raise KeyError(f"unknown setting {key!r}; known: {', '.join(sorted(DEFAULTS))}")
    return default


def save(changes: dict[str, Any]) -> dict[str, Any]:
    """Merge ``changes`` into the file atomically and return the new values.

    Keys this version does not know about are preserved, so a newer UI can add
    one without an older module erasing it on the next save.
    """
    current = _read_file()
    current.update(changes)

    path = paths.settings_file()
    paths.ensure(path.parent)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(
        json.dumps(current, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    os.replace(temporary, path)
    return load()
