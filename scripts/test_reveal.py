from unittest import TestCase
from unittest.mock import patch
import director
import conductor as c
import director_worker as worker
import reveal
import test_visual_gate as fixture


class Reveal(TestCase):
    setUp=fixture.Handoffs.setUp
    do=fixture.Handoffs.do
    send=fixture.Handoffs.send
    first=fixture.Handoffs.first
    start=fixture.Handoffs.start
    approve=fixture.Handoffs.approve
    review=fixture.Handoffs.review

    def scene(self):
        p=self.approve(self.review())
        self.fx=dict(goal="认出伞后放弃关门",form="伞停住",miss="手先松开",
                     lead="食指悬在按键上",signal="歪斜铜线显出来",tail="门仍敞开",
                     staging=dict(light="侧光照亮补片",move="伞沿滑出遮挡",choice="食指收回",min_read=1.2))
        self.shots["shots"]["v"].update(action="食指收回",camera="伞沿滑出遮挡，侧光照亮补片",effect=self.fx)
        self.body="镜1｜0–2秒 食指悬在按键上。\n镜2｜2–5秒 伞沿滑出遮挡，侧光照亮补片，歪斜铜线显出来。伞停住。\n镜3｜5–8秒 食指收回，门仍敞开。"
        self.proof=dict(met=True,form_seen="伞尖停在竖框旁",signal_seen="线迹有暖边",countercheck="松手在光斑之后",
                        sequence=["0.6秒 指头在按钮上方","3.3秒 两长一短的线","7秒 手离开按钮"],visible=[3.1,4.6],
                        staging_seen=dict(light="补布变暖",move="线头越过框边",choice="指节弯回",misread="键帽没有下沉"))
        return p

    def test_edit_handoff(self):
        p=self.scene()
        p=self.send(p,self.shots)
        self.plan["adapters"]["cam"]=dict(driver="agent",kind="video",model="offline",mode="text",native=False,durations=[8])
        self.plan["jobs"]["v"]=dict(kind="video",route="cam",seconds=8,native=False,handles=[0,0],
                          beats=[dict(action=6,hold=2)],prompt="【逐镜演绎】\n"+self.body)
        p=self.send(p,dict(plan=self.plan))
        import test_conductor
        p=test_conductor.preflight(self,p)
        h=self.send(self.do("confirm",ticket=p["ticket"],evidence="模拟"),{})["host_job"]
        (self.base/"take.marker").write_bytes(b"offline")
        self.do("attach",key="v",ticket=h["ticket"],file="take.marker",used={})
        p=self.do("next")
        r=dict(accept=True,sha256=p["record"]["sha256"],note="模拟",effect=self.proof)
        self.assertRaisesRegex(ValueError,"可辨",self.send,p,dict(r,effect=dict(self.proof,visible=[3.1,3.5])))
        p=self.send(p,r)
        edit=dict(target=6,story=["辨认"],clips=[dict(id="a",asset="v",src=[0,6],events=[["辨认",3,4]])])
        self.assertRaisesRegex(ValueError,"剪掉",self.send,p,dict(edit=edit))
        self.assertEqual(self.do("next")["ticket"],p["ticket"])
        edit.update(target=8)
        edit["clips"][0]["src"]=[0,8]
        self.assertEqual(self.send(p,dict(edit=edit))["task"],"render")

    def test_wrong_timing_and_adapter_loss(self):
        self.scene()
        def check(body):
            c.check_cues("v",{"effect":self.fx},dict(kind="video",seconds=8,prompt=body),{"v":body})
        check(self.body)
        for bad in [self.body.replace("侧光照亮补片","灯灭"),"镜1｜0–8秒 食指收回"+self.body,
                    self.body.replace("0–2","0–7").replace("2–5","7–7.5").replace("5–8","7.5–8")]:
            self.assertRaises(ValueError,check,bad)
        self.fx["staging"]["min_read"]=True
        self.assertRaises(ValueError,c.validate_effects,self.shots["shots"],{},"video")

    def test_cutaway_and_dissolve(self):
        self.scene()
        def edit(items):
            reveal.protect(dict(shots=self.shots),{"v":{"effect":self.proof}},dict(clips=items))
        a,b,d=[dict(asset="v",src=s) for s in [[0,2],[2,5],[5,8]]]
        edit([a,b,dict(asset="cutaway",src=[0,1]),d])
        self.assertRaises(ValueError,edit,[b,a,d])
        self.assertRaises(ValueError,edit,[a,b,dict(d,transition=dict(type="dissolve",duration=.8))])
        self.assertRaises(ValueError,edit,[a,dict(b,src=[2,4]),dict(b,src=[4,5]),d])

    def test_text_review_must_ground_objection(self):
        p=self.scene()
        def run(reading):
            with patch.object(worker,"call",side_effect=[self.shots,dict(accept=True,note="测试",readings={"v":reading})]):
                return worker.drive(director.execute,self.base,steps=1)
        reading=dict(quote="看见乘客",alternative="键帽卡住",reason="松手发生在线迹显露之后")
        self.assertRaises(ValueError,run,reading)
        self.assertEqual(self.do("next")["ticket"],p["ticket"])
        self.assertEqual(run(dict(reading,quote="食指收回"))["completed"],["shots"])
