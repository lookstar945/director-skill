import json
import unittest
from copy import deepcopy
from pathlib import Path

import contactreview
import director


def cases(name="rhythm-acting"):
    return json.loads((Path(__file__).resolve().parents[1]/"assets"/(name+".json")).read_bytes())


class TestPacing(unittest.TestCase):
    def setUp(self):
        self.plan=cases()[3]["plan"]
        self.stage=self.plan["flow"]["雪道换手"]["stage"]
        self.rule=self.stage["rhythm"]["交棒"]
        self.points=self.stage["motion"]

    def bad(self,reason):
        with self.assertRaisesRegex(ValueError,reason):
            director.execute("plan",plan=self.plan)

    def test_all_cases(self):
        for case in cases():
            with self.subTest(case=case["title"]):
                p=case["plan"]
                saved=deepcopy(p)
                submitted=director.execute("plan",plan=p)["take"]["request"]
                self.assertEqual(saved,p)
                p.pop("flow")
                self.assertEqual(submitted,director.execute("plan",plan=p)["take"]["request"])

    def test_masked(self):
        self.rule["blind"]=[[self.points[i]["cue"] for i in (5,7)]]
        self.bad("关键动作被遮挡")

    def test_reversed_mask(self):
        self.rule["blind"][0].reverse()
        self.bad("遮挡起止倒置")

    def test_missing(self):
        self.rule["beats"][2]="没有这句话"
        self.bad("节奏依据缺失")

    def test_order(self):
        self.rule["beats"].reverse()
        self.bad("时序冲突")

    def test_simultaneous_contact_and_response(self):
        self.points[7]["at"]=self.points[6]["at"]
        director.execute("plan",plan=self.plan)

    def test_reaction_not_anticipation(self):
        self.rule["beats"][2]=self.points[4]["cue"]
        self.bad("时序冲突")

    def test_read(self):
        self.rule["read"]=.90
        self.bad("反馈后读清")

    def test_no_pre_edit_use(self):
        self.rule["use"]=[0,10]
        self.bad("节奏复核字段")

    def test_cut(self):
        card=cases("field-acting")[2]
        self.plan=card["plan"]
        self.plan["flow"][card["title"]]["stage"]["continuous"]=True
        self.bad("连续动作跨越")

    def test_continuous_needs_points(self):
        self.stage.clear()
        self.stage["continuous"]=True
        self.bad("需要镜内动作点")


class TestObservedPacing(unittest.TestCase):
    def setUp(self):
        self.obs=[dict(id=k,frame=i,note="画面",status="seen") for i,k in enumerate("abcdef")]
        self.r=dict(beats=list("bcde"),read=.2)
        self.notes=dict(sha256="ok",observations=self.obs,rhythm={"< test >":self.r})
        self.pts=[0,.12,.24,.26,.46,.59]

    def result(self):
        return contactreview.assess(self.notes,"ok",self.pts,[])["rhythm"][0]

    def test_measured(self):
        self.assertEqual(self.result()["gaps"],[.12,.02,.2])
        self.assertFalse(self.result()["issues"])

    def test_half_open(self):
        self.r["use"]=[.12,.46]
        self.assertEqual(self.result()["issues"],["采用区间丢失 e"])
        self.r["use"]=[.12,.47]
        self.assertFalse(self.result()["issues"])

    def test_mask_leading_edge(self):
        self.r["blind"]=[["a","b"]]
        self.assertFalse(self.result()["issues"])
        self.r["blind"]=[["e","f"]]
        self.assertIn("被遮挡",self.result()["status"])

    def test_unknown(self):
        for i in (1,2,4,5):
            self.r["blind"]=[["e","f"]]
            self.obs[i]["status"]="unclear"
            self.assertIsNone(self.result()["gaps"])
            self.assertIn("尚未证实",self.result()["status"])
            self.obs[i]["status"]="seen"

    def test_missing(self):
        self.obs[4]["status"]="different"
        self.assertIn("观察有偏差",self.result()["status"])

    def test_escape(self):
        report=contactreview.assess(self.notes,"ok",self.pts,[])
        page=contactreview.page(report,dict.fromkeys(range(6),""),"t")
        self.assertIn("&lt; test &gt;",page)
        self.assertNotIn("< test >",page)

    def test_no_changes(self):
        del self.notes["rhythm"]
        self.assertNotIn("rhythm",contactreview.assess(self.notes,"ok",self.pts,[]))

