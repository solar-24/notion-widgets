#!/usr/bin/env python3
"""경쟁 채널 레이더(data/rivals.json)를 유튜브 공개 RSS로 갱신해요.

GitHub Actions에서 3시간마다 돌아요. 표준 라이브러리만 써요.
- 채널마다 가장 최근 롱폼 영상 1개(쇼츠 제외)와 조회수
- spark: 최근 롱폼 8개의 조회수(오래된 → 최신)
- summary: 같은 영상이면 기존 한 줄 요약을 유지, 새 영상이면 비워 둬요
"""
import json
import time
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone, timedelta
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data" / "rivals.json"
NS = {
    "a": "http://www.w3.org/2005/Atom",
    "media": "http://search.yahoo.com/mrss/",
}
CHANNELS = [
    ("김한용의 MOCAR", "UCd5CdYxogKBwvv1xyuxhvZA"),
    ("미디어오토", "UCT29dZNPg6exiMyMrVLL0fg"),
    ("우파푸른하늘", "UCFUpTxU3nlGed-suY-FjjxA"),
    ("모트라인", "UCMTZqwCdw9Nynw9BkCgfeRQ"),
    ("비피디", "UCrOl7IuctoHW0iW-Gozj4EQ"),
    ("차플레이", "UC3EoxBWACw1aMJca4OKhFUg"),
]
KST = timezone(timedelta(hours=9))


def fetch(cid, tries=5):
    url = f"https://www.youtube.com/feeds/videos.xml?channel_id={cid}"
    last = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "notion-widgets/1.0"})
            with urllib.request.urlopen(req, timeout=20) as r:
                body = r.read()
            if body.lstrip().startswith(b"<?xml") or b"<feed" in body[:500]:
                return ET.fromstring(body)
            last = "not xml"
        except Exception as e:  # 503 등은 잠깐 뒤 재시도
            last = e
        time.sleep(3 * (i + 1))
    raise RuntimeError(f"{cid}: {last}")


def longform(root):
    out = []
    for e in root.findall("a:entry", NS):
        link = e.find("a:link", NS).get("href", "")
        title = e.find("a:title", NS).text or ""
        if "/shorts/" in link or "#shorts" in title.lower():
            continue
        stats = e.find("media:group/media:community/media:statistics", NS)
        out.append({
            "title": title,
            "url": link,
            "published": e.find("a:published", NS).text,
            "views": int(stats.get("views", 0)) if stats is not None else 0,
        })
    return out  # 최신 → 오래된 순


def main():
    old = json.loads(DATA.read_text(encoding="utf-8")) if DATA.exists() else {}
    prev = {c.get("name"): c for c in old.get("channels", [])}
    channels, failed = [], []
    for name, cid in CHANNELS:
        try:
            vids = longform(fetch(cid))
        except Exception as e:
            print("실패:", name, e)
            failed.append(name)
            if name in prev:
                channels.append(prev[name])  # 못 가져오면 지난 값 유지
            continue
        if not vids:
            failed.append(name)
            if name in prev:
                channels.append(prev[name])
            continue
        top = vids[0]
        p = prev.get(name, {})
        channels.append({
            "name": name,
            "channel_id": cid,
            "title": top["title"],
            "url": top["url"],
            "published": top["published"],
            "views": top["views"],
            "summary": p.get("summary", "") if p.get("url") == top["url"] else "",
            "spark": [v["views"] for v in reversed(vids[:8])],
        })
        time.sleep(1)
    if len(failed) == len(CHANNELS):
        raise SystemExit("모든 채널을 못 가져왔어요. 파일을 바꾸지 않아요.")
    now = datetime.now(timezone.utc)
    out = {
        "updated": now.astimezone(KST).strftime("%Y-%m-%d %H:%M"),
        "note": old.get("note", "시간당 조회수 ÷ 10,000 (시간당 1만 회 = 100%) · 수집 시점 기준"),
        "channels": channels,
        "collected": now.replace(microsecond=0).isoformat(),
    }
    DATA.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"갱신 {len(CHANNELS) - len(failed)}/{len(CHANNELS)}", "실패: " + ", ".join(failed) if failed else "")


if __name__ == "__main__":
    main()
