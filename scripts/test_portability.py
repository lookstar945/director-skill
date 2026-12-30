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

    def test_scene_cuts_keep_wire_and_respect_limits(self):
        import promptcheck, storylink
        text=('retention_analysis: matches [Shot 2].\ndetailed_description: Chalk on slate.\n'
              '[Shot 1] She points to "[Shot 2]".\n[Shot 2] At 00:01.750, The slate cracks.\n'
              'overall_soundscape: A snap.\nnon_diegetic_music: N/A')
        self.job.update(prompt=text)
        with self.assertRaisesRegex(ValueError,"镜数"):
            self.plan()
        self.cap.update(max_shots=2)
        self.assertEqual(self.plan()["prompt"],text)
        self.assertEqual(list(promptcheck.shot_bodies(text)),['She points to "[Shot 2]".',"The slate cracks."])
        self.assertEqual([c[2:] for c in promptcheck.scene_cuts(text,4)],[(0,1.75),(1.75,4)])
        lo,hi=storylink.limits(text,dict(shot=2,id="s"))
        self.assertEqual(text[lo:hi].strip(),"The slate cracks.")
        import shotmap
        shots=[dict(id=k,job="stage",lane="now",scene="s",seconds=t,start=a,end=b)
               for k,t,a,b in (("a",1.75,"She","points"),("b",2.25,"slate","cracks"))]
        self.assertEqual(shotmap.bind(dict(self.data,shotmap={"shots":shots}),shots)["b"].strip(),"The slate cracks.")
        for bad in ("00:00.000","00:04.000","00:01.2"):
            self.job.update(prompt=text.replace("00:01.750",bad))
            with self.assertRaisesRegex(ValueError,"切点"):
                self.plan()

    def test_multimodal_cut_scope(self):
        import promptcheck
        base="integrated_multimodal_description: [Shot 1] A bell rings."
        for tail in (" [Shot 2] At 00:02.500, The rope swings.", "\n[Shot 2] At 2.5 seconds, The rope swings."):
            self.assertEqual(list(promptcheck.shot_bodies(base+tail)),["A bell rings.","The rope swings."])
        self.assertEqual(promptcheck.scene_cuts("detailed_description: single tracking take."),[])
        self.assertEqual(promptcheck.scene_cuts('She says "Look. [Shot 1]".'),[])
        with self.assertRaisesRegex(ValueError,"首镜"):
            promptcheck.scene_cuts(base.replace("A bell","At 00:00.000, A bell"))

    def test_timeline_slots_and_wire(self):
        self.cap.update(mode="keyframes",images=3,syntax="english_at")
        self.data["jobs"].update({k:dict(kind="image",role="frame",file=k+".png") for k in "abc"})
        self.job.update(refs={"@图片3":"c","@图片1":"a","@图片2":"b"},
                        frame_times={"@图片2":1.75,"@图片3":4,"@图片1":0},
                        prompt="从@图片1翻起一角，中途露出@图片2的花纹，落手时摊成@图片3。")
        actual=self.plan()
        self.assertEqual(actual["frame_times"],self.job["frame_times"])
        self.assertIn("@Image2",actual["prompt"])
        for t in (0,4,-1,None,True,"2"):
            self.job["frame_times"]["@图片2"]=t
            self.assertRaises(ValueError,self.plan)
        self.job.update(refs={"@图片1":"b"},frame_times={"@图片1":2},prompt="中间露出@图片1，再落手。")
        self.assertEqual(self.plan()["frame_times"],{"@图片1":2})
        self.cap["mode"]="reference"
        self.assertRaisesRegex(ValueError,"frame_times",self.plan)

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

    def test_plain_inline_accepts_reuse_but_checks_media_and_limits(self):
        self.cap.update(mode="reference",images=1,video=1)
        self.data["jobs"].update(v=dict(kind="video",file="a.mp4"),
                                 f=dict(kind="image",role="frame",file="b.png"))
        good="借@视频1的前倾速度，侧看指尖点下，@图片1的漆盒纹丝不动。回弹仍依@视频1。"
        self.job.update(refs={"@图片1":"f","@视频1":"v"},prompt=good)
        original=deepcopy(self.data)
        self.assertEqual(self.plan()["prompt"],good)
        self.assertEqual(self.data,original)
        for bad in (good.replace("@图片1","@图片2"),good.replace("@图片1",""),good+"@视频9",
                    "【乱序】\n"+good,"详见上文"+good,"镜1｜"+good+"\n镜2｜风停了。"):
            self.job["prompt"]=bad
            self.assertRaises(ValueError,self.plan)
        self.job["prompt"]=good
        self.cap.update(prompt_bytes=len(good.encode())-1)
        self.assertRaisesRegex(ValueError,"prompt_bytes",self.plan)
        self.cap.update(prompt_format="standard",prompt_bytes=1024)
        self.assertRaisesRegex(ValueError,"栏目",self.plan)

    def test_inline_dialogue_keeps_voice_and_exact_line(self):
        self.cap.update(native=True)
        self.data["voices"]={"客":dict(tone="近声")}
        self.job.update(native=True,beats=[dict(line="来。",speech=1,speaker="客",action=1,hold=.3)],
                        prompt="{{voice:客}}。客人低声说「来。」松开手。")
        self.assertEqual(self.plan()["prompt"],"近声。客人低声说「来。」松开手。")
        self.job["prompt"]="客人低声说「来。」松开手。"
        self.assertRaisesRegex(ValueError,"声线",self.plan)
        self.job["prompt"]="{{voice:客}}。客人伸手。"
        self.assertRaisesRegex(ValueError,"原句",self.plan)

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

    def test_bound_image_mentions_are_optional_but_must_exist(self):
        self.data["jobs"]["plate"] = dict(kind="image", role="frame", reason="composition",
                                          route="art", prompt="沿用@图片9的取景")
        self.data["adapters"]["art"] = dict(driver="agent", model="draw", kind="image", images=1)
        with self.assertRaisesRegex(ValueError, "@图片9"):
            self.plan()
        self.data["jobs"]["plate"].update(prompt="只画一片花瓣")
        self.plan()

    def test_builtin_preview_tracks_the_actual_video_text(self):
        import studio
        p=dict(version=1,jobs={
            "f":dict(kind="image",role="frame",file="f.png"),
            "v":dict(kind="video",route="fal-reference",options=dict(aspect_ratio="9:16"),
                     seconds=5,native=False,refs={"@图片1":"f"},handles=[0,0],
                     beats=[dict(action=4,hold=1)],
                     prompt="【参考素材】\n@图片1 杯口。\n【逐镜演绎】\n镜1｜0–5秒 水从杯口溢出。")})
        request=director.execute("plan",plan=p)["v"]
        text=providers.make_body(providers.profiles()["fal-reference"],request["request"],
                                 {"@图片1":{"uri":"f"}})["prompt"]
        self.assertEqual(request["labels"],{"@图片1":"@Image1"})
        self.assertEqual(request["wire_prompt"],text)
        self.assertIn("@图片1",request["request"]["prompt"])
        self.assertIn(studio.h(text),studio.board(p))

    def test_provider_rewrites_only_numbered_inputs(self):
        p = providers.profiles()["fal-reference"]
        files = {"@图片1":{"uri":"face"}, "@视频1":{"uri":"move"}, "@音频1":{"uri":"line"}}
        j = dict(kind="video", seconds=4, native=True,
                 prompt="照@图片1。@视频1 只借运动，@音频1 只借语气。门楣印「@图片社」。")
        body = providers.make_body(p, j, files)
        self.assertEqual(body["prompt"], "照@Image1。@Video1 只借运动，@Audio1 只借语气。门楣印「@图片社」。")
        for tag in ("@Image2", "@Video9", "@Audio0"):
            with self.subTest(tag=tag), self.assertRaisesRegex(ValueError,tag):
                providers.make_body(p,dict(j,prompt=j["prompt"]+tag),files)

    def test_fal_literal_number_not_rewritten(self):
        for mode in ("first","ends","reference"):
            cap=providers.profiles()["fal-"+mode]
            refs={"@图片1":"photo"}
            for literal in ("“@图片1号店”","「@图片1」","<d>@图片1</d>"):
                with self.assertRaisesRegex(ValueError,"字样"):
                    providers.wire_prompt(cap,"参考@图片1。玻璃上写着"+literal,refs)
            self.assertIn("“@图片社”",providers.wire_prompt(cap,"参考@图片1。保留“@图片社”",refs))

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

    def test_host_accepts_named_slots_without_changing_bindings(self):
        self.cap.update(mode="reference",images=1,video=1)
        self.data["jobs"].update(v=dict(kind="video",file="a.mp4"),f=dict(kind="image",role="frame",file="b.png"))
        refs={"@视频1":"v","@图片1":"f"}
        draft="依@视频1找@图片1，落幅照@图片1。招牌「@图片社」。"
        self.job.update(refs=refs,prompt=draft)
        for syntax,a,b in (("at","@视频1","@图片1"),("natural","视频1","图1"),("short_at","@视频1","@图1"),
                           ("english_at","@Video1","@Image1")):
            text=draft.replace("@视频1",a).replace("@图片1",b)
            self.cap.update(syntax=syntax,chars=len(text),prompt_bytes=len(text.encode()))
            expected,order=segmentreview.delivery(draft,dict(slots=refs,need=refs),syntax)
            self.assertEqual(order["图片"],[dict(label=b,asset="f")])
            self.assertEqual(expected,text)
            self.assertEqual(self.plan()["prompt"],text)
            self.assertEqual(self.job["prompt"],draft)
            self.cap["prompt_bytes"]-=1
            self.assertRaisesRegex(ValueError,"prompt_bytes",self.plan)
            self.cap.pop("prompt_bytes")
            self.cap["chars"]-=1
            self.assertRaisesRegex(ValueError,"chars",self.plan)
        self.cap.pop("chars")
        self.cap["syntax"]="auto"
        self.assertRaisesRegex(ValueError,"编号格式",self.plan)
        self.cap["syntax"]="english_at"
        self.job["prompt"]=draft+"@Video1"
        self.assertRaisesRegex(ValueError,"混有英文编号",self.plan)
        self.cap["syntax"]="natural"
        for wrong in ("图9","@图1","图片7","视频2","“@图片1”","「@视频1」",'"@图片1"'):
            self.job["prompt"]=draft+wrong
            self.assertRaises(ValueError,self.plan)
        self.job["prompt"]=draft
        self.data["locks"]=[dict(asset="stage",text="招牌「@图片社」")]
        self.plan()
        self.data["locks"][0]["text"]="找@图片1"
        self.assertRaisesRegex(ValueError,"锁定原文",self.plan)

    def test_quoted_slots_and_possessives(self):
        refs={"@图片1":"f"}
        for syntax in ("english_at","natural","short_at","h3"):
            name=providers.slot_names(refs,syntax)["@图片1"]
            for s in ("Mia's cat in @图片1 holds the boy's key.",
                      "The actors' marks in @图片1 match the dancers' shoes.",
                      "«Attendons» beside @图片1. <d>[English] Don't.</d>"):
                self.assertEqual(providers.numbered(s,refs,syntax),s.replace("@图片1",name))
            for s in ("招牌写「@图片1」。","<d>[Chinese] 看\n@图片1。</d>",
                      "He says 'Read the boys' names in @图片1.'", 'Sie sagt „@图片1“.'):
                self.assertRaisesRegex(ValueError,"拆分",providers.numbered,s,refs,syntax)

    def test_h3_planned_lines_belong_to_speakers_and_shots(self):
        self.cap.update(mode="reference",images=1,audio=2,native=True,max_shots=2,syntax="h3")
        self.data["jobs"].update(i=dict(kind="image",role="frame",file="s.png"),
           a=dict(kind="voice",track="reference",speaker="甲",file="a.wav"),
           b=dict(kind="voice",track="reference",speaker="乙",file="b.wav"))
        self.data["voices"]={"甲":dict(tone="low"),"乙":dict(tone="bright")}
        text=("subject_definitions:\n@图片1 is the landing.\n@音频1 guides (S2).\n@音频2 guides (S1).\n"
              "summary: 回来！\ndetailed_description:\n[Shot 1] {{voice:甲}} (S1) says, <d>[Chinese] 回来！</d>\n"
              "[Shot 2] At 00:02.000, {{voice:乙}} (S2) answers, <d>[Chinese] 快了。</d>\n"
              "overall_soundscape: Gravel.")
        self.job.update(refs={"@图片1":"i","@音频1":"b","@音频2":"a"},handles=[0,0],prompt=text,native=True,
             beats=[dict(speaker=k,line=s,action=.5,speech=1,hold=.5) for k,s in [("甲","回来！"),("乙","快了。")]])
        self.assertIn("<Audio 1> guides (S2)",self.plan()["prompt"])
        for a,b in [("1 guides (S2)","1 guides (S1)"),("00:02.000","00:00.500"),
                    ("(S2) answers","(S1) answers"),("<d>[Chinese] 回来！</d>",""),
                    ("快了。</d>","快了。</d> <d>[Chinese] 来。</d>")]:
            self.job["prompt"]=text.replace(a,b)
            with self.assertRaises(ValueError):
                self.plan()

        self.job["prompt"]=text.replace("<d>[Chinese] 快了。</d>","")+ " <d>[Chinese] 快了。</d>"
        with self.assertRaises(ValueError):
            self.plan()

    def test_h3_crosscut_fragments(self):
        self.cap.update(native=True,max_shots=2,syntax="h3")
        self.data["voices"]={"甲":dict(tone="light")}
        self.job.update(native=True,handles=[0,0],
            beats=[dict(speaker="甲",line=s,action=.5,speech=1,hold=.5) for s in ["你看，","下雪了。"]],
            prompt=("integrated_multimodal_description: [Shot 1] {{voice:甲}} (S1) says <d>[Chinese] 你看，<scenetrans></d>\n"
                    "[Shot 2] At 00:02.000, (S1) continues across the cut <d>[Chinese] <scenetrans>下雪了。</d>"))
        self.assertEqual(self.plan()["prompt"].count("<scenetrans>"),2)
        self.job["prompt"]=self.job["prompt"].replace("<scenetrans>","",1)
        with self.assertRaisesRegex(ValueError,"上一镜"):
            self.plan()

    def test_h3_sync_track_attaches_only_source_file(self):
        self.cap.update(mode="edit",video=1,audio=1,total=2,syntax="h3",native=True)
        self.data["jobs"].update(src=dict(kind="video",file="b.mp4"),
                                 room=dict(kind="voice",track="reference",file="a.wav"))
        self.job.update(refs={"@音频1":"room","@视频1":"src"},native=True,
                        prompt="借@音频1的质感，保留@视频1的脚步声@视频1[原声2]。")
        row=director.execute("plan",plan=self.data)["stage"]
        self.assertEqual(row["request"]["source_audio"],{"<Audio 2>":"@视频1"})
        self.assertEqual(row["request"]["prompt"],"借<Audio 1>的质感，保留<Video 1>的脚步声<Audio 2>。")
        self.assertEqual(row["refs"],self.job["refs"])
        self.assertEqual(set(row["labels"]),set(self.job["refs"]))
        for bad in ("@视频1[原声1]","@视频1[原声3]","@音频1[原声2]","@视频1[原声2][原声3]","“@视频1[原声2]”"):
            self.job.update(prompt="@视频1与@音频1。"+bad)
            with self.assertRaises(ValueError):
                self.plan()
        self.job.update(prompt="@视频1[原声保留]与@音频1。")
        self.assertNotIn("source_audio",self.plan())

    def test_h3_subjects_and_actual_image_labels(self):
        self.cap.update(mode="reference",images=2,syntax="h3")
        self.data["jobs"].update({x:dict(kind="image",role="frame",file=x+".png") for x in "ab"})
        self.job.update(refs={"@图片1":"a","@图片2":"b"},prompt="<Subject 1> in @图片2 crosses @图片1.")
        self.assertEqual(self.plan()["prompt"],"<Subject 1> in <Picture 2> crosses <Picture 1>.")
        self.cap.update(mode="ends")
        self.job.update(prompt="From @图片1 to @图片2.")
        self.assertEqual(self.plan()["prompt"],"From Picture 1 to Picture 2.")
        for label in ("<Picture 3>","@Image2","<Video 1>"):
            self.job["prompt"]="Move from @图片1 to @图片2 with "+label
            self.assertRaises(ValueError,self.plan)

    def test_preview_edit_and_extend_need_source(self):
        for mode in ("edit","extend"):
            cfg=dict(mode=mode,seconds=[3,6],limits=[1,1,0])
            self.assertTrue(segmentreview.limits(cfg,"镜",{"图片":["店"]},4))
            self.assertFalse(segmentreview.limits(cfg,"镜",{"视频":["原"]},4))

    def test_preview_limits(self):
        cap=dict(mode="text",seconds=[3,6],durations=[4,8],limits=[0,0,0],prompt_format="plain",chars=2)
        msg="【逐镜演绎】\n落水"
        self.assertEqual(segmentreview.limits(cap,msg,{},4),[])
        self.assertTrue(segmentreview.limits(cap,msg,{},5))

if __name__=="__main__":
    unittest.main()
