import unittest
from pathlib import Path
from copy import deepcopy
import director, dimensions, conform, studio, sizelink

class Scale(unittest.TestCase):
    def setUp(self):
        self.p=director.read(Path(__file__).resolve().parents[1]/"assets/dimensions.json")
        self.book=self.p["dimensions"]
        self.steps=self.p["shotmap"]["scale_links"]["通行"]["steps"]
    def build(self):
        return director.compile_plan(self.p,director.routes(self.p))[0]
    def test_result(self):
        raw=deepcopy(self.p)
        x=studio.snapshot(self.p)["review"]
        self.assertEqual(x["dimensions"]["直立受阻"]["gap"],-16)
        self.assertEqual(x["dimensions"]["俯身通行"]["gap"],9)
        self.assertEqual(len(x["flow"]),4)
        self.assertEqual(self.p,raw)
    def test_dynamic(self):
        self.book["sizes"]["偏门净高"]=212
        jobs=self.build()["jobs"]
        for k in ("stage","take"):
            self.assertIn("偏门净高212厘米",jobs[k]["prompt"])
    def test_too_big(self):
        for k in ("小远足长","牛头俯身最高点","拖鞋外底长"):
            self.book["sizes"][k]+=10
            with self.assertRaisesRegex(ValueError,"净余量"):self.build()
            self.book["sizes"][k]-=10
    def test_missing(self):
        del self.steps["S2"]
        with self.assertRaisesRegex(ValueError,"漏镜"):self.build()
    def test_anchor(self):
        self.steps["S2"]["proof"]="牛头低头"
        with self.assertRaisesRegex(ValueError,"两个可区分"):self.build()
    def test_drift(self):
        self.steps["S2"].update(proof="牛头低头",anchors=["牛头","低头"])
        with self.assertRaisesRegex(ValueError,"前镜"):self.build()
    def test_closeup(self):
        self.steps["S2"]=dict(mode="pause",reason="纯反应一镜")
        with self.assertRaisesRegex(ValueError,"重建"):self.build()
        self.steps["S3"]["mode"]="reset"
        self.assertEqual(len(conform.resolve(self.build())),3)
    def test_lost_in_edit(self):
        self.p["inspection"]["uses"]["S3"]=dict(omit=True,reason="缩短时长")
        with self.assertRaisesRegex(ValueError,"未采用"):self.build()
    def test_reverse(self):
        data=self.build()
        table=conform.resolve(data)
        table["通行 · S3"]["at"]=[.1,.3]
        with self.assertRaisesRegex(ValueError,"错序"):sizelink.order(data,table)
    def test_reference(self):
        self.p["jobs"]["stage"]["prompt"]="仅拍门框"
        with self.assertRaisesRegex(ValueError,"未传到"):self.build()
    def test_measure(self):
        t=dimensions.calculate(self.book)
        r=dict(frame="S1 9",pair="并立",axis="y",basis="同平面正对镜头",comparable=True,a=[22,200],b=[1,227],tolerance=.04)
        rows=dimensions.measure(t,[r,dict(r,a=[12,210]),dict(r,comparable=False,reason="错位透视")])
        self.assertEqual([x["status"] for x in rows],["容差内","复查","未核"])
    def test_no_edit(self):
        del self.p["edit"],self.p["inspection"]
        self.assertEqual(len(self.build()["flow"]),4)
