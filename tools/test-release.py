#!/usr/bin/env python3
"""tools/release.py 与版本一致性校验的回归测试。

测试用临时副本运行，不改动真实仓库文件。
"""

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT_DIR = Path(__file__).resolve().parents[1]


def tracked_files() -> list[str]:
    return [
        "VERSION",
        "UPDATE.json",
        "README.md",
        ".claude-plugin/marketplace.json",
        ".claude-plugin/plugin.json",
        "skills/read-x-post/SKILL.md",
        "skills/skills-update/SKILL.md",
        "skills/skills-update/scripts/check-update.sh",
        "tools/release.py",
        "tools/check-release-versions.py",
        "tools/check-skill-metadata.py",
        "tools/check-marketplace-scope.py",
    ]


class ReleaseToolTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = TempDir()
        self.root = self.temp_dir.path
        for relative in tracked_files():
            source = ROOT_DIR / relative
            destination = self.root / relative
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, destination)

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def run_script(self, relative: str, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(self.root / relative), *args],
            capture_output=True,
            text=True,
            encoding="utf-8",
            cwd=self.root,
            check=False,
        )

    def read_json(self, relative: str) -> dict:
        return json.loads((self.root / relative).read_text(encoding="utf-8"))

    def test_release_prepare_syncs_every_version_field(self) -> None:
        result = self.run_script(
            "tools/release.py",
            "prepare",
            "v1.2.0",
            "--notice",
            "这是一条用于测试发布脚本的二十到八十字符用户收益摘要内容",
        )
        self.assertEqual(result.returncode, 0, result.stderr)

        self.assertEqual((self.root / "VERSION").read_text(encoding="utf-8").strip(), "1.2.0")
        update_manifest = self.read_json("UPDATE.json")
        self.assertEqual(update_manifest["version"], "1.2.0")
        self.assertEqual(
            update_manifest["details_url"],
            "https://github.com/Deathzero44/skills/commits/main",
        )
        marketplace = self.read_json(".claude-plugin/marketplace.json")
        self.assertEqual(marketplace["metadata"]["version"], "1.2.0")
        for plugin in marketplace["plugins"]:
            self.assertEqual(plugin["version"], "1.2.0")
        plugin_manifest = self.read_json(".claude-plugin/plugin.json")
        self.assertEqual(plugin_manifest["version"], "1.2.0")

        readme = (self.root / "README.md").read_text(encoding="utf-8")
        self.assertIn("badge/version-1.2.0-", readme)
        self.assertNotIn("badge/version-0.1.0-", readme)

        update_script = (
            self.root / "skills" / "skills-update" / "scripts" / "check-update.sh"
        ).read_text(encoding="utf-8")
        self.assertIn('SKILLS_UPDATE_LOCAL_VERSION="1.2.0"', update_script)

        check = self.run_script("tools/check-release-versions.py")
        self.assertEqual(check.returncode, 0, check.stderr)

    def test_release_prepare_rejects_invalid_version_or_notice(self) -> None:
        before = (self.root / "VERSION").read_text(encoding="utf-8").strip()
        bad_version = self.run_script(
            "tools/release.py", "prepare", "1.2", "--notice", "这是一条足够长的用户收益摘要内容用于测试"
        )
        self.assertNotEqual(bad_version.returncode, 0)
        self.assertIn("MAJOR.MINOR.PATCH", bad_version.stderr)
        self.assertEqual((self.root / "VERSION").read_text(encoding="utf-8").strip(), before)

        bad_notice = self.run_script(
            "tools/release.py", "prepare", "1.2.0", "--notice", "太短"
        )
        self.assertNotEqual(bad_notice.returncode, 0)
        self.assertIn("20～80", bad_notice.stderr)
        self.assertEqual((self.root / "VERSION").read_text(encoding="utf-8").strip(), before)

    def test_check_release_versions_detects_drift(self) -> None:
        update_script = self.root / "skills" / "skills-update" / "scripts" / "check-update.sh"
        text = update_script.read_text(encoding="utf-8")
        current = (self.root / "VERSION").read_text(encoding="utf-8").strip()
        self.assertIn(f'SKILLS_UPDATE_LOCAL_VERSION="{current}"', text)
        update_script.write_text(
            text.replace(
                f'SKILLS_UPDATE_LOCAL_VERSION="{current}"',
                'SKILLS_UPDATE_LOCAL_VERSION="9.9.9"',
            ),
            encoding="utf-8",
        )

        check = self.run_script("tools/check-release-versions.py")
        self.assertNotEqual(check.returncode, 0)
        self.assertIn("SKILLS_UPDATE_LOCAL_VERSION", check.stderr)

    def test_check_release_versions_detects_notice_out_of_range(self) -> None:
        manifest_path = self.root / "UPDATE.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest["notice"] = "太短"
        manifest_path.write_text(json.dumps(manifest, ensure_ascii=False), encoding="utf-8")
        check = self.run_script("tools/check-release-versions.py")
        self.assertNotEqual(check.returncode, 0)
        self.assertIn("notice", check.stderr)


class TempDir:
    def __init__(self) -> None:
        self.path = Path(tempfile.mkdtemp(prefix="deathzero-skills-test-"))

    def cleanup(self) -> None:
        shutil.rmtree(self.path, ignore_errors=True)


if __name__ == "__main__":
    unittest.main(verbosity=2)
