"""Offline demonstration engine — curated evidence, same event protocol."""

from __future__ import annotations

import time
from typing import Any, Iterator

from .config import Configuration
from .demo_corpus import DemoScenario, select_scenario
from .models import SummaryState, SummaryStateOutput, TodoItem
from .services.evidence import EvidenceRegistry
from .services.notes import ResearchNotes
from .services.tool_events import ToolCallTracker


class DemoResearchAgent:
    """Zero-configuration walkthrough of plan → evidence → summary → report.

    This engine never calls an LLM or the network. Its sources come from
    ``demo_corpus.py``, are explicitly labelled ``demo-corpus`` and flow
    through the same NoteTool persistence and SSE event shapes as live runs.
    """

    def __init__(self, config: Configuration | None = None) -> None:
        self.config = config or Configuration.from_env()
        self.tracker = ToolCallTracker(
            self.config.resolved_notes_workspace if self.config.enable_notes else None
        )
        self.notes = ResearchNotes(
            self.config.resolved_notes_workspace,
            enabled=self.config.enable_notes,
            on_call=self.tracker.record,
        )
        self.evidence = EvidenceRegistry()

    def _pause(self, seconds: float) -> None:
        delay = self.config.demo_step_delay
        if delay > 0 and seconds > 0:
            time.sleep(delay * seconds)

    def _drain(self, state: SummaryState, step: int | None = None) -> Iterator[dict[str, Any]]:
        for event in self.tracker.drain(state, step=step):
            yield event

    def run(self, topic: str) -> SummaryStateOutput:
        report = ""
        tasks: list[TodoItem] = []
        for event in self.run_stream(topic):
            if event.get("type") == "error":
                raise ValueError(str(event.get("detail") or "离线演示失败"))
            if event.get("type") == "final_report":
                report = str(event.get("report") or "")
                tasks = [
                    TodoItem(
                        id=int(item["id"]),
                        title=str(item["title"]),
                        intent=str(item["intent"]),
                        query=str(item["query"]),
                        status=str(item["status"]),
                        summary=item.get("summary"),
                        sources_summary=str(item.get("sources_summary") or ""),
                    )
                    for item in event.get("todo_items", [])
                ]
        return SummaryStateOutput(
            running_summary=report,
            report_markdown=report,
            todo_items=tasks,
            evidence=self.evidence.all(),
        )

    def run_stream(self, topic: str) -> Iterator[dict[str, Any]]:
        scenario = select_scenario(topic)
        state = SummaryState(
            research_topic=topic.strip(),
            mode="demo",
            started_at=time.monotonic(),
        )
        yield {"type": "status", "message": "演示模式：使用内置示范语料，不访问网络或模型服务"}
        yield {
            "type": "phase",
            "phase": "planning",
            "message": "正在读取内置研究蓝图",
        }
        self._pause(2.0)

        tasks: list[TodoItem] = []
        for index, fixture in enumerate(scenario.tasks, start=1):
            task = TodoItem(
                id=index,
                title=fixture.title,
                intent=fixture.intent,
                query=fixture.query,
                stream_token=f"task_{index}",
            )
            record = self.notes.create(
                title=f"任务 {index}: {task.title}",
                content=(
                    f"## 研究主题\n{scenario.topic}\n\n"
                    f"## 任务意图\n{task.intent}\n\n"
                    f"## 检索查询\n{task.query}\n\n"
                    "## 任务状态\n待执行"
                ),
                tags=["deep_research", f"task_{index}", "task_state"],
                note_type="task_state",
                caller="研究规划专家",
                task_id=index,
            )
            if record:
                task.note_id = record.id
                task.note_path = self._display_path(record.path)
            tasks.append(task)
        state.todo_items = tasks
        yield from self._drain(state)
        yield {
            "type": "todo_list",
            "tasks": [self._serialize(task) for task in tasks],
            "step": 0,
        }
        yield {
            "type": "status",
            "message": f"研究蓝图已就绪：{len(tasks)} 个互补子任务",
        }
        yield {
            "type": "phase",
            "phase": "researching",
            "message": f"开始逐项检索并整理证据（共 {len(tasks)} 项）",
        }
        self._pause(1.4)

        for step, (task, fixture) in enumerate(zip(tasks, scenario.tasks), start=1):
            task.status = "in_progress"
            yield {
                "type": "task_status",
                "task_id": task.id,
                "status": "in_progress",
                "title": task.title,
                "intent": task.intent,
                "note_id": task.note_id,
                "note_path": task.note_path,
                "step": step,
            }
            self._pause(1.2)
            raw_results = [
                {
                    "title": source.title,
                    "url": source.url,
                    "content": source.snippet,
                    "raw_content": source.snippet if source.fetched else "",
                    "source_kind": "已摘录正文" if source.fetched else "来源入口说明",
                }
                for source in fixture.sources
            ]
            task.evidence = self.evidence.register(
                task.id,
                raw_results,
                backend="demo-corpus",
            )
            task.backend = "demo-corpus"
            task.sources_summary = "\n".join(
                f"* [{source.id}] {source.title} : {source.url}" for source in task.evidence
            )
            state.web_research_results.append(task.sources_summary)
            state.sources_gathered.append(task.sources_summary)
            state.research_loop_count += 1
            self.tracker.record(
                {
                    "agent_name": "研究执行专家",
                    "tool_name": "demo_corpus",
                    "raw_parameters": f"query={fixture.query}",
                    "parsed_parameters": {"query": fixture.query, "task_id": task.id},
                    "result": f"内置示范语料命中 {len(task.evidence)} 条来源",
                }
            )
            yield from self._drain(state, step=step)
            yield {
                "type": "sources",
                "task_id": task.id,
                "latest_sources": task.sources_summary,
                "evidence": [source.to_dict() for source in task.evidence],
                "raw_context": "",
                "backend": "demo-corpus",
                "step": step,
                "note_id": task.note_id,
                "note_path": task.note_path,
            }
            yield {
                "type": "status",
                "task_id": task.id,
                "step": step,
                "message": f"示范语料命中 {len(task.evidence)} 条来源，正在生成带引用的总结",
            }
            self._pause(1.0)

            for chunk in _chunks(fixture.summary, 32):
                yield {
                    "type": "task_summary_chunk",
                    "task_id": task.id,
                    "content": chunk,
                    "note_id": task.note_id,
                    "note_path": task.note_path,
                    "step": step,
                }
                chunk_delay = self.config.demo_chunk_delay
                if chunk_delay > 0 and self.config.demo_step_delay > 0:
                    time.sleep(chunk_delay)

            # The corpus was written to match register()'s S{task}-{n} IDs.
            summary, cited = self.evidence.ensure_task_citations(fixture.summary, task.id)
            task.summary = summary
            task.citations = cited
            task.status = "completed"
            self.notes.update(
                note_id=task.note_id or "",
                title=f"任务 {task.id}: {task.title}",
                content=(
                    f"## 研究主题\n{scenario.topic}\n\n"
                    f"## 任务意图\n{task.intent}\n\n"
                    f"## 任务状态\ncompleted\n\n"
                    f"## 关键发现\n{task.summary}\n\n"
                    f"## 来源概览\n{task.sources_summary}"
                ),
                tags=["deep_research", f"task_{task.id}", "task_state"],
                note_type="task_state",
                caller="任务总结专家",
                task_id=task.id,
            )
            yield from self._drain(state, step=step)
            yield {
                "type": "task_status",
                "task_id": task.id,
                "status": "completed",
                "title": task.title,
                "intent": task.intent,
                "summary": task.summary,
                "sources_summary": task.sources_summary,
                "evidence": [source.to_dict() for source in task.evidence],
                "citations": task.citations,
                "step": step,
                "note_id": task.note_id,
                "note_path": task.note_path,
            }
            yield {
                "type": "status",
                "task_id": task.id,
                "step": step,
                "message": f"「{task.title}」已完成 · {len(task.citations)} 个引用编号已绑定",
            }
            self._pause(1.1)

        yield {
            "type": "phase",
            "phase": "reporting",
            "message": "正在整合发现、对齐引用并形成最终报告",
        }
        yield {"type": "status", "message": "报告撰写专家正在综合 3 份任务总结"}
        self._pause(2.4)
        report = self.evidence.finalise_report(scenario.report)
        state.structured_report = report
        state.running_summary = report
        conclusion = self.notes.create(
            title=f"研究报告：{state.research_topic}",
            content=report,
            tags=["deep_research", "report", "conclusion"],
            note_type="conclusion",
            caller="研究协调器",
        )
        if conclusion:
            state.report_note_id = conclusion.id
            state.report_note_path = self._display_path(conclusion.path)
        yield from self._drain(state)
        if conclusion:
            yield {
                "type": "report_note",
                "note_id": conclusion.id,
                "note_path": self._display_path(conclusion.path),
                "title": f"研究报告：{state.research_topic}",
                "content": report,
            }
        audit = self.evidence.audit(report)
        stats = {
            "mode": "demo",
            "tasks_total": len(tasks),
            "tasks_completed": sum(1 for task in tasks if task.status == "completed"),
            "tasks_skipped": 0,
            "sources_total": len(self.evidence.all()),
            "cited_sources": len(audit["cited"]),
            "elapsed_ms": int((time.monotonic() - state.started_at) * 1000),
        }
        yield {
            "type": "final_report",
            "report": report,
            "note_id": state.report_note_id,
            "note_path": state.report_note_path,
            "evidence": [source.to_dict() for source in self.evidence.all()],
            "todo_items": [self._serialize(task) for task in tasks],
            "stats": stats,
            "demo": True,
        }
        yield {"type": "status", "message": "研究完成：证据编号已校验，结论已写入笔记"}
        yield {"type": "done"}

    @staticmethod
    def _display_path(path: str) -> str:
        from pathlib import Path
        from .config import BACKEND_DIR

        if not path:
            return ""
        try:
            return str(Path(path).resolve().relative_to(BACKEND_DIR))
        except (ValueError, OSError):
            return Path(path).name

    @staticmethod
    def _serialize(task: TodoItem) -> dict[str, Any]:
        return {
            "id": task.id,
            "title": task.title,
            "intent": task.intent,
            "query": task.query,
            "status": task.status,
            "summary": task.summary,
            "sources_summary": task.sources_summary,
            "evidence": [source.to_dict() for source in task.evidence],
            "citations": task.citations,
            "backend": task.backend,
            "note_id": task.note_id,
            "note_path": task.note_path,
            "stream_token": task.stream_token,
        }


def _chunks(text: str, size: int) -> list[str]:
    """Split text into small chunks without dropping whitespace/newlines."""
    return [text[index : index + size] for index in range(0, len(text), size)]

