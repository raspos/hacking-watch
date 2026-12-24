"""실제 기사와 편집 원장을 대조하고 신규 기사의 수치 인식을 확인한다."""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "pipeline"))

from common import DATA, now_kst, classify_news, extract_figures, find_companies, read_json
from link import cluster, incident_for, make_candidates
from build import d, kpis


class NewsFigures(unittest.TestCase):
    def test_mixed_units(self):
        for text, result in [
            ("5만9000명", 59000), ("5만9천명", 59000), ("5만 9,000여 명", 59000),
            ("5.9만 명", 59000), ("1만7551건", 17551), ("7억9천만원", 790000000),
            ("2천800여명", 2800), ("2만5천7백29명", 25729), ("5,000명", 5000),
        ]:
            with self.subTest(text=text):
                self.assertEqual(extract_figures(text), [{"value": result, "unit": text[-1], "text": text}])
        self.assertEqual(extract_figures("3만명·1만875건·3만 원")[1]["value"], 10875)
        self.assertEqual(extract_figures("2026년 12월 24일 발표"), [])

    def test_name(self):
        for title in ("전국은행연합회 해킹", "은행연합회도 해킹", "은행연합회마저…정보 유출"):
            self.assertEqual(find_companies(title), ["은행연합회"])
        self.assertNotIn("은행연합회", find_companies("은행장·금융협회장 소집"))


class Ledger(unittest.TestCase):
    def test_incident_dictionary(self):
        for i in read_json(DATA / "incidents.json")["incidents"]:
            self.assertIn(i["company"], find_companies(i["company"]), i["id"])

    def test_no_cross_institution_or_population_damage_candidate(self):
        db = read_json(DATA / "incidents.json")["incidents"]
        for title, iid in (("한국은행, 20대 인구 연평균 1천600명 수도권 유출", "HW-2026-078"),
                           ("거래소·금투협 해킹 각각 240여명·16명 정보 유출", "HW-2026-040")):
            article = dict(id="x", title=title, published=now_kst().isoformat(), incident_id=iid,
                           companies=find_companies(title), figures=extract_figures(title))
            if "인구" in title:
                self.assertIsNone(incident_for(article, db))
                article.update(incident_id=None, type=classify_news(title, article["companies"]))
            self.assertEqual(make_candidates([article], db, {"items": []})["items"], [])

    def test_one_event_multiple_reports(self):
        db = read_json(DATA / "incidents.json")["incidents"]
        event = next(i for i in db if i["id"] == "HW-2026-102")
        self.assertTrue(event["damage"]["people"]["history"][0]["approx"])
        self.assertEqual(event["damage"]["people"]["history"][0]["value"], 59000)
        articles = []
        for idx, title in enumerate(("은행연합회도 해킹에 뚫려…대출모집인 5만9000명 정보 유출",
                                     "은행연합회 해킹사고…대출모집인 5만9천명 정보 유출",
                                     "은행연합회마저…해킹사고로 대출모집인 5만9000명 개인정보 유출")):
            companies = find_companies(title)
            kind = classify_news(title, companies)
            figures = extract_figures(title)
            self.assertEqual(figures[0]["value"], 59000)
            self.assertEqual(figures[0]["unit"], "명")
            a = dict(id=str(idx), published="2026-12-24", type=kind, companies=companies, figures=figures)
            a["incident_id"] = incident_for(a, db)["id"]
            self.assertEqual(a["incident_id"], event["id"])
            articles.append(a)
        self.assertEqual(len(cluster(articles)), 1)
        self.assertEqual(make_candidates(articles, db, {"items": []})["items"], [])
        self.assertEqual(kpis([event], [], d("2026-12-24"))["people_year"], event["damage"]["people"]["current"])


if __name__ == "__main__":
    unittest.main()
