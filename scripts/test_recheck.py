from copy import deepcopy
import unittest
from pathlib import Path
import json
import autoscore
import cutvariants
import recheck
import roughcut
import sequence


class Recheck(unittest.TestCase):
    def setUp(self):
        self.req=json.loads((Path(__file__).resolve().parents[1]/"assets/cut-variants.json").read_bytes())
        self.s=self.req["study"]
        self.l,self.r=[s["choices"][0] for s in self.s["stages"][:2]]
        self.edge=self.s["joins"][0]

    def bridge(self,shift):
        self.r["file"]="other.mp4"
        self.l["sound_frames"]=[0,3900]
        self.r["sound_frames"]=[0,3900]
        self.edge["shift_frames"]=shift

    def test_tail(self):
        self.bridge(4)
        self.l["exclude"]=[[3847,3851]]
        self.assertNotEqual(sequence.select(self.s)["clips"][0]["id"],self.l["id"])

    def test_head(self):
        self.bridge(-4)
        self.r["exclude"]=[[3844,3845]]
        self.assertNotEqual(sequence.select(self.s)["clips"][1]["id"],self.r["id"])

    def test_boundary(self):
        self.bridge(4)
        self.l["exclude"]=[[3851,3853]]
        self.assertAlmostEqual(sequence.select(self.s)["clips"][1]["audio_shift"],4/24)

    def test_repair_and_reedit(self):
        self.bridge(4)
        self.l["exclude"]=[[3847,3851]]
        self.edge["fallback_cut"]=True
        v=cutvariants.compare(**self.req)["versions"][0]
        self.assertEqual(v["joins"][0]["shift"],0)
        self.assertIn("退回直切",v["joins"][0]["check"])
        spec=v["edit"]
        spec["clips"][1]["audio_shift"]=4/24
        with self.assertRaisesRegex(ValueError,"声桥采用禁用"):
            roughcut.plan(spec,Path.cwd(),False)

    def test_deadline(self):
        self.s["event_frames"]={"关门":[47,47]}
        self.assertEqual(sequence.select(self.s)["clips"][0]["id"],"三剪离场")
        self.s["event_frames"]={"关门":[1,2]}
        with self.assertRaises(ValueError):
            sequence.select(self.s)

    def test_style(self):
        for stage in self.s["stages"]:
            for o in stage["choices"]:
                o["look"]="冷"
        self.l["look"]="暖"
        self.assertEqual(sequence.select(self.s)["clips"][0]["id"],"三剪离场")
        self.edge["look_change"]="从暖色回忆回到大殿"
        self.assertEqual(sequence.select(self.s)["clips"][0]["id"],self.l["id"])

    def test_static(self):
        f=[dict(t=i/24,YDIF=0,hash=0) for i in range(24)]
        self.assertEqual(recheck.assess(f,0,24,24,False)["risk"],0)
        self.assertGreater(recheck.assess(f,0,24,24,True)["risk"],0)
        with self.assertRaisesRegex(ValueError,"PTS"):
            recheck.assess(f,0,24,25,True)

    def test_swap(self):
        self.l["moving"]=True
        obs={o["id"]:dict(risk=10 if o.get("moving") else 0,source=o["frames"],
                          movement_expected=o.get("moving",False),sha256="a"*64)
             for s in self.s["stages"] for o in s["choices"]}
        old=deepcopy(self.req)
        r=recheck.rerank(self.req,obs)
        self.assertEqual(old,self.req)
        self.assertTrue(r["changed"])
        self.assertTrue(r["pending"])
        book=recheck.experience(self.req,r)
        self.assertEqual(book["decision"],"待复看")
        obs[self.l["id"]]["sha256"]="b"*64
        self.assertNotEqual(book["case_id"],recheck.experience(self.req,r)["case_id"])

    def test_no_made_up_weight(self):
        for s in self.s["stages"]:
            for o in s["choices"]:
                o.pop("value",None)
        self.s.pop("weights")
        notes={o["id"]:dict(risk=0,source=o["frames"],movement_expected=False)
               for s in self.s["stages"] for o in s["choices"]}
        self.assertFalse(recheck.rerank({"study":self.s},notes)["changed"])

    def test_musical_arc(self):
        opt=lambda name,match:dict(asset=name,match=match)
        rows=[dict(window=[0,4],options=[opt("A",8),opt("B",7)]),
              dict(window=[4,8],options=[opt("B",12),opt("A",6)])]
        orig=deepcopy(rows)
        autoscore.arrangement(rows,{"scenes":[{},{}]})
        self.assertEqual(rows[0]["options"][0]["asset"],"B")
        autoscore.arrangement(orig,{"scenes":[{},{"reset":True}]})
        self.assertEqual(orig[0]["options"][0]["asset"],"A")

    def test_silence_resets(self):
        rows=[dict(window=[0,4],options=[dict(asset="a",match=8)]),
              dict(window=[5,8],options=[dict(asset="b",match=8),dict(asset="a",match=7)])]
        autoscore.arrangement(rows,{"scenes":[{},{}]})
        self.assertEqual(rows[1]["options"][0]["asset"],"b")
