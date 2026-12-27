"""Text cleanup helpers shared by the live and demo engines."""

from __future__ import annotations

import re


TOOL_CALL_PATTERN = re.compile(r"\[TOOL_CALL:[^\]]+\]", re.IGNORECASE | re.DOTALL)


def strip_tool_calls(text: str) -> str:
    """Remove textual tool-call markup that should never reach the report."""

    return TOOL_CALL_PATTERN.sub("", text or "")


def clean_model_text(text: str) -> str:
    """Collapse accidental tool-call markup and surrounding whitespace."""

    return strip_tool_calls(text or "").strip()

