import json
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "pipeline"))

import build  # noqa: E402
from common import classify_news, extract_figures, find_companies, is_relevant, similar  # noqa: E402
from link import incident_for, mark_wire_dups  # noqa: E402

DB = json.loads((ROOT / "data" / "incidents.json").read_text(encoding="utf-8"))


class Companies(unittest.TestCase):
    def test_match_and_false_positive(self):
        self.assertEqual(find_companies("신한 이어 국민은행도 정보 유출"), ["KB국민은행"])
        self.assertEqual(find_companies("미래에셋운용·대신증권 해킹"), ["미래에셋자산운용", "대신증권"])
        self.assertEqual(find_companies("앤트로픽 '미토스' 빗장 풀었다"), [])
        self.assertEqual(find_companies("정보보호 인재혁신협의체 출범"), [])
        self.assertEqual(find_companies("바이낸스 거래소 해킹"), [])
        self.assertIn("한국거래소", find_companies("한국거래소도 해킹당했다"))

    def test_relevance_and_type(self):
        self.assertTrue(is_relevant("하나은행도 AI 해킹 뚫렸다…89명 개인정보 유출"))
        self.assertFalse(is_relevant("삼성증권, 국내주식 투자지원금 이벤트"))
        self.assertEqual(classify_news("금감원, 대신증권 현장점검 착수", ["대신증권"]), "금융당국 조사")
        self.assertEqual(classify_news("롯데카드 영업정지 1.5개월·과징금 50억", ["롯데카드"]), "과징금 및 제재")
        self.assertEqual(classify_news("삼성증권, 정보유출 고객에 인당 3만원 보상", ["삼성증권"]), "고객 보상")

    def test_figures(self):
        f = extract_figures("롯데카드 297만명 유출…28만명은 CVC")
        self.assertEqual([x["value"] for x in f], [2970000, 280000])
        self.assertEqual(extract_figures("우리은행 1만7551건")[0], {"value":17551,"unit":"건","text":"1만7551건"})
        for title in ("은행연합회 5만9000명 유출", "은행연합회 5만9천명 유출", "은행연합회 5만 9천여 명 유출"):
            self.assertEqual(extract_figures(title)[0]["value"],59000)
            self.assertEqual(find_companies(title),["은행연합회"])


def fx_inc(iid, company, disclosed, people=None, money=None, verification="공식 확인", hist=None):
    dmg = {"people": None, "records": None, "money_krw": None, "downtime_hours": None}
    if people is not None:
        dmg["people"] = {"current": people, "history": hist or [{"date": disclosed, "value": people, "kind": "최초 발표"}]}
    if money is not None:
        dmg["money_krw"] = {"current": money, "history": [{"date": disclosed, "value": money, "kind": "최초 발표"}]}
    return {"id": iid, "company": company, "sector": "은행", "title": "t", "dates": {"disclosed": disclosed}, "damage": dmg,
            "status": "조사 중", "verification": verification, "sources": [{"url": "https://x"}], "attack_type": "미확인"}


FIX = [
    fx_inc("A", "KB국민은행", "2026-10-01", people=2210, hist=[{"date": "2026-10-02", "value": 119, "kind": "최초 발표"},
                                                          {"date": "2026-10-26", "value": 2210, "kind": "재조사 정정"}]),
    fx_inc("B", "신한은행", "2026-09-30", people=25000),
    fx_inc("C", "이나인페이", "2026-11-27", money=2500000000, verification="단일 출처 보도"),
    fx_inc("D", "프라뱅", "2026-10-14", money=100000000, verification="복수 출처 확인"),
]


class Database(unittest.TestCase):
    """실제 DB 에 대해서는 불변 조건만 검사한다(관리자 수정으로 깨지지 않게)."""
    def test_valid(self):
        self.assertEqual(build.validate(DB), [])

    def test_every_incident_has_source(self):
        for i in DB["incidents"]:
            self.assertTrue(i["sources"] and all(s["url"].startswith("http") for s in i["sources"]), i["id"])

    def test_breach_point_set(self):
        from common import BREACH_POINTS
        for i in DB["incidents"]:
            self.assertIn(i.get("breach_point"), BREACH_POINTS, i["id"])

    def test_history_current_matches(self):
        for i in DB["incidents"]:
            for k, v in i["damage"].items():
                if v and v.get("history"):
                    self.assertEqual(v["current"], v["history"][-1]["value"], i["id"] + k)


class Aggregation(unittest.TestCase):
    def test_changes_keep_first_value(self):
        ch = build.changes(FIX)
        self.assertEqual((ch[0]["first"], ch[0]["current"]), (119, 2210))

    def test_people_and_records_not_summed(self):
        self.assertEqual(sum(m["people"] for m in build.monthly(FIX)), 2210 + 25000)

    def test_kpi_excludes_single_source(self):
        k = build.kpis(FIX, [], build.d("2026-12-04"))
        self.assertEqual(k["money_year"], 100000000)
        self.assertEqual(k["people_year"], 27210)


class Linking(unittest.TestCase):
    def test_incident_for_picks_latest_prior(self):
        art = {"published": "2026-10-26T10:00+09:00", "companies": ["KB국민은행"]}
        self.assertEqual(incident_for(art, FIX)["id"], "A")
        old = {"published": "2025-01-01T10:00+09:00", "companies": ["KB국민은행"]}
        self.assertIsNone(incident_for(old, FIX))

    def test_wire_dup(self):
        a = {"id": "a", "outlet": "연합뉴스", "title": "한국거래소 상장공시시스템 해킹…138명 개인정보 유출", "published": "2026-11-30T10:00+09:00"}
        b = {"id": "b", "outlet": "중앙일보", "title": "한국거래소 상장공시시스템 해킹 138명 개인정보 유출", "published": "2026-11-30T11:00+09:00"}
        mark_wire_dups([a, b])
        self.assertEqual(b.get("dup_of"), "a")
        self.assertGreater(similar(a["title"], b["title"]), 0.8)


if __name__ == "__main__":
    unittest.main()
