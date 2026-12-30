"""Dry runs and local media fixtures only. Never call a generation provider."""
import shutil
import subprocess
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path

import director
import impact
import studio


def fixture(name):
    return director.read(Path(__file__).resolve().parents[1]/"assets"/(name+".json"))


def plan(p):
    return director.execute("plan",plan=p)


class Scheduling(unittest.TestCase):
    def setUp(self):
        self.p=fixture("shared-bridge")
        self.j=self.p["jobs"]
        self.spec=self.p["shotmap"]

    def test_same_frame_only(self):
        orig=deepcopy(self.p)
        out=plan(self.p)
        self.assertEqual(out["strike"]["needs"],["bridge","broken"])
        self.assertEqual(out["reverse"]["needs"],["broken"])
        self.assertNotIn("_seams",out["strike"]["request"])
        self.assertEqual(orig,self.p)
        self.spec.pop("shared_frames")
        self.assertEqual(plan(self.p)["reverse"]["needs"],["broken","strike"])

    def test_terminal_only_and_the_next_shot(self):
        c=self.p["adapters"]["cam"]
        c.update(mode="last",images=1)
        a=self.j["strike"]
        a.update(refs={"@图片1":"broken"},prompt=a["prompt"].replace("@图片1 完整桥面起幅。@图片2","@图片1"))
        output=plan(self.p)
        self.assertEqual(output["strike"]["needs"],["broken"])
        self.assertEqual(output["reverse"]["needs"],["broken"])
        self.spec.pop("shared_frames")
        self.assertEqual(plan(self.p)["reverse"]["needs"],["broken","strike"])
        a["refs"]["@图片1"]="bridge"
        self.assertRaisesRegex(ValueError,"尾帧",plan,self.p)

    def test_only_actual_endpoints_can_share(self):
        for cfg in self.p["adapters"].values():
            cfg.update(mode="keyframes")
        a,b=self.j["strike"],self.j["reverse"]
        a.update(frame_times={"@图片2":5,"@图片1":0})
        b.update(frame_times={"@图片1":0})
        self.assertEqual(plan(self.p)["reverse"]["needs"],["broken"])
        for row,slot in ((a,"@图片2"),(b,"@图片1")):
            old=row["frame_times"][slot]
            row["frame_times"][slot]=1
            self.assertRaisesRegex(ValueError,"同一张",plan,self.p)
            row["frame_times"][slot]=old

    def test_other_angle(self):
        self.j["different"]=dict(self.j["broken"],file="inputs/different.png")
        self.spec["scene_states"]["石桥"]["stages"]["断桥"]["refs"].append("different")
        self.j["reverse"]["refs"]["@图片1"]="different"
        self.assertRaisesRegex(ValueError,"同一张",plan,self.p)

    def test_wrong_stage(self):
        self.spec["shared_frames"]["reverse"]["states"]={"桥面":"base"}
        self.assertRaisesRegex(ValueError,"状态与继承账",plan,self.p)

    def test_explicit(self):
        self.j["reverse"]["wait_for"]=["strike"]
        self.assertRaisesRegex(ValueError,"显式",plan,self.p)

    def test_indirect(self):
        self.j["aux"]=dict(kind="image",role="other",file="aux.png",wait_for=["strike"])
        self.j["reverse"]["wait_for"]=["aux"]
        self.assertRaisesRegex(ValueError,"间接",plan,self.p)

    def test_reverse_wait(self):
        self.j["strike"]["wait_for"]=["reverse"]
        self.assertRaisesRegex(ValueError,"反向",plan,self.p)

    def test_incompatible_mode(self):
        self.p["adapters"]["follow"]["mode"]="reference"
        self.assertRaisesRegex(ValueError,"同一张",plan,self.p)

    def test_reset_locality(self):
        change=deepcopy(self.p)
        change["jobs"]["strike"]["prompt"]+="降雨加剧。"
        self.assertIn("reverse",impact.compare(self.p,change)["unchanged"])
        self.assertEqual(impact.compare(self.p,change)["recheck_seams"],["reverse"])
        change["jobs"]["broken"]["file"]="changed.png"
        self.assertEqual(set(impact.compare(self.p,change)["via"]),{"strike","reverse"})

    def test_angle_isolation(self):
        p=fixture("capture-bridge")
        g=studio.snapshot(p)["review"]["handoffs"]
        self.assertEqual(g["layers"][0],["bridge"])
        self.assertTrue(g["changes"][0]["reuse"])
        self.assertEqual(set(g["layers"][2]),{"side","broken"})
        self.assertEqual(plan(p)["side"]["needs"],["bridge","strike"])

    def test_no_stale_reference(self):
        p=fixture("capture-entity")
        p["jobs"]["returning"]["refs"]["@图片2"]="sword"
        self.assertRaisesRegex(ValueError,"误用",plan,p)

    def test_multi_channel(self):
        p=fixture("capture-entity")
        g=studio.snapshot(p)["review"]["handoffs"]
        self.assertEqual(len(g["changes"]),3)
        self.assertEqual(g["capture"]["hurt"]["states"],{"阿岚外观":"伤后"})
        self.assertEqual(plan(p)["returning"]["needs"],["half","hit","hurt","pass_on"])

    def test_hidden_first(self):
        self.spec["shots"][1]["scene_hidden"]="近景"
        self.assertRaisesRegex(ValueError,"共帧",plan,self.p)

    def test_workbench(self):
        html=studio.board(fixture("capture-bridge"))
        self.assertIn("并行与继承",html)
        self.assertIn("等实帧批量派生",html)

    def test_missing_slot(self):
        p=fixture("capture-bridge")
        p["adapters"]["paint"]["images"]=1
        self.assertRaisesRegex(ValueError,"双图",plan,p)

    def test_unrelated(self):
        p=fixture("capture-bridge")
        p["shotmap"]["capture"]["side"]["source"]="watch"
        self.assertRaisesRegex(ValueError,"来源变化",plan,p)


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),"local FFmpeg required")
class LocalHandoff(unittest.TestCase):
    def setUp(self):
        root=tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.base=Path(root.name)
        (self.base/"inputs").mkdir()
        self.media("testsrc2=size=160x96:rate=12:duration=6","take.mp4")
        self.media("testsrc=size=160x96:rate=1","inputs/bridge.png")
        self.media("testsrc=size=172x96:rate=1","inputs/broken.png")

    def media(self,src,out):
        tail=["-frames:v","1"] if out.endswith("png") else ["-pix_fmt","yuv420p","-c:v","mpeg4"]
        subprocess.run(["ffmpeg","-nostdin","-v","error","-f","lavfi","-i",src,
                        *tail,str(self.base/out)],check=True)

    def call(self,action,**args):
        return director.execute(action,self.base,**args)

    def approve(self,*keys):
        table=self.call("status")["jobs"]
        items={k:dict(sha256=table[k]["sha256"],note="合成测试信号",accept=True) for k in keys}
        return self.call("review",items=items)

    def start(self,name):
        p=fixture(name)
        for j in p["jobs"].values():
            if j["kind"]=="video":
                j["native"]=False
        self.call("create",plan=p)
        return self.call("run",submit=0)["jobs"]

    def attach(self,k):
        a=self.call("claim",key=k)
        return self.call("attach",key=k,ticket=a["ticket"],file="take.mp4",
                         used={t:str(Path(v).relative_to(self.base)) for t,v in a["files"].items()})

    def test_parallel_and_review(self):
        self.start("shared-bridge")
        self.approve("bridge","broken")
        self.attach("reverse")
        r=self.attach("strike")["jobs"]
        def note(k,side):
            return dict(accept=True,note="共帧模拟",sha256=r[k]["sha256"],observed_states={side:{"桥面":"断桥"}})
        items={"reverse":note("reverse","start")}
        self.assertRaisesRegex(ValueError,"先或同时",self.call,"review",items=items)
        items["strike"]=note("strike","end")
        items["strike"]["observed_states"]["end"]["桥面"]="base"
        self.assertRaisesRegex(ValueError,"共帧实测",self.call,"review",items=items)
        self.assertEqual(self.call("status")["jobs"]["reverse"]["phase"],"review")
        items["strike"]=note("strike","end")
        self.assertEqual(self.call("review",items=items)["jobs"]["reverse"]["phase"],"approved")

        self.assertEqual(self.call("reset",key="strike",reason="模拟上镜重拍"),["strike"])
        renewed=self.call("status")["jobs"]["reverse"]
        self.assertEqual(renewed["phase"],"review")
        self.assertEqual(renewed["sha256"],r["reverse"]["sha256"])

    def capture(self,source,parents):
        self.approve(*parents)
        self.attach(source)
        self.approve(source)
        result=self.call("analyze",key=source,handoff=[2,4.5])
        f=next(x for x in result["frames"] if x["rank"]==1)
        return dict(file=f["file"],folder=result["folder"],observed="用本机测试图验证取证流程")

    def sword_clip(self):
        (self.base/"inputs/bridge.png").rename(self.base/"inputs/lan.png")
        (self.base/"inputs/broken.png").rename(self.base/"inputs/sword.png")
        self.start("capture-entity")
        self.approve("lan","sword")
        (self.base/"take.mp4").unlink()
        self.media("color=c=0x223444:s=640x360:r=12:d=6,"
                   "drawgrid=w=64:h=60:t=2:c=0x3f5766,"
                   "drawbox=x=58:y=168:w=130:h=24:c=0x71453e:t=fill,"
                   "drawbox=x=174:y=126:w=16:h=108:c=0xecad54:t=fill,"
                   "drawbox=x=190:y=160:w=166:h=40:c=0xcad7e3:t=fill,"
                   "drawbox=x=356:y=160:w=208:h=40:c=0xcad7e3:t=fill:enable='lt(t,1)+between(t,3,3.65)'",
                   "take.mp4")
        self.attach("hit")
        self.approve("hit")

    def test_watch_pipeline(self):
        self.sword_clip()
        out=self.call("analyze",key="hit",auto_watch=True)
        self.assertEqual(out["watch"]["regions"]["R1"]["start"],1)
        self.assertEqual(out["status"],"watch_only")
        self.assertTrue(all(f["rank"] is None for f in out["frames"]))
        self.assertEqual(self.call("status")["jobs"]["hit"]["phase"],"approved")
        confirm=dict(folder=out["folder"],bind={"剑身":"R1"})
        result=self.call("analyze",key="hit",confirm_watch=confirm)
        self.assertEqual(result["repair"]["findings"]["剑身"]["focus"]["first"],3)
        token=result["watch_hold"]["id"]
        f=next(x for x in out["frames"] if x["n"]==0)
        (self.base/out["folder"]/f["file"]).write_bytes(b"changed")
        self.assertRaisesRegex(ValueError,"原帧已变化",self.call,"analyze",key="hit",confirm_watch=confirm)
        jobs=self.call("status")["jobs"]
        self.assertEqual(jobs["hit"]["phase"],"review")
        self.assertIn("hit",jobs["returning"]["waiting"])
        self.assertNotIn("capture",jobs["half"])
        self.assertEqual({x["state"] for x in jobs["hit"]["watch_list"]},{"阿岚外观","剑身","剑位"})
        doc=self.call("read")
        self.assertIn("暂停继承",studio.board(doc))
        self.assertIn("returning",studio.snapshot(doc)["review"]["watch_wait"])
        self.assertRaisesRegex(ValueError,"视觉复核",self.call,"render")
        self.assertRaisesRegex(ValueError,"视觉复核",self.call,"export")
        plain=self.call("analyze",key="hit",handoff=[1,2.9])
        opt=dict(folder=plain["folder"],file=plain["frames"][0]["file"],observed="复看",
                 targets=["half"],states={"剑身":"折断"})
        self.assertRaisesRegex(ValueError,"暂停继承",self.call,"analyze",key="hit",use_frames=opt)
        item=dict(sha256=jobs["hit"]["sha256"],note="模拟人工复核",accept=True)
        self.assertRaisesRegex(ValueError,"resolve_watch",self.call,"review",items={"hit":item})
        item["resolve_watch"]="stale"
        self.assertRaisesRegex(ValueError,"resolve_watch",self.call,"review",items={"hit":item})
        item["resolve_watch"]=token
        resolved=self.call("review",items={"hit":item})["jobs"]
        self.assertNotIn("watch_wait",resolved["returning"])
        self.assertIn("capture",resolved["half"])
        self.assertEqual(resolved["hit"]["watch_history"][0]["hold"]["id"],token)

    def test_regression_with_clean_ending(self):
        self.sword_clip()
        box=[.61,.44,.22,.12]
        guard=dict(state="剑身",box=box,start=1.25,old=dict(n=2,box=box),new=dict(n=16,box=box))
        report=self.call("analyze",key="hit",handoff=[0,5.5],guards={"断口":guard})
        repair=report["repair"]
        fault=repair["findings"]["断口"]["first"]
        self.assertEqual((fault["reason"],fault["first"],fault["next_new"]),("return",3.,3.66667))
        self.assertEqual(report["status"],"no_candidate")
        self.assertTrue(all(f["rank"] is None for f in report["frames"]))
        impact=repair["scope"]
        self.assertEqual(impact["siblings"],["hurt"])
        self.assertEqual(impact["if_assets_replaced"]["affected"],["half","pass_on","returning"])
        self.assertIn("hurt",impact["if_source_replaced"]["affected"])
        self.assertEqual(repair["protected"],["hit"])
        pic=repair["preview"][0]
        self.assertLess(pic["pts"],3)
        opt=dict(folder=report["folder"],file=pic["file"],observed="模拟",states={"剑身":"折断"},targets=["half"])
        self.assertRaisesRegex(ValueError,"状态异常",self.call,"analyze",key="hit",use_frames=opt)
        self.assertEqual(self.call("status")["jobs"]["hit"]["phase"],"approved")

    def test_two_angles_from_one_real_frame(self):
        (self.base/"inputs/broken.png").unlink()
        table=self.start("capture-bridge")
        self.assertEqual(table["side"]["phase"],"pending")
        opt=self.capture("strike",["bridge"])
        opt["states"]={"桥面":"base"}
        self.assertRaisesRegex(ValueError,"实测阶段",self.call,"analyze",key="strike",use_frames=opt)
        opt["states"]={"桥面":"断桥"}
        opt["uncertain"]=["断口"]
        self.assertRaisesRegex(ValueError,"不确定",self.call,"analyze",key="strike",use_frames=opt)
        del opt["uncertain"]
        result=self.call("analyze",key="strike",use_frames=opt)
        self.assertFalse(result["submitted"])
        self.assertEqual(len({x["frame"] for x in result["changes"]}),1)
        self.assertEqual(self.call("status")["revision"],result["revision"])
        self.assertIn("北岸向南",result["plan"]["jobs"]["broken"]["prompt"])
        self.assertIn("东岸向西",result["plan"]["jobs"]["side"]["prompt"])
        self.call("revise",plan=result["plan"],revision=result["revision"])
        self.call("run",submit=0)
        f=result["changes"][0]["frame"]
        j=self.approve(f)["jobs"]
        self.assertEqual([j[k]["ready"] for k in ("broken","side")],["agent","agent"])
        self.assertEqual(j["reverse"]["waiting"],["broken"])
        self.assertEqual(j["watch"]["waiting"],["side"])
        self.assertEqual(set(self.call("reset",key="side",reason="模拟角度改动")),{"side","watch"})

    def test_character_and_prop(self):
        (self.base/"inputs/bridge.png").rename(self.base/"inputs/lan.png")
        (self.base/"inputs/broken.png").rename(self.base/"inputs/sword.png")
        self.start("capture-entity")
        opt=self.capture("hit",["lan","sword"])
        opt["states"]={"剑身":"折断","阿岚外观":"伤后"}
        result=self.call("analyze",key="hit",use_frames=opt)
        self.assertEqual({r["target"] for r in result["changes"]},{"hurt","half"})
        jobs=result["plan"]["jobs"]
        self.assertEqual(jobs["hurt"]["refs"]["@图片2"],jobs["half"]["refs"]["@图片2"])
        self.assertEqual(jobs[jobs["half"]["refs"]["@图片2"]]["frame_origin"]["states"],opt["states"])
        self.assertEqual(jobs["hurt"]["refs"]["@图片1"],"lan")
        self.assertEqual(jobs["half"]["refs"]["@图片1"],"sword")
        self.assertFalse(result["impact"]["approved_at_risk"])

