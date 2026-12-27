"""Search dispatch and context building on top of HelloAgents SearchTool."""

from __future__ import annotations

import logging
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from typing import Any

import httpx
from hello_agents.tools import SearchTool

from ..config import Configuration
from ..models import EvidenceSource
from ..utils import get_config_value
from .evidence import EvidenceRegistry

logger = logging.getLogger(__name__)

MAX_TOKENS_PER_SOURCE = 2000


@dataclass
class SearchOutcome:
    payload: dict[str, Any]
    notices: list[str]
    answer: str | None
    backend: str


class SearchService:
    """Thin injectable wrapper around ``hello_agents.tools.SearchTool``."""

    def __init__(self, tool: Any | None = None) -> None:
        self._tool = tool

    def _get_tool(self, config: Configuration) -> Any:
        if self._tool is None:
            self._tool = SearchTool(
                backend="hybrid",
                tavily_key=config.tavily_api_key,
                perplexity_key=config.perplexity_api_key,
            )
        return self._tool

    def search(self, query: str, config: Configuration, loop_count: int = 0) -> SearchOutcome:
        search_api = get_config_value(config.search_api)
        if search_api == "bing":
            return self._search_bing_rss(query, config.max_results_per_task)
        raw = self._get_tool(config).run(
            {
                "input": query,
                "backend": search_api,
                "mode": "structured",
                "fetch_full_page": config.fetch_full_page,
                "max_results": config.max_results_per_task,
                "max_tokens_per_source": MAX_TOKENS_PER_SOURCE,
                "loop_count": loop_count,
            }
        )
        if isinstance(raw, str):
            notices = [raw]
            payload: dict[str, Any] = {"results": [], "backend": search_api, "answer": None, "notices": notices}
        else:
            payload = raw if isinstance(raw, dict) else {}
            notices = [str(item) for item in (payload.get("notices") or []) if item]
        backend = str(payload.get("backend") or search_api)
        answer = payload.get("answer")
        if not isinstance(payload.get("results"), list):
            payload["results"] = []
        logger.info("search backend=%s resolved=%s results=%s", search_api, backend, len(payload["results"]))
        return SearchOutcome(payload=payload, notices=notices, answer=str(answer) if answer else None, backend=backend)

    def _search_bing_rss(self, query: str, max_results: int) -> SearchOutcome:
        """Keyless fallback for networks where DuckDuckGo is unreachable.

        Bing's public RSS view returns ordinary search results (title, link,
        description) and needs no API key. It is an optional adapter in this
        project; the other backends continue to use HelloAgents SearchTool.
        """
        notices: list[str] = []
        results: list[dict[str, str]] = []
        try:
            response = httpx.get(
                "https://www.bing.com/search",
                params={"format": "rss", "q": query, "count": str(max_results)},
                headers={
                    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124.0 Safari/537.36",
                    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
                },
                timeout=15.0,
                follow_redirects=True,
            )
            response.raise_for_status()
            root = ET.fromstring(response.content)
            for item in root.findall("./channel/item"):
                title = _plain_text(item.findtext("title"))
                url = str(item.findtext("link") or "").strip()
                description = _plain_text(item.findtext("description"))
                if not title or not url.startswith(("http://", "https://")):
                    continue
                results.append({"title": title, "url": url, "content": description})
                if len(results) >= max_results:
                    break
            if not results:
                notices.append("⚠️ 必应 RSS 搜索未返回有效结果，请稍后重试或更换检索词")
        except Exception as exc:  # Network/XML issues are surfaced as a note by the coordinator.
            logger.warning("Bing RSS search failed: %s", exc)
            notices.append(f"⚠️ 必应 RSS 搜索失败：{exc}")
            results = []
        payload: dict[str, Any] = {"results": results, "backend": "bing-rss", "answer": None, "notices": notices}
        logger.info("search backend=bing resolved=bing-rss results=%s", len(results))
        return SearchOutcome(payload=payload, notices=notices, answer=None, backend="bing-rss")

    @staticmethod
    def build_context(
        outcome: SearchOutcome,
        evidence: list[EvidenceSource],
        config: Configuration,
    ) -> tuple[str, str]:
        """Return a display source summary and a citable context for the LLM."""
        results_by_url = {str(item.get("url")): item for item in outcome.payload.get("results", []) if isinstance(item, dict)}
        summary_lines = [f"* [{source.id}] {source.title} : {source.url}" for source in evidence]

        parts: list[str] = []
        if outcome.answer:
            parts.append(
                "检索服务综合答案（可能不完整，只能作为线索；关键事实须用来源编号定位）：\n"
                + outcome.answer
                + "\n"
            )
        for source in evidence:
            parts.append(f"来源编号：[{source.id}]\n标题：{source.title}\nURL：{source.url}\n检索摘要：{source.snippet or '（无摘要）'}\n")
            raw = results_by_url.get(source.url, {})
            raw_content = str(raw.get("raw_content") or "").strip()
            if config.fetch_full_page and raw_content:
                limit = MAX_TOKENS_PER_SOURCE * 4
                if len(raw_content) > limit:
                    raw_content = raw_content[:limit] + "\n... [已截断]"
                parts.append(f"网页正文摘录：\n{raw_content}\n")
            parts.append("\n")
        return "\n".join(summary_lines), "\n".join(parts).strip()

    def run_and_collect(
        self,
        query: str,
        task_id: int,
        config: Configuration,
        registry: EvidenceRegistry,
        loop_count: int = 0,
    ) -> tuple[SearchOutcome, list[EvidenceSource], str, str]:
        outcome = self.search(query, config, loop_count)
        evidence = registry.register(
            task_id,
            outcome.payload.get("results", []),
            backend=outcome.backend,
            max_sources=config.max_results_per_task,
        )
        summary, context = self.build_context(outcome, evidence, config)
        return outcome, evidence, summary, context


_TAG = re.compile(r"<[^>]+>")


def _plain_text(value: str | None) -> str:
    text = _TAG.sub(" ", str(value or ""))
    return re.sub(r"\s+", " ", text).strip()
