---
name: read-x-post
description: 读取 X (Twitter) 帖子正文、评论区、搜索结果与书签。当用户发送 x.com 或 twitter.com 帖子链接要求总结、查看、看评论区，或要求在 X 上搜索内容、读取书签/时间线时使用。
---

# 读取 X (Twitter) 帖子、评论区与搜索结果

链接格式：`https://x.com/<user>/status/<id>`（或 `twitter.com`），`<id>` 是数字帖子 ID。

## 方法总览

| 需求 | 首选方法 | 说明 |
| :--- | :--- | :--- |
| 单帖正文 / 引用 / 媒体 / X Article | **FxTwitter v2 API** | 免费免 Key、免登录、最快 |
| 某条帖子的评论区 / 长串 | **FxTwitter v2 `/2/conversation/{id}`** | 免登录，默认按点赞排序，支持 cursor 翻页 |
| 搜索、关注列表关键词、书签/历史、时间线、用户资料 | **OpenCLI (`opencli twitter`)** | 复用真实浏览器登录态，结构化输出，省 Token |
| 以上失败或需要完整渲染页交互 | **Orca 内嵌浏览器（兜底）** | 复用 Orca 内嵌浏览器登录态，读取渲染后页面 |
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
- 搜索：`/2/search` 目前官方文档标注 **不可用**（实测返回 503），搜索请走第 3 步 OpenCLI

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

## 2. OpenCLI（搜索 / 书签 / 时间线 / 登录态结构化读取）

使用本机 `opencli` 2.x Browser Bridge（复用当前已登录的浏览器会话，结构化 JSON/Markdown 输出）。遇到异常先跑 `opencli doctor` 确认 `extensionConnected: true`。

常用只读命令（默认输出 JSON，可加 `-f md` / `-f plain` / `-f table`）：

```powershell
# 检查登录态
opencli twitter whoami

# 搜索推文（支持 --from / --has / --exclude / --product）
opencli twitter search '<query>'
# 搜索关注列表关键词示例
opencli twitter search '<keyword> filter:follows'

# 单帖线程 + 回复 / 长文章导出 Markdown
opencli twitter thread <tweet-id>
opencli twitter article <tweet-id>

# 书签与书签夹
opencli twitter bookmarks
opencli twitter bookmark-folders
opencli twitter bookmark-folder <folder-id>

# 时间线 / 用户主页 / 列表 / 趋势 / 通知
opencli twitter timeline --type following
opencli twitter tweets <username>
opencli twitter profile <username>
opencli twitter lists
opencli twitter list-tweets <listId>
opencli twitter trending
```

- 只做只读查询；不要擅自调用 `post`、`reply`、`like`、`bookmark`、`follow` 等写操作。
- 全部参数可随时用 `opencli twitter --help -f json` 查询。

## 3. Orca 内嵌浏览器（兜底）

当 FxTwitter v2 或 `opencli` 连接失败、或需要人工目视完整渲染页面/滚动补抓评论时，使用 Orca 内嵌浏览器兜底：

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

## 4. X 官方 API（目前未接入）

按量付费（读公开帖约 `$0.005`/条，读自有/书签约 `$0.001`/条，支持消费上限），适合需要官方搜索/时间线/评论的批量场景。当前优先用上面 1~3 的免费方案。
