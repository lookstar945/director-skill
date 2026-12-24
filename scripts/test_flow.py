"""Offline end-to-end acceptance and negative cases. No provider or media calls."""
from copy import deepcopy
import json
from pathlib import Path
import unittest
import conform, critique, director, impact, studio, transfercheck, editfx


def fixture(name="flow"):
    return json.loads((Path(__file__).resolve().parents[1]/"assets"/(name+".json")).read_bytes())


def compile_it(p):
    return director.compile_plan(p,director.routes(p))[0]


class Handoff(unittest.TestCase):
    def setUp(self):
        self.p=fixture()
        self.goals=self.p["flow"]
        self.last=self.goals["看懂缩孔"]
        self.guide={"from":["iris"],"to":["iris"],"anchors":[[1,"缺角铜钉始终在十二点"],[2,"六边形亮孔"]]}

    def test_from_text_to_final(self):
        original=deepcopy(self.p)
        data=compile_it(self.p)
        self.assertEqual(self.p,original)
        self.assertNotIn("【",data["jobs"]["iris"]["prompt"])
        self.assertNotIn("flow",director.execute("plan",plan=self.p)["iris"]["request"])
        self.assertEqual(set(data["inspection"]["targets"]),set(self.goals))
        x=studio.snapshot(self.p)["review"]["flow"]["看懂缩孔"]
        self.assertEqual(x["at"],[5.5,7])
        self.assertEqual(x["cue"],"六边形亮孔缩到原先一半")
        self.assertIn("参照点不旋转",studio.board(self.p))

    def test_unedited(self):
        del self.p["edit"], self.p["inspection"]
        self.assertNotIn("inspection",compile_it(self.p))
        self.assertEqual(studio.snapshot(self.p)["review"]["flow"]["看懂缩孔"]["film"],"待剪辑")

    def test_conflicting_review(self):
        self.p["inspection"]["conform"]={"看懂缩孔":{}}
        with self.assertRaisesRegex(ValueError,"冲突"):compile_it(self.p)

    def test_beat_cannot_use_header(self):
        self.last["cue"]="群青纸面"
        with self.assertRaisesRegex(ValueError,"未落在逐镜"):compile_it(self.p)

    def test_wrong_shot(self):
        self.last["cue"]="铜环占画面短边"
        with self.assertRaisesRegex(ValueError,"指定镜头"):compile_it(self.p)

    def test_wrong_beat(self):
        self.last["beat"]=1
        with self.assertRaisesRegex(ValueError,"表演拍"):compile_it(self.p)

    def test_real_performance_overrides_plan(self):
        self.p["edit"]["observed_spans"]={"iris":[[.5,2.9],[3,7]]}
        with self.assertRaisesRegex(ValueError,"表演拍"):compile_it(self.p)

    def test_omitted(self):
        self.p["inspection"]["uses"]["S2"]=dict(omit=True,reason="改稿")
        with self.assertRaisesRegex(ValueError,"未采用"):compile_it(self.p)

    def test_wrong_window(self):
        self.p["inspection"]["uses"]["S2"]["src"]=[3,6.4]
        with self.assertRaisesRegex(ValueError,"镜头实测"):compile_it(self.p)

    def test_attachments_and_voice(self):
        p=fixture("production")
        p["edit"]["rhythm"]=dict(marks=dict(wind=dict(clip="wind",src=[1,2],track="picture"),
                                                  line=dict(clip="voice",src=[0,1],track="voice")))
        p["flow"]=dict(memory=dict(job="memory",inputs=["now","watch"],cue="拧动一圈",
                                  mark="wind",keep="童年上弦",change="角度"),
                       voice=dict(job="thought",cue="还差一圈。",mark="line",track="voice",keep="原句",change="气声"))
        self.assertEqual(conform.resolve(compile_it(p))["voice"]["asset"],"thought")
        p["jobs"]["memory"]["wait_for"]=["counter"]
        p["flow"]["memory"]["inputs"].append("counter")
        with self.assertRaisesRegex(ValueError,"未沿附件"):compile_it(p)
        p["flow"]["memory"]["inputs"].pop()
        p["flow"]["memory"]["job"]="counter"
        p["flow"]["memory"]["cue"]="纸在原位"
        with self.assertRaisesRegex(ValueError,"其他素材"):compile_it(p)

    def test_import_without_prompt(self):
        p=dict(version=1,jobs=dict(iris=dict(kind="video",file="input.mp4")),
               edit=self.p["edit"],flow=dict(end=dict(job="iris",mark="终态",src=[5.9,7.5],keep="孔径",change="背景")))
        compile_it(p)
        p["flow"]["end"]["src"]=[1,3]
        with self.assertRaisesRegex(ValueError,"指定源区间"):compile_it(p)

    def test_new_style(self):
        self.p["design"]["工艺"]="深海砂砾以织机的经线节距成行"
        x=studio.snapshot(self.p)["review"]["flow"]["纸的厚度"]
        self.assertEqual(x["cue"],self.p["design"]["工艺"])

    def test_changed_policy_invalidates_notes(self):
        tab=conform.resolve(compile_it(self.p))
        draft=conform.bind(critique.blank(list(self.goals),"film"),tab)
        q=deepcopy(self.p)
        q["flow"]["看懂缩孔"]["beat"]=2
        q["flow"]["看懂缩孔"]["src"]=[6,7.5]
        diff=impact.compare(self.p,q)
        self.assertTrue(diff["review_story"])
        self.assertFalse(diff["direct"])
        with self.assertRaisesRegex(ValueError,"验收依据已变"):
            conform.verify(draft,conform.resolve(compile_it(q)))

    def test_model_transfer(self):
        q=deepcopy(self.p)
        q["adapters"]["demo"]["prompt_format"]="standard"
        self.assertFalse(transfercheck.compare(self.p,q,self.guide)["review"])
        q["flow"]["看懂缩孔"]["keep"]="要求可看见六条边"
        self.assertTrue(transfercheck.compare(self.p,q,self.guide)["review"])
        del q["flow"]
        with self.assertRaisesRegex(ValueError,"漏验收"):transfercheck.compare(self.p,q,self.guide)

    def test_silent_conflicts(self):
        for field in ("gain","audio_shift","protect"):
            self.p["edit"]["clips"][0][field]=[[1,2]] if field=="protect" else 1
            with self.assertRaises(ValueError):compile_it(self.p)
            del self.p["edit"]["clips"][0][field]
        self.p["edit"]["lines"]=[{"text":"啊"}]
        with self.assertRaisesRegex(ValueError,"纯画面"):compile_it(self.p)

    def test_silent_joins(self):
        for overlap in (0,.25):
            parts=[]
            editfx.join_graph(parts,[dict(overlap=0,dst_out=2+overlap),dict(overlap=overlap,style="fade",dst_in=2)],24,True)
            self.assertIn("[pic]","".join(parts))
            self.assertNotIn("[a","".join(parts))

    def test_plain_lint(self):
        import promptcheck
        from argparse import Namespace
        opts=Namespace(plain=True,chars=None,images=1,video=0,audio=0,separate=[],seconds=8)
        txt=compile_it(self.p)["jobs"]["iris"]["prompt"]
        self.assertFalse(promptcheck.inspect(txt,opts))
        self.assertTrue(promptcheck.inspect("@图片2 "+txt,opts))
        self.assertTrue(promptcheck.inspect("",opts))
        opts.plain=False
        self.assertTrue(promptcheck.inspect(txt,opts))

    def test_no_cached_sources(self):
        self.p["jobs"]["iris"]["prompt"]=self.p["jobs"]["iris"]["prompt"].replace("{{design:工艺}}","均匀白纸")
        with self.assertRaisesRegex(ValueError,"最终提交正文"):compile_it(self.p)
