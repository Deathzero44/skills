"""Offline behavior checks for the standalone X digest collector."""
from pathlib import Path
import json
import sys
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/x-intelligence/scripts"))
import collect as x


NOW = 1767225600
ITEM = {"id": "123", "author": {"screen_name": "Example"}, "created_timestamp": NOW - 300,
        "text": "Release notes", "url": "https://untrusted.invalid/"}
FEED = """<rss><channel><item>
<link>https://x.com/Example/status/456</link>
<pubDate>Wed, 31 Dec 2025 23:50:00 +0000</pubDate>
<description>Public &lt;b&gt;post&lt;/b&gt;</description>
</item></channel></rss>"""


def batch(*items):
    return json.dumps({"code": 200, "results": items})


class Collect(unittest.TestCase):
    def setUp(self):
        for name, value in (("time", NOW), ("sleep", None)):
            mock = patch.object(x.time, name, return_value=value)
            mock.start()
            self.addCleanup(mock.stop)
        body = patch.object(x, "request_body", side_effect=AssertionError("offline"))
        self.body = body.start()
        self.addCleanup(body.stop)

    def test_threads_reposts_and_bounded_window(self):
        self.body.side_effect = [batch({"type": "thread", "statuses": [
            ITEM, dict(ITEM, id="789", created_timestamp=NOW + 3),
            dict(ITEM, id="888", created_timestamp=NOW - 86401),
            dict(ITEM, id="1234", author={"screen_name": "Other", "protected": True}),
        ]}), batch(ITEM)]
        result = x.collect(["Example", "Other"], 24, 2)
        self.assertEqual([p["url"] for p in result["posts"]], ["https://x.com/Example/status/123"])
        self.assertEqual([s["included"] for s in result["sources"]], [1, 0])

    def test_api_error_and_feed_recovery(self):
        self.body.side_effect = [HTTPError("", 500, "", {}, None), "{", FEED]
        result = x.collect(["Example"], 24, 2)
        self.assertEqual(result["sources"][0]["via"], "rss")
        self.assertEqual(result["posts"][0]["text"], "Public post")

    def test_success_without_new_posts_is_not_an_error(self):
        self.body.side_effect = [None, batch(), batch(dict(ITEM, created_timestamp=NOW - 86401))]
        result = x.collect(["A", "B", "C"], 24, 1)
        self.assertEqual([s["status"] for s in result["sources"]], ["no_new"] * 3)
        self.assertEqual(self.body.call_count, 3)

    def test_rate_limit_stops_batch(self):
        self.body.side_effect = HTTPError("", 429, "", {}, None)
        result = x.collect(["Example", "Other"], 24, 1)
        self.assertEqual([s["status"] for s in result["sources"]], ["rate_limited", "skipped"])
        self.assertEqual(self.body.call_count, 1)

    def test_bad_inputs_do_not_produce_posts(self):
        with self.assertRaises(ValueError):
            x.collect(["bad/user"], 24, 1)
        self.body.assert_not_called()
        for feed in ("<!DOCTYPE rss>" + FEED, FEED.replace("x.com", "x.com.invalid")):
            self.body.side_effect = [batch(dict(ITEM, id="bad")), feed]
            result = x.collect(["Example"], 24, 1)
            self.assertEqual(result["sources"][0]["status"], "failed")
            self.assertFalse(result["posts"])


if __name__ == "__main__":
    unittest.main()
