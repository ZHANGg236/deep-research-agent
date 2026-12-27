"""Deterministic NoteTool persistence managed by the research coordinator."""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

logger = logging.getLogger(__name__)


@dataclass
class NoteRecord:
    id: str
    raw: str
    path: str = ""


class ResearchNotes:
    """Thin wrapper around HelloAgents' NoteTool.

    Agents used to be responsible for calling NoteTool, which made persisted
    notes depend on how well a model follows bracketed tool syntax. The
    coordinator now persists critical notes itself, while ToolAwareSimpleAgent
    still reports any optional tool calls through the shared listener.
    """

    def __init__(
        self,
        workspace: str | Path,
        enabled: bool = True,
        *,
        tool: Any | None = None,
        on_call: Callable[[dict[str, Any]], None] | None = None,
    ) -> None:
        self.workspace = Path(workspace)
        self.enabled = enabled
        self._on_call = on_call
        self.tool = tool
        if enabled and self.tool is None:
            from hello_agents.tools.builtin.note_tool import NoteTool

            self.workspace.mkdir(parents=True, exist_ok=True)
            self.tool = NoteTool(workspace=str(self.workspace))

    def _invoke(
        self,
        action: str,
        *,
        caller: str,
        title: str | None = None,
        content: str | None = None,
        note_type: str = "task_state",
        tags: list[str] | None = None,
        note_id: str | None = None,
        task_id: int | None = None,
    ) -> NoteRecord | None:
        if not self.enabled or self.tool is None:
            return None
        params: dict[str, Any] = {"action": action}
        if title is not None:
            params["title"] = title
        if content is not None:
            params["content"] = content
        if action in {"create", "update"}:
            params["note_type"] = note_type
            params["tags"] = tags or ["deep_research"]
        if note_id is not None:
            params["note_id"] = note_id
        try:
            result = str(self.tool.run(params))
        except Exception as exc:  # Notes should never abort the research itself.
            logger.warning("NoteTool %s failed: %s", action, exc)
            return None
        if self._on_call:
            forwarded = dict(params)
            if task_id is not None:
                forwarded["task_id"] = task_id
            self._on_call(
                {
                    "agent_name": caller,
                    "tool_name": "note",
                    "raw_parameters": json.dumps(forwarded, ensure_ascii=False),
                    "parsed_parameters": forwarded,
                    "result": result,
                }
            )
        if result.startswith("❌"):
            return None
        new_id = note_id or self._extract_id(result)
        if not new_id:
            return None
        path = str(self.workspace / f"{new_id}.md")
        return NoteRecord(id=new_id, raw=result, path=path)

    def create(
        self,
        *,
        title: str,
        content: str,
        tags: list[str],
        note_type: str,
        caller: str,
        task_id: int | None = None,
    ) -> NoteRecord | None:
        return self._invoke(
            "create",
            caller=caller,
            title=title,
            content=content,
            tags=tags,
            note_type=note_type,
            task_id=task_id,
        )

    def update(
        self,
        *,
        note_id: str,
        title: str,
        content: str,
        tags: list[str],
        note_type: str,
        caller: str,
        task_id: int | None = None,
    ) -> NoteRecord | None:
        return self._invoke(
            "update",
            caller=caller,
            title=title,
            content=content,
            tags=tags,
            note_type=note_type,
            note_id=note_id,
            task_id=task_id,
        )

    @staticmethod
    def _extract_id(response: str) -> str | None:
        for line in (response or "").splitlines():
            if line.strip().upper().startswith("ID:"):
                value = line.split(":", 1)[1].strip()
                if value:
                    return value
        return None

