import json
import os
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from app import Handler, ThreadingHTTPServer
from db import init
import collect

class Workflow(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        env = patch.dict(os.environ, {"ANALYST_DB":str(Path(tmp.name) / "test.sqlite"), "DATABASE_URL":"", "NVIDIA_API_KEY":""})
        env.start()
        self.addCleanup(env.stop)
        init()
        self.s = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.s.serve_forever, daemon=True).start()
        self.addCleanup(self.s.server_close)
        self.addCleanup(self.s.shutdown)
        self.base = "http://127.0.0.1:" + str(self.s.server_port)
        self.review = dict(team_id="godlike", event_id="bmps24", stage="League", map="Erangel", round_no=1,
                           phase=4, alive=4, inside=0, reveal=600, depart=610, entry=650, majority=670,
                           origin="Start", via="Waypoint", destination="End", shape="Split", mode="Vehicle",
                           losses=1, source="https://example.org/test-footage", vod_second=3000)

    def call(self, path, data=None, **headers):
        req = Request(self.base+path, data=json.dumps(data).encode() if data is not None else None,
                      headers={"Content-Type":"application/json", **headers})
        with urlopen(req) as r:
            return json.load(r)

    def test_review_and_filter(self):
        self.assertEqual(self.call("/api/catalog")["teams"][0]["id"], "godlike")
        self.call("/api/reviews", self.review)
        init()
        a = self.call("/api/analysis", {"stage":"League", "category":"Official", "pull":"Outside"})
        self.assertIsNone(a["zones"][0]["finishes"])
        self.assertEqual(a["pulls"][0]["median_entry_seconds"], 70)
        self.assertEqual(a["reviews"][0]["via"], "Waypoint")
        self.call("/api/reviews", {**self.review, "finishes":0})
        a = self.call("/api/analysis", {})
        self.assertEqual((a["observed_phases"], a["zones"][0]["finishes"]), (1, 0))
        self.assertEqual(self.call("/api/analysis", {"stage":"Grand finals"})["observed_phases"], 0)
        with self.assertRaises(HTTPError):
            self.call("/api/reviews", {**self.review, "map":"Miramar", "phase":5})
        with self.assertRaises(HTTPError):
            self.call("/api/reviews", {**self.review, "inside":5})
        with self.assertRaises(HTTPError):
            self.call("/api/reviews", self.review, Origin="https://example.org")
        with self.assertRaises(HTTPError):
            self.call("/api/summary", {})

    def test_collection_retries_and_statistics(self):
        review = dict(self.review)
        self.call("/api/reviews",review)
        official = collect.event("BMPS 2024","2024-08-20","2024-09-29",collect.OFFICIAL)
        first = collect.event("Series One","2026-12-06","2027-01-10",collect.THIRD,"Tier 3")
        second = collect.event("Series One","2026-12-13","2027-01-24",collect.THIRD,"Tier 3")
        board = "GRAND FINALS LEADERBOARD\nRANK\tTEAM NAME\tFINISH POINTS\tPOSITION POINTS\tTOTAL POINTS\tWWCD\n3\tGodlike Esports\t93\t51\t144\t3"
        for _ in range(2):
            collect.save_events([official, first, second], {collect.OFFICIAL:collect.leaderboard(board)})
            collect.save_rankings([dict(team="GODL",rank_no=1,status="Active",points=1840,wins=10)])
        catalog = self.call("/api/catalog")
        self.assertEqual(len(catalog["rankings"]),1)
        self.assertEqual(catalog["rankings"][0]["team_id"],"godlike")
        self.assertEqual(sum(e["name"]=="Series One" for e in catalog["events"]),2)
        self.assertEqual(len(catalog["results"]),5)
        self.assertEqual(next(r for r in catalog["results"] if r["event_id"]=="bmps24")["matches"],18)
        self.assertEqual(self.call("/api/analysis",{})["observed_phases"],1)
        with self.assertRaises(ValueError):
            collect.save_rankings([])
        self.assertEqual(len(self.call("/api/catalog")["rankings"]),1)

    def test_feed_filters_and_cache(self):
        feed = b'<feed xmlns="urn:test"><entry><title>BGMI MAP FEED</title><videoId>01234567890</videoId></entry><entry><title>Other game</title><videoId>abcdefghijk</videoId></entry></feed>'
        links = list(collect.youtube_entries(feed,"Example"))
        self.assertEqual(len(links),1)
        self.assertEqual(links[0]["kind"],"Map feed")
        collect.save_links(links)
        collect.save_links(links)
        self.assertEqual(len(self.call("/api/catalog")["broadcasts"]),1)
        with patch.dict(os.environ,{"NVIDIA_API_KEY":"fake"}), patch("app.urlopen") as mock_url:
            mock_url.return_value.__enter__.return_value.read.return_value = b'{"choices":[{"message":{"content":"From the record [1]"}}]}'
            body = dict(team_id="godlike",question="List recorded results")
            for _ in range(2):
                result = self.call("/api/ask",body)
                self.assertEqual(len(result["sources"]),5)
            self.assertEqual(mock_url.call_count,1)

if __name__ == "__main__":
    unittest.main()
