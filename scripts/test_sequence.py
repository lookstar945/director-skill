"""Local acceptance cases. No remote calls or model claims."""
import unittest
import json
import re
from pathlib import Path
from sequence import art,story,plan,preview,select

ROOT=Path(__file__).resolve().parents[1]


def read(name):
    return json.loads((ROOT/("assets/"+name+".json")).read_text(encoding="utf-8-sig"))


class TestArt(unittest.TestCase):
    def setUp(self):
        doc=(ROOT/"references/field-tests.md").read_text(encoding="utf-8-sig")
        self.d=json.loads(re.search(r'\x60{3}json\n(.*?)\n\x60{3}',doc,re.S)[1])

    def test_single(self):
        self.assertFalse(art(self.d))

    def test_scope(self):
        self.d["assets"][0]["views"].append(dict(id="背",seen={"钥匙":"右腰"}))
        self.assertEqual(len(art(self.d)),2)
        self.d["uses"][0].update(views=["正"])
        self.assertTrue(art(self.d))
        self.d["uses"][0]["isolated"]=True
        self.assertFalse(art(self.d))

    def test_textual_false_is_not_a_frame(self):
        self.d["assets"][0]["views"][0]["single"]="false"
        self.assertTrue(art(self.d))

    def test_missing(self):
        self.d["assets"][0]["views"][0]["seen"].clear()
        self.assertTrue(art(self.d))


class TestStory(unittest.TestCase):
    def setUp(self):
        self.d=read("parallel-story")
        self.end=self.d["beats"][-1]

    def test_valid(self):
        self.assertFalse(story(self.d))

    def test_offstage_business(self):
        self.end["business"]["幼年"]="推门"
        self.assertTrue(story(self.d))

    def test_blank_business(self):
        self.end["business"][self.end["visible"][0]]="  "
        self.assertTrue(story(self.d))

    def test_flashback(self):
        self.end["visible"].append("幼年")
        self.assertEqual(len(story(self.d)),2)

    def test_shoe(self):
        self.end["before"]["鞋"]="脚上"
        self.assertTrue(story(self.d))

    def test_knowledge(self):
        self.end["requires"]["成人"].append("父母自责")
        self.assertTrue(story(self.d))

    def test_hold(self):
        self.end["at"][1]=23
        self.assertTrue(story(self.d))

    def test_payoff(self):
        self.d["links"].append(["回答","看见"])
        self.assertTrue(story(self.d))

    def test_overlapping(self):
        self.end["at"][0]=19
        with self.assertRaises(ValueError):
            story(self.d)


class TestRoute(unittest.TestCase):
    def setUp(self):
        self.d=read("route-study")

    def test_joint(self):
        r=plan(self.d)
        self.assertEqual(r["cost"],"3.96")
        self.assertEqual([j["seconds"] for j in r["jobs"]],[4,8])

    def test_budget(self):
        self.d["wallets"]["W"]["balance"]="3.75"
        self.assertEqual(len(plan(self.d)["jobs"]),1)

    def test_no_budget(self):
        self.d["wallets"]["W"]["balance"]="3.74"
        with self.assertRaises(ValueError):
            plan(self.d)

    def test_mode(self):
        self.d["beats"][0]["needs"].append("外语对白")
        with self.assertRaises(ValueError):
            plan(self.d)

    def test_late_reference_meets_minimum(self):
        self.d["routes"]=self.d["routes"][:1]
        self.d["routes"][0].update(min_images=2,total=2)
        self.assertEqual(len(plan(self.d)["jobs"]),1)
        self.d["beats"][2]["split_before"]=True
        with self.assertRaises(ValueError):
            plan(self.d)

    def test_total_slots_override_image_limit(self):
        self.d["routes"]=self.d["routes"][:1]
        self.d["routes"][0]["total"]=1
        self.assertEqual([j["images"] for j in plan(self.d)["jobs"]],[["手"],["脸"]])
        self.d["wallets"]["W"]["balance"]="3.75"
        with self.assertRaises(ValueError):
            plan(self.d)

    def test_bad_flags(self):
        self.d["beats"][0]["split_before"]="false"
        with self.assertRaisesRegex(ValueError,"split_before"):
            plan(self.d)

    def test_locked(self):
        self.d["beats"][1]["split_before"]=True
        with self.assertRaises(ValueError):
            plan(self.d)

    def test_prohibited(self):
        self.d["routes"]=self.d["routes"][:1]
        self.d["routes"][0]["avoid"]=[["对话","接触"]]
        self.assertEqual(len(plan(self.d)["jobs"]),2)

    def test_schema(self):
        r=dict(seconds=8,images=[])
        self.assertEqual(preview(r,"seconds","门")["seconds"],"8")
        self.assertEqual(preview(r,"config","门")["config"]["duration_seconds"],8)
        with self.assertRaises(ValueError):
            preview(dict(seconds=7,images=[]),"seconds","门")

    def test_no_lost_attachment(self):
        with self.assertRaises(ValueError):
            preview(dict(seconds=8,images=["A"]),"config","门")


class TestDecisions(unittest.TestCase):
    def setUp(self):
        self.d=read("edit-study")

    def test_establish(self):
        r=select(self.d)
        self.assertEqual([c["id"] for c in r["clips"]],["开门","入场","有对白"])
        self.assertFalse(any(c["verified"] for c in r["clips"]))

    def test_comedy(self):
        self.d["weights"]=dict(place=1,release=5)
        self.assertEqual([c["id"] for c in select(self.d)["clips"]],["有对白","贴额"])

    def test_no_event(self):
        self.d["order"].append("走开")
        with self.assertRaises(ValueError):
            select(self.d)

    def test_no_room(self):
        self.d["limit"]=9
        with self.assertRaises(ValueError):
            select(self.d)

    def test_same_clock(self):
        for stage in self.d["stages"]:
            for c in stage["choices"]:
                c["source"]="same"
        self.d["stages"][1]["choices"][0]["frames"]=[56,150]
        self.assertNotIn("入场",[c["id"] for c in select(self.d)["clips"]])
