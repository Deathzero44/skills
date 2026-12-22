#!/usr/bin/env python3
"""校验 Skill 的触发元数据、插件登记范围和仓库一致性。"""

import json
import re
import sys
from pathlib import Path


ROOT_DIR = Path(__file__).resolve().parents[1]
SKILLS_DIR = ROOT_DIR / "skills"
MARKETPLACE_PATH = ROOT_DIR / ".claude-plugin" / "marketplace.json"
BUNDLE_MANIFEST_PATH = ROOT_DIR / ".claude-plugin" / "plugin.json"

SPEC_DESCRIPTION_MAX = 1024
PROJECT_DESCRIPTION_MAX = 512
PROJECT_DESCRIPTION_TOTAL_MAX = 6000
USAGE_MARKERS = (
    "用户",
    "用于",
    "适用",
    "当",
    "需要",
    "要求",
    "希望",
    "提到",
    "请求",
    "use when",
)


def read_frontmatter(skill_path: Path) -> str:
    text = skill_path.read_text(encoding="utf-8")
    match = re.match(r"\A---\s*\n(.*?)\n---(?:\s*\n|\Z)", text, re.DOTALL)
    if match is None:
        raise ValueError("缺少合法的 YAML frontmatter")
    return match.group(1)


def read_scalar(frontmatter: str, field: str) -> str:
    lines = frontmatter.splitlines()
    prefix = f"{field}:"
    for index, line in enumerate(lines):
        if not line.startswith(prefix):
            continue
        value = line[len(prefix) :].strip()
        if value not in {"|", ">"}:
            return value.strip("\"'")
        content: list[str] = []
        for continuation in lines[index + 1 :]:
            if continuation and not continuation[0].isspace():
                break
            content.append(continuation[2:] if continuation.startswith("  ") else continuation)
        separator = "\n" if value == "|" else " "
        return separator.join(content).strip()
    return ""


def main() -> None:
    marketplace = json.loads(MARKETPLACE_PATH.read_text(encoding="utf-8"))
    bundle_manifest = json.loads(BUNDLE_MANIFEST_PATH.read_text(encoding="utf-8"))
    plugins = marketplace.get("plugins", [])
    plugin_names = [plugin.get("name") for plugin in plugins]
    errors: list[str] = []
    warnings: list[str] = []
    description_lengths: dict[str, int] = {}

    if len(plugin_names) != len(set(plugin_names)):
        errors.append("marketplace 存在重复插件名")

    bundle_skills = bundle_manifest.get("skills", [])
    if bundle_skills != [f"./skills/{name}" for name in plugin_names]:
        errors.append(
            f"plugin.json 的 skills 为 {bundle_skills!r}，"
            f"应为 {[f'./skills/{name}' for name in plugin_names]!r}"
        )

    for plugin in plugins:
        name = plugin.get("name", "<未命名>")
        expected_source = f"./skills/{name}"
        if plugin.get("source") != expected_source:
            errors.append(
                f"插件 {name} 的 source 为 {plugin.get('source')!r}，应为 {expected_source!r}"
            )
        if plugin.get("strict") is not True:
            errors.append(f"插件 {name} 应使用 strict: true 隔离组件")
        if "skills" in plugin:
            errors.append(f"插件 {name} 不应在 marketplace 中重复声明 skills")

        skill_path = SKILLS_DIR / name / "SKILL.md"
        if not skill_path.is_file():
            errors.append(f"插件 {name} 缺少 skills/{name}/SKILL.md")
            continue
        try:
            frontmatter = read_frontmatter(skill_path)
        except ValueError as error:
            errors.append(f"skills/{name}/SKILL.md：{error}")
            continue

        declared_name = read_scalar(frontmatter, "name")
        description = read_scalar(frontmatter, "description")
        description_lengths[name] = len(description)

        if declared_name != name:
            errors.append(
                f"skills/{name}/SKILL.md 的 name 为 {declared_name!r}，应为 {name!r}"
            )
        if not description:
            errors.append(f"skills/{name}/SKILL.md 的 description 不能为空")
            continue
        if len(description) > SPEC_DESCRIPTION_MAX:
            errors.append(
                f"skills/{name}/SKILL.md 的 description 为 {len(description)} 个字符，"
                f"超过 Agent Skills 规范上限 {SPEC_DESCRIPTION_MAX}"
            )
        elif len(description) > PROJECT_DESCRIPTION_MAX:
            errors.append(
                f"skills/{name}/SKILL.md 的 description 为 {len(description)} 个字符，"
                f"超过项目预算 {PROJECT_DESCRIPTION_MAX}"
            )
        elif len(description) > 300:
            warnings.append(
                f"skills/{name}/SKILL.md 的 description 为 {len(description)} 个字符，"
                "超过建议值 300"
            )
        lowered = description.casefold()
        if not any(marker.casefold() in lowered for marker in USAGE_MARKERS):
            errors.append(
                f"skills/{name}/SKILL.md 的 description 缺少明确使用条件；"
                "应同时说明做什么和什么时候使用"
            )

    tracked_skill_names = sorted(
        path.parent.name for path in SKILLS_DIR.glob("*/SKILL.md")
    )
    unregistered = sorted(set(tracked_skill_names) - set(plugin_names))
    if unregistered:
        errors.append(f"skills/ 下存在未登记到 marketplace 的 Skill：{unregistered!r}")

    total_length = sum(description_lengths.values())
    if total_length > PROJECT_DESCRIPTION_TOTAL_MAX:
        errors.append(
            f"Skill description 总量为 {total_length} 个字符，"
            f"超过项目预算 {PROJECT_DESCRIPTION_TOTAL_MAX}"
        )

    for warning in warnings:
        print(f"warning: {warning}", file=sys.stderr)

    if errors:
        print("Skill 元数据校验失败：", file=sys.stderr)
        for error in errors:
            print(f"- {error}", file=sys.stderr)
        sys.exit(1)

    print(
        "Skill 元数据校验通过："
        f"{len(description_lengths)} 个 Skill 的 description 共 {total_length} 个字符；"
        "marketplace 与 plugin.json 登记一致"
    )


if __name__ == "__main__":
    main()
