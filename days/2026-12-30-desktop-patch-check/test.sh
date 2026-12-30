#!/usr/bin/env bash
# 키·모델·네트워크 없이 도는 테스트. 이 폴더에서 `bash test.sh`.
set -euo pipefail
cd "$(dirname "$0")"
python3 -I -c "import ast; ast.parse(open('desktop_patch_check.py', encoding='utf-8').read())"
PYTHONDONTWRITEBYTECODE=1 python3 -B -m unittest -v test_check 2>&1
echo "--- 데모 1: 샘플 자산 목록 판정 (미패치가 있으면 exit 1이 정상)"
set +e
python3 -B desktop_patch_check.py --inventory samples/inventory.csv
rc=$?
set -e
[ "$rc" -eq 1 ] || { echo "기대한 exit 1이 아님: $rc"; exit 1; }
echo "--- 데모 2: 버전 하나 (패치됨이면 exit 0)"
python3 -B desktop_patch_check.py --version 20.9373.0 --channel latest
echo "--- 데모 3: 기준 버전 출력"
python3 -B desktop_patch_check.py --thresholds
echo "ALL TESTS PASSED"
