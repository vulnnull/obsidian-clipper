"""extract.py —— Markdown 清洗、元信息提取、frontmatter 生成。纯标准库。"""
from __future__ import annotations

import re
from datetime import datetime

from vault import normalize_url  # noqa: F401  (re-export)

_NOISE_PATTERNS = [
    re.compile(r"^\s*!\[.*?\]\(.*?data:image.*?\)\s*$", re.I),
    re.compile(r"^\s*(cookie|privacy|we use cookies|accept all|reject all)", re.I),
    re.compile(r"^\s*(分享到|扫码关注|长按识别|关注公众号|版权声明)"),
    re.compile(r"^\s*(skip to (main )?content|jump to)", re.I),
    re.compile(r"^\s*\[?(上一篇|下一篇|相关阅读|推荐阅读)"),
]
_JINA_META = re.compile(r"^(Title|URL Source|Markdown Content):\s*", re.I)


def clean_markdown(md: str) -> str:
    if not md:
        return ""
    cleaned = []
    for line in md.splitlines():
        m = _JINA_META.match(line)
        if m:
            rest = line[m.end():].strip()
            if rest:
                cleaned.append(rest)
            continue
        if any(p.search(line) for p in _NOISE_PATTERNS):
            continue
        cleaned.append(line)
    text = "\n".join(cleaned)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def word_count(md: str) -> int:
    if not md:
        return 0
    text = re.sub(r"```.*?```", " ", md, flags=re.S)
    text = re.sub(r"[#>*_`~\-\[\]\(\)!|]", " ", text)
    text = re.sub(r"https?://\S+", " ", text)
    cjk = len(re.findall(r"[一-鿿㐀-䶿]", text))
    ascii_words = len(re.findall(r"[A-Za-z0-9]+", text))
    return cjk + ascii_words


def derive_title(result: dict) -> str:
    title = (result.get("title") or "").strip()
    if not title:
        for line in (result.get("content") or "").splitlines():
            line = line.strip()
            if line.startswith("# "):
                title = line[2:].strip()
                break
    if not title:
        from urllib.parse import urlparse
        title = urlparse(result.get("source", "")).netloc or "untitled"
    title = re.sub(r"\s*[|\-—·]\s*.*$", "", title).strip()
    return title or "untitled"


def derive_author(result: dict) -> str:
    author = (result.get("author") or "").strip()
    if author:
        return author
    content = result.get("content") or ""
    # 公众号/作者常见格式
    m = re.search(r"(?:本文)?作者[：:]\s*([^\n]{2,30})", content)
    if m:
        return m.group(1).strip()
    m = re.search(r"公众号[：:]\s*([^\n]{2,30})", content)
    if m:
        return m.group(1).strip()
    # 微信：作者名常出现在「本文作者」上方，或页面 profile 区（firecrawl markdown 里少见）
    return ""


def _yaml_escape(s: str) -> str:
    return str(s).replace('"', "'").replace("\\", "/").strip()


def build_frontmatter(meta: dict, date_format: str = "%Y-%m-%d") -> str:
    lines = ["---"]
    if meta.get("title"):
        lines.append(f'title: "{_yaml_escape(meta["title"])}"')
    if meta.get("source"):
        lines.append(f'source: "{meta["source"]}"')
    if meta.get("author"):
        lines.append(f'author: "{_yaml_escape(meta["author"])}"')
    if meta.get("published"):
        lines.append(f'published: "{_yaml_escape(str(meta["published"]))}"')
    lines.append(f'clipped: "{datetime.now().strftime(date_format)}"')
    tags = meta.get("tags") or []
    if tags:
        arr = ", ".join(_yaml_escape(str(t)) for t in tags)
        lines.append(f"tags: [{arr}]")
    if meta.get("service"):
        lines.append(f'service: "{meta["service"]}"')
    lines.append("---")
    return "\n".join(lines)
