"""Task-level evidence summarisation with incremental text streaming."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from typing import Any

from ..config import Configuration
from ..models import SummaryState, TodoItem
from ..utils import strip_thinking_tokens
from .text_processing import clean_model_text


class SummarizationService:
    def __init__(self, summarizer_factory: Callable[[], Any], config: Configuration) -> None:
        self._agent_factory = summarizer_factory
        self._config = config

    def summarize_task(self, state: SummaryState, task: TodoItem, context: str) -> str:
        agent = self._agent_factory()
        try:
            response = agent.run(self._build_prompt(state, task, context))
        finally:
            try:
                agent.clear_history()
            except Exception:
                pass
        text = response.strip()
        if self._config.strip_thinking_tokens:
            text = strip_thinking_tokens(text)
        return clean_model_text(text) or "暂无可用信息"

    def stream_task_summary(
        self, state: SummaryState, task: TodoItem, context: str
    ) -> tuple[Iterator[str], Callable[[], str]]:
        prompt = self._build_prompt(state, task, context)
        remove_thinking = self._config.strip_thinking_tokens
        raw_buffer = ""
        visible_output = ""
        emit_index = 0
        agent = self._agent_factory()

        def flush_visible() -> Iterator[str]:
            nonlocal emit_index, raw_buffer
            while True:
                start = raw_buffer.find("<think>", emit_index)
                if start == -1:
                    if emit_index < len(raw_buffer):
                        segment = raw_buffer[emit_index:]
                        emit_index = len(raw_buffer)
                        if segment:
                            yield segment
                    break
                if start > emit_index:
                    segment = raw_buffer[emit_index:start]
                    emit_index = start
                    if segment:
                        yield segment
                end = raw_buffer.find("</think>", start)
                if end == -1:
                    break
                emit_index = end + len("</think>")

        def generator() -> Iterator[str]:
            nonlocal raw_buffer, visible_output, emit_index
            try:
                for chunk in agent.stream_run(prompt):
                    if not chunk:
                        continue
                    raw_buffer += chunk
                    if remove_thinking:
                        for segment in flush_visible():
                            visible_output += segment
                            if segment:
                                yield segment
                    else:
                        visible_output += chunk
                        yield chunk
            finally:
                if remove_thinking:
                    for segment in flush_visible():
                        visible_output += segment
                        if segment:
                            yield segment
                try:
                    agent.clear_history()
                except Exception:
                    pass

        def get_summary() -> str:
            cleaned = strip_thinking_tokens(visible_output) if remove_thinking else visible_output
            return clean_model_text(cleaned)

        return generator(), get_summary

    @staticmethod
    def _build_prompt(state: SummaryState, task: TodoItem, context: str) -> str:
        return (
            f"研究主题：{state.research_topic}\n"
            f"子任务编号：{task.id}\n"
            f"子任务名称：{task.title}\n"
            f"任务目标：{task.intent}\n"
            f"检索查询：{task.query}\n"
            f"可用证据（每条以 [S{task.id}-n] 编号）：\n{context}\n\n"
            "请只依据以上证据写出该子任务的中文 Markdown 总结。"
            "每条关键事实后必须保留对应的 [S编号]；没有证据支持的内容请明确说明资料不足。"
            "不要输出搜索过程或工具指令。"
        )

