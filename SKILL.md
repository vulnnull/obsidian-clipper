---
name: obsidian-clipper
description: Clip a web page into an Obsidian vault as clean Markdown with YAML frontmatter, and download images locally (converted to webp) as Obsidian wikilinks. Use when the user gives a URL and wants it saved/clipped/archived to Obsidian, or says "剪藏/收藏/存下这个链接/把这个网页存到笔记里". Multi-service fallback (Jina Reader → Firecrawl → magic-html-api), auto-discovers vault, reads Obsidian's attachment folder setting, dedupes by normalized URL. Python + Pillow (pip install pillow) for webp conversion.
---

# obsidian-clipper

把一个 URL 剪藏进 Obsidian vault：干净 Markdown + frontmatter + **图片离线下载（转 webp）**。

## 何时触发

用户给 URL 想存进 Obsidian / 笔记 / 知识库时：「剪藏/收藏/存下这个链接」「clip this URL」。

## 调用

```bash
python3 ~/.claude/skills/obsidian-clipper/scripts/clip.py <URL> [flags]
python3 ~/.claude/skills/obsidian-clipper/scripts/clip.py doctor
python3 ~/.claude/skills/obsidian-clipper/scripts/clip.py init
```

**子命令**：
- `<URL> [flags]` — 剪藏（默认）
- `doctor` — 自检（服务连通/vault/配置/Pillow/路径）。用户报「剪不了/不知道哪通」时首选
- `init` — 交互式首次配置（vault + 三个 key）；路径模板用默认，进阶改 `config.toml`

**flags**：`--tag TAG`（tag+子目录）、`--folder`、`--service jina|firecrawl|magic_html`、`--force`（覆盖去重）、`--dry-run`（不写盘）、`--no-images`（跳过图片）、`--convert-to webp|jpeg|original`、`-V/--version`

**首选**带 `--dry-run` 先确认质量再正式剪。

## 解读输出

成功（退出码 0）stdout JSON：
```json
{"status":"ok","path":".../Clippings/AI/标题.md","title":"...","words":3188,
 "service_used":"jina","fell_back_to":[],
 "images":{"downloaded":7,"converted":7,"failed":0,"skipped":0}}
```
- `service_used` 最终用的服务；`fell_back_to` 被跳过的级
- `images.converted` 实际转 webp 的图数（需 Pillow）

退出码：0 成功 / 1 全失败 / 2 去重命中 / 3 vault 未找到 / 4 参数错误

## 依赖

- **Python 3.9+**（标准库即可跑抓取/剪藏/图片下载）
- **Pillow**（`pip install pillow`）：图片转 webp/jpeg 必需。**未装则图片保持原格式、其他功能不受影响**，`doctor` 会提示

## 配置（可选）

默认匿名 Jina + 图片转 webp + 路径模板，开箱即用。增强编辑 `~/.config/obsidian-clipper/config.toml`（模板 `config.toml.example`，里面有完整的路径模板示范）：

```toml
[services]
jina_api_key = "..."          # 提速 500 RPM
firecrawl_api_key = "..."     # JS 重站兜底（免费 1000/月）
magic_html_url = "..."        # 中文站兜底

[paths]
# 文章路径模板，末段=文件名，支持 {noteName}/{date}/{tag}/{site}/{YYYY}/{MM}/{DD}
note_template = "Clippings/{noteName}"

[images]
folder = ""                   # 附件根（留空 → 读 Obsidian .obsidian/app.json）
subdir = ""                   # 附件根下的固定子目录（如 "image"，可多级 "a/b"）
date_layout = "day"           # 再按日期分层：none/year/month/day
convert_to = "webp"
# 完整示范见 config.toml.example
```

**文章路径模板**变量：`{noteName}` `{date}` `{tag}` `{site}` `{YYYY}` `{MM}` `{DD}` `{timestamp}`。**图片目录** = 附件根 + `subdir`（你指定的固定子目录，如 `image`）+ 按 `date_layout` 日期分层（day→`/image/2026/07/19/`）。

环境变量：`OBSIDIAN_CLIPPER_VAULT`（vault 路径）、`OBSIDIAN_CLIPPER_CONFIG_DIR`（配置目录）。

## 行为边界

- **不做**浏览器登录态/付费墙绕过——抓不到如实报告（退出码 1）
- **去重**按规范化 URL（去 utm/fragment/尾斜杠），命中默认不覆盖
- frontmatter 默认字段：`title / source / author / published / clipped / tags / service`
- 图片附件目录默认读 Obsidian 自己的设置（`.obsidian/app.json`），保持一致
