"""Scope and reuse across the existing seven handoffs, offline only."""
from copy import deepcopy
from pathlib import Path
import unittest
from unittest.mock import patch

import combat, critique, dimensions, director, impact, inspection, perspective, studio, transform


def sample(name):
    return impact.load(Path(__file__).resolve().parents[1]/"assets"/(name+".json"))


def issue(level,stage="finish"):
    return dict(id=level,level=level,stage=stage,evidence="门的位置变了",cause="待查",fix="复核原帧")


class Workflow(unittest.TestCase):
    def test_simple_no_specialists(self):
        plan=dict(version=1,jobs={"take":dict(kind="video",file="take.mp4")})
        with patch("combat.audit",side_effect=AssertionError),patch("perspective.audit",side_effect=AssertionError):
            self.assertEqual(studio.snapshot(plan)["workflow"],dict(path="已有素材复核",focus=[]))
            html=studio.board(plan)
            for section in ("story","shots","edit"):
                self.assertNotIn('id="'+section+'"',html)
                self.assertNotIn('href="#'+section+'"',html)
        self.assertIn('id="jobs"',html)

    def test_one_compile_per_board(self):
        plan=sample("atmosphere")
        with patch.object(impact,"compile_plan",wraps=impact.compile_plan) as compile_it,patch.object(
                perspective,"audit",wraps=perspective.audit) as check:
            self.assertIn("光影与听点",studio.board(plan))
            compile_it.assert_called_once()
            check.assert_called_once()
            plan["previs"][0]["beats"][-1]["air"]["风向"]="画右"
            self.assertRaisesRegex(ValueError,"风向",studio.board,plan)

    def test_one_review_per_board(self):
        with patch.object(inspection,"audit",wraps=inspection.audit) as check,patch.object(
                dimensions,"calculate",wraps=dimensions.calculate) as sizes:
            studio.board(sample("dimensions"))
            check.assert_called_once()
            sizes.assert_called_once()

    def test_advisory_no_extra_gate(self):
        plan=sample("treatment")
        before=director.execute("plan",plan=plan)
        plan["inspection"]=dict(issues=[issue(k) for k in ("major","minor","note")])
        for stage in ("shoot","finish"):
            inspection.gate(plan,stage)
        self.assertEqual(before,director.execute("plan",plan=plan))
        self.assertEqual(set(studio.snapshot(plan)["review"]["disposition"]),{"major","minor","note"})

    def test_actual_blocker(self):
        plan=sample("treatment")
        plan["_inspection"]=dict(open=[],unaccounted=[])
        plan["inspection"]=dict(issues=[issue("blocker")])
        data=impact.compiled(plan,include_data=True)[0]
        self.assertEqual(studio.snapshot(plan)["review"]["disposition"],{"finish":["blocker"]})
        inspection.gate(data,"shoot",report=data["_inspection"])
        self.assertRaisesRegex(ValueError,"blocker",inspection.gate,data,"finish",report=data["_inspection"])
        plan["inspection"]["issues"][0]["stage"]="shoot"
        for stage in ("shoot","finish"):
            self.assertRaisesRegex(ValueError,"blocker",inspection.gate,plan,stage)

    def test_uses_are_optional_until_requested(self):
        p=sample("atmosphere")
        p["inspection"]={}
        inspection.gate(p,"finish")
        p["inspection"]["require_uses"]=True
        self.assertIn("missing_uses",studio.snapshot(p)["review"]["disposition"])
        self.assertRaisesRegex(ValueError,"取舍",inspection.gate,p,"finish")

    def test_deliberate_has_evidence(self):
        doc=critique.blank(["留白"],"test")
        row=doc["items"][0]
        row.update(decision="deliberate",at=[1,3],observation="她欲言又止",effect="观众先认出孩子")
        self.assertRaises(ValueError,critique.assess,doc,["留白"],"test",4)
        row["reason"]="缩短会把认亲提前到母亲反应之前"
        self.assertEqual(critique.assess(doc,["留白"],"test",4),[])
        self.assertRaises(ValueError,critique.assess,doc,["留白"],"other",4)

    def test_genres(self):
        cases={"short-film":"短叙事","short-episode":"短叙事","short-finale":"短叙事",
               "ensemble":"群戏","entity-handoff":"人物与道具","flow":"还原与交接",
               "colossus":"尺度","vfx":"视效","treatment":"风格","atmosphere":"光影与听点"}
        for name,label in cases.items():
            with self.subTest(name=name):
                p=sample(name)
                before=deepcopy(p)
                snap=studio.snapshot(p)
                self.assertIn(label,snap["workflow"]["focus"])
                self.assertEqual(len(snap["jobs"]),len(p["jobs"]))
                self.assertEqual(before,p)

    def test_specialists_only_where_requested(self):
        for key in transform.library():
            self.assertIn("变形",studio.snapshot(transform.example(key))["workflow"]["focus"])
        for key in combat.library():
            self.assertIn("攻防",studio.snapshot(combat.example(key))["workflow"]["focus"])
