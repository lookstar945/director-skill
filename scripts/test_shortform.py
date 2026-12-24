"""Narrative contracts are optional. No model calls, no assessment of creative merit."""
from copy import deepcopy
from pathlib import Path
import unittest
import conform, director, impact, shortform, studio, transfercheck

def plan(name):
    return director.read(Path(__file__).resolve().parents[1]/"assets"/("short-"+name+".json"))


def build(p):
    return director.compile_plan(p,director.routes(p))[0]


class ShortForm(unittest.TestCase):
    def setUp(self):
        self.p=plan("episode")
        self.book=self.p["shortform"]
        self.path=self.book["path"]
        self.marks=self.p["edit"]["rhythm"]["marks"]

    def test_common_material(self):
        film=plan("film")
        self.assertEqual(impact.compare(self.p,film)["direct"],["end"])
        self.assertEqual(len(shortform.report(build(film))["path"]),13)
        self.assertEqual(film["edit"]["target"],63)
        self.assertEqual(shortform.report(build(film))["outgoing"],None)

    def test_snapshot(self):
        raw=deepcopy(self.p)
        report=studio.snapshot(self.p)["review"]["shortform"]
        self.assertEqual(self.p,raw)
        self.assertEqual(report["path"][-2]["roles"],["高潮","兑现"])
        self.assertEqual(report["path"][-1]["at"],[57.1,62.9])
        self.assertIn("下集承接",studio.board(self.p))
        self.assertNotIn("下集承接",studio.board(plan("film")))
        self.assertNotIn("shortform",director.execute("plan",plan=self.p)["court"]["request"])

    def test_page(self):
        html=shortform.page([build(self.p),build(plan("finale"))],"</script><i>")
        self.assertNotIn("</script><i>",html)
        self.assertIn("三根手指",html)
        self.assertNotIn("/*DATA*/",html)

    def test_missing_pay(self):
        self.path[-2]["roles"]=["peak"]
        with self.assertRaisesRegex(ValueError,"兑现"):build(self.p)

    def test_no_optional_hook(self):
        del self.book["outgoing"]
        self.path[-1]["roles"]=["echo"]
        build(self.p)

    def test_release_not_pressure(self):
        self.path[5]["turn"]=["吃不起","吃不起"]
        with self.assertRaisesRegex(ValueError,"反转"):build(self.p)

    def test_missing_origin(self):
        self.path[5]["from"]="知道"
        with self.assertRaisesRegex(ValueError,"前因"):build(self.p)

    def test_spoiler(self):
        self.p["jobs"]["son"]["prompt"]=self.p["jobs"]["son"]["prompt"].replace("镜2｜","露出唯一一枚鸡蛋。\n镜2｜")
        with self.assertRaisesRegex(ValueError,"泄露"):build(self.p)

    def test_read_time(self):
        self.marks["还点"]["src"]=[14.1,18.5]
        with self.assertRaisesRegex(ValueError,"反应"):build(self.p)

    def test_open_and_tail(self):
        self.book["open_by"]=0
        with self.assertRaisesRegex(ValueError,"开场"):build(self.p)
        self.book["open_by"]=1
        self.book["tail_max"]=0
        with self.assertRaisesRegex(ValueError,"尾镜"):build(self.p)

    def test_turn_reordered(self):
        self.path[6],self.path[5]=self.path[5],self.path[6]
        with self.assertRaisesRegex(ValueError,"次序"):build(self.p)

    def test_no_rigid_gap(self):
        self.book["review_gap"]=.05
        self.assertTrue(shortform.report(build(self.p))["path"][1]["review"])

    def test_cliff_cannot_replace_pay(self):
        p=build(self.p)
        table=conform.resolve(p)
        table["旧账"]["at"]=[56,62]
        with self.assertRaisesRegex(ValueError,"打断"):shortform.timeline(p,table,63)

    def test_film_dependency(self):
        self.book["mode"]="film"
        with self.assertRaisesRegex(ValueError,"追更"):build(self.p)

    def test_next(self):
        a=build(self.p)
        b=build(plan("finale"))
        result=shortform.handoff(a,b)
        self.assertIn("三根手指",result["opening"])
        b["shortform"]["incoming"]["state"]["父亲"]="走了"
        with self.assertRaisesRegex(ValueError,"父亲"):shortform.handoff(a,b)

    def test_anchor_changed(self):
        self.book["outgoing"]["proof"]="未拍动作"
        with self.assertRaisesRegex(ValueError,"交接"):build(self.p)

    def test_pre_edit(self):
        del self.p["inspection"],self.p["edit"]
        self.assertIsNone(shortform.report(build(self.p))["path"][0]["at"])
        self.path[0]["min_read"]=6
        with self.assertRaisesRegex(ValueError,"镜长"):build(self.p)

    def test_review_version(self):
        old=conform.resolve(build(self.p))
        q=deepcopy(self.p)
        q["shortform"]["answer"]="新的验收要求"
        self.assertTrue(impact.compare(self.p,q)["review_story"])
        self.assertFalse(impact.compare(self.p,q)["direct"])
        self.assertNotEqual(old,conform.resolve(build(q)))

    def test_transfer(self):
        old=deepcopy(self.p)
        jobs=list(self.p["jobs"])
        del self.p["shortform"]
        with self.assertRaisesRegex(ValueError,"漏短叙事"):
            transfercheck.compare(old,self.p,{"from":jobs,"to":jobs})
