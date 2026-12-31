#!/usr/bin/env python3
"""source-map: Agent SDK `settingSources` 값마다 무엇이 읽히는지 미리 보여 주는 CLI.

표준 라이브러리만 쓴다. 키·모델·네트워크 불필요.

  python3 source_map.py explain project,local --project DIR [--home DIR]
  python3 source_map.py explain none --project DIR            # settingSources: []
  python3 source_map.py scan PATH [--project DIR] [--home DIR]  # 코드에서 값을 찾는다
  python3 source_map.py table                                  # 측정표만 출력

기준: dev.to 2026-12-30 실측(Agent SDK 0.3.358, Claude Code 2.1.358, macOS, Haiku,
값마다 2회). 다른 버전·운영체제에서는 달라질 수 있다.
종료 코드: 0 경고 없음 / 1 경고 있음 / 2 사용 오류.
"""
import argparse
import json
import os
import re
import sys

VALID = ("user", "project", "local")
DEFAULT = ("user", "project", "local")  # 값을 생략했을 때와 같다고 실측됨
ALWAYS = "always"

# (이름, 프로젝트나 홈 기준 상대 경로, 읽어 주는 출처, 기준)
# 기준: "home" = 홈 폴더 기준, "proj" = 프로젝트 기준
ARTIFACTS = (
    ("사용자 CLAUDE.md", ".claude/CLAUDE.md", "user", "home"),
    ("CLAUDE.md", "CLAUDE.md", "project", "proj"),
    ("규칙 .claude/rules/", ".claude/rules", "project", "proj"),
    ("명령 .claude/commands/", ".claude/commands", "project", "proj"),
    ("훅 .claude/settings.json", ".claude/settings.json", "project", "proj"),
    ("CLAUDE.local.md", "CLAUDE.local.md", "local", "proj"),
    ("훅 .claude/settings.local.json", ".claude/settings.local.json", "local", "proj"),
)
MEMORY_NOTE = "자동 메모리 MEMORY.md (항상)"


class UsageError(Exception):
    pass


def parse_sources(text):
    """'project,local' / 'none' / '[]' / 'default' → 튜플. 모르는 값은 UsageError."""
    t = text.strip().strip("[]").strip()
    if t.lower() in ("none", "empty", ""):
        return ()
    if t.lower() == "default":
        return DEFAULT
    out = []
    for part in re.split(r"[,\s]+", t):
        part = part.strip("'\"")
        if not part:
            continue
        if part not in VALID:
            raise UsageError("알 수 없는 출처 '%s' (허용: %s)" % (part, ", ".join(VALID)))
        if part not in out:
            out.append(part)
    return tuple(out)


def _exists(path):
    return os.path.exists(path)


def count_hooks(path):
    """settings 파일 안의 훅 명령 개수. 파일이 없으면 0, 깨졌으면 -1."""
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except FileNotFoundError:
        return 0
    except (OSError, ValueError):
        return -1
    hooks = data.get("hooks") if isinstance(data, dict) else None
    if not isinstance(hooks, dict):
        return 0
    n = 0
    for groups in hooks.values():
        if not isinstance(groups, list):
            continue
        for g in groups:
            inner = g.get("hooks") if isinstance(g, dict) else None
            n += len(inner) if isinstance(inner, list) else 0
    return n


def analyze(sources, project, home, memory_off=False):
    """읽히는 것·안 읽히는 것·경고를 돌려준다."""
    rows = []
    warnings = []
    for name, rel, src, base in ARTIFACTS:
        root = home if base == "home" else project
        path = os.path.join(root, rel) if root else None
        present = _exists(path) if path else None  # 폴더를 안 줬으면 알 수 없다
        loads = src in sources
        rows.append({"name": name, "path": rel, "source": src, "present": present, "loads": loads})
        if present and not loads:
            if rel.endswith("settings.json") or rel.endswith("settings.local.json"):
                n = count_hooks(path)
                if n != 0:
                    warnings.append({
                        "code": "hooks-dropped",
                        "text": "%s의 훅 %s개가 읽히지 않는다 (오류 없이 빠진다). SDK `hooks` 콜백으로 옮겨라."
                        % (rel, "여러" if n < 0 else n),
                    })
                    continue
            warnings.append({
                "code": "file-ignored",
                "text": "%s 파일이 있지만 출처 '%s'가 목록에 없어 읽히지 않는다." % (rel, src),
            })
    rows.append({"name": MEMORY_NOTE, "path": "~/.claude/projects/.../memory/MEMORY.md",
                 "source": ALWAYS, "present": None, "loads": not memory_off})
    if not memory_off:
        if sources == ():
            warnings.append({
                "code": "memory-leak",
                "text": "settingSources가 []여도 자동 메모리는 읽힌다. 격리하려면 "
                        "CLAUDE_CODE_DISABLE_AUTO_MEMORY=1 또는 autoMemoryEnabled: false를 함께 준다.",
            })
        elif set(sources) != set(DEFAULT):
            warnings.append({
                "code": "memory-leak",
                "text": "출처를 [%s]로 좁혀도 자동 메모리는 읽힌다." % ",".join(sources),
            })
    return {"sources": list(sources), "rows": rows, "warnings": warnings}


def render(result, title=None):
    lines = []
    if title:
        lines.append(title)
    s = result["sources"]
    lines.append("settingSources = [%s]" % ", ".join(repr(x) for x in s))
    lines.append("%-34s %-8s %-6s %s" % ("대상", "출처", "있음", "읽힘"))
    for r in result["rows"]:
        present = "-" if r["present"] is None else ("있음" if r["present"] else "없음")
        lines.append("%-34s %-8s %-6s %s" % (r["name"][:34], r["source"], present,
                                              "읽힘" if r["loads"] else "안 읽힘"))
    if result["warnings"]:
        lines.append("경고:")
        for w in result["warnings"]:
            lines.append("  ! %s" % w["text"])
    else:
        lines.append("경고 없음")
    return "\n".join(lines)


_LIST_RE = re.compile(r"(settingSources|setting_sources)\s*[:=]\s*(\[[^\]]*\])")
_SDK_RE = re.compile(r"claude-agent-sdk|claude_agent_sdk|@anthropic-ai/claude-agent-sdk")
_CALL_RE = re.compile(r"\bquery\s*\(|ClaudeAgentOptions\s*\(|ClaudeSDKClient\s*\(")
CODE_EXT = (".ts", ".tsx", ".js", ".mjs", ".cjs", ".py")
SKIP_DIRS = {"node_modules", ".git", "__pycache__", ".venv", "venv", "dist", "build"}


def scan_code(root):
    """코드에서 settingSources 값을 찾는다. [(파일, 줄, 값|None)]. None = SDK는 쓰는데 값이 없음."""
    found = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
        for fn in sorted(filenames):
            if not fn.endswith(CODE_EXT):
                continue
            path = os.path.join(dirpath, fn)
            try:
                with open(path, encoding="utf-8") as f:
                    text = f.read()
            except (OSError, UnicodeDecodeError):
                continue
            if not _SDK_RE.search(text):
                continue
            hits = list(_LIST_RE.finditer(text))
            for m in hits:
                line = text.count("\n", 0, m.start()) + 1
                try:
                    val = parse_sources(m.group(2))
                except UsageError:
                    val = None
                    found.append((path, line, "?" + m.group(2)))
                    continue
                found.append((path, line, val))
            if not hits and _CALL_RE.search(text):
                found.append((path, 1, None))
    return found


def cmd_table(_args):
    print("값별로 읽히는 것 (실측, Agent SDK 0.3.358 / Claude Code 2.1.358):")
    for label, srcs in (("생략", DEFAULT), ("['user','project','local']", DEFAULT),
                        ("['project','local']", ("project", "local")),
                        ("['project']", ("project",)), ("['local']", ("local",)), ("[]", ())):
        print()
        print(render(analyze(srcs, None, None), title="# " + label))
    return 0


def cmd_explain(args):
    sources = parse_sources(args.sources)
    project = args.project
    home = args.home
    res = analyze(sources, project, home, memory_off=args.memory_off)
    if args.json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
    else:
        print(render(res))
    return 1 if res["warnings"] else 0


def cmd_scan(args):
    if not os.path.isdir(args.path):
        raise UsageError("폴더가 아니다: %s" % args.path)
    found = scan_code(args.path)
    project = args.project or args.path
    bad = 0
    if not found:
        print("settingSources를 쓰는 Agent SDK 코드를 찾지 못했다: %s" % args.path)
        return 0
    results = []
    for path, line, val in found:
        rel = os.path.relpath(path, args.path)
        if isinstance(val, str):
            print("%s:%d  해석 못 한 값 %s" % (rel, line, val[1:]))
            results.append({"file": rel, "line": line, "sources": None, "warnings": ["unparsed"]})
            bad += 1
            continue
        omitted = val is None
        sources = DEFAULT if omitted else val
        res = analyze(sources, project, args.home, memory_off=args.memory_off)
        tag = "생략(기본값 user,project,local)" if omitted else "[%s]" % ", ".join(repr(x) for x in sources)
        print("%s:%d  %s" % (rel, line, tag))
        for w in res["warnings"]:
            print("    ! %s" % w["text"])
        results.append({"file": rel, "line": line, "omitted": omitted,
                        "sources": list(sources), "warnings": [w["code"] for w in res["warnings"]]})
        if res["warnings"]:
            bad += 1
    if args.json:
        print(json.dumps(results, ensure_ascii=False, indent=2))
    return 1 if bad else 0


def build_parser():
    p = argparse.ArgumentParser(prog="source_map", description=__doc__.splitlines()[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("table", help="값별 측정표 출력")
    e = sub.add_parser("explain", help="값 하나를 프로젝트에 적용했을 때 읽힐 것")
    e.add_argument("sources", help="예: project,local / none / default")
    e.add_argument("--project", default=".", help="프로젝트 폴더 (기본: 현재)")
    e.add_argument("--home", default=os.path.expanduser("~"), help="홈 폴더 (기본: ~)")
    e.add_argument("--memory-off", action="store_true", help="자동 메모리를 따로 껐다고 본다")
    e.add_argument("--json", action="store_true")
    s = sub.add_parser("scan", help="코드에서 settingSources를 찾아 점검")
    s.add_argument("path")
    s.add_argument("--project", help="점검할 프로젝트 폴더 (기본: path)")
    s.add_argument("--home", default=os.path.expanduser("~"))
    s.add_argument("--memory-off", action="store_true")
    s.add_argument("--json", action="store_true")
    return p


def main(argv=None):
    args = build_parser().parse_args(argv)
    try:
        if args.cmd == "table":
            return cmd_table(args)
        if args.cmd == "explain":
            return cmd_explain(args)
        return cmd_scan(args)
    except UsageError as e:
        print("오류: %s" % e, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
