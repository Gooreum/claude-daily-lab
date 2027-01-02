# mcp-weigh

## 1. 무엇을 만들었나
`.mcp.json`에 적힌 MCP 서버를 하나씩 띄워 도구 목록(`tools/list`)의 크기를 재는 CLI 스크립트(`mcp_weigh.py`, 파이썬 표준 라이브러리만 사용)다. 서버별 도구 수, 원본 토큰 근사치, 아이콘·출력 형식 같은 필드를 뺀 토큰 근사치, 가장 큰 도구 3개를 표로 보여 준다. `--price`를 주면 월 입력 비용도 계산하고, `--dry-run`은 서버를 띄우지 않고 실행할 명령만 보여 준다.

## 2. 왜 만들었나
- 소식: [dev.to 01-02: 공개 MCP 서버 30개 = 매 턴 308,344토큰](https://dev.to/indexslate/gonggae-mcp-seobeo-30gae-mae-teon-308344tokeun-tul-jeongyiga-keontegseuteue-deuleoganeun-biyongeul-jigjeob-jaessda-19af) (`news/2027-01-02.md` 2번)
- 글은 서버를 붙이면 안 쓰는 도구의 정의까지 매 턴 모델에 들어가고 서버마다 크기가 수십 배 다르다고 측정했다. 어느 서버가 큰지 알아야 끄든 줄이든 할 수 있다. 내 `.mcp.json`으로 같은 측정을 하는 도구는 작게 만들 수 있고 가짜 서버로 키 없이 테스트된다.
- 글의 수치는 작성자 한 명의 측정이고, 글 끝에 작성자의 점검 사이트 홍보가 있다. 이 도구는 그 사이트와 무관하게 로컬에서만 돈다.

## 3. 어떻게 만들었나
1. MCP stdio 규칙(줄바꿈으로 구분한 JSON-RPC)대로 `initialize` → `notifications/initialized` → `tools/list`를 직접 주고받는 작은 클라이언트를 썼다. `nextCursor`가 있으면 다음 쪽도 받는다(최대 50쪽).
2. 서버가 stdout에 로그를 섞어 찍어도 JSON이 아닌 줄은 버린다. 응답이 없으면 서버별 `--timeout`(기본 15초) 뒤 오류로 표시하고 다음 서버로 간다.
3. 크기는 `tools` 배열의 공백 없는 JSON 글자 수를 `--chars-per-token`(기본 4)으로 나눈 근사치다. 토크나이저를 쓰지 않은 것은 의존성을 넣지 않으려는 결정이다.
4. "슬림" 열은 도구마다 `icons`, `outputSchema`, `annotations`, `title`을 뺀 값이다. 이 넷을 클라이언트가 덜 보낸다는 것은 원문 작성자의 주장이고 나는 확인하지 못했다. 그래서 출력에 "가정"이라고 적는다.
5. 서버를 **실제로 실행**하는 도구라서 `--dry-run`을 넣었다. 믿지 못하는 `.mcp.json`은 먼저 `--dry-run`으로 명령을 본다. http·sse 서버는 재지 않고 건너뛴다.
6. 테스트용 가짜 서버(`fake_server.py`)는 정상, 응답 없음, 쪽 나눔, 로그 섞임 모드를 낸다. 마지막에 공개된 `@modelcontextprotocol/server-memory`로도 한 번 돌렸다.

## 4. 사용법
```bash
cd days/2027-01-02-mcp-weigh
python3 mcp_weigh.py ~/project/.mcp.json --dry-run          # 먼저 실행할 명령만 확인
python3 mcp_weigh.py ~/project/.mcp.json                    # 서버를 띄워 잰다
python3 mcp_weigh.py .mcp.json --price 2 --turns 200        # 월 입력 비용까지(100만 토큰당 $2 가정)
python3 mcp_weigh.py .mcp.json --only github --json         # 한 서버만, JSON 출력
```
예시 출력(가짜 서버 2개와 http 서버 1개):
```
서버                       도구      원본≈토큰      슬림≈토큰       월 $
small                     8        942        762      8.29
big                      60     62,578     61,228    550.69
remote                  (skip) http 서버는 재지 않음(stdio만)
합계                       68     63,520     61,990    558.98
```
오류가 난 서버가 하나라도 있으면 종료 코드가 1이다. 옵션 전체는 `--help`.

## 5. 테스트 결과
`bash test.sh` (키·모델 없이 가짜 서버로 돈다. e2e는 없다):
```
ok   서버 7개가 모두 결과에 나온다
ok   small 도구 3개
ok   big 도구 20개, small 보다 20배 넘게 큼
ok   슬림 값이 원본보다 작다
ok   페이지를 나눈 서버도 6개를 다 센다
ok   stdout 에 로그가 섞여도 센다
ok   응답 없는 서버는 시간 초과 오류
ok   없는 명령은 error 로 표시
ok   http 서버는 skip
ok   오류 서버가 있으면 종료코드 1
ok   설명 400자 도구 1개는 100토큰 이상
ok   --chars-per-token 을 2 로 하면 2배
ok   표에 합계와 월 비용 열이 있다
ok   표에 '가장 큰 도구' 줄이 있다
ok   --dry-run 종료코드 0
ok   --dry-run 은 서버를 실행하지 않는다
ok   --dry-run 이 실행할 명령을 보여 준다
ok   대조: 실제 실행하면 서버가 뜬다
ok   mcpServers 없는 파일은 오류로 끝난다

통과 19, 실패 0
```
실제 서버 확인(`npx -y @modelcontextprotocol/server-memory`, 이 환경에서 수동 실행):
```
memory                    9      2,764      1,193
가장 큰 도구 3개: memory/create_entities(410), memory/search_nodes(372), memory/open_nodes(363)
```
원문 표는 같은 서버를 글의 클라이언트별 표에서 원본 3,460토큰(o200k 토크나이저)으로 적었다. 내 근사치 2,764는 그보다 약 20% 적다. 글 작성자가 밝힌 "글자÷4는 실측보다 적다"와 같은 방향이다.

## 6. 한계와 다음 아이디어
- 토큰은 근사치다. 정확한 값은 쓰는 모델의 토크나이저로 다시 세야 한다. `--chars-per-token 3.3`처럼 보정은 할 수 있다.
- 실제로 Claude Code가 모델에 보내는 요청을 잡은 값이 아니다. "슬림" 열의 근거는 원문 작성자의 주장뿐이다.
- 인증이 필요한 서버와 http·sse 서버는 못 잰다. 환경변수를 `.mcp.json`의 `env`에서만 읽고 `${VAR}` 치환은 하지 않는다.
- 도구 지연 로딩(도구 검색)을 쓰는 클라이언트에서는 실제 기본 비용이 이 숫자보다 작을 수 있다.
- 다음 아이디어: 두 측정 결과를 비교하는 `--baseline`, CI에서 서버 추가 PR에 표를 붙이는 모드, 설명이 긴 도구를 자동으로 짚는 권고.

## 7. 출처
- https://dev.to/indexslate/gonggae-mcp-seobeo-30gae-mae-teon-308344tokeun-tul-jeongyiga-keontegseuteue-deuleoganeun-biyongeul-jigjeob-jaessda-19af
- https://modelcontextprotocol.io/specification/2025-06-18/server/tools
