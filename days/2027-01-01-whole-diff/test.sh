#!/usr/bin/env bash
# 키·모델 없이 돈다. 임시 git 저장소를 만들어 시험한다.
set -euo pipefail
cd "$(dirname "$0")"
python3 -m unittest -v test_whole_diff 2>&1
