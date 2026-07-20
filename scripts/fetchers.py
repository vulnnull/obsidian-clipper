"""fetchers.py —— 三级抓取器：Jina Reader → Firecrawl → magic-html-api。

每个 fetcher 返回统一 dict：
    {title, content, author, published, source, service}
抓取失败抛 RuntimeError，由 clip.py 捕获后降级到下一级。

只用标准库 urllib。服务 base URL 支持环境变量覆盖（自托管/测试）。
"""
from __future__ import annotations

import os
import json
import urllib.request
import urllib.parse

USER_AGENT = "obsidian-clipper/1.0 (+https://jina.ai/reader)"
TIMEOUT = 40


def _http_get(url, headers=None):
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, **(headers or {})})
    with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
        return resp.read().decode("utf-8", errors="replace")


def _http_post_json(url, payload, headers=None):
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url, data=data, method="POST",
        headers={"Content-Type": "application/json", "User-Agent": USER_AGENT, **(headers or {})},
    )
    with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
        return json.loads(resp.read().decode("utf-8", errors="replace"))


def _is_chinese_site(url):
    return any(d in url for d in (
        "mp.weixin.qq.com", "weixin.qq.com", "zhihu.com",
        "zhuanlan.zhihu.com", "csdn.net", "jianshu.com",
    ))


def fetch_jina(url, **svc) -> dict:
    base = os.environ.get("OC_JINA_BASE", "https://r.jina.ai").rstrip("/")
    endpoint = f"{base}/{url}"
    headers = {"Accept": "application/json", "X-Return-Format": "markdown"}
    if svc.get("jina_api_key"):
        headers["Authorization"] = f"Bearer {svc['jina_api_key']}"
    raw = _http_get(endpoint, headers=headers)
    try:
        data = json.loads(raw)
        d = data.get("data", data)
        content = d.get("content", "") or ""
        title = d.get("title", "") or ""
        if not title and content.startswith("Title:"):
            title = content.splitlines()[0][len("Title:"):].strip()
        return {
            "title": title.strip(), "content": content, "author": "",
            "published": d.get("publishedTime", "") or "", "source": url, "service": "jina",
        }
    except json.JSONDecodeError:
        return {"title": "", "content": raw, "author": "", "published": "", "source": url, "service": "jina"}


def fetch_firecrawl(url, **svc) -> dict:
    if not svc.get("firecrawl_api_key"):
        raise RuntimeError("firecrawl: 未配置 api_key，跳过")
    base = os.environ.get("OC_FIRECRAWL_BASE", "https://api.firecrawl.dev").rstrip("/")
    resp = _http_post_json(
        f"{base}/v1/scrape",
        payload={"url": url, "formats": ["markdown"]},
        headers={"Authorization": f"Bearer {svc['firecrawl_api_key']}"},
    )
    data = resp.get("data", {})
    if not data.get("markdown"):
        raise RuntimeError("firecrawl: 返回为空")
    meta = data.get("metadata", {}) or {}
    return {
        "title": meta.get("title", "") or "",
        "content": data.get("markdown", ""),
        "author": "",
        "published": meta.get("publishedDate", "") or meta.get("createdAt", "") or "",
        "source": url, "service": "firecrawl",
    }


def fetch_magic_html(url, **svc) -> dict:
    if not svc.get("magic_html_url"):
        raise RuntimeError("magic_html: 未配置 service url，跳过")
    base = svc["magic_html_url"].rstrip("/")
    endpoint = f"{base}/api/extract?" + urllib.parse.urlencode(
        {"url": url, "output_format": "markdown"})
    raw = _http_get(endpoint)
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        data = {"content": raw, "title": ""}
    content = data.get("content") or data.get("markdown") or (data.get("data", {}) or {}).get("markdown", "")
    if not content:
        raise RuntimeError("magic_html: 返回为空")
    return {
        "title": data.get("title", "") or "", "content": content,
        "author": data.get("author", "") or "",
        "published": data.get("published", "") or "",
        "source": url, "service": "magic_html",
    }


# 抓取链顺序
FETCH_CHAIN = [fetch_jina, fetch_firecrawl, fetch_magic_html]
