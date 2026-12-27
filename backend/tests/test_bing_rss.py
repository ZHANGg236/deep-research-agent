"""Keyless Bing RSS fallback used when DuckDuckGo is unreachable."""

import httpx

from src.config import Configuration, SearchAPI
from src.services.search import SearchService


RSS = """<?xml version="1.0" encoding="utf-8"?>
<rss version="2.0"><channel><title>test</title>
<item><title>官方 &amp; 介绍</title><link>https://example.test/about</link><description>&lt;b&gt;社区&lt;/b&gt; 简介文字</description></item>
<item><title>GitHub 组织</title><link>https://github.com/example</link><description>开源项目</description></item>
<item><title>坏链接</title><link>javascript:alert(1)</link><description>应跳过</description></item>
<item><title>第三条</title><link>https://example.test/third</link><description>第三条摘要</description></item>
</channel></rss>"""


class StubResponse:
    def __init__(self, content: bytes, status_code: int = 200):
        self.content = content
        self.status_code = status_code

    def raise_for_status(self):
        if self.status_code >= 400:
            raise httpx.HTTPStatusError("stub error", request=httpx.Request("GET", "https://www.bing.com"), response=httpx.Response(self.status_code))


def test_bing_rss_normalises_results_and_honours_limit(monkeypatch):
    calls = []

    def fake_get(url, **kwargs):
        calls.append((url, kwargs))
        return StubResponse(RSS.encode("utf-8"))

    monkeypatch.setattr("src.services.search.httpx.get", fake_get)
    cfg = Configuration.from_env(overrides={"search_api": SearchAPI.BING, "max_results_per_task": 2})
    assert cfg.search_api == SearchAPI.BING
    outcome = SearchService().search("测试 查询", cfg)
    assert outcome.backend == "bing-rss"
    assert outcome.notices == []
    assert len(outcome.payload["results"]) == 2
    first, second = outcome.payload["results"]
    assert first == {"title": "官方 & 介绍", "url": "https://example.test/about", "content": "社区 简介文字"}
    assert second["url"] == "https://github.com/example"
    assert calls[0][0] == "https://www.bing.com/search"
    assert calls[0][1]["params"]["format"] == "rss"
    assert calls[0][1]["params"]["q"] == "测试 查询"
    assert calls[0][1]["timeout"] == 15.0


def test_bing_rss_network_failure_becomes_notice_not_crash(monkeypatch):
    def fake_get(url, **kwargs):
        raise httpx.ConnectTimeout("offline")

    monkeypatch.setattr("src.services.search.httpx.get", fake_get)
    cfg = Configuration.from_env(overrides={"search_api": SearchAPI.BING})
    outcome = SearchService().search("查询", cfg)
    assert outcome.backend == "bing-rss"
    assert outcome.payload["results"] == []
    assert outcome.notices and "必应 RSS 搜索失败" in outcome.notices[0]

