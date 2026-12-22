---
name: skills-update
description: 更新 Deathzero44/skills 仓库安装的 Skill，并保留本地用户文件与其他 Skill。用户要求更新、升级、检查 skills 版本，或在更新提醒后回复 1 时使用。
---

# skills-update：更新 Deathzero44/skills

用户已经明确要求更新这组 Skill，或者在上一条更新提醒后回复了 `1`。两种情况都直接执行更新，不再做第二次文字确认；宿主若要求 Shell 权限，由用户在宿主的权限窗口中决定。

只有上一条助手回复明确包含 Deathzero44/skills 的更新提醒时，单独回复的 `1` 才代表更新。缺少这段上下文时，不要自行解释数字含义。

## 更新范围

- 只更新官方仓库 `Deathzero44/skills`。
- 保留用户在 `~/.deathzero-skills/` 中的存档、报告和决策记录。
- 不更新用户安装的其他 Skill。
- 不创建后台任务、定时任务或 Agent Hook。
- 不写入或安装到用户本机的全局 Skill 目录，除非用户明确要求更新到那个位置。

## 本地版本常量

本 Skill 的本地版本记录在 `skills/skills-update/scripts/check-update.sh` 的 `SKILLS_UPDATE_LOCAL_VERSION` 常量中，当前为 `0.1.0`。版本检查只读使用该常量，不联网时也能判断是否落后。

## 执行步骤

1. 判断安装渠道。两种渠道可能同时存在，只更新实际检测到的渠道：

   - **Claude Code 插件**：本 Skill 所在路径包含 `/.claude/plugins/`，或 `claude plugin list` 的输出中有以 `@deathzero-skills` 结尾的插件。
   - **Skills CLI**：`~/.agents/skills/`、`~/.claude/skills/` 或其他 Agent 的 Skill 目录中存在 `read-x-post`、`skills-update` 等本仓库 Skill，且它们不在 `/.claude/plugins/` 下。

2. 更新 Claude Code 插件渠道：先刷新 marketplace，再逐个更新 `claude plugin list` 中以 `@deathzero-skills` 结尾的插件。

   ```bash
   claude plugin marketplace update deathzero-skills
   claude plugin update read-x-post@deathzero-skills
   claude plugin update skills-update@deathzero-skills
   ```

   用户单独安装过其他插件时，对每个插件分别执行 `claude plugin update`。不要为插件用户再执行 Skills CLI 安装，否则会多出一套副本。

3. 更新 Skills CLI 渠道：

   ```bash
   npx -y skills add Deathzero44/skills -g --all
   ```

   两种渠道都检测不到时，按这个命令更新。

4. 命令成功后记录本次更新时间，避免当前对话仍加载旧 Skill 时重复提醒：

   ```bash
   mkdir -p "$HOME/.deathzero-skills" && date +%s > "$HOME/.deathzero-skills/update_check_at"
   ```

5. 根据命令的退出状态确认是否完成。命令成功时告诉用户更新已完成；插件渠道提醒用户运行 `/reload-plugins` 或新建对话，Skills CLI 渠道提醒用户新建一次对话后再使用新能力。

6. 命令失败时，用一句话说明失败原因和下一步需要用户处理的权限或网络问题。不要把完整终端日志直接贴给用户，除非用户要求。

## 回复格式

成功：

> Deathzero44/skills 已更新完成（{更新的渠道}）。当前对话如果还没有读取到新能力，{插件渠道：运行 `/reload-plugins`；其他渠道：新建一次对话}后即可使用。

失败：

> Deathzero44/skills 没有更新完成：{简短原因}。处理完 {权限或网络问题} 后，再说一次「更新 skills」。

## 版本检查

每次进入本 Skill，先定位本 `SKILL.md` 所在目录，并执行该目录中的版本检查脚本：

```bash
bash "<本 SKILL.md 所在目录>/scripts/check-update.sh" "$SKILLS_UPDATE_LOCAL_VERSION"
```

- 命令有输出时，把输出内容追加在本次回复的最末尾，单独成段，引用格式为 `> 🔔 {输出内容}`。
- 命令无输出、执行失败或超时，直接跳过，不影响其他任务。
- 版本检查读取 `https://raw.githubusercontent.com/Deathzero44/skills/main/UPDATE.json`，24 小时内只发起一次网络请求，缓存文件为 `~/.deathzero-skills/update_check_at`。

## 边界

- 用户只问版本、更新内容或是否需要更新时，先回答问题，不执行命令。
- 用户明确要求检查更新且希望实际同步时，按本 Skill 更新。
- 不使用 `npx skills update`，该命令可能更新用户安装的其他 Skill。

---

完成当前任务后直接结束。用户的请求超出本 Skill 的范围、任务完成后用户的材料里出现明确的后续需求，或用户询问下一步时，用一句话说明还需要哪种能力，不点名其他 Skill。
