"""Convert one open research topic into a small, structured TODO list."""

from __future__ import annotations

import json
import logging
import re
from typing import Any

from ..config import Configuration
from ..models import SummaryState, TodoItem
from ..prompts import get_current_date, todo_planner_instructions
from ..utils import strip_thinking_tokens

logger = logging.getLogger(__name__)

TOOL_CALL_PATTERN = re.compile(r"\[TOOL_CALL:(?P<tool>[^:]+):(?P<body>.+?)\]", re.IGNORECASE | re.DOTALL)


class PlanningService:
    def __init__(self, planner_agent: Any, config: Configuration) -> None:
        self._agent = planner_agent
        self._config = config

    def plan_todo_list(self, state: SummaryState) -> list[TodoItem]:
        prompt = todo_planner_instructions.format(
            current_date=get_current_date(),
            research_topic=state.research_topic,
        )
        response = self._agent.run(prompt)
        try:
            self._agent.clear_history()
        except Exception:
            pass
        logger.info("Planner returned %s characters", len(response or ""))
        payloads = self._extract_tasks(response or "")
        tasks: list[TodoItem] = []
        seen_queries: set[str] = set()
        for item in payloads:
            query = str(item.get("query") or state.research_topic).strip()
            if not query or query.lower() in seen_queries:
                continue
            seen_queries.add(query.lower())
            tasks.append(
                TodoItem(
                    id=len(tasks) + 1,
                    title=str(item.get("title") or f"研究任务 {len(tasks) + 1}").strip()[:80],
                    intent=str(item.get("intent") or "围绕主题收集、核对并整合证据").strip()[:300],
                    query=query[:500],
                )
            )
            if len(tasks) >= 5:
                break
        state.todo_items = tasks
        return tasks

    @staticmethod
    def create_fallback_task(state: SummaryState) -> TodoItem:
        return TodoItem(
            id=1,
            title="基础背景梳理",
            intent="收集主题的核心背景、关键事实与最新动态",
            query=f"{state.research_topic} 最新进展",
        )

    def _extract_tasks(self, raw: str) -> list[dict[str, Any]]:
        text = raw.strip()
        if self._config.strip_thinking_tokens:
            text = strip_thinking_tokens(text)
        text = TOOL_CALL_PATTERN.sub("", text).strip()
        payload = self._extract_json_payload(text)
        tasks: list[Any] = []
        if isinstance(payload, dict) and isinstance(payload.get("tasks"), list):
            tasks = payload["tasks"]
        elif isinstance(payload, list):
            tasks = payload
        if not tasks:
            for match in TOOL_CALL_PATTERN.finditer(text):
                try:
                    tool_payload = json.loads(match.group("body"))
                except json.JSONDecodeError:
                    continue
                if isinstance(tool_payload, dict) and isinstance(tool_payload.get("tasks"), list):
                    tasks = tool_payload["tasks"]
                    break
        return [item for item in tasks if isinstance(item, dict)]

    @staticmethod
    def _extract_json_payload(text: str) -> dict[str, Any] | list[Any] | None:
        unfenced = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip(), flags=re.IGNORECASE | re.DOTALL)
        for candidate in (unfenced, text):
            try:
                parsed = json.loads(candidate)
                if isinstance(parsed, (dict, list)):
                    return parsed
            except json.JSONDecodeError:
                pass
        decoder = json.JSONDecoder()
        for index, char in enumerate(text):
            if char not in "[{":
                continue
            try:
                parsed, _ = decoder.raw_decode(text[index:])
            except json.JSONDecodeError:
                continue
            if isinstance(parsed, (dict, list)):
                return parsed
        return None

