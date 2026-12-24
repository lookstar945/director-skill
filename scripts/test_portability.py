"""Model-neutral planning and dispatch tests. Uses synthetic capability profiles only."""
import unittest
from copy import deepcopy
from pathlib import Path
import json
import director
import providers
import segmentreview
from production_plan import fit,allocate


def build():
    p=dict(driver="agent",kind="video",model="offline",mode="text",native=False,
           durations=[4,8],max_seconds=6,prompt_format="plain",max_shots=1)
    v=dict(kind="video",route="film",seconds=4,native=False,handles=[.5,.5],
           beats=[dict(action=2,hold=1)],
           prompt="【逐镜演绎】\nA dancer unfolds a square of silk.")
    return dict(version=1,brief="无声舞蹈",adapters={"film":p},jobs={"stage":v})


class Portability(unittest.TestCase):
    def setUp(self):
        self.data=build()
        self.cap=self.data["adapters"]["film"]
        self.job=self.data["jobs"]["stage"]

    def plan(self):
        return director.execute("plan",plan=self.data)["stage"]["request"]

    def test_ranges(self):
        self.assertIsNone(fit(6,dict(durations=[5,10],max_seconds=8)))
        self.assertEqual(fit(3,dict(durations=[4,6,8],min_seconds=5)),6)
        self.assertEqual(fit(4,dict(durations=[4.5,6],integer=True)),6)
        self.assertEqual(fit(4.1,dict(max_seconds=6)),4.1)

    def test_impossible(self):
        for d in [dict(durations=[8],max_seconds=5),dict(durations=[],max_seconds=7),
                  dict(durations=[3.5],integer=True),dict(durations=[-1,3])]:
            with self.assertRaises(ValueError):
                fit(2,d)

    def test_split_or_preserve(self):
        b=self.job["beats"]*2
        self.assertEqual([x["seconds"] for x in allocate(b,self.cap,[.5,.5])],[4,4])
        b[0]["lock_next"]=True
        with self.assertRaises(ValueError):
            allocate(b,self.cap,[.5,.5])

    def test_plain_english(self):
        original=deepcopy(self.data)
        msg=self.plan()
        self.assertEqual(msg["prompt"],"A dancer unfolds a square of silk.")
        self.assertEqual(original,self.data)
        self.assertEqual(providers.make_body(dict(driver="queue",model="demo"),msg,{})["prompt"],msg["prompt"])

    def test_bytes(self):
        self.job["prompt"]="【逐镜演绎】\n水滴"
        self.cap.update(chars=2,prompt_bytes=6)
        self.assertEqual(self.plan()["prompt"],"水滴")
        self.cap.update(prompt_bytes=5)
        with self.assertRaisesRegex(ValueError,"prompt_bytes"):
            self.plan()

    def test_continuous(self):
        self.job["prompt"]="【逐镜演绎】\n镜1｜0–2秒 风起。\n镜2｜2–4秒 布落。"
        with self.assertRaisesRegex(ValueError,"镜数"):
            self.plan()

    def test_audio_only_empty(self):
        self.cap.update(mode="reference",audio=1,audio_only_reference=True)
        with self.assertRaisesRegex(ValueError,"缺有效参考"):
            self.plan()
        self.data["jobs"]["song"]=dict(kind="voice",track="reference",file="song.wav")
        self.job.update(refs={"@音频1":"song"})
        self.job["prompt"]="【参考素材】\n@音频1 动作节拍。\n"+self.job["prompt"]
        self.assertIn("@音频1",self.plan()["prompt"])

    def test_frame_modes(self):
        for mode,n in [("first",1),("ends",2)]:
            self.cap.update(mode=mode,images=n)
            self.job["refs"]={}
            for i in range(1,n+1):
                k=str(i)
                self.data["jobs"][k]=dict(kind="image",role="frame",file=k+".png")
                self.job["refs"]["@图片"+k]=k
            self.job["prompt"]="【参考素材】\n"+" ".join(self.job["refs"])+"\n【逐镜演绎】\nWind lifts the silk."
            self.assertEqual(self.plan()["mode"],mode)
        self.data["jobs"]["2"]["role"]="other"
        with self.assertRaisesRegex(ValueError,"实景画面"):
            self.plan()

    def test_dialogue_and_locks_survive(self):
        p=Path(__file__).resolve().parents[1]/"assets/storylink.json"
        data=json.loads(p.read_text(encoding="utf-8-sig"))
        data["adapters"]["cam"]["prompt_format"]="plain"
        result=director.execute("plan",plan=data)["table"]["request"]["prompt"]
        self.assertEqual(result.count("你爸加班。"),1)
        self.assertNotIn("【逐镜演绎】",result)

    def test_preview_matches_fractional_engine(self):
        profile=dict(mode="text",seconds=[3,6],limits=[0,0,0])
        for extra,expected in [({},4.5),({"integer":True},5),({"durations":[4,6]},6)]:
            with self.subTest(extra=extra):
                actual=fit(4.5,dict(min_seconds=3,max_seconds=6,**extra))
                self.assertEqual(actual,expected)
                self.assertFalse(segmentreview.limits({**profile,**extra},"镜",{},actual))
                self.assertEqual(bool(segmentreview.limits({**profile,**extra},"镜",{},4.5)),actual!=4.5)

    def test_old_preview_mode(self):
        cfg=dict(mode="references",seconds=[3,8],limits=[1,0,0])
        self.assertFalse(segmentreview.limits(cfg,"镜",{"图片":["人"]},5))
        self.assertTrue(segmentreview.limits(cfg,"镜",{},5))

    def test_audio_switch_requires_boolean(self):
        cfg=dict(mode="reference",seconds=[3,8],limits=[0,0,1],audio_only_reference="false")
        with self.assertRaisesRegex(ValueError,"audio_only_reference"):
            segmentreview.limits(cfg,"镜",{"音频":["歌"]},4)

    def test_no_dangling_or_textual_lock(self):
        for flag in (True,"false"):
            with self.assertRaises(ValueError):
                allocate([dict(action=1,hold=1,lock_next=flag)],self.cap,[0,0])

    def test_conflicting_layout(self):
        from production_plan import validate_image
        for fields in [dict(custom_layout="false"),dict(prop_views="single")]:
            with self.assertRaises(ValueError):
                validate_image("肖像",dict(role="character",prompt="背影",reason="requested",**fields),{})

    def test_preview_limits(self):
        cap=dict(mode="text",seconds=[3,6],durations=[4,8],limits=[0,0,0],prompt_format="plain",chars=2)
        msg="【逐镜演绎】\n落水"
        self.assertEqual(segmentreview.limits(cap,msg,{},4),[])
        self.assertTrue(segmentreview.limits(cap,msg,{},5))

if __name__=="__main__":
    unittest.main()
