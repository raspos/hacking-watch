"""수집 기사 → 사고 연결, 뉴스 클러스터, 통신사 전재 중복 표시, DB 갱신 후보 등록.

규칙 기반(코드)으로만 처리한다. 사고 DB(incidents.json)는 여기서 고치지 않는다.
새 사고·피해 규모 변화로 보이는 기사는 data/candidates.json 에 '검토 대기'로만 올린다.
"""
from __future__ import annotations

import datetime as dt
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
from common import DATA, OUTLETS, classify_news, extract_figures, find_companies, now_kst, read_json, sha, similar, write_json  # noqa: E402

PRIORITY = {v[0]: v[1] for v in OUTLETS.values()}


def _date(s):
    return dt.date.fromisoformat(s[:10]) if s else None


def population_flow(title):
    """지역 인구의 순유출은 금융회사 정보 유출 피해가 아니다."""
    return ("인구" in title and "유출" in title
            and any(w in title for w in ("수도권", "지방", "지역", "순유출"))
            and not any(w in title for w in ("정보", "해킹", "침해", "탈취", "랜섬웨어")))


def incident_for(article, incidents):
    """기사에 나온 회사의 사고 중, 기사 날짜 이전(공개 3일 전부터)에 공개된 가장 최근 사고."""
    if population_flow(article.get("title", "")):
        return None
    d = _date(article.get("published"))
    best = None
    for inc in incidents:
        names = {inc["company"], *inc.get("aliases", [])}
        if not names & set(article.get("companies", [])):
            continue
        disc = _date(inc["dates"].get("disclosed") or inc["dates"].get("reported") or inc["dates"].get("occurred"))
        if d and disc and d < disc - dt.timedelta(days=3):
            continue
        bd = _date(best["dates"].get("disclosed") or best["dates"].get("reported") or best["dates"].get("occurred")) if best else None
        if best is None or (disc and (bd is None or bd < disc)):
            best = inc
    return best


def cluster(articles):
    """사고 ID가 있으면 그 사고로, 없으면 이틀 안의 비슷한 제목끼리 묶는다."""
    clusters = []
    by_inc = {}
    for a in sorted(articles, key=lambda x: x.get("published") or ""):
        if a.get("incident_id"):
            key = a["incident_id"] + "|" + a["type"]
            c = by_inc.get(key)
            if c is None or (_date(a["published"]) - _date(c["last"])).days > 3:
                c = {"id": "C" + sha(key + a["published"][:10], 8), "incident_id": a["incident_id"], "type": a["type"],
                     "members": [], "first": a["published"], "last": a["published"]}
                clusters.append(c)
                by_inc[key] = c
        else:
            c = None
            for cand in reversed(clusters[-60:]):
                if cand.get("incident_id"):
                    continue
                if abs((_date(a["published"]) - _date(cand["last"])).days) <= 2 and similar(a["title"], cand["head_title"]) >= 0.5:
                    c = cand
                    break
            if c is None:
                c = {"id": "C" + sha(a["id"], 8), "incident_id": None, "type": a["type"], "members": [],
                     "first": a["published"], "last": a["published"], "head_title": a["title"]}
                clusters.append(c)
        c["members"].append(a["id"])
        c["last"] = max(c["last"], a["published"])
        a["cluster_id"] = c["id"]
    return clusters


def mark_wire_dups(articles):
    """같은 날 거의 같은 제목(다른 언론사의 전재) → 우선순위 높은 기사만 노출."""
    by_day = {}
    for a in articles:
        by_day.setdefault((a.get("published") or "")[:10], []).append(a)
    for day in by_day.values():
        day.sort(key=lambda x: (PRIORITY.get(x["outlet"], 9), x.get("published") or ""))
        kept = []
        for a in day:
            a.pop("dup_of", None)
            for k in kept:
                if k["outlet"] != a["outlet"] and similar(a["title"], k["title"]) >= 0.8:
                    a["dup_of"] = k["id"]
                    break
            else:
                kept.append(a)


def make_candidates(articles, incidents, store):
    decided = {c["key"] for c in store["items"] if c["status"] != "pending"}
    pending = {c["key"]: c for c in store["items"] if c["status"] == "pending"}
    inc_by_id = {i["id"]: i for i in incidents}
    cutoff = (now_kst() - dt.timedelta(days=60)).date().isoformat()
    for a in articles:
        if (a.get("published") or "") < cutoff or a.get("dup_of") or population_flow(a.get("title", "")):
            continue
        cand = None
        if not a.get("incident_id") and a.get("companies") and a["type"] in ("신규 해킹 사고", "피해 규모 확인", "추가 피해 발생", "금융당국 조사"):
            wk = _date(a["published"]).isocalendar()
            cand = {"key": f"new|{a['companies'][0]}|{wk[0]}-{wk[1]}", "kind": "신규 사고 후보", "company": a["companies"][0]}
        elif a.get("incident_id"):
            inc = inc_by_id[a["incident_id"]]
            cur = (inc["damage"].get("people") or {}).get("current")
            # 기관별 수치가 섞인 제목을 단일 기관의 피해로 제안하지 않는다.
            title = a.get("title", "")
            figures = [f for f in a.get("figures", []) if f["unit"] == "명"]
            if len(figures) > 1 and ("각각" in title or len(a.get("companies", [])) > 1):
                continue
            for f in figures:
                if cur and f["value"] > cur * 1.05 and f["value"] >= 100:
                    cand = {"key": f"chg|{inc['id']}|{f['value']}", "kind": "피해 규모 변경 후보", "company": inc["company"],
                            "incident_id": inc["id"], "current": cur, "reported": f["value"]}
                    break
        if not cand or cand["key"] in decided:
            continue
        c = pending.get(cand["key"])
        if c is None:
            c = {**cand, "status": "pending", "created": now_kst().isoformat(timespec="minutes"), "articles": []}
            store["items"].insert(0, c)
            pending[cand["key"]] = c
        if a["id"] not in [x["id"] for x in c["articles"]]:
            c["articles"].append({"id": a["id"], "title": a["title"], "outlet": a["outlet"], "url": a["url"], "published": a["published"]})
    store["items"] = store["items"][:500]
    return store


def main():
    incidents = read_json(DATA / "incidents.json", {"incidents": []})["incidents"]
    news = read_json(DATA / "news.json", {"articles": []})
    arts = [a for a in news["articles"] if a.get("published")]
    for a in arts:
        # 사전·규칙이 바뀌어도 반영되도록 매번 제목에서 다시 계산(관리자가 고친 값은 유지)
        if not a.get("manual_type"):
            a["companies"] = find_companies(a["title"])
            a["type"] = classify_news(a["title"], a["companies"])
        a["figures"] = extract_figures(a["title"])
        if a.get("manual_incident") is not None:  # 관리자가 직접 지정(빈 문자열 = 연결 해제)
            a["incident_id"] = a["manual_incident"] or None
            continue
        inc = incident_for(a, incidents)
        a["incident_id"] = inc["id"] if inc else None
    mark_wire_dups(arts)
    clusters = cluster([a for a in arts if not a.get("dup_of")])
    for a in arts:
        if a.get("dup_of"):
            src = next((x for x in arts if x["id"] == a["dup_of"]), None)
            a["cluster_id"] = src.get("cluster_id") if src else None
    news["articles"] = sorted(arts, key=lambda x: x["published"], reverse=True)
    news["clusters"] = sorted(clusters, key=lambda c: c["last"], reverse=True)
    write_json(DATA / "news.json", news)
    store = make_candidates(arts, incidents, read_json(DATA / "candidates.json", {"items": []}))
    write_json(DATA / "candidates.json", store)
    linked = sum(1 for a in arts if a.get("incident_id"))
    print(f"기사 {len(arts)} · 사고 연결 {linked} · 클러스터 {len(clusters)} · 검토 대기 {sum(c['status']=='pending' for c in store['items'])}")


if __name__ == "__main__":
    main()
