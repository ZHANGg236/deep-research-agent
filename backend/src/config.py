"""Environment-driven configuration for DeepScope."""

from __future__ import annotations

import os
from enum import Enum
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from pydantic import BaseModel, Field


BACKEND_DIR = Path(__file__).resolve().parents[1]
load_dotenv(BACKEND_DIR / ".env")


class SearchAPI(str, Enum):
    DUCKDUCKGO = "duckduckgo"
    BING = "bing"
    TAVILY = "tavily"
    PERPLEXITY = "perplexity"
    SEARXNG = "searxng"
    ADVANCED = "advanced"


class ResearchMode(str, Enum):
    DEMO = "demo"
    LIVE = "live"


class Configuration(BaseModel):
    """All runtime settings. Values come from environment variables."""

    research_mode: ResearchMode = Field(default=ResearchMode.DEMO)
    llm_provider: str = Field(default="custom")
    llm_model_id: str | None = Field(default=None)
    llm_api_key: str | None = Field(default=None)
    llm_base_url: str | None = Field(default=None)
    local_llm: str = Field(default="llama3.2")
    llm_timeout: float = Field(default=60.0, gt=0)
    llm_temperature: float = Field(default=0.0, ge=0, le=2)

    search_api: SearchAPI = Field(default=SearchAPI.DUCKDUCKGO)
    tavily_api_key: str | None = Field(default=None)
    perplexity_api_key: str | None = Field(default=None)
    searxng_url: str | None = Field(default=None)

    fetch_full_page: bool = Field(default=True)
    max_results_per_task: int = Field(default=5, ge=1, le=10)
    max_web_research_loops: int = Field(default=3, ge=1, le=10)
    enable_notes: bool = Field(default=True)
    notes_workspace: str = Field(default="./notes")
    strip_thinking_tokens: bool = Field(default=True)

    ollama_base_url: str = Field(default="http://localhost:11434")
    lmstudio_base_url: str = Field(default="http://localhost:1234/v1")
    cors_origins: str = Field(default="http://localhost:5174,http://127.0.0.1:5174")

    # Offline demo pacing is intentionally configurable for tests and screenshots.
    demo_step_delay: float = Field(default=0.22, ge=0, le=5)
    demo_chunk_delay: float = Field(default=0.025, ge=0, le=1)

    @classmethod
    def from_env(
        cls,
        overrides: dict[str, Any] | None = None,
        environ: dict[str, str] | None = None,
    ) -> "Configuration":
        """Build settings from ``os.environ`` and optional per-request overrides."""

        source: dict[str, str] = dict(os.environ if environ is None else environ)
        raw: dict[str, Any] = {}
        for name in cls.model_fields:
            key = name.upper()
            if key in source and str(source[key]).strip() != "":
                raw[name] = source[key]
        if overrides:
            raw.update({key: value for key, value in overrides.items() if value is not None})
        return cls(**raw)

    @property
    def resolved_notes_workspace(self) -> Path:
        path = Path(self.notes_workspace).expanduser()
        return path if path.is_absolute() else (BACKEND_DIR / path).resolve()

    def sanitized_ollama_url(self) -> str:
        base = self.ollama_base_url.rstrip("/")
        return base if base.endswith("/v1") else f"{base}/v1"

    def resolved_model(self) -> str:
        return self.llm_model_id or self.local_llm

    @property
    def uses_local_model(self) -> bool:
        return (self.llm_provider or "").strip().lower() in {"ollama", "lmstudio"}

    @property
    def llm_ready(self) -> bool:
        key = (self.llm_api_key or "").strip()
        if self.uses_local_model:
            return True
        return bool(key and key not in {"your-api-key-here", "sk-xxxx", "YOUR_API_KEY"})

    def public_meta(self) -> dict[str, Any]:
        """Safe settings for the browser; never includes keys."""

        return {
            "mode": self.research_mode.value,
            "live_ready": self.llm_ready,
            "llm_provider": self.llm_provider,
            "llm_model": self.resolved_model() if self.llm_ready else None,
            "search_api": self.search_api.value,
            "search_options": [item.value for item in SearchAPI],
            "max_results_per_task": self.max_results_per_task,
            "fetch_full_page": self.fetch_full_page,
            "notes_enabled": self.enable_notes,
        }
