"""No network or paid calls. Mock file bytes only test state and packaging."""
from copy import deepcopy
from pathlib import Path
import tempfile
import unittest
import director
import conform
import critique
import transfercheck

ROOT=Path(__file__).resolve().parents[1]

def versions():
    before=director.read(ROOT/"assets/ensemble.json")
    before.pop("shotmap")
    long=before["jobs"]["ask"]
    before["jobs"]={"ask":long}
    other=deepcopy(before)
    cap=other["adapters"]["cam"]
    cap.update(model="离线短档",durations=[4],max_seconds=4,max_shots=1,prompt_format="plain")
    other["jobs"]={}
    shots=long["prompt"].split("【逐镜演绎】\n")[1].splitlines()
    setting=long["prompt"].split("沈砚{{voice:")[0]
    for i,(beat,shot) in enumerate(zip(long["beats"],shots)):
        actor=beat["speaker"]
        source=setting+actor+"{{voice:"+actor+"}}。\n【逐镜演绎】\n"+shot.split("秒 ",1)[1]
        other["jobs"][str(i+1)]={**long,"beats":[deepcopy(beat)],"seconds":4,"prompt":source}
    guide={"from":["ask"],"to":["1","2","3"],"anchors":[[1,"平举木棍"],[2,"船上有孩子。"],[3,"喉结动了一下"]]}
    return before,other,guide


class Transfer(unittest.TestCase):
    def setUp(self):
        self.a,self.b,self.guide=versions()
        self.jobs=self.b["jobs"]

    def compare(self):
        return transfercheck.compare(self.a,self.b,self.guide)

    def test_split(self):
        result=self.compare()
        self.assertEqual(result["segments"],[1,3])
        self.assertFalse(result["review"] or result["submitted"] or result["media_verified"])

    def test_no_omission(self):
        self.guide["to"].pop()
        self.assertRaisesRegex(ValueError,"漏段",self.compare)

    def test_actor(self):
        self.b["voices"]["沈砚"]["actor"]="旁人"
        self.jobs["1"]["beats"][0]["mouth"]="旁人"
        self.assertRaisesRegex(ValueError,"角色",self.compare)

    def test_reaction(self):
        self.jobs["2"]["beats"][0]["reaction"]=.3
        self.assertIn("缩短 reaction",self.compare()["review"][0])

    def test_continuous(self):
        self.a["jobs"]["ask"]["beats"][0]["lock_next"]=True
        self.assertRaisesRegex(ValueError,"不可拆",self.compare)

    def test_original_line(self):
        j=self.jobs["3"]
        j["beats"][0]["line"]="你的孩子。"
        j["prompt"]=j["prompt"].replace("你儿子也在。","你的孩子。")
        self.assertRaisesRegex(ValueError,"原句",self.compare)

    def test_forgot_action(self):
        j=self.jobs["3"]
        j["prompt"]=j["prompt"].replace("喉结动了一下","一动不动")
        self.assertRaisesRegex(ValueError,"锁定动作",self.compare)

    def test_no_anchors(self):
        self.guide["anchors"]=[]
        self.assertRaisesRegex(ValueError,"逐镜原文",self.compare)

    def test_voice_tone(self):
        self.b["voices"]["沈砚"]["tone"]="气若游丝"
        self.assertIn("核对 voice",self.compare()["review"][0])


def fixture():
    spec=dict(target=4,story=["触碰"],
              clips=[dict(id="cut",asset="v",src=[1,5],events=[["触碰",2,3]])],
              rhythm=dict(marks={"停手":dict(clip="cut",track="picture",src=[3,4])}))
    check=dict(mark="停手",keep="先碰后停",change="光色可换")
    return dict(version=1,jobs={"v":dict(kind="video",file="take.mp4")},edit=spec,
                inspection=dict(targets=["犹豫"],conform={"犹豫":check}))


class Window(unittest.TestCase):
    def setUp(self):
        self.p=fixture()
        self.q=self.p["inspection"]["conform"]["犹豫"]
        self.table=conform.resolve(self.p)
        self.doc=conform.bind(critique.blank(["犹豫"],"digest"),self.table)
        self.item=self.doc["items"][0]
        self.item.update(decision="keep",observation="手收回",effect="迟疑",reason="停住")

    def test_offset(self):
        self.assertEqual(self.item["at"],[2,3])
        conform.verify(self.doc,self.table)

    def test_wrong_position(self):
        self.item["at"]=[.1,.8]
        self.assertRaisesRegex(ValueError,"指定成片窗口",conform.verify,self.doc,self.table)

    def test_changed_intent(self):
        self.q["keep"]="改为握拳"
        self.assertRaisesRegex(ValueError,"验收依据已变",conform.verify,self.doc,conform.resolve(self.p))

    def test_missing_mark(self):
        self.q["mark"]="新动作"
        self.assertRaisesRegex(ValueError,"时间轴标记",director.execute,"plan",plan=self.p)

    def test_path_scope(self):
        self.q["reference"]=dict(file="../escape",sha256="a"*64,src=[1,2])
        self.assertRaisesRegex(ValueError,"参考路径",conform.resolve,self.p)

    def test_cannot_invent_evidence(self):
        self.q["reference"]=dict(file="prev.mp4",sha256="a"*64,src=[1,2])
        table=conform.resolve(self.p)
        conform.bind(self.doc,table)
        self.assertRaisesRegex(ValueError,"缺参考片观察",conform.verify,self.doc,table)

    def test_pending(self):
        self.item.update(decision="pending",at=[])
        self.assertEqual(critique.assess(self.doc,["犹豫"],"digest",4),["犹豫"])

    def test_missing_ref(self):
        self.q["reference"]=dict(file="none.mp4",sha256="a"*64,src=[1,2])
        self.assertRaisesRegex(ValueError,"本地视频",conform.sources,conform.resolve(self.p),ROOT)


class Export(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home=Path(tmp.name).resolve()
        self.p=fixture()
        take=self.home/"take.mp4"
        take.write_bytes(b"timeline fixture")
        director.execute("create",self.home,plan=self.p)
        db=director.read(self.home/"director.json")
        db["records"]["v"].update(phase="approved",path=take.name,sha256=director.sha(take))
        self.out=self.home/"media"
        self.out.mkdir()
        m=self.out/"review.mp4"
        m.write_bytes(b"review fixture")
        stem=self.out/"native.wav"
        stem.write_bytes(b"stem fixture")
        timeline=director.timeline(self.p,db["records"])
        timeline["clips"][0]["file"]=str(take)
        director.write(self.out/"plan.json",timeline)
        h=director.sha(m)
        db["current"]=dict(phase="review",duration=4,path="media/review.mp4",sha256=h,stems={"native.wav":director.sha(stem)})
        director.write(self.home/"director.json",db)
        doc=conform.bind(critique.blank(["犹豫"],h),conform.resolve(self.p))
        doc["items"][0].update(decision="keep",observation="合手",effect="停顿",reason="核验样例")
        director.execute("finish",self.home,sha256=h,note="fixture",critique=doc)

    def export(self):
        return director.execute("export",self.home,include_stems=True)

    def relocate(self,wrong_name=False):
        db=director.read(self.home/"director.json")
        spec=director.timeline(self.p,db["records"])
        inputs=[(i["asset"],db["records"][i["asset"]]["sha256"]) for i in director.tracks(spec)]
        db["current"]["media_id"]=director.digest([spec,inputs])
        director.write(self.home/"director.json",db)
        spec["clips"][0]["file"]=str(self.home.parent/"absent"/("other.mp4" if wrong_name else "take.mp4"))
        director.write(self.out/"plan.json",spec)

    def test_relocated_project_without_old_root(self):
        self.relocate()
        before=(self.out/"plan.json").read_bytes()
        self.assertTrue(self.export()["relocated"])
        self.assertEqual(before,(self.out/"plan.json").read_bytes())

    def test_relocation_cannot_change_filename(self):
        self.relocate(True)
        self.assertRaisesRegex(ValueError,"渲染剪辑单",self.export)

    def test_relocation_requires_matching_media_identity(self):
        self.relocate()
        d=director.read(self.home/"director.json")
        d["current"]["media_id"]="other"
        director.write(self.home/"director.json",d)
        self.assertRaisesRegex(ValueError,"渲染剪辑单",self.export)

    def test_no_stray_audio(self):
        (self.out/"private.wav").write_bytes(b"not for export")
        files=self.export()["files"]
        self.assertIn("native.wav",files)
        self.assertNotIn("private.wav",files)
        self.assertFalse(any(k.startswith("media/") for k in files))

    def test_changed_plan(self):
        doc=director.read(self.out/"plan.json")
        doc["clips"][0]["src"]=[0,4]
        director.write(self.out/"plan.json",doc)
        self.assertRaisesRegex(ValueError,"渲染剪辑单",self.export)

    def test_new_blocker(self):
        self.p["inspection"]["issues"]=[dict(id="缺镜",level="blocker",stage="finish",
                                            evidence="缺",fix="补",cause="裁掉")]
        director.execute("revise",self.home,revision=1,plan=self.p)
        self.assertRaisesRegex(ValueError,"缺镜",self.export)
        self.assertFalse(list(self.home.glob("delivery-*")))

    def test_altered_stem(self):
        (self.out/"native.wav").write_bytes(b"changed")
        self.assertRaisesRegex(ValueError,"分轨已变",self.export)

    def test_new_reference_terms(self):
        self.p["inspection"]["conform"]["犹豫"]["change"]="仅可换配乐"
        result=director.execute("revise",self.home,revision=1,plan=self.p)
        self.assertEqual(result["render"]["phase"],"review")
        self.assertNotIn("critique",result["render"])


class Transcript(unittest.TestCase):
    def setUp(self):
        from unittest.mock import patch
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name).resolve()
        p=fixture()
        p["inspection"]={"require_heard":True}
        self.heard=[dict(text="走吧",speaker="乙",at=[1,1.4])]
        p["edit"]["lines"]=deepcopy(self.heard)
        (self.root/"take.mp4").write_bytes(b"source")
        director.execute("create",self.root,plan=p)
        d=director.read(self.root/"director.json")
        d["records"]["v"].update(phase="approved",path="take.mp4",
                                 sha256=director.sha(self.root/"take.mp4"))
        path=self.root/"render"
        (path/"review").mkdir(parents=True)
        (path/"review.mp4").write_bytes(b"preview")
        director.write(path/"review"/"index.json",dict(points=[]))
        spec=director.timeline(p,d["records"])
        spec["clips"][0]["file"]=str(self.root/"take.mp4")
        director.write(path/"plan.json",spec)
        d["current"]=dict(phase="review",signature="legacy",path="render/review.mp4",
                          sha256=director.sha(path/"review.mp4"),duration=4,differences=[])
        director.write(self.root/"director.json",d)
        for mock in [patch("roughcut.probe",return_value=(6,True)),
                     patch("roughcut.render",side_effect=AssertionError("重复渲染"))]:
            mock.start()
            self.addCleanup(mock.stop)

    def reviewed(self):
        db=director.read(self.root/"director.json")
        db["current"]["signal_review"]=dict(pending=True)
        director.write(self.root/"director.json",db)
        cur=director.execute("render",self.root,heard=self.heard)
        return director.execute("finish",self.root,sha256=cur["sha256"],note="复看已核")

    def test_revision_preview_matches_reopen(self):
        import impact
        original=self.reviewed()
        old=director.read(self.root/"director.json")
        plan=deepcopy(old["plan"])
        plan["brief"]="她这次开口是在试探对方"
        diff=impact.compare(old,plan)
        self.assertEqual(diff["review_reasons"],["brief"])
        self.assertFalse(diff["direct"])
        cur=director.execute("revise",self.root,revision=1,plan=plan)["render"]
        self.assertEqual(cur["phase"],"review")
        self.assertTrue(cur["signal_review"]["pending"])
        self.assertNotIn("review_note",cur["signal_review"])
        self.assertNotIn("note",cur)
        self.assertEqual(director.execute("render",self.root)["sha256"],original["sha256"])
        self.assertRaisesRegex(ValueError,"先复核",director.execute,"export",self.root)

    def test_noop_preserves_approval(self):
        approved=self.reviewed()
        plan=director.read(self.root/"director.json")["plan"]
        cur=director.execute("revise",self.root,revision=1,plan=plan)["render"]
        self.assertEqual(cur,approved)

    def test_new_transcript_clears_signal_note_but_keeps_difference(self):
        self.reviewed()
        bad=[dict(self.heard[0],speaker="甲")]
        cur=director.execute("render",self.root,heard=bad)
        self.assertTrue(cur["signal_review"]["pending"])
        self.assertNotIn("review_note",cur["signal_review"])
        plan=director.read(self.root/"director.json")["plan"]
        plan["brief"]="复核身份"
        result=director.execute("revise",self.root,revision=1,plan=plan)
        self.assertEqual(result["render"]["phase"],"differences")
        self.assertTrue(result["render"]["differences"])

    def test_replaced_render_without_targets(self):
        director.execute("render",self.root,heard=self.heard)
        pr=director.Project(self.root)
        (self.root/"render/review.mp4").write_bytes(b"other preview")
        self.assertRaisesRegex(ValueError,"成片文件已变更",pr.finish,pr.db["current"]["sha256"],"观察")
        self.assertEqual(pr.db["current"]["phase"],"review")

    def test_boolean_is_not_a_submission_limit_or_revision(self):
        path=self.root/"director.json"
        self.assertRaisesRegex(ValueError,"非负整数",director.execute,"run",self.root,submit=True)
        self.assertRaisesRegex(ValueError,"版本冲突",director.execute,"revise",self.root,
                               revision=True,plan=director.read(path)["plan"])
        self.assertEqual(director.read(path)["revision"],1)

    def test_no_bypass(self):
        self.assertRaisesRegex(ValueError,"实听记录",director.execute,"finish",self.root)

    def test_stale_runtime_cannot_act(self):
        from unittest.mock import patch
        try:
            import director_mcp as bridge
        except ModuleNotFoundError as e:
            if e.name!="mcp":
                raise
            self.skipTest("optional MCP environment not installed")
        with patch.object(director,"_engine_id",return_value="upgraded"):
            self.assertTrue(bridge.studio_capabilities()["restart_required"])
            with patch.object(bridge,"execute") as run:
                self.assertRaisesRegex(ValueError,"重连",bridge.advance_production,"demo",submit=1)
                self.assertRaisesRegex(ValueError,"重连",bridge.compare_cuts,{}, {})
                run.assert_not_called()

    def test_no_repeat(self):
        bad=deepcopy(self.heard)
        bad[0]["speaker"]="甲"
        issue=director.execute("render",self.root,heard=bad)
        self.assertEqual(issue["phase"],"differences")
        self.assertEqual(director.execute("render",self.root),issue)
        ok=director.execute("render",self.root,heard=self.heard)
        self.assertEqual(ok["phase"],"review")
        self.assertEqual(ok["path"],issue["path"])
        self.assertTrue(ok["transcript_checked"])
        self.assertFalse(ok["differences"])
        director.execute("finish",self.root,sha256=ok["sha256"],note="测试")
        self.assertEqual(director.execute("render",self.root)["phase"],"approved")
        self.assertEqual(director.execute("render",self.root,heard=bad)["phase"],"differences")

    def test_speaker_required(self):
        p=fixture()
        p["inspection"]={"require_heard":True}
        p["edit"]["lines"]=[dict(text="走吧",at=[1,2])]
        self.assertRaisesRegex(ValueError,"锁定",director.execute,"plan",plan=p)
