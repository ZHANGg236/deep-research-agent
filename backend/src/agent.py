"""Live research coordinator built on HelloAgents' ToolAwareSimpleAgent."""

from __future__ import annotations

import logging
import re
import time
from pathlib import Path
from typing import Any, Callable, Iterator

from hello_agents import HelloAgentsLLM, ToolAwareSimpleAgent
from hello_agents.tools import ToolRegistry

from .config import BACKEND_DIR, Configuration
from .models import EvidenceSource, SummaryState, SummaryStateOutput, TodoItem
from .prompts import (
    report_writer_instructions,
    task_summarizer_instructions,
    todo_planner_system_prompt,
)
from .services.evidence import EvidenceRegistry
from .services.notes import ResearchNotes
from .services.planner import PlanningService
from .services.reporter import ReportingService
from .services.search import SearchService
from .services.summarizer import SummarizationService
from .services.text_processing import clean_model_text
from .services.tool_events import ToolCallTracker
from .utils import strip_thinking_tokens

logger = logging.getLogger(__name__)


class DeepResearchAgent:
    """Plan → execute → report, with citable evidence at every step.

    Three ``ToolAwareSimpleAgent`` roles share one ``HelloAgentsLLM``. Search
    is delegated to ``SearchTool`` inside ``SearchService``; notes and final
    conclusions are persisted through HelloAgents' ``NoteTool``.
    """

    def __init__(
        self,
        config: Configuration | None = None,
        *,
        llm: Any | None = None,
        search_service: SearchService | None = None,
        notes: ResearchNotes | None = None,
        tracker: ToolCallTracker | None = None,
        summarizer_factory: Callable[[], Any] | None = None,
    ) -> None:
        self.config = config or Configuration.from_env()
        self.llm = llm if llm is not None else self._init_llm()
        self.tracker = tracker or ToolCallTracker(
            self.config.resolved_notes_workspace if self.config.enable_notes else None
        )
        self.notes = notes or ResearchNotes(
            self.config.resolved_notes_workspace,
            enabled=self.config.enable_notes,
            on_call=self.tracker.record,
        )
        self.search_service = search_service or SearchService()
        self.evidence = EvidenceRegistry()
        self.tool_registry: ToolRegistry | None = None
        if self.notes.enabled and self.notes.tool is not None:
            self.tool_registry = ToolRegistry()
            self.tool_registry.register_tool(self.notes.tool)

        self.todo_agent = self._create_agent(
            name="研究规划专家",
            system_prompt=todo_planner_system_prompt,
        )
        self.report_agent = self._create_agent(
            name="报告撰写专家",
            system_prompt=report_writer_instructions.replace("{research_topic}", "研究主题"),
        )
        self._summarizer_factory = summarizer_factory or (
            lambda: self._create_agent(name="任务总结专家", system_prompt=task_summarizer_instructions)
        )
        self.planner = PlanningService(self.todo_agent, self.config)
        self.summarizer = SummarizationService(self._summarizer_factory, self.config)
        self.reporting = ReportingService(self.report_agent, self.config)

    # ------------------------------------------------------------------
    # HelloAgents wiring
    # ------------------------------------------------------------------
    def _init_llm(self) -> HelloAgentsLLM:
        if not self.config.llm_ready:
            raise ValueError(
                "实时研究尚未配置模型：请在 backend/.env 中设置 LLM_PROVIDER、"
                "LLM_MODEL_ID、LLM_BASE_URL 和 LLM_API_KEY，或切回离线演示模式。"
            )
        provider = (self.config.llm_provider or "custom").strip().lower()
        if provider == "lmstudio":
            provider = "custom"
        kwargs: dict[str, Any] = {
            "temperature": self.config.llm_temperature,
            "timeout": max(1, int(self.config.llm_timeout)),
            "model": self.config.resolved_model(),
            "provider": provider,
        }
        if provider == "ollama":
            kwargs["base_url"] = self.config.sanitized_ollama_url()
            kwargs["api_key"] = self.config.llm_api_key or "ollama"
            kwargs["model"] = self.config.llm_model_id or self.config.local_llm
        else:
            if self.config.llm_base_url:
                kwargs["base_url"] = self.config.llm_base_url
            if self.config.llm_api_key:
                kwargs["api_key"] = self.config.llm_api_key
            if provider == "custom" and self.config.lmstudio_base_url and "lmstudio" in (self.config.llm_base_url or ""):
                kwargs["base_url"] = self.config.lmstudio_base_url
        return HelloAgentsLLM(**kwargs)

    def _create_agent(self, *, name: str, system_prompt: str) -> ToolAwareSimpleAgent:
        return ToolAwareSimpleAgent(
            name=name,
            llm=self.llm,
            system_prompt=system_prompt.strip(),
            enable_tool_calling=self.tool_registry is not None,
            tool_registry=self.tool_registry,
            tool_call_listener=self.tracker.record,
        )

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------
    def run(self, topic: str) -> SummaryStateOutput:
        """Execute the complete workflow without streaming and return the report."""
        report = ""
        tasks: list[TodoItem] = []
        for event in self.run_stream(topic):
            if event.get("type") == "final_report":
                report = str(event.get("report") or "")
                tasks = [
                    self._task_from_dict(item) for item in event.get("todo_items", [])
                ]
        if not report:
            raise RuntimeError("研究流程未产生最终报告")
        return SummaryStateOutput(
            running_summary=report,
            report_markdown=report,
            todo_items=tasks,
            evidence=self.evidence.all(),
        )

    def run_stream(self, topic: str) -> Iterator[dict[str, Any]]:
        """Yield SSE-friendly events for plan, execution, notes and report."""
        topic = topic.strip()
        state = SummaryState(research_topic=topic, mode="live", started_at=time.monotonic())
        yield {"type": "phase", "phase": "planning", "message": "正在拆解研究主题"}
        yield {"type": "status", "message": "研究规划专家正在生成 TODOs"}

        try:
            tasks = self.planner.plan_todo_list(state)
        except Exception as exc:
            logger.exception("Planner failed; using a fallback task")
            tasks = []
            yield {
                "type": "status",
                "message": "规划输出未能解析，已切换为基础检索任务",
            }
        yield from self._drain_events(state)
        if not tasks:
            tasks = [self.planner.create_fallback_task(state)]
            state.todo_items = tasks
            yield {"type": "status", "message": "已启用基础研究任务"}

        for task in tasks:
            task.stream_token = f"task_{task.id}"
            task.note_id, task.note_path = self._create_task_note(task, state.research_topic)
        yield from self._drain_events(state)
        yield {
            "type": "todo_list",
            "tasks": [self._serialize_task(task) for task in tasks],
            "step": 0,
        }
        yield {
            "type": "phase",
            "phase": "researching",
            "message": f"研究计划已就绪：{len(tasks)} 个子任务",
        }

        for index, task in enumerate(tasks, start=1):
            try:
                yield from self._execute_task(state, task, step=index)
            except Exception as exc:
                logger.exception("Task %s failed", task.id)
                task.status = "failed"
                yield {
                    "type": "task_status",
                    "task_id": task.id,
                    "status": "failed",
                    "title": task.title,
                    "intent": task.intent,
                    "detail": _safe_error(exc),
                    "evidence": [source.to_dict() for source in task.evidence],
                    "note_id": task.note_id,
                    "note_path": task.note_path,
                    "step": index,
                }
                yield {"type": "status", "message": f"子任务「{task.title}」未能完成，已继续其余任务"}
                yield from self._drain_events(state)

        yield {"type": "phase", "phase": "reporting", "message": "正在整合证据并撰写最终报告"}
        yield {"type": "status", "message": "报告撰写专家正在综合各子任务"}
        yield from self._drain_events(state)
        try:
            raw_report = self.reporting.generate_report(state)
            report = self.evidence.finalise_report(raw_report)
        except Exception as exc:
            logger.exception("Reporter failed")
            report = self._fallback_report(state)
            yield {"type": "status", "message": f"报告生成异常，已改为汇编各子任务总结（{_safe_error(exc)}）"}

        state.structured_report = report
        state.running_summary = report
        report_note = self._persist_final_report(state, report)
        yield from self._drain_events(state)
        if report_note:
            yield report_note

        audit = self.evidence.audit(report)
        stats = {
            "mode": "live",
            "tasks_total": len(tasks),
            "tasks_completed": sum(1 for task in tasks if task.status == "completed"),
            "tasks_skipped": sum(1 for task in tasks if task.status in {"skipped", "failed"}),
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
            "todo_items": [self._serialize_task(task) for task in tasks],
            "stats": stats,
        }
        yield {"type": "done"}

    # ------------------------------------------------------------------
    # Execution helpers
    # ------------------------------------------------------------------
    def _execute_task(self, state: SummaryState, task: TodoItem, *, step: int) -> Iterator[dict[str, Any]]:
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
        yield {"type": "status", "task_id": task.id, "step": step, "message": f"正在检索：{task.title}"}

        outcome, evidence, sources_summary, context = self.search_service.run_and_collect(
            task.query,
            task.id,
            self.config,
            self.evidence,
            state.research_loop_count,
        )
        task.backend = outcome.backend
        task.notices = outcome.notices
        for notice in outcome.notices:
            if notice:
                yield {"type": "status", "task_id": task.id, "step": step, "message": notice}

        if not evidence:
            task.status = "skipped"
            task.summary = "本轮检索没有返回可用来源，未生成结论。"
            self._update_task_note(task)
            yield from self._drain_events(state, step=step)
            yield {
                "type": "task_status",
                "task_id": task.id,
                "status": "skipped",
                "title": task.title,
                "intent": task.intent,
                "summary": task.summary,
                "sources_summary": "",
                "evidence": [],
                "step": step,
                "note_id": task.note_id,
                "note_path": task.note_path,
            }
            return

        task.evidence = evidence
        task.sources_summary = sources_summary
        state.web_research_results.append(context)
        state.sources_gathered.append(sources_summary)
        state.research_loop_count += 1
        yield {
            "type": "sources",
            "task_id": task.id,
            "latest_sources": sources_summary,
            "evidence": [source.to_dict() for source in evidence],
            "raw_context": context,
            "backend": outcome.backend,
            "step": step,
            "note_id": task.note_id,
            "note_path": task.note_path,
        }
        yield {
            "type": "status",
            "task_id": task.id,
            "step": step,
            "message": f"已收集 {len(evidence)} 条来源，正在提炼并绑定引用",
        }

        stream, getter = self.summarizer.stream_task_summary(state, task, context)
        try:
            for chunk in stream:
                if not chunk:
                    continue
                yield {
                    "type": "task_summary_chunk",
                    "task_id": task.id,
                    "content": chunk,
                    "note_id": task.note_id,
                    "note_path": task.note_path,
                    "step": step,
                }
                yield from self._drain_events(state, step=step)
        finally:
            raw_summary = getter()

        cleaned = raw_summary.strip()
        if self.config.strip_thinking_tokens:
            cleaned = strip_thinking_tokens(cleaned)
        cleaned = clean_model_text(cleaned) or "暂无可用信息"
        cleaned, cited = self.evidence.ensure_task_citations(cleaned, task.id)
        task.summary = cleaned
        task.citations = cited
        task.status = "completed"
        self._update_task_note(task)
        yield from self._drain_events(state, step=step)
        yield {
            "type": "task_status",
            "task_id": task.id,
            "status": "completed",
            "title": task.title,
            "intent": task.intent,
            "summary": task.summary,
            "sources_summary": task.sources_summary,
            "evidence": [source.to_dict() for source in task.evidence],
            "citations": cited,
            "step": step,
            "note_id": task.note_id,
            "note_path": task.note_path,
        }

    def _drain_events(self, state: SummaryState, step: int | None = None) -> Iterator[dict[str, Any]]:
        for event in self.tracker.drain(state, step=step):
            # The tracker may populate note ids from optional agent note calls.
            if event.get("note_id"):
                for task in state.todo_items:
                    if task.id == event.get("task_id"):
                        task.note_id = event["note_id"]
                        task.note_path = self._display_path(event.get("note_path") or "")
                        event["note_path"] = task.note_path
            yield event

    # ------------------------------------------------------------------
    # Notes and serialisation
    # ------------------------------------------------------------------
    def _create_task_note(self, task: TodoItem, topic: str) -> tuple[str | None, str | None]:
        record = self.notes.create(
            title=f"任务 {task.id}: {task.title}",
            content=(
                f"## 研究主题\n{topic}\n\n"
                f"## 任务意图\n{task.intent}\n\n"
                f"## 检索查询\n{task.query}\n\n"
                "## 任务状态\n待执行"
            ),
            tags=["deep_research", f"task_{task.id}", "task_state"],
            note_type="task_state",
            caller="研究规划专家",
            task_id=task.id,
        )
        return (record.id, self._display_path(record.path)) if record else (None, None)

    def _update_task_note(self, task: TodoItem) -> None:
        if not task.note_id:
            return
        sources = "\n".join(
            f"- [{source.id}] {source.title} — {source.url}" for source in task.evidence
        ) or "- 本轮没有可用来源"
        content = (
            f"## 研究主题\n{task.title}\n\n"
            f"## 任务意图\n{task.intent}\n\n"
            f"## 检索查询\n{task.query}\n\n"
            f"## 任务状态\n{task.status}\n\n"
            f"## 关键发现\n{task.summary or '暂无可用信息'}\n\n"
            f"## 来源概览\n{sources}"
        )
        record = self.notes.update(
            note_id=task.note_id,
            title=f"任务 {task.id}: {task.title}",
            content=content,
            tags=["deep_research", f"task_{task.id}", "task_state"],
            note_type="task_state",
            caller="任务总结专家",
            task_id=task.id,
        )
        if record:
            task.note_path = self._display_path(record.path)

    def _persist_final_report(self, state: SummaryState, report: str) -> dict[str, Any] | None:
        record = self.notes.create(
            title=f"研究报告：{state.research_topic}",
            content=report,
            tags=["deep_research", "report", "conclusion"],
            note_type="conclusion",
            caller="研究协调器",
        )
        if not record:
            return None
        state.report_note_id = record.id
        state.report_note_path = self._display_path(record.path)
        return {
            "type": "report_note",
            "note_id": record.id,
            "note_path": state.report_note_path,
            "title": f"研究报告：{state.research_topic}",
            "content": report,
        }

    @staticmethod
    def _display_path(path: str) -> str:
        if not path:
            return ""
        try:
            return str(Path(path).resolve().relative_to(BACKEND_DIR))
        except (ValueError, OSError):
            return Path(path).name

    def _serialize_task(self, task: TodoItem) -> dict[str, Any]:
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

    def _task_from_dict(self, payload: dict[str, Any]) -> TodoItem:
        sources = [EvidenceSource(**item) for item in payload.get("evidence", [])]
        return TodoItem(
            id=int(payload.get("id", 0)),
            title=str(payload.get("title", "")),
            intent=str(payload.get("intent", "")),
            query=str(payload.get("query", "")),
            status=str(payload.get("status", "pending")),
            summary=payload.get("summary"),
            sources_summary=str(payload.get("sources_summary") or ""),
            citations=list(payload.get("citations") or []),
            evidence=sources,
            note_id=payload.get("note_id"),
            note_path=payload.get("note_path"),
        )

    @staticmethod
    def _fallback_report(state: SummaryState) -> str:
        lines = [f"# {state.research_topic}", "", "## 核心结论", "", "报告撰写模型暂时不可用，以下为已完成子任务的结构化汇编，未经二次综合。", ""]
        for task in state.todo_items:
            lines.extend([f"## {task.id}. {task.title}", "", task.summary or "暂无可用信息", ""])
        lines.extend(["## 参考来源", ""])
        seen: set[str] = set()
        for task in state.todo_items:
            for source in task.evidence:
                if source.id not in seen:
                    seen.add(source.id)
                    lines.append(f"- [{source.id}] {source.title} — {source.url}")
        return "\n".join(lines).strip()


_SECRET_PATTERN = re.compile(r"(sk-[A-Za-z0-9_-]{6,}|tvly-[A-Za-z0-9_-]{6,}|Bearer\s+\S+)")


def _safe_error(exc: Exception) -> str:
    message = _SECRET_PATTERN.sub("[已隐藏]", str(exc)).replace("\n", " ")
    return (message[:260] + "…") if len(message) > 260 else (message or type(exc).__name__)


def run_deep_research(topic: str, config: Configuration | None = None) -> SummaryStateOutput:
    """Convenience function mirroring the chapter's class-based API."""
    return DeepResearchAgent(config=config).run(topic)
