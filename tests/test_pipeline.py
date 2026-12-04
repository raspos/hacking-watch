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
        self.assertEqual(extract_figures("우리은행 1만7551건")[0]["unit"], "건")


class Database(unittest.TestCase):
    def test_valid(self):
        self.assertEqual(build.validate(DB), [])

    def test_every_incident_has_source(self):
        for i in DB["incidents"]:
            self.assertTrue(i["sources"] and all(s["url"].startswith("http") for s in i["sources"]), i["id"])

    def test_history_preserved(self):
        kb = next(i for i in DB["incidents"] if i["company"] == "KB국민은행")
        h = kb["damage"]["people"]["history"]
        self.assertEqual((h[0]["value"], h[-1]["value"]), (119, 2210))
        self.assertEqual(h[-1]["kind"], "재조사 정정")

    def test_people_and_records_not_summed(self):
        out = build.monthly(DB["incidents"])
        tot_people = sum(m["people"] for m in out)
        expected = sum((i["damage"].get("people") or {}).get("current") or 0 for i in DB["incidents"])
        self.assertEqual(tot_people, expected)  # 건수가 섞이지 않음

    def test_attacker_only_when_confirmed(self):
        for i in DB["incidents"]:
            self.assertIsNone(i["attacker"], i["id"])  # 공식 확정 주체가 아직 없음

    def test_kpi_excludes_single_source(self):
        k = build.kpis(DB["incidents"], DB["official_tallies"], build.d("2026-12-04"))
        single_money = sum((i["damage"].get("money_krw") or {}).get("current") or 0 for i in DB["incidents"]
                           if i["verification"] == "단일 출처 보도" and (i["dates"]["disclosed"] or "").startswith("2026"))
        self.assertGreater(single_money, 0)
        all_money = sum((i["damage"].get("money_krw") or {}).get("current") or 0 for i in DB["incidents"] if (i["dates"]["disclosed"] or "").startswith("2026"))
        self.assertEqual(k["money_year"], all_money - single_money)


class Linking(unittest.TestCase):
    def test_incident_for_picks_latest_prior(self):
        art = {"published": "2026-10-26T10:00+09:00", "companies": ["KB국민은행"]}
        self.assertEqual(incident_for(art, DB["incidents"])["id"], "HW-2026-011")
        old = {"published": "2025-01-01T10:00+09:00", "companies": ["KB국민은행"]}
        self.assertIsNone(incident_for(old, DB["incidents"]))

    def test_wire_dup(self):
        a = {"id": "a", "outlet": "연합뉴스", "title": "한국거래소 상장공시시스템 해킹…138명 개인정보 유출", "published": "2026-11-30T10:00+09:00"}
        b = {"id": "b", "outlet": "중앙일보", "title": "한국거래소 상장공시시스템 해킹 138명 개인정보 유출", "published": "2026-11-30T11:00+09:00"}
        mark_wire_dups([a, b])
        self.assertEqual(b.get("dup_of"), "a")
        self.assertGreater(similar(a["title"], b["title"]), 0.8)


if __name__ == "__main__":
    unittest.main()
