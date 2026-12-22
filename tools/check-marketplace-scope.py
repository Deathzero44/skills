#!/usr/bin/env python3
"""校验 Claude Code marketplace 的暴露范围与 plugin.json 的一致性。"""

import json
import sys
from pathlib import Path


ROOT_DIR = Path(__file__).resolve().parents[1]
MARKETPLACE_PATH = ROOT_DIR / ".claude-plugin" / "marketplace.json"
BUNDLE_MANIFEST_PATH = ROOT_DIR / ".claude-plugin" / "plugin.json"


def main() -> None:
    marketplace = json.loads(MARKETPLACE_PATH.read_text(encoding="utf-8"))
    plugins = marketplace.get("plugins", [])
    plugin_names = [plugin.get("name") for plugin in plugins]
    expected_paths = [f"./skills/{name}" for name in plugin_names]
    bundle_manifest = json.loads(BUNDLE_MANIFEST_PATH.read_text(encoding="utf-8"))
    errors: list[str] = []

    if len(plugin_names) != len(set(plugin_names)):
        errors.append("marketplace 存在重复插件名")

    for plugin in plugins:
        name = plugin.get("name", "<未命名>")
        if plugin.get("source") != f"./skills/{name}":
            errors.append(
                f"插件 {name} 的 source 为 {plugin.get('source')!r}，应为 ./skills/{name}"
            )
        if plugin.get("strict") is not True:
            errors.append(f"插件 {name} 应使用 strict: true 隔离组件")
        if "skills" in plugin:
            errors.append(f"插件 {name} 不应在 marketplace 中重复声明 skills")

    bundle_names = bundle_manifest.get("skills")
    if bundle_names != expected_paths:
        errors.append(
            f"plugin.json 的 skills 为 {bundle_names!r}，应为 {expected_paths!r}"
        )

    for path in bundle_names or []:
        skill_file = ROOT_DIR / path.removeprefix("./") / "SKILL.md"
        if not skill_file.is_file():
            errors.append(f"plugin.json 引用了不存在的 {path}/SKILL.md")

    discovered = sorted(
        path.parent.name for path in (ROOT_DIR / "skills").glob("*/SKILL.md")
    )
    extra = sorted(set(discovered) - set(plugin_names))
    if extra:
        errors.append(f"skills/ 下有未登记到 marketplace 的 Skill：{extra!r}")

    if errors:
        print("Marketplace 暴露范围校验失败：", file=sys.stderr)
        for error in errors:
            print(f"- {error}", file=sys.stderr)
        sys.exit(1)

    print(
        "Marketplace 暴露范围校验通过："
        f"{len(plugin_names)} 个单 Skill 插件，plugin.json 登记一致"
    )


if __name__ == "__main__":
    main()
