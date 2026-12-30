"""Reproduce drift and blind retries using only local marker files."""
from unittest import TestCase
import test_visual_gate as fixture
import test_conductor


class Revision(TestCase):
    setUp = fixture.Handoffs.setUp
    do = fixture.Handoffs.do
    start = fixture.Handoffs.start
    send = fixture.Handoffs.send
    first = fixture.Handoffs.first
    result = fixture.Handoffs.result

    def prepare(self):
        p=self.send(self.start(until="assets"),test_conductor.draft("scope"))
        story=dict(test_conductor.draft("story"),anchors={"assets":{"street":{"门环":"右门有铜环"}}},
                   conflicts={"assets":{"street":["左门有铜环"]}})
        story["剧本"]+="右门有铜环"
        p=self.send(p,story)
        self.asset.update(design="右门有铜环",source="generate")
        self.plan["jobs"]["street"]=dict(self.item,kind="image",route="builtin",prompt="右门有铜环",reason="geography")
        return p

    def take(self,p,**kw):
        h=self.send(self.do("confirm",ticket=p["ticket"],evidence="模拟授权",**kw),{})["host_job"]
        self.do("attach",key="street",ticket=h["ticket"],file=self.source.name,used={})
        return self.do("next")

    def reject(self,p,note):
        p=self.send(p,dict(accept=False,note=note,sha256=p["record"]["sha256"]))
        return self.send(p,dict(reason="模拟复查"))

    def test_conflicting_instructions(self):
        p=self.prepare()
        self.asset["design"]="右门有铜环，改成左门有铜环"
        self.assertRaisesRegex(ValueError,"排除",self.send,p,self.design)
        self.asset["design"]="右门有铜环"
        p=self.send(p,self.design)
        self.plan["jobs"]["street"]["prompt"]="右门有铜环，改成左门 有铜环"
        self.assertRaisesRegex(ValueError,"排除",self.send,p,dict(plan=self.plan))
        self.assertEqual(self.do("next")["task"],"bases")

    def test_retry_scope_and_recheck(self):
        p=self.send(self.send(self.prepare(),self.design),dict(plan=self.plan))
        p=self.reject(self.take(p),"门环换边")
        self.assertEqual(p["feedback"]["changed"],[])
        self.assertRaisesRegex(ValueError,"retry_reason",self.do,"confirm",ticket=p["ticket"],evidence="模拟授权")
        self.assertEqual(self.do("next")["remaining"],0)
        p=self.reject(self.take(p,retry_reason="位置偶发漂移，保留其余构图"),"门轴不对")
        p=self.do("reopen",ticket=p["ticket"],target="bases",reason="换机位")
        self.plan["jobs"]["street"]["prompt"]="正面，右门有铜环，门轴朝外"
        p=self.send(p,dict(plan=self.plan))
        self.assertEqual(p["feedback"]["changed"],["正文"])
        p=self.take(p)
        self.assertEqual([r["note"] for r in p["feedback"]["issues"]],["门轴不对","门环换边"])
        r=dict(self.result(p),checks_seen={"门环":"右扇可见金属圆环"},usable_for={"门":"两扇门位置可辨"})
        for lines in ([],["门环换边","门轴朝外"],["门轴外露"]):
            self.assertRaises(ValueError,self.send,p,dict(r,retest_seen=lines))
        self.assertEqual(self.send(p,dict(r,retest_seen=["铰链在门外侧","右扇门上铜环完整"]))["task"],"done")
