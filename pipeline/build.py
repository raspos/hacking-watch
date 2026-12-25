"""사고 DB + 뉴스 → 공개용 정적 데이터(site/data), 내려받기(CSV·JSON), RSS, sitemap.

모든 집계는 여기서 코드로 계산한다. 원칙:
- 유출 인원(명)과 유출 정보 건수(건)는 따로 센다. 합치지 않는다.
- 값이 없는 항목(null)은 0으로 보지 않는다 → 합계·순위에서 빠진다.
- 기사 건수가 아니라 사고 ID 수로 센다.
"""
from __future__ import annotations

import csv
import datetime as dt
import html
import io
import os
import shutil
import sys
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(__file__))
from common import ATTACK_TYPES, BREACH_POINTS, DATA, SECTORS, SITE, now_kst, read_json, write_json  # noqa: E402

BASE = "https://hacking.databrew.co.kr/"
PUBLIC_STATUSES = {"공식 확인", "복수 출처 확인", "단일 출처 보도", "확인 중"}


def d(s):
    return dt.date.fromisoformat(s[:10]) if s else None


def days(a, b):
    if not a or not b:
        return None
    return (d(b) - d(a)).days


def cur(inc, key):
    v = inc["damage"].get(key) or {}
    return v.get("current")


def first(inc, key):
    h = (inc["damage"].get(key) or {}).get("history") or []
    return h[0]["value"] if h else None


def disclosed(inc):
    d = inc["dates"]
    return d.get("disclosed") or d.get("reported") or d.get("detected") or d.get("occurred")


def date_basis(inc):
    """화면 날짜가 실제 공개일인지, 공개일이 없어 다른 날짜로 대신했는지."""
    d = inc["dates"]
    for k in ("disclosed", "reported", "detected", "occurred"):
        if d.get(k):
            return k
    return None


def public_incident(inc):
    out = {k: inc.get(k) for k in ("id", "company", "sector", "group", "title", "summary", "dates", "damage", "data_types",
                                   "attack_type", "attack_path", "attacker", "response", "authority", "status",
                                   "verification", "sources", "last_checked", "related", "notes", "breach_point", "no_leak")}
    out["delay_detect"] = days(inc["dates"].get("occurred"), inc["dates"].get("detected"))
    out["delay_report"] = days(inc["dates"].get("detected"), inc["dates"].get("reported"))
    out["delay_disclose"] = days(inc["dates"].get("detected"), inc["dates"].get("disclosed"))
    out["disclosed_on"] = disclosed(inc)
    out["date_basis"] = date_basis(inc)
    return out


def kpis(incs, tallies, today):
    year = str(today.year)
    this_year = [i for i in incs if (disclosed(i) or "").startswith(year)]
    # 합계 지표는 공식 확인·복수 출처 확인 사고만 더한다(단일 보도·확인 중 수치는 제외)
    solid = [i for i in this_year if i["verification"] in ("공식 확인", "복수 출처 확인")]
    ppl = [cur(i, "people") for i in solid if cur(i, "people") is not None]
    money = [cur(i, "money_krw") for i in solid if cur(i, "money_krw") is not None]
    last = max((disclosed(i) for i in incs if disclosed(i)), default=None)
    recent = [i for i in incs if disclosed(i) and 0 <= (today - d(disclosed(i))).days < 30]  # 오늘 포함 30일
    open_ = [i for i in incs if i["status"] in ("조사 중", "피해 확인")]
    full = [x for x in tallies if not x.get("scope")]  # 업권 일부만 센 집계는 대표 지표에서 제외
    t = sorted(full, key=lambda x: x["published"])[-1] if full else None
    return {
        "year": today.year,
        "incidents_year": len(this_year),
        "companies_year": len({i["company"] for i in this_year}),
        "people_year": sum(ppl), "people_known_n": len(ppl),
        "money_year": sum(money), "money_known_n": len(money),
        "recent30": len(recent),
        "open": len(open_),
        "last_disclosed": last,
        "days_since_last": (today - d(last)).days if last else None,
        "official": t,
    }


def monthly(incs):
    by = defaultdict(lambda: {"incidents": 0, "people": 0, "records": 0})
    for i in incs:
        m = (disclosed(i) or "")[:7]
        if not m:
            continue
        by[m]["incidents"] += 1
        if i["verification"] in ("공식 확인", "복수 출처 확인"):  # 연간 합계와 같은 기준
            by[m]["people"] += cur(i, "people") or 0
        by[m]["records"] += cur(i, "records") or 0
    if not by:
        return []
    start, end = min(by), max(max(by), now_kst().strftime("%Y-%m"))
    out, y, mo = [], int(start[:4]), int(start[5:])
    while f"{y:04d}-{mo:02d}" <= end:
        k = f"{y:04d}-{mo:02d}"
        out.append({"month": k, **by.get(k, {"incidents": 0, "people": 0, "records": 0})})
        mo += 1
        if mo > 12:
            y, mo = y + 1, 1
    return out


def rankings(incs):
    def top(key, n=15):
        rows = [i for i in incs if cur(i, key) is not None and cur(i, key) > 0]
        rows.sort(key=lambda i: -cur(i, key))
        return [{"id": i["id"], "company": i["company"], "sector": i["sector"], "value": cur(i, key),
                 "weak": i["verification"] not in ("공식 확인", "복수 출처 확인")} for i in rows[:n]]
    cnt = Counter(i["company"] for i in incs)
    return {
        "people": top("people"), "records": top("records"), "money": top("money_krw"), "downtime": top("downtime_hours"),
        "company_count": [{"company": c, "sector": next(i["sector"] for i in incs if i["company"] == c), "value": v}
                          for c, v in cnt.most_common(15) if v >= 1],
    }


def breach_mix(incs):
    """뚫린 곳(공개된 침해 지점)별 사고 수. '공개 안 됨'은 따로 센다."""
    total = Counter(i.get("breach_point") or "공개 안 됨" for i in incs)
    by_sector = defaultdict(Counter)
    for i in incs:
        by_sector[i["sector"]][i.get("breach_point") or "공개 안 됨"] += 1
    return {"points": BREACH_POINTS, "total": [{"point": t, "n": total.get(t, 0)} for t in BREACH_POINTS],
            "by_sector": {s: dict(c) for s, c in by_sector.items()}}


def attack_mix(incs):
    total = Counter(i.get("attack_type") or "미확인" for i in incs)
    by_sector = defaultdict(Counter)
    by_month = defaultdict(Counter)
    for i in incs:
        a = i.get("attack_type") or "미확인"
        by_sector[i["sector"]][a] += 1
        by_month[(disclosed(i) or "")[:7]][a] += 1
    return {"types": ATTACK_TYPES, "total": [{"type": t, "n": total.get(t, 0)} for t in ATTACK_TYPES],
            "by_sector": {s: dict(c) for s, c in by_sector.items()}, "by_month": {m: dict(c) for m, c in sorted(by_month.items()) if m}}


def delays(incs):
    det, dis = [], []
    for i in incs:
        a = days(i["dates"].get("occurred"), i["dates"].get("detected"))
        if a is not None and a >= 0:
            det.append({"id": i["id"], "company": i["company"], "occurred": i["dates"]["occurred"], "detected": i["dates"]["detected"], "days": a})
        r = days(i["dates"].get("detected"), i["dates"].get("reported"))
        p = days(i["dates"].get("detected"), i["dates"].get("disclosed"))
        if r is not None or p is not None:
            dis.append({"id": i["id"], "company": i["company"], "detected": i["dates"].get("detected"),
                        "reported": i["dates"].get("reported"), "disclosed": i["dates"].get("disclosed"),
                        "to_report": r, "to_disclose": p, "legal_note": i.get("legal_note")})
    det.sort(key=lambda x: -x["days"])
    dis.sort(key=lambda x: -(x["to_disclose"] if x["to_disclose"] is not None else x["to_report"] or 0))
    return {"detect": det, "disclose": dis}


def changes(incs):
    out = []
    for i in incs:
        for key, unit in (("people", "명"), ("records", "건"), ("money_krw", "원")):
            h = (i["damage"].get(key) or {}).get("history") or []
            if len(h) >= 2:
                f, c = h[0]["value"], h[-1]["value"]
                out.append({"id": i["id"], "company": i["company"], "unit": unit, "first": f, "first_date": h[0]["date"],
                            "current": c, "diff": c - f, "ratio": round(c / f, 2) if f else None,
                            "history": h})
    out.sort(key=lambda x: -(x["ratio"] or 0))
    return out


def news_view(news, incs, limit=300):
    inc_name = {i["id"]: i["company"] for i in incs}
    arts = {a["id"]: a for a in news.get("articles", [])}
    out = []
    for c in news.get("clusters", [])[:limit]:
        members = [arts[m] for m in c["members"] if m in arts]
        if not members:
            continue
        members.sort(key=lambda a: (a["outlet"] not in ("연합뉴스", "뉴시스", "뉴스1"), a["published"]))
        head = members[0]
        dups = [a for a in news["articles"] if a.get("dup_of") in c["members"]]
        out.append({
            "id": c["id"], "type": c["type"], "incident_id": c.get("incident_id"),
            "incident_company": inc_name.get(c.get("incident_id")),
            "title": head["title"], "outlet": head["outlet"], "url": head["url"], "published": head["published"],
            "companies": sorted({x for a in members for x in a.get("companies", [])}),
            "more": [{"title": a["title"], "outlet": a["outlet"], "url": a["url"], "published": a["published"]} for a in members[1:6]],
            "dup_outlets": sorted({a["outlet"] for a in dups}),
            "n": len(members),
        })
    out.sort(key=lambda x: x["published"], reverse=True)
    return out


CSV_FIELDS = ["id", "company", "sector", "group", "title", "occurred", "intrusion_est", "detected", "reported", "disclosed",
              "people_first", "people_current", "records_current", "money_krw_current", "downtime_hours", "data_types",
              "breach_point", "no_leak", "attack_type", "attack_path", "attacker", "status", "verification", "last_checked", "sources"]


def to_csv(incs):
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(CSV_FIELDS)
    for i in incs:
        dts = i["dates"]
        w.writerow([i["id"], i["company"], i["sector"], i.get("group") or "", i["title"], dts.get("occurred") or "",
                    dts.get("intrusion_est") or "", dts.get("detected") or "", dts.get("reported") or "", dts.get("disclosed") or "",
                    first(i, "people") if first(i, "people") is not None else "", cur(i, "people") if cur(i, "people") is not None else "",
                    cur(i, "records") if cur(i, "records") is not None else "", cur(i, "money_krw") if cur(i, "money_krw") is not None else "",
                    cur(i, "downtime_hours") if cur(i, "downtime_hours") is not None else "",
                    "|".join(i.get("data_types") or []), i.get("breach_point") or "공개 안 됨", "Y" if i.get("no_leak") else "",
                    i.get("attack_type") or "미확인", i.get("attack_path") or "",
                    i.get("attacker") or "", i["status"], i["verification"], i.get("last_checked") or "",
                    " ".join(s["url"] for s in i.get("sources", []))])
    return "﻿" + buf.getvalue()


def rss(incs, news_items):
    items = []
    for i in sorted(incs, key=lambda x: disclosed(x) or "", reverse=True)[:30]:
        dd = d(disclosed(i))
        pub = dt.datetime(dd.year, dd.month, dd.day, 9, tzinfo=dt.timezone(dt.timedelta(hours=9))).strftime("%a, %d %b %Y %H:%M:%S +0900")
        items.append(f"<item><title>{html.escape(i['company'] + ' — ' + i['title'])}</title><link>{BASE}#/incident/{i['id']}</link>"
                     f"<guid isPermaLink=\"false\">{i['id']}</guid><pubDate>{pub}</pubDate>"
                     f"<description>{html.escape(i.get('summary') or '')}</description></item>")
    now = now_kst().strftime("%a, %d %b %Y %H:%M:%S +0900")
    return ("<?xml version=\"1.0\" encoding=\"UTF-8\"?>\n<rss version=\"2.0\"><channel><title>Hacking워치 — 사고 업데이트</title>"
            f"<link>{BASE}</link><description>대한민국 금융권 해킹·정보유출 사고 현황판 (databrew)</description><language>ko</language>"
            f"<lastBuildDate>{now}</lastBuildDate>" + "".join(items) + "</channel></rss>\n")


def sitemap(today):
    return ("<?xml version=\"1.0\" encoding=\"UTF-8\"?>\n<urlset xmlns=\"http://www.sitemaps.org/schemas/sitemap/0.9\">"
            f"<url><loc>{BASE}</loc><lastmod>{today}</lastmod><changefreq>hourly</changefreq></url>"
            f"<url><loc>{BASE}bank-federation.html</loc></url>"
            f"<url><loc>{BASE}rss.xml</loc><lastmod>{today}</lastmod></url></urlset>\n")


def validate(db):
    errs = []
    ids = set()
    for i in db["incidents"]:
        if i["id"] in ids:
            errs.append(f"{i['id']}: 중복 ID")
        ids.add(i["id"])
        if i["verification"] not in PUBLIC_STATUSES:
            errs.append(f"{i['id']}: 검증 상태 값 오류 {i['verification']}")
        if i["sector"] not in SECTORS:
            errs.append(f"{i['id']}: 업권 값 오류 {i['sector']}")
        if not i.get("sources"):
            errs.append(f"{i['id']}: 출처 없음(공개 사고는 출처 1개 이상 필수)")
        for key, v in i["damage"].items():
            if v and v.get("history") and v["history"][-1]["value"] != v.get("current"):
                errs.append(f"{i['id']}: {key} current 와 이력 마지막 값 불일치")
        if i.get("attack_type") and i["attack_type"] not in ATTACK_TYPES:
            errs.append(f"{i['id']}: 공격 유형 값 오류 {i['attack_type']}")
        if i.get("breach_point") and i["breach_point"] not in BREACH_POINTS:
            errs.append(f"{i['id']}: 뚫린 곳 값 오류 {i['breach_point']}")
    return errs


def lights(incs, supply, wl):
    """주요 금융회사별 불: red(유출·피해 확인) / yellow(침해·장애만, 또는 위탁업체 사고 영향) / blue(공개된 사고 없음)."""
    own = {}
    for i in incs:
        own.setdefault(i["company"], []).append(i)
    via = {}
    for v in supply:
        for o in v.get("others", []):
            via.setdefault(o, v["vendor"])
    out = []
    for sec in wl.get("sectors", []):
        rows = []
        for f in sec["firms"]:
            its = sorted(own.get(f, []), key=lambda i: disclosed(i) or "", reverse=True)
            leak = [i for i in its if not i.get("no_leak") and (i.get("data_types") or any(cur(i, k) for k in ("people", "records", "money_krw")))]
            if leak:
                st, note = "red", "유출·피해 확인"
            elif its:
                st, note = "yellow", "침해·장애(유출 미확인)"
            elif f in via:
                st, note = "yellow", via[f] + " 위탁 사고 영향"
            else:
                st, note = "blue", "공개된 사고 없음"
            rows.append({"name": f, "light": st, "note": note,
                         "incidents": [{"id": i["id"], "date": disclosed(i), "title": i["title"]} for i in its]})
        out.append({"sector": sec["sector"], "firms": rows})
    return out


def main():
    db = read_json(DATA / "incidents.json")
    errs = validate(db)
    if errs:
        print("검증 실패:\n" + "\n".join(errs))
        return 1
    news = read_json(DATA / "news.json", {"articles": [], "clusters": []})
    today = now_kst().date()
    incs = [i for i in db["incidents"] if not i.get("hidden")]
    by_id = {i["id"]: i for i in incs}
    out = {
        "generated": now_kst().isoformat(timespec="minutes"),
        "kpi": kpis(incs, db.get("official_tallies", []), today),
        "tallies": db.get("official_tallies", []),
        "unnamed": db.get("unnamed", []),
        "lights": lights(incs, db.get("supply_chain", []), read_json(DATA / "watchlist.json", {"sectors": []})),
        "supply_chain": [dict(v, linked=[{"id": x, "company": by_id[x]["company"], "sector": by_id[x]["sector"],
                                          "people": cur(by_id[x], "people"), "records": cur(by_id[x], "records")}
                                         for x in v["incidents"] if x in by_id]) for v in db.get("supply_chain", [])],
        "incidents": [public_incident(i) for i in sorted(incs, key=lambda x: disclosed(x) or "", reverse=True)],
        "monthly": monthly(incs),
        "sectors": [{"sector": s, "n": sum(1 for i in incs if i["sector"] == s)} for s in SECTORS if any(i["sector"] == s for i in incs)],
        "rankings": rankings(incs),
        "attack": attack_mix(incs),
        "breach": breach_mix(incs),
        "delays": delays(incs),
        "changes": changes(incs),
        "investment": db.get("investment"),
        "news_types": sorted({c["type"] for c in news.get("clusters", [])}),
    }
    (SITE / "data").mkdir(parents=True, exist_ok=True)
    write_json(SITE / "data" / "dashboard.json", out, compact=True)
    write_json(SITE / "data" / "news.json", {"generated": out["generated"], "items": news_view(news, incs)}, compact=True)
    (SITE / "downloads").mkdir(parents=True, exist_ok=True)
    (SITE / "downloads" / "incidents.csv").write_text(to_csv(incs), encoding="utf-8")
    write_json(SITE / "downloads" / "incidents.json", {"generated": out["generated"], "incidents": incs, "official_tallies": db.get("official_tallies", [])})
    (SITE / "rss.xml").write_text(rss(incs, []), encoding="utf-8")
    (SITE / "sitemap.xml").write_text(sitemap(today), encoding="utf-8")
    print(f"사고 {len(incs)}건 · 기업 {len({i['company'] for i in incs})}곳 · 뉴스 클러스터 {len(news.get('clusters', []))}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
