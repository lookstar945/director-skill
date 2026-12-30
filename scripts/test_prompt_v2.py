"""Offline comparison of the compiled provider text and the director records."""
from unittest import TestCase

import conductor
import director
import story_map
import test_conductor as fixture
import test_script_continuity as continuity
import test_story_map as trace
import test_visual_gate as gate


class Adaptation(TestCase):
    setUp=trace.Trace.setUp
    send=trace.Trace.send
    do=trace.Trace.do
    result=trace.Trace.result

    def rewrite(self):
        row=self.shots["shots"]["v"]
        line="女儿曲起食指，指节在玻璃上连点两次"
        row["story_beats"][0]["screen"]=dict(proof=line,business={"女儿":"曲起食指"},cause="连点两次")
        row["action"]=row["action"].replace("女儿敲了两下窗",line)
        return line

    def test_sends_screen_and_preserves_source(self):
        line=self.rewrite()
        p=self.send(self.packet,self.story)
        self.assertEqual(p["prompt_version"],2)
        self.assertIn("art-v2",p["guides"])
        p=self.send(self.send(self.send(p,self.design),dict(plan=self.plan)),{})
        r=dict(self.result(p),usable_for={"布局":"窗框位置明确"})
        r["observed"]["老屋"]="窗台在画面偏右"
        r["checks_seen"]={"剧情.呼唤":"外沿可敲","剧情.回应":"内沿可触及"}
        p=self.send(p,r)
        self.assertIn("staging-v2",p["guides"])
        p=self.send(p,self.shots)
        self.assertIn("writing-v2",p["guides"])
        self.plan["adapters"]["cam"]=dict(driver="agent",kind="video",model="offline",mode="text",
                                          native=False,durations=[8])
        prompt="【逐镜演绎】\n镜1｜0–4秒 右侧窗台。蓝袖。"+line+"。\n镜2｜4–8秒 右侧窗台。灰袖。母亲回敲一下。"
        job=dict(kind="video",route="cam",seconds=8,native=False,handles=[0,0],
                 beats=[dict(action=3,hold=1),dict(action=3,hold=1)])
        self.plan["jobs"]["v"]=job
        for bad in (prompt.replace(line,"女儿看着窗户"),prompt.replace(line,"").replace("灰袖",line+"灰袖")):
            job["prompt"]=bad
            self.assertRaises(ValueError,self.send,p,dict(plan=self.plan))
        job["prompt"]=prompt
        p=self.send(p,dict(plan=self.plan))
        self.assertEqual(p["task"],"preflight")
        self.assertEqual(p["remaining"],0)
        self.assertEqual(p["job"]["prompt"],prompt)
        self.assertNotIn("敲了两下窗",p["job"]["prompt"])
        self.assertEqual(p["rehearsal"][0]["action"],"女儿敲了两下窗")
        self.assertEqual(p["events"]["呼唤"]["proof"],line)
        self.assertEqual(fixture.preflight(self,p)["task"],"authorize")

    def test_quotes_actors_and_causes_are_protected(self):
        self.rewrite()
        row=self.shots["shots"]["v"]
        item=row["story_beats"][0]
        s=item["screen"]
        for bad in (dict(s,business={}),dict(s,change={}),dict(s,cause="敲了两下窗"),
                    dict(s,business={"母亲":"曲起食指"}),dict(s,proof=""),"text"):
            item["screen"]=bad
            self.assertRaises(ValueError,story_map.map_shots,self.story,{"v":row},{})
        item["screen"]=s
        self.story["spine"]["parts"][0]["quotes"]=["敲了两下窗"]
        self.assertRaisesRegex(ValueError,"指定原句",story_map.map_shots,self.story,{"v":row},{})

    def test_rewritten_costume_change_still_requires_result(self):
        continuity.Continuity.setUp(self)
        self.story["spine"]["parts"]=[]
        self.story["spine"]["beats"]=[self.first]
        text=self.first["proof"].replace("摔倒","跌下台阶")
        link=dict(id="伤",beat=1,shot=1,screen=dict(proof=text,business={"芸":"跌下台阶"},cause="跌下台阶"))
        row=dict(refs=["clean"],story_beats=[link],action=text,camera="侧视")
        story_map.map_shots(self.story,{"v":row},{},self.assets)
        link["screen"]["proof"]=text.split("，右手垂落")[0]
        self.assertRaises(ValueError,story_map.map_shots,self.story,{"v":row},{},self.assets)


class Natural(TestCase):
    setUp=gate.Handoffs.setUp
    do=gate.Handoffs.do
    send=gate.Handoffs.send
    first=gate.Handoffs.first
    start=gate.Handoffs.start
    review=gate.Handoffs.review
    approve=gate.Handoffs.approve

    def test_carry_remains_in_review_without_repeated_caption(self):
        p=self.approve(self.review())
        row=self.shots["shots"]["v"]
        row.update(refs=["street"],uses={"street":["布局"]},carry={"street":"窗台遮住沟沿"})
        p=self.send(p,self.shots)
        self.plan["adapters"]["cam"]=dict(driver="agent",kind="video",model="offline",mode="reference",
                                          native=False,durations=[8],images=1)
        prompt="【参考素材】\n@图片1 街道布局。\n【逐镜演绎】\n镜1｜0–8秒 雨水从窗沿滴落，落点藏在下沿外。"
        self.plan["jobs"]["v"]=dict(kind="video",route="cam",seconds=8,native=False,refs={"@图片1":"street"},
                                      handles=[0,0],beats=[dict(action=6,hold=2)],prompt=prompt)
        p=self.send(p,dict(plan=self.plan))
        self.assertEqual(p["job"]["prompt"],prompt)
        self.assertEqual(p["carry"],row["carry"])
        p=fixture.preflight(self,p)
        self.assertEqual(p["task"],"authorize")
        h=self.send(self.do("confirm",ticket=p["ticket"],evidence="模拟"),{})["host_job"]
        (self.base/"v.marker").write_bytes(b"test")
        self.do("attach",key="v",ticket=h["ticket"],file="v.marker",used={"@图片1":self.source.name})
        p=self.do("next")
        r=dict(accept=True,note="离线",sha256=p["record"]["sha256"])
        self.assertRaises(ValueError,self.send,p,r)
        r["carry_seen"]={"street":"窗台下方被挡住，滴水落点没有入画"}
        self.assertEqual(self.send(p,r)["task"],"edit")

    def test_custom_scene_and_light_without_macro(self):
        self.asset.update(tone="夜",source="generate")
        self.design["tones"]={"夜":dict(基调="青灰深夜",光源="街灯侧照",暗部="檐下木纹",焦点="窗锁反光",
                                         avoid=["天空泛白"])}
        p=self.send(self.first(until="assets"),self.design)
        job=self.plan["jobs"]["street"]=dict(self.item,kind="image",route="builtin",reason="composition",
                                             prompt="天空泛白")
        self.assertRaises(ValueError,self.send,p,dict(plan=self.plan))
        job["prompt"]="极近景，街灯从侧面掠过木窗，夜色里只亮一粒铜锁。"
        p=self.send(p,dict(plan=self.plan))
        self.assertEqual(p["job"]["prompt"],job["prompt"])

    def test_new_and_legacy_character_layout(self):
        ctx=fixture.Direction.period_case(self)
        story=dict(fixture.draft("story"),context=ctx)
        actor=dict(role="character",subject="守卫")
        asset=dict(actor,design="旧盔压眉，肩背绷直",ground={"军制":"旧盔压眉","守卫":"肩背绷直"},source="generate")
        stage=dict(fixture.draft("design"),assets={"a":asset})
        wf=dict(decisions=dict(scope=fixture.draft("scope"),story=story,design=stage))
        db=dict(workflow=wf,records={})
        self.plan["jobs"]=dict(a=dict(actor,kind="image",route="builtin",reason="identity",prompt="头盔低垂，青年挺立。"))
        wf["prompt_version"]=2
        source=conductor.validate_plan(director,self.base,db,"bases",self.plan)
        self.assertEqual(source["jobs"]["a"]["character_views"],"single")
        self.plan["jobs"]["a"]["character_views"]="four"
        source=conductor.validate_plan(director,self.base,db,"bases",self.plan)
        self.assertEqual(source["jobs"]["a"]["character_views"],"four")
        del self.plan["jobs"]["a"]["character_views"],wf["prompt_version"]
        self.assertRaises(ValueError,conductor.validate_plan,director,self.base,db,"bases",self.plan)
        self.plan["jobs"]["a"]["prompt"]=asset["design"]
        source=conductor.validate_plan(director,self.base,db,"bases",self.plan)
        self.assertEqual(source["jobs"]["a"]["character_views"],"four")
