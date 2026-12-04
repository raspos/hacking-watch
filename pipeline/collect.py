"""뉴스 수집: 언론사 공식 RSS + 구글 뉴스 검색 RSS(+ 선택: 네이버 검색 API).

  python -X utf8 pipeline/collect.py              # 정기 수집(최근 3일)
  python -X utf8 pipeline/collect.py --backfill   # 2025-01-01 이후 소급 수집(분기 단위 검색)

접근 제한을 우회하지 않는다: 공개 RSS·검색 RSS만 읽고 기사 본문은 내려받지 않는다(제목·시각·링크만 저장).
결과는 data/news.json 에 누적하고, 사고 연결·후보 등록은 link.py 가 한다.
"""
from __future__ import annotations

import argparse
import datetime as dt
import email.utils
import json
import os
import re
import sys
import time
import urllib.parse
import xml.etree.ElementTree as ET

sys.path.insert(0, os.path.dirname(__file__))
from common import (DATA, KST, OUTLETS, classify_news, extract_figures, fetch, find_companies, is_relevant,  # noqa: E402
                    norm_title, now_kst, outlet_of, read_json, sha, write_json)

PUBLISHER_FEEDS = [
    "https://www.yna.co.kr/rss/news.xml",
    "https://www.yna.co.kr/rss/economy.xml",
    "https://www.yna.co.kr/rss/industry.xml",
    "https://www.newsis.com/RSS/economy.xml",
    "https://www.newsis.com/RSS/bank.xml",
    "https://www.newsis.com/RSS/sokbo.xml",
]

KEYWORDS = ["금융권 해킹", "은행 해킹", "증권사 해킹", "카드사 해킹", "저축은행 해킹", "보험사 해킹",
            "개인정보 유출 금융", "고객정보 유출", "랜섬웨어 금융", "사이버 침해사고 금융", "금융보안",
            "전산망 침입", "금융회사 보안 취약점", "해킹 피해 보상", "개인정보 유출 과징금", "금융회사 해킹 검사"]
SITES = ["yna.co.kr", "newsis.com", "news1.kr", "joongang.co.kr"]


def parse_date(s: str | None) -> str | None:
    if not s:
        return None
    try:
        d = email.utils.parsedate_to_datetime(s)
        if d.tzinfo is None:
            d = d.replace(tzinfo=KST)
        return d.astimezone(KST).isoformat(timespec="minutes")
    except (TypeError, ValueError):
        return None


def rss_items(url: str):
    root = ET.fromstring(fetch(url))
    for it in root.iter("item"):
        src = it.find("source")
        yield {
            "title": (it.findtext("title") or "").strip(),
            "link": (it.findtext("link") or "").strip(),
            "published": parse_date(it.findtext("pubDate")),
            "source_name": (src.text or "").strip() if src is not None else "",
            "source_url": src.get("url", "") if src is not None else "",
        }


def gnews_url(query: str) -> str:
    return "https://news.google.com/rss/search?" + urllib.parse.urlencode({"q": query, "hl": "ko", "gl": "KR", "ceid": "KR:ko"})


def make_article(title, url, published, outlet, feed, gnews=None):
    clean = re.sub(r"\s+-\s+[^-]{2,12}$", "", title).strip() if gnews else title.strip()
    comps = find_companies(clean)
    return {
        "id": sha(outlet + "|" + norm_title(clean)),
        "title": clean,
        "outlet": outlet,
        "url": url,
        "url_kind": "google_redirect" if gnews else "original",
        "published": published,
        "companies": comps,
        "type": classify_news(clean, comps),
        "figures": extract_figures(clean),
        "feed": feed,
    }


def collect_publishers(log):
    out = []
    for f in PUBLISHER_FEEDS:
        try:
            for it in rss_items(f):
                o = outlet_of(it["link"])
                if o and is_relevant(it["title"]):
                    out.append(make_article(it["title"], it["link"], it["published"], o[0], "publisher_rss"))
        except Exception as e:  # 하나가 실패해도 나머지는 계속
            log.append({"level": "error", "where": f, "msg": repr(e)[:200]})
    return out


def collect_google(queries, log, pause=1.0):
    out = []
    for q in queries:
        try:
            for it in rss_items(gnews_url(q)):
                o = outlet_of(it["source_url"]) or outlet_of(it["source_name"])
                if not o:
                    continue
                title = re.sub(r"\s+-\s+[^-]{2,12}$", "", it["title"]).strip()
                if is_relevant(title):
                    out.append(make_article(it["title"], it["link"], it["published"], o[0], "google_news", gnews=True))
        except Exception as e:
            log.append({"level": "error", "where": "google:" + q, "msg": repr(e)[:200]})
        time.sleep(pause)
    return out


def collect_naver(log):
    """네이버 검색 API(선택). NAVER_CLIENT_ID/SECRET 시크릿이 있을 때만 — 원문 링크(originallink)를 준다."""
    cid, sec = os.environ.get("NAVER_CLIENT_ID"), os.environ.get("NAVER_CLIENT_SECRET")
    if not cid or not sec:
        return []
    import html
    import urllib.request
    out = []
    for kw in KEYWORDS:
        url = "https://openapi.naver.com/v1/search/news.json?" + urllib.parse.urlencode({"query": kw, "display": 50, "sort": "date"})
        req = urllib.request.Request(url, headers={"X-Naver-Client-Id": cid, "X-Naver-Client-Secret": sec})
        try:
            with urllib.request.urlopen(req, timeout=20) as r:
                items = json.load(r).get("items", [])
        except Exception as e:
            log.append({"level": "error", "where": "naver:" + kw, "msg": repr(e)[:200]})
            continue
        for it in items:
            link = it.get("originallink") or it.get("link", "")
            o = outlet_of(link)
            title = re.sub(r"<[^>]+>", "", html.unescape(it.get("title", "")))
            if o and is_relevant(title):
                out.append(make_article(title, link, parse_date(it.get("pubDate")), o[0], "naver_api"))
    return out


def merge(existing: list[dict], new: list[dict]) -> tuple[list[dict], int]:
    by_id = {a["id"]: a for a in existing}
    added = 0
    for a in new:
        old = by_id.get(a["id"])
        if old is None:
            by_id[a["id"]] = a
            added += 1
        elif old.get("url_kind") == "google_redirect" and a.get("url_kind") == "original":
            # 원문 링크가 확보되면 교체(사고 연결 등 수작업 필드는 유지)
            old.update({k: a[k] for k in ("url", "url_kind", "published") if a.get(k)})
    arts = sorted(by_id.values(), key=lambda x: x.get("published") or "", reverse=True)
    return arts, added


def backfill_queries(start=dt.date(2025, 1, 1)):
    qs, d = [], start
    today = now_kst().date()
    while d < today:
        e = min(d + dt.timedelta(days=45), today + dt.timedelta(days=1))
        for site in SITES:
            for kw in ["해킹", "개인정보 유출", "랜섬웨어", "침해사고"]:
                qs.append(f"{kw} 금융 site:{site} after:{d} before:{e}")
        d = e
    return qs


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--backfill", action="store_true")
    ap.add_argument("--extra", nargs="*", default=[], help="추가 검색어(기업명+키워드 등)")
    args = ap.parse_args(argv)
    log: list[dict] = []
    started = now_kst().isoformat(timespec="seconds")

    found = collect_publishers(log)
    if args.backfill:
        queries = backfill_queries()
    else:
        queries = [f"{kw} site:{s} when:3d" for s in SITES for kw in ["해킹", "개인정보 유출", "랜섬웨어 OR 침해사고", "금융보안"]]
        # 기존 사고 후속 기사: 회사명 + 해킹/유출
        incidents = read_json(DATA / "incidents.json", {"incidents": []})["incidents"]
        names = sorted({i["company"] for i in incidents if i.get("status") != "종결"})
        queries += [f"{n} 해킹 OR 유출 when:7d" for n in names]
    queries += args.extra
    found += collect_google(queries, log, pause=0.6 if args.backfill else 1.0)
    found += collect_naver(log)

    path = DATA / "news.json"
    db = read_json(path, {"articles": []})
    arts, added = merge(db["articles"], found)
    db["articles"] = arts
    db["updated"] = now_kst().isoformat(timespec="seconds")
    write_json(path, db)

    runs = read_json(DATA / "runlog.json", {"runs": []})
    runs["runs"].insert(0, {"started": started, "finished": now_kst().isoformat(timespec="seconds"),
                            "mode": "backfill" if args.backfill else "regular", "queries": len(queries),
                            "fetched": len(found), "added": added, "errors": log[:30]})
    runs["runs"] = runs["runs"][:200]
    write_json(DATA / "runlog.json", runs)
    print(f"수집 {len(found)}건 · 신규 {added}건 · 오류 {len(log)}건 · 누적 {len(arts)}건")
    return 0


if __name__ == "__main__":
    sys.exit(main())
