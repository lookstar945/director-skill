from copy import deepcopy
import unittest

import combat
import director
import transfercheck


def compile_plan(plan):
    return director.compile_plan(plan,director.routes(plan))[0]


class TestCombat(unittest.TestCase):
    def test_delivery(self):
        for k,story in combat.library().items():
            for plain in (True,False):
                for join in (True,False):
                    with self.subTest(name=k,plain=plain,join=join):
                        p=combat.example(k,plain,join)
                        old=deepcopy(p)
                        payload=director.execute("plan",plan=p)
                        self.assertEqual(p,old)
                        self.assertEqual(len(payload),1 if join else len(story["rounds"]))
                        self.assertEqual(sum(b["request"]["seconds"] for b in payload.values()),p["edit"]["target"])
                        text="".join(payload[j]["request"]["prompt"] for j in p["jobs"])
                        self.assertEqual("【逐镜演绎】" in text,not plain)
                        pos=0
                        for rd in story["rounds"]:
                            for item in rd["phases"]:
                                phrase=item["proof"]
                                pos=text.index(phrase,pos)+len(phrase)
                        self.assertNotIn("min_read",text)

    def test_empty_hand(self):
        p=combat.example("xian")
        p["combat"]["chains"]["断钟"]["cast"]["state"]["青锋"][0]="受阻"
        with self.assertRaisesRegex(ValueError,"未承接 青锋"):
            compile_plan(p)

    def test_missing_history(self):
        p=combat.example("hybrid")
        del p["combat"]["initial"]["盾"]
        with self.assertRaisesRegex(ValueError,"缺初态"):
            compile_plan(p)

    def test_interrupted(self):
        p=combat.example("lantern")
        p["combat"]["chains"]["追鹤"]["meet"]["state"]["影"][0]="锁剑"
        with self.assertRaisesRegex(ValueError,"未承接 影"):
            compile_plan(p)

    def test_after(self):
        p=combat.example("hybrid")
        p["combat"]["chains"]["过门"]["ready"]["after"][2]="盾还在地上"
        with self.assertRaisesRegex(ValueError,"失去接招线索"):
            compile_plan(p)

    def test_preempt(self):
        p=combat.example("hands")
        p["combat"]["chains"]["压线"]["meet"]["after"]=["让线","result","前脚"]
        with self.assertRaisesRegex(ValueError,"前招尚未"):
            compile_plan(p)

    def test_response_in_wrong_phase(self):
        p=combat.example("wuxia")
        events=p["shotmap"]["shots"][0]["ensemble"]["events"]
        events[1]["response"]="把木棍压回腰高"
        with self.assertRaisesRegex(ValueError,"本拍依据"):
            compile_plan(p)

    def test_no_redirection(self):
        p=combat.example("mage")
        del p["combat"]["chains"]["引火"]["via"]
        with self.assertRaisesRegex(ValueError,"改道缺"):
            compile_plan(p)

    def test_redirection_after_result(self):
        p=combat.example("mage")
        q=p["combat"]["chains"]["引火"]["via"]
        del q["beat"]
        q["at"]=[8,9]
        with self.assertRaisesRegex(ValueError,"后果提前"):
            compile_plan(p)

    def test_recut(self):
        p=combat.example("xian",joined=True)
        src=p["edit"]["rhythm"]["marks"]["断钟 · via"]["src"]
        src[1]=src[0]+.1
        with self.assertRaisesRegex(ValueError,"动作不够读清"):
            compile_plan(p)

    def test_not_cuttable(self):
        p=combat.example("hybrid")
        del p["edit"],p["inspection"]
        p["combat"]["chains"]["借水"]["travel"]["min_read"]=10
        with self.assertRaisesRegex(ValueError,"动作不够读清"):
            compile_plan(p)

    def test_no_beat(self):
        p=combat.example("realm")
        del p["combat"]["chains"]["移幕"]["meet"]["beat"]
        a=compile_plan(p)
        self.assertEqual(a["flow"]["移幕 · meet"]["src"],[6,8])

    def test_dropped_checks(self):
        p=combat.example("wuxia")
        new=deepcopy(p)
        del new["combat"]
        with self.assertRaisesRegex(ValueError,"适配稿漏交锋"):
            transfercheck.compare(p,new,{"from":list(p["jobs"]),"to":list(new["jobs"])})

    def test_duplicate_authority(self):
        p=combat.example("wuxia")
        p["shotmap"]["world"]["主线"]["棍位"]="横拦"
        p["shotmap"]["shots"][0]["before"]={"棍位":"横拦"}
        with self.assertRaisesRegex(ValueError,"重复登记"):
            compile_plan(p)

    def test_changed_end_state(self):
        p=combat.example("xian")
        new=deepcopy(p)
        new["combat"]["chains"]["断钟"]["result"]["state"]["青锋"][1]="持握"
        with self.assertRaisesRegex(ValueError,"适配改变状态交接"):
            transfercheck.compare(p,new,{"from":list(p["jobs"]),"to":list(new["jobs"])})

    def test_substory(self):
        p=combat.example("lantern",joined=True)
        hook="封路 · ready"
        p["shortform"]=dict(mode="film",question="能否送信",answer="鹤已过门",
            path=[dict(id=hook,roles=["hook"],gain="目标是纸鹤"),
                  dict(id="扣影 · meet",roles=["rise"],gain="剑被扣住"),
                  dict(id="熄光 · result",roles=["peak"],gain="失去影子"),
                  {"id":"追鹤 · result","roles":["pay","echo"],"gain":"鹤已过门","from":hook}])
        self.assertEqual(len(compile_plan(p)["flow"]),13)
