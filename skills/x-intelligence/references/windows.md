# Windows 本机项目

本模式对接已有的 X 情报系统，需要 PowerShell 7.2+ 和该项目已经部署的专用运行环境。示例中的路径从 Skill 目录算起。使用单独的 PowerShell 进程，以便取得退出码。

```powershell
pwsh -NoProfile -NonInteractive -File .\scripts\project.ps1 -Action Locate
```

`connected=false` 表示还未绑定。仅在用户指定并信任现有项目时，核对其启动器和私有目录权限，再用 `-Action Connect -ProjectRoot "项目的完整路径"` 做一次绑定。只在本机专用目录 `%LOCALAPPDATA%\XIntelSecure\x-intelligence.json` 记录项目根目录和启动器摘要。不要把此文件放进 Skill。换机器后需重新绑定。启动器升级时复核变更，保留旧绑定备份后再建立新绑定。不要为通过检查而放宽权限或自动刷新摘要。

## 选择操作

以下参数都接在 `pwsh -NoProfile -NonInteractive -File .\scripts\project.ps1` 后。使用 `Locate` 返回的根目录读取指定文件，不把当前工作目录或下载的其他项目当成已绑定项目。

| 用户需求 | 参数或数据位置 | 结果与限制 |
| --- | --- | --- |
| 核查安装 | `-Action Check` | 离线核验账号数、模型和投递配置、OpenCLI 文件。不能证明浏览器在线 |
| 检查投递 | `-Action Status` | 上次送达日期、待处理分段和状态 |
| 生成预览 | `-Action Preview` | 调用原有抓取和模型流程，使用独立预览目录，不发送 |
| 小批验证 | `-Action Preview -MaxAccounts 3` | 只取启用列表的前 3 个，不代表全部账号 |
| 查看订阅 | `config/sources.yaml` 的 `accounts` 与 `categories` | 只取请求的字段，另核对 `data/weights_state.json` 中暂停的账号 |
| 查看阅读反馈 | `-Action FeedbackStats` | 汇总已有反馈 |
| 记录反馈 | `-Action Feedback -Date 2026-01-01 -Item 03 -Rating useful` | 换成用户确认的已送达日期和原编号，保留前导零。评价可选 useful、not_useful、save、more、less |
| 每周调权 | `-Action WeeklyPreview` 或 `-Action Weekly` | 默认预演。后者在用户明确要求写入权重时使用 |

正式记录位于 `outputs/YYYY-MM-DD/`，预览记录使用返回的 `output_dir`。从 `briefing.json` 读取窗口、条目和统计，从 `fetch_status.json` 的 `accounts` 读取逐账号状态。不要输出收件标识、密钥、浏览器配置文件、原始网关日志或完整的投递回执。

API、RSS 和有限次重试后，仍未读通的账号才交给项目专用 OpenCLI。Edge 需要保持运行，使用已启用 Browser Bridge 并登录 X 的个人资料。统计 `method=opencli`、`opencli_error` 和 `opencli_skipped`，区分无新帖、超时和限流。不要读取 Cookie、修改全局扩展或代替用户登录。

若用户要求增删长期信源，先检查相同账号是否已存在。只更新指定账号，保留现有 YAML 结构、分类和其他权重。账号名应符合 `[A-Za-z0-9_]{1,15}`。保存前备份，修改后运行 `Check`，失败时恢复原文件并报告。一次性专题请求不要修改配置。

## 飞书投递

先核对 `Status` 和当前项目的投递方式。只有用户明确要求发送、目标与已配置的本人飞书一致时才运行 `-Action Send`。这会生成当日正式版本，内容可能与之前的预览不同。若要求原样发送一份预览，不要用重新生成代替。已送达时说明结果，保留原记录，不创建第二份，不切换通道。

续发已有版本需用户明确要求，使用 `-Action Resume -Date YYYY-MM-DD`。遇到 `uncertain` 或 `sending`，先让用户核对飞书中的具体分段。只有确认收到或缺失后，才分别追加 `-Receipt received` 或 `-Receipt missing`。状态不明就停止，不自动重试。完成后再次读取 `Status` 并报告实际结果。
