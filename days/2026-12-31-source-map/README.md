# source-map

> 2026-12-31 · CLI 스크립트(Python 표준 라이브러리만, 키·모델·네트워크 불필요)

## 1. 무엇을 만들었나

Agent SDK의 `settingSources` 값을 넣으면 프로젝트에서 **무엇이 읽히고 무엇이 안 읽히는지** 표로 보여 주는 CLI다. 세 가지 명령이 있다.

- `explain <값>`: 값 하나(`project,local`, `none`, `default`)와 프로젝트 폴더를 받아 CLAUDE.md, 규칙, 명령, 훅 설정, 사용자 CLAUDE.md, 자동 메모리 각각의 "있음·읽힘"을 낸다. 있는데 안 읽히는 파일과 빠지는 훅 개수를 경고로 적는다.
- `scan <폴더>`: `.ts`·`.js`·`.py` 코드에서 `settingSources`·`setting_sources` 값을 찾아 줄 번호와 함께 같은 점검을 한다. 값을 안 준 호출은 "생략(기본값)"으로 표시한다.
- `table`: 측정표 전체를 출력한다.

종료 코드는 0 경고 없음, 1 경고 있음, 2 사용 오류다.

## 2. 왜 만들었나

- 소식: dev.to 12-30 "Claude Agent SDK settingSources: what loads, what doesn't, and why MEMORY.md still does (measured)" (`news/2026-12-31.md` 3번). 값을 `[]`로 주면 훅이 오류 없이 빠지고, 자동 메모리는 어떤 값에서도 읽힌다는 실측이다.
- 격리하려고 `[]`를 준 사람은 안전 훅도 함께 잃고, 이전 세션의 메모는 그대로 새어 들어온다. 둘 다 오류가 나지 않아 눈에 띄지 않는다. 표를 외우는 대신 내 프로젝트에 대어 보는 도구가 있으면 배포 전에 잡는다.
- `settings-live`(11-21)는 설정 파일의 검증 실패를 다루고, 이 도구는 어떤 출처를 읽을지 고른 결과를 다룬다. 겹치지 않는다.

## 3. 어떻게 만들었나

1. 글의 측정표를 코드의 `ARTIFACTS` 표로 옮겼다. 각 대상(파일·폴더)이 어느 출처(`user`·`project`·`local`)에서 읽히는지를 한 줄씩 적었다. 사용자 CLAUDE.md는 홈 폴더 기준, 나머지는 프로젝트 기준이다.
2. 자동 메모리는 출처와 무관하게 항상 읽힌다고 따로 취급했다. 출처를 좁혔는데(`[]`·`['project']`·`['local']` 등) 메모리를 끄지 않았으면 경고한다. `--memory-off`는 환경 변수나 `autoMemoryEnabled: false`로 껐다고 알려 주는 옵션이다.
3. 훅 설정 파일이 안 읽히는 경우에는 파일 안의 훅 명령 개수를 센다. "파일이 안 읽힌다"보다 "훅 2개가 빠진다"가 더 급하게 읽히기 때문이다. 훅이 없는 설정 파일은 훅 경고를 내지 않고, JSON이 깨졌으면 개수를 모른 채 경고한다.
4. `scan`은 SDK를 가져오는 파일만 본다. `node_modules`, `.git`, `dist` 등은 건너뛴다. 값이 없고 `query(`나 `ClaudeAgentOptions(`가 있으면 기본값으로 점검한다. `["admin"]`처럼 모르는 값은 "해석 못 한 값"으로 남긴다.
5. `.claude/` 아래 샘플 파일은 저장소에 두지 않았다(작성 도구가 그 경로를 막았다). 대신 `test.sh`가 임시 폴더에 샘플을 얹어 데모를 돌린다. 단위 테스트도 임시 폴더에 측정 글과 같은 구성을 만든다.
6. 도구: Claude Code(Sonnet 5.5)로 작성. 모델 호출은 없다.

## 4. 사용법

```bash
cd days/2026-12-31-source-map
python3 source_map.py table                                     # 측정표
python3 source_map.py explain none --project ~/my-agent         # settingSources: []
python3 source_map.py explain project,local --project ~/my-agent --memory-off
python3 source_map.py scan ~/my-agent                           # 코드에서 값을 찾아 점검
python3 source_map.py explain project --project . --json        # 스크립트·대시보드용
```

`--home`으로 홈 폴더를 바꿀 수 있다(기본 `~`). 값은 쉼표로 이어 쓰고, 빈 목록은 `none`이나 `[]`다.

예(요약): `explain none`의 결과는 `[]`에서 안 읽히는 파일과 `settings.json의 훅 1개가 읽히지 않는다 … SDK hooks 콜백으로 옮겨라`, `자동 메모리는 읽힌다`는 경고를 낸다.

## 5. 테스트 결과

로컬에서 `bash test.sh` 실행 결과(요약):

```
Ran 29 tests in 0.031s
OK
--- 데모 1: settingSources: [] → 훅이 조용히 빠짐 (exit 1이 정상)
  ! .claude/settings.json의 훅 1개가 읽히지 않는다 (오류 없이 빠진다). SDK `hooks` 콜백으로 옮겨라.
  ! .claude/settings.local.json의 훅 2개가 읽히지 않는다 (오류 없이 빠진다). SDK `hooks` 콜백으로 옮겨라.
  ! settingSources가 []여도 자동 메모리는 읽힌다. 격리하려면 CLAUDE_CODE_DISABLE_AUTO_MEMORY=1 또는 autoMemoryEnabled: false를 함께 준다.
--- 데모 2: 기본값 → 경고 없음 (exit 0)
--- 데모 3: 샘플 코드 스캔 (경고가 있으면 exit 1이 정상)
src/agent.ts:5  []
src/agent.ts:12  ['project']
src/worker.py:1  생략(기본값 user,project,local)
--- 데모 4: 측정표
ALL TESTS PASSED
```

단위 테스트 29개가 확인하는 것: 값 해석(대괄호·따옴표·중복·모르는 값), 측정표의 칸(기본값·`project`·`local`·`user`·`project,local`·`[]`), 자동 메모리가 모든 값에서 읽힘, 훅 개수 표시, 깨진 JSON, 코드 스캔(TS·Python·SDK 없는 파일·`node_modules`), 종료 코드 0·1·2.

e2e는 없다. 이 도구는 모델을 부르지 않는다. 또한 측정표는 글의 내용을 옮긴 것이라, 이 도구가 실제 SDK에서 같은 결과가 나오는지는 확인하지 않았다.

## 6. 한계와 다음 아이디어

- 측정은 글쓴이의 한 번 실험이다(SDK 0.3.358, Claude Code 2.1.358, macOS, Haiku, 값마다 2회, TypeScript SDK). 다른 버전이나 Python SDK에서는 달라질 수 있고, 이 도구는 그 가정을 코드에 박아 두었다. 새 버전에서 틀어지면 `ARTIFACTS` 표를 고쳐야 한다.
- 글이 시험하지 않은 것은 이 도구도 모른다: 기업 관리 설정, 하위 에이전트의 훅, 하위 폴더의 CLAUDE.md, 사용자 출처의 훅. 하위 폴더 CLAUDE.md는 표에 넣지 않았다.
- `scan`은 정규식이라 값이 변수에 담겨 있거나 다른 파일에서 오면 못 찾는다. 줄이 나뉜 `settingSources` 값은 찾지만, 문자열을 조합한 값은 못 읽는다.
- 자동 메모리를 껐는지는 사람이 `--memory-off`로 알려 줘야 한다. 코드에서 `CLAUDE_CODE_DISABLE_AUTO_MEMORY`나 `autoMemoryEnabled`를 찾아 자동으로 반영하는 것이 다음 단계다.
- 다음 아이디어: 실제 SDK를 짧게 돌려 측정표가 지금도 맞는지 확인하는 `e2e.sh`, `--fix`로 `hooks` 콜백 틀을 만들어 주는 기능.

## 7. 출처

- https://dev.to/vellumkasane/claude-agent-sdk-settingsources-what-loads-what-doesnt-and-why-memorymd-still-does-measured-55bh (확인 시점 200)
- https://code.claude.com/docs/en/changelog (Claude Code 2.1.358 확인용, 확인 시점 200)
