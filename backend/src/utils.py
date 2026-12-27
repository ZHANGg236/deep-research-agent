"""Small shared helpers."""

from __future__ import annotations

from typing import Any

CHARS_PER_TOKEN = 4


def get_config_value(value: Any) -> str:
    """Return an enum's value (or a plain string) as a string."""

    return value if isinstance(value, str) else str(value.value)


def strip_thinking_tokens(text: str) -> str:
    """Remove complete ``<think>`` blocks from a model response."""

    cleaned = text or ""
    while "<think>" in cleaned and "</think>" in cleaned:
        start = cleaned.find("<think>")
        end = cleaned.find("</think>", start)
        if end == -1:
            break
        cleaned = cleaned[:start] + cleaned[end + len("</think>") :]
    return cleaned

