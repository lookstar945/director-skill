"""Offline, externally submitted jobs are always stubbed. No provider or generated media."""
import json
import os
from pathlib import Path
import subprocess
import sys
from unittest import TestCase
from unittest.mock import patch

import director as d
import providers
import test_conductor as fixture


class Runtime(TestCase):
    setUp=fixture.Direction.setUp
    start=fixture.Direction.start
    first=fixture.Direction.first
    review=fixture.Direction.review
    approve=fixture.Direction.approve
    do=fixture.Direction.do
    send=fixture.Direction.send

    def image_grant(self):
        p=self.first(until="assets")
        self.asset["source"]="generate"
        self.plan["jobs"]["street"]=dict(self.item,kind="image",route="fal-still",
                                         reason="geography",prompt="旧木窗，夜色")
        p=self.send(self.send(p,self.design),dict(plan=self.plan))
        self.assertEqual(p["task"],"authorize")
        return self.do("confirm",ticket=p["ticket"],evidence="offline only")

    def test_pending_profile_change_revokes_grant(self):
        p=self.image_grant()
        self.assertEqual(p["task"],"order")
        caps=providers.profiles()
        caps["fal-still"]["model"]="demo/changed"
        with patch.object(providers,"profiles",return_value=caps):
            q=self.do("next")
            self.assertEqual((q["task"],q["remaining"]),("authorize",0))
            self.assertEqual(q["model"],"demo/changed")
            self.assertRaises(ValueError,self.send,p,{})

    def test_queued_take_after_input_change(self):
        p=self.approve(self.review())
        self.shots["shots"]["v"].update(refs=["street"],uses={"street":["布局"]})
        p=self.send(p,self.shots)
        self.plan["jobs"]["v"]=dict(kind="video",route="fal-reference",native=False,seconds=8,options=dict(aspect_ratio="16:9"),
            refs={"@图片1":"street"},handles=[0,0],beats=[dict(action=6,hold=2)],
            prompt="【参考素材】\n@图片1 街道\n【逐镜演绎】\n镜1｜0–8秒 镜头沿街下行。")
        p=fixture.preflight(self,self.send(p,dict(plan=self.plan)))
        p=self.do("confirm",ticket=p["ticket"],evidence="offline only")
        with patch.object(providers,"prepare",return_value=({},p["bindings"])), \
             patch.object(providers,"submit",return_value="existing") as post, \
             patch.object(providers,"poll",return_value=None) as poll:
            q=self.send(p,{})
            self.assertEqual(q["task"],"poll")
            self.source.write_bytes(b"version 2")
            q=self.do("next")
            self.assertEqual((q["task"],q["remaining"]),("poll",0))
            self.assertIn("changed",q["blockers"])
            self.assertEqual(self.do("next")["ticket"],q["ticket"])
            caps=providers.profiles()
            caps["fal-reference"]["base"]="https://wrong.invalid"
            with patch.object(providers,"profiles",return_value=caps):
                wrong=self.do("next")
                self.assertEqual(wrong["task"],"blocked")
                self.assertIn("v",wrong["blockers"]["receipts"])
                poll.assert_called_once()
            q=self.do("next")
            self.assertEqual(q["task"],"poll")
            poll.side_effect=providers.Declined("offline closed")
            r=self.send(q,{})
            self.assertEqual(r["task"],"blocked")
            self.assertIn("changed",r["blockers"])
            post.assert_called_once()
            self.assertEqual(poll.call_count,2)

    def film(self):
        def clip():
            return dict(kind="video",route="fal-text",native=False,seconds=8,options=dict(aspect_ratio="16:9"),handles=[0,0],
                        beats=[dict(action=6,hold=2)],prompt="【逐镜演绎】\n镜1｜0–8秒 镜头沿街下行。")
        return dict(version=1,jobs=dict(v1=clip(),v2=clip()))

    def test_two_takes_are_not_single_job(self):
        with self.assertRaisesRegex(ValueError,"begin"):
            d.public_execute("create",self.base,plan=self.film(),standalone=True)
        self.assertFalse((self.base/"director.json").exists())

    def test_import_not_promoted_by_revise(self):
        d.public_execute("create",self.base,plan=self.plan)
        with self.assertRaisesRegex(ValueError,"begin"):
            d.public_execute("revise",self.base,revision=1,plan=self.film(),standalone=True)
        self.assertEqual(self.do("read")["revision"],1)

    def test_independent_generation_with_import_and_revision(self):
        plan=self.film()
        plan["jobs"].pop("v2")
        plan["jobs"].update(self.plan["jobs"])
        d.public_execute("create",self.base,plan=plan,standalone=True)
        d.public_execute("revise",self.base,plan=plan,revision=1)
        with self.assertRaisesRegex(ValueError,"begin"):
            d.public_execute("revise",self.base,plan=self.film(),revision=2)
        self.assertEqual(self.do("read")["revision"],2)

    def test_unaffected_grants_are_preserved(self):
        self.image_grant()
        pr=d.Project(self.base)
        wf=pr.db["workflow"]
        wf.update(grant_keys=["street","independent"],remaining=2)
        pr.invalidate(["street"])
        self.assertEqual((wf["grant_keys"],wf["remaining"]),(["independent"],1))

    def test_original_unmarked_v1_compatible(self):
        self.do("create",plan=self.plan)
        self.assertEqual(d.public_execute("revise",self.base,revision=1,plan=self.film())["revision"],2)

    def test_unicode_json_pipe(self):
        cmd=[sys.executable,"-B",str(Path(d.__file__)),"begin",str(self.base),"--input","-"]
        env=dict(os.environ,PYTHONIOENCODING="ascii")
        content=json.dumps({"brief":"冷窗边的旧伞","locks":[],"required":{}},ensure_ascii=False)
        result=subprocess.run(cmd,input=content.encode("utf-8-sig"),capture_output=True,env=env,timeout=25)
        self.assertEqual(result.returncode,0,result.stderr[:190])
        self.assertEqual(json.loads(result.stdout)["brief"],"冷窗边的旧伞")
