#!/usr/bin/env python3
"""테스트용 가짜 MCP stdio 서버. 인자: <도구 수> <도구당 설명 글자 수> [mode]
mode: normal | silent(응답 안 함) | paged(2쪽에 나눠 줌) | noisy(stdout 에 로그 섞음)
환경변수 FAKE_MARKER 가 있으면 시작할 때 그 파일을 만든다(--dry-run 이 서버를 안 띄우는지 확인용)."""
import json, os, sys, time

n, size = int(sys.argv[1]), int(sys.argv[2])
mode = sys.argv[3] if len(sys.argv) > 3 else "normal"
if os.environ.get("FAKE_MARKER"):
    open(os.environ["FAKE_MARKER"], "w").close()


def tool(i):
    return {"name": f"tool{i}", "title": "T" * 10, "description": "d" * size,
            "inputSchema": {"type": "object", "properties": {}},
            "annotations": {"readOnlyHint": True}, "outputSchema": {"type": "object"}}


def out(o):
    sys.stdout.write(json.dumps(o) + "\n"); sys.stdout.flush()


if mode == "silent":
    time.sleep(30)
for line in sys.stdin:
    m = json.loads(line)
    if "id" not in m:
        continue
    if mode == "noisy":
        sys.stdout.write("starting up...\n")
    if m["method"] == "initialize":
        out({"jsonrpc": "2.0", "id": m["id"], "result": {"protocolVersion": "2025-06-18", "capabilities": {"tools": {}}, "serverInfo": {"name": "fake"}}})
    elif m["method"] == "tools/list":
        tools = [tool(i) for i in range(n)]
        if mode == "paged":
            if not m["params"].get("cursor"):
                out({"jsonrpc": "2.0", "id": m["id"], "result": {"tools": tools[: n // 2], "nextCursor": "p2"}})
            else:
                out({"jsonrpc": "2.0", "id": m["id"], "result": {"tools": tools[n // 2:]}})
        else:
            out({"jsonrpc": "2.0", "id": m["id"], "result": {"tools": tools}})
