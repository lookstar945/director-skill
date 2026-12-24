"""Local rehearsal and edit locator regression cases. No model calls."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import cutpoints
import rehearse

ROOT = Path(__file__).resolve().parents[1]


def example(name="storylink"):
    return json.loads((ROOT/"assets"/(name+".json")).read_text(encoding="utf-8-sig"))


class Rehearsal(unittest.TestCase):
    def test_existing_plan(self):
        rows, total = rehearse.from_plan(example(),ROOT)
        self.assertEqual(total,13)
        self.assertEqual([(r["start"],r["end"]) for r in rows],[(0,4),(4,8),(8,13)])
        self.assertIn("你爸加班",rows[0]["cue"])
        self.assertIn("+0.50", rows[-1]["note"])

    def test_observed(self):
        plan = example()
        plan["edit"]["observed_spans"]={"table":[[.5,4.25],[4.25,8.5]]}
        rows,_=rehearse.boards(dict(plan=plan),ROOT,ROOT)
        self.assertEqual(rows[1]["start"],3.75)
        self.assertIn("实测",rows[1]["note"])

    def test_job_order_is_not_edit(self):
        plan = example("production")
        del plan["edit"]
        with self.assertRaisesRegex(ValueError,"剪辑顺序"):
            rehearse.from_plan(plan,ROOT)

    def test_two_boards_and_html_escaping(self):
        with TemporaryDirectory() as base:
            path=Path(base)/"board.json"
            (Path(base)/"图 #1.png").touch()
            path.write_text(json.dumps(dict(boards=[
                dict(image="图 #1.png",seconds=2,note="</script><script>alert(1)"),
                dict(seconds=.35,cue="铃响")])),encoding="utf8")
            page=rehearse.render([path,path],Path(base))
            self.assertNotIn("</script><script>",page)
            self.assertEqual(page.count("%20%231.png"),2)
            self.assertEqual(page.count('"total": 2.35'),2)

    def test_bad_board(self):
        for item in [dict(seconds=0,cue="x"),dict(seconds=float("nan"),cue="x"),
                     dict(seconds=True,cue="x"),dict(seconds=1),
                     dict(seconds=1,image="https://example.org/1.jpg")]:
            with self.assertRaises(ValueError):
                rehearse.boards(dict(boards=[item]),ROOT,ROOT)

    def test_other_plans(self):
        for name in ("vfx","production"):
            rows,total=rehearse.from_plan(example(name),ROOT)
            self.assertTrue(rows and total>0)


class Cuts(unittest.TestCase):
    def test_varying_pts(self):
        values=[(2,200),(2.06,1),(2.11,16),(2.15,.5),(2.205,1)]
        peaks=cutpoints.locate(values)
        self.assertEqual([x["time"] for x in peaks],[2.11])
        self.assertFalse(peaks[0]["paired"])

    def test_pair_kept_for_review(self):
        values=[(i/24, 50 if i in [7,8] else 1) for i in range(16)]
        hits=cutpoints.locate(values)
        self.assertEqual([x["paired"] for x in hits],[True,True])

    def test_continuous_motion(self):
        self.assertFalse(cutpoints.locate([(i/25,18+i%3) for i in range(50)]))

    def test_empty_sheet(self):
        with TemporaryDirectory() as base:
            cutpoints.strips([(0,1)],[],None,"",Path(base),3)
            self.assertIn("共 0",(Path(base)/"index.html").read_text(encoding="utf8"))

