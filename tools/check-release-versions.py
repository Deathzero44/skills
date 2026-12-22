#!/usr/bin/env python3
"""校验 Deathzero44/skills 发布版本在全部公开入口保持一致。"""

import json
import re
import sys
from pathlib import Path


ROOT_DIR = Path(__file__).resolve().parents[1]
EXPECTED_DETAILS_URL = "https://github.com/Deathzero44/skills/commits/main"
LOCAL_VERSION_PATTERN = r'SKILLS_UPDATE_LOCAL_VERSION="([0-9.]+)"'

version = (ROOT_DIR / "VERSION").read_text(encoding="utf-8").strip()
marketplace_path = ROOT_DIR / ".claude-plugin" / "marketplace.json"
plugin_path = ROOT_DIR / ".claude-plugin" / "plugin.json"
marketplace = json.loads(marketplace_path.read_text(encoding="utf-8"))
plugin_manifest = json.loads(plugin_path.read_text(encoding="utf-8"))
readme = (ROOT_DIR / "README.md").read_text(encoding="utf-8")
update_script = (
    ROOT_DIR / "skills" / "skills-update" / "scripts" / "check-update.sh"
).read_text(encoding="utf-8")
update_manifest = json.loads((ROOT_DIR / "UPDATE.json").read_text(encoding="utf-8"))

errors = []

if not re.fullmatch(r"(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)", version):
    errors.append(f"VERSION 不是合法的 MAJOR.MINOR.PATCH：{version!r}")

metadata_version = marketplace.get("metadata", {}).get("version")
if metadata_version != version:
    errors.append(
        f"marketplace.json metadata.version 为 {metadata_version!r}，VERSION 为 {version!r}"
    )

plugin_version = plugin_manifest.get("version")
if plugin_version != version:
    errors.append(
        f"plugin.json version 为 {plugin_version!r}，VERSION 为 {version!r}"
    )

badge_version = re.search(
    r"https://img\.shields\.io/badge/version-([0-9.]+)-[A-Fa-f0-9]{6}\.svg(?:\?[^)]*)?",
    readme,
)
if badge_version is None:
    errors.append("README 未找到 Version Badge")
elif badge_version.group(1) != version:
    errors.append(
        f"README Version Badge 为 {badge_version.group(1)!r}，VERSION 为 {version!r}"
    )

local_version = re.search(LOCAL_VERSION_PATTERN, update_script)
if local_version is None:
    errors.append(
        "skills/skills-update/scripts/check-update.sh 未找到 SKILLS_UPDATE_LOCAL_VERSION"
    )
elif local_version.group(1) != version:
    errors.append(
        "skills/skills-update/scripts/check-update.sh 的 SKILLS_UPDATE_LOCAL_VERSION 为 "
        f"{local_version.group(1)!r}，VERSION 为 {version!r}"
    )

update_version = update_manifest.get("version")
if update_version != version:
    errors.append(f"UPDATE.json version 为 {update_version!r}，VERSION 为 {version!r}")

notice = update_manifest.get("notice")
if not isinstance(notice, str) or not 20 <= len(notice.strip()) <= 80:
    errors.append("UPDATE.json notice 必须为 20～80 个字符")
elif notice != notice.strip() or any(character in notice for character in "\r\n\t"):
    errors.append("UPDATE.json notice 不能包含首尾空白、换行或制表符")

if update_manifest.get("details_url") != EXPECTED_DETAILS_URL:
    errors.append("UPDATE.json details_url 必须指向 Deathzero44/skills 的 main 分支提交记录")

for plugin in marketplace.get("plugins", []):
    plugin_version_in_manifest = plugin.get("version")
    if plugin_version_in_manifest != version:
        errors.append(
            f"插件 {plugin.get('name', '<未命名>')} 的 version 为 "
            f"{plugin_version_in_manifest!r}，应为 {version!r}"
        )

if errors:
    print("发布版本校验失败：", file=sys.stderr)
    for error in errors:
        print(f"- {error}", file=sys.stderr)
    sys.exit(1)

print(
    f"发布版本校验通过：{version} "
    f"（{len(marketplace.get('plugins', []))} 个插件）"
)
