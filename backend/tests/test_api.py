import json

import pytest
from fastapi.testclient import TestClient

from src.main import app


def parse_sse(raw: str) -> list[dict]:
    events = []
    for block in raw.split("\n\n"):
        data = "\n".join(line[5:].lstrip() for line in block.splitlines() if line.startswith("data:"))
        if data.strip():
            events.append(json.loads(data))
    return events


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setenv("RESEARCH_MODE", "demo")
    monkeypatch.setenv("DEMO_STEP_DELAY", "0")
    monkeypatch.setenv("DEMO_CHUNK_DELAY", "0")
    monkeypatch.setenv("NOTES_WORKSPACE", str(tmp_path / "notes"))
    monkeypatch.setenv("LLM_API_KEY", "")
    with TestClient(app) as test_client:
        yield test_client


def test_meta_health_and_frontend_are_served(client):
    meta_response = client.get("/meta")
    assert meta_response.status_code == 200
    meta = meta_response.json()
    assert meta["chapter"]["chapter"] == 14
    assert meta["mode"] == "demo"
    assert len(meta["demos"]) == 2
    assert "api_key" not in json.dumps(meta).lower()
    health = client.get("/healthz")
    assert health.status_code == 200 and health.json()["status"] == "ok"
    home = client.get("/")
    assert home.status_code == 200
    assert "DeepScope" in home.text and '<div id="app"></div>' in home.text
    assert client.get("/favicon.svg").status_code == 200


@pytest.mark.parametrize("topic", ["自动化深度研究智能体如何工作？", "Datawhale 是一个什么样的组织？"])
def test_streaming_endpoint_emits_protocol_and_all_stages(client, topic):
    response = client.post("/research/stream", json={"topic": topic, "mode": "demo"})
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    events = parse_sse(response.text)
    types = [event["type"] for event in events]
    assert types[0] == "status"
    for required in ("phase", "todo_list", "task_status", "sources", "task_summary_chunk", "tool_call", "report_note", "final_report", "done"):
        assert required in types, required
    assert types[-1] == "done"
    assert types.index("todo_list") < types.index("sources") < types.index("final_report")
    final = next(event for event in events if event["type"] == "final_report")
    assert final["stats"]["tasks_completed"] == 3
    assert len(final["evidence"]) == 7
    assert all(item["url"].startswith("https://") for item in final["evidence"])


def test_blocking_endpoint_returns_markdown_and_todos(client):
    response = client.post("/research", json={"topic": "Datawhale 是一个什么样的组织？", "mode": "demo"})
    assert response.status_code == 200
    payload = response.json()
    assert payload["report_markdown"].startswith("# Datawhale")
    assert len(payload["todo_items"]) == 3
    assert payload["stats"]["sources_total"] == 7


def test_live_mode_without_credentials_has_actionable_400(client, monkeypatch):
    monkeypatch.setenv("RESEARCH_MODE", "live")
    response = client.post("/research/stream", json={"topic": "任意实时主题"})
    assert response.status_code == 400
    assert "LLM_API_KEY" in response.json()["detail"]
    assert "离线演示" in response.json()["detail"]


def test_demo_error_is_an_sse_event_and_bad_payload_is_rejected(client):
    response = client.post("/research/stream", json={"topic": "不在示范语料里的问题", "mode": "demo"})
    assert response.status_code == 200
    events = parse_sse(response.text)
    error = next(event for event in events if event["type"] == "error")
    assert "两个示范选题" in error["detail"]
    empty = client.post("/research/stream", json={"topic": "   ", "mode": "demo"})
    assert empty.status_code == 422

