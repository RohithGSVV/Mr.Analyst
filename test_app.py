import json
import os
import sqlite3
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from app import Handler, ThreadingHTTPServer
from db import init, connection, rows
from analysis_core import save_review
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
                self.assertEqual(sum("M14" not in r["label"] for r in result["sources"]),5)
                self.assertTrue(any("&t=7483s" in r["url"] for r in result["sources"]))
                prompt = json.loads(mock_url.call_args.args[0].data)
                evidence = json.loads(prompt["messages"][1]["content"])["evidence"]
                ids = [r["id"] for r in result["sources"]]
                self.assertEqual(ids,list(range(1,len(evidence)+1)))
                self.assertEqual([r["id"] for r in evidence],ids)
            self.assertEqual(mock_url.call_count,1)

    def test_edit_move_collision_and_delete(self):
        self.call("/api/reviews", self.review)
        def reviews():
            return self.call("/api/analysis", {})["reviews"]
        original, = reviews()
        self.call("/api/reviews", dict(original, original=original, map="Miramar", phase=5))
        moved, = reviews()
        self.assertEqual((moved["phase"], moved["map"]), (5,"Miramar"))
        self.call("/api/reviews", dict(moved,phase=6))
        for change in (dict(phase=6),dict(map="Erangel"),dict(inside=7)):
            with self.assertRaises(HTTPError):
                self.call("/api/reviews", dict(moved,original=moved,**change))
        zone6, zone5 = reviews()
        self.assertEqual(zone5,moved)
        self.call("/api/reviews/delete",dict(original=zone6))
        self.call("/api/reviews",dict(moved,finishes=2))
        with self.assertRaises(HTTPError):
            self.call("/api/reviews/delete",dict(original=moved))
        self.call("/api/reviews/delete",dict(original=reviews()[0]))
        self.assertEqual(reviews(),[])
        with connection() as db:
            self.assertEqual(rows(db,"matches"),[])
        self.call("/api/reviews",self.review)

    def test_shared_map_requires_explicit_correction(self):
        for phase in (3,4):
            self.call("/api/reviews",dict(self.review,phase=phase))
        original=self.call("/api/analysis",{})["reviews"][0]
        edit=dict(original,original=original,map="Miramar")
        with self.assertRaises(HTTPError):
            self.call("/api/reviews",edit)
        self.call("/api/reviews",dict(edit,correct_match_map=True))
        self.assertEqual([r["map"] for r in self.call("/api/analysis",{})["reviews"]],["Miramar"]*2)

    def test_newest_examples(self):
        with connection() as db:
            for i in range(1,62):
                save_review(db, dict(self.review,round_no=i))
            save_review(db,dict(self.review,event_id="bmps26"))
        with patch.dict(os.environ,{"NVIDIA_API_KEY":"fake"}), patch("app.inference",return_value="Example [1]") as model:
            response=self.call("/api/summary",{})
        examples=json.loads(json.loads(model.call_args.args[0])["messages"][1]["content"])["examples"]
        self.assertEqual(len(examples),60)
        self.assertEqual(response["sources"][0]["event_id"],"bmps26")
        self.assertEqual(examples[0]["event"],response["sources"][0]["event"])
        self.assertEqual(examples[0]["id"],1)
        self.assertEqual([examples[0][k] for k in ("reveal","depart","entry","majority")],[600,610,650,670])
        self.assertEqual([r["round_no"] for r in examples[1:]],list(range(61,2,-1)))

    def test_errors_are_scoped(self):
        for err, word in [(sqlite3.OperationalError("private"),"Database"), (KeyError("private"),"field")]:
            with patch("app.rows",side_effect=err), self.assertRaises(HTTPError) as caught:
                self.call("/api/analysis",{})
            self.assertEqual(caught.exception.code,500)
            message=json.load(caught.exception)["error"]
            self.assertIn(word,message)
            self.assertNotIn("private",message)
            self.assertNotIn("NVIDIA",message)
        with patch.dict(os.environ,{"NVIDIA_API_KEY":"fake"}), patch("app.last_inference",-10), patch("app.urlopen") as mock_url:
            mock_url.return_value.__enter__.return_value.read.return_value=b'{}'
            with self.assertRaises(HTTPError) as caught:
                self.call("/api/ask",dict(team_id="godlike",question="Evidence?"))
            self.assertEqual(caught.exception.code,502)
            self.assertIn("NVIDIA",json.load(caught.exception)["error"])

    def test_vision(self):
        import cv2
        import numpy as np
        from vision import measure
        frame=np.zeros((748,1330,3),np.uint8)
        self.assertIsNone(measure(frame,"map")["circle"])
        self.assertEqual(measure(frame,"table")["bars"],[])
        self.assertEqual(measure(frame,"duel")["bars"],[])
        cv2.circle(frame,(665,374),195,(255,255,255),2)
        result=measure(frame,"map")
        self.assertAlmostEqual(result["circle"]["radius"],195,delta=6)
        self.assertNotIn("radius_fraction",result)
        for left in (559,749):
            frame[86:109,left:left+125]=(175,170,0)
        for left in (616,633,650,806):
            frame[44:76,left:left+10]=(45,230,55)
        self.assertEqual(measure(frame,"duel")["bars"],[3,1])

if __name__ == "__main__":
    unittest.main()
