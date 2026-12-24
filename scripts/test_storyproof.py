"""Offline regressions. No registration, uploads, credentials or billable calls."""
import json
from pathlib import Path
import unittest
import director
import storyproof
from production_plan import allocate
from motionreview import runs
import beatgaps


class Regression(unittest.TestCase):
    def setUp(self):
        root=Path(__file__).resolve().parents[1]/"assets"
        self.data=json.loads((root/"production.json").read_text(encoding="utf-8-sig"))
        self.old=director.execute("plan",plan=self.data)
        self.book=self.data["direction"]=json.loads((root/"direction.json").read_text(encoding="utf-8-sig"))
        self.a,self.b,self.c=self.book["beats"]

    def check_bad(self,why):
        with self.assertRaisesRegex(ValueError,why):
            director.execute("plan",plan=self.data)

    def test_unchanged_packets_and_voice_not_picture(self):
        self.assertEqual(director.execute("plan",plan=self.data),self.old)

    def test_object_transfer(self):
        self.book["world"]["单子"]="柜台"
        self.a.update(change={**self.a["change"],"单子":"手中"})
        self.c["expect"]["单子"]="柜台"
        self.check_bad("手中")

    def test_order(self):
        self.book["beats"]=[self.a,self.c,self.b]
        self.check_bad("铺垫尚未出现")

    def test_world(self):
        self.book["world"]["守卫"]="门外"
        self.c["expect"]["守卫"]="门内"
        self.check_bad("门外")

    def test_lost_action(self):
        self.b["proof"]="她碰到他才发现他还在"
        self.check_bad("未承载")

    def test_missing_business(self):
        self.a["visible"].append("同伴")
        self.check_bad("各有表演")

    def test_extra(self):
        self.b["absent"]=["父亲"]
        self.check_bad("禁入人物")

    def test_timing(self):
        self.b["min_time"]=4.1
        self.check_bad("吞掉")

    def test_missing_cut(self):
        self.c["clip"]="unused"
        self.check_bad("未完整入剪")

    def test_wrong_mouth(self):
        self.b["mouth"]="阿黎"
        self.check_bad("声源")

    def test_transition(self):
        data,_,_=director.compile_plan(self.data,director.routes(self.data))
        spec=director.timeline(data,None)
        rows=director.roughcut.plan(spec,Path.cwd(),False)[0]
        rows[1]["dst_in"]-=.4
        with self.assertRaisesRegex(ValueError,"净时长"):
            storyproof.review(data,rows)

    def test_boundary(self):
        args=([dict(action=2,hold=.5),dict(action=1,hold=.5,split_before=True)],
              dict(max_seconds=45),[.5,.5])
        self.assertEqual(len(allocate(*args)),2)
        with self.assertRaisesRegex(ValueError,"分拍"):
            allocate(*args,single=True)
        args[0][0]["lock_next"]=True
        with self.assertRaisesRegex(ValueError,"禁止拆分"):
            allocate(*args)

    def test_contact(self):
        self.book["world"].update({"守卫":"门外","鞋":"门内"})
        self.c["together"]=[["守卫","鞋"]]
        self.check_bad("未到同一位置")
        self.book["world"]["守卫"]="门内"
        director.execute("plan",plan=self.data)

    def test_repeat_speech(self):
        job={"kind":"video","native":True,"prompt":"甲说“五星”。乙也说“五星！”",
             "beats":[{"line":"五星。"}]}
        warnings=list(beatgaps.inspect({"jobs":{"v":job}}))
        self.assertEqual(warnings[0]["unmatched_quotes"],["五星！"])

    def test_motion(self):
        s=runs([(0,0),(1,.02),(2,.08),(3,4),(4,.05)],.2)
        self.assertEqual([(x["first_frame"],x["last_frame"]) for x in s],[(1,2),(4,4)])


if __name__=="__main__":
    unittest.main()

