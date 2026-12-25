import json
from pathlib import Path
import unittest

import director
from scene_prompts import draft


class ScenePrompts(unittest.TestCase):
    def setUp(self):
        self.cards = json.loads((Path(__file__).resolve().parents[1]/"assets/scene-prompts.json").read_text("utf8"))

    def test_plan_modes(self):
        for c in self.cards:
            for mode in ("text", "first", "ends")[:len(c["frames"])+1]:
                for native in (True, False):
                    p = draft(c, mode, native)["plan"]
                    self.assertEqual(set(director.execute("plan",plan=p)["take"]["needs"]),
                                     set(p["jobs"]["take"]["refs"].values()))

    def test_silent(self):
        d = draft(self.cards[3],native=False)
        self.assertNotIn("让他看着",d["plan"]["jobs"]["take"]["prompt"])
        self.assertIn("让他看着","".join(d["post_audio"]))

    def test_ends(self):
        d = draft(self.cards[0])
        self.assertEqual(d["targets"],dict(H=4,B=0))
        t = d["plan"]["jobs"]["take"]
        self.assertEqual(t["refs"],{"@图片1":"start","@图片2":"finish"})
        self.assertIn("唯一的纸人",t["prompt"])
        self.assertNotIn("视频验证",t["prompt"])
        self.assertRaises(ValueError,draft,self.cards[2],"ends")

    def test_evidence(self):
        c = self.cards[0]
        c["beats"][2].pop()
        self.assertRaises(ValueError,draft,c)
        c["beats"][2].append({"B":"追加出血","H":"纸人"})
        self.assertRaises(ValueError,draft,c)

    def test_adult_choice(self):
        c = self.cards[2]
        c["intent"]["stronger"]="S"
        self.assertEqual(draft(c)["targets"]["S"],4)
        c["intent"]["mutual"]=False
        self.assertRaises(ValueError,draft,c)

    def test_time(self):
        c = self.cards[0]
        c["beats"][2][0]=4
        self.assertRaises(ValueError,draft,c)
