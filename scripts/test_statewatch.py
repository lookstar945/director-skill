"""Test colour, timing, ambiguity, source validity and downstream eligibility."""
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch
import framepick as fp
import statewatch as sw
import director


class States(TestCase):
    def setUp(self):
        self.box=[0,0,1,1]
        self.g=dict(box=self.box,start=.1,old=dict(n=0,box=self.box),new=dict(n=1,box=self.box))

    def check(self,seq="abbb",cuts=(),tracks=None,pr=None):
        rgb={"a":(200,20,20),"b":(20,110,20),"c":(20,20,180)}
        raw=b"".join(bytes(rgb[k])*(sw.SIZE//3) for k in seq)
        times=[i/10 for i in range(len(seq))]
        def decode(path,*args,**kwargs):
            if path=="clip":
                return times,raw
            return [0],raw[:sw.SIZE]
        with patch.object(fp,"decode",decode):
            result,first,ids=sw.run("clip",(0,len(seq)/10),times,cuts,tracks or {},{"袖":self.g},pr)
        return result["袖"]

    def test_equal_luma_new(self):
        self.assertEqual(self.check()["status"],"consistent")

    def test_revert_then_recover(self):
        v=self.check("abbaabb")
        self.assertEqual(v["status"],"old_like")
        self.assertEqual((v["runs"][0]["first"],v["runs"][0]["last"]),(.3,.4))

    def test_single_flash(self):
        self.assertEqual(self.check("abbab")["status"],"uncertain")

    def test_unseen(self):
        self.assertEqual(self.check("abbcc")["runs"][0]["why"],"unknown")

    def test_cut(self):
        self.assertEqual(self.check(cuts=[2])["runs"][0]["why"],"cut")

    def test_start_on_cut(self):
        self.assertEqual(self.check(cuts=[1])["status"],"consistent")

    def test_lost(self):
        self.g.pop("box")
        self.g["track"]="袖口"
        tr=[dict(status=s,box=self.box) for s in ("anchor","follow","suggest","anchor")]
        self.assertEqual(self.check(tracks={"袖口":{"trace":tr}})["runs"][0]["why"],"lost")

    def test_bad_interval(self):
        self.g["start"]=.3
        self.assertRaisesRegex(ValueError,"至少留两帧",self.check)

    def test_duplicate(self):
        self.g["old"]["n"]=1
        self.assertRaisesRegex(ValueError,"区分不足",self.check)

    def test_foreign_reference(self):
        self.g["old"]=dict(job="base",box=self.box)
        self.assertRaisesRegex(ValueError,"工程内",self.check)

    def test_version(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp).resolve()
            img=base/"a.png"
            img.write_bytes(b"fixture")
            rec=dict(path="a.png",phase="approved",sha256=director.sha(img))
            pr=SimpleNamespace(base=base,jobs={"base":dict(kind="image")},records={"base":rec})
            self.g["old"]=dict(job="base",box=self.box)
            checks={"袖":self.check(pr=pr)}
            sw.verify(pr,checks)
            img.write_bytes(b"replacement")
            self.assertRaisesRegex(ValueError,"已变化",sw.verify,pr,checks)

    def test_no_candidate_on_return(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"raw.mp4"
            path.write_bytes(b"test")
            folder=Path(tmp)/"test"
            def decode(src,window,out):
                if out:
                    for i,_ in enumerate(out[1],1):
                        (folder/f"{i:02d}.png").write_bytes(b"frame")
                    return [i/10 for i in out[1]],b""
                return [i/10 for i in range(5)],bytes([80,120])*(5*fp.W*fp.H//2)
            with patch.object(fp,"probe",return_value=[1]),patch.object(fp,"decode",decode),patch.object(
                    sw,"run",return_value=({"袖":self.check("abbaa")},1,{1,3,4})):
                result=fp.scan(path,folder,[0,.5],guards={"袖":self.g})
            self.assertEqual(result["status"],"no_candidate")
            self.assertTrue((folder/"guards.json").is_file())
            self.assertTrue(all(not f["rank"] for f in result["frames"]))
