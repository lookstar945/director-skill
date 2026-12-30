"""Offline creative handoffs. No providers, recordings or network access."""
from copy import deepcopy
from unittest import TestCase

import autoscore
import conductor
import story_map
import test_autoscore as chart_fixtures
import test_conductor as fixture
import test_experience as visual


class Adaptation(TestCase):
    setUp = fixture.Direction.setUp
    do = fixture.Direction.do
    send = fixture.Direction.send
    dream = visual.View.dream

    def test_visual_brief_without_cast_or_asset_forms(self):
        p, s = self.dream()
        s["spine"]["parts"] = []
        for b in s["spine"]["beats"]:
            del b["no_asset"]
        p = self.send(p, s)
        self.assertEqual(p["rehearsal"][-1]["time"], [4, 8])
        p = self.send(p, dict(画风="宣纸墨线", 光色="靛蓝透白", 构图="中轴", assets={}))
        self.assertEqual(p["task"], "shots")

    def test_creative_setting_and_middle_frame(self):
        p = self.send(self.do("begin",brief="屋顶的影子翻面"),fixture.draft("scope"))
        ctx = dict(mode="自建世界", basis={"光":dict(rule="影子可折",status="设定")}, people={})
        p = self.send(p,dict(原稿与修订="从折到一半拍起",剧本="影子翻面",context=ctx))
        p = self.send(p,dict(画风="剪纸",光色="白影",构图="折痕居中",assets={}))
        shots = dict(排时与声音="四秒纸响",镜间承接="单镜",frames={
            "f":dict(target="v",purpose="折起一半时两面同框",refs=[],ground={"光":"影子翻面"})},
            shots={"v":dict(action="影子翻面",camera="低视点",continuity="同场",refs=["f"],
                            ground={"光":"影子翻面"},uses={"f":["姿态"]})})
        self.assertEqual(self.send(p,shots)["task"],"plan")

    def test_faithful_and_previous_default_keep_full_fields(self):
        wf = conductor.initial(dict(brief="纪实",adaptation="faithful"))["workflow"]
        for key in ("story","design"):
            self.assertEqual(conductor.required_text(wf,key),conductor.TEXT[key].split())
        del wf["adaptation"],wf["music_policy"]
        self.assertEqual(conductor.required_text(wf,"story"),conductor.TEXT["story"].split())
        self.assertNotIn("adaptation",conductor.next_task(dict(workflow=wf,revision=0,records={}),None))

    def test_source_condense_reorder_and_invent(self):
        p, s = self.dream()
        # Same visual idea. The original says what happens to the ring before explaining why.
        parts = [dict(text="蓝环变成大海。", to=["涨"]),
                 dict(text="过了很久。", to=[], omit="剪掉等待"),
                 dict(text="原来是墨滴穿过了它。", to=["落"])]
        wf = dict(prompt_version=2, mode="auto", adaptation="creative",
                  source_text="".join(x["text"] for x in parts), locks=[])
        s["spine"]["parts"] = parts
        s["spine"]["beats"].append(dict(id="回", view="近景", seconds=1, proof="浪花凝成一滴墨",
                                         bridge="泡沫遮挡", added="回到开头可以循环"))
        s["剧本"] += "浪花凝成一滴墨"
        story_map.validate(wf, s, conductor.observations)
        self.assertEqual([b["parts"] for b in story_map.preview(s)], [[3],[1],[]])
        for change in (dict(adaptation="faithful"), dict(adaptation=None), dict(locks=["很久"]),
                       dict(locks=["久。原来"]), dict(source_text=wf["source_text"]+"未登记")):
            with self.subTest(change=change), self.assertRaises(ValueError):
                story_map.validate(dict(wf, **change), s, conductor.observations)
        for change in (dict(quotes=["很久"]),dict(to=["落"]),dict(omit="")):
            bad = deepcopy(s)
            bad["spine"]["parts"][1].update(change)
            with self.assertRaises(ValueError):
                story_map.validate(wf,bad,conductor.observations)

    def test_auto_reaches_preflight_from_shortened_script(self):
        a, b = "旧收音机响了。", "他走过三条街。"
        p = self.do("begin", brief="声音变成光，展示材质变化", source_text=a+b)
        p = self.send(p,fixture.draft("scope"))
        line = "喇叭纸盆振动，砂粒悬起织成发亮的五线谱"
        s = dict(原稿与修订="保留响声，删去走路，新增光带", 剧本=line,
                 context=dict(mode="无时地人物",reason="抽象微观画面"),
                 spine=dict(parts=[dict(text=a,to=["亮"]),dict(text=b,to=[],omit="跳过赶路")],
                            world={"纸盆":"未动"},relations=[],
                            beats=[dict(id="亮",view="贴近振膜",seconds=4,proof=line)]),
                 experience=dict(turns={"亮":dict(kind="sensory",before="散砂",after="整齐发亮",
                                 signal="砂粒悬起",misread="灰尘掉落",open="也像琴弦")},joins={}))
        p = self.send(p,s)
        self.assertEqual(p["source_text"],a+b)
        p = self.send(p,dict(画风="微距实拍",光色="金色光带",构图="纸盆在下",assets={}))
        p = self.send(p,dict(排时与声音="四秒，电流声",镜间承接="一镜到底",
                      shots={"v":dict(action=line,camera="沿纸盆掠过",continuity="一镜",refs=[],
                                      story_beats=[dict(id="亮",beat=1,shot=1)])}))
        prompt = "【逐镜演绎】\n镜1｜0–4秒 "+line
        plan = dict(version=1,adapters={"cam":dict(driver="agent",kind="video",model="offline",
                     mode="text",native=False,durations=[4])},jobs={"v":dict(kind="video",route="cam",
                     seconds=4,native=False,handles=[0,0],beats=[dict(action=3,hold=1)],prompt=prompt)})
        p = self.send(p, dict(plan=plan))
        self.assertEqual(p["task"],"preflight")
        self.assertEqual(p["job"]["prompt"],prompt)
        self.assertEqual(p["events"]["亮"]["proof"],line)
        self.assertEqual(fixture.preflight(self,p)["task"],"authorize")


class Selection(TestCase):
    setUp = fixture.Direction.setUp
    do = fixture.Direction.do
    send = fixture.Direction.send
    start = fixture.Direction.start
    first = fixture.Direction.first
    review = fixture.Direction.review
    approve = fixture.Direction.approve

    def test_default_blocks_generation_and_imported_ai_mix(self):
        p = self.send(self.approve(self.review()),self.shots)
        full = deepcopy(self.plan)
        for key,kind in (("v","video"),("theme","music")):
            path = self.base/(key+".marker")
            path.write_bytes(key.encode())
            full["jobs"][key] = dict(kind=kind,file=path.name)
        bad = deepcopy(full)
        bad["jobs"]["theme"] = dict(kind="music",route="fal-music",prompt="new")
        with self.assertRaisesRegex(ValueError,"现有录音"):
            self.send(p,dict(plan=bad))
        p = self.send(p,dict(plan=full))
        for _ in range(2):
            p = self.approve(self.send(p,{}))
        self.assertEqual(p["task"],"edit")
        edit = dict(target=4,story=["触碰"],clips=[dict(id="cut",asset="v",src=[1,5],events=[["触碰",2,3]])],
                    score=[dict(id="b",asset="theme",at=0,src=[0,4],cleared=True,rights="模拟",origin="ai")])
        for mode in ("auto","ai","mixed","existing"):
            with self.assertRaisesRegex(ValueError,"原创"):
                self.send(p,dict(edit=dict(edit,music_mode=mode)))
        edit["score"][0]["origin"]="existing"
        self.assertEqual(self.send(p,dict(edit=edit))["task"],"render")

    def test_no_score_and_legacy(self):
        generated = {"s":dict(kind="music",route="test")}
        for wf in ({},dict(music_policy="original")):
            conductor.check_music(wf,generated,dict(music_mode="ai",score=[dict(origin="ai")]))
        with self.assertRaises(ValueError):
            conductor.check_music(dict(music_policy="off"),{"s":dict(kind="music",file="s.wav")})
        with self.assertRaises(ValueError):
            conductor.initial(dict(brief="测试",music_policy="free"))

    def test_verified_chart_outweighs_secondary_accent_but_not_dialogue(self):
        req=chart_fixtures.example("autoscore")
        first=req["library"][0]
        alt=deepcopy(first)
        alt.update(asset="alt",title="非榜单",file="demo-alt.wav")
        alt["parts"][0]["beats"]=[12.5]
        req["library"].append(alt)
        req["brief"]["scenes"][0]["accents"]=[2]
        snap=dict(charts=[chart_fixtures.chart()])
        def run():
            return autoscore.propose(**req,snapshot=snap,now=chart_fixtures.NOW)
        self.assertEqual(run()["edit"]["score"][0]["asset"],"a")
        req["brief"]["trend_mode"]="off"
        self.assertEqual(run()["edit"]["score"][0]["asset"],"alt")
        req["brief"]["trend_mode"]="only"
        first["parts"][0].update(kind="singing",meaning_ok=True,words=[[13,14]])
        self.assertEqual(run()["edit"],req["edit"])
        first["parts"][0].update(words=[[11,12]])
        del req["brief"]["scenes"][0]["allow"]
        self.assertEqual(run()["edit"]["score"][0]["asset"],"a")
        first["origin"]="ai"
        self.assertEqual(run()["edit"],req["edit"])
        self.assertEqual(run()["review"][0]["hit"],5.5)
        first["origin"]="existing"
        req["brief"]["charts"]=["apple-us"]
        self.assertEqual(run()["edit"],req["edit"])
