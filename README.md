# Deathzero44/skills

[![Version](https://img.shields.io/badge/version-0.1.0-2563EB.svg?style=flat-square)](VERSION)
[![License](https://img.shields.io/badge/license-MIT-16A34A.svg?style=flat-square)](LICENSE)

Deathzero44 的 Agent Skill 集合仓库。所有 Skill 都可以通过 Skills CLI 或 Claude Code 插件市场安装；仓库自带更新检查、发布版本同步和 CI 校验。

## 仓库简介

这个仓库按 `skills/<skill-name>/SKILL.md` 组织每个 Skill。每个 Skill 都是写给 Agent 的做事方法，安装后在对话里按 `description` 触发。

当前仓库有三个 Skill：`read-x-post`（读取 X 帖子和评论区）、`skills-update`（检查并更新本仓库）与 `clipboard-image-search`（把剪贴板图片发送到 Google Lens、Pinterest 和花瓣查找相似图片）。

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
  skills-update/scripts/check-update.sh
tools/
  release.py
  check-release-versions.py
  check-skill-metadata.py
  check-marketplace-scope.py
  test-release.py
  test-skills-update-check.sh
.claude-plugin/
  marketplace.json
  plugin.json
```

## 许可

[MIT](LICENSE)
