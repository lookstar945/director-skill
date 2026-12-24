import unittest
from copy import deepcopy
import combat
import contactreview as cr
import studio


class TestContactReview(unittest.TestCase):
    def setUp(self):
        self.pts=[0,.05,.083333,.133333,.166667]
        self.notes=dict(sha256="v1",observations=[
            dict(id=k,frame=i,status="seen",note="位置可见")
            for i,k in enumerate(("成形","供水","离地","余波"))],
            links=[{"from":"供水","to":"离地","min":.04}],
            holds={"水带":{"start":"成形","held":"供水","break":"离地","tail":"余波"}})

    def report(self):
        return cr.assess(self.notes,"v1",self.pts,[])

    def test_clock(self):
        r=self.report()
        self.assertAlmostEqual(r["links"][0]["seconds"],.033333)
        self.assertEqual(r["links"][0]["status"],"早于设定")
        self.assertNotIn("mix",r["observations"][0])

    def test_uncertain(self):
        for status in ("unclear","different","missing"):
            self.notes["observations"][1]["status"]=status
            r=self.report()
            self.assertIsNone(r["links"][0]["seconds"])
            self.assertIn("待复核",r["holds"][0]["status"])

    def test_out_of_order(self):
        self.notes["observations"][2]["frame"]=1
        self.assertIn("冲突",self.report()["holds"][0]["status"])

    def test_replacement(self):
        self.notes["sha256"]="v2"
        with self.assertRaisesRegex(ValueError,"版本"):
            self.report()

    def test_plan(self):
        self.notes["observations"][1]["goal"]="水"
        with self.assertRaisesRegex(ValueError,"计划"):
            self.report()
        r=cr.assess(self.notes,"v1",self.pts,[(.021,-41),(.08,-22),(1.2,-1)],{"水":"保持"})
        self.assertEqual(r["observations"][1]["planned"],"保持")
        self.assertEqual(r["observations"][1]["mix"]["start"],.08)

    def test_oob(self):
        self.notes["observations"][0]["frame"]=-1
        with self.assertRaisesRegex(ValueError,"帧号"):
            self.report()

    def test_no_fake_order(self):
        self.notes["holds"]["水带"]["held"]="成形"
        with self.assertRaisesRegex(ValueError,"重复"):
            self.report()

    def test_large_window(self):
        self.assertEqual(cr.selection(list(range(180))),r"between(n\,0\,179)")

    def test_insert_clearance(self):
        p=combat.example("hybrid")
        p["dimensions"]=dict(unit="厘米",sizes={"铜印厚":2,"盾下空隙":9},
             pairs={"过盾":dict(a="铜印厚",b="盾下空隙",gap=[1,None])})
        rule=p["combat"]["chains"]["过门"]["ready"]
        rule["clearance"]="过盾"
        import director
        with self.assertRaisesRegex(ValueError,"尺度依据"):
            director.compile_plan(p,director.routes(p))
        ev=p["shotmap"]["shots"][2]["ensemble"]["events"][0]
        original=ev["proof"]
        ev["proof"]=original+"铜印厚2厘米，盾下空隙9厘米。"
        j=p["jobs"]["take3"]
        j["prompt"]=j["prompt"].replace(original,ev["proof"])
        director.compile_plan(p,director.routes(p))
        p["dimensions"]["sizes"]["盾下空隙"]=1
        with self.assertRaisesRegex(ValueError,"动作净余量"):
            director.compile_plan(p,director.routes(p))

    def test_plan_checkpoint(self):
        for joined in (True,False):
            p=combat.example("xian",joined=joined)
            old=deepcopy(p)
            r=studio.snapshot(p)["review"]["combat"][-1]
            self.assertEqual(old,p)
            self.assertEqual(r["receiver"],"钟顶铜扣")
            self.assertEqual(r["points"][-2]["goal"],"断钟 · via")
            self.assertLessEqual(r["points"][-2]["planned_cut"][1],r["points"][-1]["planned_cut"][0])
