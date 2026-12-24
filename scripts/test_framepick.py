import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
import director
import framepick as fp


class Sampling(unittest.TestCase):
    def setUp(self):
        self.rows=[dict(pts=i*.1,delta=1,detail=8,light=110) for i in range(20)]

    def test_last_segment(self):
        self.rows[15]["delta"]=44
        cuts,ids=fp.choose(self.rows)
        self.assertEqual(cuts,[15])
        self.assertTrue(ids and all(15<i<19 for i in ids))

    def test_no_fallback_across_cut(self):
        self.rows[-1]["delta"]=65
        self.assertFalse(fp.choose(self.rows)[1])

    def test_dark_or_old(self):
        for r in self.rows[8:]:
            r["light"]=1
        self.assertFalse(fp.choose(self.rows)[1])

    def test_regions_end_at_cut(self):
        raw=b"".join(bytes([n])*fp.W*fp.H for n in (10,11,18,255))
        rows=fp.measure(raw,[0,.1,.2,.3])
        changes=fp.changes(raw,rows,[3],{"hand":[0,0,.3,.2]})["hand"]
        self.assertTrue(changes["reframe_required"])
        self.assertEqual(changes["peak_delta"],8)
        self.assertEqual(changes["stop"],.2)

    def test_bad_crop(self):
        self.assertRaises(ValueError,fp.changes,b"",self.rows,[],{"x":[.99,0,.5,1]})


class Proposal(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        base=Path(temp.name).resolve()
        folder=base/".cine"/"sample"
        folder.mkdir(parents=True)
        self.video=base/"video.mp4"
        self.video.write_bytes(b"video")
        self.image=folder/"03.png"
        self.image.write_bytes(b"image")
        self.report=dict(sha256=director.sha(self.video),frames=[dict(file="03.png",rank=1,
                         pts=3.9,sha256=director.sha(self.image))])
        director.write(folder/"frames.json",self.report)
        plan=director.read(Path(__file__).resolve().parents[1]/"assets/scene-handoff.json")
        plan["jobs"]["broken"]["role"]="frame"
        self.pr=SimpleNamespace(base=base,media=folder.parent,jobs={"reverse":{"mode":"reference"}},source=plan,db=dict(plan=plan,revision=2),
                    records={"strike":dict(phase="approved",path="video.mp4",sha256=self.report["sha256"]),
                             "reverse":dict(phase="pending")})
        self.req=dict(folder=".cine/sample",file="03.png",slot="@图片1",target="reverse",
                      observed="桥板已断",states={"桥面":"断桥"})

    def draft(self):
        return fp.propose(self.pr,"strike",self.video,self.req)

    def test_only_draft_and_recheck(self):
        r=self.draft()
        self.assertFalse(r["submitted"])
        self.assertEqual(self.pr.source["jobs"]["reverse"]["refs"]["@图片1"],"broken")
        self.assertEqual(r["plan"]["jobs"]["reverse"]["refs"]["@图片1"],r["frame"])
        new=r["plan"]["jobs"][r["frame"]]
        fp.verify(self.pr,new,self.image)
        self.video.write_bytes(b"later")
        self.assertRaises(ValueError,fp.verify,self.pr,new,self.image)

    def test_cannot_replace_master(self):
        self.pr.source["jobs"]["broken"]["role"]="scene"
        self.assertRaisesRegex(ValueError,"母图",self.draft)

    def test_changed_image(self):
        self.image.write_bytes(b"wrong")
        self.assertRaisesRegex(ValueError,"图片已变",self.draft)

    def test_mismatch(self):
        self.req["states"]={"桥面":"base"}
        self.assertRaisesRegex(ValueError,"阶段",self.draft)

    def test_uncertain(self):
        self.req["uncertain"]=["石板是否已断"]
        self.assertRaisesRegex(ValueError,"不确定",self.draft)

    def test_stale_source(self):
        self.video.write_bytes(b"other")
        self.assertRaisesRegex(ValueError,"原片已变",self.draft)

    def stage(self):
        self.pr.source["jobs"]["broken"]["role"]="scene"
        self.pr.source["adapters"]["paint"]=dict(driver="agent",kind="image",model="本机生图",images=2)
        self.pr.records.update(broken=dict(phase="pending"),bridge=dict(phase="approved"))
        self.req.pop("slot")
        self.req.update(target="broken",derive=dict(parent="bridge",route="paint",keep="桥墩间距",change="桥板断口"))

    def test_stage_proposal(self):
        self.stage()
        draft=self.draft()
        jobs=draft["plan"]["jobs"]
        self.assertEqual(jobs["broken"]["refs"],{"@图片1":"bridge","@图片2":draft["frame"]})
        self.assertIn("桥板断口",jobs["broken"]["prompt"])
        self.assertEqual(jobs["reverse"]["refs"]["@图片1"],"broken")
        self.assertIn("file",self.pr.source["jobs"]["broken"])
        self.assertNotIn("file",jobs["broken"])
        self.assertFalse(draft["submitted"])

    def test_missing_input_after_local_probe(self):
        self.stage()
        self.pr.records["broken"]["phase"]="failed"
        self.assertEqual(self.draft()["action"],"derive_asset")

    def test_preserve_real_stage(self):
        self.stage()
        file=self.pr.base/self.pr.source["jobs"]["broken"]["file"]
        file.parent.mkdir(exist_ok=True)
        file.write_bytes(b"earlier take")
        self.assertRaisesRegex(ValueError,"占位图",self.draft)
        self.assertEqual(file.read_bytes(),b"earlier take")

    def test_no_blind_parent(self):
        self.stage()
        self.pr.records["bridge"]["phase"]="pending"
        self.assertRaisesRegex(ValueError,"验收母图",self.draft)

    def test_adapter_must_fit_both(self):
        self.stage()
        self.pr.source["adapters"]["paint"]["images"]=1
        self.assertRaisesRegex(ValueError,"槽数",self.draft)

    def test_in_flight(self):
        self.pr.records["reverse"]["phase"]="queued"
        self.assertRaisesRegex(ValueError,"待拍",self.draft)
