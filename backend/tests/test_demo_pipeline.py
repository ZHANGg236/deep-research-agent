from collections import Counter
from pathlib import Path

import pytest

from src.config import Configuration
from src.demo import DemoResearchAgent
from src.services.evidence import EvidenceRegistry


@pytest.mark.parametrize("topic", ["自动化深度研究智能体如何工作？", "Datawhale 是一个什么样的组织？"])
def test_demo_runs_full_todo_evidence_report_pipeline(topic, tmp_path):
    cfg = Configuration.from_env(
        overrides={
            "demo_step_delay": 0,
            "demo_chunk_delay": 0,
            "notes_workspace": str(tmp_path / "notes"),
        }
    )
    agent = DemoResearchAgent(cfg)
    events = list(agent.run_stream(topic))
    counts = Counter(event["type"] for event in events)
    assert counts["todo_list"] == 1
    assert counts["sources"] == 3
    assert counts["task_summary_chunk"] > 20
    assert counts["final_report"] == 1
    assert counts["done"] == 1
    assert not [event for event in events if event["type"] == "error"]

    todo = [event for event in events if event["type"] == "todo_list"][0]["tasks"]
    assert len(todo) == 3
    assert all(task["status"] == "pending" for task in todo)

    terminal = [event for event in events if event["type"] == "task_status" and event["status"] == "completed"]
    assert [event["task_id"] for event in terminal] == [1, 2, 3]
    assert all(event["summary"] and event["citations"] for event in terminal)
    assert all(event["note_id"] for event in terminal)

    final = [event for event in events if event["type"] == "final_report"][0]
    assert final["stats"]["tasks_completed"] == 3
    assert final["stats"]["mode"] == "demo"
    assert final["stats"]["cited_sources"] == final["stats"]["sources_total"] == 7
    assert final["note_id"]
    assert final["report"].startswith("# ")
    assert "## 核心结论" in final["report"]
    assert "## 参考来源" in final["report"]

    # Every markdown citation in the final report points to a registered source.
    registry = EvidenceRegistry()
    for source in final["evidence"]:
        registry.add(agent.evidence.get(source["id"]))
    audit = registry.audit(final["report"])
    assert not audit["invalid"]
    assert set(audit["cited"]) == {source["id"] for source in final["evidence"]}
    # UI turns citations into buttons with data-evidence attributes.
    assert "S1-1" in final["report"] and "S3-1" in final["report"]

    note_files = sorted((tmp_path / "notes").glob("note_*.md"))
    assert len(note_files) == 4  # 3 task notes + 1 conclusion
    assert any("已完成" in path.read_text(encoding="utf-8") or "completed" in path.read_text(encoding="utf-8") for path in note_files)
    conclusion = next(path for path in note_files if "type: conclusion" in path.read_text(encoding="utf-8"))
    assert "## 核心结论" in conclusion.read_text(encoding="utf-8")

    tool_events = [event for event in events if event["type"] == "tool_call"]
    assert any(event["tool"] == "demo_corpus" for event in tool_events)
    assert sum(1 for event in tool_events if event["tool"] == "note") >= 7


def test_demo_rejects_an_uncurated_topic_honestly(tmp_path):
    cfg = Configuration.from_env(
        overrides={"demo_step_delay": 0, "demo_chunk_delay": 0, "notes_workspace": str(tmp_path)}
    )
    agent = DemoResearchAgent(cfg)
    with pytest.raises(ValueError, match="离线演示目前只内置了两个示范选题"):
        agent.run("一个没有内置语料的任意主题")

