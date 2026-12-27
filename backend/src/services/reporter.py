"""Consolidate task summaries into the final structured report."""

from __future__ import annotations

from typing import Any

from ..config import Configuration
from ..models import SummaryState
from ..prompts import report_writer_instructions
from ..utils import strip_thinking_tokens
from .text_processing import clean_model_text


class ReportingService:
    def __init__(self, report_agent: Any, config: Configuration) -> None:
        self._agent = report_agent
        self._config = config

    def generate_report(self, state: SummaryState) -> str:
        task_blocks: list[str] = []
        for task in state.todo_items:
            evidence_list = "\n".join(
                f"- [{source.id}] {source.title} — {source.url}" for source in task.evidence
            ) or "- 暂无可用来源"
            task_blocks.append(
                f"### 子任务 {task.id}：{task.title}\n"
                f"- 任务目标：{task.intent}\n"
                f"- 执行状态：{task.status}\n"
                f"- 任务总结：\n{task.summary or '暂无可用信息'}\n"
                f"- 来源清单：\n{evidence_list}\n"
            )
        system = report_writer_instructions.replace("{research_topic}", state.research_topic)
        prompt = (
            f"研究主题：{state.research_topic}\n"
            f"请综合以下 {len(state.todo_items)} 个子任务的结果撰写最终报告。\n\n"
            + "\n".join(task_blocks)
        )
        agent = self._agent
        original_prompt = getattr(agent, "system_prompt", None)
        if original_prompt is not None:
            # The topic appears in the required H1, so make it concrete per run.
            agent.system_prompt = system
        try:
            response = agent.run(prompt)
        finally:
            if original_prompt is not None:
                agent.system_prompt = original_prompt
            try:
                agent.clear_history()
            except Exception:
                pass
        text = (response or "").strip()
        if self._config.strip_thinking_tokens:
            text = strip_thinking_tokens(text)
        text = clean_model_text(text)
        return text or "报告生成失败：模型未返回有效内容。"
