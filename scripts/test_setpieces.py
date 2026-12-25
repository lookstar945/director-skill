"""Offline set-piece rehearsal. Never order a generation."""
from copy import deepcopy
import unittest

import director
import setpieces as sp
import studio
import test_flow


class SetPieces(unittest.TestCase):
    def setUp(self):
        self.plan=sp.example("current")
        self.m=next(iter(self.plan["moments"].values()))

    def bad(self,msg):
        self.assertRaisesRegex(ValueError,msg,director.execute,"plan",plan=self.plan)

    def test_whole_library(self):
        for key in sp.library():
            for plain in (False,True):
                with self.subTest(key=key,plain=plain):
                    p=sp.example(key,plain)
                    source=deepcopy(p)
                    req=director.execute("plan",plan=p)["scene"]["request"]
                    self.assertNotIn("moments",req)
                    board=studio.snapshot(p)["review"]["moments"][0]
                    self.assertIn(board["image"],req["prompt"])
                    self.assertIn(board["fallback"],studio.board(p))
                    self.assertNotIn(board["fallback"],req["prompt"])
                    self.assertFalse(board["media_verified"])
                    self.assertTrue(all(x["at"] for x in board["path"]))
                    self.assertEqual(p,source)

    def test_missing_evidence(self):
        self.m["path"].pop()
        self.bad("读清时间未对应")

    def test_wrong_peak(self):
        self.m["peak"]="错镜"
        self.bad("主画面")

    def test_deleted_action(self):
        j=self.plan["jobs"]["scene"]
        j["prompt"]=j["prompt"].replace("水索绷直，剑客左脚蹬地","忽然加速")
        self.plan["shotmap"]["shots"][2]["start"]="侧面全身双人同框"
        self.bad("最终提交正文未保留")

    def test_same_shot_order(self):
        self.m["path"][2:5]=["后垂下","跟着剑走","先绷紧"]
        self.bad("同镜动作次序")

    def test_min_read(self):
        self.plan["edit"]["rhythm"]["marks"]["跟着剑走"]["src"]=[7.05,7.25]
        self.bad("成片留给关键画面")

    def test_combined_read(self):
        self.m["min_read"]["先绷紧"]=3.5
        self.bad("之和超长")

    def test_overlap(self):
        self.plan["edit"]["rhythm"]["marks"]["先绷紧"]["src"]=[6.1,7.5]
        self.bad("次序颠倒")

    def test_false_single_shot(self):
        self.m["unbroken"]=[["硬扛","跟着剑走"]]
        self.bad("跨了镜头")

    def test_unedited(self):
        del self.plan["edit"],self.plan["inspection"]
        row=studio.snapshot(self.plan)["review"]["moments"][0]
        self.assertTrue(all(v["at"] is None for v in row["path"]))

    def test_review_basis(self):
        altered=deepcopy(self.plan)
        next(iter(altered["moments"].values()))["choice"]="主动退守"
        self.assertIn("moments",director.review_changes(self.plan,altered))
        import conform
        a,b=[conform.resolve(test_flow.compile_it(x)) for x in (self.plan,altered)]
        self.assertNotEqual(a["跟着剑走"]["moment_basis"],b["跟着剑走"]["moment_basis"])

    def test_repetition_is_advisory(self):
        self.plan["moments"]["回忆"]=deepcopy(self.m)
        rows=studio.snapshot(self.plan)["review"]["moments"]
        self.assertEqual(rows[-1]["repeat_of"],rows[0]["title"])

    def test_reuse_existing_flow(self):
        p=test_flow.fixture()
        p["moments"]={"缩孔":dict(rule="外圈不动",choice="保留定位参照",
                  fallback="只拍铜钉和叶片",path=["参照点不旋转","看懂缩孔"],peak="看懂缩孔")}
        row=studio.snapshot(p)["review"]["moments"][0]
        self.assertIn("缩到原先一半",row["image"])
        self.assertEqual(row["path"][-1]["at"],[5.5,7])

    def test_escaped(self):
        self.m["choice"]="<script>bad()</script>"
        self.assertIn("&lt;script&gt;",studio.board(self.plan))

