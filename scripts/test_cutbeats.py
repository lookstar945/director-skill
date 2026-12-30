"""Offline timing checks with plans and temporary calibration plates."""
import json
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
import unittest
import cutbeats
import production_plan
import roughcut
import sequence

ROOT=Path(__file__).resolve().parents[1]


class TestSplit(unittest.TestCase):
    def setUp(self):
        self.left=dict(id="A",file="a.mp4",src=[1,4],protect=[[3.7,4.25]])
        self.right=dict(id="B",file="b.mp4",src=[2,6],audio_shift=.5)
        self.m=dict(word=dict(clip="A",track="native",src=[3.7,4.25]),
                    react=dict(clip="B",track="picture",src=[2.1,2.7]))
        self.rules=dict(marks=self.m,gaps=[["word","react",-.2,.4]])
        self.spec=dict(fps=24,target=7,clips=[self.left,self.right],rhythm=self.rules)

    def checked(self):
        rows=roughcut.plan(self.spec,ROOT,False)[0]
        return cutbeats.audit(self.spec,rows)

    def reject(self,text):
        self.assertRaisesRegex(ValueError,text,self.checked)

    def test_tail_visible_to_audio_only(self):
        result=self.checked()
        self.assertEqual(result["marks"]["word"]["at"],[2.7,3.25])
        self.assertEqual(result["gaps"][0]["seconds"],-.15)
        self.assertEqual(result["marks"]["word"]["margin"][1],.25)

    def test_too_short(self):
        self.right["audio_shift"]=.1
        self.reject("受保护原声")

    def test_no_shift(self):
        self.right.pop("audio_shift")
        self.reject("受保护原声")

    def test_does_not_extend_picture(self):
        self.m["word"]["track"]="picture"
        self.reject("截断")

    def test_early_reaction(self):
        self.rules["gaps"][0][2]=0
        self.reject("还需 0.150")

    def test_late_reaction(self):
        self.m["react"]["src"]=[3,4]
        self.reject("超过本场")

    def test_causality(self):
        self.rules["gaps"]=[["react","word",-9,None]]
        self.reject("抢在触发")

    def test_stale_anchor(self):
        self.m.pop("word")
        self.reject("间隔引用")

    def test_silent_source(self):
        self.left.pop("protect")
        self.right.pop("audio_shift")
        self.left["gain"]=0
        self.reject("不可用")

    def test_j_bridge(self):
        self.left.pop("protect")
        self.right.update(audio_shift=-.5,protect=[[1.65,2.13]])
        self.m["word"].update(clip="B",src=[1.65,2.13])
        self.assertEqual(self.checked()["marks"]["word"]["at"],[2.65,3.13])
        self.rules["exclude"]=[dict(clip="B",track="audio",src=[1.4,1.64],why="错词")]
        self.reject("错词")

    def test_widen_to_same_file(self):
        self.spec["clips"].append(dict(id="C",file="./b.mp4",src=[6,7]))
        self.spec["target"]=8
        self.rules["exclude"]=[dict(clip="B",track="picture",src=[6.5,7],why="闯入")]
        self.reject("C picture")

    def test_exclude_track(self):
        self.rules["exclude"]=[dict(clip="A",track="picture",src=[4,4.3],why="穿帮")]
        self.checked()
        self.rules["exclude"][0]["track"]="both"
        self.reject("A native")

    def test_adr_conflict(self):
        self.left.pop("protect")
        self.spec["voices"]=[dict(id="V",file="v.wav",src=[0,.2],track="adr",at=3.1,
                                  enter="起",stress="重",exit="落",window=[3,4],fallback="移开")]
        self.reject("声音冲突")

    def test_join_masks(self):
        self.left.pop("protect")
        self.right.pop("audio_shift")
        self.right.update(transition=dict(type="fade",duration=.5))
        self.spec["target"]=6.5
        self.m["word"].update(src=[3,3.45])
        self.reject("react.*覆盖")
        self.m["react"].update(src=[2.5,2.7])
        self.m["word"].update(src=[3,3.6])
        self.reject("word.*覆盖")

    def test_cut_example(self):
        case=(ROOT/"examples/32-cutbeats.md").read_text(encoding="utf8").split("```json")[1].split("```")[0]
        self.spec=json.loads(case)
        result=self.checked()
        self.assertAlmostEqual(result["gaps"][0]["seconds"],-.341667,places=5)

    def test_comparison(self):
        a=self.checked()
        b=self.checked()
        a.update(duration=7)
        b.update(duration=7)
        b["marks"].pop("word")
        b["marks"]["react"]["at"][0]+=.25
        out=cutbeats.compare(a,b)
        self.assertEqual(out["missing"],["word"])
        self.assertEqual(out["moves"]["react"]["start_delta"],.25)

    def test_production_handle(self):
        for k,c in enumerate((self.left,self.right)):
            c.update(asset=str(k))
        self.left.pop("protect")
        p=dict(jobs={"0":dict(kind="video",seconds=6,spans=[[4,5]],beats=[dict(line="声",trimmable=True)]),
                     "1":dict(kind="video",file="b.mp4")},edit=dict(target=7,story=["x"],clips=self.spec["clips"],
                     observed_speech={"0":{"1":[4.1,4.7]}}))
        exported=production_plan.timeline(p,None)
        self.assertEqual(exported["clips"][0]["protect"],[[4.1,4.7]])
        self.assertRaisesRegex(ValueError,"受保护原声",roughcut.plan,exported,ROOT,False)


class TestChoices(unittest.TestCase):
    def setUp(self):
        self.c=json.loads((ROOT/"assets/cutbeats.json").read_text(encoding="utf8"))

    def test_avoid_hasty(self):
        spec=sequence.select(self.c)
        self.assertEqual(spec["clips"][1]["id"],"听懂")
        self.assertFalse(any(c["verified"] for c in spec["clips"]))
        self.assertEqual(roughcut.plan(spec,ROOT,False)[1],5.5)

    def test_intentional_tight_cut(self):
        self.c["gap_frames"][0][2]=6
        self.assertEqual(sequence.select(self.c)["clips"][1]["id"],"抢反应")

    def test_infeasible(self):
        self.c["limit"]=5.45
        self.assertRaisesRegex(ValueError,"节奏",sequence.select,self.c)

    def test_unknown(self):
        self.c["gap_frames"][0][0]="停下"
        self.assertRaisesRegex(ValueError,"放映顺序",sequence.select,self.c)

    def test_reversed(self):
        self.c["gap_frames"][0][0:2]=["手停","门内叫爸"]
        self.assertRaisesRegex(ValueError,"放映顺序",sequence.select,self.c)

    def test_unbound(self):
        self.c["stages"][0]["choices"][0]["marks"]={}
        self.assertRaisesRegex(ValueError,"标记不全",sequence.select,self.c)

    def test_skippable_stage(self):
        self.c["stages"].insert(1,dict(id="空镜",optional=True,choices=[
            dict(id="拖延",file="c.mp4",frames=[0,20],value={"清楚":99})]))
        self.c["limit"]=9
        self.assertEqual(sequence.select(self.c)["clips"][1]["id"],"听懂")


class TestRenderer(unittest.TestCase):
    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),"FFmpeg unavailable")
    def test_fractional_cuts_preserve_each_picture_boundary(self):
        binary,_=roughcut.renderer()
        with TemporaryDirectory() as root:
            base=Path(root)
            for i,color in enumerate(("black","gray")):
                # A white flash before the in point must never reappear.
                subprocess.check_call([binary,"-nostdin","-v","error","-f","lavfi","-i",
                    f"color={color}:s=80x48:r=30:d=1,drawbox=color=white:t=fill:enable='eq(n,0)'",
                    "-c:v","libx264",str(base/f"{i}.mp4")])
            spec=dict(fps=25,size=[80,48],target=3.36,video_only=True,
                      clips=[dict(id=str(i),file=f"{i%2}.mp4",src=[.01,.43],verified=True,
                                  replay="重复校准条，检查每个切点") for i in range(8)])
            out=base/"mix"
            roughcut.render(spec,*roughcut.plan(spec,base,True),out)
            raw=subprocess.check_output([binary,"-nostdin","-v","error","-i",str(out/"review.mp4"),
                 "-vf","scale=2:2,format=gray","-f","rawvideo","-"])
            levels=raw[::4]
            self.assertLess(max(levels),200)
            self.assertEqual([int(y>64) for y in levels],
                             [i%2 for i,n in enumerate((10,11,11,10,10,11,11,10)) for _ in range(n)])

    def test_explicit_wins(self):
        from unittest.mock import patch
        with patch.dict(roughcut.os.environ,{"CINE_FFMPEG":"manual"}), \
             patch.object(roughcut,"_renderer_flags",return_value="flags"):
            self.assertEqual(roughcut.renderer(),("manual","flags"))

    def test_explicit_error(self):
        from unittest.mock import patch
        with patch.dict(roughcut.os.environ,{"CINE_FFMPEG":"manual"}), \
             patch.object(roughcut,"_renderer_flags",side_effect=ValueError("不兼容")):
            self.assertRaisesRegex(ValueError,"指定版本",roughcut.renderer)

    def test_good_default_no_import(self):
        from unittest.mock import patch
        with patch.dict(roughcut.os.environ,{"CINE_FFMPEG":""}), \
             patch.object(roughcut,"_renderer_flags",return_value="flags"):
            self.assertEqual(roughcut.renderer(),("ffmpeg","flags"))

    def test_legacy_uses_optional_local(self):
        from unittest.mock import patch,Mock
        with patch.dict(roughcut.os.environ,{"CINE_FFMPEG":""}), \
             patch.dict("sys.modules",{"imageio_ffmpeg":Mock(get_ffmpeg_exe=lambda:__file__)}), \
             patch.object(roughcut,"_renderer_flags",side_effect=[ValueError("缺功能"),"flags"]), \
             patch("sys.stderr"):
            self.assertEqual(roughcut.renderer(),(__file__,"flags"))
