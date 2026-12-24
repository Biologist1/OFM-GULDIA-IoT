"""Set CAMIID_SOURCE to the v20.1 source folder. No hardware calls."""
import os
import sqlite3
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from contextlib import closing
from fastapi.testclient import TestClient
from ofm_camiid import FastAPI, install, standalone


@unittest.skipUnless(os.getenv("CAMIID_SOURCE"), "Needs local v20.1 source")
class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.api = standalone(os.environ["CAMIID_SOURCE"])
        self.client = TestClient(install(FastAPI(), self.tmp.name, api=self.api),
                                 headers={"x-ofm":"1"})
        self.data = self.client.post("/ofm/capture").json()

    def ref(self, data):
        return self.client.post("/ofm/reference", json=dict(pair=self.data["pair"],
            image=data, points=[dict(x=x,y=y) for x,y in
                                ((250,170),(350,170),(350,230),(250,230))]))

    def send(self, view, step, x=300, score=80):
        return self.client.post("/ofm/answer", json=dict(pair=self.data["pair"],
            image=view["sha256"], step=step, x=x, y=200, confidence=score))

    def test_pair(self):
        first = self.ref(self.data["view"]["sha256"]).json()["view"]
        self.assertEqual(self.send(first,0,score=101).status_code,422)
        self.assertEqual(self.send(first,0,x=600).status_code,422)
        one = self.send(first,0).json()
        self.assertEqual(list(one), ["view"])
        self.assertEqual(self.send(first,1).status_code,409)
        final = self.send(one["view"],1,10,20).json()
        self.assertEqual(final["source"], "synthetic")
        self.assertEqual([r["point_correct"] for r in final["cases"]],[True,False])
        self.assertEqual(final["d8"]["aggregate"]["mean_brier_score"],0.04)
        self.assertEqual(self.send(one["view"],1).status_code,409)
        path = Path(self.tmp.name)/"camiid_synthetic.sqlite"
        with closing(sqlite3.connect(path)) as db:
            self.assertEqual(db.execute("select count(*) from pairs").fetchone()[0],1)
        self.assertFalse((path.parent/"camiid_ofm.sqlite").exists())

    def test_no_reference(self):
        self.assertEqual(self.send(self.data["view"],0).status_code,409)
        self.assertEqual(self.ref("other").status_code,422)

    def test_no_camera_fallback(self):
        app = install(FastAPI(), self.tmp.name, True, api=self.api)
        with patch("ofm_camiid.fetch_frame",side_effect=TimeoutError):
            response = TestClient(app,headers={"x-ofm":"1"}).post("/ofm/capture")
        self.assertEqual(response.status_code,502)

    def test_simulated_camera(self):
        from ofm_camiid import example, png
        from PIL import Image
        app = install(FastAPI(), self.tmp.name, True, api=self.api)
        self.client = TestClient(app, headers={"x-ofm":"1"})
        with patch("ofm_camiid.fetch_frame",return_value=png(Image.new("L",(200,150),15))):
            dark = self.client.post("/ofm/capture").json()
            self.assertTrue(dark["blocked"])
            self.assertNotIn("pair", dark)
        with patch("ofm_camiid.fetch_frame",return_value=png(example())):
            self.data = self.client.post("/ofm/capture").json()
        view = self.ref(self.data["view"]["sha256"]).json()["view"]
        nxt = self.send(view,0).json()["view"]
        result = self.send(nxt,1).json()
        self.assertEqual(result["pattern"],"no_observed_decline")
        self.assertFalse(result["validated_diagnosis"])
        self.assertTrue(result["human_review_required"])
        self.assertFalse((Path(self.tmp.name)/"camiid_synthetic.sqlite").exists())
