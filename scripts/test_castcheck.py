"""Numeric fixtures, temporary receipts and no generated media."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

import castcheck as cc
import conductor
import director
import script_continuity as sc
import statewatch
import watch
import test_script_continuity as fixtures


def sample(reverse=False, light=0):
    values=[25+int(i*170/cc.W)+light for i in range(cc.W)]
    if reverse:
        values.reverse()
    return b"".join(bytes((v,v,v)) for v in values)*cc.H


class Region(TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base=Path(tmp.name).resolve()
        jobs,records={},{}
        for key in ("same","other","v"):
            video=key=="v"
            jobs[key]=dict(kind="video" if video else "image",role="character",subject="芸")
            (base/key).write_bytes(key.encode())
            records[key]=dict(path=key,sha256=director.sha(base/key),duration=4,
                              phase="review" if video else "approved")
        self.pr=SimpleNamespace(base=base,jobs=jobs,records=records,watch_wait={})
        self.box=[0,0,1,1]
        self.spec=dict(subject="芸",against="same",reference_box=self.box,other="other",
                       other_box=self.box,samples=[dict(at=t,box=self.box) for t in (0,1,3)])

    def test_constant_and_light(self):
        a=cc.region(sample(),self.box)
        very_dark=cc.region(bytes(cc.W*cc.H*3),self.box)
        result=cc.compare(a,very_dark)
        self.assertIsNone(result["structure"])
        self.assertIn("纹理不足，结构不可判",result["review"])
        changed=cc.compare(a,cc.region(sample(light=40),self.box))
        self.assertEqual(changed["structure"],1)
        self.assertIn("明暗偏移",changed["review"])
        self.assertRaises(ValueError,cc.region,sample(),[0,0,.01,.1])
        self.assertRaises(ValueError,statewatch.classify,[])

    def test_mirrored_old_stage_and_no_writes(self):
        prev=deepcopy(self.pr.records)
        def decode(path,window,*args,**kwargs):
            return [window[0]],sample(path.name=="other" or window[0]==3)
        with patch("framepick.decode",side_effect=decode):
            result=director.Project.analyze(self.pr,"v",cast_check=self.spec)
            self.assertEqual(self.pr.records,prev)
            self.assertEqual(result["samples"][0]["review"],[])
            self.assertIn("另一版",result["samples"][-1]["review"][0])
            self.assertEqual(result["samples"][-1]["scores"]["against"]["mirrored"],1)
            self.assertRaises(ValueError,cc.inspect,self.pr,"v",dict(self.spec,samples=self.spec["samples"][::-1]))
            self.assertRaises(ValueError,cc.inspect,self.pr,"v",dict(self.spec,samples=[dict(at=4,box=self.box)]))

    def test_ref_guard(self):
        self.pr.jobs["same"]["subject"]="另一个人"
        self.assertRaisesRegex(ValueError,"同主体",cc.inspect,self.pr,"v",self.spec)
        self.pr.jobs["same"]["subject"]="芸"
        self.pr.watch_wait["same"]=["same"]
        self.assertRaisesRegex(ValueError,"待核",cc.inspect,self.pr,"v",self.spec)
        self.pr.watch_wait.clear()
        (self.pr.base/"same").write_bytes(b"changed")
        self.assertRaisesRegex(ValueError,"文件版本",cc.inspect,self.pr,"v",self.spec)


class Managed(TestCase):
    setUp=fixtures.Continuity.setUp

    def test_watch_list_hidden_and_change(self):
        self.second.update(entity_hidden={"手":"墙挡"},proof="芸右袖三角裂口，停步")
        data=dict(direction=dict(beats=[dict(id=k,asset="v",expect=b["expect"],change=b.get("change",{}))
                                         for k,b in [("伤",self.first),("回场",self.second)]]))
        old=deepcopy(data)
        for extra in ({},dict(shotmap=dict(shots=[dict(job="v",id="S",lane="A")]))):
            checks=watch.checklist(dict(data,**extra),"v",self.story)
            self.assertEqual(len(checks),4)
            hand=[c for c in checks if c["state"]=="手"]
            self.assertEqual([c["mode"] for c in hand],["change","hidden"])
            self.assertEqual(hand[0]["new"],"右手垂落")
            self.assertEqual(hand[0]["subject"],"芸")
        self.assertEqual(data,old)

    def test_entry_and_exit_references(self):
        packet=dict(instructions="")
        dec=dict(story=self.story,design=dict(assets=self.assets))
        records={k:dict(phase="approved",sha256=k,path=k) for k in self.assets}
        row=dict(story_beats=[dict(id="伤")],refs=["clean"])
        sc.review_packet(packet,{},dec,records,row,dict(continuity_version=2),sc.states(self.story))
        required=packet["identity_checks"]
        self.assertEqual(set(required),{"clean","torn"})
        result=dict(story_seen={"伤":dict(span=[1,3])},identity_seen={
            k:dict(sha256=k,event="伤",at=t,seen=k+"对应部位可见",limit="不核背面") for k,t in [("clean",1),("torn",2)]})
        cc.evidence(required,result,conductor.observations)
        wrong=deepcopy(result)
        wrong["identity_seen"]["clean"]["at"]=2.5
        self.assertRaisesRegex(ValueError,"次序倒置",cc.evidence,required,wrong,conductor.observations,
                               packet["state_checks"])
        for change in (dict(at=3),dict(sha256="old"),dict(event="回场")):
            bad=deepcopy(result)
            bad["identity_seen"]["clean"].update(change)
            self.assertRaises(ValueError,cc.evidence,required,bad,conductor.observations)

    def test_earlier_recut_and_cycle(self):
        with TemporaryDirectory() as folder:
            a,b,c=[Path(folder).resolve()/k for k in ("A","B","C")]
            decisions=dict(story=self.story,design=dict(assets={}))
            for p in (a,b):
                p.mkdir()
                (p/"film").write_bytes(p.name.encode())
                db=dict(workflow=dict(decisions=decisions),current=dict(phase="approved",path="film",
                         sha256=director.sha(p/"film")))
                if p==b:
                    db["workflow"]["carry_in"]=sc.episode(director,b,"A")
                director.write(p/"director.json",db)
            self.assertEqual(sc.episode(director,c,"B")["project"],"B")
            (a/"film").write_bytes(b"recut")
            self.assertRaisesRegex(ValueError,"上游集",sc.episode,director,c,"B")
            db["workflow"]["carry_in"]["project"]="C"
            director.write(b/"director.json",db)
            self.assertRaisesRegex(ValueError,"循环",sc.episode,director,c,"B")
