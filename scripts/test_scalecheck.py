"""Synthetic staging tests. No network, generation or image inference."""
import unittest
from pathlib import Path
import director
import scalecheck


class ScaleTest(unittest.TestCase):
    def setUp(self):
        self.p=director.read(Path(__file__).resolve().parents[1]/"assets"/"colossus.json")
        self.m=self.p["shotmap"]
        self.s=self.m["shots"]
        self.b=self.m["scale"]
        self.e=self.b["events"]["压断"]
        self.steps=self.e["steps"]
        self.full=self.s[1]["scale"]["潮母"]
        self.f=self.full["fit"]

    def compile(self):
        return director.execute("plan",plan=self.p)

    def reject(self,why):
        with self.assertRaisesRegex(ValueError,why):
            self.compile()

    def test_transport_unchanged(self):
        expected=self.compile()
        self.m.pop("scale")
        for s in self.s:
            s.pop("scale")
            s.pop("damage",None)
        self.assertEqual(expected,self.compile())

    def test_missing_rules(self):
        del self.m["scale"]
        self.reject("缺尺度主体")

    def test_missing_subject(self):
        del self.s[3]["scale"]
        self.reject("可见主体")

    def test_type(self):
        self.full["view"]="part"
        self.reject("局部")

    def test_perspective(self):
        self.f["comparable"]=False
        self.reject("跨深度")

    def test_mark(self):
        self.s[-1]["scale"]["潮母"]["mark"]="左前足月牙白斑"
        self.reject("识别特征")

    def test_crop(self):
        self.f["ref_fraction"]=.33
        self.reject("同框占幅超限")

    def test_exact(self):
        self.f.update(room=.75,ref_fraction=.25)
        self.compile()

    def test_reference(self):
        self.f["ref"]="系缆桩"
        self.reject("缺参照")

    def test_form(self):
        self.b["subjects"]["潮母"]["ratios"]["站肩"]["form"]="幼体"
        self.reject("形态不一致")

    def test_missing_damage(self):
        del self.s[3]["damage"]
        self.reject("未登记破坏结果")

    def test_trace(self):
        self.p["jobs"]["answer"]["prompt"]=self.p["jobs"]["answer"]["prompt"].replace("斜断白茬","完整桩身")
        self.s[-1]["start"]=self.s[-1]["start"].replace("斜断白茬","完整桩身")
        self.reject("破坏痕迹未继承")

    def test_undo(self):
        self.s[-1]["before"]["石桩"]="完好"
        self.reject("起始状态")

    def test_wrong_order(self):
        self.steps[2]["at"]=.1
        self.reject("阶段逆序")

    def test_wrong_text(self):
        self.steps[2]["proof"],self.steps[1]["proof"]=self.steps[1]["proof"],self.steps[2]["proof"]
        self.reject("正文动作顺序")

    def test_unfinished(self):
        self.steps.pop()
        self.reject("阶段缺失")

    def test_no_tail(self):
        self.steps[-1]["at"]=6.5
        self.reject("剪余")

    def test_sound(self):
        self.steps[2]["sound"]="雷声"
        self.reject("声音")

    def test_missing_target(self):
        self.e["to"]="塔门"
        self.reject("受体")

    def test_wrong_lane(self):
        self.s[3]["lane"]="梦"
        self.s[4]["lane"]="梦"
        self.reject("跨时空")

    def profile(self,mode,phrases,**kw):
        marker="鳞纹"
        steps=[dict(phase=phase,at=i+1,proof=x,shot="S")
               for i,(phase,x) in enumerate(zip(scalecheck.PHASES[mode],phrases))]
        event={"mode":mode,"steps":steps,"by":"巨鲸",**kw}
        shot=dict(id="S",job="A",lane="主",scene="港",seconds=6,visible=["巨鲸","浮桥"],
                  scale={"巨鲸":{"mark":marker,"proof":phrases[0],"view":"part"}})
        rules=dict(subjects={"巨鲸":{"marks":[marker]}},events={"a":event})
        scalecheck.validate({"jobs":{"A":{"seconds":6,"handles":[.5,.5]}}},
                            {"shots":[shot],"scale":rules},{"S":marker+"，"+"，".join(phrases)})

    def test_flyby(self):
        self.profile("pass",["鲸影接近","穿过灯塔","雾向内卷","窗光重现"])

    def test_manifest(self):
        self.profile("change",["眼纹亮起","顶缘上升","遮住塔尖","影子停止扩张"])

    def test_collapse(self):
        self.profile("fall",["甲片开裂","甲片滑落","砸到浮桥","木屑漂远"],to="浮桥")
