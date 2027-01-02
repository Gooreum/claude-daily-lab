#!/usr/bin/env python3
"""mcp-weigh: .mcp.json 의 MCP 서버를 띄워 tools/list 크기(≈토큰)를 잰다.

표준 라이브러리만 쓴다. stdio 서버만 잰다(http/sse 는 건너뜀).
주의: 서버를 실제로 실행한다. 믿는 파일에만 쓰고, 먼저 --dry-run 으로 명령을 확인한다.
"""
import argparse, json, os, subprocess, sys, threading, queue, time

SLIM_KEYS = ("icons", "outputSchema", "annotations", "title")


def compact(o):
    return json.dumps(o, ensure_ascii=False, separators=(",", ":"))


def slim(tool):
    return {k: v for k, v in tool.items() if k not in SLIM_KEYS}


def tokens(chars, cpt):
    return int(round(chars / cpt))


class Rpc:
    """줄바꿈으로 구분된 JSON-RPC 를 stdio 로 주고받는다."""

    def __init__(self, proc):
        self.p, self.q, self.n = proc, queue.Queue(), 0
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self):
        for line in self.p.stdout:
            line = line.strip()
            if not line:
                continue
            try:
                self.q.put(json.loads(line))
            except ValueError:
                pass  # 서버가 stdout 에 섞어 찍은 로그는 무시
        self.q.put(None)

    def send(self, msg):
        self.p.stdin.write(compact(msg) + "\n")
        self.p.stdin.flush()

    def call(self, method, params, timeout):
        self.n += 1
        rid = self.n
        self.send({"jsonrpc": "2.0", "id": rid, "method": method, "params": params})
        end = time.time() + timeout
        while True:
            left = end - time.time()
            if left <= 0:
                raise TimeoutError(f"{method} 응답 {timeout:g}초 초과")
            try:
                m = self.q.get(timeout=left)
            except queue.Empty:
                raise TimeoutError(f"{method} 응답 {timeout:g}초 초과")
            if m is None:
                raise RuntimeError("서버가 응답 전에 종료됨")
            if m.get("id") == rid:
                if "error" in m:
                    raise RuntimeError(f"{method} 오류: {m['error'].get('message', m['error'])}")
                return m.get("result", {})


def fetch_tools(cfg, timeout):
    env = dict(os.environ)
    env.update({k: str(v) for k, v in (cfg.get("env") or {}).items()})
    proc = subprocess.Popen(
        [cfg["command"], *[str(a) for a in cfg.get("args", [])]],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        text=True, env=env, cwd=cfg.get("cwd") or None,
    )
    try:
        rpc = Rpc(proc)
        rpc.call("initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                                "clientInfo": {"name": "mcp-weigh", "version": "0.1"}}, timeout)
        rpc.send({"jsonrpc": "2.0", "method": "notifications/initialized"})
        tools, cursor = [], None
        for _ in range(50):  # 페이지 수 상한
            res = rpc.call("tools/list", {"cursor": cursor} if cursor else {}, timeout)
            tools += res.get("tools", [])
            cursor = res.get("nextCursor")
            if not cursor:
                break
        return tools
    finally:
        try:
            proc.stdin.close()
        except Exception:
            pass
        proc.kill()
        proc.wait()


def weigh(name, cfg, timeout, cpt):
    r = {"server": name}
    if cfg.get("type", "stdio") != "stdio" or "command" not in cfg:
        r.update(status="skip", note=f"{cfg.get('type', 'url')} 서버는 재지 않음(stdio만)")
        return r
    try:
        tools = fetch_tools(cfg, timeout)
    except FileNotFoundError:
        r.update(status="error", note=f"명령을 찾을 수 없음: {cfg['command']}")
        return r
    except Exception as e:
        r.update(status="error", note=str(e))
        return r
    sizes = sorted(((len(compact(t)), t.get("name", "?")) for t in tools), reverse=True)
    raw = sum(s for s, _ in sizes)
    sl = sum(len(compact(slim(t))) for t in tools)
    r.update(status="ok", tools=len(tools), raw=tokens(raw, cpt), slim=tokens(sl, cpt),
             top=[{"tool": n, "tokens": tokens(s, cpt)} for s, n in sizes[:3]])
    return r


def load(path):
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    servers = data.get("mcpServers")
    if not isinstance(servers, dict):
        raise SystemExit(f"{path}: 'mcpServers' 객체가 없습니다")
    return servers


def render(rows, args):
    out = []
    head = f"{'서버':<22}{'도구':>5}{'원본≈토큰':>11}{'슬림≈토큰':>11}"
    if args.price:
        head += f"{'월 $':>10}"
    out += [head, "-" * len(head)]
    tot_t = tot_r = tot_s = 0
    for r in rows:
        if r["status"] != "ok":
            out.append(f"{r['server']:<22}  ({r['status']}) {r['note']}")
            continue
        line = f"{r['server']:<22}{r['tools']:>5}{r['raw']:>11,}{r['slim']:>11,}"
        if args.price:
            line += f"{r['raw'] * args.turns * 22 * args.price / 1e6:>10,.2f}"
        out.append(line)
        tot_t += r["tools"]; tot_r += r["raw"]; tot_s += r["slim"]
    out.append("-" * len(head))
    tot = f"{'합계':<22}{tot_t:>5}{tot_r:>11,}{tot_s:>11,}"
    if args.price:
        tot += f"{tot_r * args.turns * 22 * args.price / 1e6:>10,.2f}"
    out.append(tot)
    big = [(t["tokens"], r["server"], t["tool"]) for r in rows if r["status"] == "ok" for t in r["top"]]
    if big:
        out.append("\n가장 큰 도구 3개: " + ", ".join(f"{s}/{t}({n:,})" for n, s, t in sorted(big, reverse=True)[:3]))
    out.append(f"\n토큰은 글자 수÷{args.chars_per_token:g} 근사치. 슬림은 {'·'.join(SLIM_KEYS)} 를 뺀 값(클라이언트마다 다름, 가정).")
    if args.price:
        out.append(f"월 $ = 원본 토큰 × 하루 {args.turns}턴 × 22일 × 100만 토큰당 ${args.price:g}, 캐시 제외.")
    return "\n".join(out)


def main(argv=None):
    ap = argparse.ArgumentParser(description="MCP 서버 도구 정의의 토큰 무게를 잰다")
    ap.add_argument("file", nargs="?", default=".mcp.json")
    ap.add_argument("--dry-run", action="store_true", help="서버를 띄우지 않고 실행할 명령만 보인다")
    ap.add_argument("--timeout", type=float, default=15, help="서버별 응답 제한(초)")
    ap.add_argument("--chars-per-token", type=float, default=4.0)
    ap.add_argument("--price", type=float, default=0, help="입력 100만 토큰당 달러. 주면 월 비용을 계산")
    ap.add_argument("--turns", type=int, default=200, help="하루 턴 수(월 비용 계산용)")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--only", action="append", help="이 이름의 서버만(여러 번 가능)")
    args = ap.parse_args(argv)

    servers = load(args.file)
    if args.only:
        servers = {k: v for k, v in servers.items() if k in args.only}
    if args.dry_run:
        for n, c in servers.items():
            if c.get("type", "stdio") == "stdio" and "command" in c:
                print(f"{n}: {c['command']} {' '.join(map(str, c.get('args', [])))}".rstrip())
            else:
                print(f"{n}: (건너뜀) {c.get('type', 'url')} 서버")
        print("\n--dry-run: 서버를 실행하지 않았습니다.")
        return 0
    rows = [weigh(n, c, args.timeout, args.chars_per_token) for n, c in servers.items()]
    print(compact(rows) if args.json else render(rows, args))
    return 1 if any(r["status"] == "error" for r in rows) else 0


if __name__ == "__main__":
    sys.exit(main())
