"""No live requests. Verify host isolation and state across Actions checkouts."""
import datetime as dt
import email.utils
import pathlib
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch
from urllib.error import HTTPError

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "pipeline"))
import collect as c  # noqa: E402


NOW = dt.datetime(2026, 12, 24, 9, tzinfo=c.KST)
TASKS = [(str(i), i) for i in range(4)]


def error(code, retry=None):
    headers = {} if retry is None else {"Retry-After": retry}
    return HTTPError("https://example.invalid/", code, "test", headers, None)


class Limits(unittest.TestCase):
    def setUp(self):
        clock = patch.object(c, "now_kst", return_value=NOW)
        self.clock = clock.start()
        self.addCleanup(clock.stop)

    def test_limit_ends_only_affected_host_and_keeps_successes(self):
        batch = c.SourceBatch({})
        read = Mock(side_effect=[["first"], error(429, "86400")])
        self.assertEqual(batch.run("a", TASKS, read), ["first"])
        self.assertEqual(batch.run("b", TASKS, lambda i: [i]), [0, 1, 2, 3])
        self.assertEqual(batch.attempts, {"a": 2, "b": 4})
        self.assertIn("HTTPError 429", batch.errors[0]["msg"])
        self.assertEqual(batch.holds["a"]["until"], (NOW + dt.timedelta(days=1)).isoformat())

    def test_failed_retry_extends_hold_and_success_resets_it(self):
        batch = c.SourceBatch({})
        for delay in (6, 12, 24, 24):
            read = Mock(side_effect=error(429))
            batch.run("a", TASKS, read)
            read.assert_called_once_with(0)
            start = self.clock.return_value
            self.clock.return_value = start + dt.timedelta(hours=delay)
            self.assertEqual(batch.holds["a"]["until"], self.clock.return_value.isoformat())
            batch = c.SourceBatch(batch.holds)
        batch.run("a", TASKS, lambda i: [])
        self.assertFalse(batch.holds)
        self.assertFalse(batch.errors)

    def test_retry_after_http_date_and_invalid_value(self):
        later = NOW + dt.timedelta(hours=12)
        self.assertEqual(c.cooldown_end(NOW, 0, email.utils.format_datetime(later)), later)
        for invalid in ["bad time", "0", None]:
            self.assertEqual(c.cooldown_end(NOW, 0, invalid), NOW + dt.timedelta(hours=6))

    def test_server_outage_stops_after_two_errors_and_auth_after_one(self):
        for code, expected in [(503, 2), (401, 1), (403, 1)]:
            batch = c.SourceBatch({})
            batch.run("a", TASKS, Mock(side_effect=error(code)))
            self.assertEqual(batch.attempts["a"], expected)
            self.assertIn("a", batch.holds)

    def test_rotation_covers_full_117_and_resumes(self):
        incidents = [{"company": str(i)} for i in range(101)]
        old = [f"{i} 해킹 OR 유출 when:7d" for i in range(101)]
        seen = set()
        for i in range(4):
            queries = c.regular_queries(incidents, i * 36)
            self.assertEqual(len(queries), 36)
            self.assertEqual(len(set(queries)), 36)
            seen.update(queries)
        self.assertEqual(len(seen), 117)
        self.assertTrue(set(old).issubset(seen))
        self.assertEqual(c.regular_queries(incidents, 0)[5:], c.regular_queries(incidents, 5)[:31])

    @patch.object(c, "rss_items", side_effect=[error(429), [], [], []])
    def test_publisher_hold_does_not_block_another_publisher(self, read):
        batch = c.SourceBatch({})
        c.collect_publishers(batch)
        self.assertEqual(read.call_count, 4)
        self.assertEqual(batch.attempts, {"www.yna.co.kr": 1, "www.newsis.com": 3})

    @patch("builtins.print")
    @patch.dict(c.os.environ, {"NAVER_CLIENT_ID": "", "NAVER_CLIENT_SECRET": ""})
    @patch.object(c, "PUBLISHER_FEEDS", [])
    @patch.object(c.time, "sleep")
    def test_hold_survives_checkout_and_does_not_touch_news(self, sleep, output):
        with tempfile.TemporaryDirectory() as tmp, patch.object(c, "DATA", pathlib.Path(tmp)):
            path = c.DATA / "news.json"
            c.write_json(path, {"articles": [], "updated": "last-good"})
            with patch.object(c, "rss_items", side_effect=error(429)) as read:
                c.main([])
                c.main([])
                read.assert_called_once()
            log = c.read_json(c.DATA / "runlog.json")["runs"]
            self.assertEqual(log[0]["attempts"]["news.google.com"], 0)
            self.assertEqual(log[0]["google_cursor"], 1)
            self.assertIn("보류", log[0]["errors"][0]["msg"])
            self.assertEqual(c.read_json(path)["updated"], "last-good")
            self.clock.return_value = NOW + dt.timedelta(hours=6)
            with patch.object(c, "rss_items", return_value=[]):
                c.main([])
            self.assertFalse(c.read_json(c.DATA / "runlog.json")["runs"][0]["holds"])
            self.assertNotEqual(c.read_json(path)["updated"], "last-good")


if __name__ == "__main__":
    unittest.main()
