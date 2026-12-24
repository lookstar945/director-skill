"""Run documentation cases and failure paths without generating shots."""
from pathlib import Path
import re
import unittest
import json
from workshop import identity, reveal, allocate, coverage


class Workshop(unittest.TestCase):
    def setUp(self):
        manual=Path(__file__).resolve().parents[1]/"references/workshop.md"
        self.i,self.r,self.a,self.c=map(json.loads,re.findall(r"\x60{3}json\n(.+?)\n\x60{3}",manual.read_text(encoding="utf-8-sig"),re.S))

    def test_documented(self):
        self.assertTrue(identity(self.i))
        self.assertFalse(reveal(self.r))
        self.assertEqual(allocate(self.a)["total"],"3.20")
        self.assertEqual(coverage(self.c)[0]["used"],[["2","3.5"]])

    def test_unseen(self):
        self.i["views"][0]["seen"]={}
        self.assertIn("待核",identity(self.i)[0])

    def test_eye_line(self):
        self.i["views"][0]["seen"]["肩饰"]="左"
        self.assertFalse(identity(self.i))

    def test_early(self):
        self.r["cues"].append(dict(who="观众",fact="真相",at=1))
        self.assertTrue(reveal(self.r))

    def test_private(self):
        self.r["cues"][0]["who"]="反派"
        self.assertTrue(reveal(self.r))

    def test_truncated(self):
        self.r["checks"][0]["response"]=[6,6.5]
        self.assertTrue(reveal(self.r))

    def test_shared_wallet(self):
        self.a["shots"].append(dict(self.a["shots"][0],id="02"))
        self.a["routes"]*=2
        with self.assertRaises(ValueError):
            allocate(self.a)

    def test_duration(self):
        self.a["shots"][0]["seconds"]=11
        with self.assertRaises(ValueError):
            allocate(self.a)

    def test_cap_intersection(self):
        self.a["routes"][0].update(max_seconds=6,durations=[4,8])
        self.a["shots"][0]["seconds"]=6
        with self.assertRaises(ValueError):
            allocate(self.a)

    def test_integer_billing(self):
        r=self.a["routes"][0]
        r.pop("durations")
        r.update(min_seconds=2,max_seconds=9,per_job=0,per_second="0.20")
        self.a["shots"][0]["seconds"]=4.5
        self.assertEqual(float(allocate(self.a)["total"]),0.9)
        r["integer"]=True
        self.assertEqual(float(allocate(self.a)["total"]),1)

    def test_decimal_strings(self):
        self.a["routes"][0].update(durations=["8.50","9.75"])
        self.assertEqual(allocate(self.a)["jobs"][0]["seconds"],"8.50")

    def test_price(self):
        self.a["routes"][0].update(per_job=0,per_second="0.23")
        self.assertEqual(allocate(self.a)["total"],"2.30")

    def test_future_requirement(self):
        self.a["wallets"]["B"]=dict(balance=4,reserve=0,held=0)
        self.a["routes"].append(dict(self.a["routes"][0],name="B",wallet="B",per_job=4))
        self.a["routes"][0]["verified"]=["首帧","对白"]
        self.a["shots"].append(dict(id="02",seconds=4,needs=["对白"]))
        self.assertEqual([x["wallet"] for x in allocate(self.a)["jobs"]],["B","A"])

    def test_boundary(self):
        self.c["protect"][0]["at"]=[5,6]
        self.assertEqual(coverage(self.c)[0]["status"],"缺失")

    def test_trim(self):
        self.c["protect"][0]["at"]=[4,6]
        self.assertEqual(coverage(self.c)[0]["status"],"局部截断")

    def test_speed(self):
        self.c["clips"][0]["at"]=[1,5,0,2]
        with self.assertRaises(ValueError):
            coverage(self.c)

    def test_repeat(self):
        self.c["clips"].append(dict(source="B",at=[1,5,4,8]))
        self.assertEqual(coverage(self.c)[0]["status"],"多次或跨切")
