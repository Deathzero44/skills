---
name: appinn-forum
description: 访问软件分享社区找值得一试的软件、应用、开源项目：主力是小众软件论坛（meta.appinn.net，Appinn 官方论坛），也覆盖 V2EX（分享创造等节点）、GitHub 项目搜索、Hacker News Show HN。当用户说「小众软件」「小众软件论坛」「appinn」「发现频道」「去论坛看看有什么好软件」「找个好用的开源项目」「最近有什么新工具」「有没有替代 XX 的软件」「论坛里大家推荐的」「搜一下论坛的 XX」「V2EX 上有什么新项目」，或想看某款软件在论坛的口碑/评论时使用。只读：搜索、筛选、读帖子全文与评论，不登录、不发帖。
---

# 软件分享社区：找软件、看口碑

主力是**小众软件论坛**（Discourse 站点，`https://meta.appinn.net`，对 AI 友好：`https://meta.appinn.net/t/<id>.md` 直接返回帖子 Markdown，JSON 接口免登录，发现频道 6000+ 帖）。另有三个补充来源：**V2EX**（独立开发者很活跃，`分享创造` 节点 4 万+ 帖）、**GitHub 项目搜索**、**Hacker News Show HN**。

**最重要的事实**：软件项目都发在发现频道（category id `10`，`faxian.appinn.net` 跳到这里）。那里有开发者自荐、用户分享、开源自荐，带 `windows` / `macos` / `linux` / `android` / `ios` / `chrome` / `ai` / `开源项目` / `效率工具` / `截图` 等标签。按 **点赞数** 排的榜单 = 社区口碑榜，是「好软件」最可靠的信号；按 **最新** 排 = 刚发布的新项目。

## 工具

两个脚本（Python 3，只用标准库，只读 GET），输出 JSON 到 stdout（UTF-8），Windows 控制台用 `python <script> ...` 直接跑：

```powershell
python "C:\Users\54687\.agents\skills\appinn-forum\scripts\appinn_forum.py"  <command> [options]   # 小众软件论坛
python "C:\Users\54687\.agents\skills\appinn-forum\scripts\other_forums.py"  <site> ...          # V2EX / GitHub / HN
```

### 小众软件论坛（appinn_forum.py）

| 需求 | 命令 | 说明 |
| :--- | :--- | :--- |
| 发现频道口碑榜（最常用） | `list --category faxian --order likes --limit 15` | 点赞最多 = 最受社区认可 |
| 刚发布的新项目 | `list --category faxian --order activity --since-days 7 --limit 15` | 最新活动，过滤置顶和推广 |
| 某标签口碑榜 | `list --tag 开源项目 --order likes` | 标签名见 `info --tags` |
| 关键词搜索 | `list --keyword "markdown" --order likes` | 走论坛搜索，自动补全前 6 条的点赞/浏览数并按点赞重排；`--fast` 不补全、更快 |
| 看本月/本周热门 | `list --category faxian --period monthly --limit 15` | `--period` 可配 `--order likes` |
| 全站今日热门 | `trending --limit 15` | 不限频道，含新闻/讨论，噪音多 |
| 读单帖全文 + 链接 | `topic <id>` | 返回正文、官网/GitHub 链接、首图、统计 |
| 读单帖 + 评论 | `topic <id> --comments 5` | 前 N 条评论，可跨页 |
| 只要原始 Markdown | `topic <id> --raw` | 官方 `.md` 接口，含全部评论 |
| 看有哪些分类/标签 | `info --categories` / `info --tags` | 标签列表按帖数排序 |

`list` 的 `--category` 接受 `faxian`（=10）、中文名（发现频道/问题求助/讨论分享/安全情报…）或数字 id。`--tag` 是标签名（中文原样，如 `开源项目`、`效率工具`）。`--order`：`likes` 口碑、`views` 浏览、`activity` 最新活动、`created` 最新发布。`--page` 从 0 开始翻页。

### 其他社区（other_forums.py）

| 需求 | 命令 | 说明 |
| :--- | :--- | :--- |
| V2EX 分享创造（新作品） | `v2ex list --node create --limit 20` | 独立开发者发的小工具/网站/AI 项目 |
| V2EX 分享发现 | `v2ex list --node share --limit 20` | 泛技术与好物，噪音较多 |
| V2EX 软件 / 开源软件 | `v2ex list --node software` / `--node opensource` | 帖量小但更对味 |
| V2EX 节点筛选 | `v2ex list --node create --keyword 工具 --since-days 7` | `--node` 接受英文名或中文（分享创造…）；`--page` 每页 10 条 |
| V2EX 热门 / 最新 | `v2ex list --order hot` / `--order latest` | 不指定 node 时用 |
| V2EX 单帖 | `v2ex topic <id> --replies 5` | 正文 + 链接 + 回复 |
| V2EX 节点大全 | `v2ex nodes --limit 30` | 按帖数排序，含分享/软件/开源/工具/AI |
| GitHub 搜项目 | `github "windows file manager" --sort stars --limit 15` | 按 star 排序，带 stars/forks/topics/homepage |
| GitHub 按 topic | `github --topic windows --stars 1000 --language rust` | topic 限定 + 最低 star + 语言 |
| HN Show HN | `hackernews --show-hn --limit 15` | 最新 Show HN；`hackernews "file manager" --show-hn` 带词搜索 |
| HN 按热度搜 | `hackernews "markdown editor" --limit 10` | 按相关度（Algolia），带 points/comments |

V2EX 的 API 免登录、无 token；GitHub 搜索未认证限 **60 次/小时**（用 `github` 时别循环几十次，一次 10~15 条就够）；HN 的 Algolia 接口无需 key。

## 工作流

### 0. 用户没指定站点：「还有什么论坛能找软件 / 别的社区有什么新东西」

- 想要**中文开发者新作品**：`v2ex list --node create --limit 20`（分享创造）；
- 想要**按 star 找开源项目**：`github "<关键词>" --sort stars --limit 15`；
- 想要**英文圈新品**：`hackernews --show-hn --limit 15`。
- 三个来源的「热度信号」不同：小众软件看**点赞**，V2EX 看**回复数**，GitHub 看 **star**，HN 看 **points**——别把 star 当成论坛点赞来比。跨站点汇总时，各条都注明来源和该站的数字。

### 1. 用户没给方向：「最近有什么好软件 / 去论坛看看」

先跑 `list --category faxian --order likes --limit 15`（口碑榜），再 `list --category faxian --order activity --since-days 7 --limit 10`（新鲜货）。挑 5~8 个覆盖不同用途的（系统工具、效率、阅读、AI、开源…），对感兴趣的用 `topic <id>` 取链接和正文再介绍。

### 2. 用户给了需求：「找能替代 Typora 的」「找 Windows 截图工具」

`list --keyword "<词>" --order likes --limit 15`。搜索的 `order:likes` 是论坛原生排序，脚本会为前几条补全点赞/浏览数并重排，所以结果头部就是最相关的口碑款。关键词中英都行，命中不了就换更短更常见的词（如「截图」而不是「截图工具推荐」）。结果里可能出现标题不含关键词的帖子——那是搜索按标签/正文命中的，属正常。把候选的标题 + 点赞 + 链接 + 一句话亮点列给用户，让用户挑，或直接 `topic` 深挖最合适的 1~2 个。

**「替代 XX / 找 XX 的更好选择」类问题**：先用 `--keyword "<XX>"` 搜一遍，看有没有专门的对比帖/求推荐帖（如「Everything 的同类软件都有哪些」），再对候选逐个 `topic <id> --comments 5` 读正文和评论，确认它到底是不是同一类东西（启动器≠文件搜索、索引≠无索引），把「定位不同」「谁更适合什么场景」写进简介——论坛里这类讨论的价值往往就在于定位辨析。

**跨站点补充**：小众软件搜不到／不够时，`v2ex list --node create --keyword "<词>"` 看开发者自荐，`github "<词>" --sort stars --limit 10` 按 star 找开源实现，`hackernews "<词>" --show-hn` 看英文圈新品。给用户列表时按来源分组，别混成一份没有出处的榜单。

### 3. 用户给了帖子链接 / id

链接形如 `https://meta.appinn.net/t/topic/93080` 或 `https://meta.appinn.net/t/93080`，id 是 `93080`。`topic 93080 --comments 5` 后总结：是什么软件、平台、是否开源/免费、官网或 GitHub 链接、大家怎么评价（评论里挑有信息量的）。
V2EX 链接形如 `https://www.v2ex.com/t/<id>`，用 `v2ex topic <id> --replies 5`；GitHub 仓库可直接看 `homepage`/`topics`/star 数，必要时用 `github` 按 `full_name` 反查确认。

### 4. 用户想「多看几页 / 找某个标签的全部」

`list --tag <标签> --order likes --page 1`（每页 30 条）。注意：翻页结果会受「置顶帖被过滤」影响，每页实际显示数可能略少于 30，属正常。
V2EX 节点翻页用 `--page`（每页 10 条）；GitHub 用 `--limit`（最多 30 条/次），要更多就换关键词或加 `--stars` 缩小范围。

## 输出给用户时

**推荐条目的固定结构**（用户明确要的就是这种形式，别省字段）：

```
**N. 软件名** — 一句话定位 · 点赞数 · 回复数
- 论坛帖：<帖子 url>
- 官网 / GitHub：<links 里的官网或代码托管链接>
- 简介：它是什么、平台、是否开源/免费、亮点或槽点
```

第一条链接必须是帖子本身：`**N. 软件名** — …（[论坛帖](https://meta.appinn.net/t/topic/<id>)）` 也行；重点是**帖子和官网/GitHub 两条分开给**，缺一不可（没有官网就写「暂无官网」）。

- 先 `topic <id>` 拿 `links`，把**论坛帖链接**（`topic.url`）和**官网/GitHub 链接**（`topic.links` 第一条）分开写，两条都要给；`links` 为空就只给论坛帖并注明「暂无官网」，别编链接。
- 标题后跟「点赞 · 回复」数字（如「91 赞 · 476 回复」）；整体按点赞从高到低排位，点赞是论坛里最诚实的「好不好用」信号。
- 候选只有几个时别硬凑数量，宁缺毋滥。
- 如果帖子标题或正文对「替代 XX / 找 XX」有明确结论（例如论坛里公认某类没有真正的替代品），在末尾用一段「补一句」说明，别硬凑。
- 链接字段 `links` 已过滤掉头像、图床、社交账号等噪音，按「代码托管（github/gitee/…）> 短标签官网链接」排序；`image` 是首图。直接从 `links` 里挑着用，不要自己编。
- 回复/评论多 = 讨论热烈，未必是好评；读几条评论再说「大家怎么说」。
- `topic` 返回的 `comments` 按时间排序，只有前 N 条；想引用高赞观点就多取几条（`--comments 10`）再挑。
- 置顶帖（`pinned`）和带「高级推广」标签的付费推广帖默认被过滤；用户明确要看才加 `--include-pinned` / `--include-promo`。
- V2EX / GitHub / HN 的条目沿用同一结构：标题后写「回复数」（V2EX）/「star」（GitHub）/「points」（HN），「论坛帖」换成该站的链接，「官网/GitHub」用 `links`/`homepage`/`url`。**来源必须写明**（如「来源：V2EX · 分享创造」），别让用户以为是论坛帖。
- 用中文回答，简洁分点，别把 JSON 原样倒给用户。

## 接口与坑（排查用）

- JSON：`/c/faxian.json?order=likes&page=N`（分类列表，`order` 支持 likes/views/activity/created；`period=daily|weekly|monthly|quarterly|yearly|all`）、`/tag/<urlencoded>.json?order=likes`、`/latest.json`、`/top/daily.json`（今日热门）、`/search.json?q=<词>+order:likes`（可加 `#faxian` 限定频道、`#<tag>` 限定标签）、`/t/<id>.json`（单帖，第 1 页 20 楼；`?page=N` 翻页）。
- Markdown：`/t/<id>.md`（单帖全文 + 评论，含分类/标签/发布时间）、`/c/faxian/10.md?page=N`（频道列表）、`/raw/<id>/1`（首楼原始 Markdown）。也支持请求头 `Accept: text/markdown`。
- 详情用 `/t/<id>.json` 的 `post_stream.posts[0].cooked`（HTML）取正文与链接，脚本已转纯文本；首楼 `post_number=1`，`post_type=1` 才是正常帖。
- **限流**：短时间大量请求会收到 `429 请求频率过高`（提示「每个 RSS Feed 至少间隔 1 分钟」）。脚本对 429/5xx 自动退避重试 3 次；连续失败就等几十秒、减少 `--limit`、别并发，或把要看的帖子留给用户自己点。**不要用 `print=true` 参数**（会 422/429）。
- 帖子 id 不在 1..100000 的常规范围会 404；分类名写错会列出全部分类。
- 论坛规则：发现频道帖子第一行常是「软件名称 / 一句简介 / 应用平台 / 推荐类型 / 是否收费 / 应用简介」模板；`【开发者自荐】` `【开源自荐】` 前缀是开发者发的，`appinned` 标签 = 已被小众软件收录。
- 站点差异：V2EX 的 `/api/topics/show.json?node_name=<node>` 每页 10 条（`&p=N` 翻页）、没有点赞字段，热度看 `replies`；`/api/topics/hot.json`、`/api/topics/latest.json` 全站各 1 份。GitHub 搜索未认证 **60 次/小时**；HN 用 `hn.algolia.com`。**LINUX DO 和 NodeSeek 被 Cloudflare 拦截**（`403` /「Just a moment…」），普通请求拿不到数据，见下方兜底。
- 站外入口：`https://www.appinn.com`（主站文章）、`https://x.appinn.com`（发现频道快照）、`https://faxian.appinn.net`（跳转到发现频道）；V2EX `https://www.v2ex.com`。

## 兜底：opencli 浏览器（接口失败 / 要登录态时）

JSON 接口拿不到时才用：连续 429、接口改版、页面结构变化，或要看**登录后才可见**的内容（消息、收藏、部分板块）。本机 opencli 已装（v2.1.0，`opencli doctor` 确认 `extensionConnected: true`），它复用你已登录的 Chrome 会话。**没有** appinn 适配器，直接用裸 `browser` 命令。

**V2EX 已自带 opencli 适配器**（比裸 browser 省事）：`opencli v2ex hot`、`opencli v2ex latest`、`opencli v2ex node <name> --limit 20`、`opencli v2ex topic <id>`、`opencli v2ex replies <id>`，都是 `access: read`，输出 JSON；`v2ex daily`/`login` 是写操作，别用。

```powershell
# 1. 开页面（session 名自己取，如 appinn）；--window background 可以不抢焦点
opencli browser open "https://meta.appinn.net/t/topic/95929" --session appinn --window background

# 2. 读正文成 markdown（长文分段，用 next_start_char 续读）
opencli browser extract --session appinn --selector "article, .topic-body" --chunk-size 8000

# 3. 读页面状态（URL、标题、可交互元素），或直接跑 JS 取结构化数据
opencli browser state --session appinn
opencli browser eval "Array.from(document.querySelectorAll('.topic-list-item')).slice(0,20).map(x=>x.innerText.trim().split('\n')[0])" --session appinn

# 4. 补看评论：滚动 / 截图 / 读某楼
opencli browser scroll down --session appinn
opencli browser screenshot --session appinn out.png

# 5. 用完释放会话（不关你的标签页）
opencli browser close --session appinn
```

- 搜索用论坛搜索页：`opencli browser open "https://meta.appinn.net/search?q=关键词" --session appinn`，再用 `state` / `extract` 读结果。
- **被 Cloudflare 挡的站点**：LINUX DO、NodeSeek 普通请求返回 `403`/「Just a moment…」，`opencli browser open` 也常停在「验证成功。正在等待…」的 Turnstile 页面——这类站点**别硬刷**：先试 `opencli browser open` + 等 15~20 秒 + `state` 看是否已过验证；过不了就改走 `opencli` 适配器（V2EX/HN 有）或干脆告诉用户「该站需要浏览器过验证，请在 Chrome 里打开」。不要为绕验证自建脚本。
- 兜底读取**仍保持只读**：只做导航、提取、滚动、截图，不点击「回复/点赞/发帖」之类的按钮，不提交表单。
- opencli 未装或 `doctor` 显示未连接时，退回让用户自己在浏览器打开对应 URL，或直接告诉用户「论坛暂时限流，稍后再试」。**不要**为了拿数据去自建爬虫刷接口。
- 兜底拿到的内容照样按上面的输出结构整理；但 `state`/`extract` 里没有点赞数等数字时，别编造。
