# whole-diff

> 새 파일까지 넣은 변경 요약·diff를 **실제 색인을 건드리지 않고** 만드는 CLI. 날짜: 2027-01-01

## 1. 무엇을 만들었나

CLI 스크립트(`whole_diff.py`, 표준 라이브러리와 git만 사용)다. `git diff`는 아직 `git add`하지 않은 새 파일을 보여 주지 않는다. 이 도구는 색인을 임시 파일로 복사해 거기에만 `git add -A`를 하고, 그 결과로 변경 요약이나 전체 패치를 낸다.
요약에는 파일별 추가·삭제 줄 수, 일반 `git diff`에 안 보이는(untracked) 새 파일 표시, 그리고 주의 목록이 들어간다. 주의는 파일 삭제, 큰 삭제, 비밀값이 들어 있을 법한 이름의 새 파일, `--allow`로 정한 범위 밖 파일이다.

## 2. 왜 만들었나

- 계기: dev.to 01-01 [git diff Not Showing New Files: 239 of 544 Claude Code Checks](https://dev.to/ji_ai/git-diff-not-showing-new-files-239-of-544-claude-code-checks-2njj). 한 개발자의 기록에서 통째 `git diff` 544건 중 239건(44%)이 새 소스 파일을 빠뜨렸다. 새 파일 `eval`을 뺀 diff를 모델에게 10번 보여 주면 한 번도 못 찾고, 넣으면 5번 모두 찾았다(작성자의 작은 실험).
- 직접 만들어 볼 만하다고 본 이유: 해법(임시 색인 복사)이 작고 분명하며, 같은 날 올라온 "Opus 5.6이 범위 밖 코드를 지웠다"는 제보(news/2027-01-01.md 3번)의 걱정도 삭제·범위 표시로 함께 본다.
- 기존 결과물과 겹치지 않는다. `home-canary`(10-21)는 삭제를 막는 장치이고, 이것은 검토 입력을 고치는 도구다.

## 3. 어떻게 만들었나

1. `git rev-parse --path-format=absolute --git-path index`로 실제 색인 위치를 찾는다. 워크트리에서도 맞는 경로가 나온다.
2. 그 파일을 임시 폴더에 복사하고 환경 변수 `GIT_INDEX_FILE`로 가리킨 채 `git add -A`를 한다. `.gitignore`에 걸린 파일은 들어가지 않는다.
3. `git diff --cached --name-status -z -M`, `--numstat -z`, 전체 패치를 읽는다. `-z`로 한글·공백 이름과 이름 바꾸기를 안전하게 처리한다.
4. 일반 `git diff`에 안 보이는 것은 `git ls-files --others --exclude-standard`로 따로 세어 `*`로 표시한다.
5. 커밋이 하나도 없는 저장소는 빈 트리(`4b825dc…`)를 기준으로 삼는다.
6. 막힌 곳: 이름 바꾸기의 `numstat -z` 형식이 다르다(경로 칸이 비고 옛·새 경로가 뒤따른다). 파서에서 따로 처리했다.
7. 모델을 부르지 않는다. 키도 필요 없어서 `--dry-run` 같은 모드는 두지 않았다.

## 4. 사용법

```bash
# 요약
python3 whole_diff.py
# 허용 범위를 정하고, 주의가 있으면 종료 코드 1 (훅·CI용)
python3 whole_diff.py --allow src/ --allow '*.md' --strict
# 새 파일까지 넣은 전체 diff를 모델 검토에 넘기기
python3 whole_diff.py --patch | claude -p "이 변경에서 버그나 위험을 찾아 줘"
# JSON
python3 whole_diff.py --json
```

옵션: `--repo 경로`, `--base 기준`(기본 HEAD), `--max-delete N`(기본 50줄), `--allow 글롭`(`src/`는 폴더, `*.py`는 이름 패턴).
종료 코드: 0 정상, 1 `--strict`에서 주의 있음, 2 저장소 아님·git 오류.

이 저장소에서 돌린 예(푸시 전 상태):

```
변경 파일 4개 (+619 / -0)
  새 파일 4개, 그중 `git diff`에 안 보이는(untracked) 것 4개

상태  추가  삭제  경로
A*        5     0  days/2027-01-01-whole-diff/test.sh
A*      188     0  days/2027-01-01-whole-diff/test_whole_diff.py
A*      204     0  days/2027-01-01-whole-diff/whole_diff.py
A*      222     0  news/2027-01-01.md
  (* = untracked: 일반 `git diff`에는 없음)
```

## 5. 테스트 결과

`bash test.sh` (임시 git 저장소를 만들어 시험, 키·모델 불필요):

```
test_clean_repo (test_whole_diff.WholeDiffTest.test_clean_repo) ... ok
test_deleted_file_and_big_deletion_flagged (test_whole_diff.WholeDiffTest.test_deleted_file_and_big_deletion_flagged) ... ok
test_gitignored_files_are_excluded (test_whole_diff.WholeDiffTest.test_gitignored_files_are_excluded) ... ok
test_not_a_repo_returns_2 (test_whole_diff.WholeDiffTest.test_not_a_repo_returns_2) ... ok
test_out_of_scope_with_allow (test_whole_diff.WholeDiffTest.test_out_of_scope_with_allow) ... ok
test_real_index_is_untouched (test_whole_diff.WholeDiffTest.test_real_index_is_untouched) ... ok
test_repo_without_commits (test_whole_diff.WholeDiffTest.test_repo_without_commits) ... ok
test_runs_from_subfolder_and_worktree (test_whole_diff.WholeDiffTest.test_runs_from_subfolder_and_worktree) ... ok
test_secret_candidate_names (test_whole_diff.WholeDiffTest.test_secret_candidate_names) ... ok
test_strict_exit_code (test_whole_diff.WholeDiffTest.test_strict_exit_code) ... ok
test_summary_marks_untracked (test_whole_diff.WholeDiffTest.test_summary_marks_untracked) ... ok
test_untracked_file_is_in_patch_but_not_in_plain_git_diff (test_whole_diff.WholeDiffTest.test_untracked_file_is_in_patch_but_not_in_plain_git_diff) ... ok
test_unusual_names_binary_and_rename (test_whole_diff.WholeDiffTest.test_unusual_names_binary_and_rename) ... ok

----------------------------------------------------------------------
Ran 13 tests in 0.281s

OK
```

- 통과 13개, 실패 0개.
- 실제 색인의 SHA-256이 실행 전후 같음을 `test_real_index_is_untouched`가 확인한다. 손으로도 같은 해시를 확인했다.
- e2e는 없다. 모델을 부르지 않는다.

## 6. 한계와 다음 아이디어

- `.gitignore`에 걸리지 않은 큰 파일이나 `node_modules`가 있으면 패치가 커진다. 패치를 모델에 넘기기 전에 `--stat` 요약을 먼저 보라는 원문의 조언을 따라야 한다.
- 비밀값 후보는 **이름**만 본다. 파일 안의 키는 검사하지 않는다.
- `--allow` 글롭은 단순하다. `**` 같은 재귀 패턴은 지원하지 않는다.
- 서브모듈 안쪽 변경은 보지 않는다.
- 원문의 수치(44%)는 한 사람의 한 달 기록이다. 이 도구가 그 수치를 다시 재현한 것은 아니다.
- 다음 아이디어: Claude Code 훅(`Stop`)에 `--strict`를 물려 범위 밖 변경이 있으면 마무리를 막기, `--allow`를 `.whole-diff` 파일에서 읽기.

## 7. 출처

- https://dev.to/ji_ai/git-diff-not-showing-new-files-239-of-544-claude-code-checks-2njj
- https://git-scm.com/docs/git-diff
- 오늘의 수집: [news/2027-01-01.md](../../news/2027-01-01.md)
