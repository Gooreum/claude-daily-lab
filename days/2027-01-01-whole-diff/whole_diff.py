#!/usr/bin/env python3
"""whole-diff: 새 파일까지 넣은 변경 요약·diff를 실제 색인을 건드리지 않고 만든다.

`git diff`는 아직 추가하지 않은(untracked) 새 파일을 보여 주지 않는다. 이 스크립트는
색인을 임시 파일로 복사해 거기에만 `git add -A`를 하고 `git diff --cached`를 읽는다.
표준 라이브러리와 git만 쓴다.
"""
import argparse
import fnmatch
import json
import os
import shutil
import subprocess
import sys
import tempfile

EMPTY_TREE = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"
SECRET_PATTERNS = [".env", ".env.*", "*.pem", "*.key", "id_rsa", "id_ed25519",
                   "credentials", "credentials.*", "*.p12", "*.pfx", ".npmrc", ".netrc"]


class GitError(RuntimeError):
    pass


def git(args, cwd, env=None, check=True):
    p = subprocess.run(["git", *args], cwd=cwd, env=env, capture_output=True)
    if check and p.returncode != 0:
        raise GitError(p.stderr.decode("utf-8", "replace").strip() or f"git {' '.join(args)} 실패")
    return p


def split_z(raw):
    return [x.decode("utf-8", "surrogateescape") for x in raw.split(b"\0") if x != b""]


def repo_root(start):
    p = git(["rev-parse", "--show-toplevel"], start, check=False)
    if p.returncode != 0:
        raise GitError("git 저장소가 아니다: " + start)
    return p.stdout.decode().strip()


def has_commit(root):
    return git(["rev-parse", "--verify", "-q", "HEAD^{commit}"], root, check=False).returncode == 0


class TempIndex:
    """실제 색인의 사본을 만들어 GIT_INDEX_FILE로 가리킨다. 실제 색인은 읽기만 한다."""

    def __init__(self, root):
        self.root = root
        src = git(["rev-parse", "--path-format=absolute", "--git-path", "index"], root).stdout.decode().strip()
        self.dir = tempfile.mkdtemp(prefix="whole-diff-")
        self.path = os.path.join(self.dir, "index")
        if os.path.exists(src):
            shutil.copyfile(src, self.path)
        self.env = dict(os.environ, GIT_INDEX_FILE=self.path)

    def close(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()


def collect(root, base=None):
    """변경 파일 목록과 전체 패치를 돌려준다."""
    base = base or ("HEAD" if has_commit(root) else EMPTY_TREE)
    untracked = set(split_z(git(["ls-files", "--others", "--exclude-standard", "-z"], root).stdout))
    with TempIndex(root) as ti:
        git(["add", "-A"], root, env=ti.env)
        status = split_z(git(["diff", "--cached", "--name-status", "-z", "-M", base], root, env=ti.env).stdout)
        num = git(["diff", "--cached", "--numstat", "-z", "-M", base], root, env=ti.env).stdout
        patch = git(["diff", "--cached", "-M", base], root, env=ti.env).stdout.decode("utf-8", "replace")
    files = []
    i = 0
    while i < len(status):
        code = status[i]
        kind = code[0]
        if kind in "RC":
            old, new = status[i + 1], status[i + 2]
            i += 3
        else:
            old, new = None, status[i + 1]
            i += 2
        files.append({"status": kind, "path": new, "old_path": old})
    stats = parse_numstat(num)
    for f in files:
        a, d = stats.get(f["path"], (0, 0, False))[:2]
        f["added"], f["deleted"] = a, d
        f["binary"] = stats.get(f["path"], (0, 0, False))[2]
        f["untracked"] = f["path"] in untracked
    return files, patch, sorted(untracked)


def parse_numstat(raw):
    parts = raw.split(b"\0")
    out = {}
    i = 0
    while i < len(parts):
        head = parts[i].decode("utf-8", "surrogateescape")
        if not head:
            i += 1
            continue
        a, d, path = head.split("\t", 2)
        if path == "":  # 이름 바꾸기: 다음 두 토큰이 옛 경로, 새 경로
            path = parts[i + 2].decode("utf-8", "surrogateescape")
            i += 3
        else:
            i += 1
        binary = a == "-"
        out[path] = (0 if binary else int(a), 0 if binary else int(d), binary)
    return out


def matches_any(path, globs):
    for g in globs:
        if g.endswith("/"):
            if path.startswith(g):
                return True
        elif fnmatch.fnmatch(path, g) or fnmatch.fnmatch(os.path.basename(path), g):
            return True
    return False


def analyze(files, allow, max_delete):
    warnings = []
    for f in files:
        p = f["path"]
        if f["status"] == "D":
            warnings.append({"kind": "deleted-file", "path": p, "detail": f"파일 삭제 ({f['deleted']}줄)"})
        elif f["deleted"] >= max_delete:
            warnings.append({"kind": "big-deletion", "path": p, "detail": f"{f['deleted']}줄 삭제 (기준 {max_delete}줄)"})
        if f["status"] in "AC" and matches_any(p, SECRET_PATTERNS):
            warnings.append({"kind": "secret-candidate", "path": p, "detail": "비밀값이 들어 있을 수 있는 이름의 새 파일"})
        if allow and not matches_any(p, allow):
            warnings.append({"kind": "out-of-scope", "path": p, "detail": "허용 범위(--allow) 밖"})
    return warnings


def render_summary(files, warnings, untracked_count):
    lines = []
    tot_a = sum(f["added"] for f in files)
    tot_d = sum(f["deleted"] for f in files)
    new_files = [f for f in files if f["status"] == "A"]
    lines.append(f"변경 파일 {len(files)}개 (+{tot_a} / -{tot_d})")
    lines.append(f"  새 파일 {len(new_files)}개, 그중 `git diff`에 안 보이는(untracked) 것 {untracked_count}개")
    if files:
        lines.append("")
        lines.append("상태  추가  삭제  경로")
        for f in files:
            tag = f["status"] + ("*" if f["untracked"] else " ")
            if f["binary"]:
                cnt = "  (binary)"
            else:
                cnt = f"{f['added']:>6}{f['deleted']:>6}"
            name = f["path"] if not f["old_path"] else f"{f['old_path']} -> {f['path']}"
            lines.append(f"{tag:<5}{cnt}  {name}")
        lines.append("  (* = untracked: 일반 `git diff`에는 없음)")
    if warnings:
        lines.append("")
        lines.append(f"주의 {len(warnings)}건")
        for w in warnings:
            lines.append(f"  [{w['kind']}] {w['path']}: {w['detail']}")
    return "\n".join(lines)


def build_parser():
    ap = argparse.ArgumentParser(description="새 파일까지 넣은 변경 요약·diff (실제 색인은 건드리지 않음)")
    ap.add_argument("--repo", default=".", help="저장소 경로 (기본: 현재 폴더)")
    ap.add_argument("--base", help="비교 기준 (기본: HEAD, 커밋이 없으면 빈 트리)")
    ap.add_argument("--patch", action="store_true", help="요약 대신 전체 diff를 출력 (claude -p 입력용)")
    ap.add_argument("--json", action="store_true", help="JSON으로 출력")
    ap.add_argument("--allow", action="append", default=[], metavar="GLOB",
                    help="허용 범위. 'src/'는 폴더, '*.py'는 이름 패턴. 여러 번 쓸 수 있다")
    ap.add_argument("--max-delete", type=int, default=50, help="파일 하나에서 이 줄 수 이상 지우면 주의 (기본 50)")
    ap.add_argument("--strict", action="store_true", help="주의가 있으면 종료 코드 1")
    return ap


def main(argv=None):
    args = build_parser().parse_args(argv)
    try:
        root = repo_root(args.repo)
        files, patch, untracked = collect(root, args.base)
    except GitError as e:
        print(f"오류: {e}", file=sys.stderr)
        return 2
    warnings = analyze(files, args.allow, args.max_delete)
    if args.patch:
        sys.stdout.write(patch)
    elif args.json:
        print(json.dumps({"files": files, "untracked": untracked, "warnings": warnings}, ensure_ascii=False, indent=2))
    else:
        print(render_summary(files, warnings, sum(1 for f in files if f["untracked"])))
    return 1 if (args.strict and warnings) else 0


if __name__ == "__main__":
    sys.exit(main())
