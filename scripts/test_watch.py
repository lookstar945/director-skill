"""Offline change discovery, review persistence and branch isolation."""
import tempfile
from pathlib import Path
from types import SimpleNamespace as NS
from unittest import TestCase
from unittest.mock import patch
import director
import watch
import test_handoffplan as fixtures


def local(indices=()):
    return [(20,35,45) if i not in indices else (210,20,80) for i in range(200)]


def locate(*frames,cuts=()):
    return watch.locate(frames,[i/10 for i in range(len(frames))],cuts)


class Detection(TestCase):
    def setUp(self):
        self.a=local()
        self.b=local([1,2,3])

    def test_empty(self):
        self.assertFalse(locate(*[self.a]*7)["regions"])

    def test_flash(self):
        self.assertFalse(locate(self.a,self.a,self.b,self.a,self.a,self.a)["regions"])

    def test_whole_frame(self):
        c=local(range(200))
        result=locate(self.a,self.a,c,c,c)
        self.assertFalse(result["regions"])
        self.assertTrue(result["warnings"])

    def test_multiple(self):
        c=local([1,2,3,136,137,138])
        result=locate(self.a,self.a,c,c,c,c)
        self.assertEqual(len(result["regions"]),2)

    def test_cut(self):
        result=locate(self.a,self.a,self.b,self.b,self.b,self.a,self.a,cuts=[5])
        self.assertFalse(result["regions"]["R1"]["to_end"])
        self.assertTrue(result["warnings"])

    def test_tiny(self):
        c=local([2])
        self.assertFalse(locate(self.a,self.a,c,c,c)["regions"])

    def test_repeated_use(self):
        pr=NS(source={"edit":{"clips":[dict(asset="a",src=[0,3])]*2}})
        self.assertRaisesRegex(ValueError,"多次",watch.window,pr,"a")

    def test_scene_and_inheritance(self):
        p=fixtures.fixture("capture-bridge")
        v=watch.checklist(p,"strike")[0]
        self.assertEqual((v["subject"],v["mode"],v["state"]),("石桥","change","桥面"))
        self.assertIn("断口",v["new"])
        self.assertEqual(watch.checklist(p,"reverse")[0]["mode"],"keep")
        p["shotmap"]["shots"][0]["scene_hidden"]="挡住"
        self.assertEqual(watch.checklist(p,"strike")[0]["mode"],"hidden")

    def test_directed_ledger(self):
        shot=dict(id="x",direction_id="d",job="v",lane="past")
        data=dict(shotmap=dict(shots=[shot]),direction=dict(world={"灯":"亮"},beats=[
            dict(id="d",asset="v",shot=1,lane="past",expect={"灯":"亮"},change={"灯":"暗"})]))
        self.assertEqual(watch.checklist(data,"v")[0]["after"],"暗")
        del data["shotmap"]
        self.assertEqual(watch.checklist(data,"v")[0]["before"],"亮")

    def test_transitive_and_soft(self):
        graph={"a":set(),"b":set(),"c":{"b"},"d":set()}
        records={"a":{"watch_hold":{"id":"held"}}}
        data=dict(shotmap=dict(shared_frames={"b":{"source":"a"}}))
        self.assertEqual(watch.waiting(records,data,graph,list(graph)),{"a":["a"],"b":["a"],"c":["a"]})

    def test_cut_cannot_reuse_initial_area(self):
        result=locate(self.a,self.a,self.b,self.b,self.b,self.b,self.b,self.b,cuts=[2])
        self.assertFalse(result["regions"])

    def test_unrelated_export(self):
        pr=NS(source=dict(deliver=["b"],edit=dict(clips=[dict(asset="c")])),watch_wait={"a":["a"]})
        self.assertEqual(watch.output_affected(pr),[])
        pr.watch_wait["c"]=["a"]
        self.assertEqual(watch.output_affected(pr),["c"])

    def test_binding_validation(self):
        with tempfile.TemporaryDirectory() as d:
            base=Path(d).resolve()
            media=base/".cine"
            (media/"clip").mkdir(parents=True)
            pr=NS(base=base,media=media,db={"revision":1},records={"v":{"sha256":"hash"}})
            info=dict(source="v",revision=1,checks=[dict(state="剑身",mode="change")],
                      regions={"R1":dict(to_end=False)})
            with patch.object(director,"read",return_value=dict(watch=info,sha256="hash")):
                def confirm(binding):
                    return watch.bind(pr,"v",dict(folder=".cine/clip",bind=binding))
                self.assertRaisesRegex(ValueError,"切镜",confirm,{"剑身":"R1"})
                self.assertRaisesRegex(ValueError,"可见",confirm,{"面孔":"R1"})
                self.assertRaisesRegex(ValueError,"独立",confirm,{"甲":"R1","乙":"R1"})
                pr.db["revision"]=2
                self.assertRaisesRegex(ValueError,"版本",confirm,{"剑身":"R1"})

