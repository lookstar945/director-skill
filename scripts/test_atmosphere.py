"""Rain gate continuity across camera changes."""
from pathlib import Path
import unittest
import director,studio,framing,perspective,atmosphere


class Rain(unittest.TestCase):
    def setUp(self):
        self.p=director.read(Path(__file__).resolve().parents[1]/"assets/atmosphere.json")
        self.doc=self.p["previs"][0]
        self.m=self.p["shotmap"]
        self.e=self.m["layouts"]["城门"]["environment"]

    def check(self):
        return studio.snapshot(self.p)["review"]["previs"][0]["positions"]

    def test_timing(self):
        rows=self.check()
        self.assertEqual([r["at"] for r in rows],[0,3,5,8,10,15])
        frames=framing.simulate(next(perspective.boards(self.p)))["frames"]
        def fact(i,k):
            return frames[i]["environment"]["facts"][k]
        self.assertEqual([fact(i,"呼声") for i in (35,36,239)],["隔挡","直达","直达"])
        self.assertEqual([fact(i,"火光.倒影") for i in (95,96)],["可见","熄灭"])
        self.assertEqual([fact(i,"天光.信使.影向") for i in (0,239)],["画左","画右"])

    def test_light_revived(self):
        self.e["states"]["熄火"]["active"].append("火光")
        self.assertRaisesRegex(ValueError,"火光.守门人",self.check)

    def test_ear(self):
        self.e["listener"]="东灯灯芯"
        self.assertRaisesRegex(ValueError,"呼声",self.check)

    def test_pool(self):
        self.e["lights"]["火光"]["pool"]=[0,0,1,1]
        self.assertRaisesRegex(ValueError,"水外",self.check)

    def test_wind(self):
        self.doc["beats"][-1]["air"]["风向"]="画右"
        self.assertRaisesRegex(ValueError,"北望南.*风向",self.check)

    def test_ledger(self):
        self.m["shots"][-1]["before"]["灯候"]="燃烧"
        self.assertRaisesRegex(ValueError,"承接",self.check)

    def test_switch(self):
        self.doc["shots"][1]["env_switch"]=3.02
        self.assertRaisesRegex(ValueError,"落点",self.check)

    def test_text(self):
        self.doc["beats"][0]["air_proof"]="暖光已经消失"
        self.assertRaisesRegex(ValueError,"环境证据",self.check)

    def test_dependencies(self):
        jobs=self.p["jobs"]
        atmosphere.dependencies(jobs,self.m)
        self.assertIn("东望西",jobs["北望南"]["wait_for"])

    def test_lamp_jump(self):
        self.doc["points"]["火盆"]=self.m["layouts"]["城门"]["points"].pop("火盆")
        self.assertRaisesRegex(ValueError,"灯位",self.check)

    def test_override(self):
        self.doc["environment"]=self.e
        self.assertRaisesRegex(ValueError,"覆盖共享环境",self.check)

    def test_reflection(self):
        view=framing.project([0,0,5],[0,0,0],None,1,ortho_width=8,up=[0,1,0])
        def run(fn):
            return atmosphere.reflection([1,1,2],[0,0,2,2],view,fn)
        self.assertEqual(run(lambda a,b:False),"可见")
        self.assertEqual(run(lambda a,b:a[2]==0),"遮挡")
        self.assertEqual(run(lambda a,b:b[2]==0),"遮挡")
