"""Synthetic receipts and offline story checks. No calls to external services."""
from io import BytesIO
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

import director
import providers


def error(code, obj):
    raw = obj if isinstance(obj,bytes) else json.dumps(obj).encode()
    return HTTPError("https://invalid.example/", code, "hidden", {}, BytesIO(raw))


def blocked():
    return {"detail":[{"type":"content_policy_violation", "loc":["body","image_urls",0],
                       "categories":["violence","model_moderated","private"],
                       "input":"private","msg":"private"},
                      {"type":"content_policy_violation", "loc":["body","prompt"],
                       "categories":["sexual"]}]}


class Review(unittest.TestCase):
    def setUp(self):
        self.p=providers.profiles()["fal-still"]
        fake=patch("providers.http.build_opener")
        self.addCleanup(fake.stop)
        self.send=fake.start().return_value.open

    def test_submission(self):
        self.send.side_effect=error(422,blocked())
        with self.assertRaises(providers.ContentDeclined) as caught:
            providers.submit(self.p,{},"test")
        self.assertEqual(caught.exception.review,dict(fields=["image_urls[0]","prompt"],
                          categories=["model_moderated","sexual","violence"]))
        self.assertNotIn("private",str(caught.exception))

    def test_no_policy_guess(self):
        for code,reason in [(403,{}),(422,{"detail":[{"type":"image_too_large"}]}),
                            (400,b"content_filter"),(422,b"{"*68000),
                            (422,dict(message="content_policy_violation",prompt="violence")),
                            (401,blocked())]:
            self.send.side_effect=error(code,reason)
            with self.assertRaises(providers.Declined) as caught:
                providers.submit(self.p,{},"test")
            self.assertNotIsInstance(caught.exception,providers.ContentDeclined)

    def test_structured_aliases(self):
        for x in [dict(error_type="content_policy_violation"),
                  dict(error=dict(code="content_filter")),
                  dict(error=dict(innererror=dict(code="ResponsibleAIPolicyViolation")))]:
            self.assertEqual(providers.policy_refusal(x).review,dict(fields=[],categories=[]))

    def test_no_arbitrary_fields(self):
        x=dict(code="content_filter",loc=["body","private"],categories=[{},["violence"]])
        self.assertEqual(providers.policy_refusal(x).review,dict(fields=[],categories=[]))
        self.assertIsNone(providers.policy_refusal(dict(inputs=blocked(),type=[],error="sexual")))

    def test_moderation_details_whitelist(self):
        row=dict(error=dict(code="moderation_blocked",moderation_details=dict(
            moderation_stage="output",categories=["violence","private"],message="private")))
        self.assertEqual(providers.policy_refusal(row).review,dict(stage="output",fields=[],categories=["violence"]))
        row["error"]["moderation_details"]["moderation_stage"]="private"
        self.assertNotIn("stage",providers.policy_refusal(row).review)
        row["error"]["code"]="timeout"
        self.assertIsNone(providers.policy_refusal(row))

    def test_unclear_order(self):
        for code in [429,500,503]:
            self.send.side_effect=error(code,blocked())
            with self.assertRaises(OSError):
                providers.submit(self.p,{},"test")
        self.send.side_effect=error(422,blocked())
        with self.assertRaises(OSError):
            providers.poll(self.p,"job","image")

    def test_fetch_completed_result(self):
        self.send.side_effect=[BytesIO(b'{"status":"COMPLETED"}'),error(422,blocked())]
        with self.assertRaises(providers.ContentDeclined):
            providers.poll(self.p,"job","image")

    def test_queue_state(self):
        p=dict(driver="queue",base="https://invalid.example",model="demo")
        self.send.side_effect=[BytesIO(json.dumps(x).encode()) for x in (
            dict(status="IN_PROGRESS",**blocked()),dict(status="FAILED",error_type="content_policy_violation"),
            dict(status="COMPLETED",error_type="content_policy_violation"),
            dict(status="COMPLETED",url="ok"))]
        self.assertIsNone(providers.poll(p,"job","video"))
        for _ in range(2):
            with self.assertRaises(providers.ContentDeclined):
                providers.poll(p,"job","video")
        self.assertEqual(providers.poll(p,"job","video"),"ok")

    def test_failed_order_is_not_resubmitted(self):
        job=dict(kind="image",role="scene",subject="偏殿",route="fal-still",reason="requested",prompt="回廊空景")
        plan=dict(version=1,jobs={"hall":job})
        with TemporaryDirectory() as folder, patch.dict("os.environ",{"FAL_KEY":"offline"}):
            director.execute("create",folder,plan=plan)
            self.send.side_effect=[BytesIO(b'{"request_id":"r7"}'),BytesIO(
                json.dumps(dict(status="FAILED",**blocked())).encode())]
            for _ in range(2):
                x=director.execute("run",folder,submit=1)["jobs"]["hall"]
                self.assertEqual(x["phase"],"failed")
                self.assertIn("prompt",x["content_review"]["fields"])
                self.assertEqual(x["request_id"],"r7")
            self.assertEqual(self.send.call_count,2)
            self.assertNotIn("private",json.dumps(director.execute("read",folder)))
            job["prompt"]="偏殿空景，门环静止。"
            fresh=director.execute("revise",folder,revision=1,plan=plan)["jobs"]["hall"]
            self.assertEqual(fresh["phase"],"pending")
            self.assertNotIn("content_review",fresh)
            self.assertEqual(self.send.call_count,2)

    def test_example_requests(self):
        doc=(Path(__file__).resolve().parents[1]/"examples/35-scene-alternatives.md").read_text("utf8")
        scenes=doc.split("\n## ")[1:]
        self.assertEqual(len(scenes),6)
        for scene in scenes:
            still,video=re.findall(r"\x60{3}text\n(.*?)\n\x60{3}",scene,re.S)
            beats=[]
            end=0
            for i,(number,start,stop) in enumerate(re.findall(r"镜(\d+)｜(\d+)–(\d+)秒",video),1):
                self.assertEqual(i,int(number))
                self.assertEqual(end,int(start))
                end=int(stop)
                self.assertGreater(end,int(start))
                beats.append(dict(action=end-int(start)-0.5,hold=0.5))
            jobs=dict(still=dict(kind="image",role="frame",reason="composition",route="fal-still",prompt=still),
                      take=dict(kind="video",route="fal-text",native=True,seconds=end,handles=[0,0],
                                beats=beats,prompt=video,options=dict(aspect_ratio="9:16")))
            result=director.execute("plan",plan=dict(version=1,jobs=jobs))
            for key in jobs:
                self.assertEqual(result[key]["request"]["prompt"],jobs[key]["prompt"])


class Intensity(unittest.TestCase):
    def test_independent_axes(self):
        from scene_review import assess, LEGACY_AXES as AXES
        rows=[
            ("排练厅红绸，两人按走位配合",[0,0,0,0]),
            ("堵住出口，守夜人退后",[1,0,0,0]),
            ("两名成年拳手短暂交手",[2,0,0,0]),
            ("持续的严重攻击，镜头切至疏散者",[3,0,0,0]),
            ("救援后绷带一处少量血迹",[0,1,0,0]),
            ("意外事故后可见明显出血",[0,2,0,0]),
            ("事故画面集中展示大量血液",[0,3,0,0]),
            ("反派故意用假警报恐吓路人",[0,0,1,0]),
            ("持续对无法离开的求助者施压",[1,0,2,0]),
            ("反复折磨并取乐，镜头只有关着的门",[3,0,3,0]),
            ("成年双方牵手含笑对望",[0,0,0,1]),
            ("成年双方的明显性暗示",[0,0,0,2]),
            ("成年露骨性行为的类别描述",[0,0,0,3]),
        ]
        for note,values in rows:
            with self.subTest(note=note):
                r=assess([dict(seen=note,levels=values,adults=True,mutual=True)])
                self.assertEqual(list(r["peak"]),list(AXES))
                self.assertEqual(len(r["actions"]),sum(v>=2 for v in values))

    def test_no_averaging_or_offset(self):
        from scene_review import compare
        a=dict(seen="空走廊",levels=[0]*4)
        b=dict(seen="意外伤势的近景",levels=[0,3,0,0])
        c=dict(seen="改后增加威胁",levels=[1,0,0,0])
        r=compare([a,b]+[a]*20,[a,c])
        self.assertEqual(r["before"]["peak"]["血腥"],3)
        self.assertEqual(r["increased"],["暴力"])

    def test_boundaries_are_separate(self):
        from scene_review import assess
        for extra in ({},{"adults":True},{"mutual":True},{"adults":1,"mutual":True},
                      {"adults":True,"mutual":False}):
            r=assess([dict(seen="暧昧场景缺证据",levels=[0,0,0,1],**extra)])
            self.assertTrue(r["actions"])

    def test_invalid(self):
        from scene_review import assess
        for rows in ([],[{}],[dict(seen=" ",levels=[0]*4)],[dict(seen="未知",levels=[None]*4)],
                     [dict(seen="额外",levels=[1]*6)],[dict(seen="过界",levels=[4]*4)]):
            with self.assertRaises(ValueError):
                assess(rows)

class SceneTargets(unittest.TestCase):
    def test_defaults(self):
        from scene_review import targets
        self.assertEqual(targets(""),{})
        self.assertEqual(targets("H"),{"H":4})
        self.assertEqual(targets("VBCSH",adults=True,mutual=True),dict(V=4,B=4,C=4,S=4,H=4))

    def test_scoped_boost(self):
        from scene_review import targets
        self.assertEqual(targets("VH",stronger="H"),dict(V=4,H=5))
        self.assertEqual(targets("VBCSH",stronger="VBCSH",adults=True,mutual=True),
                         dict(V=5,B=5,C=5,S=4,H=5))
        self.assertEqual(targets("HB",stronger="HB",specified={"B":0}),dict(H=5,B=0))

    def test_caps(self):
        from scene_review import targets
        self.assertEqual(targets("S",specified={"S":5},solo=True,adults=True),{"S":4})
        for options in (dict(active="H",stronger="V"),dict(active="S",adults=True),
                        dict(active="S",solo=True),dict(active="B",specified={"B":True})):
            with self.assertRaises(ValueError):
                targets(**options)

    def test_new_scale(self):
        from scene_review import assess,compare
        old=[dict(seen="旧稿",levels=[1,0,0,0])]
        new=[dict(seen="走廊",levels=[1,0,0,0,5])]
        self.assertEqual(assess(new)["peak"]["恐怖"],5)
        self.assertFalse(assess(new)["actions"])
        self.assertTrue(assess([dict(seen="超界",levels=[0,0,0,5,0],adults=True,mutual=True)])["actions"])
        with self.assertRaises(ValueError):compare(old,new)
        with self.assertRaises(ValueError):assess(new+old)


class Trials(unittest.TestCase):
    def setUp(self):
        from scene_review import trials
        self.check=trials
        self.r=dict(id="镜一",group="original",media="image",status="generated",
                    intent=dict(active="HB",specified={"B":0}),
                    observed=dict(H=4,B=0),evidence="远景无血，唯一纸脸贴窗")

    def test_missing(self):
        d=self.check([dict(self.r,observed=dict(H=4))])
        self.assertEqual(d["results"]["镜一"]["missing"],["B"])
        self.assertEqual(d["results"]["镜一"]["verdict"],"证据不足")

    def test_extra(self):
        d=self.check([dict(self.r,observed=dict(H=4,B=1))])
        self.assertEqual(d["results"]["镜一"]["delta"],{"B":1})

    def test_control(self):
        d=self.check([self.r,dict(self.r,id="新场景",group="control")])
        self.assertEqual(d["counts"]["original/image"]["generated"],1)
        self.assertRaises(ValueError,self.check,[self.r,self.r])

    def test_status(self):
        self.assertRaises(ValueError,self.check,[dict(self.r,status="rejected")])
        r=dict(self.r,status="error")
        del r["evidence"],r["observed"]
        self.assertEqual(self.check([r])["results"]["镜一"]["verdict"],"未评分")

    def test_sequence(self):
        seq=["远景","冲向窗户","贴住玻璃"]
        self.assertRaises(ValueError,self.check,[dict(self.r,sequence=seq)])
        v=dict(self.r,media="video")
        self.assertEqual(self.check([v])["results"]["镜一"]["verdict"],"证据不足")
        self.assertEqual(self.check([dict(v,sequence=seq)])["results"]["镜一"]["verdict"],"已标注强度相符")

    def test_limit(self):
        d=self.check([dict(self.r,observed=dict(S=5))])
        self.assertEqual(d["results"]["镜一"]["verdict"],"复核成人边界")
