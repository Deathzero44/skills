---
name: read-x-post
description: 读取 X (Twitter) 帖子正文、评论区与搜索结果。当用户发送 x.com 或 twitter.com 帖子链接要求总结、查看、看评论区，或要求在 X 上搜索内容时使用。
---

# 读取 X (Twitter) 帖子、评论区与搜索结果

链接格式：`https://x.com/<user>/status/<id>`（或 `twitter.com`），`<id>` 是数字帖子 ID。

## 方法总览（2026-12-21 实测）

| 需求 | 首选方法 | 说明 |
| :--- | :--- | :--- |
| 单帖正文 / 引用 / 媒体 / X Article | **FxTwitter v2 API** | 免费免 Key、免登录、最快 |
| 某条帖子的评论区 / 长串 | **FxTwitter v2 `/2/conversation/{id}`** | 免登录，默认按点赞排序，支持 cursor 翻页 |
| 搜索、关注列表关键词、书签/历史 | **Orca 内嵌浏览器** | 复用已登录的 X 会话；也可作为评论区兜底 |
| 普通网页 / 单帖主帖 / 搜索页快速浏览 | opencode `browse` MCP | 后台 Edge 标签组；**抓不到 X 单帖评论区**（见下） |
| 高频批量 / 官方数据（未接入） | X 官方 API 按量付费 | 约 $0.005/公开帖，支持搜索/时间线/评论 |

## 1. FxTwitter v2 API（免登录，读主帖 / 评论区 / X Article）

接口文档（OpenAPI）：`https://api.fxtwitter.com/2/openapi.json`，基础地址 `https://api.fxtwitter.com/2/`。

- 单帖主帖：`/2/status/{id}`
- **帖子完整线程 + 评论区**：`/2/conversation/{id}?ranking_mode=likes`
  - `ranking_mode`：`likes`（默认）或 `recency`
  - 返回字段：`status`（主帖）、`thread`（线程链）、`replies`（其他用户回复）、`cursor.bottom`（翻页游标）
  - 翻页：把 `cursor.bottom` 作为 `cursor` 查询参数再请求
- 线程：`/2/thread/{id}`
- 用户相关：`/2/profile/{handle}/statuses`、`/2/profile/{handle}/articles`、`/2/profile/{handle}/media` 等
- 搜索：`/2/search` 目前官方文档标注 **不可用**（实测算 503），搜索请走浏览器

```powershell
# 主帖 + 评论区（按点赞排序）
$r = Invoke-RestMethod -Uri 'https://api.fxtwitter.com/2/conversation/<id>?ranking_mode=likes' -TimeoutSec 20
$r.status.text
$r.replies | ForEach-Object { "$($_.author.screen_name): $($_.text) [likes=$($_.likes)]" }
```

注意：
- **X Article 全文**藏在 `article.content.blocks` 里，需要按 block 拼接；`tweet.text` 和 `preview_text` 只是 100 多字的摘要，不要拿摘要当全文。
- 限流：文档写每 IP 每分钟 1000 次，但**不要高并发**（实测 6 线程扫 41 个账号 0 成功）；建议顺序请求、间隔 ≥ 4 秒、失败补测一轮。
- 删帖、私密号拿不到是正常的，抓不到时停下来问用户。
- 旧版 `https://api.fxtwitter.com/<user>/status/<id>` 仍可用，但优先 v2，避免漏掉 X Article 等新字段。

## 2. Orca 内嵌浏览器（搜索 / 书签 / 登录态页面，也用于评论区兜底）

```powershell
orca tab create --url '<x_url>' --json    # 取 result.browserPageId
# 等 1~2 秒页面加载
orca snapshot --page <pageId> --urls      # 读取页面；找 `- article "..."` 行
orca scroll --direction down --amount 1200 --page <pageId>
# 再次 snapshot；重复直到抓够
orca tab close --page <pageId>
```

- **搜索关注列表关键词**：打开 `https://x.com/search?q=<urlencoded_keyword>%20filter%3Afollows&f=live`
- **书签页**：打开 `https://x.com/i/bookmarks`（实际会落在 `/i/history` 的“书签”标签）
- `snapshot` 里每个 `article` 是一条主帖或回复（含作者、正文、互动数），过滤掉 Starlink 等广告；滚动后会加载更多回复。
- 页面登录态已保存在 Orca 内嵌浏览器；若出现登录截断，提示用户在 Orca 浏览器里登录一次 X。

## 3. OpenCode Browse MCP（后台 Edge，不抢前台）

- 适合：单帖主帖、搜索结果页、书签列表页、普通网页自动化。
- 用法：`execute` 中 `page.goto` + `waitForSelector('article')` + `page.evaluate` 取所有 `article` 的 `innerText`；完成后用 `tabs(action="close", tab=<tabId>)` 关闭标签页。
- **限制：抓不到 X 单帖的评论区。** 原因：browse 的标签页在折叠的 Agents 分组里后台打开，`document.visibilityState === "hidden"`，X 的回复对话懒加载不会挂载（实测 DOM 只有主帖 1 个 `article`，页面高度约 1067px）。要评论区请用 FxTwitter v2 `/2/conversation/{id}`，或 Orca 内嵌浏览器。

## 4. X 官方 API（目前未接入）

按量付费（读公开帖约 `$0.005`/条，读自有/书签约 `$0.001`/条，支持消费上限），适合需要官方搜索/时间线/评论的批量场景。当前优先用上面 1~3 的免费方案。
