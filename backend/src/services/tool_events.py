"""Collect tool calls (including coordinator-driven NoteTool writes) for SSE."""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from pathlib import Path
from threading import Lock
from typing import Any, Callable, Optional

from ..models import SummaryState, TodoItem

logger = logging.getLogger(__name__)


@dataclass
class ToolCallEvent:
    id: int
    agent: str
    tool: str
    raw_parameters: str
    parsed_parameters: dict[str, Any]
    result: str
    task_id: Optional[int]
    note_id: Optional[str]


class ToolCallTracker:
    """Thread-safe listener compatible with ``ToolAwareSimpleAgent``."""

    def __init__(self, notes_workspace: str | Path | None) -> None:
        self._notes_workspace = str(notes_workspace) if notes_workspace else None
        self._events: list[ToolCallEvent] = []
        self._cursor = 0
        self._lock = Lock()
        self._event_sink: Optional[Callable[[dict[str, Any]], None]] = None

    def record(self, payload: dict[str, Any]) -> None:
        agent_name = str(payload.get("agent_name") or "unknown")
        tool_name = str(payload.get("tool_name") or "unknown").lower()
        raw_parameters = str(payload.get("raw_parameters") or "")
        parsed_parameters = payload.get("parsed_parameters") or {}
        result_text = str(payload.get("result") or "")
        if not isinstance(parsed_parameters, dict):
            parsed_parameters = {}
        event = ToolCallEvent(
            id=len(self._events) + 1,
            agent=agent_name,
            tool=tool_name,
            raw_parameters=raw_parameters,
            parsed_parameters=parsed_parameters,
            result=result_text,
            task_id=self._infer_task_id(parsed_parameters),
            note_id=self._extract_note_id(result_text) if tool_name == "note" else None,
        )
        with self._lock:
            self._events.append(event)
        sink = self._event_sink
        if sink:
            sink(self._build_payload(event, step=None))

    def drain(self, state: SummaryState, *, step: Optional[int] = None) -> list[dict[str, Any]]:
        with self._lock:
            if self._cursor >= len(self._events):
                return []
            new_events = self._events[self._cursor :]
            self._cursor = len(self._events)
        if state.todo_items:
            for event in new_events:
                if event.task_id is None or not event.note_id:
                    continue
                self._attach_note_to_task(state.todo_items, event.task_id, event.note_id)
        return [self._build_payload(event, step=step) for event in new_events]

    def as_dicts(self) -> list[dict[str, Any]]:
        with self._lock:
            events = list(self._events)
        return [
            {
                "id": event.id,
                "agent": event.agent,
                "tool": event.tool,
                "raw_parameters": event.raw_parameters,
                "parsed_parameters": event.parsed_parameters,
                "result": event.result,
                "task_id": event.task_id,
                "note_id": event.note_id,
            }
            for event in events
        ]

    def set_event_sink(self, sink: Optional[Callable[[dict[str, Any]], None]]) -> None:
        self._event_sink = sink

    def _build_payload(self, event: ToolCallEvent, step: Optional[int]) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "type": "tool_call",
            "event_id": event.id,
            "agent": event.agent,
            "tool": event.tool,
            "parameters": event.parsed_parameters,
            "result": event.result,
            "task_id": event.task_id,
            "note_id": event.note_id,
        }
        if event.note_id and self._notes_workspace:
            payload["note_path"] = str(Path(self._notes_workspace) / f"{event.note_id}.md")
        if step is not None:
            payload["step"] = step
        return payload

    def _attach_note_to_task(self, tasks: list[TodoItem], task_id: int, note_id: str) -> None:
        for task in tasks:
            if task.id != task_id:
                continue
            task.note_id = note_id
            if self._notes_workspace:
                task.note_path = str(Path(self._notes_workspace) / f"{note_id}.md")
            break

    @staticmethod
    def _extract_note_id(response: str) -> Optional[str]:
        match = re.search(r"ID:\s*([^\s\n]+)", response or "")
        return match.group(1).strip() if match else None

    def _infer_task_id(self, parameters: dict[str, Any]) -> Optional[int]:
        if not parameters:
            return None
        if "task_id" in parameters:
            try:
                return int(parameters["task_id"])
            except (TypeError, ValueError):
                pass
        tags = parameters.get("tags")
        if isinstance(tags, list):
            for tag in tags:
                match = re.search(r"task_(\d+)", str(tag))
                if match:
                    return int(match.group(1))
        title = parameters.get("title")
        if isinstance(title, str):
            match = re.search(r"任务\s*(\d+)", title)
            if match:
                return int(match.group(1))
        return None
