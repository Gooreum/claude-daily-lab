#!/usr/bin/env python3
"""desktop-patch-check — Claude Desktop 버전이 "기기 점검 테스트 코드 제거" 기준을 넘었는지 판정한다.

기준(공식 지원 센터 글, 2026-12-29 갱신):
  stable    >= 20.3155.2
  latest    >= 20.9373.0
  staggered >= 19.39161.8

전부 로컬에서만 돈다. 네트워크·키·모델이 필요 없다. 표준 라이브러리만 쓴다.

사용:
  desktop_patch_check.py --version 20.3000.0 --channel stable
  desktop_patch_check.py --inventory pcs.csv [--json]
  desktop_patch_check.py --thresholds

종료 코드: 0 전부 패치됨 / 1 미패치·채널 확인 필요·형식 오류 행이 하나라도 있음 / 2 사용 오류(인자·파일·단일 버전 형식)
"""
import argparse
import csv
import json
import re
import sys

SOURCE = "https://support.claude.com/en/articles/19289096-removing-a-fraud-prevention-test-from-claude"

# 공식 글의 기준 버전. 채널 이름은 공식 글 표기를 따른다.
THRESHOLDS = {
    "stable": (20, 3155, 2),
    "latest": (20, 9373, 0),
    "staggered": (19, 39161, 8),
}

PATCHED = "patched"
UNPATCHED = "unpatched"
AMBIGUOUS = "ambiguous"
INVALID = "invalid"

_VER = re.compile(r"^v?(\d+(?:\.\d+){1,3})$")


def parse_version(text):
    """'20.3155.2' / 'v20.3155.2' → (20, 3155, 2). 잘못된 값이면 None."""
    m = _VER.match((text or "").strip())
    if not m:
        return None
    parts = tuple(int(p) for p in m.group(1).split("."))
    # 비교를 위해 3칸으로 맞춘다(20.3 → 20.3.0). 네 칸 이상은 그대로 둔다.
    while len(parts) < 3:
        parts += (0,)
    return parts


def fmt(t):
    return ".".join(str(x) for x in t)


def judge(version, channel=None):
    """(상태, 설명) 을 돌려준다."""
    v = parse_version(version)
    if v is None:
        return INVALID, "버전 형식이 아니다(예: 20.3155.2)"
    ch = (channel or "").strip().lower()
    if ch in THRESHOLDS:
        need = THRESHOLDS[ch]
        if v >= need:
            return PATCHED, f"{ch} 기준 {fmt(need)} 이상"
        return UNPATCHED, f"{ch} 기준 {fmt(need)} 미만 — 앱 업데이트 필요"
    # 채널을 모르거나 이름이 낯설면 세 채널 모두에 대해 따져 본다.
    results = {name: v >= need for name, need in THRESHOLDS.items()}
    hint = "채널 이름이 낯설다(" + ch + "). " if ch else ""
    if all(results.values()):
        return PATCHED, hint + "어느 채널이어도 기준 이상"
    if not any(results.values()):
        return UNPATCHED, hint + "어느 채널이어도 기준 미만 — 앱 업데이트 필요"
    ok = ",".join(n for n, r in results.items() if r)
    bad = ",".join(n for n, r in results.items() if not r)
    return AMBIGUOUS, hint + f"채널을 알아야 한다: {ok}이면 패치됨, {bad}이면 미패치"


def read_inventory(path):
    """CSV(host,version[,channel])를 읽는다. 첫 줄은 머리글이어야 한다."""
    with open(path, newline="", encoding="utf-8-sig") as f:
        rd = csv.DictReader(f)
        if not rd.fieldnames:
            raise ValueError("빈 파일이다")
        names = {n.strip().lower(): n for n in rd.fieldnames if n}
        if "host" not in names or "version" not in names:
            raise ValueError("머리글에 host, version 열이 있어야 한다(channel은 선택)")
        rows = []
        for i, r in enumerate(rd, start=2):
            host = (r.get(names["host"]) or "").strip()
            if not host and not any((v or "").strip() for v in r.values()):
                continue  # 빈 줄
            rows.append({
                "line": i,
                "host": host or f"(줄 {i})",
                "version": (r.get(names["version"]) or "").strip(),
                "channel": (r.get(names["channel"]) or "").strip() if "channel" in names else "",
            })
        return rows


def evaluate(rows):
    out = []
    for r in rows:
        status, why = judge(r["version"], r["channel"])
        out.append({**r, "status": status, "why": why})
    return out


def summarize(results):
    counts = {PATCHED: 0, UNPATCHED: 0, AMBIGUOUS: 0, INVALID: 0}
    for r in results:
        counts[r["status"]] += 1
    return counts


LABEL = {PATCHED: "패치됨", UNPATCHED: "미패치", AMBIGUOUS: "채널확인", INVALID: "형식오류"}


def print_table(results):
    w = max([4] + [len(r["host"]) for r in results])
    print(f"{'호스트':<{w}}  {'버전':<14} {'채널':<10} 판정")
    for r in results:
        print(f"{r['host']:<{w}}  {r['version'] or '-':<14} {r['channel'] or '-':<10} {LABEL[r['status']]} — {r['why']}")
    c = summarize(results)
    print(f"합계 {len(results)}대: 패치됨 {c[PATCHED]} · 미패치 {c[UNPATCHED]} · 채널확인 {c[AMBIGUOUS]} · 형식오류 {c[INVALID]}")


def print_thresholds():
    print("Claude Desktop 기기 점검 테스트 코드 제거 기준 버전 (공식 글, 2026-12-29 갱신)")
    for name, t in THRESHOLDS.items():
        print(f"  {name:<10} {fmt(t)} 이상")
    print("테스트: 2026-12-15 ~ 12-27, Free·Pro·Max·Ultra 계정의 10% 미만. Team·Enterprise·API·터미널 Claude Code는 제외.")
    print("Linux(apt): sudo apt update && sudo apt upgrade — 회사가 업데이트를 관리하면 IT팀에 요청.")
    print("출처: " + SOURCE)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Claude Desktop 기기 점검 테스트 코드 제거 버전 판정")
    ap.add_argument("--version", help="앱 버전 한 개 (예: 20.3155.2)")
    ap.add_argument("--channel", help="stable | latest | staggered (모르면 생략)")
    ap.add_argument("--inventory", help="host,version[,channel] CSV 파일")
    ap.add_argument("--json", action="store_true", help="JSON으로 출력")
    ap.add_argument("--thresholds", action="store_true", help="기준 버전과 출처를 출력하고 끝낸다")
    a = ap.parse_args(argv)

    if a.thresholds:
        print_thresholds()
        return 0
    if bool(a.version) == bool(a.inventory):
        print("오류: --version 또는 --inventory 중 정확히 하나를 주세요 (--thresholds 로 기준 확인)", file=sys.stderr)
        return 2
    try:
        rows = read_inventory(a.inventory) if a.inventory else [
            {"line": 0, "host": "(입력)", "version": a.version, "channel": a.channel or ""}]
    except (OSError, ValueError) as e:
        print(f"오류: {e}", file=sys.stderr)
        return 2
    results = evaluate(rows)
    counts = summarize(results)
    if a.json:
        print(json.dumps({"source": SOURCE, "counts": counts, "results": results}, ensure_ascii=False, indent=2))
    else:
        print_table(results)
    if not a.inventory and counts[INVALID]:
        return 2  # 단일 입력이 잘못된 경우는 사용 오류
    return 1 if (counts[UNPATCHED] or counts[AMBIGUOUS] or counts[INVALID]) else 0


if __name__ == "__main__":
    sys.exit(main())
