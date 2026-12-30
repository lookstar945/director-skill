"""Offline project round trips. Test files are opaque markers, never media results."""
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

import conductor
import director as d
import production_flow as flow
import test_conductor as fixture


def proposal():
    jobs={}
    for name,text in (("a","书夹放在书页上"),("b","纸角展开成屋顶"),("c","一本小书落在桌面")):
        jobs[name]=dict(kind="video",route="cam",seconds=8,native=False,handles=[0,0],
                        beats=[dict(action=7,hold=1,trimmable=True)],prompt="【逐镜演绎】\n镜1｜0–8秒 "+text)
    return dict(version=1,adapters={"cam":dict(driver="agent",kind="video",model="offline",
                 mode="text",native=False,durations=[8])},jobs=jobs)


def sequence():
    return dict(排时与声音="十二秒，保留翻页声",镜间承接="延续纸角的位置",
                shots={k:dict(action=j["prompt"].split("秒 ")[1],camera="俯拍",continuity="纸角",refs=[])
                       for k,j in proposal()["jobs"].items()},
                rough_cut=dict(target=12,clips=[["a",4],["b",6],["c",2]]),
                pilot=dict(shot="b",test="两个形态是否共用同一个纸角",fallback="把连续变形换成对位硬切"))


class FilmFlow(TestCase):
    setUp = fixture.Direction.setUp
    do = fixture.Direction.do
    send = fixture.Direction.send
    approve = fixture.Direction.approve

    def start(self):
        p=self.do("begin",brief="书夹演示后让建筑飞走",music_policy="off")
        p=self.send(p,dict(fixture.draft("scope"),craft=["产品","转场"]))
        self.assertIn("原片",p["instructions"])
        p=self.send(p,fixture.draft("story"))
        self.assertIn("prefer",p["instructions"])
        p=self.send(p,dict(画风="纸雕",构图="俯视",光色="白",assets={}))
        self.assertIn("rough_cut",p["instructions"])
        return p

    def cast(self,host,key):
        marker=self.base/(key+".marker")
        marker.write_bytes(("trial-"+key).encode())
        self.do("attach",key=key,ticket=host["ticket"],file=marker.name,used={})
        return self.do("next")

    def test_batch_pilot_then_edit_and_finish(self):
        p=self.send(self.start(),sequence())
        self.assertEqual(p["assembly"]["timeline"][1],dict(shot="b",at=[4,10]))
        self.assertNotIn("source_limits",p["assembly"])
        p=self.send(p,dict(plan=proposal()))
        self.assertEqual((p["task"],p["key"]),("preflight","b"))
        self.assertEqual(p,self.do("next"))
        self.assertNotIn("fallback",p["job"]["prompt"])
        p=fixture.preflight(self,p)
        self.assertEqual(p["task"],"authorize")
        p=self.do("confirm",ticket=p["ticket"],evidence="模拟授权",count=3,keys=["a","b","c"])
        self.assertEqual((p["task"],p["key"]),("claim","b"))
        host=self.send(p,{})["host_job"]
        waiting=self.do("next")
        self.assertEqual(waiting["task"],"blocked")
        self.assertEqual(waiting["remaining"],2)
        self.assertEqual(waiting["pilot"]["pending"],["b"])
        p=self.cast(host,"b")
        self.assertEqual(p["task"],"review")
        p=self.send(p,dict(accept=True,note="第3秒，屋顶和纸角连成一线",sha256=p["record"]["sha256"]))
        self.assertEqual(p["pilot"]["pending"],[])
        self.assertIn("第3秒",p["pilot"]["observation"])
        for k in ("a","c"):
            self.assertEqual(p["key"],k)
            p=fixture.preflight(self,p)
            self.assertEqual(p["task"],"claim")
            p=self.approve(self.cast(self.send(p,{})["host_job"],k))
        self.assertEqual(p["task"],"edit")
        self.assertEqual(p["assembly"]["source_limits"]["b"]["basis"],"回片时长")
        self.assertEqual(p["remaining"],0)
        edit=dict(target=12,story=["开","中","结"],clips=[
            dict(id="c"+k,asset=k,src=[0,n],events=[[ev,0.1,1]]) for (k,n),ev in
            zip(sequence()["rough_cut"]["clips"],["开","中","结"])])
        p=self.send(p,dict(edit=edit))
        self.assertEqual(p["task"],"render")
        self.assertTrue(p["assembly"]["edit_check"]["same_order"])
        def render(pr):
            f=self.base/"render.marker"
            f.write_bytes(b"mock")
            pr.db["current"]=dict(phase="review",path=f.name,sha256=d.sha(f))
            pr.save("mock")
        with patch.object(d.Project,"render",render):
            p=self.send(p,{})
        self.assertEqual(p["task"],"finish")
        p=self.send(p,dict(sha256=p["render"]["sha256"],note="模拟复核"))
        self.assertEqual(p["task"],"done")
        self.assertEqual(p,self.do("next"))

    def test_unrelated_local_source_checked_before_pilot(self):
        plan=proposal()
        plan["jobs"]["a"]=dict(kind="video",file=self.source.name)
        p=self.send(self.send(self.start(),sequence()),dict(plan=plan))
        self.assertEqual((p["task"],p["key"]),("ingest","a"))
        self.assertEqual(p["assembly"]["source_limits"]["a"]["basis"],"待核")
        p=self.approve(self.send(p,{}))
        self.assertEqual((p["task"],p["key"]),("preflight","b"))

    def test_before_order_report_other_takes_and_protected_windows(self):
        plan=proposal()
        plan["jobs"]["a"]["beats"][0].pop("trimmable")
        s=sequence()
        s["rough_cut"]=dict(target=19,clips=[["a",4],["b",6],["c",9]])
        p=self.send(self.send(self.start(),s),dict(plan=plan))
        self.assertEqual(p["key"],"b")
        limits=p["assembly"]["source_limits"]
        self.assertEqual(limits["a"]["keep_risks"],[dict(beat=1,seconds=8,longest=4)])
        self.assertEqual(limits["a"]["gap"],0)
        self.assertEqual(limits["c"]["gap"],1)
        self.assertNotIn("keep_risks",limits["b"])

    def test_rejection_halts_unrelated_dispatch_and_repair_keeps_scope(self):
        p=self.send(self.send(self.start(),sequence()),dict(plan=proposal()))
        p=fixture.preflight(self,p)
        p=self.do("confirm",ticket=p["ticket"],evidence="模拟授权",count=2,keys=["a","b"])
        p=self.cast(self.send(p,{})["host_job"],"b")
        p=self.send(p,dict(sha256=p["record"]["sha256"],accept=False,note="第3秒纸角断开"))
        self.assertEqual((p["task"],p["key"]),("repair","b"))
        self.assertIn("对位硬切",p["pilot"]["fallback"])
        self.assertEqual(self.do("next")["task"],"repair")
        p=self.do("reopen",ticket=p["ticket"],target="plan",reason="调整生成词")
        self.assertEqual(p["remaining"],0)
        self.assertNotIn("phase",p["pilot"])
        plan=proposal()
        plan["jobs"]["b"]["prompt"]+="，纸角始终在鸟嘴下。"
        p=self.send(p,dict(plan=plan))
        self.assertEqual(p["key"],"b")
        self.assertEqual(fixture.preflight(self,p)["task"],"authorize")

    def test_image_preference_reaches_two_levels_of_inputs(self):
        graph={"other":set(),"base":set(),"mask":{"base"},"key":{"mask"}}
        preferred=["key","other"]
        rec={k:dict(phase="pending") for k in graph}
        wf=dict(prompt_version=2,remaining=0,decisions={"design":{"prefer":preferred}})
        pr=SimpleNamespace(graph=graph,records=rec,order=list(graph),watch_wait={},data={},
            jobs={k:dict(route="image") for k in graph},db={"workflow":wf},
            profiles={"image":{"driver":"agent"}},blocked=lambda k:sorted(graph[k]),replay_blocked=lambda k:False)
        self.assertEqual(conductor.media_task(pr,graph)[:2],("claim","base"))
        wf["prompt_version"]=1
        self.assertEqual(conductor.media_task(pr,graph)[:2],("claim","other"))
        self.assertEqual(preferred,["key","other"])

    def test_prerequisite_before_pilot_and_no_extra_order(self):
        plan=proposal()
        plan["jobs"]["b"]["wait_for"]=["c"]
        p=self.send(self.send(self.start(),sequence()),dict(plan=plan))
        self.assertEqual(p["pilot"]["pending"],["b","c"])
        self.assertEqual(p["key"],"c")
        self.assertEqual(p["remaining"],0)
        p=fixture.preflight(self,p)
        p=self.do("confirm",ticket=p["ticket"],evidence="模拟授权")
        p=self.approve(self.cast(self.send(p,{})["host_job"],"c"))
        self.assertEqual(p["key"],"b")
        self.assertEqual(fixture.preflight(self,p)["task"],"authorize")

    def test_independent_receipts_not_held_and_soft_prerequisites_included(self):
        graph={k:set() for k in "abc"}
        rec={k:dict(phase="pending") for k in graph}
        rec["b"]["phase"]="claimed"
        rec["a"]["phase"]="queued"
        pr=SimpleNamespace(graph=graph,records=rec,order=list(graph),watch_wait={},data={},
            jobs=proposal()["jobs"],db={"workflow":dict(remaining=1,grant_keys=["c"])},
            blocked=lambda k:[],replay_blocked=lambda k:False)
        self.assertEqual(conductor.media_task(pr,pr.jobs,pilot=sequence()["pilot"])[:2],("poll","a"))
        pr.data={"shotmap":{"shared_frames":{"b":{"source":"c"}}}}
        self.assertEqual(flow.pilot_chain(pr,sequence()["pilot"]),{"b","c"})
        rec["c"]["phase"]="approved"
        pr.watch_wait={"b":{"c"},"c":{"c"}}
        self.assertEqual(flow.pilot_chain(pr,sequence()["pilot"]),{"b","c"})

    def test_timing_advisory_net_handles_and_unknown_files(self):
        s=sequence()
        s["rough_cut"]["clips"]=[["b",5],["a",3],["b",4]]
        flow.validate(s)
        jobs=proposal()["jobs"]
        jobs["a"]=dict(kind="video",file="a.mov")
        jobs["b"]["handles"]=[0.25,0.75]
        pr=SimpleNamespace(jobs=jobs,records={k:dict(phase="pending") for k in jobs})
        a=flow.timing(s,pr,dict(target=12,clips=[dict(asset="b"),dict(asset="c")]))
        self.assertEqual(a["reserves"],["c"])
        self.assertEqual(a["source_limits"]["b"]["gap"],2)
        self.assertEqual(a["source_limits"]["a"]["basis"],"待核")
        self.assertNotIn("net",a["source_limits"]["a"])
        self.assertEqual(a["edit_check"]["omitted"],["a"])
        self.assertEqual(a["edit_check"]["added"],["c"])
        self.assertFalse(a["edit_check"]["same_order"])

    def test_validate_before_spending_and_opt_out(self):
        p=self.start()
        for bad in [dict(pilot=None),dict(pilot=dict(sequence()["pilot"],shot="x")),
                    dict(rough_cut=dict(target=12,clips=[["b",6]])),
                    dict(rough_cut=dict(target=False,clips=[["b",1]])),
                    dict(rough_cut=dict(target=3,clips=[["x",3]]))]:
            with self.assertRaises(ValueError):
                self.send(p,dict(sequence(),**bad))
        s=sequence()
        del s["pilot"],s["rough_cut"]
        p=self.send(self.send(p,s),dict(plan=proposal()))
        self.assertEqual(p["key"],"a")
        self.assertNotIn("pilot",p)
        self.assertNotIn("assembly",p)
