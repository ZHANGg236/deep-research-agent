"""Exercise the real HelloAgents agents with a scripted LLM and fake search tool.

No network or API key is involved: ``ToolAwareSimpleAgent``, ``ToolRegistry``,
``NoteTool`` and ``SearchService`` are the real installed implementations.
"""

from collections import Counter

from src.agent import DeepResearchAgent
from src.config import Configuration, SearchAPI
from src.services.search import SearchService


class ScriptedLLM:
    def __init__(self):
        self.modes = []

    def invoke(self, messages, **kwargs):
        system = messages[0]["content"]
        if "研究规划专家" in system:
            self.modes.append("plan")
            return (
                '{"tasks":['
                '{"title":"概念背景","intent":"明确核心概念","query":"concept background"},'
                '{"title":"工程实践","intent":"梳理工具链与边界","query":"engineering practice"}'
                "]}"
            )
        if "专业的分析报告撰写者" in system:
            self.modes.append("report")
            return (
                "# 脚本化测试主题\n\n"
                "## 核心结论\n\n"
                "概念背景与工程实践需要一起理解 [S1-1][S2-1]。\n\n"
                "## 分主题分析\n\n"
                "工程落地还包括工具编排 [S2-1]。\n\n"
                "## 风险、限制与待验证问题\n\n"
                "本结果为脚本化集成测试，不构成真实事实主张。\n\n"
                "## 参考来源\n\n"
                "- [S1-1] 概念资料 — https://example.test/concept\n"
                "- [S2-1] 工程资料 — https://example.test/engineering\n"
            )
        raise AssertionError("unexpected invoke")

    def stream_invoke(self, messages, **kwargs):
        system = messages[0]["content"]
        user = messages[-1]["content"]
        if "严谨的研究执行专家" in system:
            self.modes.append("summary")
            if "子任务编号：1" in user:
                # Unknown [S9-9] is deliberately included to verify citation cleaning.
                chunks = ["### 关键发现\n\n", "概念有清晰边界 [S1-1]。", " 另一证据支持该说明 [S1-2]；伪造编号 [S9-9] 应被剔除。"]
            else:
                # No citation provided: the ledger must append task-scoped refs.
                chunks = ["### 关键发现\n\n", "工程实践依赖检索与笔记工具。"]
            yield from chunks
            return
        raise AssertionError("unexpected stream_invoke")


class FakeSearchTool:
    def __init__(self):
        self.queries = []

    def run(self, parameters):
        self.queries.append(parameters["input"])
        if parameters["input"] == "concept background":
            return {
                "backend": "fake",
                "results": [
                    {"title": "概念资料", "url": "https://example.test/concept", "content": "概念摘要", "raw_content": "概念正文"},
                    {"title": "重复条目", "url": "https://example.test/concept", "content": "重复"},
                    {"title": "第二来源", "url": "https://example.test/concept-2", "content": "补充摘要"},
                ],
            }
        return {
            "backend": "fake",
            "results": [
                {"title": "工程资料", "url": "https://example.test/engineering", "content": "工程摘要"},
            ],
            "notices": ["脚本化搜索提示"],
        }


def test_live_pipeline_uses_helloagents_with_evidence_and_notes(tmp_path):
    cfg = Configuration.from_env(
        overrides={
            "research_mode": "live",
            "search_api": SearchAPI.DUCKDUCKGO,
            "notes_workspace": str(tmp_path / "notes"),
            "fetch_full_page": True,
            "llm_api_key": "unused-scripted-key",
            "llm_base_url": "https://example.invalid/v1",
            "llm_model_id": "scripted-model",
            "llm_provider": "custom",
        }
    )
    fake_llm = ScriptedLLM()
    fake_tool = FakeSearchTool()
    agent = DeepResearchAgent(
        cfg,
        llm=fake_llm,
        search_service=SearchService(tool=fake_tool),
    )
    events = list(agent.run_stream("脚本化测试主题"))
    counts = Counter(event["type"] for event in events)
    assert counts["final_report"] == 1
    assert counts["done"] == 1
    assert counts["sources"] == 2
    assert counts["task_summary_chunk"] >= 3
    assert not [event for event in events if event["type"] == "error"]
    assert fake_tool.queries == ["concept background", "engineering practice"]
    assert fake_llm.modes == ["plan", "summary", "summary", "report"]

    # IDs are deterministic per sub-task; duplicate / invalid URLs never enter the ledger.
    evidence = [event for event in events if event["type"] == "sources"]
    assert [source["id"] for source in evidence[0]["evidence"]] == ["S1-1", "S1-2"]
    assert [source["id"] for source in evidence[1]["evidence"]] == ["S2-1"]
    assert evidence[0]["evidence"][0]["fetched_full_text"] is True

    final = [event for event in events if event["type"] == "final_report"][0]
    assert final["stats"] == {
        "mode": "live",
        "tasks_total": 2,
        "tasks_completed": 2,
        "tasks_skipped": 0,
        "sources_total": 3,
        "cited_sources": 3,
        "elapsed_ms": final["stats"]["elapsed_ms"],
    }
    assert final["stats"]["elapsed_ms"] >= 0
    assert final["report"].startswith("# 脚本化测试主题")
    assert "[S9-9]" not in final["report"]
    assert "[S2-1]" in final["report"]
    tasks = {task["id"]: task for task in final["todo_items"]}
    assert tasks[1]["status"] == tasks[2]["status"] == "completed"
    assert "S9-9" not in tasks[1]["summary"]
    assert tasks[1]["citations"] == ["S1-1", "S1-2"]
    # Second summary had no citation; the ledger appended its source anchor.
    assert "**本节来源：** [S2-1]" in tasks[2]["summary"]
    assert tasks[2]["citations"] == ["S2-1"]

    # Real NoteTool writes: two task notes and one conclusion, updated after execution.
    notes = list((tmp_path / "notes").glob("note_*.md"))
    assert len(notes) == 3
    text = "\n".join(path.read_text(encoding="utf-8") for path in notes)
    assert "completed" in text
    assert "工程实践依赖检索与笔记工具" in text
    assert "脚本化测试主题" in text
    tool_events = [event for event in events if event["type"] == "tool_call"]
    # 2 task-note creates + 2 task-note updates + 1 report conclusion = 5 real NoteTool calls.
    assert sum(1 for event in tool_events if event["tool"] == "note") == 5
    # Note ids travel back to the frontend for task cards and the final report.
    assert all(tasks[i]["note_id"] for i in (1, 2))
    assert final["note_id"]


def test_task_failure_is_contained_and_other_tasks_still_report(tmp_path):
    class PartialSearch(FakeSearchTool):
        def run(self, parameters):
            if parameters["input"] == "engineering practice":
                raise RuntimeError("simulated search outage with sk-secret-token-123456789")
            return super().run(parameters)

    cfg = Configuration.from_env(
        overrides={
            "research_mode": "live",
            "search_api": "duckduckgo",
            "notes_workspace": str(tmp_path / "notes"),
            "llm_api_key": "unused-scripted-key",
            "llm_base_url": "https://example.invalid/v1",
            "llm_model_id": "scripted-model",
            "llm_provider": "custom",
        }
    )
    agent = DeepResearchAgent(cfg, llm=ScriptedLLM(), search_service=SearchService(tool=PartialSearch()))
    events = list(agent.run_stream("脚本化测试主题"))
    failed = [event for event in events if event["type"] == "task_status" and event.get("status") == "failed"]
    assert len(failed) == 1 and failed[0]["task_id"] == 2
    assert "sk-secret" not in failed[0]["detail"]
    final = [event for event in events if event["type"] == "final_report"][0]
    assert final["stats"]["tasks_completed"] == 1
    assert final["stats"]["tasks_skipped"] == 1
    assert "[S1-1]" in final["report"]
    assert "工程资料" not in final["report"]  # failed task's forged reference was removed
    assert "脚本化测试主题" in final["report"]
    assert final["stats"]["cited_sources"] == 2
