"""Check actual character prompt layout without calling an image model."""
from copy import deepcopy
import unittest

import director
import impact
from production_plan import CHARACTER_BOARD, digest, video_inputs


def plan():
    return dict(version=1, adapters=dict(
        draw=dict(kind="image",model="demo",driver="agent",images=1),
        cam=dict(kind="video",model="demo",driver="agent",images=1,mode="reference",durations=[5])),
        jobs=dict(portrait=dict(kind="image",role="character",subject="刀客",reason="requested",
                                route="draw",prompt="低视点，刀客迎风回身。")))


def with_video(p):
    p["jobs"]["shot"]=dict(kind="video",native=False,route="cam",seconds=5,handles=[0,0],
        beats=[dict(action=4,hold=1)],refs={"@图片1":"portrait"},cast={"刀客":"portrait"},
        prompt="【参考素材】\n@图片1 只取刀客造型。\n【逐镜演绎】\n刀客回头，望向河岸。")


def request(p):
    return director.execute("plan",plan=p)["portrait"]["request"]


class CharacterViews(unittest.TestCase):
    def test_standalone(self):
        p=plan()
        before=deepcopy(p)
        self.assertEqual(request(p)["prompt"],p["jobs"]["portrait"]["prompt"])
        self.assertEqual(before,p)

    def test_requested_four(self):
        p=plan()
        p["jobs"]["portrait"]["character_views"]="four"
        self.assertTrue(request(p)["prompt"].startswith(CHARACTER_BOARD))
        self.assertNotIn("character_views",request(p))

    def test_mixed(self):
        p=plan()
        with_video(p)
        p["jobs"]["poster"]=dict(p["jobs"]["portrait"],subject="渡客",prompt="逆光，俯拍。")
        jobs=director.execute("plan",plan=p)
        self.assertTrue(jobs["portrait"]["request"]["prompt"].startswith(CHARACTER_BOARD))
        self.assertEqual(jobs["poster"]["request"]["prompt"],"逆光，俯拍。")

    def test_explicit_single(self):
        p=plan()
        with_video(p)
        for field in (dict(character_views="single"),dict(custom_layout=True)):
            trial=deepcopy(p)
            trial["jobs"]["portrait"].update(field)
            self.assertEqual(request(trial)["prompt"],p["jobs"]["portrait"]["prompt"])

    def test_chain(self):
        jobs=dict(shot=dict(kind="video",refs={"@图片1":"frame"},wait_for=["poster"]),
                  frame=dict(kind="image",refs={"@图片1":"older"}),
                  older=dict(kind="image",parent="portrait"),portrait=dict(kind="image"),
                  poster=dict(kind="image"),movie=dict(kind="video",file="archive.mp4"))
        self.assertEqual(video_inputs(jobs),{"shot","frame","older","portrait"})

    def test_conflicts(self):
        for fields in (dict(character_views="three"),dict(character_views="four",custom_layout=True),
                       dict(character_views="four",role="scene")):
            p=plan()
            p["jobs"]["portrait"].update(fields)
            self.assertRaises(ValueError,request,p)

    def test_legacy_receipt(self):
        p=plan()
        job,profile=impact.compiled(p)[0]["portrait"]
        old=dict(job,prompt=CHARACTER_BOARD+job["prompt"])
        record=dict(phase="approved",signature=digest([old,profile,None]))
        doc=dict(plan=p,records=dict(portrait=record))
        self.assertEqual(impact.compiled(doc)[0]["portrait"][0],old)
        record["phase"]="pending"
        self.assertEqual(impact.compiled(doc)[0]["portrait"][0],job)
        record["phase"]="queued"
        p["jobs"]["portrait"]["prompt"]="改为全身"
        self.assertEqual(impact.compiled(doc)[0]["portrait"][0]["prompt"],"改为全身")
