#!/usr/bin/env bash
# 키·모델 없이 돈다. 가짜 MCP 서버로 mcp_weigh.py 를 검증한다.
cd "$(dirname "$0")" || exit 1
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
PY=python3; FAKE="$PWD/fake_server.py"; pass=0; fail=0
ok()  { pass=$((pass+1)); echo "ok   $1"; }
bad() { fail=$((fail+1)); echo "FAIL $1"; }
check() { if eval "$2"; then ok "$1"; else bad "$1"; fi; }

cat > "$T/mcp.json" <<J
{"mcpServers":{
 "small":{"command":"$PY","args":["$FAKE","3","100"]},
 "big":{"command":"$PY","args":["$FAKE","20","2000"]},
 "paged":{"command":"$PY","args":["$FAKE","6","100","paged"]},
 "noisy":{"command":"$PY","args":["$FAKE","2","100","noisy"]},
 "silent":{"command":"$PY","args":["$FAKE","1","1","silent"]},
 "ghost":{"command":"no-such-binary-xyz"},
 "remote":{"type":"http","url":"https://example.invalid/mcp"}
}}
J

J=$($PY mcp_weigh.py "$T/mcp.json" --json --timeout 2); rc=$?
get() { echo "$J" | $PY -c "import sys,json; r={x['server']:x for x in json.load(sys.stdin)}; print($1)"; }

check "서버 7개가 모두 결과에 나온다"        '[ "$(get "len(r)")" = 7 ]'
check "small 도구 3개"                       '[ "$(get "r[\"small\"][\"tools\"]")" = 3 ]'
check "big 도구 20개, small 보다 20배 넘게 큼" '[ "$(get "int(r[\"big\"][\"raw\"] > 20*r[\"small\"][\"raw\"])")" = 1 ]'
check "슬림 값이 원본보다 작다"               '[ "$(get "int(r[\"big\"][\"slim\"] < r[\"big\"][\"raw\"])")" = 1 ]'
check "페이지를 나눈 서버도 6개를 다 센다"     '[ "$(get "r[\"paged\"][\"tools\"]")" = 6 ]'
check "stdout 에 로그가 섞여도 센다"          '[ "$(get "r[\"noisy\"][\"tools\"]")" = 2 ]'
check "응답 없는 서버는 시간 초과 오류"        '[ "$(get "r[\"silent\"][\"status\"]")" = error ] && echo "$J" | grep -q "초과"'
check "없는 명령은 error 로 표시"             '[ "$(get "r[\"ghost\"][\"status\"]")" = error ]'
check "http 서버는 skip"                      '[ "$(get "r[\"remote\"][\"status\"]")" = skip ]'
check "오류 서버가 있으면 종료코드 1"           '[ "$rc" = 1 ]'

# 토큰 근사: 도구 1개, 설명 400자 → 원본은 400자보다 크고 글자수/4 로 환산
J1=$($PY mcp_weigh.py <(echo "{\"mcpServers\":{\"a\":{\"command\":\"$PY\",\"args\":[\"$FAKE\",\"1\",\"400\"]}}}") --json)
check "설명 400자 도구 1개는 100토큰 이상"     '[ "$(echo "$J1" | $PY -c "import sys,json; print(int(json.load(sys.stdin)[0][\"raw\"]>=100))")" = 1 ]'
check "--chars-per-token 을 2 로 하면 2배"      '[ "$($PY mcp_weigh.py <(echo "{\"mcpServers\":{\"a\":{\"command\":\"$PY\",\"args\":[\"$FAKE\",\"1\",\"400\"]}}}") --json --chars-per-token 2 | $PY -c "import sys,json; print(json.load(sys.stdin)[0][\"raw\"])")" = "$(( $(echo "$J1" | $PY -c "import sys,json; print(json.load(sys.stdin)[0][\"raw\"])") * 2 ))" ]'

# 표 출력과 월 비용
TAB=$($PY mcp_weigh.py "$T/mcp.json" --only small --only big --price 2 --turns 200)
check "표에 합계와 월 비용 열이 있다"            'echo "$TAB" | grep -q "합계" && echo "$TAB" | grep -qF "월 $"'
check "표에 '가장 큰 도구' 줄이 있다"            'echo "$TAB" | grep -q "가장 큰 도구"'

# --dry-run 은 서버를 띄우지 않는다
rm -f "$T/marker"
FAKE_MARKER="$T/marker" $PY mcp_weigh.py "$T/mcp.json" --dry-run > "$T/dry.txt"; drc=$?
check "--dry-run 종료코드 0"                    '[ "$drc" = 0 ]'
check "--dry-run 은 서버를 실행하지 않는다"       '[ ! -e "$T/marker" ]'
check "--dry-run 이 실행할 명령을 보여 준다"      'grep -q "fake_server.py" "$T/dry.txt" && grep -q "건너뜀" "$T/dry.txt"'
FAKE_MARKER="$T/marker" $PY mcp_weigh.py "$T/mcp.json" --only small > /dev/null
check "대조: 실제 실행하면 서버가 뜬다"           '[ -e "$T/marker" ]'

# 잘못된 파일
echo '{}' > "$T/empty.json"
check "mcpServers 없는 파일은 오류로 끝난다"       '! $PY mcp_weigh.py "$T/empty.json" >/dev/null 2>&1'

echo; echo "통과 $pass, 실패 $fail"
[ "$fail" = 0 ]
