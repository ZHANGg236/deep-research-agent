"""Evidence ledger: normalises sources, assigns stable IDs and audits citations."""

from __future__ import annotations

import re
from collections import OrderedDict
from typing import Any, Iterable
from urllib.parse import urlparse

from ..models import EvidenceSource


_CITATION = re.compile(r"[\[【]\s*(S\d+-\d+)\s*[\]】]")
_INVALID_REF = re.compile(r"[\[【]\s*(S\d+-\d+)\s*[\]】]")
_TAG = re.compile(r"<[^>]+>")


def _clean_inline(value: Any, limit: int) -> str:
    text = _TAG.sub(" ", str(value or ""))
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) > limit:
        return text[: limit - 1].rstrip() + "…"
    return text


def _normalise_url(value: Any) -> str:
    url = str(value or "").strip()
    if not url:
        return ""
    try:
        parsed = urlparse(url)
    except ValueError:
        return ""
    if parsed.scheme.lower() not in {"http", "https"} or not parsed.netloc:
        return ""
    return url


def _domain(url: str) -> str:
    try:
        return urlparse(url).netloc.lower().removeprefix("www.")
    except ValueError:
        return ""


class EvidenceRegistry:
    """Keeps every citable source in insertion order.

    IDs have the form ``S{task_id}-{position}`` so they stay deterministic even
    if an executor later decides to run sub-tasks concurrently.
    """

    def __init__(self) -> None:
        self._sources: "OrderedDict[str, EvidenceSource]" = OrderedDict()

    def register(
        self,
        task_id: int,
        results: Iterable[dict[str, Any]],
        *,
        backend: str = "",
        max_sources: int | None = None,
        snippet_chars: int = 900,
    ) -> list[EvidenceSource]:
        """Normalise one task's raw search results, de-duplicating by URL."""
        issued: list[EvidenceSource] = []
        seen_urls: set[str] = set()
        for raw in results:
            if not isinstance(raw, dict):
                continue
            url = _normalise_url(raw.get("url"))
            if not url or url in seen_urls:
                continue
            if max_sources is not None and len(issued) >= max_sources:
                break
            seen_urls.add(url)
            snippet = _clean_inline(raw.get("content") or raw.get("snippet") or raw.get("body") or "", snippet_chars)
            raw_content = str(raw.get("raw_content") or "")
            if not snippet and raw_content:
                snippet = _clean_inline(raw_content, snippet_chars)
            title = _clean_inline(raw.get("title") or "", 180) or _domain(url) or url
            source = EvidenceSource(
                id=f"S{task_id}-{len(issued) + 1}",
                task_id=task_id,
                title=title,
                url=url,
                snippet=snippet,
                backend=backend,
                fetched_full_text=bool(raw_content.strip()),
            )
            issued.append(source)
            self._sources[source.id] = source
        return issued

    def add(self, source: EvidenceSource) -> None:
        """Register an already-normalised source (used by the curated demo)."""
        if source.id not in self._sources:
            self._sources[source.id] = source

    def get(self, ref: str) -> EvidenceSource | None:
        return self._sources.get(ref)

    def all(self) -> list[EvidenceSource]:
        return list(self._sources.values())

    def ids(self) -> list[str]:
        return list(self._sources.keys())

    def audit(self, markdown: str) -> dict[str, Any]:
        """Split the citation IDs found in text into valid and unknown ones."""
        found = list(dict.fromkeys(_CITATION.findall(markdown or "")))
        valid = [ref for ref in found if ref in self._sources]
        return {"cited": valid, "invalid": [ref for ref in found if ref not in self._sources]}

    def normalise_markup(self, text: str) -> str:
        """Convert full-width citation brackets to the canonical ``[S1-1]`` form."""
        return re.sub(r"【\s*(S\d+-\d+)\s*】", r"[\1]", text or "")

    def strip_unknown(self, text: str) -> str:
        """Remove citation IDs that were never issued by the evidence ledger."""
        def replace(match: re.Match[str]) -> str:
            ref = match.group(1)
            return f"[{ref}]" if ref in self._sources else ""

        return _INVALID_REF.sub(replace, self.normalise_markup(text)).strip()

    def ensure_task_citations(self, summary: str, task_id: int) -> tuple[str, list[str]]:
        """Guarantee at least one valid evidence anchor for a task summary."""
        cleaned = self.strip_unknown(summary)
        audit = self.audit(cleaned)
        if not audit["cited"]:
            refs = [ref for ref in self._sources if ref.startswith(f"S{task_id}-")]
            if refs:
                appendix = "\n\n**本节来源：** " + " ".join(f"[{ref}]" for ref in refs)
                cleaned = cleaned.rstrip() + appendix
                audit = self.audit(cleaned)
        return cleaned, audit["cited"]

    def reference_lines(self, refs: Iterable[str] | None = None) -> list[str]:
        selected = self._sources.values() if refs is None else (self._sources[r] for r in refs if r in self._sources)
        return [f"- [{source.id}] {source.title} — {source.url}" for source in selected]

    def finalise_report(self, report: str) -> str:
        """Clean citations and rebuild the reference section from the ledger.

        Model-written reference lists are not trusted: an LLM can mention a
        plausible-looking URL or a citation that was never retrieved. The
        system therefore removes any trailing reference section and appends a
        canonical list containing only sources actually issued by this run.
        """
        cleaned = self.strip_unknown(report)
        heading = re.compile(
            r"\n{0,3}#{1,4}\s*(?:参考来源|参考文献|参考来源索引)[^\n]*\n[\s\S]*\Z"
        )
        cleaned = heading.sub("", cleaned).rstrip()
        lines = self.reference_lines()
        if lines:
            cleaned = cleaned + "\n\n## 参考来源\n" + "\n".join(lines)
        return cleaned.strip()
