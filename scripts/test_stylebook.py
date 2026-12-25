"""Verify lookup, final-prompt continuity and optional local review without new orders."""
from pathlib import Path
from copy import deepcopy
from unittest import TestCase,skipUnless
import shutil
import tempfile
import subprocess
import director,studio,stylebook,styleproof,treatment


def example():
    return director.read(Path(__file__).resolve().parents[1]/"assets/style-link.json")


class Styles(TestCase):
    def test_all(self):
        media,art,bases,aliases=stylebook.index()
        self.assertEqual(set(media),set(art))
        self.assertEqual(len(media),49)
        for k,v in aliases.items():
            self.assertEqual(stylebook.exact(k,aliases),v)
            self.assertEqual(list(stylebook.query(k)["profiles"]),[v])
            self.assertIn(bases[v],art)

    def test_phrases(self):
        for phrase,target in (("我想要《双城之战》那种画风","绘制感三维"),
                              ("写实真人","电影写实"),("珠光写实３Ｄ","珠光高拟真三维"),
                              (" UE 5 电影级写实 ","UE5电影级写实"),("日系二次元","日系二次元")):
            self.assertEqual(treatment.atelier([phrase])[phrase],treatment.atelier([target])[target])
            self.assertEqual(treatment.cards([phrase])["media-language"][phrase],
                             treatment.cards([target])["media-language"][target])

    def test_exclusion(self):
        d=stylebook.query("不需要写真，不要真人和赛博朋克，改用珠光写实3D")
        self.assertEqual(d["excluded"],["电影写实","赛博朋克"])
        self.assertEqual(list(d["profiles"]),["珠光高拟真三维"])

    def test_mixed(self):
        d=stylebook.query("真人背景加手绘人物")
        self.assertEqual(d["status"],"分开取用")
        self.assertEqual(list(d["profiles"]),["电影写实","二维手绘"])
        self.assertIn("待推导",treatment.cards(["真人背景加手绘人物"]))

    def test_unknown(self):
        self.assertEqual(stylebook.query("蓝晒蝉翼")["status"],"待推导")
        self.assertEqual(stylebook.query("notue5word")["status"],"待推导")

    def test_motion(self):
        data=stylebook.query("珠光写实3D")["profiles"]["珠光高拟真三维"]
        self.assertIn("眼球",data["motion"])
        self.assertNotEqual(data["cast"],stylebook.query("真人")["profiles"]["电影写实"]["cast"])


class Links(TestCase):
    def setUp(self):
        self.p=example()
        self.r=self.p["treatment"]

    def bad(self,reason):
        self.assertRaisesRegex(ValueError,reason,director.execute,"plan",plan=self.p)

    def test_plain(self):
        orig=deepcopy(self.p)
        tmp=director.execute("plan",plan=self.p)
        self.assertEqual(orig,self.p)
        self.assertTrue(all(not v["needs"] for v in tmp.values()))
        for v in tmp.values():
            self.assertNotIn("style_link",v["request"])
            self.assertNotIn("双城之战",v["request"]["prompt"])
            self.assertIn(self.p["design"]["面貌"],v["request"]["prompt"])
        rows=studio.snapshot(self.p)["review"]["styles"]
        self.assertEqual(rows["walk"]["media"],rows["turn"]["media"])
        self.assertEqual(set(rows["mirror"]["locks"]),{"脸与肩","灯","三维"})
        self.assertIn("跨进镜面幻境",studio.board(self.p))

    def test_reverse_declaration(self):
        self.p["treatment"]=dict(reversed(list(self.r.items())))
        self.assertIn("灯",studio.snapshot(self.p)["review"]["styles"]["turn"]["locks"])

    def test_missing_phrase(self):
        j=self.p["jobs"]["turn"]
        j["prompt"]=j["prompt"].replace("{{design:画法}}","漂亮")
        self.bad("最终正文未继承 绘制")

    def test_unmarked_switch(self):
        del self.r["mirror"]["style_link"]["shift"]
        self.bad("转画风")

    def test_missing_bridge(self):
        self.r["mirror"]["style_link"]["shift"]["cue"]="没有这句话"
        self.bad("独立依据")

    def test_conflicting_face(self):
        self.r["turn"]["locks"]={"脸与肩":"左眉尾"}
        self.bad("未继承 脸与肩")

    def test_loop(self):
        self.r["walk"]["style_link"]={"from":"turn"}
        self.bad("继承循环")

    def test_unknown_key(self):
        self.r["mirror"]["style_link"]["keep"]=["不存在的发饰"]
        self.bad("继承维度")

    def test_unlinked(self):
        self.r["walk"]["style_link"]={"from":"missing"}
        self.bad("来源须为已有")

    def test_unknown_style(self):
        self.r["walk"]["media"]=self.r["turn"]["media"]="自定义折射玻璃"
        self.assertEqual(studio.snapshot(self.p)["review"]["styles"]["turn"]["media"],"自定义折射玻璃")


class Sampling(TestCase):
    def test_avoid_cut(self):
        rows=[dict(pts=i,delta=i) for i in range(9)]
        tags=styleproof.select(rows,[6],None)
        self.assertIn("画面变化较大",tags[4])
        manual=styleproof.select(rows,[6],6)
        self.assertNotIn(5,manual)
        self.assertIn("指定时刻附近",manual[6])

    @skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),"local ffmpeg required")
    def test_local(self):
        with tempfile.TemporaryDirectory() as d:
            base=Path(d).resolve()
            def call(op,**kw):
                return director.execute(op,base,**kw)
            call("create",plan=example())
            for k in ("walk","turn"):
                file=k+".mp4"
                subprocess.run(["ffmpeg","-nostdin","-v","error","-f","lavfi","-i",
                    "testsrc2=size=192x112:rate=12:duration=6","-c:v","mpeg4",str(base/file)],check=True)
                ticket=call("claim",key=k)["ticket"]
                call("attach",key=k,file=file,ticket=ticket,used={})
            opts=dict(against="walk",src=[1,4],at=2.25,ref_src=[4,6])
            self.assertRaisesRegex(ValueError,"参考尚未",call,"analyze",key="turn",style_check=opts)
            src=call("status")["jobs"]["walk"]
            call("review",items={"walk":dict(accept=True,sha256=src["sha256"],note="本地合成测试信号")})
            before=call("status")
            report=call("analyze",key="turn",style_check=opts)
            self.assertEqual(before,call("status"))
            self.assertIn("绘制感三维",Path(report["index"]).read_text("utf8"))
            self.assertTrue(any(f["pts"]==2.25 for f in report["current"]["frames"]))
            self.assertFalse(report["media_verified"])
            self.assertFalse((Path(report["index"]).parent/"frames.json").exists())
            self.assertRaisesRegex(ValueError,"指定时刻",call,"analyze",key="turn",style_check=dict(src=[1,2],at=2))
            self.assertRaisesRegex(ValueError,"单独调用",call,"analyze",key="turn",style_check={},handoff=[1,2])

