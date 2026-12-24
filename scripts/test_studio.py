"""Cross-stage regression cases. Local synthetic inputs, no orders."""
import unittest
import tempfile
from copy import deepcopy
from pathlib import Path
import director, impact, inspection, series, studio, master, breakdown_tool
from novel_index import build_index
import json

def sample(name):
    return impact.load(Path(__file__).resolve().parents[1]/"assets"/(name+".json"))

class StudioTests(unittest.TestCase):
    def setUp(self):
        self.d=sample("storylink")
        self.m=self.d["shotmap"]=sample("shotmap")
        self.s=self.m["shots"]
        self.i=self.d["inspection"]=dict(require_uses=True,issues=[],uses={})
        self.issue=dict(id="R1",level="blocker",stage="finish",evidence="尾音被切",fix="延后",cause="剪点")
    def compile(self):
        return director.execute("plan",plan=self.d)
    def test_same_request(self):
        baseline=director.execute("plan",plan=sample("storylink"))
        self.assertEqual(baseline,self.compile())
    def test_chapters(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/"novel.txt"
            p.write_text("第一章 落雨\n天黑。\n第二章 重逢\n天亮。",encoding="utf-8")
            idx=build_index(p)
            self.assertEqual(len(idx["chapters"]),2)
    def test_plant(self):
        r=series.review(sample("episodes"),3)
        self.assertEqual(r["unassigned"],[3])
        self.assertFalse(r["ready"])
    def test_overdue(self):
        d=sample("episodes")
        d["episodes"][1]["pay"]=[]
        self.assertEqual(series.review(d,2)["overdue"],["光脚"])
    def test_episode_jump(self):
        d=sample("episodes")
        d["episodes"][1]["before"]["鞋"]="脚上"
        with self.assertRaises(ValueError):series.review(d,2)
    def test_cuts(self):
        self.assertEqual(list(breakdown_tool.shot_lengths(6,[1,3])),[1,2,3])
    def test_lock(self):
        self.m["locks"]["道具"]["phrase"]="银碗"
        with self.assertRaisesRegex(ValueError,"连戏锁"):self.compile()
    def test_change(self):
        self.s[2]["before"]={"包":"地面"}
        with self.assertRaisesRegex(ValueError,"状态声明冲突"):self.compile()
    def test_no_child(self):
        self.s[2]["visible"].append("父亲")
        with self.assertRaisesRegex(ValueError,"禁入"):self.compile()
    def test_moved_scene(self):
        self.s[1]["scene"]="屋外"
        with self.assertRaisesRegex(ValueError,"跨场"):self.compile()
    def test_missing_row(self):
        self.s.pop()
        with self.assertRaisesRegex(ValueError,"未分配"):self.compile()
    def test_duration(self):
        self.s[1]["seconds"]=3
        with self.assertRaisesRegex(ValueError,"排时"):self.compile()
    def test_coverage(self):
        self.m["source"].pop()
        with self.assertRaisesRegex(ValueError,"尾部"):self.compile()
    def test_reversed(self):
        self.s[0]["start"]="尾字"
        self.s[0]["end"]="在画左"
        with self.assertRaisesRegex(ValueError,"起止"):self.compile()
    def test_scope(self):
        p=sample("production")
        a=deepcopy(p)
        a["jobs"]["now"]["file"]="inputs/replacement.png"
        before=dict(plan=p,records={"memory":{"phase":"queued"},"young":{"phase":"approved"}})
        result=impact.compare(before,a)
        self.assertEqual(result["unchanged"],["thought","watch"])
        self.assertEqual(result["in_flight"],["memory"])
        self.assertEqual(result["approved_at_risk"],["young"])
    def test_editorial_only(self):
        p=deepcopy(self.d)
        p["brief"]+="。"
        r=impact.compare(self.d,p)
        self.assertFalse(r["direct"])
        self.assertTrue(r["review_story"])
    def test_subtitle(self):
        self.assertIn("00:00:01,500",master.captions([dict(at=[0,1.5],text="冰箱")],"冰箱归我",2))
    def test_wrong_word(self):
        with self.assertRaises(ValueError):master.captions([dict(at=[0,1],text="加班")],"加钱",2)
    def test_outside(self):
        with self.assertRaises(ValueError):master.captions([dict(at=[0,3],text="加钱")],"加钱",2)
    def test_finish_block(self):
        self.i.update(require_uses=False,issues=[self.issue])
        inspection.gate(self.d,"shoot")
        with self.assertRaisesRegex(ValueError,"R1"):inspection.gate(self.d,"finish")
        self.issue.update(closed="尾音清楚",version="V2")
        inspection.gate(self.d,"finish")
    def test_real_claim_gate(self):
        self.issue["stage"]="shoot"
        self.i["issues"].append(self.issue)
        with tempfile.TemporaryDirectory() as td:
            director.execute("create",td,plan=self.d)
            with self.assertRaisesRegex(ValueError,"R1"):director.execute("claim",td,key="table")
            self.assertEqual(director.execute("read",td)["records"]["table"]["phase"],"pending")
    def test_keep(self):
        self.i["uses"]={"S1":dict(clip="A",src=[1,4],reason="原句完整"),
                        "S2":dict(clip="A",src=[5,8],reason="停住"),
                        "S3":dict(clip="B",src=[1,5],reason="推碗")}
        inspection.gate(self.d,"finish")
        self.i["uses"]["S2"]["src"]=[5,9]
        with self.assertRaisesRegex(ValueError,"不在"):self.compile()
    def test_dashboard(self):
        self.d["brief"]+="<img src=x>"
        page=studio.board(self.d)
        self.assertNotIn("<img src=x>",page)
        self.assertIn("S3",page)
        self.assertEqual(len(studio.snapshot(self.d)["review"]["unaccounted"]),3)
