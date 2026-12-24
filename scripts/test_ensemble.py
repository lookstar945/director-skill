import unittest
from pathlib import Path

import director


class EnsembleTests(unittest.TestCase):
    def setUp(self):
        self.plan=director.read(Path(__file__).resolve().parents[1]/"assets"/"ensemble.json")
        self.shots=self.plan["shotmap"]["shots"]
        self.events=[s["ensemble"]["events"] for s in self.shots]

    def check(self):
        return director.execute("plan",plan=self.plan)

    def reject(self,why):
        with self.assertRaisesRegex(ValueError,why):
            self.check()

    def test_no_payload_change(self):
        checked=self.check()
        for s in self.shots:
            s.pop("ensemble")
        self.assertEqual(checked,self.check())

    def test_wrong_speaker(self):
        self.events[0][0]["by"]="船婆"
        self.reject("发声人")

    def test_wrong_lips(self):
        self.events[0][0]["mouth"]="阿澜"
        self.reject("口型")

    def test_too_early(self):
        self.events[0][1]["at"][0]=1
        self.reject("提前反应")

    def test_trigger(self):
        self.events[0][1]["word"]="儿子"
        self.reject("触发词")

    def test_wrong_listener(self):
        self.events[0][0]["to"]="船婆"
        self.reject("overhear")

    def test_missing_answer(self):
        self.events[0].pop()
        self.reject("缺指定听者")

    def test_unanswered(self):
        self.events[0].pop()
        self.events[0][0]["unanswered"]="右手握紧铁钩"
        self.check()

    def test_beat_window(self):
        self.events[0][0]["at"][1]=2.4
        self.reject("发声时间")

    def test_missing_line(self):
        del self.shots[1]["ensemble"]
        self.reject("漏登记")

    def test_empty_performance(self):
        self.shots[5]["ensemble"]["business"]["船婆"]="站在画外"
        self.reject("角色行动")

    def test_unplanned_hand(self):
        self.events[5][2]["use"]={"沈砚":["左手"]}
        self.reject("同时被占用")

    def test_swapped_opponent(self):
        self.events[5][3]["to"]="阿澜"
        self.events[5][3]["use"]={"阿澜":["肩"]}
        self.reject("换人")

    def test_bad_result(self):
        self.events[3][1]["response"]="伤口流血"
        self.reject("response")

    def test_missing_return(self):
        del self.shots[4]["ensemble"]
        self.reject("未闭合")

    def test_early_clash(self):
        self.events[3][1]["at"][0]=1.5
        self.events[3][1]["use"]={"阿澜":["右手"]}
        self.reject("后果提前")

    def test_handles(self):
        self.events[-1][-1]["at"][1]=4.6
        self.reject("剪余")

    def test_cast_orphan(self):
        self.events[-2].pop(0)
        self.reject("攻防次序")

    def test_dark(self):
        self.events[-1][0].pop("light")
        self.reject("light")

    def test_magic_free(self):
        self.events[-1][1].pop("cost")
        self.reject("cost")

    def test_reset(self):
        self.shots[5]["before"]["钩"]="空"
        self.reject("未承接")


class Voices(unittest.TestCase):
    def setUp(self):
        from cueboard import overlap
        self.mix=overlap
        self.rows=[(a,b,{"主听顺序":str(i),"发声人":n,"口型":n}) for a,b,i,n in
                   [(.2,1.8,3,"阿南"),(.9,2.05,2,"姑娘"),(1.55,2.35,1,"船主")]]

    def test_overlap(self):
        self.assertIn("00:01.55–00:01.8　3 声重叠　先听 船主",self.mix(self.rows))

    def test_mouth(self):
        self.rows[1][2]["口型"]="阿南"
        self.assertRaisesRegex(ValueError,"同一口型",self.mix,self.rows)

    def test_tie(self):
        self.rows[0][2]["主听顺序"]="2"
        self.assertRaisesRegex(ValueError,"主听不唯一",self.mix,self.rows)

    def test_edge(self):
        a,b=self.rows[:2]
        self.assertEqual(self.mix([a,(a[1],b[1],b[2])]),"")
