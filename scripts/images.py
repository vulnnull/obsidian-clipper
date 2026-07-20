"""images.py —— 图片离线下载 + Pillow 转 webp/jpeg + 时间戳命名。

扫描 markdown 图片 → 带 Referer 并发下载 → 按需转 webp/jpeg（Pillow）→
时间戳命名 → 改写为 Obsidian wikilink ![[name]]。单图失败不阻断整体。

Pillow 可选：未装则跳过转换、保持原格式。
"""
from __future__ import annotations

import re
import time
import hashlib
import urllib.request
from io import BytesIO
from pathlib import Path
from urllib.parse import urlsplit
from concurrent.futures import ThreadPoolExecutor

import vault
from fetchers import USER_AGENT

try:
    from PIL import Image
    HAS_PIL = True
except ImportError:
    HAS_PIL = False

IMG_RE = re.compile(r'!\[([^\]]*)\]\(([^\s)]+)\)')
URL_EXT_RE = re.compile(r'\.(png|jpe?g|gif|webp|svg|bmp|avif)(\?|#|$)', re.I)

CT_TO_EXT = {
    "image/png": ".png", "image/jpeg": ".jpg", "image/gif": ".gif",
    "image/webp": ".webp", "image/svg+xml": ".svg", "image/avif": ".avif",
    "image/bmp": ".bmp",
}


def _short_hash(url: str) -> str:
    return hashlib.sha1(url.encode("utf-8")).hexdigest()[:6]


def _should_skip(u: str) -> bool:
    if not u:
        return True
    lu = u.lower()
    if lu.startswith("data:"):
        return True
    return not (lu.startswith("http://") or lu.startswith("https://"))


def _referer_of(url: str) -> str:
    p = urlsplit(url)
    if p.scheme and p.netloc:
        return f"{p.scheme}://{p.netloc}/"
    return ""


def _guess_ext(url: str, content_type: str = "") -> str:
    m = URL_EXT_RE.search(url)
    if m:
        e = m.group(1).lower()
        return ".jpg" if e == "jpeg" else "." + e
    ct = content_type.lower().split(";")[0].strip()
    return CT_TO_EXT.get(ct, ".png")


def _convert(data: bytes, fmt: str, quality: int):
    """Pillow 转换。返回 (bytes, ext)。失败抛异常。fmt: webp|jpeg。"""
    img = Image.open(BytesIO(data))
    out = BytesIO()
    if fmt == "webp":
        img.save(out, format="WEBP", quality=quality, method=6)
        return out.getvalue(), ".webp"
    if fmt == "jpeg":
        if img.mode in ("RGBA", "LA", "P"):
            img = img.convert("RGB")  # jpeg 不支持透明，转 RGB
        img.save(out, format="JPEG", quality=quality, optimize=True)
        return out.getvalue(), ".jpg"
    return data, None


def _download_and_save(url, referer, attach_dir, timeout, max_bytes,
                       fmt, quality, name_fmt) -> tuple:
    """下载单图，按 fmt 转换，命名落盘。返回 (name, ok, converted)。"""
    # 下载
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    if referer:
        req.add_header("Referer", referer)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        ct = resp.headers.get("Content-Type", "")
        data = resp.read()
    if len(data) > max_bytes:
        return None, False, False

    # 决定 ext + bytes（转换 or 原样）
    converted = False
    need_convert = fmt in ("webp", "jpeg")
    if need_convert and HAS_PIL:
        try:
            data, ext = _convert(data, fmt, quality)
            converted = True
        except Exception:
            ext = _guess_ext(url, ct)  # 转换失败回退原格式
    else:
        ext = _guess_ext(url, ct)

    # 命名
    base = time.strftime("%Y%m%d-%H%M%S") if name_fmt == "timestamp" else _short_hash(url)
    if name_fmt == "timestamp":
        name = f"{base}-{_short_hash(url)}{ext}"
    else:
        name = f"{base}{ext}"

    dest = Path(attach_dir) / name
    dest.write_bytes(data)
    return name, True, converted


def process_images(markdown: str, source_url: str, vault_root, cfg: dict,
                   convert_to: str | None = None):
    """返回 (改写后的 markdown, stats)。stats: downloaded/failed/skipped/converted。
    图片目录 = 附件根 + date_layout 日期分层，不依赖文章标题。"""
    stats = {"downloaded": 0, "failed": 0, "skipped": 0, "converted": 0}
    if not cfg.get("images", {}).get("enabled", True):
        return markdown, stats

    attach_dir = vault.resolve_attach_path(cfg, vault_root)
    img_cfg = cfg["images"]
    referer = _referer_of(source_url) if img_cfg.get("referer", True) else ""
    timeout = img_cfg.get("timeout_sec", 30)
    max_bytes = img_cfg.get("max_size_mb", 10) * 1024 * 1024
    fmt = convert_to or img_cfg.get("convert_to", "webp")
    quality = img_cfg.get("quality", 80)
    name_fmt = img_cfg.get("name_format", "timestamp")
    concurrency = max(1, img_cfg.get("concurrency", 4))

    # 收集唯一 url（同文章内去重）
    url_to_name = {}
    for m in IMG_RE.finditer(markdown):
        u = m.group(2).strip()
        if _should_skip(u):
            stats["skipped"] += 1
            continue
        if u not in url_to_name:
            url_to_name[u] = None
    urls = [u for u, v in url_to_name.items() if v is None]

    def work(u):
        try:
            name, ok, converted = _download_and_save(
                u, referer, attach_dir, timeout, max_bytes, fmt, quality, name_fmt)
            return u, name, ok, converted
        except Exception:
            return u, None, False, False

    with ThreadPoolExecutor(max_workers=concurrency) as ex:
        for u, name, ok, converted in ex.map(work, urls):
            if ok:
                url_to_name[u] = name
                stats["downloaded"] += 1
                if converted:
                    stats["converted"] += 1
            else:
                stats["failed"] += 1

    # 改写 ![alt](url) → ![[name]]
    def repl(m):
        u = m.group(2).strip()
        name = url_to_name.get(u)
        return f"![[{name}]]" if name else m.group(0)

    rewritten = IMG_RE.sub(repl, markdown)
    return rewritten, stats
