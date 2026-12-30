"""Tests of shared geometry and independent view measurements."""
from pathlib import Path
from copy import deepcopy
import unittest
import director,framing,studio,perspective


class Gate(unittest.TestCase):
    def setUp(self):
        self.p=director.read(Path(__file__).resolve().parents[1]/"assets/multiview.json")
        self.doc=self.p["previs"][0]
        self.cams=self.doc["shots"]
        self.sm=self.p["shotmap"]
        self.survey=self.doc["survey"]
        self.layout=self.sm["layouts"]["城门"]

    def check(self):
        return studio.snapshot(self.p)["review"]["previs"][0]

    def test_same_world(self):
        old=deepcopy(self.p)
        r=self.check()
        self.assertEqual(old,self.p)
        views=r["positions"]
        self.assertEqual(views[0]["blocked"]["守门人"],["石屏"])
        self.assertIn("守门人",views[1]["visible"])
        self.assertEqual(views[1]["at"],3)
        self.assertLess(views[0]["visible"]["西柱铜钉"][0],.5)
        self.assertGreater(views[-1]["visible"]["西柱铜钉"][0],.5)
        self.assertAlmostEqual(r["survey"][0]["meters"],0)
        self.assertAlmostEqual(r["survey"][1]["xyz"][2],2.1,places=3)

    def test_true_vertical(self):
        p=framing.project([0,0,8],[0,0,0],90,1,up=[0,1,0])
        self.assertEqual(p([0,0,9]),None)
        self.assertLess(p([0,1,0])[1],.5)
        self.assertGreater(p([1,0,0])[0],.5)

    def test_need_up(self):
        self.cams[2].pop("up")
        self.assertRaisesRegex(ValueError,"平行",self.check)

    def test_parallel_rays(self):
        p=framing.project([0,0,8],[0,0,0],None,1,8,[0,1,0])
        self.assertEqual(p.origin([2,3,0]),[2,3,8])
        self.assertEqual(p([2,3,0]),p([2,3,6]))

    def test_wrong_wall(self):
        self.doc["beats"][0]["behind"]["守门人"]="断基"
        self.assertRaisesRegex(ValueError,"遮挡",self.check)

    def test_old_wall_does_not_return(self):
        self.layout["boxes"][0]["stages"].append("破口")
        self.assertRaisesRegex(ValueError,"被挡",self.check)

    def test_early_break(self):
        self.cams[0]["switch"]=2
        self.assertRaisesRegex(ValueError,"入画|遮挡",self.check)

    def test_missing_switch(self):
        del self.cams[0]["switch"]
        self.assertRaisesRegex(ValueError,"落点",self.check)

    def test_mirror(self):
        self.doc["beats"][-1]["order"]=[["西柱铜钉","东灯灯芯",.2]]
        self.assertRaisesRegex(ValueError,"左右",self.check)

    def test_wrong_script(self):
        job=self.p["jobs"]["北望南"]
        job["prompt"]=job["prompt"].replace("西柱铜钉在画右","西柱铜钉在画左")
        self.assertRaisesRegex(ValueError,"空间关系证据",self.check)

    def test_no_landmark_override(self):
        self.doc["points"]["西柱铜钉"]=[2,0,1.6]
        self.assertRaisesRegex(ValueError,"固定点",self.check)

    def test_cannot_walk_through_wall(self):
        self.doc["points"]["守门人"]=[[0,0,2,1.6],[1,0,-2,1.6],[2,0,2,1.6],[20,0,2,1.6]]
        r=framing.simulate(next(perspective.boards(self.p)))
        self.assertTrue(any("路径穿入石屏" in i["reason"] for i in r["issues"]))

    def test_shared_axis_across_split_previs(self):
        self.doc.pop("survey")
        self.doc["axes"]={"守望":["东灯灯芯","守门人"]}
        for cam in self.cams[:2]:
            cam["axis"]="守望"
        after=deepcopy(self.doc)
        after["shots"]=after["shots"][1:]
        for cam in after["shots"]:
            cam["end"]-=5
        after["beats"]=after["beats"][2:]
        for beat in after["beats"]:
            beat["span"]=[t-5 for t in beat["span"]]
        after["points"]["信使"]=self.doc["points"]["信使"][-1][1:]
        self.doc["shots"]=self.cams[:1]
        self.doc["beats"]=self.doc["beats"][:2]
        self.doc["points"]["信使"][-1][0]=5
        self.p["previs"].insert(0,after)
        with self.assertRaisesRegex(ValueError,"换侧"):
            self.check()
        after["axes"]["守望"][0]="信使"
        self.check()

    def test_no_silent_relocation(self):
        second=deepcopy(self.doc)
        second["shots"]=second["shots"][-1:]
        second["shots"][0]["end"]=5
        second["points"]["信使"]=[1,-1,1.6]
        self.doc["shots"].pop()
        self.doc["points"]["信使"][-1][0]=15
        self.p["previs"].append(second)
        self.assertRaisesRegex(ValueError,"回场位置跳变",list,perspective.boards(self.p))

    def test_bad_observation(self):
        self.survey["东灯顶"]["views"][-1]["uv"]=[.395,.44444]
        self.assertRaisesRegex(ValueError,"多视角不一致",self.check)

    def test_degenerate_view(self):
        self.survey.pop("西柱铜钉")
        self.survey["东灯顶"]["views"]=self.survey["东灯顶"]["views"][:2]
        self.cams[1]["at"]=self.cams[0]["at"]
        views=self.survey["东灯顶"]["views"]
        views[1]["uv"]=views[0]["uv"]
        self.assertRaisesRegex(ValueError,"共线",self.check)

    def test_blocked_measurement(self):
        self.layout["points"]["守门人位置"]=[0,2,1.6]
        self.survey["守门人位置"]=self.survey["西柱铜钉"]
        self.assertRaisesRegex(ValueError,"地标被挡",self.check)

    def test_moving_cover(self):
        doc=dict(fps=10,format=[16,9],points={"前人":[[0,0,0,1.6],[1,2,0,1.6]],"后人":[0,2,1.6]},
                 boxes=[dict(name="前人身体",follow="前人",base=[0,0,-1.6],size=[.8,.5,1.8])],
                 walkers=["前人"],shots=[dict(name="横移",end=1,at=[0,-6,1.6],aim=[0,0,1.6],hfov=60)],
                 beats=[dict(name="前人穿场",span=[0,1],show=["前人"])])
        report=framing.simulate(doc)
        self.assertFalse(report["issues"])
        self.assertEqual(report["frames"][0]["blocked"]["后人"],["前人身体"])
        self.assertFalse(report["frames"][-1]["blocked"]["后人"])
        self.assertAlmostEqual(report["frames"][-1]["moving"]["前人身体"][0],1.8)

    def test_missing_board(self):
        del self.p["previs"]
        self.assertRaisesRegex(ValueError,"空间布局",self.check)
