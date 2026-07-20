# 抓取服务参考

剪藏链路三级降级：Jina → Firecrawl → magic-html-api。每级跑完做质量校验（见 quality.md），达标即停。

## 1. Jina Reader（主力，默认匿名）

- 端点：`https://r.jina.ai/{URL}`
- 匿名：无需 key，约 20 RPM（按 IP）。**默认配置即此模式，开箱即用。**
- 带 key：免费注册 [jina.ai](https://jina.ai/)，约 500 RPM，不易被限。
- 请求头：
  - `Accept: application/json`（拿结构化 title/publishedTime）
  - `X-Return-Format: markdown`
  - `Authorization: Bearer {key}`（可选）
- 响应 JSON：`data.title` / `data.content`（markdown）/ `data.publishedTime`
- 亮点：能绕过很多登录墙（Medium 付费墙、知乎盐选、推特登录墙）。
- 翻车点：匿名用多了触发限流（"昨天能用今天挂了"基本是这原因）→ 配 key。

代码：`src/fetchers.go::fetchJina`

## 2. Firecrawl（JS 重站备选）

- 端点：`POST https://api.firecrawl.dev/v1/scrape`
- 额度：官方免费 **1000 credits/月**（月重置，无需信用卡），1 credit ≈ 1 页。
- 需配 `firecrawl_api_key`，未配则跳过该级。
- 请求体：`{"url": "...", "formats": ["markdown"]}`
- 响应：`data.markdown` + `data.metadata.{title, publishedDate}`
- 亮点：默认启无头浏览器渲染，React/Vue/Next.js 站稳。
- 自托管：开源（MIT），`docker compose up` 后无限量，但**不带** Fire-engine（抗 Cloudflare 专有层）。当前 skill 不接自托管端点，仅用官方 API。

代码：`src/fetchers.go::fetchFirecrawl`

## 3. magic-html-api（中文站专用）

- 端点：`GET {base}/api/extract?url=...&output_format=markdown`
- 需配 `magic_html_url`（自部署或公共实例，如 `https://magic-html-api.vercel.app`），未配则跳过。
- 亮点：自动识别 article / forum / weixin / zhihu 等类型，微信/知乎/论坛提取干净。
- 自部署：Vercel 一键部署，完全免费。
- fallback：magic-html 本身失败时会内部降级到 jina-ai/reader（服务端行为，对调用方透明）。

代码：`src/fetchers.go::fetchMagicHTML`

## 配置全部留空 = 纯匿名

三个 key/url 都不填时，链路实际只跑 Jina 匿名。这是开箱默认形态，覆盖约 80% 剪藏场景。要覆盖 JS 重站/中文反爬站，再按需填后两级。
