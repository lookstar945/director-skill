import json
from pathlib import Path
import unittest
from copy import deepcopy

from framing import page, project, simulate


def read(name):
    return json.loads((Path(__file__).resolve().parents[1]/"assets"/(name+".json")).read_text(encoding='utf8'))


def base():
    return dict(format=[16,9],fps=10,points={"A":[-.3,0,1],"B":[.3,0,1]},
                shots=[dict(name="全",end=1,at=[0,-3,1],aim=[0,0,1],hfov=50)],
                beats=[dict(name="相遇",span=[0,1],show=["A","B"])])


class Camera(unittest.TestCase):
    def test_match(self):
        good=read("framing")
        bad=read("framing-drift")
        r=simulate(good)
        other=simulate(bad)
        self.assertFalse(r["issues"])
        self.assertEqual(len(r["frames"]),260)
        self.assertEqual(r["frames"][-1],other["frames"][-1])
        self.assertEqual(r["frames"][120],other["frames"][120])
        self.assertTrue(any("出画" in v["reason"] and v["from"]==7.85 and v["to"]==10.6
                            for v in other["issues"]))
        self.assertTrue(any("门心" in v["reason"] for v in other["issues"]))

    def test_aspect(self):
        d=base()
        d["points"]["A"][2]=2.1
        self.assertTrue(simulate(d)["issues"])
        d["format"]=[9,16]
        self.assertFalse(simulate(d)["issues"])

    def test_tilt(self):
        f=project([1,1,2],[3,1,0],50,1.5)
        self.assertEqual(f([3,1,0]),[.5,.5])
        self.assertIsNone(f([0,1,2]))
        self.assertLess(f([3,2,0])[0],.5)
        self.assertLess(f([3,1,1])[1],.5)

    def test_hidden(self):
        d=base()
        d["beats"][0].update(show=["A"],hide=["B"])
        self.assertTrue(simulate(d)["issues"])
        d["boxes"]=[dict(name="片墙",base=[.15,-1.5,0],size=[.12,.2,2])]
        self.assertFalse(simulate(d)["issues"])
        d["boxes"][0]["base"][0]=-.15
        self.assertTrue(any("被挡" in v["reason"] for v in simulate(d)["issues"]))

    def test_contact(self):
        d=base()
        d["points"]={"A":[0,0,1],"B":[0,1,1]}
        d["beats"][0]["contact"]=["A","B",.05]
        r=simulate(d)
        self.assertEqual(r["frames"][0]["uv"]["A"],r["frames"][0]["uv"]["B"])
        self.assertIn("接触",r["issues"][0]["reason"])

    def test_axis_after_insert(self):
        d=base()
        d["axes"]={"line":["A","B"]}
        first=d["shots"][0]
        d["shots"]+=[dict(first,end=2),dict(first,at=[0,3,1],end=3,axis="line")]
        first.update(axis="line")
        d["beats"][0].update(span=[0,3],order=[["A","B",.15]])
        r=simulate(d)
        self.assertEqual(len(r["issues"]),2)
        self.assertEqual([v["from"] for v in r["issues"]],[2,2])
        self.assertEqual([v["to"] for v in r["issues"]],[2.1,3])

    def test_collision_between_samples(self):
        d=base()
        d["shots"][0]["at"]=[[0,-.5,-3,1],[1,.5,-3,1]]
        d["boxes"]=[dict(name="柱",base=[.05,-3,0],size=[.02,.05,2])]
        self.assertTrue(any("穿入" in v["reason"] for v in simulate(d)["issues"]))

    def test_uncovered(self):
        d=base()
        d["beats"][0]["span"]=[0,.5]
        self.assertEqual(simulate(d)["issues"][0]["from"],.5)

    def test_bad_data(self):
        for patch in (dict(fps=False),dict(format=[1,0]),dict(safe=[.7,0,.6,1]),dict(axes={"a":["A","A"]}),
                      dict(points={"A":[1,0,1]}),dict(title=[])):
            with self.subTest(patch=patch),self.assertRaises(ValueError):
                simulate(dict(base(),**patch))
        for patch in (dict(end=.71),dict(axis="bad"),dict(at=[0,0,2]),dict(hfov=0),
                      dict(at=[[0,0,-3,1],[.25,0,-2,1],[1,0,-3,1]])):
            d=base()
            d["shots"][0].update(patch)
            with self.subTest(patch=patch),self.assertRaises(ValueError):
                simulate(d)

    def test_no_injection(self):
        d=base()
        d["shots"][0]["name"]="</script><img>"
        saved=deepcopy(d)
        self.assertNotIn("</script><img>",page([simulate(d)]))
        self.assertEqual(saved,d)
