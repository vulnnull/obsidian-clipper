"""vault.py —— 配置读写、vault 发现、去重、路径安全、URL 规范化、Obsidian app.json 读取。

只用 Python 标准库。跨 macOS / Linux。
"""
from __future__ import annotations

import os
import re
import sys
import json
import hashlib
from pathlib import Path
from datetime import datetime
from urllib.parse import urlsplit, urlunsplit, parse_qsl, urlencode

# 配置目录：XDG，回退 ~/.config
CONFIG_DIR = Path(os.environ.get(
    "OBSIDIAN_CLIPPER_CONFIG_DIR",
    os.path.expanduser("~/.config/obsidian-clipper"),
))
CONFIG_PATH = CONFIG_DIR / "config.toml"

DEFAULT_CONFIG = {
    "vault": {"path": ""},
    "services": {"jina_api_key": "", "firecrawl_api_key": "", "magic_html_url": ""},
    "quality": {"min_words": 200},
    "frontmatter": {"date_format": "%Y-%m-%d", "default_tags": ["clipping"]},
    "paths": {
        # 文章路径模板（相对 vault 根），最后一段是文件名主体，前面是目录
        # 示范：Clippings/{noteName}（默认）/ Clippings/{tag}/{noteName} / {date}/{noteName} / {site}/{noteName}
        "note_template": "Clippings/{noteName}",
    },
    "images": {
        "enabled": True,
        # 附件根目录（留空 → 读 .obsidian/app.json 的 attachmentFolderPath → 回退 "attachments"）
        "folder": "",
        # 附件根下的固定子目录（用户指定，如 "image"；可多级 "a/b"；留空则不加）
        "subdir": "",
        # 再按日期分层：none（不加分层）/ year（/2026）/ month（/2026/07）/ day（/2026/07/19，默认）
        # 最终：附件根/subdir/日期/文件名
        "date_layout": "day",
        "convert_to": "webp",         # webp | jpeg | original
        "quality": 80,
        "name_format": "timestamp",   # timestamp | hash
        "concurrency": 4,
        "referer": True,
        "timeout_sec": 30,
        "max_size_mb": 10,
    },
}

# ---- URL 规范化（去重 + frontmatter source 共用）----

TRACKING_PARAMS = {
    "fbclid", "gclid", "msclkid", "yclid",
    "ref", "ref_src", "ref_url",
    "mc_cid", "mc_eid",
    "_hsenc", "_hsmi", "_hsfp",
    "igshid", "share", "share_id",
    "spm", "scm", "pvid", "nsukey",
    "feature", "src", "source",
}


def _is_tracking(k: str) -> bool:
    lk = k.lower()
    return lk.startswith("utm_") or lk in TRACKING_PARAMS


def normalize_url(raw: str) -> str:
    """规范化 URL：scheme/host 小写、去 utm_* 和跟踪参数、去 fragment、去尾斜杠。"""
    raw = (raw or "").strip()
    parts = urlsplit(raw)
    q = [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True)
         if not _is_tracking(k)]
    path = parts.path
    if len(path) > 1:
        path = path.rstrip("/")
    new = parts._replace(
        scheme=parts.scheme.lower(),
        netloc=parts.netloc.lower(),
        path=path,
        query=urlencode(q),
        fragment="",
    )
    return urlunsplit(new)


# ---- 配置读写 ----

def _deep_merge(base: dict, override: dict) -> dict:
    out = dict(base)
    for k, v in override.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _deep_merge(out[k], v)
        else:
            out[k] = v
    return out


def _parse_toml(text: str) -> dict:
    """极简 TOML：section / key=value / 字符串/整数/布尔/数组。优先 tomllib。"""
    try:
        import tomllib
        import io
        return tomllib.loads(text)
    except Exception:
        pass
    result: dict = {}
    current = result
    for raw in text.splitlines():
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        m = re.match(r"^\[([^\]]+)\]$", line)
        if m:
            d = result
            for part in m.group(1).split("."):
                d = d.setdefault(part, {})
            current = d
            continue
        if "=" in line:
            key, val = line.split("=", 1)
            current[key.strip()] = _parse_value(val.strip())
    return result


def _parse_value(val: str):
    if val.startswith("[") and val.endswith("]"):
        inner = val[1:-1].strip()
        if not inner:
            return []
        return [_parse_value(v.strip().strip('"').strip("'")) for v in inner.split(",")]
    if (val.startswith('"') and val.endswith('"')) or (val.startswith("'") and val.endswith("'")):
        return val[1:-1]
    if val.lower() in ("true", "false"):
        return val.lower() == "true"
    try:
        return int(val)
    except ValueError:
        return val


def load_config() -> dict:
    cfg = _deep_merge({}, DEFAULT_CONFIG)
    if CONFIG_PATH.exists():
        try:
            user = _parse_toml(CONFIG_PATH.read_text(encoding="utf-8"))
            cfg = _deep_merge(DEFAULT_CONFIG, user)
        except Exception as e:
            print(f"[warn] 配置解析失败，用默认值：{e}", file=sys.stderr)
    if v := os.environ.get("OBSIDIAN_CLIPPER_VAULT"):
        cfg["vault"]["path"] = v
    return cfg


def save_config(cfg: dict) -> Path:
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    lines = ["# obsidian-clipper 配置（首次运行自动生成）", ""]

    def emit(section, items):
        lines.append(f"[{section}]")
        for k, v in items.items():
            if isinstance(v, bool):
                lines.append(f"{k} = {str(v).lower()}")
            elif isinstance(v, list):
                lines.append(f"{k} = [{', '.join(repr(x) for x in v)}]")
            elif isinstance(v, int):
                lines.append(f"{k} = {v}")
            else:
                lines.append(f"{k} = {v!r}")
        lines.append("")

    for section in ("vault", "services", "quality", "frontmatter", "paths", "images"):
        emit(section, cfg.get(section, {}))
    CONFIG_PATH.write_text("\n".join(lines), encoding="utf-8")
    return CONFIG_PATH


# ---- vault 发现 ----

def _scan_vaults() -> list[Path]:
    home = Path.home()
    candidates = [
        home / "Documents" / "Obsidian",
        home / "Documents",
        home / "Obsidian",
        home / "Library" / "Mobile Documents" / "iCloud~md~obsidian" / "Documents",
    ]
    hits, seen = [], set()
    for base in candidates:
        if not base.is_dir():
            continue
        try:
            for child in base.iterdir():
                if child.is_dir() and (child / ".obsidian").is_dir() and child not in seen:
                    hits.append(child)
                    seen.add(child)
        except PermissionError:
            continue
    return hits


def discover_vault(cfg: dict, interactive: bool = True) -> Path | None:
    configured = cfg.get("vault", {}).get("path", "")
    if configured:
        p = Path(configured).expanduser()
        if p.is_dir():
            return p
        print(f"[warn] 配置的 vault 路径不存在：{p}", file=sys.stderr)

    hits = _scan_vaults()
    if hits:
        if len(hits) == 1:
            return hits[0]
        if interactive:
            print("发现多个 Obsidian vault：", file=sys.stderr)
            for i, h in enumerate(hits, 1):
                print(f"  {i}. {h}", file=sys.stderr)
            try:
                choice = input("选择序号（回车取消）: ").strip()
                if choice.isdigit() and 1 <= int(choice) <= len(hits):
                    return hits[int(choice) - 1]
            except (EOFError, KeyboardInterrupt):
                return None
        return None

    if interactive:
        print("未找到 Obsidian vault。", file=sys.stderr)
        try:
            manual = input("请输入 vault 根目录绝对路径（回车取消）: ").strip()
            if manual:
                p = Path(manual).expanduser()
                if p.is_dir():
                    return p
                print(f"[warn] 路径不存在：{p}", file=sys.stderr)
        except (EOFError, KeyboardInterrupt):
            return None
    return None


# ---- Obsidian 附件目录读取 ----

def read_obsidian_attach_folder(vault_root) -> str | None:
    """读 <vault>/.obsidian/app.json 的 attachmentFolderPath。
    返回目录名；"./" 或空或绝对路径则返回 None（回退默认）。"""
    p = Path(vault_root) / ".obsidian" / "app.json"
    if not p.is_file():
        return None
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
        v = (d.get("attachmentFolderPath") or "").strip()
        if not v or v in (".", "./"):
            return None  # "当前文件夹"语义，复杂，回退默认
        if v.startswith("/"):
            return None  # 绝对路径，超出 vault，回退
        return v
    except Exception:
        return None


def resolve_attach_folder(cfg: dict, vault_root) -> str:
    """附件根目录：cfg 显式 > Obsidian app.json > 默认 attachments。"""
    folder = cfg.get("images", {}).get("folder", "")
    if folder:
        return folder
    obs = read_obsidian_attach_folder(vault_root)
    if obs:
        return obs
    return "attachments"


def render_template(template: str, variables: dict) -> str:
    """渲染路径模板：{noteName}/{date}/{tag}/{site}/{YYYY}/{MM}/{DD}/{timestamp}。
    未知变量留空；每段做文件名安全化；返回相对路径（可含多级 /）。"""
    if not template:
        return ""
    raw = re.sub(r"\{(\w+)\}", lambda m: str(variables.get(m.group(1), "")), template)
    parts = [safe_filename(p, max_len=80) for p in raw.split("/") if p.strip()]
    return "/".join(parts)


def path_vars(title: str = "", tag: str = "", url: str = "") -> dict:
    """构建路径模板变量（文章和图片共用）。"""
    host = urlsplit(url).hostname or ""
    if host.startswith("www."):
        host = host[4:]
    now = datetime.now()
    return {
        "noteName": safe_filename(title),
        "date": now.strftime("%Y-%m-%d"),
        "YYYY": now.strftime("%Y"),
        "MM": now.strftime("%m"),
        "DD": now.strftime("%d"),
        "timestamp": now.strftime("%Y%m%d-%H%M%S"),
        "tag": tag or "",
        "site": safe_filename(host, max_len=40) if host else "",
    }


def resolve_attach_path(cfg: dict, vault_root) -> Path:
    """图片落盘目录 = 附件根 / [subdir 固定子目录] / [按 date_layout 的日期分层]。
    例：folder=attachments（或 app.json）、subdir=image、date_layout=day
        → attachments/image/2026/07/19/"""
    base = Path(vault_root) / resolve_attach_folder(cfg, vault_root)
    subdir = (cfg.get("images", {}).get("subdir") or "").strip()
    for part in subdir.split("/"):
        part = part.strip()
        if not part:
            continue
        cleaned = safe_filename(part, max_len=40)
        if cleaned and cleaned != "untitled":
            base = base / cleaned
    layout = cfg.get("images", {}).get("date_layout", "day")
    now = datetime.now()
    if layout == "year":
        base = base / now.strftime("%Y")
    elif layout == "month":
        base = base / now.strftime("%Y") / now.strftime("%m")
    elif layout == "day":
        base = base / now.strftime("%Y") / now.strftime("%m") / now.strftime("%d")
    # none 或未知：不加日期分层
    base.mkdir(parents=True, exist_ok=True)
    return base


# ---- 文件名安全化 / 去重 / 路径 ----

_ILLEGAL = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_WIN_RESERVED = {"con", "prn", "aux", "nul"} | {
    f"{n}{i}" for n in ("com", "lpt") for i in range(1, 10)
}


def safe_filename(title: str, max_len: int = 80) -> str:
    name = _ILLEGAL.sub(" ", title or "")
    name = re.sub(r"\s+", " ", name).strip().strip(".")
    if not name:
        name = "untitled"
    if name.lower() in _WIN_RESERVED:
        name = f"_{name}"
    if len(name) > max_len:
        name = name[:max_len].rstrip()
    return name


def source_hash(url: str) -> str:
    return hashlib.sha256(url.strip().encode("utf-8")).hexdigest()[:16]


def find_existing(root, url: str) -> Path | None:
    target = normalize_url(url)
    needles = [f'source: "{target}"', f"source: {target}"]
    root = Path(root)
    for md in root.rglob("*.md"):
        try:
            head = md.read_text(encoding="utf-8", errors="ignore")[:2048]
        except Exception:
            continue
        if any(n in head for n in needles):
            return md
    return None


def resolve_note_path(root, cfg: dict, title: str, tag: str | None, url: str = "") -> Path:
    """按 paths.note_template 解析文章落盘路径：末段=文件名主体，前面=目录。"""
    variables = path_vars(title, tag or "", url)
    tmpl = cfg.get("paths", {}).get("note_template", "Clippings/{noteName}")
    rel = render_template(tmpl, variables)
    parts = [p for p in rel.split("/") if p] or ["untitled"]
    base_name = safe_filename(parts[-1])
    dirs = parts[:-1]
    base = Path(root).joinpath(*dirs) if dirs else Path(root)
    base.mkdir(parents=True, exist_ok=True)
    path = base / f"{base_name}.md"
    n = 2
    while path.exists():
        path = base / f"{base_name}-{n}.md"
        n += 1
    return path


def assert_within_root(path, root) -> Path:
    resolved = Path(path).resolve()
    root_resolved = Path(root).resolve()
    try:
        resolved.relative_to(root_resolved)
    except ValueError:
        raise ValueError(f"目标路径逃出 vault 根：{resolved} 不在 {root_resolved} 下")
    return resolved


def today(fmt: str = "%Y-%m-%d") -> str:
    return datetime.now().strftime(fmt)
