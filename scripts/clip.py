#!/usr/bin/env python3
"""obsidian-clipper 主入口。

用法：
    python3 clip.py <URL> [flags]
    python3 clip.py doctor
    python3 clip.py init

flags: --tag --folder --service --force --dry-run --no-images --convert-to

退出码：0 成功 / 1 全部抓取失败 / 2 去重命中 / 3 vault 未找到 / 4 参数错误
"""
from __future__ import annotations

import sys
import json
import argparse

import vault
import fetchers
import extract
import images

# doctor/init 子命令识别（不含 -）
SUBCOMMANDS = {"doctor", "init"}

VERSION = "1.0.0"


def _emit(v) -> str:
    return json.dumps(v, ensure_ascii=False, indent=2)


def _run_fetchers(url, chain, svc_cfg, min_words):
    """跑抓取链。返回 (result|None, used|None, fell_back[], errors[])。"""
    fell_back, errors = [], []
    for fn in chain:
        name = fn.__name__.replace("fetch_", "")
        try:
            res = fn(url, **svc_cfg)
        except Exception as e:
            errors.append(f"{name}: {e}")
            fell_back.append(name)
            continue
        cleaned = extract.clean_markdown(res.get("content", ""))
        wc = extract.word_count(cleaned)
        title = extract.derive_title(res)
        had_title = bool(title) and title != "untitled"
        if not had_title or wc < min_words:
            errors.append(f"{name}: 质量不达标（title={had_title}, words={wc}<{min_words}）")
            fell_back.append(name)
            continue
        res["content"] = cleaned
        res["title"] = title
        return res, name, fell_back, errors
    return None, None, fell_back, errors


def _build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="obsidian-clipper",
        description="剪藏网页到 Obsidian vault（干净 Markdown + frontmatter + 图片转 webp）",
        epilog=(
            "子命令：\n"
            "  doctor   自检：服务连通 / vault / Pillow / 路径\n"
            "  init     交互式首次配置引导\n\n"
            "示例：\n"
            "  clip.py https://example.com/art --tag AI\n"
            "  clip.py https://example.com/art --dry-run\n"
            "  clip.py doctor"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
        add_help=False,
    )
    p.add_argument("url", nargs="?", help="要剪藏的网页 URL")
    p.add_argument("--tag", default=None, help="附加 tag（进 frontmatter；note_template 含 {tag} 时同时分目录）")
    p.add_argument("--folder", default=None, help="临时把文章目录前缀设为 NAME（note_template = NAME/{noteName}）")
    p.add_argument("--service", default=None,
                   choices=["jina", "firecrawl", "magic_html"], help="只用指定服务，跳过自动降级")
    p.add_argument("--force", action="store_true", help="去重命中时覆盖已有文件")
    p.add_argument("--dry-run", action="store_true", help="只抓取清洗，不写盘")
    p.add_argument("--no-images", action="store_true", help="跳过图片下载")
    p.add_argument("--convert-to", default=None, choices=["webp", "jpeg", "original"],
                   help="临时覆盖图片转换格式")
    p.add_argument("-V", "--version", action="version", version=f"obsidian-clipper {VERSION}")
    p.add_argument("-h", "--help", action="help")
    return p


def main() -> int:
    # 子命令分派（不经过 argparse，避免 URL 校验干扰）
    raw = [a for a in sys.argv[1:] if a in SUBCOMMANDS]
    if raw:
        return _run_subcommand(raw[0])

    parser = _build_parser()
    args = parser.parse_args()
    if not args.url:
        # 没给 URL：打印 help（子命令也提示）
        parser.print_help(sys.stderr)
        return 4

    url = args.url.strip()
    if not url.startswith(("http://", "https://")):
        print("错误：URL 必须以 http:// 或 https:// 开头", file=sys.stderr)
        return 4
    norm_url = vault.normalize_url(url)

    cfg = vault.load_config()

    # ---- 抓取链 ----
    min_words = int(cfg["quality"].get("min_words", 200))
    svc_cfg = cfg["services"]
    if args.service == "jina":
        chain = [fetchers.fetch_jina]
    elif args.service == "firecrawl":
        chain = [fetchers.fetch_firecrawl]
    elif args.service == "magic_html":
        chain = [fetchers.fetch_magic_html]
    else:
        chain = list(fetchers.FETCH_CHAIN)

    result, used, fell_back, errs = _run_fetchers(url, chain, svc_cfg, min_words)
    if result is None:
        print(_emit({"error": "all_fetchers_failed", "url": url, "attempts": errs}),
              file=sys.stderr)
        return 1

    # ---- 组装 frontmatter ----
    tags = list(cfg["frontmatter"].get("default_tags", ["clipping"]))
    if args.tag:
        tags.append(args.tag)
    meta = {
        "title": result["title"],
        "source": norm_url,
        "author": extract.derive_author(result),
        "published": result.get("published", ""),
        "tags": tags,
        "service": used,
    }
    date_fmt = cfg["frontmatter"].get("date_format", "%Y-%m-%d")
    fm = extract.build_frontmatter(meta, date_fmt)
    title = meta["title"]

    if args.dry_run:
        note = fm + "\n\n" + result["content"] + "\n"
        print(_emit({
            "status": "dry_run", "title": title,
            "words": extract.word_count(result["content"]),
            "service_used": used, "fell_back_to": fell_back,
            "preview": note[:500],
        }))
        return 0

    # ---- vault 发现 ----
    vault_root = vault.discover_vault(cfg, sys.stdin.isatty())
    if vault_root is None:
        print(_emit({
            "error": "vault_not_found",
            "hint": "在有 TTY 的终端执行一次以完成首次配置，或设置环境变量 "
                    "OBSIDIAN_CLIPPER_VAULT=<vault 路径>",
            "config_path": str(vault.CONFIG_PATH),
        }), file=sys.stderr)
        return 3
    if not cfg["vault"].get("path"):
        cfg["vault"]["path"] = str(vault_root)
        try:
            vault.save_config(cfg)
        except Exception as e:
            print(f"[warn] 配置写入失败（不影响本次剪藏）：{e}", file=sys.stderr)

    # ---- 去重 ----
    if not args.force:
        existing = vault.find_existing(vault_root, norm_url)
        if existing:
            print(_emit({"status": "duplicate", "existing": str(existing), "url": url}),
                  file=sys.stderr)
            return 2

    # ---- 图片离线下载 ----
    body = result["content"]
    img_stats = None
    if cfg["images"].get("enabled", True) and not args.no_images:
        body, img_stats = images.process_images(
            body, url, vault_root, cfg, convert_to=args.convert_to)
    note = fm + "\n\n" + body + "\n"
    wc = extract.word_count(body)

    # ---- 写盘 ----
    if args.folder:
        cfg.setdefault("paths", {})["note_template"] = f"{args.folder}/{{noteName}}"
    path = vault.resolve_note_path(vault_root, cfg, title, args.tag, url=url)
    path = vault.assert_within_root(path, vault_root)
    if args.force:
        direct = path.parent / (vault.safe_filename(title) + ".md")
        try:
            path = vault.assert_within_root(direct, vault_root)
        except Exception:
            pass
    path.write_text(note, encoding="utf-8")

    out = {
        "status": "ok", "path": str(path), "title": title,
        "words": wc, "service_used": used, "fell_back_to": fell_back,
    }
    if img_stats and any(img_stats.values()):
        out["images"] = img_stats
    print(_emit(out))
    return 0


# ---- 子命令 ----

def _run_subcommand(name: str) -> int:
    if name == "doctor":
        return run_doctor()
    if name == "init":
        return run_init()
    return 4


def run_doctor() -> int:
    cfg = vault.load_config()
    print("obsidian-clipper doctor")
    print("=======================")
    print(f"配置文件: {vault.CONFIG_PATH}")
    print(f"Python  : {sys.version.split()[0]}")
    print(f"Pillow  : {'✓ 可用' if images.HAS_PIL else '✗ 未装（图片转换将跳过，保持原格式）'}")
    print(f"最小字数: {cfg['quality'].get('min_words', 200)}\n")

    vault_root = vault.discover_vault(cfg, False)
    if vault_root:
        attach = vault.resolve_attach_folder(cfg, vault_root)
        obs = vault.read_obsidian_attach_folder(vault_root)
        src = "（来自 Obsidian app.json）" if obs and not cfg["images"].get("folder") else ""
        note_tmpl = cfg.get("paths", {}).get("note_template", "Clippings/{noteName}")
        img_dir = vault.resolve_attach_path(cfg, vault_root)
        try:
            img_rel = str(img_dir.relative_to(vault_root))
        except ValueError:
            img_rel = str(img_dir)
        print(f"Vault:    {vault_root}  ✓")
        print(f"附件根:   {attach} {src}")
        print(f"文章模板: {note_tmpl}")
        print(f"图片目录: {img_rel}/\n")
    else:
        print("Vault:   ✗ 未找到（设 OBSIDIAN_CLIPPER_VAULT 或跑 init）\n")

    print("服务连通性:")
    import time
    results = []

    # Jina（实际请求，免费）
    t = time.time()
    try:
        r = fetchers.fetch_jina("https://example.com", **cfg["services"])
        ok = bool(r.get("content"))
        results.append(("Jina Reader", ok, time.time() - t,
                        "带 key" if cfg["services"].get("jina_api_key") else "匿名"))
    except Exception as e:
        results.append(("Jina Reader", False, time.time() - t, f"失败: {e}"))

    # Firecrawl（只测 TCP，省 credit）
    if cfg["services"].get("firecrawl_api_key"):
        ok, lat = _probe_tcp("api.firecrawl.dev", 443)
        results.append(("Firecrawl", ok, lat, "key 已配" if ok else "连不上 api.firecrawl.dev"))
    else:
        results.append(("Firecrawl", True, 0, "未配置（可选，Jina 失败的降级）"))

    # magic-html（只测 host）
    if cfg["services"].get("magic_html_url"):
        from urllib.parse import urlsplit
        p = urlsplit(cfg["services"]["magic_html_url"])
        port = p.port or (443 if p.scheme == "https" else 80)
        ok, lat = _probe_tcp(p.hostname, port)
        results.append(("magic-html", ok, lat, "url 已配" if ok else f"连不上 {p.hostname}"))
    else:
        results.append(("magic-html", True, 0, "未配置（可选，中文站兜底）"))

    any_ok = any(r[1] for r in results)
    for name, ok, lat, note in results:
        mark = "✓" if ok else "✗"
        latency = f" ({lat:.2f}s)" if lat else ""
        print(f"  {name:<12} {mark}{latency}  {note}")

    print()
    healthy = any_ok and vault_root is not None
    if healthy:
        print("结论: ✓ 可以正常剪藏。")
        return 0
    if not any_ok:
        print("结论: ✗ 所有抓取服务都不通 —— 配 key 或检查网络/代理。")
    else:
        print("结论: ✗ 抓取可用但 vault 未找到 —— 跑 init 配置 vault 路径。")
    return 1


def _probe_tcp(host, port, timeout=8):
    import socket, time as _t
    t = _t.time()
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True, _t.time() - t
    except Exception:
        return False, _t.time() - t


def run_init() -> int:
    if not sys.stdin.isatty():
        print("init 需要交互式终端（TTY）。或手动编辑配置：", file=sys.stderr)
        print(f"  {vault.CONFIG_PATH}", file=sys.stderr)
        print("  模板见 skill 目录下的 config.toml.example", file=sys.stderr)
        return 3

    cfg = vault.load_config()
    print("obsidian-clipper init —— 首次配置引导")
    print("===============================")

    # [1/2] vault
    print("\n[1/2] Obsidian vault")
    v = vault.discover_vault(cfg, True)
    if v is None:
        print("未确定 vault 路径，退出。", file=sys.stderr)
        return 3
    cfg["vault"]["path"] = str(v)
    print(f"  → {v}")

    # [2/2] 服务 key（均可回车跳过）
    # 路径模板用默认（文章 Clippings/{noteName}、图片 <附件根>/{noteName}），
    # 进阶自定义见 config.toml.example 的 [paths] / [images] 模板说明
    print("\n[2/2] 抓取服务（均可回车跳过；匿名 Jina 开箱即用）")
    print("      路径模板用默认，进阶改 config.toml 的 [paths] / [images]")
    def ask(msg, key):
        cur = cfg["services"].get(key, "")
        val = input(msg).strip()
        if val:
            cfg["services"][key] = val
    ask(f"  Jina API key      [{cur if cfg['services'].get('jina_api_key') else '匿名'}]: ", "jina_api_key")
    ask("  Firecrawl API key : ", "firecrawl_api_key")
    ask("  magic-html 服务URL: ", "magic_html_url")

    try:
        vault.save_config(cfg)
    except Exception as e:
        print(f"配置写入失败：{e}", file=sys.stderr)
        return 1
    print(f"\n✓ 配置已写入 {vault.CONFIG_PATH}")
    print("\n运行自检...")
    return run_doctor()


if __name__ == "__main__":
    sys.exit(main())
