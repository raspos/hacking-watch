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
import urllib.error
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


def cooldown_end(now, retries, header):
    """Retry-After may be delta-seconds or an HTTP date. Never shorten it."""
    minimum = now + dt.timedelta(hours=6 * 2 ** min(retries, 2))
    if not header:
        return minimum
    try:
        requested = (now + dt.timedelta(seconds=int(header)) if header.strip().isdigit()
                     else email.utils.parsedate_to_datetime(header))
        return max(minimum, requested)
    except OverflowError:
        return dt.datetime.max.replace(tzinfo=KST)
    except (TypeError, ValueError):
        return minimum


class SourceBatch:
    """Each host stops independently. Holds survive the next Actions checkout via runlog."""
    def __init__(self, holds):
        self.holds = dict(holds)
        self.errors = []
        self.attempts = {}
        self.successes = 0

    def run(self, host, tasks, read, pause=0):
        out = []
        hold = self.holds.get(host, {})
        self.attempts[host] = 0
        if hold and now_kst() < dt.datetime.fromisoformat(hold['until']):
            self.errors.append({"level": "error", "where": host,
                                "msg": f"수집 보류 · {hold['reason']} · {hold['until']} 이후 재개"})
            return out
        failures = 0
        for where, item in tasks:
            if pause and self.attempts[host]:
                time.sleep(pause)
            self.attempts[host] += 1
            try:
                out.extend(read(item))
                self.successes += 1
                failures = 0
            except Exception as error:
                code = error.code if isinstance(error, urllib.error.HTTPError) else None
                retry = (error.headers or {}).get("Retry-After") if code else None
                if code:
                    error.close()
                # The run log is public. Do not copy arbitrary response bodies or request details.
                msg = f"HTTPError {code}" if code else type(error).__name__
                self.errors.append({"level": "error", "where": where, "msg": msg})
                failures += 1
                if code in (401, 403, 429) or retry or failures >= 2:
                    previous = hold.get("streak", 0)
                    until = cooldown_end(now_kst(), previous, retry)
                    self.holds[host] = {"until": until.isoformat(), "streak": previous + 1,
                                        "reason": f"HTTP {code}" if code else type(error).__name__}
                    break
        else:
            if self.attempts[host]:
                self.holds.pop(host, None)
        return out


def collect_publishers(batch):
    def articles(url):
        for it in rss_items(url):
            o = outlet_of(it["link"])
            if o and is_relevant(it["title"]):
                yield make_article(it["title"], it["link"], it["published"], o[0], "publisher_rss")

    hosts = {}
    for url in PUBLISHER_FEEDS:
        hosts.setdefault(urllib.parse.urlsplit(url).hostname, []).append((url, url))
    return [a for host, feeds in hosts.items() for a in batch.run(host, feeds, articles)]


def regular_queries(incidents, cursor):
    # One 3-day site query, then three 7-day company queries. The cursor
    # advances by attempts, so a limit midway does not skip the untried tail.
    core = [f"{kw} site:{s} when:3d" for s in SITES
            for kw in ["해킹", "개인정보 유출", "랜섬웨어 OR 침해사고", "금융보안"]]
    names = sorted({i["company"] for i in incidents if i.get("status") != "종결"})
    if not names:
        return core
    queries = []
    for pos in range(cursor, cursor + 36):
        group, slot = divmod(pos, 4)
        if slot == 0:
            queries.append(core[group % len(core)])
        else:
            name = names[(group * 3 + slot - 1) % len(names)]
            queries.append(f"{name} 해킹 OR 유출 when:7d")
    return list(dict.fromkeys(queries))


def collect_google(queries, batch):
    def articles(q):
        for it in rss_items(gnews_url(q)):
            o = outlet_of(it["source_url"]) or outlet_of(it["source_name"])
            if not o:
                continue
            title = re.sub(r"\\s+-\\s+[^-]{2,12}$", "", it["title"]).strip()
            if is_relevant(title):
                yield make_article(it["title"], it["link"], it["published"], o[0], "google_news", gnews=True)

    return batch.run("news.google.com", [("google:" + q, q) for q in queries], articles, pause=2)


def collect_naver(batch):
    """네이버 검색 API(선택). 인증이 설정된 경우에만 원문 링크를 보강한다."""
    cid, sec = os.environ.get("NAVER_CLIENT_ID"), os.environ.get("NAVER_CLIENT_SECRET")
    if not cid or not sec:
        return []
    import html
    import urllib.request

    def articles(kw):
        url = "https://openapi.naver.com/v1/search/news.json?" + urllib.parse.urlencode({"query": kw, "display": 50, "sort": "date"})
        req = urllib.request.Request(url, headers={"X-Naver-Client-Id": cid, "X-Naver-Client-Secret": sec})
        with urllib.request.urlopen(req, timeout=20) as r:
            items = json.load(r).get("items", [])
        for it in items:
            link = it.get("originallink") or it.get("link", "")
            o = outlet_of(link)
            title = re.sub(r"<[^>]+>", "", html.unescape(it.get("title", "")))
            if o and is_relevant(title):
                yield make_article(title, link, parse_date(it.get("pubDate")), o[0], "naver_api")

    return batch.run("openapi.naver.com", [("naver:" + k, k) for k in KEYWORDS], articles, pause=1)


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
    runs = read_json(DATA / "runlog.json", {"runs": []})
    previous = runs["runs"][0] if runs["runs"] else {}
    cursor = previous.get("google_cursor", 0)
    batch = SourceBatch(previous.get("holds", {}))
    started = now_kst().isoformat(timespec="seconds")
    found = collect_publishers(batch)
    if args.backfill:
        queries = backfill_queries()
    else:
        incidents = read_json(DATA / "incidents.json", {"incidents": []})["incidents"]
        queries = regular_queries(incidents, cursor)
    planned = list(dict.fromkeys(queries + args.extra))
    found += collect_google(planned, batch)
    if not args.backfill:
        cursor += min(len(queries), batch.attempts["news.google.com"])
    found += collect_naver(batch)
    log = batch.errors

    path = DATA / "news.json"
    db = read_json(path, {"articles": []})
    arts, added = merge(db["articles"], found)
    db["articles"] = arts
    if batch.successes:
        db["updated"] = now_kst().isoformat(timespec="seconds")
        write_json(path, db)

    runs["runs"].insert(0, {"started": started, "finished": now_kst().isoformat(timespec="seconds"),
                            "mode": "backfill" if args.backfill else "regular", "queries": len(planned),
                            "google_cursor": cursor, "attempts": batch.attempts, "holds": batch.holds,
                            "fetched": len(found), "added": added, "errors": log[:30]})
    runs["runs"] = runs["runs"][:200]
    write_json(DATA / "runlog.json", runs)
    print(f"수집 {len(found)}건 · 신규 {added}건 · 오류 {len(log)}건 · 누적 {len(arts)}건")
    return 0


if __name__ == "__main__":
    sys.exit(main())
