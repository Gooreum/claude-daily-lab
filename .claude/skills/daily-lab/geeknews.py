#!/usr/bin/env python3
"""geeknews.py — GeekNews RSS를 쌓아 두고 최근 글을 뽑는다 (표준 라이브러리만).

RSS에는 최근 20개만 들어 있어 하루 한 번 읽으면 대부분 놓친다. .github/workflows/geeknews.yml이
2시간마다 collect를 돌려 geeknews-cache 브랜치의 geeknews.json에 쌓고, /daily-lab이 list로 읽는다.
AI 글인지는 여기서 거르지 않는다(키워드로는 놓친다). /daily-lab의 Claude가 제목과 요약을 보고 판단한다.

  python3 geeknews.py collect --store geeknews.json   # RSS를 받아 합친다. 5일 지난 글은 지운다
  python3 geeknews.py list --hours 48                 # 쌓인 글 + 지금 RSS를 합쳐 최근 글을 출력한다
"""
import argparse
import datetime as dt
import html
import json
import os
import re
import sys
import urllib.request
import xml.etree.ElementTree as ET

FEED = "https://news.hada.io/rss/news"
CACHE = "https://raw.githubusercontent.com/Gooreum/claude-daily-lab/geeknews-cache/geeknews.json"
NS = {"a": "http://www.w3.org/2005/Atom"}
KEEP_DAYS = 5


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": "daily-lab-feed-reader/1.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read()


def parse(xml):
    out = {}
    for e in ET.fromstring(xml).findall("a:entry", NS):
        url = e.findtext("a:id", "", NS).strip()
        text = html.unescape(re.sub(r"<[^>]+>", " ", e.findtext("a:content", "", NS)))
        out[url] = {"title": e.findtext("a:title", "", NS).strip(), "url": url,
                    "published": e.findtext("a:published", "", NS).strip(),
                    "summary": re.sub(r"\s+", " ", text).strip()[:300]}
    if not out:
        raise ValueError("RSS에 글이 하나도 없음(형식이 바뀌었을 수 있음)")
    return out


def when(item):
    return dt.datetime.fromisoformat(item["published"])


def recent(items, now, hours):
    rows = [i for i in items.values() if when(i) >= now - dt.timedelta(hours=hours)]
    return sorted(rows, key=when, reverse=True)


def collect(store, now):
    items = {}
    if os.path.exists(store):
        with open(store, encoding="utf-8") as f:
            items = {i["url"]: i for i in json.load(f)["items"]}
    new = parse(fetch(FEED))
    # 이번 RSS가 지난번 것과 하나도 안 겹치면 그사이 글을 놓쳤을 수 있다
    if items and not set(items) & set(new):
        print("::warning::지난 수집과 겹치는 글이 없음. 그사이 글이 빠졌을 수 있음")
    added = len(set(new) - set(items))
    items.update(new)
    rows = recent(items, now, KEEP_DAYS * 24)
    with open(store, "w", encoding="utf-8") as f:
        json.dump({"items": rows}, f, ensure_ascii=False, indent=1)
        f.write("\n")
    print(f"새 글 {added}개, 보관 {len(rows)}개")


def show(hours, cache, now):
    items, errors = {}, []
    try:
        raw = open(cache, "rb").read() if os.path.exists(cache) else fetch(cache)
        items = {i["url"]: i for i in json.loads(raw)["items"]}
    except Exception as e:
        errors.append(f"쌓아 둔 글 읽기 실패: {e}")
    try:
        items.update(parse(fetch(FEED)))
    except Exception as e:
        errors.append(f"RSS 읽기 실패: {e}")
    rows = recent(items, now, hours)
    print(f"# GeekNews 최근 {hours}시간 {len(rows)}개" + (f" (가장 오래된 글 {rows[-1]['published'][:16]})" if rows else ""))
    for e in errors:
        print(f"! {e}")
    for i in rows:
        print(f"\n- {i['published'][:16]} | {i['title']}\n  {i['url']}\n  {i['summary']}")
    return 1 if len(errors) == 2 else 0


def main(argv=None):
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("collect")
    c.add_argument("--store", required=True)
    s = sub.add_parser("list")
    s.add_argument("--hours", type=int, default=48)
    s.add_argument("--cache", default=CACHE)
    a = ap.parse_args(argv)
    now = dt.datetime.now(dt.timezone.utc)
    if a.cmd == "collect":
        collect(a.store, now)
        return 0
    return show(a.hours, a.cache, now)


if __name__ == "__main__":
    sys.exit(main())
