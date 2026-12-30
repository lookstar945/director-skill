"""Offline counterexamples for shot-local timing, not a model benchmark."""
from unittest import TestCase
from unittest.mock import patch
import director
import director_worker as worker
import test_visual_gate as fixture
from production_plan import compile_plan


class ShotRead(TestCase):
    do=fixture.Handoffs.do
    send=fixture.Handoffs.send
    first=fixture.Handoffs.first
    start=fixture.Handoffs.start
    approve=fixture.Handoffs.approve
    review=fixture.Handoffs.review

    def setUp(self):
        fixture.Handoffs.setUp(self)
        self.rows=[dict(beats=1,eye="手停在玻璃后",change="露出旧缺角"),
                   dict(beats=1,eye="看向票根",change="手伸回去")]
        self.shots["shots"]["v"].update(coverage=self.rows,action="她看向票根把手伸回去",camera="固定侧拍")
        self.cap=dict(driver="agent",kind="video",model="offline",mode="text",
                      native=False,durations=[8],prompt_format="plain")
        self.plan["adapters"]["cam"]=self.cap
        self.job=dict(kind="video",route="cam",native=False,seconds=8,handles=[0,0],
                      beats=[dict(action=3,read=1),dict(action=2,hold=1)])
        self.text="【逐镜演绎】\n镜1｜0–{t}秒 手停在玻璃后，露出旧缺角。\n镜2｜{t}–8秒 看向票根，手伸回去。"

    def compile(self,t=5):
        src=dict(version=1,jobs={"v":dict(self.job,coverage=self.rows,prompt=self.text.format(t=t))})
        return compile_plan(src,{"cam":self.cap})[0]["jobs"]["v"]

    def test_local_overload(self):
        self.assertRaisesRegex(ValueError,"镜1.*差 2 秒",self.compile,2)
        self.assertRaisesRegex(ValueError,"镜2.*差 1 秒",self.compile,6)
        self.assertEqual(self.compile()["spans"],[[0,4],[5,8]])
        self.job["handles"]=[.5,.5]
        self.assertRaisesRegex(ValueError,"剪余",self.compile)
        self.assertEqual(self.compile(4.5)["spans"],[[.5,4.5],[4.5,7.5]])

    def test_wrong_shot_and_capacity(self):
        self.cap["max_shots"]=1
        self.assertRaisesRegex(ValueError,"允许镜数",self.compile)
        del self.cap["max_shots"]
        self.text=self.text.replace("露出旧缺角","错位").replace("看向票根","露出旧缺角，看向票根")
        self.assertRaisesRegex(ValueError,"错镜",self.compile)
        self.rows[0]["beats"]=2
        self.assertRaisesRegex(ValueError,"分配",self.compile)

    def test_spoken_line_in_wrong_camera(self):
        import shot_read
        from production_plan import time_cost
        self.job["beats"][0]["line"]="别走"
        self.assertRaisesRegex(ValueError,"现场台词",shot_read.schedule,"v",dict(self.job,coverage=self.rows),
                               self.text.format(t=4)+"别走",time_cost)

    def test_managed_delivery_and_review(self):
        p=self.send(self.approve(self.review()),self.shots)
        self.plan["jobs"]["v"]=self.job
        self.job["prompt"]=self.text.format(t=2)
        self.assertRaisesRegex(ValueError,"镜1",self.send,p,dict(plan=self.plan))
        self.assertEqual(self.do("next")["ticket"],p["ticket"])
        self.job["prompt"]=self.text.format(t=5)
        p=self.send(p,dict(plan=self.plan))
        self.assertEqual(p["job"]["spans"],[[0,4],[5,8]])
        import test_conductor
        self.assertRaises(ValueError,self.do,"confirm",ticket=p["ticket"],evidence="不可跳过复核")
        self.assertRaises(ValueError,self.send,p,{})
        p=test_conductor.preflight(self,p)
        self.assertEqual(p["task"],"authorize")
        h=self.send(self.do("confirm",ticket=p["ticket"],evidence="模拟"),{})["host_job"]
        self.assertNotIn("coverage",h)
        (self.base/"take.marker").write_bytes(b"fixture")
        self.do("attach",key="v",ticket=h["ticket"],file="take.marker",used={})
        p=self.do("next")
        res=dict(accept=True,note="模拟",sha256=p["record"]["sha256"])
        self.assertRaisesRegex(ValueError,"逐镜观察",self.send,p,res)
        res["coverage_seen"]=[{"in":0,"out":4.9,"first":"柜台下两只手","result":"纸角从指下滑出"},
                              {"in":4,"out":8,"first":"视线向左下","result":"手掌反向越过栏杆"}]
        self.assertRaisesRegex(ValueError,"重叠",self.send,p,res)
        res["coverage_seen"][1]["in"]=5
        p=self.send(p,res)
        self.assertEqual(p["approved"]["v"]["coverage_seen"],res["coverage_seen"])

    def test_critic_must_address_the_selected_cut(self):
        self.approve(self.review())
        def check(cut):
            r=dict(quote="固定侧拍",alternative="看不清票角",reason="停留后才抽手",
                   cue="露出旧缺角",cut=cut,fallback="锁住机位只移开拇指")
            with patch.object(worker,"call",side_effect=[self.shots,dict(accept=True,note="测试",readings={"v":r})]):
                return worker.drive(director.execute,self.base,steps=1)
        self.assertRaisesRegex(ValueError,"简化拍法",check,2)
        self.assertEqual(check(1)["completed"],["shots"])
