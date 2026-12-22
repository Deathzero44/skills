#!/usr/bin/env python3
"""同步 Deathzero44/skills 发布版本的全部派生字段。"""

import argparse
import json
import re
import sys
from pathlib import Path


ROOT_DIR = Path(__file__).resolve().parents[1]
VERSION_PATTERN = re.compile(r"^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)$")
DETAILS_URL = "https://github.com/Deathzero44/skills/commits/main"


def normalize_version(value: str) -> str:
    version = value.removeprefix("v")
    if not VERSION_PATTERN.fullmatch(version):
        raise ValueError(f"版本号必须符合 MAJOR.MINOR.PATCH：{value}")
    return version


def replace_once(text: str, pattern: str, replacement: str, label: str) -> str:
    updated, count = re.subn(pattern, replacement, text, count=1, flags=re.MULTILINE)
    if count != 1:
        raise ValueError(f"未找到唯一的 {label}")
    return updated


def normalize_notice(value: str) -> str:
    notice = value.strip()
    if not 20 <= len(notice) <= 80:
        raise ValueError("用户收益摘要必须为 20～80 个字符")
    if any(character in notice for character in "\r\n\t"):
        raise ValueError("用户收益摘要不能包含换行或制表符")
    return notice


def prepare(version: str, notice: str) -> None:
    version = normalize_version(version)
    notice = normalize_notice(notice)
    marketplace_path = ROOT_DIR / ".claude-plugin" / "marketplace.json"
    plugin_path = ROOT_DIR / ".claude-plugin" / "plugin.json"
    readme_path = ROOT_DIR / "README.md"
    update_script_path = ROOT_DIR / "skills" / "skills-update" / "scripts" / "check-update.sh"
    update_path = ROOT_DIR / "UPDATE.json"

    marketplace = json.loads(marketplace_path.read_text(encoding="utf-8"))
    metadata = marketplace.setdefault("metadata", {})
    metadata["version"] = version
    for plugin in marketplace.get("plugins", []):
        plugin["version"] = version

    plugin_manifest = json.loads(plugin_path.read_text(encoding="utf-8"))
    if "version" in plugin_manifest:
        plugin_manifest["version"] = version

    readme = readme_path.read_text(encoding="utf-8")
    readme = replace_once(
        readme,
        r"(https://img\.shields\.io/badge/version-)[0-9.]+(-[A-Fa-f0-9]{6}\.svg(?:\?[^)]*)?)",
        rf"\g<1>{version}\g<2>",
        "README Version Badge",
    )

    update_script = update_script_path.read_text(encoding="utf-8")
    update_script = replace_once(
        update_script,
        r'(SKILLS_UPDATE_LOCAL_VERSION=")(\d+\.\d+\.\d+)(")',
        rf"\g<1>{version}\g<3>",
        "skills-update/scripts/check-update.sh SKILLS_UPDATE_LOCAL_VERSION",
    )

    update_manifest = {
        "version": version,
        "notice": notice,
        "details_url": DETAILS_URL,
    }

    (ROOT_DIR / "VERSION").write_text(f"{version}\n", encoding="utf-8")
    marketplace_path.write_text(
        json.dumps(marketplace, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    plugin_path.write_text(
        json.dumps(plugin_manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    readme_path.write_text(readme, encoding="utf-8")
    update_script_path.write_text(update_script, encoding="utf-8")
    update_path.write_text(
        json.dumps(update_manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"已将发布版本字段同步为 v{version}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    prepare_parser = subparsers.add_parser("prepare", help="写入发布版本派生字段")
    prepare_parser.add_argument("version", help="例如 v0.1.0 或 0.1.0")
    prepare_parser.add_argument(
        "--notice",
        required=True,
        help="20～80 个字符的用户收益摘要",
    )
    args = parser.parse_args()

    try:
        if args.command == "prepare":
            prepare(args.version, args.notice)
    except (OSError, ValueError, json.JSONDecodeError) as error:
        print(f"发布准备失败：{error}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
