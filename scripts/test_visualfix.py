"""Regression, visibility, branch and review-only boundaries."""
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

import visualfix as vf


def check(sequence,start=0):
    matches=dict(n="new",o="old",x="unknown",c="cut",l="lost")
    return dict(trace=[dict(match=matches[c],n=i,pts=i/12) for i,c in enumerate(sequence,start)],
                anchors=dict(old=dict(n=0),new=dict(n=1)))


def run(checks,tracking=None):
    rows=[dict(n=i,pts=i/12,light=110,detail=6,delta=2) for i in range(max(x["trace"][-1]["n"] for x in checks.values())+1)]
    return vf.triage(rows,checks,tracking or {})


class Diagnosis(TestCase):
    def test_gap(self):
        for c,reason in (("c","cut"),("l","lost"),("x","unknown")):
            issues=vf.diagnose(check("nn"+c+"oon"))
            self.assertEqual([x["reason"] for x in issues],[reason,"interrupted"])

    def test_missing_and_mistimed(self):
        for sequence,why in (("oooo","absent"),("oonnn","early"),("noo","short"),("nnon","flash")):
            self.assertEqual(vf.diagnose(check(sequence))[0]["reason"],why)

    def test_recovery_after_long_trace(self):
        result,extra=run({"裂缝":check("nnxnxnxnxnxnxnnoonn")})
        d=result["findings"]["裂缝"]
        self.assertEqual(d["count"],7)
        self.assertEqual(d["focus"]["reason"],"return")
        self.assertTrue({14,15,16,17}<=extra)
        self.assertNotIn("preview",result)

    def test_illumination_is_not_a_pass(self):
        a=list(range(108))
        self.assertTrue(vf.brightness([x+20 for x in a],a))
        self.assertFalse(vf.brightness([x+20 for x in a[::-1]],a))
        self.assertFalse(vf.brightness([70]*108,[30]*108))
        v=check("nnoo")
        for t in v["trace"][2:]:
            t["brightness_shift"]=True
        self.assertEqual(vf.diagnose(v)[0]["reason"],"light")

    def test_all_visible(self):
        self.assertEqual(run({"开关":check("nnn")})[0]["findings"],{})

    def test_earliest_problem_wins(self):
        r,ids=run({"甲":check("nnnnnnnnoonnnnn"),"乙":check("nnnnnxxxxxxxxxx")})
        self.assertTrue(all(0<v["n"]<4 and v["n"] in ids for v in r["preview"]))
        self.assertIn("hold",run({"甲":check("nnnnnnnnoonnnnn"),"乙":check("nnnnnnnnn",6)})[0])

    def test_no_reference_after_break(self):
        item=check("nnnnnnoo")
        item["anchors"]["new"]["n"]=6
        self.assertIn("对照帧",run({"a":item})[0]["hold"])

    def test_no_stable_frame(self):
        with patch("framepick.choose",return_value=([],[])):
            self.assertIn("hold",run({"a":check("nnnnnnnoo")})[0])

    def test_track_interrupt(self):
        tr={"a":dict(trace=[dict(status="lost")]*15)}
        self.assertIn("hold",run({"a":check("nnnnnnll")},tr)[0])

    def test_shared_join_and_unknown_state(self):
        pr=SimpleNamespace(order=["a","b"],jobs={"a":{},"b":{}},graph={"a":set(),"b":set()},
                           data=dict(shotmap=dict(shared_frames={"b":{"source":"a"}})))
        r=vf.scope(pr,"a",{"局部"})
        self.assertEqual(r["if_source_replaced"],dict(affected=["a"],recheck=["b"]))
        self.assertNotIn("if_assets_replaced",r)

    def test_html(self):
        result,_=run({"<img>":check("ooxnn")})
        self.assertIn("&lt;img&gt;",vf.panel(dict(repair=result)))

