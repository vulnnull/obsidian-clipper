<div align="center">

# 📇 obsidian-clipper

**把网页一键剪藏进 Obsidian vault —— 干净 Markdown · 图片离线转 webp · 路径全可配**

[![Python](https://img.shields.io/badge/python-3.9+-blue.svg)](https://www.python.org/)
[![Pillow](https://img.shields.io/badge/Pillow-webp%20%E2%9C%93-green.svg)](#依赖)
[![License](https://img.shields.io/badge/license-MIT-green.svg)](#许可)
[![Platform](https://img.shields.io/badge/platform-mac%20%7C%20linux%20%7C%20win-lightgrey.svg)](#依赖)

三级降级抓取 · vault 自动发现 · 附件目录读 Obsidian 设置 · URL 规范化去重

</div>

---

## 📑 目录

- [✨ 特性](#-特性)
- [📦 依赖与安装](#-依赖与安装)
- [🚀 快速开始](#-快速开始)
- [🧭 命令参考](#-命令参考)
- [⚙️ 配置](#️-配置)
- [📁 路径规则](#-路径规则)
- [🖼️ 图片处理](#️-图片处理)
- [❓ FAQ](#-faq)
- [🚧 限制](#-限制)
- [📄 许可](#-许可)

---

## ✨ 特性

- 🕳️ **零配置开箱即用** —— 匿名 Jina，装完就能剪
- 🔀 **三级降级抓取** —— `Jina Reader → Firecrawl → magic-html`，任一级失败自动切下一级
- 🖼️ **图片离线归档** —— 下载到本地 · 转 **webp 省空间** · 改写为 `![[name]]` wikilink · 带 Referer 反防盗链（微信/知乎图床必需）· 时间戳命名
- 🧩 **路径灵活可配** —— 文章用模板（`{noteName}`/`{site}`/`{date}`/`{tag}`）；图片 = 附件根 + 自定义子目录 + 日期分层
- 🔗 **附件根读 Obsidian 设置** —— 自动用 `vault/.obsidian/app.json` 的 `attachmentFolderPath`，和 Obsidian 附件行为一致
- 🔁 **URL 规范化去重** —— 带不带 `utm_*` / `#fragment` / 尾斜杠都算同一条
- 🧹 **干净输出** —— 去广告/导航/cookie 残留，标准 frontmatter
- 🩺 **`doctor` 自检 + `init` 引导** —— 一条命令看清当前状态

---

## 📦 依赖与安装

| 依赖 | 用途 | 必需 |
|---|---|---|
| **Python 3.9+** | 运行（标准库） | ✅ |
| **Pillow** | 图片转 webp/jpeg（不装则图片保持原格式，其他功能不受影响） | 可选 |

```bash
pip install -r ~/.claude/skills/obsidian-clipper/requirements.txt
# 或
pip install pillow
```

> macOS Homebrew Python 装 Pillow 遇 PEP 668：`python3 -m pip install --user --break-system-packages pillow`

---

## 🚀 快速开始

```bash
SKILL=~/.claude/skills/obsidian-clipper/scripts/clip.py

# 0) 装图片转换依赖（可选，但推荐）
pip install pillow

# 1) 交互式配置（选 vault、填 key；路径用默认即可）
python3 $SKILL init

# 2) 先 dry-run 看质量（不写盘）
python3 $SKILL https://example.com/article --dry-run

# 3) 正式剪藏
python3 $SKILL https://example.com/article --tag AI

# 4) 自检（看服务连通 / Pillow / vault / 实际路径）
python3 $SKILL doctor
```

剪藏完成后，stdout 是结构化 JSON，agent / 脚本可直接消费：

```json
{
  "status": "ok",
  "path": "/vault/Clippings/标题.md",
  "title": "标题",
  "words": 3188,
  "service_used": "jina",
  "fell_back_to": [],
  "images": {"downloaded": 7, "converted": 7, "failed": 0, "skipped": 0}
}
```

---

## 🧭 命令参考

```
clip.py <URL> [flags]     剪藏（默认）
clip.py doctor            自检：服务连通 / vault / Pillow / 路径
clip.py init              交互式首次配置引导
clip.py -V, --version     版本号
```

**flags**（顺序任意）：

| 参数 | 说明 |
|---|---|
| `<URL>` | 要剪藏的网页 |
| `--tag TAG` | 附加 tag（进 frontmatter tags；`note_template` 含 `{tag}` 时同时分目录）|
| `--folder NAME` | 临时把文章目录前缀设为 `NAME`（`note_template = NAME/{noteName}`）|
| `--service` | 只用指定服务（`jina` / `firecrawl` / `magic_html`）|
| `--force` | 去重命中时覆盖已有文件 |
| `--dry-run` | 只抓取清洗，不写盘 |
| `--no-images` | 跳过图片下载 |
| `--convert-to` | 临时覆盖图片格式（`webp` / `jpeg` / `original`）|

**退出码**：`0` 成功 · `1` 全失败 · `2` 去重命中 · `3` vault 未找到 · `4` 参数错误

---

## ⚙️ 配置

`~/.config/obsidian-clipper/config.toml`（模板见 `config.toml.example`，或跑 `init`）：

```toml
[vault]
path = ""                # 留空自动探测

[services]
jina_api_key = ""        # jina.ai 免费注册（提速到 500 RPM）
firecrawl_api_key = ""   # firecrawl.dev 免费 1000/月（JS 重站兜底）
magic_html_url = ""      # 中文站兜底（自部署的 magic-html-api）

[quality]
min_words = 200          # 正文最少字数，不达标触发降级

[frontmatter]
date_format = "%Y-%m-%d"
default_tags = ["clipping"]

[paths]
# 文章路径模板（相对 vault 根），末段=文件名，前面=目录
note_template = "Clippings/{noteName}"

[images]
enabled = true
folder = ""              # 附件根（留空 → 读 .obsidian/app.json → 回退 attachments）
subdir = ""              # 附件根下的固定子目录（如 "image"，可多级 "a/b"）
date_layout = "day"      # none | year | month | day（再按日期分层）
convert_to = "webp"      # webp | jpeg | original
quality = 80
name_format = "timestamp"  # 20260719-143501-a1b2c3.webp
concurrency = 4
referer = true           # 反防盗链（微信/知乎必需）
timeout_sec = 30
max_size_mb = 10
```

**环境变量**：`OBSIDIAN_CLIPPER_VAULT`（vault 路径）、`OBSIDIAN_CLIPPER_CONFIG_DIR`（配置目录）、`OC_JINA_BASE` / `OC_FIRECRAWL_BASE`（自托管端点）。

---

## 📁 路径规则

### 文章（`[paths] note_template`）

模板，末段=文件名，前面=目录。变量：`{noteName}` `{date}` `{tag}` `{site}` `{YYYY}` `{MM}` `{DD}` `{timestamp}`，每段自动安全化，未知留空。

| 模板 | 文章落盘 |
|---|---|
| `Clippings/{noteName}`（默认）| `Clippings/标题.md` |
| `Clippings/{tag}/{noteName}` | `Clippings/AI/标题.md` |
| `Clippings/{date}/{noteName}` | `Clippings/2026-07-19/标题.md` |
| `Clippings/{site}/{noteName}` | `Clippings/mp.weixin.qq.com/标题.md` |
| `{YYYY}/{MM}/{noteName}` | `2026/07/标题.md` |

### 图片（`[images] folder` + `subdir` + `date_layout`）

图片目录 = **附件根 + 你指定的子目录 + 日期分层**，不按文章标题：

```
<vault>/ <附件根> / <subdir> / <日期分层> / <文件名>
         ↑ folder    ↑ subdir  ↑ date_layout  ↑ name_format
```

| 配置组合 | 图片落盘（folder=attachments 为例）|
|---|---|
| `subdir="image"` `date_layout="day"` | `attachments/image/2026/07/20/xxx.webp` |
| `subdir="image"` `date_layout="month"` | `attachments/image/2026/07/xxx.webp` |
| `subdir="imgs/clip"` `date_layout="year"` | `attachments/imgs/clip/2026/xxx.webp`（可多级）|
| `subdir=""`（留空）`date_layout="day"` | `attachments/2026/07/20/xxx.webp`（无子目录前缀）|
| `subdir="image"` `date_layout="none"` | `attachments/image/xxx.webp`（不分日期）|

> 附件根 `folder` 留空时，自动读 Obsidian 的 `.obsidian/app.json` 的 `attachmentFolderPath`，再回退 `attachments`。`doctor` 会显示最终实际路径。

---

## 🖼️ 图片处理

| 模式 | 说明 |
|---|---|
| **`webp`**（默认）| 省 50-80%，支持透明，需 Pillow |
| `jpeg` | 有损、不支持透明（Pillow 转 RGB 白底）|
| `original` | 不转换，保持原图 |

- 文件名 `时间戳-url短hash.ext`（如 `20260719-143501-a1b2c3.webp`），排序友好且唯一
- 并发下载（`concurrency`），单图失败不阻断（保留原远程 URL）
- 自动带 Referer（原站域名），绕过微信/知乎图床防盗链

---

## ❓ FAQ

<details>
<summary><b>不知道配对没？</b></summary>

跑 `doctor`——测各服务连通 + Pillow + vault + 附件目录 + 最终路径，给结论。
</details>

<details>
<summary><b>Jina 连不上？</b></summary>

通常是网络/代理问题（`r.jina.ai` 在部分地区被限）。配 `firecrawl_api_key`，Jina 失败会自动降级 Firecrawl。
</details>

<details>
<summary><b>图片没转 webp？</b></summary>

`pip install pillow`，`doctor` 会检测是否可用。Pillow 没装时图片保持原格式，其他功能不受影响。
</details>

<details>
<summary><b>微信公众号图下载 403？</b></summary>

代码已自动带 Referer（原站域名）。仍 403 多半是该图已被删除或需登录。
</details>

<details>
<summary><b>同一篇文章剪了两次？</b></summary>

不会。去重按规范化 URL（去 utm/fragment/尾斜杠）。除非你加 `--force`。
</details>

---

## 🚧 限制

- ⛔ 不绕登录墙 / 付费墙 / Cloudflare 硬反爬（抓不到如实报告）
- ⛔ webp 转换需 Pillow（不装则保持原格式）
- ⛔ 一次性剪藏，不做订阅 / RSS / 监控

---

## 📄 许可

MIT
