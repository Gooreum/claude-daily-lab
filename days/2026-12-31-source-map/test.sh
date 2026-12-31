#!/usr/bin/env bash
# 키·모델·네트워크 없이 도는 테스트. 이 폴더에서 `bash test.sh`.
set -euo pipefail
cd "$(dirname "$0")"
python3 -I -c "import ast; ast.parse(open('source_map.py', encoding='utf-8').read())"
PYTHONDONTWRITEBYTECODE=1 python3 -B -m unittest -v test_source_map 2>&1

# 데모용 임시 프로젝트: 샘플 위에 설정 파일을 얹는다(.claude 경로는 저장소에 두지 않고 여기서 만든다).
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
cp -R samples/proj "$TMP/proj"
mkdir -p "$TMP/proj/.claude/rules" "$TMP/home/.claude"
echo "- 샘플 규칙" > "$TMP/proj/.claude/rules/style.md"
echo "샘플 사용자 규칙" > "$TMP/home/.claude/CLAUDE.md"
echo '{"hooks":{"PreToolUse":[{"matcher":"Bash","hooks":[{"type":"command","command":"echo shared"}]}]}}' > "$TMP/proj/.claude/settings.json"
echo '{"hooks":{"PreToolUse":[{"matcher":"Write","hooks":[{"type":"command","command":"echo a"},{"type":"command","command":"echo b"}]}]}}' > "$TMP/proj/.claude/settings.local.json"

echo "--- 데모 1: settingSources: [] → 훅이 조용히 빠짐 (exit 1이 정상)"
set +e
python3 -B source_map.py explain none --project "$TMP/proj" --home "$TMP/home"
rc=$?
set -e
[ "$rc" -eq 1 ] || { echo "기대한 exit 1이 아님: $rc"; exit 1; }

echo "--- 데모 2: 기본값 → 경고 없음 (exit 0)"
python3 -B source_map.py explain default --project "$TMP/proj" --home "$TMP/home"

echo "--- 데모 3: 샘플 코드 스캔 (경고가 있으면 exit 1이 정상)"
set +e
python3 -B source_map.py scan "$TMP/proj" --home "$TMP/home"
rc=$?
set -e
[ "$rc" -eq 1 ] || { echo "기대한 exit 1이 아님: $rc"; exit 1; }

echo "--- 데모 4: 측정표"
python3 -B source_map.py table | head -20
echo "ALL TESTS PASSED"
