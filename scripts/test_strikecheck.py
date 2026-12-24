"""Regression cases for visible outcomes, shared props and durable scars."""
from pathlib import Path
import unittest
import director
import scalecheck
import strikecheck

ROOT=Path(__file__).resolve().parents[1]


class StrikeTests(unittest.TestCase):
    def setUp(self):
        self.p=director.read(ROOT/"assets"/"impact.json")
        self.m=self.p["shotmap"]
        self.r=self.m["impacts"]["雷"]
        self.a,self.s,self.t=self.m["shots"]
        self.meet,self.result=self.s["ensemble"]["events"]

    def runplan(self):
        return director.execute("plan",plan=self.p)

    def reject(self,message):
        self.assertRaisesRegex(ValueError,message,self.runplan)

    def test_compatible(self):
        original=self.runplan()
        del self.m["impacts"]
        for shot in (self.a,self.s):
            shot.pop("ensemble")
        self.s.pop("damage")
        self.assertEqual(original,self.runplan())

    def test_lost_all_events(self):
        for s in (self.a,self.s):
            s.pop("ensemble")
        self.reject("未找到交锋")

    def test_hit_instead(self):
        self.meet["outcome"]="hit"
        self.reject("预期结果")

    def test_no_path(self):
        del self.r["via"]
        self.reject("改道路径")

    def test_path_after_result(self):
        self.r["via"]="沈砚垂下木棍"
        self.reject("先后矛盾")

    def test_went_nowhere(self):
        self.r["receiver"]="船婆"
        self.reject("改道终点")

    def test_friendly_fire(self):
        self.r["receiver"]="舵手"
        self.reject("误中")

    def test_no_proof_of_safety(self):
        self.s["before"].pop("舵手伤势")
        self.reject("缺现场或前态")

    def test_hidden_injury(self):
        self.s["after"]["舵手伤势"]="伤"
        self.reject("保护对象受损")

    def test_missing_anchor(self):
        self.s["visible"].remove("旧铜锚")
        self.reject("落点未入画")

    def test_wrong_object(self):
        self.r["receiver"]="船尾"
        self.reject("未点明落点")

    def test_wrong_state(self):
        self.r["damage"]="铜铃"
        self.reject("破坏记录")

    def test_trace_restored(self):
        self.p["jobs"]["echo"]["prompt"]=self.p["jobs"]["echo"]["prompt"].replace("锚爪缺了半边","锚爪完好")
        self.reject("痕迹未继承")

    def test_missing_state(self):
        self.t["before"].pop("锚身")
        self.reject("起始状态")

    def test_unmentioned_prop(self):
        self.meet["props"]=["长刀"]
        self.reject("独占道具未入正文")

    def test_simultaneous_users(self):
        self.p=director.read(ROOT/"assets"/"ensemble.json")
        events=self.p["shotmap"]["shots"][5]["ensemble"]["events"]
        x,y=events[1:3]
        x["use"]={"阿澜":["右手"]}
        x["props"]=y["props"]=["闸柄"]
        self.reject("同一道具同时")

    def test_adjacent_windows(self):
        self.result["props"]=self.meet["props"]
        self.runplan()

    def test_two_scars_same_object(self):
        shots=[
            dict(id="一",lane="夜",visible=["门"],before={"轴":"好"},after={"轴":"坏"},
                 damage={"门":{"state":"轴","trace":"断轴"}}),
            dict(id="二",lane="夜",visible=["门"],before={"轴":"坏","板":"好"},after={"板":"坏"},
                 damage={"门":{"state":"板","trace":"裂板"}}),
            dict(id="三",lane="夜",visible=["门"],before={"轴":"坏","板":"坏"})]
        bodies={"一":"断轴","二":"断轴裂板","三":"裂板"}
        self.assertRaisesRegex(ValueError,"痕迹未继承",scalecheck.traces,shots,bodies)
        bodies["三"]="断轴裂板"
        scalecheck.traces(shots,bodies)

    def branch(self,mode,receiver,damage=False):
        chain=[(0,dict(phase="ready",proof="挥剑")),(0,dict(phase="meet",proof="交锋",outcome=mode,to="守卫")),
               (1,dict(proof=receiver+"留下白线"))]
        rule=dict(outcome=mode,receiver=receiver)
        if mode=="redirect":
            rule.update(via_shot="甲",via="折向左侧")
        shots=[dict(id="甲",lane="夜"),dict(id="乙",lane="夜",visible=["盾","守卫"])]
        if damage:
            shots[1]["damage"]={"守卫":{}}
        strikecheck.validate({"剑":rule},{"剑":chain},shots,{"甲":"挥剑交锋折向左侧","乙":receiver+"留下白线"})

    def test_results(self):
        for mode,receiver in [("block","盾"),("hit","守卫"),("cancel","消散"),("dodge","空处"),("redirect","盾")]:
            with self.subTest(mode=mode):
                self.branch(mode,receiver)

    def test_false_hit(self):
        self.assertRaisesRegex(ValueError,"正中须",self.branch,"hit","盾")

    def test_miss_injury(self):
        for mode,receiver in [("cancel","消散"),("dodge","空处")]:
            self.assertRaisesRegex(ValueError,"对手受损",self.branch,mode,receiver,True)


class ImpactScaleTests(unittest.TestCase):
    def profile(self,mode,action,trace="浮桥断成两截",to="浮桥"):
        phrases={"pass":["巨鲸逼近","擦过塔顶",action,"波浪退去"],
                 "fall":["甲片开裂","甲片滑落",action,"水花落回"]}[mode]
        steps=[dict(phase=p,shot="甲",proof=w,at=i+1)
               for i,(p,w) in enumerate(zip(scalecheck.PHASES[mode],phrases))]
        shot=dict(id="甲",job="港",lane="夜",scene="港",seconds=6,visible=["巨鲸","浮桥"],
                  scale={"巨鲸":dict(mark="鳞纹",proof=phrases[0],view="part")},
                  before={"桥":"完整"},after={"桥":"两截"},damage={"浮桥":dict(state="桥",trace=trace)})
        rule=dict(mode=mode,by="巨鲸",to=to,damage=True,steps=steps)
        scale=dict(subjects={"巨鲸":{"marks":["鳞纹"]}},events={"折断":rule})
        scalecheck.validate({"jobs":{"港":dict(seconds=6,handles=[.5,.5])}},
                            dict(shots=[shot],scale=scale),{"甲":"鳞纹，"+"，".join(phrases)})

    def test_pass(self):
        self.profile("pass","尾浪扑上岸，浮桥断成两截")

    def test_fall(self):
        self.profile("fall","甲片落在桥心，浮桥断成两截")

    def test_premature_damage(self):
        self.assertRaisesRegex(ValueError,"痕迹早于作用",self.profile,"fall","甲片落在桥心","甲片开裂")

    def test_unseen_wave_target(self):
        self.assertRaisesRegex(ValueError,"未登记破坏",self.profile,"pass","尾浪扑上岸，浮桥断成两截",to="塔")
