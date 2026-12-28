# Deathzero44/skills

[![Version](https://img.shields.io/badge/version-0.2.0-2563EB.svg?style=flat-square)](VERSION)
[![License](https://img.shields.io/badge/license-MIT-16A34A.svg?style=flat-square)](LICENSE)

Deathzero44 的 Agent Skill 集合仓库。所有 Skill 都可以通过 Skills CLI 或 Claude Code 插件市场安装；仓库自带更新检查、发布版本同步和 CI 校验。

## 仓库简介

这个仓库按 `skills/<skill-name>/SKILL.md` 组织每个 Skill。每个 Skill 都是写给 Agent 的做事方法，安装后在对话里按 `description` 触发。

仓库提供五个 Skill。`read-x-post` 用于阅读单帖及评论，`x-intelligence` 用于跟踪一组账号并生成中文简报。`skills-update` 负责检查和更新本仓库，`clipboard-image-search` 用于从剪贴板图片查找相似素材，`info-radar` 用于从小众软件论坛、V2EX、GitHub、Hacker News、Chiphell 等社区找软件、开源项目与硬件外设口碑。

国内访问较慢时，可以只安装需要的单个 Skill：

```bash
npx -y skills add Deathzero44/skills -g read-x-post
```

## 安装与更新

**用 Skills CLI 安装全部 Skill：**

```bash
npx -y skills add Deathzero44/skills -g --all
```

**用 Claude Code 插件市场安装：**

```bash
claude plugin marketplace add Deathzero44/skills
claude plugin install read-x-post@deathzero-skills
claude plugin install skills-update@deathzero-skills
claude plugin install clipboard-image-search@deathzero-skills
claude plugin install x-intelligence@deathzero-skills
claude plugin install info-radar@deathzero-skills
```

**更新：**

- 直接回复更新提醒里的 `1`，或输入 `/skills-update`，按 SKILL.md 的步骤更新。
- 也可以手动执行 `npx -y skills add Deathzero44/skills -g --all`。
- 更新只替换仓库里的 Skill，保留 `~/.deathzero-skills/` 中的本地用户文件，也不会创建后台任务。
- 版本检查读取 [`UPDATE.json`](UPDATE.json)，24 小时内只发起一次网络请求，缓存文件为 `~/.deathzero-skills/update_check_at`。

## Skill 列表

| Skill | 用途 | 文件 |
| --- | --- | --- |
| `read-x-post` | 读取 X (Twitter) 帖子正文、评论区与搜索结果，支持 FxTwitter v2、Orca 内嵌浏览器与官方 API 四种方法 | [skills/read-x-post/SKILL.md](skills/read-x-post/SKILL.md) |
| `skills-update` | 检查并更新本仓库安装的 Skill，保留本地用户文件与其他 Skill | [skills/skills-update/SKILL.md](skills/skills-update/SKILL.md) |
| `clipboard-image-search` | 将 Windows 剪贴板图片用于 Google Lens、Pinterest 和花瓣相似图片搜索 | [skills/clipboard-image-search/SKILL.md](skills/clipboard-image-search/SKILL.md) |
| `x-intelligence` | 汇总多个公开 X 账号的动态，生成中文简报并标明原帖、时间和抓取覆盖 | [skills/x-intelligence/SKILL.md](skills/x-intelligence/SKILL.md) |
| `info-radar` | 个人信息库：从小众软件论坛、V2EX、LINUX DO、NodeSeek、GitHub、Hacker News、Product Hunt、Reddit、GetFoss、Chiphell 查软件、羊毛福利、资讯评测与硬件外设口碑；只读 | [skills/info-radar/SKILL.md](skills/info-radar/SKILL.md) |

### 使用 X 情报简报

```bash
npx -y skills add Deathzero44/skills -g --skill x-intelligence
```

安装后可以说「用 x-intelligence 汇总 OpenAI 和 AnthropicAI 过去 24 小时的公开动态，附原帖链接，先给我预览」。

轻量模式只需 Python 3.10+，提供 12 个示例账号，支持自选账号。它通过 FxTwitter API 和 RSS 采样，由当前 Agent 整理简报。已有独立 X 情报系统的 Windows 用户还可以[绑定本机项目](skills/x-intelligence/references/windows.md)，使用自己的信源、OpenCLI 补抓、阅读反馈和飞书投递。安装 Skill 不会创建定时任务或自动发送消息。

## 贡献与开发校验

1. 每个 Skill 放在 `skills/<skill-name>/SKILL.md`，frontmatter 必须包含 `name` 与 `description`。
2. 新增 Skill 后，把它登记到 [`.claude-plugin/marketplace.json`](.claude-plugin/marketplace.json) 与 [`.claude-plugin/plugin.json`](.claude-plugin/plugin.json)。
3. 修改版本时运行发布准备脚本，一次同步 `VERSION`、`UPDATE.json`、marketplace 版本、README 徽章和 `skills-update` 的本地版本常量：

   ```bash
   python3 tools/release.py prepare 0.1.0 --notice "20～80 个字符的用户收益摘要"
   ```

4. 本地校验与 CI 运行同一组命令：

   ```bash
   python3 tools/check-skill-metadata.py
   python3 tools/check-marketplace-scope.py
   python3 tools/check-release-versions.py
   python3 tools/test-release.py
   python3 tools/test-x-intelligence.py
   bash tools/test-skills-update-check.sh
   claude plugin validate .
   ```

   CI 在 push 到 `main` 和 pull request 时运行，安装固定版本 `@anthropic-ai/claude-code` 执行 `claude plugin validate .`。

## 目录结构

```text
skills/
  read-x-post/SKILL.md
  skills-update/SKILL.md
  clipboard-image-search/SKILL.md
  clipboard-image-search/scripts/export-clipboard-image.ps1
  x-intelligence/SKILL.md
  x-intelligence/scripts/collect.py
  x-intelligence/scripts/project.ps1
  info-radar/SKILL.md
  info-radar/scripts/appinn_forum.py
  info-radar/scripts/other_forums.py
  skills-update/scripts/check-update.sh
tools/
  release.py
  check-release-versions.py
  check-skill-metadata.py
  check-marketplace-scope.py
  test-release.py
  test-x-intelligence.py
  test-skills-update-check.sh
.claude-plugin/
  marketplace.json
  plugin.json
```

## 许可

[MIT](LICENSE)
