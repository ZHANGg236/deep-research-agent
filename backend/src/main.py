"""FastAPI entrypoint exposing DeepScope's streaming research API."""

from __future__ import annotations

import json
import logging
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, AsyncIterator, Iterator

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator

from .agent import DeepResearchAgent, _safe_error
from .config import BACKEND_DIR, Configuration, ResearchMode, SearchAPI
from .demo import DemoResearchAgent
from .demo_corpus import SCENARIOS

logger = logging.getLogger("deepscope")
FRONTEND_DIST = BACKEND_DIR.parent / "frontend" / "dist"


class ResearchRequest(BaseModel):
    """Request payload for both streaming and blocking research endpoints."""

    topic: str = Field(..., min_length=1, max_length=4000, description="Open research topic")
    mode: ResearchMode | None = Field(default=None, description="demo or live; defaults to backend config")
    search_api: SearchAPI | None = Field(default=None, description="Per-run live search backend override")

    @field_validator("topic")
    @classmethod
    def topic_must_have_text(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("研究主题不能为空")
        return value


class ResearchResponse(BaseModel):
    report_markdown: str
    todo_items: list[dict[str, Any]] = Field(default_factory=list)
    stats: dict[str, Any] = Field(default_factory=dict)


def _build_config(payload: ResearchRequest) -> Configuration:
    overrides: dict[str, Any] = {}
    if payload.mode is not None:
        overrides["research_mode"] = payload.mode
    if payload.search_api is not None:
        overrides["search_api"] = payload.search_api
    return Configuration.from_env(overrides=overrides)


def _create_agent(config: Configuration) -> DeepResearchAgent | DemoResearchAgent:
    if config.research_mode == ResearchMode.DEMO:
        return DemoResearchAgent(config=config)
    if not config.llm_ready:
        raise HTTPException(
            status_code=400,
            detail=(
                "实时研究需要先配置模型。请复制 backend/.env.example 为 backend/.env，"
                "填写 LLM_PROVIDER、LLM_MODEL_ID、LLM_BASE_URL 与 LLM_API_KEY 后重试；"
                "也可以直接使用离线演示。"
            ),
        )
    try:
        return DeepResearchAgent(config=config)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Could not initialise live research agent")
        raise HTTPException(status_code=503, detail=f"实时研究初始化失败：{_safe_error(exc)}") from exc


def _sse(event: dict[str, Any]) -> str:
    return "data: " + json.dumps(event, ensure_ascii=False, separators=(",", ":"), default=str) + "\n\n"


def create_app() -> FastAPI:
    startup_config = Configuration.from_env()
    origins = [item.strip() for item in startup_config.cors_origins.split(",") if item.strip()]

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        logger.info(
            "DeepScope ready: default_mode=%s live_ready=%s provider=%s model=%s search_api=%s",
            startup_config.research_mode.value,
            startup_config.llm_ready,
            startup_config.llm_provider,
            startup_config.resolved_model(),
            startup_config.search_api.value,
        )
        yield

    app = FastAPI(
        title="DeepScope · 自动化深度研究智能体",
        version="1.0.0",
        description=(
            "TODO 驱动的深度研究助手：规划 → 检索与总结 → 报告。"
            "基于 Hello-Agents 第十四章，增加可核验证据链与离线演示模式。"
        ),
        lifespan=lifespan,
    )
    if origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=origins,
            allow_credentials=False,
            allow_methods=["GET", "POST", "OPTIONS"],
            allow_headers=["*"],
        )

    @app.get("/healthz", tags=["system"])
    def health_check() -> dict[str, Any]:
        config = Configuration.from_env()
        return {
            "status": "ok",
            "version": "1.0.0",
            "mode": config.research_mode.value,
            "live_ready": config.llm_ready,
        }

    @app.get("/meta", tags=["system"])
    def get_meta() -> dict[str, Any]:
        config = Configuration.from_env()
        payload = config.public_meta()
        payload["demos"] = [
            {"key": item.key, "topic": item.topic, "subtitle": item.subtitle}
            for item in SCENARIOS
        ]
        payload["chapter"] = {
            "book": "Hello-Agents",
            "part": "第四部分：综合案例进阶",
            "chapter": 14,
            "title": "自动化深度研究智能体",
        }
        return payload

    @app.post("/research", response_model=ResearchResponse, tags=["research"])
    def run_research(payload: ResearchRequest) -> ResearchResponse:
        run_config = _build_config(payload)
        agent = _create_agent(run_config)
        final: dict[str, Any] | None = None
        try:
            for event in agent.run_stream(payload.topic):
                if event.get("type") == "error":
                    raise HTTPException(status_code=400, detail=str(event.get("detail") or "研究失败"))
                if event.get("type") == "final_report":
                    final = event
        except HTTPException:
            raise
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except Exception as exc:
            logger.exception("Research request failed")
            raise HTTPException(status_code=500, detail=f"研究失败：{_safe_error(exc)}") from exc
        if not final:
            raise HTTPException(status_code=500, detail="研究流程未产生最终报告")
        return ResearchResponse(
            report_markdown=str(final.get("report") or ""),
            todo_items=list(final.get("todo_items") or []),
            stats=dict(final.get("stats") or {}),
        )

    @app.post("/research/stream", tags=["research"])
    def stream_research(payload: ResearchRequest) -> StreamingResponse:
        run_config = _build_config(payload)
        # Configuration errors are returned as normal 4xx responses before SSE opens.
        agent = _create_agent(run_config)

        def event_iterator() -> Iterator[str]:
            try:
                for event in agent.run_stream(payload.topic):
                    yield _sse(event)
            except Exception as exc:
                logger.exception("Streaming research failed")
                if isinstance(exc, ValueError):
                    detail = str(exc)
                else:
                    detail = "研究过程中发生错误，请检查模型、搜索服务或后端日志后重试。"
                yield _sse({"type": "error", "detail": detail})

        return StreamingResponse(
            event_iterator(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache, no-transform",
                "Connection": "keep-alive",
                "X-Accel-Buffering": "no",
            },
        )

    if FRONTEND_DIST.exists() and (FRONTEND_DIST / "index.html").exists():
        app.mount("/", StaticFiles(directory=str(FRONTEND_DIST), html=True), name="frontend")

    return app


app = create_app()


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "src.main:app",
        host="127.0.0.1",
        port=8000,
        reload=False,
        log_level="info",
    )
