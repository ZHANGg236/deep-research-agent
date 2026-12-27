"""State and output models for the three-stage research workflow."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional


@dataclass(kw_only=True)
class EvidenceSource:
    """A normalised, addressable source retrieved for one sub-task."""

    id: str
    task_id: int
    title: str
    url: str
    snippet: str = ""
    backend: str = ""
    fetched_full_text: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "task_id": self.task_id,
            "title": self.title,
            "url": self.url,
            "snippet": self.snippet,
            "backend": self.backend,
            "fetched_full_text": self.fetched_full_text,
        }


@dataclass(kw_only=True)
class TodoItem:
    """A single research task produced by the planner agent."""

    id: int
    title: str
    intent: str
    query: str
    status: str = "pending"
    summary: Optional[str] = None
    sources_summary: str = ""
    citations: list[str] = field(default_factory=list)
    notices: list[str] = field(default_factory=list)
    evidence: list[EvidenceSource] = field(default_factory=list)
    backend: str = ""
    note_id: Optional[str] = None
    note_path: Optional[str] = None
    stream_token: Optional[str] = None


@dataclass(kw_only=True)
class SummaryState:
    """Mutable state shared by planner, executor and report writer."""

    research_topic: str
    todo_items: list[TodoItem] = field(default_factory=list)
    web_research_results: list[str] = field(default_factory=list)
    sources_gathered: list[str] = field(default_factory=list)
    research_loop_count: int = 0
    running_summary: Optional[str] = None
    structured_report: Optional[str] = None
    report_note_id: Optional[str] = None
    report_note_path: Optional[str] = None
    mode: str = "live"
    started_at: float = 0.0


@dataclass(kw_only=True)
class SummaryStateOutput:
    running_summary: Optional[str] = None
    report_markdown: Optional[str] = None
    todo_items: list[TodoItem] = field(default_factory=list)
    evidence: list[EvidenceSource] = field(default_factory=list)

