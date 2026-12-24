from copy import deepcopy
import json
from pathlib import Path
import unittest

import castpass
import director


ROOT=Path(__file__).resolve().parents[1]


class CastCheck(unittest.TestCase):
    def setUp(self):
        self.spec=json.loads((ROOT/"assets/castpass.json").read_text(encoding="utf8"))
        self.src=castpass.board((ROOT/"examples/30-cast.md").read_text(encoding="utf8"))
        self.take=self.spec["takes"][0]
        self.turns=self.take["turns"]

    def notes(self):
        return castpass.review(self.spec,self.src)

    def test_source(self):
        self.assertEqual(self.notes(),[])
        self.src["S01"]=self.src["S01"].replace("阿禾答：","阿渔答：")
        self.assertTrue(any("说话提示" in n for n in self.notes()))

    def test_swap_identical_lines(self):
        self.turns[1]["by"],self.turns[2]["by"]="阿渔","阿禾"
        notes=self.notes()
        self.assertEqual(2,sum("原定" in n for n in notes))
        self.assertEqual(2,sum("口型错配" in n for n in notes))

    def test_timing_swap(self):
        self.turns[1]["at"],self.turns[2]["at"]=self.turns[2]["at"],self.turns[1]["at"]
        del self.turns[1]["response"]
        self.assertTrue(any("次序" in n for n in self.notes()))

    def test_role(self):
        del self.turns[0]["business"]["阿渔"]
        self.assertTrue(any("未交代阿渔" in n for n in self.notes()))

    def test_response(self):
        r=self.turns[1]["response"]
        r["at"]=2.26
        self.assertTrue(any("早于" in n for n in self.notes()))
        del r["overhear"]
        self.assertTrue(any("旁听" in n for n in self.notes()))

    def test_lcut(self):
        self.turns[0]["mouth"]=[[.55,1,"师傅"],[1,1.8,"画外"]]
        self.assertEqual(self.notes(),[])
        self.turns[0]["mouth"][1][-1]="阿禾"
        self.assertTrue(any("错配" in n for n in self.notes()))
        self.turns[0]["mouth"][1][0]=1.5
        with self.assertRaises(ValueError):
            self.notes()

    def test_hidden(self):
        self.turns[1]["mouth"]="遮挡"
        self.assertFalse(self.notes())
        self.turns[1]["mouth"]="待核"
        self.assertTrue(self.notes())
        self.turns[1]["mouth"]="无口型"
        self.assertTrue(self.notes())

    def test_internal(self):
        self.spec["lines"][0]["kind"]="心声"
        self.assertTrue(any("错配" in n for n in self.notes()))

    def test_inner_voice_cannot_trigger_bystander(self):
        self.spec["lines"][1]["kind"]="心声"
        self.turns[1]["mouth"]="无口型"
        self.assertTrue(any("可听条件" in n for n in self.notes()))

    def test_overlap(self):
        self.turns[2].update(at=[2.8,4])
        self.assertTrue(any("主听" in n for n in self.notes()))
        self.turns[2]["priority"]=2
        self.assertFalse(self.notes())
        self.turns[2]["mouth"]="阿禾"
        self.assertTrue(any("同时说" in n for n in self.notes()))

    def test_missing_delivery(self):
        self.turns.pop()
        self.assertTrue(any("缺发声" in n for n in self.notes()))
        self.turns.append(self.turns[-1])
        with self.assertRaises(ValueError):
            self.notes()

    def test_second_take(self):
        second=deepcopy(self.take)
        second["name"]="乙"
        second["turns"][0]["heard"]="还有人吗？"
        self.spec["takes"].append(second)
        self.assertTrue(any(n.startswith("乙") and "听词" in n for n in self.notes()))

    def test_inline(self):
        self.spec["title"]="</script><img>"
        html=castpass.page(self.spec,[],[])
        self.assertNotIn(self.spec["title"],html)
        self.assertNotIn("data:video",html)
        with self.assertRaises(ValueError):
            castpass.page(self.spec,[],[ROOT/"SKILL.md"])


class FullCast(unittest.TestCase):
    def setUp(self):
        self.plan=director.read(ROOT/"assets/ensemble.json")
        self.shots=self.plan["shotmap"]["shots"]
        self.stage=self.shots[0]["ensemble"]
        self.stage["full_cast"]=True

    def check(self):
        return director.execute("plan",plan=self.plan)

    def test_no_payload_changes(self):
        first=self.check()
        del self.stage["full_cast"]
        self.assertEqual(first,self.check())

    def test_actor_missing(self):
        del self.stage["business"]["船婆"]
        with self.assertRaisesRegex(ValueError,"缺画内人物表演"):
            self.check()

    def test_extra_quote(self):
        job=self.plan["jobs"]["ask"]
        job["prompt"]=job["prompt"].replace("阿澜抬眼","听到“开闸”，阿澜抬眼")
        with self.assertRaisesRegex(ValueError,"额外引号|漏句"):
            self.check()

    def test_unregistered_speech(self):
        import ensemble
        data={"jobs":{"a":{"seconds":4,"handles":[0,0],"beats":[{"line":"等一下。"}]}}}
        contact=deepcopy(self.shots[3])
        contact.update(job="a",seconds=4)
        contact["ensemble"]["full_cast"]=True
        body=self.plan["jobs"][self.shots[3]["job"]]["prompt"]
        with self.assertRaisesRegex(ValueError,"漏登记现场对白"):
            ensemble.validate(data,[contact],{contact["id"]:body})

    def test_not_a_flag_string(self):
        self.stage["full_cast"]="false"
        with self.assertRaisesRegex(ValueError,"布尔"):
            self.check()
