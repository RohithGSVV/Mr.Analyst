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

if __name__ == "__main__":
    unittest.main()
