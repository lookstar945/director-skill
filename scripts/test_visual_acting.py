"""Directing choices should survive a change of delivery profile."""
import json
from copy import deepcopy
from pathlib import Path
import unittest

import director
import transfercheck


class VisualActing(unittest.TestCase):
    def setUp(self):
        path=Path(__file__).resolve().parents[1]/"assets"/"visual-acting.json"
        self.cards=json.loads(path.read_bytes())
        self.old=self.cards[0]["plan"]
        self.p=deepcopy(self.old)
        self.notes=self.p["direction"]["beats"]
        self.guide={"from":["take"],"to":["take"],"anchors":[
            [1,"两剑在灯下相交"],[2,"师姐先撤剑"],[3,"师弟穿门登船"]]}

    def review(self):
        return transfercheck.compare(self.old,self.p,self.guide)["review"]

    def bad(self,reason):
        with self.assertRaisesRegex(ValueError,reason):
            self.review()

    def test_five_without_prompt_leak(self):
        for card in self.cards:
            with self.subTest(title=card["title"]):
                p=deepcopy(card["plan"])
                request=director.execute("plan",plan=p)["take"]["request"]
                self.assertEqual(request["prompt"],p["jobs"]["take"]["prompt"])
                p.pop("direction")
                self.assertEqual(request,director.execute("plan",plan=p)["take"]["request"])

    def test_same_action_and_timing(self):
        for card in self.cards[:3]:
            self.p=card["plan"]
            self.assertEqual(self.p["jobs"]["take"]["beats"][0]["action"]+
                             self.p["jobs"]["take"]["beats"][0]["hold"],3)
            self.assertEqual(director.execute("plan",plan=self.p)["take"]["spans"],
                             [[0,3],[3,6.5],[6.5,10]])
            self.review()

    def test_new_shot_choices_reported(self):
        self.p=self.cards[1]["plan"]
        review=self.review()
        for change in ("光线","构图","声音","师姐","师弟"):
            self.assertTrue(any(change in n and "→" in n for n in review))

    def test_no_changes(self):
        self.assertEqual(self.review(),[])

    def test_no_guards_if_undeclared(self):
        self.old.pop("direction")
        self.p.pop("direction")
        self.assertEqual(self.review(),[])

    def test_missing_direction(self):
        self.p.pop("direction")
        self.bad("漏导演关键拍")

    def test_missing_channel(self):
        del self.notes[1]["av"]["light"]
        self.bad("漏视听依据 光线")

    def test_actor_removed(self):
        self.notes[2]["visible"].remove("师弟")
        del self.notes[2]["business"]["师弟"]
        self.bad("漏角色表演依据 师弟")

    def test_wrong_shot_time(self):
        self.notes[1]["beat"]=1
        self.notes[1]["min_time"]=1
        self.bad("时间不重叠")

    def test_reassigned(self):
        self.notes[1].pop("shot")
        self.notes[1]["beat"]=3
        self.bad("移到其他表演拍")

    def test_reordered(self):
        self.notes[1],self.notes[2]=self.notes[2],self.notes[1]
        self.notes[1]["after"]=[]
        self.bad("丢失前因|改变导演关键拍顺序")

    def test_reveal_dependency(self):
        self.notes[1].pop("after")
        self.bad("丢失前因")

    def test_emotional_hold(self):
        self.notes[2]["min_time"]=1.1
        self.bad("缩短关键拍保留时间")

    def test_rephrased(self):
        self.notes[1]["business"]["师姐"]="师姐先撤剑"
        self.assertTrue(any("师姐" in n and "突然抽走支撑 → 师姐先撤剑" in n for n in self.review()))

    def test_plain_and_renamed(self):
        self.p["adapters"]["cam"]["prompt_format"]="plain"
        self.p["jobs"]["x"]=self.p["jobs"].pop("take")
        self.guide["to"]=["x"]
        for row in self.notes:
            row["asset"]="x"
        self.assertEqual(self.review(),[])

    def test_silent(self):
        p=self.cards[4]["plan"]
        self.assertFalse(p["jobs"]["take"]["native"])
        for row in p["direction"]["beats"]:
            self.assertFalse({"sound","voice"} & row["av"].keys())

