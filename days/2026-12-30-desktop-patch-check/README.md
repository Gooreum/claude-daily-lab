# desktop-patch-check

> 2026-12-30 · CLI 스크립트(Python 표준 라이브러리만, 키·모델·네트워크 불필요)

## 1. 무엇을 만들었나

Claude Desktop 앱 버전이 "기기 점검 테스트 코드를 지운 버전"인지 판정하는 CLI다. 버전 하나(`--version`) 또는 `host,version[,channel]` CSV 자산 목록(`--inventory`)을 받아 채널별 기준(stable 20.3155.2 · latest 20.9373.0 · staggered 19.39161.8)과 대조하고, 호스트마다 **패치됨 / 미패치 / 채널확인 / 형식오류**를 표 또는 JSON으로 낸다. 미패치·채널확인·형식오류가 하나라도 있으면 종료 코드 1이다.

## 2. 왜 만들었나

- 소식: Anthropic 지원 센터 "Removing a fraud prevention test from Claude"(12-29 갱신) — 12-15~27에 Free·Pro·Max·Ultra 계정의 10% 미만 데스크톱 앱에서 기기 정보 점검 테스트를 돌렸고, 끄고 나서 남은 비활성 코드는 앱을 갱신하면 지워진다. 기준 버전이 채널마다 다르다. (`news/2026-12-30.md` 1번)
- "앱을 갱신하라"는 공지가 구체적인 숫자(채널별 버전)로 나왔으니, 관리자가 PC 목록으로 바로 검증할 수 있게 만들 가치가 있다고 봤다. 같은 날 잡힌 다른 후보(샌드박스 실측 글)는 `sandbox-lint`(10-29)와 겹쳐 뺐다.
- 주의: 이 도구는 데이터 수집 여부를 알려 주지 않는다. 공식 글도 `Umber Finch` 파일이 있다고 수집이 일어났다는 뜻은 아니라고 한다. 앱이 **제거 버전 이상인지**만 본다.

## 3. 어떻게 만들었나

1. 공식 글에서 기준 버전 세 개를 옮겨 적었다(`THRESHOLDS`). 글의 문장("stable 채널 20.3155.2, latest 20.9373.0 이상, staggered 19.39161.8 이상")을 그대로 옮겼고, 테스트가 이 숫자를 다시 확인한다.
2. 버전 비교는 문자열이 아니라 정수 튜플로 한다. `20.10000.0`이 `20.9373.0`보다 크다는 것을 문자열 비교는 틀린다(테스트로 고정).
3. **채널을 모르는 경우**가 핵심이었다. 같은 `20.5000.0`이 stable이면 패치됨, latest면 미패치다. 그래서 채널이 비었거나 낯선 이름이면 세 채널 모두로 따져 전부 통과 → 패치됨, 전부 미달 → 미패치, 갈리면 "채널확인"으로 따로 낸다. 어림짐작으로 패치됨이라고 하지 않는다.
4. CSV는 머리글 대소문자·BOM·빈 줄을 받아 주고, `channel` 열은 선택이다. 형식이 틀린 버전은 표에 `형식오류`로 남겨 목록 전체는 계속 판정한다.
5. 종료 코드: 0 전부 패치됨 / 1 조치 필요한 행이 있음 / 2 사용 오류. 단일 `--version`이 형식 오류면 2다.
6. 도구: Claude Code(Sonnet 5.5)로 작성. 모델 호출은 없다.

## 4. 사용법

```bash
cd days/2026-12-30-desktop-patch-check
python3 desktop_patch_check.py --thresholds                       # 기준 버전과 출처
python3 desktop_patch_check.py --version 20.3155.2 --channel stable
python3 desktop_patch_check.py --inventory samples/inventory.csv  # 표
python3 desktop_patch_check.py --inventory pcs.csv --json         # 스크립트·대시보드용
```

CSV 형식(머리글 필수, `channel`은 선택):

```
host,version,channel
design-mac-01,20.9400.1,latest
hr-win-02,20.5000.0,
```

앱 버전은 직접 확인해서 적는다(앱의 정보 화면이나 자산 관리 도구). 채널을 모르면 비워 두면 된다.

## 5. 테스트 결과

`bash test.sh` (이 폴더에서, 키·모델·네트워크 없음) — 실제 출력의 요약:

```
Ran 28 tests in 0.006s
OK
--- 데모 1: 샘플 자산 목록 판정 (미패치가 있으면 exit 1이 정상)
design-mac-01  20.9400.1      latest     패치됨 — latest 기준 20.9373.0 이상
design-mac-02  20.5000.0      latest     미패치 — latest 기준 20.9373.0 미만 — 앱 업데이트 필요
dev-win-07     20.3155.2      stable     패치됨 — stable 기준 20.3155.2 이상
dev-win-08     20.3155.1      stable     미패치 — stable 기준 20.3155.2 미만 — 앱 업데이트 필요
ops-linux-03   19.39161.8     staggered  패치됨 — staggered 기준 19.39161.8 이상
ops-linux-04   19.30000.0     staggered  미패치 — staggered 기준 19.39161.8 미만 — 앱 업데이트 필요
hr-win-02      20.5000.0      -          채널확인 — 채널을 알아야 한다: stable,staggered이면 패치됨, latest이면 미패치
old-pc-09      18.1.0         -          미패치 — 어느 채널이어도 기준 미만 — 앱 업데이트 필요
bad-row        abc            stable     형식오류 — 버전 형식이 아니다(예: 20.3155.2)
합계 9대: 패치됨 3 · 미패치 4 · 채널확인 1 · 형식오류 1
--- 데모 2: 버전 하나 (패치됨이면 exit 0)
합계 1대: 패치됨 1 · 미패치 0 · 채널확인 0 · 형식오류 0
ALL TESTS PASSED
```

테스트 28개: 버전 파싱 5, 알려진 채널 경계값 5, 채널 모름 5, CSV 7, CLI 6. 모델 호출이 없어 `e2e.sh`는 없다.

## 6. 한계와 다음 아이디어

- **앱 버전을 자동으로 읽지 못한다.** Linux 러너에서 만들어 Mac·Windows·Linux 설치본의 버전 위치를 확인하지 못했다. 자산 관리 도구의 내보내기 CSV를 쓰는 것을 전제로 한다. 설치본에서 읽는 `--detect`는 실제 PC에서 확인한 뒤에 넣는 게 맞다.
- 기준 버전은 12-29 공식 글 기준이다. 공식 글이 갱신되면(예: 모바일 앱 업데이트 안내) `THRESHOLDS`와 `--thresholds` 문구를 손으로 고쳐야 한다. 공식 글을 자동으로 읽어 비교하는 기능은 넣지 않았다.
- 채널 간 번호 체계가 달라(staggered는 19.x, 나머지는 20.x) 다른 채널의 숫자를 자기 채널에 적으면 틀린 판정이 나온다. 채널을 모를 때 "채널확인"으로 내는 이유다.
- iOS·Android 앱은 다루지 않는다. 공식 글은 모바일도 코드가 있었고 업데이트가 곧 나온다고만 하며 기준 버전을 주지 않았다.
- 이 도구는 개인 계정 사용 여부, 수집 여부를 알려 주지 않는다. 다음 아이디어: 공식 글 FAQ를 근거로 한 사내 안내문 생성(`--notice`), 모바일 기준 버전이 나오면 열 추가.

## 7. 출처

- https://support.claude.com/en/articles/19289096-removing-a-fraud-prevention-test-from-claude — 공식 안내(기준 버전·수집 항목·제외 대상, 12-29 갱신)
- https://latent.space/p/ainews-declaude/ — 개발자 반응 정리(2차 자료, 참고만)
- https://claude.ai/download — 업데이트 내려받기 (공식 글이 안내)
