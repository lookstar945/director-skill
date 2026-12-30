"""No provider calls or generated artwork. Test compiled requests and real handoffs."""
from unittest import TestCase
import test_visual_gate as f
import scene_color
import conductor
import color_compare


class Color(TestCase):
    do=f.Handoffs.do
    send=f.Handoffs.send
    start=f.Handoffs.start
    first=f.Handoffs.first
    review=f.Handoffs.review
    result=f.Handoffs.result

    def setUp(self):
        f.Handoffs.setUp(self)
        self.day=dict(基调="淡灰墙",光源="北窗漫射",暗部="保留灰布纹理",焦点="窗锁短亮边")
        self.night=dict(基调="青灰深夜",光源="街灯侧照",暗部="檐下能分清木纹",焦点="门锁一粒暖光",
                        avoid=["天空泛白","北窗漫射"])
        self.design["tones"]={"日":self.day,"夜":self.night}
        self.asset["tone"]="日"
        self.seen=dict(基调="浅灰屋面",光源="光从窗外入",暗部="灰袖上经线分明",焦点="铜锁边缘发亮")

    def test_still_expands_once_and_observes(self):
        self.asset.update(tone="夜",source="generate")
        from test_conductor import legacy_start
        with legacy_start():
            p=self.send(self.first(until="assets"),self.design)
        job=self.plan["jobs"]["street"]=dict(self.item,kind="image",route="builtin",reason="geography")
        for word in ["白天","{{design:光色_日}}","{{design:光色_夜}}天空 泛白","{{design:光色_夜}}"*2]:
            job["prompt"]=word
            self.assertRaises(ValueError,self.send,p,dict(plan=self.plan))
        job["prompt"]="街道。{{design:光色_夜}}"
        p=self.send(p,dict(plan=self.plan))
        h=self.send(self.do("confirm",ticket=p["ticket"],evidence="离线"),{})["host_job"]
        self.assertIn("青灰深夜。街灯侧照。檐下能分清木纹。门锁一粒暖光",h["prompt"])
        self.assertNotIn("天空泛白",h["prompt"])
        self.do("attach",key="street",ticket=h["ticket"],file=self.source.name,used={})
        p=self.do("next")
        result=dict(self.result(p),usable_for={"布局":"屋面可见"})
        self.assertRaises(ValueError,self.send,p,result)
        self.assertRaises(ValueError,self.send,p,dict(result,color_seen=self.night))
        self.assertEqual(self.send(p,dict(result,color_seen=dict(基调="深蓝屋顶",光源="侧墙挂灯",
                            暗部="椽条可辨",焦点="锁孔反射橙光")))["task"],"done")

    def test_cross_light_and_plain_adapter(self):
        p=self.review()
        p=self.send(p,dict(self.result(p),usable_for={"布局":"屋面可见"},color_seen=self.seen))
        self.assertEqual(p["approved"]["street"]["color_seen"],self.seen)
        v=self.shots["shots"]["v"]
        v.update(refs=["street"],uses={"street":["布局"]},tone="夜")
        self.assertRaisesRegex(ValueError,"relight",self.send,p,self.shots)
        v["relight"]={"street":"窗沿只剩细窄反光"}
        p=self.send(p,self.shots)
        self.plan["adapters"]["cam"]=dict(driver="agent",kind="video",model="offline",mode="reference",
                                        prompt_format="plain",images=1,native=False,durations=[8])
        job=self.plan["jobs"]["v"]=dict(kind="video",route="cam",seconds=8,native=False,handles=[0,0],
                            refs={"@图片1":"street"},beats=[dict(action=6,hold=2)])
        job["prompt"]="【参考素材】\n@图片1 只用布局\n【整体设定】\n{{design:光色_夜}}\n【逐镜演绎】\n镜1｜0–8秒 低机位从街边经过。"
        self.assertRaisesRegex(ValueError,"布光",self.send,p,dict(plan=self.plan))
        job["prompt"]+="窗沿只剩细窄反光。"
        p=self.send(p,dict(plan=self.plan))
        self.assertIn("街灯侧照",p["job"]["prompt"])
        self.assertNotIn("北窗漫射",p["job"]["prompt"])
        self.assertNotIn("【整体设定】",p["job"]["prompt"])

    def test_cut_and_time(self):
        data=dict(profile=self.night,compare={"key":"prev"})
        seen=dict(self.seen,入镜="0秒 灯从左边入画",中段="4秒 伞遮去半边灯",出镜="7秒 灯罩出框")
        verify=lambda:scene_color.check_review(data,seen,True,conductor.observations,8)
        self.assertRaises(ValueError,verify)
        seen["同场对照"]="灰袖的亮面与前镜同侧"
        verify()
        seen["出镜"]="8秒 末帧"
        self.assertRaises(ValueError,verify)

    def test_strict_coverage(self):
        p=self.first()
        del self.asset["tone"]
        self.assertRaisesRegex(ValueError,"tone",self.send,p,self.design)

    def test_patch_changes_not_full_screen_average(self):
        def sample(left,right):
            raw=(bytes(left)*48+bytes(right)*48)*54
            return {"数值":color_compare.measure(raw,[0,0,.5,1])}
        a=sample((30,30,30),(255,255,255))
        b=sample((30,30,30),(0,0,0))
        self.assertEqual(a,b)
        c=sample((35,35,60),(0,0,0))
        delta=color_compare.compare(a,c)["待查减参考"]
        self.assertEqual(delta["蓝减绿"],25)
        self.assertGreater(delta["亮度P50"],0)
        self.assertRaises(ValueError,color_compare.measure,bytes(96*54*3),[0,0,.01,.01])
