"""Offline checks for the unreferenced text-to-video examples."""
import json
from pathlib import Path
from types import SimpleNamespace
import unittest

import director
import promptcheck


class KineticExamples(unittest.TestCase):
    def setUp(self):
        file = Path(__file__).resolve().parents[1] / "assets" / "kinetic.json"
        self.examples = json.loads(file.read_text("utf8"))

    def test_submission(self):
        self.assertEqual(len(self.examples), 4)
        for case in self.examples:
            p = case["plan"]
            with self.subTest(title=case["title"]):
                take = director.execute("plan", plan=p)["take"]
                self.assertFalse(take["needs"] or take["refs"])
                r = take["request"]
                self.assertEqual(r["mode"], "text")
                self.assertEqual(r["prompt"], p["jobs"]["take"]["prompt"])
                self.assertNotIn(case["watch"], r["prompt"])
                self.assertNotIn(case["fallback"], r["prompt"])
                opts = SimpleNamespace(images=0, audio=0, video=0, chars=None,
                                       seconds=r["seconds"], separate=[])
                self.assertEqual(promptcheck.inspect(r["prompt"], opts, r["seconds"]), [])

    def test_timing(self):
        for case in self.examples:
            p = case["plan"]
            take = director.execute("plan", plan=p)["take"]
            spans = promptcheck.RANGE.findall(take["request"]["prompt"])
            self.assertEqual(len(spans), len(take["spans"]))
            for (left, right), (start, end) in zip(spans, take["spans"]):
                self.assertAlmostEqual(float(left), start)
                self.assertAlmostEqual(float(right), end)

    def test_motion_cut(self):
        p = self.examples[1]["plan"]
        p["jobs"]["take"]["beats"][1].pop("continuous")
        self.assertRaises(ValueError, director.execute, "plan", plan=p)

    def test_no_unbound_input(self):
        p = self.examples[0]["plan"]
        p["jobs"]["take"]["prompt"] += "按@图片1走位。"
        self.assertRaises(ValueError, director.execute, "plan", plan=p)
