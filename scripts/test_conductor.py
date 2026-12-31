"""Offline only. Opaque version markers and mocked probes, never generated media."""
from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

import conductor
import director as d
import director_worker as worker


def legacy_start():
    """Simulate a persisted V1 project at creation, without altering production defaults."""
    initial=conductor.initial
    def original(args):
        db=initial(args)
        db["workflow"].pop("prompt_version", None)
        return db
    return patch.object(conductor, "initial", original)


def preflight(test, p):
    test.assertEqual(p["task"],"preflight")
    check=p["preflight"]
    rows=[dict(excerpt=s,finding="离线测试逐镜核对 "+str(n)) for n,s in enumerate(check["shots"],1)]
    result=dict(version=check["version"],model=check["model"],shots=rows,
                slots={s:v["asset"] for s,v in check["slots"].items()},continuity="仅模拟复核交接")
    return test.send(p,result)


def draft(step):
    result = {k: k + "的测试依据" for k in conductor.TEXT[step].split()}
    if step == "story":
        result["context"] = dict(mode="无时地人物", reason="仅测试无人物的抽象空间流程")
    return result


class Direction(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name).resolve()
        self.source = self.base / "source.marker"
        self.source.write_bytes(b"opaque test fixture")
        self.item = dict(role="scene", subject="主街")
        self.asset = dict(self.item, design="右侧窗台", source=dict(file=self.source.name,
                          origin="offline", sha256=d.sha(self.source)))
        self.design = dict(draft("design"), assets={"street": self.asset}, omitted={"prop": "无", "character": "无"})
        self.plan = dict(version=1, jobs={"street": dict(self.item, kind="image", file=self.source.name)})
        self.shots = dict(draft("shots"), shots={"v": dict(action="下行", camera="低机位", continuity="向右", refs=[])})
        self.probe = patch.object(d, "info", side_effect=lambda p, j: dict(sha256=d.sha(p), duration=8))
        self.probe.start()
        self.addCleanup(self.probe.stop)

    def do(self, action, **kw):
        return d.execute(action, self.base, **kw)

    def start(self, **kw):
        return self.do("begin", brief="离线", required={"street": self.item}, locks=["右窗"], **kw)

    def send(self, packet, result):
        return self.do("submit", ticket=packet["ticket"], result=result)

    def first(self, **kw):
        s = self.start(**kw)
        for name in ("scope", "story"):
            self.assertEqual(s["task"], name)
            s = self.send(s, draft(name))
        return s

    def review(self):
        p = self.send(self.first(), self.design)
        p = self.send(p, {"plan": self.plan})
        self.assertEqual(p["task"], "ingest")
        return self.send(p, {})

    def approve(self, p):
        return self.send(p, dict(sha256=p["record"]["sha256"], accept=True, note="离线流程测试",
                      usable_for={"布局":"主街窗台位置可辨"}, observed={k: "模拟证据" for k in p.get("observed", [])}))

    def test_host_guide_is_scoped_and_preserves_ticket(self):
        first=self.start()
        packet=self.send(first,dict(draft("scope"),craft=["转场"]))
        self.assertTrue(packet["guides"])
        before=(self.base/"director.json").read_bytes()
        with patch.object(worker,"call",side_effect=AssertionError("host writes its own draft")):
            for guide in packet["guides"]:
                got=self.do("next",guide=guide)
                self.assertEqual(got,dict(task=packet["task"],ticket=packet["ticket"],
                                 guide=guide,text=worker.guide_text(packet,guide)))
            for invalid in ("", "../SKILL", "missing", ["story"], "C:/guide"):
                with self.assertRaises(ValueError):
                    self.do("next",guide=invalid)
            self.assertEqual(self.do("next"),packet)
            self.assertEqual((self.base/"director.json").read_bytes(),before)
            self.assertEqual(self.send(packet,draft("story"))["task"],"design")

    def test_stdio_fragments(self):
        import sys,os
        for agent in ("gemini","claude","dsh","codex"):
            text=d.connection(agent)
            if agent=="codex":
                cmd,args=[json.loads(x.split(" = ",1)[1]) for x in text.splitlines()[1:]]
            else:
                spec=(json.loads(text.split("    - ",1)[1])["config"] if agent=="dsh" else
                      json.loads(text)["mcpServers"]["director"])
                cmd,args=spec["command"],spec["args"]
            self.assertEqual(cmd,os.path.abspath(sys.executable))
            self.assertEqual(args,["-B","-X","utf8",str(Path(d.__file__).resolve().with_name("director_mcp.py"))])

    def test_all_handoffs(self):
        p = self.approve(self.review())
        self.assertEqual(p["stage"], 4)
        p = self.send(p, self.shots)
        v = self.base / "video.marker"
        v.write_bytes(b"input")
        full = deepcopy(self.plan)
        full["jobs"]["v"] = dict(kind="video", file=v.name)
        p = self.send(p, dict(plan=full))
        self.assertEqual((p["stage"], p["key"]), (5, "v"))
        p = self.approve(self.send(p, {}))
        edit = dict(target=4, story=["触碰"], clips=[dict(id="cut", asset="v", src=[1,5], events=[["触碰",2,3]])])
        self.assertEqual(p["stage"], 6)
        p = self.send(p, dict(edit=edit))
        self.assertEqual(p["task"], "render")
        def fake_render(pr):
            marker = self.base / "render.marker"
            marker.write_bytes(b"mock")
            pr.db["current"] = dict(phase="review", path=marker.name, sha256=d.sha(marker))
            pr.save("mock")
        with patch.object(d.Project, "render", fake_render):
            p = self.send(p, {})
        self.assertEqual((p["stage"], p["task"]), (7, "finish"))
        self.assertRaises(ValueError, self.do, "export")
        p = self.send(p, dict(sha256=p["render"]["sha256"], note="模拟复核"))
        self.assertEqual(self.do("next")["task"], "done")
        self.source.write_bytes(b"changed")
        p = self.do("next")
        self.assertEqual(p["task"], "blocked")
        self.assertIn("street", p["blockers"]["changed"])
        self.assertRaises(ValueError, self.do, "export")

    def test_stale_and_legacy(self):
        p = self.start()
        self.assertEqual(self.do("next"), p)
        self.assertRaises(ValueError, self.send, p, draft("story"))
        self.send(p, draft("scope"))
        self.assertRaises(ValueError, self.send, p, draft("scope"))
        self.assertRaises(ValueError, self.start)
        for op in ("create", "revise", "run", "claim", "review", "reset", "finish", "render"):
            with self.subTest(op=op):
                self.assertRaisesRegex(ValueError, "托管", self.do, op)

    def test_lock_and_checkpoints(self):
        p = self.first(checkpoints=["design"])
        self.assertRaises(ValueError, self.send, p, dict(self.design, assets={}))
        p = self.send(p, self.design)
        self.assertEqual(p["task"], "confirm")
        self.assertRaises(ValueError, self.send, p, {"accept": True})
        self.assertRaises(ValueError, self.do, "confirm", ticket=p["ticket"], evidence="")
        self.assertEqual(self.do("confirm", ticket=p["ticket"], evidence="测试确认")["task"], "bases")
        self.assertRaises(ValueError, self.do, "confirm", ticket=p["ticket"], evidence="重放")

    def test_review_and_repair(self):
        p = self.review()
        self.assertEqual(p["task"], "review")
        sha = p["record"]["sha256"]
        self.assertRaises(ValueError, self.send, p, dict(sha256=sha, accept=True, note="存在"))
        self.assertRaisesRegex(ValueError, "实见", self.send, p, dict(sha256=sha, accept=True,
                    note="存在", observed={k:"文件存在" for k in p["observed"]}))
        self.assertRaises(ValueError, self.approve, dict(p, record={"sha256":"wrong"}))
        p = self.send(p, dict(sha256=sha, accept=False, note="窗台过高"))
        self.assertEqual(p["task"], "repair")
        p = self.do("reopen", ticket=p["ticket"], target="design", reason="窗台比例")
        self.assertEqual(p["locks"], ["右窗"])
        self.assertEqual(p["task"], "design")
        self.assertEqual(set(p["decisions"]), {"scope", "story"})
        self.assertRaises(ValueError, self.send, p, dict(self.design, assets={"street":dict(self.asset,subject="山路")}))

    def test_frame_and_binding(self):
        p = self.approve(self.review())
        s = deepcopy(self.shots)
        s["shots"]["v"]["refs"] = ["frame"]
        self.assertRaises(ValueError, self.send, p, s)
        s["frames"] = {"frame":dict(target="v", purpose="首帧", refs=[])}
        self.assertRaises(ValueError, self.send, p, s)
        s["frames"] = {}
        s["shots"]["v"]["refs"] = ["street"]
        s["shots"]["v"]["uses"] = {"street":["布局"]}
        p = self.send(p, s)
        full = deepcopy(self.plan)
        full["jobs"]["v"] = dict(kind="video", file="v.marker")
        self.assertRaisesRegex(ValueError, "附件", self.send, p, dict(plan=full))
        full["jobs"]["surprise"] = dict(kind="image", role="frame", file="extra.marker")
        self.assertRaisesRegex(ValueError, "图片", self.send, p, dict(plan=full))

    def test_video_file_is_input_not_an_extra_take(self):
        p = self.approve(self.review())
        self.shots["shots"]["v"]["video_mode"] = "extend"
        p = self.send(p, self.shots)
        original = self.base / "previous.marker"
        original.write_bytes(b"last frame")
        self.plan["adapters"] = dict(cam=dict(driver="agent", kind="video", model="offline", mode="extend",
                                             video=1, durations=[8], native=False))
        self.plan["jobs"].update(
            src=dict(kind="video", file=original.name),
            v=dict(kind="video", route="cam", seconds=8, native=False, handles=[0,0],
                   beats=[dict(action=7,hold=1)], refs={"@视频1":"src"},
                   prompt="【参考素材】\n向后延长 @视频1。\n【逐镜演绎】\n镜1｜0–8秒 沿街继续下行。"))
        for bad in (dict(deliver=["src"]),dict(jobs=dict(self.plan["jobs"],z=self.plan["jobs"]["src"]))):
            self.assertRaisesRegex(ValueError,"额外原片",self.send,p,dict(plan=dict(self.plan,**bad)))
        p = self.send(p, dict(plan=self.plan))
        self.assertEqual((p["task"],p["key"]), ("ingest","src"))
        p = self.send(p,{})
        self.assertNotIn("events",p)
        note = "左侧卷帘门在片尾刚刚抵地"
        receipt = dict(accept=True,sha256=d.sha(original),note=note)
        self.assertRaisesRegex(ValueError,"实见",self.send,p,dict(receipt,note="未查看"))
        self.assertRaisesRegex(ValueError,"story_seen",self.send,p,dict(receipt,story_seen={"假拍":{}}))
        p = self.send(p,receipt)
        slot = p["preflight"]["slots"]["@视频1"]
        self.assertEqual((slot["asset"],slot["note"],slot["duration"],slot["path"]),("src",note,8,original.name))
        self.assertEqual(preflight(self,p)["task"],"authorize")
        original.write_bytes(b"changed")
        self.assertEqual(self.do("next")["task"],"blocked")

    def test_motion_approval_is_not_permission_to_cut_in_original(self):
        from types import SimpleNamespace
        records = {"src":dict(phase="approved", duration=6), "new":dict(phase="pending")}
        clip = dict(asset="src",src=[0,3])
        args = ({"new":{}}, SimpleNamespace(records=records,jobs={"new":{}}),dict(clips=[clip,dict(asset="new")]))
        self.assertRaisesRegex(ValueError,"入剪",conductor.check_cut_sources,*args)
        clip.update(cleared=True,rights="待核")
        self.assertRaisesRegex(ValueError,"实见",conductor.check_cut_sources,*args)
        clip.update(rights="委托要求把自摄前 3 秒与新增片段接起来")
        conductor.check_cut_sources(*args)
        clip.update(src=[4,7])
        self.assertRaisesRegex(ValueError,"超出原片",conductor.check_cut_sources,*args)
        records["src"]["phase"] = "rejected"
        self.assertRaisesRegex(ValueError,"入剪",conductor.check_cut_sources,*args)

    def test_extension_uses_verified_return_clock_without_changing_the_order(self):
        from types import SimpleNamespace
        import production_plan as pp
        job = dict(kind="video",mode="extend",seconds=4,spans=[[0,4]], beats=[{}])
        take = dict(phase="approved",duration=10.75,sha256="whole",path="take.marker")
        pr = SimpleNamespace(records={"v":take},jobs={"v":job})
        edit = dict(clips=[dict(asset="v",src=[6.75,10.75])],story=[],observed_spans={"v":[[6.75,10.75]]})
        data = dict(jobs=pr.jobs,edit=edit)
        self.assertRaisesRegex(ValueError,"超出源长",pp.timeline,data,pr.records)
        conductor.check_cut_sources({"v":{}},pr,edit)
        self.assertEqual(pp.timeline(data,pr.records)["clips"][0]["keep"],[[6.75,10.75]])
        self.assertEqual(job["seconds"],4)
        take["sha256"] = "different"
        self.assertRaisesRegex(ValueError,"回片已变",pp.timeline,data,pr.records)
        job["mode"] = "reference"
        self.assertRaisesRegex(ValueError,"超出源长",pp.timeline,data,pr.records)

    def test_host_only_with_ticket(self):
        p = self.first(until="assets")
        self.asset["source"] = "generate"
        self.plan["jobs"]["street"] = dict(self.item, kind="image", route="host", prompt="街道", reason="geography")
        self.plan["adapters"] = {"host":dict(driver="agent", kind="image", model="offline")}
        p = self.send(self.send(p, self.design), dict(plan=self.plan))
        self.assertEqual(p["task"], "authorize")
        self.assertRaises(ValueError, self.send, p, {})
        self.assertRaises(ValueError, self.do, "confirm", ticket=p["ticket"], evidence="test", count=True)
        p = self.do("confirm", ticket=p["ticket"], evidence="test only")
        self.assertEqual(p["task"], "claim")
        host = self.send(p, {})["host_job"]
        self.assertRaises(ValueError, self.send, p, dict(authorization="replay"))
        self.assertEqual(self.do("next")["task"], "blocked")
        self.assertRaises(ValueError, self.do, "attach", key="street", ticket="bad", file=self.source.name, used={})
        self.do("attach", key="street", ticket=host["ticket"], file=self.source.name, used={})
        self.assertEqual(self.approve(self.do("next"))["task"], "done")

    def test_single_order(self):
        p = self.first(until="assets")
        self.asset["source"] = "generate"
        self.design["assets"]["second"] = dict(self.asset, subject="内室")
        plan = dict(version=1, jobs={k:dict(kind="image", role="scene", subject=a["subject"], route="fal-still",
                    prompt="主光侧入", reason="geography") for k,a in self.design["assets"].items()})
        p = self.send(self.send(p, self.design), dict(plan=plan))
        with patch.object(d.Project, "step") as send:
            self.assertRaises(ValueError, self.send, p, {})
            send.assert_not_called()
            p = self.do("confirm", ticket=p["ticket"], evidence="offline")
            self.assertEqual(self.send(p, {})["task"], "authorize")
            send.assert_called_once_with(p["key"])

    def test_valid_binding_and_reopen(self):
        p = self.approve(self.review())
        self.shots["shots"]["v"]["refs"] = ["street"]
        self.shots["shots"]["v"]["uses"] = {"street":["布局"]}
        p = self.send(p, self.shots)
        full = deepcopy(self.plan)
        full["adapters"] = {"cam":dict(driver="agent",kind="video",model="demo",mode="reference",
                                      native=False,durations=[8],images=10)}
        full["jobs"]["v"] = dict(kind="video", route="cam", seconds=8, native=False, refs={"@图片1":"street"},
                     handles=[0,0], beats=[dict(action=6, hold=2)],
                     prompt="【参考素材】\n@图片1 街道\n【逐镜演绎】\n镜1｜0–8秒 镜头沿街缓缓向下，光从右侧窗内透出。")
        p = self.send(p, dict(plan=full))
        self.assertEqual(p["bindings"], {"@图片1":d.sha(self.source)})
        p = preflight(self,p)
        self.assertEqual(p["task"], "authorize")
        p = self.do("confirm", ticket=p["ticket"], evidence="test", count=1)
        self.source.write_bytes(b"later")
        self.assertRaises(ValueError, self.send, p, {})
        p = self.do("next")
        self.assertEqual(p["task"], "blocked")
        p = self.do("reopen", ticket=p["ticket"], target="design", reason="换版")
        self.assertRaises(ValueError, self.send, p, self.design)
        self.asset["source"]["sha256"] = d.sha(self.source)
        p = self.send(self.send(p, self.design), dict(plan=self.plan))
        self.assertEqual(p["task"], "ingest")
        self.assertEqual(p["remaining"], 0)
        self.assertEqual(self.approve(self.send(p, {}))["task"], "shots")

    def test_reopen_keeps_independent_receipt(self):
        p = self.send(self.approve(self.review()), self.shots)
        (self.base/"v.marker").write_bytes(b"clip")
        full = deepcopy(self.plan)
        full["jobs"]["v"] = dict(kind="video", file="v.marker")
        p = self.approve(self.send(self.send(p, dict(plan=full)), {}))
        p = self.do("reopen", ticket=p["ticket"], target="design", reason="修订街道")
        self.asset["design"] = "窗沿下移"
        p = self.send(self.send(p, self.design), dict(plan=self.plan))
        self.assertEqual(p["task"], "ingest")
        self.assertEqual(self.do("read")["records"]["v"]["phase"], "approved")
        p = self.send(self.approve(self.send(p, {})), self.shots)
        self.assertEqual(self.send(p,dict(plan=full))["task"],"edit")

    def test_worker_stops(self):
        self.start(checkpoints=["story"])
        good = {"accept":True, "note":"测试复核"}
        with patch.object(worker, "call", side_effect=[draft("scope"),good,draft("story"),good]) as call:
            r = worker.drive(d.execute, self.base, steps=4)
            self.assertEqual(call.call_count, 4)
        self.assertEqual(r["completed"], ["scope","story"])
        self.assertEqual(r["current"]["task"], "confirm")
        self.assertEqual(self.do("read")["workflow"]["events"][-1]["audit"], "测试复核")

    def test_writing_defers_media_observations(self):
        p=self.send(self.do("begin",brief="门前的守卫停步。",music_policy="off"),draft("scope"))
        for review in (None,draft("story")):
            rules=json.loads(worker.request(p,review).split("\n",1)[1])["rules"]
            self.assertIn("locator",rules["period-life"])
            self.assertIn("misread",rules["experience"])
            self.assertIn("joins",rules["experience"])
            self.assertNotIn("story_seen",rules["experience"])
            self.assertNotIn("result.observed",rules["period-life"])
        for task in ("design","shots"):
            stage=dict(p,task=task)
            self.assertIn("ground",worker.guide_text(stage,"period-life"))
            self.assertIn("story_beats",worker.guide_text(stage,"story-map"))
            self.assertNotIn("story_seen",worker.guide_text(stage,"story-map"))
        for stage in (dict(p,task="review"),dict(p,adaptation="faithful")):
            self.assertIn("cast_actions",worker.guide_text(stage,"experience"))
            self.assertIn("result.observed",worker.guide_text(stage,"period-life"))

    def test_plain_shot_defers_plan_but_keeps_new_frame_contract(self):
        p=self.do("begin",brief="一只小碟从侧倒回桌面，全程静音。",music_policy="off")
        p=self.send(p,draft("scope"))
        p=self.send(p,dict(原稿与修订="原样",剧本="小碟落平",context=dict(mode="无时地人物",reason="只见器物")))
        p=self.send(p,dict(画风="瓷",光色="左侧",构图="平视",assets={}))
        shot=dict(action="倾斜的碟子落平",camera="固定",continuity="边沿",refs=["start"],uses={"start":["起幅"]})
        result=dict(排时与声音="四秒静音",镜间承接="单镜",shots={"v":shot},
                    frames={"start":dict(target="v",purpose="起幅",refs=[])})
        for draft_or_review in (None,result):
            body=json.loads(worker.request(p,draft_or_review).split("\n",1)[1])
            self.assertEqual(body["candidate"],draft_or_review)
            self.assertEqual(body["task"]["decisions"],p["decisions"])
            self.assertIn("staging-v2",body["rules"])
            self.assertFalse(set(body["rules"]) & {"production-v2","writing-v2","visual-gate"})
            self.assertEqual(body["task"]["remaining"],0)
        self.assertIn("writing-v2",self.send(p,result)["guides"])

    def test_worker_reject(self):
        p = self.start()
        with patch.object(worker, "call", side_effect=[draft("scope"),dict(accept=False,note="遗漏")]):
            self.assertEqual(worker.drive(d.execute, self.base, steps=1)["blocked"], "遗漏")
        self.assertEqual(self.do("next"), p)

    def test_worker_contract(self):
        def fake(cmd, **args):
            self.assertIn("--ignore-user-config", cmd)
            self.assertIn("read-only", cmd)
            self.assertIn("image_generation", cmd)
            self.assertNotIn("CINE_TOKEN", args["env"])
            self.assertEqual(cmd[-1], "-")
            Path(cmd[cmd.index("--output-last-message")+1]).write_text('{"ok":true}')
            return type("Result", (), {"returncode":0})()
        with patch.object(worker.shutil, "which", return_value="codex"), patch.object(worker.subprocess, "run", fake):
            self.assertTrue(worker.call("test")["ok"])

    def test_legacy(self):
        self.do("create", plan=self.plan)
        self.assertRaises(ValueError, self.start)
        self.assertNotIn("workflow", self.do("status"))
        self.assertRaises(ValueError, self.do, "next")

    def test_public_create(self):
        plan = dict(version=1, jobs=dict(street=dict(self.item,kind="image", route="fal-still",
                    prompt="侧光",reason="geography")))
        self.assertRaisesRegex(ValueError, "begin", d.public_execute, "create", self.base, plan=plan)
        self.assertFalse((self.base/"director.json").exists())
        d.public_execute("create", self.base, plan=plan, standalone=True)
        self.assertEqual(self.do("status")["revision"], 1)

    def test_guides(self):
        for key in conductor.GUIDES:
            self.assertTrue(all(conductor.guides(key).values()))

    def period_case(self):
        src = dict(time="出征年",place="边城",rule="旧制盔",status="史据",
                   source="离线模拟文献",locator="卷一军器条",limit="不推及民户")
        who = dict(identity="守门人",traits="寡言守礼",want="护住门内人",
                   action="守在门外",avoid="闯入屋中")
        return dict(mode="历史架空",basis={"军制":src},people={"守卫":who})

    def test_period_before_design(self):
        p = self.start()
        p = self.send(p, draft("scope"))
        self.assertIn("period-life",p["guides"])
        ctx = self.period_case()
        story = dict(draft("story"), context=ctx)
        bad = deepcopy(story)
        del bad["context"]
        self.assertRaises(ValueError,self.send,p,bad)
        for k in ("locator","source","limit"):
            bad = deepcopy(story)
            del bad["context"]["basis"]["军制"][k]
            self.assertRaises(ValueError,self.send,p,bad)
        bad = deepcopy(story)
        bad["context"]["basis"]["军制"]["status"]="设定"
        self.assertRaisesRegex(ValueError,"史据",self.send,p,bad)
        self.assertRaises(ValueError,conductor.check_context,draft("story")["context"],
                          {"a":{"role":"character","subject":"守卫"}})
        bad = deepcopy(story)
        bad["context"]["people"]["守卫"]["traits"]="待核"
        self.assertRaises(ValueError,self.send,p,bad)
        self.assertEqual(self.do("next")["ticket"],p["ticket"])
        self.assertEqual(self.send(p,story)["task"],"design")

    def test_personality_cannot_drop_at_shot_or_frame(self):
        ctx = self.period_case()
        actor = dict(role="character",subject="守卫",design="旧盔压眉，肩背绷直",ground={"军制":"旧盔压眉"})
        self.assertRaisesRegex(ValueError,"人物",conductor.check_ground,ctx,"a",actor)
        actor["ground"]["守卫"]="肩背绷直"
        conductor.check_ground(ctx,"a",actor)
        frame = dict(target="s",refs=["a"],ground=actor["ground"])
        conductor.check_ground(ctx,"frame",frame,{"a":actor})
        shot = dict(action="他戴旧盔守在槛外",refs=["frame"],ground={"军制":"戴旧盔"})
        self.assertRaisesRegex(ValueError,"人物",conductor.check_ground,ctx,"s",shot,{"frame":frame})
        shot["ground"]["守卫"]="守在槛外"
        conductor.check_ground(ctx,"s",shot,{"frame":frame})
        job = dict(kind="video",prompt="【逐镜演绎】他戴旧盔。\n【全局约束】守在槛外")
        self.assertRaisesRegex(ValueError,"守卫",conductor.check_cues,"s",shot,job,{"s":"他戴旧盔。"})
        conductor.check_cues("s",shot,dict(job,prompt=shot["action"]),{"s":shot["action"]})
        ctx["basis"]["军制"]["status"]="待考"
        self.assertRaisesRegex(ValueError,"待考",conductor.check_ground,ctx,"a",actor)

    def test_setting_passes_to_review_and_shots(self):
        p = self.send(self.start(),draft("scope"))
        p = self.send(p,dict(draft("story"),context=self.period_case()))
        self.assertRaisesRegex(ValueError,"ground",self.send,p,self.design)
        self.asset["ground"] = {"军制":"门边悬旧盔"}
        self.assertRaisesRegex(ValueError,"正文",self.send,p,self.design)
        self.asset["design"] += "，门边悬旧盔"
        self.assertRaisesRegex(ValueError,"军制",conductor.check_cues,"street",self.asset,
                               dict(kind="image",prompt="右侧窗台"),{})
        p=self.send(self.send(self.send(p,self.design),dict(plan=self.plan)),{})
        self.assertRaises(ValueError,self.approve,p)
        obs={n:"模拟观察" for n in p["observed"]}
        r=dict(accept=True,sha256=p["record"]["sha256"],note="模拟",observed=obs,usable_for={"布局":"窗边旧盔"})
        obs.update(p["ground"])
        self.assertRaisesRegex(ValueError,"照抄",self.send,p,r)
        obs["军制"]="旧式铁盔挂在门侧木钉上"
        p=self.send(p,r)
        self.assertEqual(p["approved"]["street"]["observed"]["军制"],obs["军制"])
        self.assertRaisesRegex(ValueError,"ground",self.send,p,self.shots)
        self.shots["shots"]["v"].update(ground={"军制":"门边铁盔微晃"},action="门边铁盔微晃")
        self.assertEqual(self.send(p,self.shots)["task"],"plan")

    def effect_case(self):
        return dict(goal="军姿严整却令人不安", form="右肩下缘至腰侧露出连续背景",
                    view="窄侧光穿过空处照到衣襟",
                    signal="背脊笔直，下巴微收", miss="昂首凯旋", intent=dict(active="HB", specified={"B":0}))

    def effect_seen(self):
        return dict(form_seen="画面左侧从腋侧到腰带透出灰底", signal_seen="下颌收向颈甲，肩线仍平",
                    countercheck="没有扬起下巴迎向主光", met=True, levels=dict(H=4,B=0))

    def test_focus_held_through_review(self):
        fx=self.effect_case()
        p=self.first(focus={"assets":{"street":fx["goal"]}},until="assets")
        self.assertIn("sensory-design",p["guides"])
        self.assertIn("感官",worker.request(p))
        self.assertRaises(ValueError,self.send,p,self.design)
        self.asset["effect"]=dict(fx,goal="只核形态")
        self.assertRaisesRegex(ValueError,"改写",self.send,p,self.design)
        self.asset["effect"]=fx
        p=self.send(self.send(self.send(p,self.design),{"plan":self.plan}),{})
        self.assertEqual(p["effect"],fx)
        self.assertRaises(ValueError,self.approve,p)
        r=dict(accept=True,sha256=p["record"]["sha256"],note="模拟",
               observed={k:"模拟实物" for k in p["observed"]},usable_for={"布局":"窗台外沿清楚"})
        for changes in [dict(met=False),dict(levels={"H":2,"B":0}),dict(levels={"H":4}),
                        dict(levels={"H":4,"B":2}),dict(signal_seen="待核"),
                        dict(form_seen=fx["form"]),dict(countercheck="")]:
            with self.subTest(changes=changes):
                self.assertRaises(ValueError,self.send,p,dict(r,effect=dict(self.effect_seen(),**changes)))
        self.assertEqual(self.do("next")["ticket"],p["ticket"])
        self.assertEqual(self.send(p,dict(r,effect=self.effect_seen()))["task"],"done")
        self.assertEqual(self.do("read")["records"]["street"]["effect"],self.effect_seen())

    def test_form_without_effect_rejected(self):
        self.asset["effect"]=self.effect_case()
        p=self.review()
        p=self.send(p,dict(accept=False,note="轮廓对，仰头英雄感不对",sha256=p["record"]["sha256"]))
        self.assertEqual(p["task"],"repair")

    def test_prompt_must_carry_both_cues(self):
        fx=self.effect_case()
        self.asset.update(source="generate",effect=fx)
        p=self.send(self.first(),self.design)
        j=self.plan["jobs"]["street"]=dict(self.item,kind="image",route="fal-still",
                                            reason="geography",prompt=fx["form"])
        self.assertRaisesRegex(ValueError,"signal",self.send,p,dict(plan=self.plan))
        j["prompt"]+="。"+fx["signal"]
        self.assertRaisesRegex(ValueError,"view",self.send,p,dict(plan=self.plan))
        j["prompt"]+="。"+fx["view"]
        p=self.send(p,dict(plan=self.plan))
        self.assertEqual(p["task"],"authorize")
        self.assertNotIn("effect",d.packet(p["job"]))
        self.assertNotIn(fx["miss"],p["job"]["prompt"])

    def test_video_sensory_observations(self):
        fx=self.effect_case()
        proof=self.effect_seen()
        self.assertRaises(ValueError,conductor.check_effect,fx,dict(effect=proof),"video")
        proof["sequence"]=["0秒站稳","2秒抬手","4秒停在门外"]
        conductor.check_effect(fx,dict(effect=proof),"video")
        del fx["intent"],proof["levels"]
        conductor.check_effect(fx,dict(effect=proof),"video")
        proof["sequence"][1]="待核"
        self.assertRaises(ValueError,conductor.check_effect,fx,dict(effect=proof),"video")

    def test_shot_focus_cannot_drop_or_leak(self):
        fx=self.effect_case()
        del fx["view"]
        p=self.send(self.first(focus={"shots":{"v":fx["goal"]}}),self.design)
        p=self.approve(self.send(self.send(p,dict(plan=self.plan)),{}))
        self.assertRaises(ValueError,self.send,p,self.shots)
        self.shots["shots"]["v"]["effect"]=fx
        self.assertRaisesRegex(ValueError,"lead",self.send,p,self.shots)
        fx.update(lead="两排盔缨擦过窗棂",tail="下一排绑腿遮住微光")
        p=self.send(p,self.shots)
        full=deepcopy(self.plan)
        full["adapters"]={"cam":dict(driver="agent",kind="video",model="demo",mode="text",
                                      native=False,durations=[8])}
        j=full["jobs"]["v"]=dict(kind="video",route="cam",seconds=8,native=False,
                    handles=[0,0],beats=[dict(action=6,hold=2)],prompt="【逐镜演绎】\n镜1｜0–8秒 "+fx["form"]+"。")
        self.assertRaisesRegex(ValueError,"signal",self.send,p,dict(plan=full))
        j["prompt"]+=fx["tail"]+"。"+fx["signal"]+"。"+fx["lead"]+"。"
        self.assertRaisesRegex(ValueError,"顺序",self.send,p,dict(plan=full))
        j["prompt"]=j["prompt"].split(fx["tail"])[0]+fx["lead"]+"。"+fx["signal"]+"。"+fx["tail"]+"。"
        self.assertEqual(self.send(p,dict(plan=full))["effect"],fx)

    def test_reference_to_plain_video_and_review(self):
        with legacy_start():
            p = self.approve(self.review())
        fx = dict(goal="误以为被看见", form="石缝从两肩之间露出", signal="灯光扫过膝旁的眼窝",
                  miss="近卫停步转头", lead="两排盔缨擦过窗棂", tail="脚步间隔始终相同")
        row = self.shots["shots"]["v"]
        row.update(refs=["street"],effect=fx,uses={"street":["布局"]})
        self.assertRaisesRegex(ValueError,"carry",self.send,p,self.shots)
        row["carry"] = {"other":"窗台遮住沟沿"}
        self.assertRaisesRegex(ValueError,"carry",self.send,p,self.shots)
        row["carry"] = {"street":"窗台遮住沟沿"}
        p = self.send(p,self.shots)
        full = deepcopy(self.plan)
        full["adapters"] = {"cam":dict(driver="agent",kind="video",model="demo",mode="reference",
                                       native=False,durations=[8],images=1,prompt_format="plain")}
        j = full["jobs"]["v"] = dict(kind="video",route="cam",seconds=8,native=False,refs={"@图片1":"street"},
                                      handles=[0,0],beats=[dict(action=6, hold=2)])
        intro = "【参考素材】\n@图片1 只取街道。\n【逐镜演绎】\n镜1｜0–8秒 "
        body = "两排盔缨擦过窗棂。石缝从两肩之间露出。灯光扫过膝旁的眼窝。脚步间隔始终相同。"
        j["prompt"] = intro + body
        self.assertRaisesRegex(ValueError,"承接",self.send,p,dict(plan=full))
        j["prompt"] = intro+"窗台遮住沟沿。"+body.replace(fx["signal"],"【全局约束】\n"+fx["signal"])
        self.assertRaisesRegex(ValueError,"signal",self.send,p,dict(plan=full))
        j["prompt"] = intro+"窗台遮住沟沿。"+fx["signal"]+"。"+body
        self.assertRaisesRegex(ValueError,"顺序",self.send,p,dict(plan=full))
        j["prompt"] = intro+"窗台遮住沟沿。"+body
        p = self.send(p,dict(plan=full))
        self.assertNotIn("【逐镜演绎】",p["job"]["prompt"])
        self.assertNotIn("carry",d.packet(p["job"]))
        p = preflight(self,p)
        host = self.send(self.do("confirm",ticket=p["ticket"],evidence="offline"),{})["host_job"]
        (self.base/"movie.marker").write_bytes(b"mock output")
        self.do("attach",key="v",ticket=host["ticket"],file="movie.marker",used={"@图片1":self.source.name})
        p = self.do("next")
        self.assertEqual(p["carry"],row["carry"])
        review = dict(accept=True,sha256=p["record"]["sha256"],note="离线模拟",
                      effect=dict(met=True,form_seen="双肩上方可辨石墙",signal_seen="低处眼睑闪光",
                                  countercheck="步速均匀，未转身",sequence=["0秒 两队通过","3.5秒 眼底一亮","7秒 步声未断"]))
        self.assertRaises(ValueError,self.send,p,review)
        review["carry_seen"] = row["carry"]
        self.assertRaisesRegex(ValueError,"照抄",self.send,p,review)
        review["carry_seen"] = {"street":"画面底部只露水沟外侧的石面"}
        for seq in (["0秒 开始","4秒 变化","9秒 结束"],["2秒 前","1秒 中","5秒 后"],
                    ["0秒 前","1秒 待核","2秒 后"],["0秒 前","1秒 前","3秒 后"]):
            self.assertRaises(ValueError,self.send,p,dict(review,effect=dict(review["effect"],sequence=seq)))
        p = self.send(p,review)
        self.assertEqual(p["approved"]["v"]["carry_seen"],review["carry_seen"])

    def test_ordinary_shot_inherits_only_focused_reference(self):
        sources = {"lamp":{"effect":self.effect_case()},"street":{}}
        row = dict(refs=["street","lamp"])
        self.assertRaisesRegex(ValueError,"carry",conductor.validate_carry,"v",row,sources)
        conductor.validate_carry("v",dict(row,carry={"lamp":"左手灯光穿过纸缝"}),sources)
        conductor.validate_carry("v",dict(refs=["street"]),sources)
        sources["frame"] = dict(carry={"lamp":"左手提着纸灯"})
        self.assertRaisesRegex(ValueError,"carry",conductor.validate_carry,"v",dict(refs=["frame"]),sources)

    def test_image_and_shot_cues_are_independent(self):
        fx = self.effect_case()
        del fx["view"]
        self.asset["effect"] = fx
        self.assertRaisesRegex(ValueError,"view",self.send,self.first(),self.design)
        fx["view"] = fx["form"]
        self.assertRaisesRegex(ValueError,"独立",self.send,self.do("next"),self.design)

    def test_separate_sensory_boundaries(self):
        fx=self.effect_case()
        for intent in (dict(active="S"),dict(active="S",adults=True),
                       dict(active="S",adults=True,mutual=True,specified={"S":5})):
            self.assertRaises(ValueError,conductor.validate_effects,{"v":dict(effect=dict(fx,intent=intent))},{})
        fx["intent"]=dict(active="S",adults=True,mutual=True)
        conductor.validate_effects({"v":dict(effect=fx)}, {})

    def test_host_decline_does_not_allow_renamed_replay(self):
        self.asset["source"]="generate"
        self.plan["jobs"]["street"]=dict(self.item,kind="image",route="host",prompt="街道",reason="geography")
        self.plan["adapters"]={"host":dict(driver="agent",kind="image",model="offline")}
        p=self.send(self.send(self.first(),self.design),dict(plan=self.plan))
        p=self.do("confirm",ticket=p["ticket"],evidence="测试")
        self.send(p,{})
        self.assertRaises(ValueError,self.do,"resolve",key="street",evidence="没有核单",content_declined=True)
        self.do("resolve",key="street",no_order=True,evidence="离线明确拒绝",content_declined=True)
        p=self.do("next")
        self.assertEqual(p["task"],"blocked")
        self.assertEqual(p["blockers"]["street"]["content_review"]["source"],"host")
        self.assertRaisesRegex(ValueError,"拒绝",d.Project(self.base).reset,"street","不能直接重放")
        p=self.do("reopen",ticket=p["ticket"],target="bases",reason="测试无实质变更")
        self.plan["jobs"]["street"]["stage"]="renamed"
        p=self.send(p,dict(plan=self.plan))
        self.assertEqual(p["task"],"blocked")
        self.assertIn("拒绝",str(p["blockers"]))
        p=self.do("reopen",ticket=p["ticket"],target="bases",reason="新构图")
        self.plan["jobs"]["street"]["prompt"]="只保留清晨空院与门环的投影"
        self.assertEqual(self.send(p,dict(plan=self.plan))["task"],"authorize")

    def test_zero_budget_still_polls(self):
        from types import SimpleNamespace
        pr = SimpleNamespace(order=["new","first","second"], db={"workflow":{"remaining":0}},
                records={"new":{"phase":"pending"},"first":{"phase":"queued"},"second":{"phase":"queued"}},
                jobs={k:{"route":"ext"} for k in ("new","first","second")}, profiles={"ext":{"driver":"queue"}},
                blocked=lambda k: [], replay_blocked=lambda k: False)
        for cursor,key in enumerate(["first","second"]):
            pr.db["workflow"]["poll_cursor"] = cursor
            self.assertEqual(conductor.media_task(pr, pr.jobs), ("poll",key,{}))

    def test_missing_dependency_and_worker_failure(self):
        p = self.start()
        with patch.object(conductor, "ROOT", self.base):
            self.assertRaises(FileNotFoundError, self.do, "next")
        with patch.object(worker, "call", side_effect=TimeoutError):
            self.assertRaises(TimeoutError, worker.drive, d.execute, self.base, steps=1)
        self.assertEqual(self.do("next"), p)
