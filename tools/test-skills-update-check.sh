#!/usr/bin/env bash
# skills-update/scripts/check-update.sh 的回归测试。
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
CHECK_SCRIPT="$ROOT_DIR/skills/skills-update/scripts/check-update.sh"
TEST_DIR="$(mktemp -d)"
trap 'rm -rf "$TEST_DIR"' EXIT

# file:// 清单路径在不同平台写法不同：Linux 与原 POSIX 路径可直接用，Git Bash 需转成 /c/... 形式。
FILE_URL_BASE="$TEST_DIR"
if command -v cygpath >/dev/null 2>&1; then
  FILE_URL_BASE="$(cygpath -m "$TEST_DIR")"
fi

write_manifest() {
  local path="$1"
  local version="$2"
  local notice="$3"
  printf '{\n  "version": "%s",\n  "notice": "%s"\n}\n' "$version" "$notice" > "$path"
}

assert_contains() {
  local value="$1"
  local expected="$2"
  if [[ "$value" != *"$expected"* ]]; then
    printf '断言失败：输出中缺少 %s\n实际输出：%s\n' "$expected" "$value" >&2
    exit 1
  fi
}

assert_empty() {
  local value="$1"
  local message="$2"
  if [ -n "$value" ]; then
    printf '断言失败：%s\n实际输出：%s\n' "$message" "$value" >&2
    exit 1
  fi
}

MANIFEST="$FILE_URL_BASE/UPDATE.json"

# 1. 有新版时输出提醒，其余行保留版本号、用户收益和回复 1 操作
HOME_ONE="$TEST_DIR/home-one"
mkdir -p "$HOME_ONE"
write_manifest "$MANIFEST" "0.2.0" "新增示例 Skill，说明怎样检查更新并在更新后保留本地用户文件。"
OUTPUT="$(HOME="$HOME_ONE" SKILLS_UPDATE_URL="file://$MANIFEST" bash "$CHECK_SCRIPT" "0.1.0")"
assert_contains "$OUTPUT" "Deathzero44/skills v0.2.0"
assert_contains "$OUTPUT" "新增示例 Skill"
assert_contains "$OUTPUT" "回复 1，我现在帮你更新"

# 2. 24 小时缓存生效，第二次不再联网提醒
SECOND_OUTPUT="$(HOME="$HOME_ONE" SKILLS_UPDATE_URL="file://$MANIFEST" bash "$CHECK_SCRIPT" "0.1.0")"
assert_empty "$SECOND_OUTPUT" "缓存生效后仍然输出提醒"
[ -f "$HOME_ONE/.deathzero-skills/update_check_at" ] || {
  printf '断言失败：未写入缓存文件\n' >&2
  exit 1
}

# 3. 缓存文件损坏时按过期处理
HOME_TWO="$TEST_DIR/home-two"
mkdir -p "$HOME_TWO/.deathzero-skills"
printf '损坏的时间戳\n' > "$HOME_TWO/.deathzero-skills/update_check_at"
CORRUPT_CACHE_OUTPUT="$(HOME="$HOME_TWO" SKILLS_UPDATE_URL="file://$MANIFEST" bash "$CHECK_SCRIPT" "0.1.0")"
assert_contains "$CORRUPT_CACHE_OUTPUT" "Deathzero44/skills v0.2.0"

# 4. 相同版本不提醒
HOME_THREE="$TEST_DIR/home-three"
mkdir -p "$HOME_THREE"
write_manifest "$MANIFEST" "0.1.0" "当前版本没有新增提醒，这条内容不应出现在用户回复中。"
SAME_VERSION_OUTPUT="$(HOME="$HOME_THREE" SKILLS_UPDATE_URL="file://$MANIFEST" bash "$CHECK_SCRIPT" "0.1.0")"
assert_empty "$SAME_VERSION_OUTPUT" "相同版本错误输出提醒"

# 5. 无效清单不提醒
HOME_FOUR="$TEST_DIR/home-four"
mkdir -p "$HOME_FOUR"
printf '{invalid json\n' > "$MANIFEST"
INVALID_OUTPUT="$(HOME="$HOME_FOUR" SKILLS_UPDATE_URL="file://$MANIFEST" bash "$CHECK_SCRIPT" "0.1.0")"
assert_empty "$INVALID_OUTPUT" "无效清单错误输出提醒"

# 6. 不带参数时使用脚本内的本地版本常量
HOME_FIVE="$TEST_DIR/home-five"
mkdir -p "$HOME_FIVE"
write_manifest "$MANIFEST" "0.1.0" "当前版本没有新增提醒，这条内容不应出现在用户回复中。"
LOCAL_CONST_OUTPUT="$(HOME="$HOME_FIVE" SKILLS_UPDATE_URL="file://$MANIFEST" bash "$CHECK_SCRIPT")"
assert_empty "$LOCAL_CONST_OUTPUT" "本地版本常量判断失败"

printf 'skills-update 更新检查测试通过\n'
