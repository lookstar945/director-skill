"""Offline integration tests. No provider, uploads or generation."""
from pathlib import Path
from copy import deepcopy
import tempfile
import unittest
import director, treatment, pairreview, critique, impact


def sample():
    return director.read(Path(__file__).resolve().parents[1]/"assets"/"treatment.json")


class Language(unittest.TestCase):
    def test_discovery(self):
        for i,(k,headings) in enumerate(treatment.TITLES.items()):
            params=[[],[],[]]
            params[i]=["*"]
            names=treatment.cards(*params)[k]
            self.assertTrue(names)
            for name in names:
                params[i]=[name]
                one=treatment.cards(*params)
                self.assertEqual(list(one),[k])
                self.assertTrue(all(one[k][name][h] for h in headings))

    def test_unknown(self):
        d=treatment.cards(["银盐蓝晒"],["无缝循环"])
        self.assertIn("待推导",d)
        self.assertNotIn("media-language",d)
        self.assertIn("无缝循环",d["formats"])


class Delivery(unittest.TestCase):
    def setUp(self):
        self.p=sample()
        self.r=self.p["treatment"]["lamp"]
        self.m=self.r["motions"][0]

    def run_plan(self):
        return director.execute("plan",plan=self.p)

    def reject(self,why):
        self.assertRaisesRegex(ValueError,why,self.run_plan)

    def test_clean(self):
        d=self.run_plan()
        self.p.pop("treatment")
        self.assertEqual(d,self.run_plan())

    def test_actual_text(self):
        self.r["locks"]["field"]="【逐镜演绎】"
        self.reject("最终稿缺")

    def test_unwanted(self):
        self.r["forbid"]=["折纸灯"]
        self.reject("排除片段")

    def test_shuffled(self):
        self.m["points"][1][1]="环扣卡住"
        self.reject("漏动作或顺序错")

    def test_collision(self):
        self.r["motions"].append(deepcopy(self.m))
        self.reject("同时占用")

    def test_simultaneous(self):
        other=deepcopy(self.m)
        other["exclusive"]=["转轴"]
        self.r["motions"].append(other)
        self.run_plan()

    def test_motion_overrun(self):
        self.m["at"][1]=8
        self.reject("侵入剪余")

    def test_lost_owner(self):
        self.r["sources"][1]["scope"]=self.r["sources"][0]["scope"]
        self.reject("多个主参考")

    def test_wrong_slot(self):
        self.r["sources"][0]["slot"]="@图片1"
        self.reject("参考槽")

    def test_fusion(self):
        self.r["sources"].pop()
        self.reject("两个来源")

    def test_missing_replacement(self):
        self.r["replace"]="陶瓷"
        self.reject("主动替换")

    def test_model_drift(self):
        self.p["adapters"]["table"]["model"]="changed"
        self.reject("能力依据")

    def test_unsupported(self):
        self.r["needs"].append("原生歌唱")
        self.reject("能力待核")

    def test_native(self):
        self.r["needs"].append("native")
        self.r["basis"]["features"]["native"]=dict(status="tested",evidence="example")
        self.reject("原生声音")

    def test_new_route(self):
        p=self.p["adapters"]["table"]
        p.update(model="alternate",prompt_format="standard")
        self.r["basis"]["model"]="alternate"
        self.run_plan()

    def test_revise(self):
        old=deepcopy(self.p)
        self.r["sources"][0]["observed"]="相同设计依据补充"
        report=impact.compare(old,self.p)
        self.assertTrue(report["review_story"])
        self.assertEqual(report["direct"],[])


class Pair(unittest.TestCase):
    def setUp(self):
        self.spec=dict(hashes=["x","y"],matches=[dict(id="a",reference=[1,2],candidate=[0,4],
            keep="开合",change="纸面",question="是否同拍")])
        self.meta=[dict(sha256=k,duration=4) for k in ("x","y")]

    def test_ok(self):
        self.assertTrue(pairreview.validate(self.spec,self.meta))

    def test_hash(self):
        self.spec["hashes"].reverse()
        self.assertRaisesRegex(ValueError,"摘要",pairreview.validate,self.spec,self.meta)

    def test_duration(self):
        self.spec["matches"][0]["candidate"][1]=4.01
        self.assertRaisesRegex(ValueError,"越界",pairreview.validate,self.spec,self.meta)

    def test_different_images(self):
        dark=bytes(48*32*3)
        white=bytes([255])*len(dark)
        d=pairreview.describe(dark+white)
        self.assertEqual(d['luma'],[0.,255.])
        self.assertEqual(d['frame_difference'],[255.])


class Review(unittest.TestCase):
    def setUp(self):
        self.targets=["接点","辨认"]
        self.log=critique.blank(self.targets,"abc")
        for item in self.log["items"]:
            item.update(at=[1,2],observation="手松开后灯仍直立",effect="能看清支撑",decision="keep",reason="承接终态")

    def assess(self):
        return critique.assess(self.log,self.targets,"abc",3)

    def test_ready(self):
        self.assertEqual(self.assess(),[])

    def test_partial(self):
        self.log["items"][1]["decision"]="repair"
        self.assertEqual(self.assess(),["辨认"])

    def test_older(self):
        self.log["sha256"]="old"
        self.assertRaisesRegex(ValueError,"版本",self.assess)

    def test_time(self):
        self.log["items"][1]["at"]=[1,5]
        self.assertRaisesRegex(ValueError,"超出",self.assess)

    def test_missing(self):
        self.log["items"].pop()
        self.assertRaisesRegex(ValueError,"漏查",self.assess)

    def test_full_gate(self):
        plan=sample()
        plan["inspection"]=dict(targets=self.targets)
        with tempfile.TemporaryDirectory() as temp:
            home=Path(temp).resolve()
            director.execute("create",home,plan=plan)
            movie=home/"test.bin"
            movie.write_bytes(b"synthetic")
            sha=director.sha(movie)
            data=director.read(home/"director.json")
            data["current"]=dict(phase="review",sha256=sha,path="test.bin",duration=3)
            director.write(home/"director.json",data)
            args=dict(sha256=sha,note="仅测试")
            self.assertRaisesRegex(ValueError,"审片依据",director.execute,"finish",home,**args)
            self.log["sha256"]=sha
            args["critique"]=self.log
            self.log["items"][0]["decision"]="pending"
            self.assertRaisesRegex(ValueError,"仍需处理",director.execute,"finish",home,**args)
            self.log["items"][0]["decision"]="keep"
            director.execute("finish",home,**args)
            self.assertEqual(director.read(home/"director.json")["current"]["phase"],"approved")
            plan["inspection"]["targets"]=["重新验证"]
            director.execute("revise",home,revision=1,plan=plan)
            self.assertEqual(director.read(home/"director.json")["current"]["phase"],"review")
