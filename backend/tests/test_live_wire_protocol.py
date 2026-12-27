"""End-to-end wire test: real HelloAgentsLLM → local OpenAI-compatible stub.

This closes the gap left by the scripted-LLM test: the actual OpenAI client,
streaming chunk parser and ToolAwareSimpleAgent are exercised over HTTP on
loopback. Only the model provider is a deterministic local stub.
"""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import threading
import time

from src.agent import DeepResearchAgent
from src.config import Configuration
from src.services.search import SearchService


PLAN = {
    "tasks": [
        {"title": "定义", "intent": "厘清概念边界", "query": "definition"},
        {"title": "实践", "intent": "分析工程实现", "query": "implementation"},
    ]
}


def scripted_reply(system: str, user: str, *, stream: bool) -> str:
    if "研究规划专家" in system:
        if stream:
            return json.dumps(PLAN, ensure_ascii=False)
        return json.dumps(PLAN, ensure_ascii=False)
    if "严谨的研究执行专家" in system:
        if stream:
            return "### 关键发现\n\n" + ("真实流式客户端返回的发现 [S1-1]。\n" if "子任务编号：1" in user else "工程实现需要控制上下文长度，并保留来源编号。\n")
        return "### 关键发现\n\n真实流式客户端返回的发现 [S1-1]。\n"
    if "专业的分析报告撰写者" in system:
        if stream:
            return "# 真实客户端链路验收\n\n## 核心结论\n\n两个子任务均已完成，主要依据来自真实检索适配器 [S1-1][S2-1]。\n\n## 分主题分析\n\n工程实现需要上下文控制与引用校验 [S2-1]。\n\n## 参考来源\n\n模型生成的参考列表应被系统账本替换。\n"
        return "# 真实客户端链路验收\n\n## 核心结论\n\n两个子任务均已完成 [S1-1][S2-1]。\n\n## 风险、限制与待验证问题\n\n本地桩模型不构成真实事实主张。\n"
    return "无法识别角色。"


class StubHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *_):  # Keep test output clean.
        return

    def _send(self, body: bytes, content_type: str) -> None:
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        if self.path.rstrip("/") != "/v1/chat/completions":
            self.send_error(404)
            return
        length = int(self.headers.get("Content-Length", "0"))
        payload = json.loads(self.rfile.read(length))
        messages = payload["messages"]
        system = next((item["content"] for item in messages if item["role"] == "system"), "")
        user = next((item["content"] for item in reversed(messages) if item["role"] == "user"), "")
        text = scripted_reply(system, user, stream=bool(payload.get("stream")))
        created = int(time.time())
        if payload.get("stream"):
            chunks = []
            # Deliberately split multi-byte text across several OpenAI chunks.
            for index in range(0, len(text), 7):
                chunk = {
                    "id": "chatcmpl-stub",
                    "object": "chat.completion.chunk",
                    "created": created,
                    "model": payload["model"],
                    "choices": [{"index": 0, "delta": {"content": text[index : index + 7]}, "finish_reason": None}],
                }
                chunks.append("data: " + json.dumps(chunk, ensure_ascii=False) + "\n\n")
            chunks.append("data: [DONE]\n\n")
            self._send("".join(chunks).encode("utf-8"), "text/event-stream; charset=utf-8")
        else:
            response = {
                "id": "chatcmpl-stub",
                "object": "chat.completion",
                "created": created,
                "model": payload["model"],
                "choices": [{"index": 0, "message": {"role": "assistant", "content": text}, "finish_reason": "stop"}],
                "usage": {"prompt_tokens": 10, "completion_tokens": 10, "total_tokens": 20},
            }
            self._send(json.dumps(response, ensure_ascii=False).encode("utf-8"), "application/json")


class LoopbackSearchTool:
    def run(self, parameters):
        if parameters["input"] == "definition":
            return {
                "backend": "stub-search",
                "results": [
                    {"title": "定义来源", "url": "https://example.test/definition", "content": "定义摘要", "raw_content": "定义正文"},
                ],
            }
        return {
            "backend": "stub-search",
            "results": [
                {"title": "实现来源", "url": "https://example.test/implementation", "content": "实现摘要"},
            ],
        }


def test_real_llm_client_and_http_streaming_chunks(tmp_path):
    server = ThreadingHTTPServer(("127.0.0.1", 0), StubHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        port = server.server_address[1]
        cfg = Configuration.from_env(
            overrides={
                "research_mode": "live",
                "search_api": "duckduckgo",  # exercise the injected loopback tool, never the network
                "llm_provider": "custom",
                "llm_model_id": "stub-model",
                "llm_api_key": "sk-local-stub-only",
                "llm_base_url": f"http://127.0.0.1:{port}/v1",
                "llm_timeout": 10,
                "notes_workspace": str(tmp_path / "notes"),
                "fetch_full_page": True,
            }
        )
        # No llm= injection: DeepResearchAgent constructs the real HelloAgentsLLM.
        agent = DeepResearchAgent(cfg, search_service=SearchService(tool=LoopbackSearchTool()))
        events = list(agent.run_stream("真实客户端链路验收"))
        final = [event for event in events if event["type"] == "final_report"][0]
        assert final["stats"]["tasks_completed"] == 2
        assert final["stats"]["sources_total"] == 2
        assert final["stats"]["cited_sources"] == 2
        chunks = [event["content"] for event in events if event["type"] == "task_summary_chunk"]
        assert chunks and all(isinstance(chunk, str) for chunk in chunks)
        assert "真实流式客户端返回的发现" in "".join(chunks)
        # Canonical references replaced the model's unverifiable reference text.
        assert "- [S1-1] 定义来源 — https://example.test/definition" in final["report"]
        assert "- [S2-1] 实现来源 — https://example.test/implementation" in final["report"]
        assert "模型生成的参考列表应被系统账本替换" not in final["report"]
        assert not [event for event in events if event["type"] == "error"]
        assert final["note_id"]
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)
