from src.config import Configuration
from src.demo_corpus import SCENARIOS
from src.services.evidence import EvidenceRegistry


def test_registry_deduplicates_and_assigns_stable_ids():
    registry = EvidenceRegistry()
    results = [
        {"title": "A", "url": "https://example.com/a", "content": "first"},
        {"title": "A duplicate", "url": "https://example.com/a", "content": "duplicate"},
        {"title": "", "url": "javascript:alert(1)", "content": "not a web source"},
        {"title": "B", "url": "https://example.com/b", "raw_content": "<p>Full text</p>"},
    ]
    sources = registry.register(2, results, backend="fake")
    assert [source.id for source in sources] == ["S2-1", "S2-2"]
    assert sources[1].title == "B"
    assert sources[1].fetched_full_text is True
    assert registry.audit("[S2-1] and [S2-2], not [S9-9]") == {
        "cited": ["S2-1", "S2-2"],
        "invalid": ["S9-9"],
    }


def test_registry_cleans_unknown_refs_and_adds_missing_source_index():
    registry = EvidenceRegistry()
    registry.register(1, [{"title": "One", "url": "https://example.com/one", "content": "snippet"}], backend="fake")
    cleaned, citations = registry.ensure_task_citations("A finding with a forged [S9-9].", 1)
    assert "[S9-9]" not in cleaned
    assert citations == ["S1-1"]
    assert cleaned.endswith("**本节来源：** [S1-1]")

    final = registry.finalise_report("# Topic\n\nAn unsupported-looking claim [S9-9].\n")
    assert "[S9-9]" not in final
    assert "## 参考来源" in final
    assert "- [S1-1] One — https://example.com/one" in final


def test_curated_demo_only_accepts_known_topics():
    assert {scenario.key for scenario in SCENARIOS} == {"deep-research", "datawhale"}
    cfg = Configuration.from_env(overrides={"research_mode": "demo", "demo_step_delay": 0, "demo_chunk_delay": 0})
    assert cfg.research_mode.value == "demo"
