"""No providers or generated media. Test geometric invariants and handoff failures."""
from pathlib import Path
from copy import deepcopy
import math
import unittest
import director, studio, framing, perspective, conform


def sample():
    return dict(fps=10,format=[16,9],points=dict(a=[-.5,0,0],b=[.5,0,0]),
                rulers=dict(A=dict(base="a",meters=1.6),B=dict(base="b",meters=2)),
                shots=[dict(name="S",at=[0,-6,1],aim=[0,0,1],hfov=64,end=2)],
                beats=[dict(name="pair",span=[0,2],compare=[dict(a="A",b="B",bounds=[.6,.95])])])


class Optics(unittest.TestCase):
    def setUp(self):
        self.d=sample()
        self.b=self.d["beats"][0]
        self.sh=self.d["shots"][0]
        self.c=self.b["compare"][0]

    def first(self):
        return framing.simulate(self.d)["frames"][0]["projection"][0]

    def test_zoom_does_not_correct_distance(self):
        self.d["points"]["a"][1]=-2
        self.sh["hfov"]=[60,78]
        r=framing.simulate(self.d)
        self.assertTrue(r["issues"])
        for f in r["frames"]:
            self.assertAlmostEqual(f["projection"][0]["screen"],1.2)
        self.assertNotEqual(r["frames"][0]["projection"][0]["span"],r["frames"][-1]["projection"][0]["span"])

    def test_receding_camera(self):
        self.d["points"]["a"][1]=-2
        self.sh["at"]=[0,-20,1]
        self.assertAlmostEqual(self.first()["screen"],.8*20/18)

    def test_orthographic(self):
        del self.sh["hfov"]
        self.sh["ortho_width"]=5
        self.d["points"]["a"][1]=-2
        self.assertAlmostEqual(self.first()["screen"],.8)
        self.sh["hfov"]=50
        with self.assertRaises(ValueError):self.first()

    def test_tilt(self):
        self.sh["at"]=[0,-6,4]
        self.sh["aim"]=[0,0,1]
        # Endpoint projection on a pitched camera, not Euclidean range to the base.
        self.assertAlmostEqual(self.first()["screen"],.8*(36+3*2)/(36+3*2.4))

    def test_orbit(self):
        at=perspective.orbit(dict(center=[3,4],radius=5,azimuth=[0,180],height=[1,4]),2,6)
        self.assertAlmostEqual(at(4)[0],8)
        self.assertAlmostEqual(at(4)[1],4)
        self.assertEqual(at(4)[2],2.5)
        self.assertTrue(all(abs(math.dist(at(i/10)[:2],[3,4])-5)<1e-7 for i in range(20,61)))

    def test_mid_shot(self):
        self.d["points"]["a"]=[[0,-.5,0,0],[1,-.5,-2,0],[2,-.5,0,0]]
        r=framing.simulate(self.d)
        self.assertTrue(0<r["issues"][0]["from"]<r["issues"][0]["to"]<2)

    def test_overlap(self):
        self.d["points"]["a"]=[.49,0,0]
        self.c["gap"]=.1
        self.assertIn("间距",framing.simulate(self.d)["issues"][0]["reason"])

    def test_screen_order_at_minimum_gap(self):
        self.sh.pop("hfov")
        self.sh["ortho_width"]=10
        self.b.update(show=["a","b"],order=[["a","b",.1]])
        for x,alarm in ((.5,False),(.49999,True),(-1,True)):
            self.d["points"]["b"][0]=x
            frames=framing.simulate(self.d)["frames"]
            self.assertTrue(all(bool(f["errors"])==alarm for f in frames))

    def test_top_separate(self):
        self.d["points"]["a"]=[-.5,0,.5]
        self.b.update(show=["A·端","B·端"],above=[["B·端","A·端",.01]])
        self.assertAlmostEqual(self.first()["screen"],.8)
        self.assertIn("上下",framing.simulate(self.d)["issues"][0]["reason"])

    def test_sloped_prop(self):
        self.d["rulers"]["A"]["direction"]=[1,0,1]
        self.c["axis"]="length"
        self.assertAlmostEqual(self.first()["screen"],.8)
        self.c["axis"]="y"
        self.assertAlmostEqual(self.first()["screen"],.8/math.sqrt(2))

    def test_wrong_tip(self):
        self.d["points"]["tip"]=[-.5,0,1.9]
        self.d["rulers"]["A"]["tip"]="tip"
        self.assertIn("真实距离",framing.simulate(self.d)["issues"][0]["reason"])

    def test_masked(self):
        self.d["boxes"]=[dict(name="屏",base=[-.25,-3,0],size=[.1,.1,2])]
        report=framing.simulate(self.d)
        self.assertFalse(self.first_if_present(report))
        self.assertIn("挡",report["issues"][0]["reason"])

    @staticmethod
    def first_if_present(report):
        return report["frames"][0]["projection"]

    def test_missing_endpoint_not_numeric(self):
        self.sh["hfov"]=15
        r=framing.simulate(self.d)
        self.assertFalse(r["frames"][0]["projection"])
        self.assertIn("越界",r["issues"][0]["reason"])

    def test_unknown_world_unit(self):
        self.d["dimensions"]=dict(unit="格",sizes={"人":8})
        self.d["rulers"]["A"]=dict(base="a",size="人")
        with self.assertRaises(ValueError):self.first()
        self.d["unit_meters"]=.2
        self.assertAlmostEqual(self.first()["screen"],.8)


class Integration(unittest.TestCase):
    def setUp(self):
        self.p=director.read(Path(__file__).resolve().parents[1]/"assets/perspective.json")
        self.scene=self.p["previs"][0]

    def run_plan(self):
        return director.compile_plan(self.p,director.routes(self.p))[0]

    def test_public_snapshot(self):
        original=deepcopy(self.p)
        report=studio.snapshot(self.p)["review"]["previs"][0]
        self.assertEqual(report["samples"],240)
        self.assertFalse(report["issues"])
        self.assertLess(max(c["high"] for c in report["comparisons"]),.88)
        self.assertEqual(self.p,original)
        prompt=director.execute("plan",plan=self.p)["hall"]["request"]["prompt"]
        self.assertNotIn("previs",prompt)
        self.assertIn("小远穿鞋站高178厘米",prompt)

    def test_flip(self):
        self.scene["shots"][1]["at"]=[0,-7,1.15]
        with self.assertRaisesRegex(ValueError,"S2 4.6"):self.run_plan()

    def test_wrong_cut(self):
        self.scene["shots"][0]["end"]=2.9
        with self.assertRaisesRegex(ValueError,"切换时间"):self.run_plan()

    def test_missing_proof(self):
        self.scene["beats"][1].pop("proof")
        with self.assertRaisesRegex(ValueError,"证据"):self.run_plan()

    def test_wrong_size(self):
        self.scene["rulers"]["人高"]["size"]="牛头含角站高"
        with self.assertRaisesRegex(ValueError,"尺寸对象"):self.run_plan()

    def test_wrong_prompt(self):
        self.scene["shots"][1]["cue"]="贴地后退"
        with self.assertRaisesRegex(ValueError,"未落到"):self.run_plan()

    def test_wrong_aspect(self):
        self.p["edit"]["size"]=[720,1280]
        with self.assertRaisesRegex(ValueError,"画幅"):self.run_plan()

    def test_measure_perspective(self):
        import dimensions
        row=dict(pair="身高",frame="模拟端点",comparable=True,axis="y",basis="同取景，前进终点",
                 a=[292,383],b=[273,377],tolerance=.03)
        sizes=dimensions.calculate(self.p["dimensions"])
        self.assertEqual(dimensions.measure(sizes,[row])[0]["status"],"复查")
        row["projection"]=dict(shot="S2",at=5.95)
        self.assertEqual(dimensions.measure(sizes,[row],self.p)[0]["status"],"容差内")
        row["projection"]["at"]=6
        with self.assertRaisesRegex(ValueError,"不属该镜"):dimensions.measure(sizes,[row],self.p)
        row["comparable"]=False
        row["reason"]="严重遮挡"
        self.assertEqual(dimensions.measure(sizes,[row],self.p)[0]["status"],"未核")

    def test_version(self):
        old=conform.resolve(self.run_plan())
        self.scene["shots"][0]["hfov"]=56
        self.assertNotEqual(old,conform.resolve(self.run_plan()))
