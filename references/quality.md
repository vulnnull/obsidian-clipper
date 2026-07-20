# 质量校验与降级规则

## 质量校验（每级抓取后立即跑）

一个抓取结果要"达标"才算成功，否则记原因、降级到下一级：

1. **标题非空**：`deriveTitle()` 能抠出标题（从 `result.title` 或正文首个 `# 标题`，再不行用 URL netloc）。
2. **正文字数 ≥ `quality.min_words`**（默认 200）：`wordCount()` 去掉代码块、markdown 标记、URL 后，中文按字 + 英文按词计数。

不达标 → `fell_back_to` 记下该服务名 + 原因，进下一级。

## 降级日志

结果 JSON 的 `fell_back_to` 数组记录被跳过的服务。例：
```json
{"service_used": "magic_html", "fell_back_to": ["jina", "firecrawl"]}
```
含义：Jina 正文太短、Firecrawl 没配 key，最终 magic-html 拿到了。

## 常见翻车案例

| 现象 | 原因 | 处理 |
|---|---|---|
| Jina 返回正文很短 / 只有标题 | 匿名限流、或站点需要 JS 渲染 | 配 Jina key；或填 Firecrawl key |
| Firecrawl 报 402/403 | 免费额度用尽 / key 无效 | 检查额度，换 key |
| 微信公众号抓不到 author | Jina 不返回公众号名 | 配 magic-html；或人工补 |
| 全部失败（退出码 1） | 硬反爬 / 付费墙 / Cloudflare | 本 skill 不绕，如实报告用户 |
| 正文里混着导航/cookie 文字 | 清洗规则没覆盖 | 在 `src/extract.go::noisePatterns` 加规则 |

## 阈值调参

`config.toml` 的 `[quality] min_words`：
- 调小（如 50）：短引用/片段也能入库，但容易放过噪声页面
- 调大（如 500）：更严，但可能误杀短文/速读卡片
- 默认 200 适合一般文章

## 去重规则

`findExisting()` 扫描 vault 下所有 `.md` 的前 2KB，匹配 frontmatter 里 `source:` 字段（忽略尾部斜杠差异）。命中 → 退出码 2，不覆盖；`--force` 覆盖。
