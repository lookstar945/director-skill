"""Offline native and separate speech hand-offs. No platform, generated speech or billing."""
from pathlib import Path
import json
import shutil
import subprocess
import tempfile
from types import SimpleNamespace
from unittest import TestCase,skipUnless

import director
import director_worker
import production_plan
import roughcut
import speech_direction as speech
import test_conductor as fixture

def example():
    return json.loads((Path(__file__).resolve().parents[1]/"assets"/"mixed-speech.json").read_bytes())

def line(kind="dialogue",**opts):
    return dict(kind=kind,speaker="女匠",text="松手！",**opts)

def native(*events):
    return dict(spoken=True,offscreen=True,events=list(events))

def plan_rows():
    narration=dict(kind="narration",speaker="成年徒弟",text=example()["jobs"]["recall"]["prompt"],continuous=True)
    return {"pull":native(line(),narration),"ridge":native(narration)}


class Routing(TestCase):
    def test_classes(self):
        plan=native(line(),line("offscreen"),line("inner",short=True),line("inner"),
                    line("inner",short=True,continuous=True),line("narration"),line(via="separate"),
                    line(via="recording"),line("narration",via="native"))
        routes=speech.route(plan)
        self.assertEqual([r["track"] for r in routes],
                         ["native","native","native","inner","inner","narration","adr","adr","native"])
        self.assertEqual(routes[7]["via"],"recording")
        self.assertTrue(all(routes[i]["mouth"]=="画外" for i in (1,2,3,4,5,8)))
        self.assertEqual(speech.route({"events":[]}),[])

    def test_do_not_guess_capability(self):
        self.assertEqual(speech.route(dict(events=[line()]))[0]["track"],"adr")
        plan=dict(spoken=True,events=[line("inner",short=True)])
        self.assertEqual(speech.route(plan)[0]["via"],"separate")
        for value in (dict(events=[line(via="native")]),dict(events=[line(sample="voice")]),
                      dict(events=[line("words")]),dict(spoken="yes",events=[]),native(dict(text="拍桌子"))):
            with self.assertRaises(ValueError):speech.route(value)

    def test_timbre_only(self):
        job=example()["jobs"]["pull"]
        job["beats"]=job["beats"][:1]
        job["refs"]={"@音频1":"demo"}
        job["prompt"]="@音频1 仅参考女匠音色。"+job["prompt"]
        jobs=dict(demo=dict(kind="voice",speaker="女匠",track="reference"))
        choice=native(line(sample="demo"))
        speech.check_shot("a",choice,job,jobs)
        for bad in [dict(track="adr"),dict(speaker="徒弟")]:
            with self.assertRaisesRegex(ValueError,"音色样本"):
                speech.check_shot("a",choice,job,{"demo":dict(jobs["demo"],**bad)})

    def test_recording_and_native_thought(self):
        job=example()["jobs"]["ridge"]
        jobs=example()["jobs"]
        decision=plan_rows()["ridge"]
        decision["events"][0]["via"]="recording"
        with self.assertRaisesRegex(ValueError,"实录"):
            speech.check_shot("a",decision,job,jobs)
        jobs["recall"]=dict(kind="voice",speaker="成年徒弟",track="narration",file="x.wav",
                            transcript=jobs["recall"]["prompt"])
        speech.check_shot("a",decision,job,jobs)
        job["beats"]=[dict(speaker="女匠",line="松手！",mouth="画外")]
        speech.check_shot("a",native(line("inner",short=True)),job,jobs)
        job["beats"][0]["mouth"]="女匠"
        with self.assertRaisesRegex(ValueError,"动嘴"):
            speech.check_shot("a",native(line("inner",short=True)),job,jobs)

    def test_crosscut_voice_and_no_prompt_leakage(self):
        p=example()
        summary=director.execute("plan",plan=p)
        for k in ("pull","ridge"):
            self.assertEqual(summary[k]["needs"],["recall"])
            self.assertNotIn("我以为",summary[k]["request"]["prompt"])
            self.assertNotIn("voice_src",str(summary[k]["request"]))
            self.assertEqual(summary[k]["request"]["prompt"].count("松手！"),int(k=="pull"))
        self.assertEqual(summary["recall"]["request"]["prompt"],p["jobs"]["recall"]["prompt"])
        p["jobs"]["ridge"]["prompt"]+=p["jobs"]["recall"]["prompt"]
        with self.assertRaises(ValueError):director.execute("plan",plan=p)

    def test_slice_before_dispatch(self):
        p=example()
        jobs=production_plan.compile_plan(p,director.routes(p))[0]["jobs"]
        pr=SimpleNamespace(jobs=jobs,records={"recall":{"duration":4}},blocked=lambda _:[])
        for key in ("pull","ridge"):
            self.assertEqual(director.Project.inputs(pr,key),({},{}))
        pr.records["recall"]["duration"]=3.5
        with self.assertRaisesRegex(ValueError,"超出实际录音"):director.Project.inputs(pr,"ridge")
        del jobs["pull"]["beats"][-1]["voice_src"]
        with self.assertRaisesRegex(ValueError,"实长超过"):director.Project.inputs(pr,"pull")

    def test_cut_checks_the_approved_run_not_just_each_beat(self):
        wf=dict(prompt_version=2,decisions={"shots":{"shots":{
            k:dict(speech_plan=v) for k,v in plan_rows().items()}}})
        p=example()
        self.assertTrue(speech.route(plan_rows()["ridge"])[0]["continuous"])
        def check():
            return production_plan.compile_plan(p,p["adapters"],workflow=wf)
        check()
        item=p["edit"]["voices"][0]
        extra=dict(item,id="extra",at=6,src=[0,2],window=[6,8])
        p["edit"]["voices"].append(extra)
        with self.assertRaisesRegex(ValueError,"重播"):check()
        production_plan.compile_plan(p,p["adapters"])  # No direction on a legacy edit.
        extra["intentional_echo"]=True
        check()
        item["intentional_echo"]=True
        with self.assertRaisesRegex(ValueError,"连续采用"):check()
        item.update(src=[0,2],window=[2,4],intentional_echo=False)
        extra.update(at=4,src=[2,4],window=[4,6],intentional_echo=False)
        p["edit"]["voices"].reverse()
        check()
        extra["src"]=[0,2]
        p["jobs"]["ridge"]["beats"][0]["voice_src"]=[0,2]
        with self.assertRaisesRegex(ValueError,"重播"):check()

    def test_level_cut_inside_voice_slice(self):
        beat=dict(voice="memory",voice_src=[1,3])
        parts=[dict(asset="memory",at=5,src=[2,4],gain=.7),
               dict(asset="memory",at=3,src=[0,1.25]),dict(asset="memory",at=4.25,src=[1.25,2])]
        speech.check_slice(beat,parts,4,6)
        for change in (dict(at=5.1),dict(src=[2.1,4]),dict(asset="other"),dict(at=4.8,src=[1.8,4])):
            with self.assertRaises(ValueError):
                speech.check_slice(beat,[dict(parts[0],**change),*parts[1:]],4,6)

    def test_wrong_slice(self):
        for pos in [[0,2],[2,4.2],[1,1],None]:
            p=example()
            p["jobs"]["ridge"]["beats"][0]["voice_src"]=pos
            with self.assertRaises(ValueError):director.execute("plan",plan=p)
        p=example()
        p["jobs"]["pull"]["beats"][0]["voice_src"]=[0,1]
        with self.assertRaises(ValueError):director.execute("plan",plan=p)

    def test_no_double_or_muted_speech(self):
        for bad in ("mute","duplicate","mouth","reference","native"):
            p=example()
            if bad=="mute":p["edit"]["clips"][0]["gain"]=0
            if bad=="duplicate":p["jobs"]["pull"]["beats"][0]["voice"]="recall"
            if bad=="mouth":p["jobs"]["ridge"]["beats"][0]["mouth"]="女匠"
            if bad=="reference":p["jobs"]["recall"]["track"]="reference"
            if bad=="native":p["adapters"]["cam"]["native"]=False
            with self.subTest(bad=bad),self.assertRaises(ValueError):director.execute("plan",plan=p)


class Flow(TestCase):
    setUp=fixture.Direction.setUp
    do=fixture.Direction.do
    send=fixture.Direction.send

    def prepare(self):
        p=self.do("begin",brief="女匠喊松手，成年徒弟旁白跨镜讲述",music_policy="off")
        p=self.send(p,fixture.draft("scope"))
        self.assertIn("优先随视频生成",p["speech"]["policy"])
        p=self.send(p,fixture.draft("story"))
        p=self.send(p,dict(画风="三维",光色="侧光",构图="肩后",assets={}))
        self.assertIn("speech_plan",p["speech"]["format"])
        rows={k:dict(action="线绷紧",camera="侧拍",continuity="石阶",refs=[],speech_plan=decision)
              for k,decision in plan_rows().items()}
        return self.send(p,dict(排时与声音="原声加后期旁白",镜间承接="同一根线",shots=rows))

    def test_direction(self):
        p=self.prepare()
        self.assertEqual(p["speech"]["by_shot"]["pull"][0]["via"],"native")
        self.assertIn("跨镜断句",director_worker.request(p,{}))
        self.assertEqual(self.do("next")["ticket"],p["ticket"])
        proposal=example()
        del proposal["edit"]
        p=self.send(p,dict(plan=proposal))
        self.assertEqual(p["remaining"],0)
        self.assertEqual(p["key"],"recall")

    def test_do_not_record_one_utterance_twice(self):
        p=self.prepare()
        proposal=example()
        del proposal["edit"]
        proposal["jobs"]["again"]=proposal["jobs"]["recall"].copy()
        proposal["jobs"]["ridge"]["beats"][0]["voice"]="again"
        with self.assertRaisesRegex(ValueError,"同一人声任务"):
            self.send(p,dict(plan=proposal))
        self.assertEqual(self.do("next")["ticket"],p["ticket"])

    def test_wrong_track(self):
        p=self.prepare()
        proposal=example()
        del proposal["edit"]
        proposal["jobs"]["recall"]["track"]="inner"
        with self.assertRaisesRegex(ValueError,"独立声轨"):
            self.send(p,dict(plan=proposal))

    def test_legacy_unchanged(self):
        with fixture.legacy_start():
            p=self.do("begin",brief="旧版")
            self.assertNotIn("speech",p)


class Mix(TestCase):
    @skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),"FFmpeg unavailable")
    def test_two_takes_with_continuous_stem(self):
        # Local calibration signals only. No speech imitation, sound design or music.
        from array import array
        def run(args):
            return subprocess.check_output(["ffmpeg","-v","error","-nostdin",*args])
        with tempfile.TemporaryDirectory() as folder:
            base=Path(folder)
            p=example()
            p["edit"]["size"]=[160,90]
            data,_,_=production_plan.compile_plan(p,director.routes(p))
            records={}
            for key in ("pull","ridge","recall"):
                movie=key!="recall"
                dest=base/(key+(".mp4" if movie else ".wav"))
                video=["-f","lavfi","-i","color=s=160x90:r=25:d=4"] if movie else []
                hz=410 if movie else 890
                run([*video,"-f","lavfi","-i",f"sine=frequency={hz}:duration=4:sample_rate=48000",str(dest)])
                records[key]=dict(path=dest.name,phase="approved",duration=4)
            spec=production_plan.timeline(data,records)
            out=base/"mixed"
            roughcut.render(spec,*roughcut.plan(spec,base,True),out)
            def peak(name,at):
                content=run(["-i",str(out/name),"-ss",str(at),"-t","0.15","-ac","1","-f","s16le","-"])
                return max(map(abs,array("h",content)))
            self.assertTrue((out/"review.mp4").exists())
            for time in (1,3.8,4.1,7):
                self.assertGreater(peak("native.wav",time),100)
                level=peak("002-narration.wav",time)
                self.assertEqual(level>100,2<=time<6)
