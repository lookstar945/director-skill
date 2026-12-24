import unittest
from copy import deepcopy
import json
from pathlib import Path
import sequence,cutvariants,filmreview,roughcut


class Versions(unittest.TestCase):
    def setUp(self):
        self.req=json.loads((Path(__file__).resolve().parents[1]/"assets/cut-variants.json").read_bytes())
        self.s=self.req["study"]

    def test_three(self):
        before=deepcopy(self.req)
        x=cutvariants.compare(**self.req)
        self.assertEqual([v["profiles"] for v in x["versions"]],[["综合","叙事"],["情绪"],["紧凑"]])
        self.assertEqual(before,self.req)
        self.assertTrue(all(not c["verified"] for v in x["versions"] for c in v["edit"]["clips"]))

    def test_exclude(self):
        self.s["stages"][0]["choices"][0]["exclude"]=[[3772,3774]]
        r=cutvariants.compare(**self.req)
        self.assertEqual(len(r["versions"]),1)
        self.assertEqual(r["versions"][0]["shots"][0],"三剪离场")

    def test_no_allowed_join(self):
        self.s["joins"]=[]
        with self.assertRaises(ValueError):
            sequence.select(self.s)

    def test_values(self):
        self.s["joins"][1]["value"]={"feeling":50}
        self.assertEqual(sequence.select(self.s)["clips"][0]["id"],"三剪离场")

    def test_mismatched_axes(self):
        self.req["profiles"]["紧凑"].pop("story")
        with self.assertRaises(ValueError):
            cutvariants.compare(**self.req)

    def test_time(self):
        self.s["read_frames"]["年数"]=34
        with self.assertRaises(ValueError):
            sequence.select(self.s)

    def test_beat(self):
        self.s["gap_frames"]=[["翻页","年数",40,60]]
        with self.assertRaises(ValueError):
            sequence.select(self.s)

    def bridge(self):
        left=self.s["stages"][0]["choices"][0]
        right=self.s["stages"][1]["choices"][0]
        edge=self.s["joins"][0]
        right["file"]="new.mp4"
        left["sound_frames"]=[0,3900]
        right["sound_frames"]=[0,3900]
        edge["shift_frames"]=4
        return left,right,edge

    def test_split(self):
        a,b,e=self.bridge()
        a["marks"]["关门"][0]="native"
        v=cutvariants.compare(**self.req)["versions"][0]
        self.assertEqual(v["edit"]["clips"][1]["audio_shift"],4/24)
        self.assertTrue(v["protected_audio"])

    def test_early(self):
        a,b,e=self.bridge()
        e["shift_frames"]=-4
        self.assertEqual(sequence.select(self.s)["clips"][1]["audio_shift"],-4/24)
        a["marks"]["关门"][0]="native"
        self.assertEqual(sequence.select(self.s)["clips"][0]["id"],"三剪离场")

    def test_handles(self):
        a,b,e=self.bridge()
        a["sound_frames"]=[0,3848]
        self.assertEqual(sequence.select(self.s)["clips"][0]["id"],"三剪离场")

    def test_missing_handle(self):
        a,b,e=self.bridge()
        del a["sound_frames"]
        with self.assertRaisesRegex(ValueError,"余量"):
            sequence.select(self.s)


class Signals(unittest.TestCase):
    def setUp(self):
        self.frames=[dict(t=i/25,YAVG=70,YDIF=0,YLOW=22,YHIGH=103,UAVG=112,VAVG=117,
                          SATAVG=13,hash=0) for i in range(25)]

    def test_hold(self):
        r=filmreview.cadence(self.frames,[dict(at=[0,.5],why="听者停顿")],1)
        self.assertEqual(r["equal_checksum"],24)
        self.assertEqual(r["intended_low"],12)
        self.assertEqual(len(r["runs"]),2)
        self.assertEqual(r["runs"][1]["reason"],"连续同校验值")

    def test_subtle(self):
        for i,f in enumerate(self.frames):
            f.update(hash=i,YDIF=.1)
        d=filmreview.cadence(self.frames,[],1)
        self.assertEqual(d["equal_checksum"],0)
        self.assertIn("表演",d["runs"][0]["reason"])

    def test_flash(self):
        self.frames[10].update(YAVG=182,YDIF=90,hash=1)
        self.frames[11].update(YDIF=90)
        self.assertEqual(filmreview.cadence(self.frames,[],1)["single_flash_candidates"],[.4])

    def test_black_tail(self):
        for f in self.frames:
            f.update(YAVG=17,YHIGH=18)
        power=[.1]*30+[0]*20
        r=filmreview.dark_windows(self.frames,power,1)[0]
        self.assertTrue(r["tail"])
        self.assertEqual(r["last_above_minus50"],.6)
        self.assertTrue(filmreview.levels(power,.6)["review"])

    def test_silence(self):
        self.assertFalse(filmreview.levels([0]*50,.5)["review"])
        self.assertEqual(filmreview.levels([],.5),{})

    def test_pts(self):
        self.frames[24]["t"]=1.4
        self.assertTrue(filmreview.cadence(self.frames,[],1.44)["pts_gaps"])

    def test_color(self):
        p=dict(reference=[0,.4],candidate=[.5,.9])
        pts=[x["t"] for x in self.frames]
        self.assertEqual(filmreview.color(self.frames,pts,p)["preview"],[0,1,1])
        for x in self.frames[12:]:
            x["VAVG"]+=20
        self.assertIsNone(filmreview.color(self.frames,pts,p)["preview"])

    def test_invalid_windows(self):
        spec=dict(target=1,clips=[dict(id="a",file="a.mp4",src=[0,1])])
        for r in [dict(holds=[dict(at=[.5,2],why="听到")]),
                  dict(compare=[dict(reference=[0,.5],candidate=[.7,.71])])]:
            with self.assertRaises(ValueError):
                roughcut.plan(dict(spec,signal_review=r),Path.cwd(),False)

    def test_grade(self):
        q=dict(sdr=True,values=[.02,1.02,1],reason="同景")
        self.assertIn("eq=",roughcut.grade_filter(dict(grade=q)))
        for override in [dict(sdr=False),dict(values=[.4,1,1]),dict(reason="")]:
            with self.assertRaises(ValueError):
                roughcut.grade_filter(dict(grade=dict(q,**override)))
