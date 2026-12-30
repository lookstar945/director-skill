"""Offline action direction, prompt delivery and broken continuity."""
from unittest import TestCase
import json
import combat
import conductor
import director
import director_worker
import test_conductor as fixture


class ActionDirection(TestCase):
    setUp = fixture.Direction.setUp
    send = fixture.Direction.send
    do = fixture.Direction.do
    approve = fixture.Direction.approve

    def check_handoff(self, packet, focus):
        for review in (None, {"test": True}):
            body = json.loads(director_worker.request(packet, review).split("\n", 1)[1])
            self.assertEqual(body["task"]["action_focus"], focus)
            guide = body["rules"]["action-sequence"]
            self.assertTrue(guide and (conductor.ROOT / "action-sequence.md").read_text("utf-8").startswith(guide))
        self.assertEqual(packet["remaining"], 0)

    def project(self, late=False):
        focus = "变形进行中能否把对手的再攻接回来"
        text = "铜簧被压紧，纸甲只展开一半，伞缘已经接住飞轮"
        p = self.do("begin", brief="一段高速对攻的视觉 MV")
        scope = fixture.draft("scope")
        s = dict(原稿与修订="纸甲迎敌", 剧本=text, 感知变化="扁平到立体",
                 context=dict(mode="无时地人物", reason="装置运动"))
        (s if late else scope)["action_focus"] = focus
        p = self.send(p, scope)
        if not late:
            self.check_handoff(p, focus)
        p = self.send(p, s)
        self.check_handoff(p, focus)
        p = self.send(p, dict(画风="折纸", 光色="冷白", 构图="侧视", assets={}))
        self.check_handoff(p, focus)
        self.assertIn("visual-flow", p["guides"])
        row = dict(action=text, camera="横移", continuity="压住铜簧", refs=[])
        p = self.send(p, dict(排时与声音="四秒", 镜间承接="一次相遇", shots=dict(v=row)))
        self.check_handoff(p, focus)
        return p, focus, text

    def test_action_direction_stays_out_of_model_text(self):
        p, focus, text = self.project()
        prompt = "【逐镜演绎】\n镜1｜0–4秒 " + text
        plan = dict(version=1,adapters={"cam":dict(driver="agent",kind="video",model="offline",
                     mode="text",native=False,durations=[4])},jobs={"v":dict(kind="video",route="cam",
                     seconds=4,native=False,handles=[0,0],beats=[dict(action=3,hold=1)],prompt=prompt)})
        p = self.send(p, dict(plan=plan))
        self.check_handoff(p, focus)
        self.assertEqual(p["job"]["prompt"], prompt)
        self.assertEqual(fixture.preflight(self, p)["task"], "authorize")

    def test_story_can_introduce_action_through_edit(self):
        p, focus, _ = self.project(late=True)
        media = self.base / "marker"
        media.write_bytes(b"mock")
        p = self.send(p, dict(plan=dict(version=1, adapters={}, jobs=dict(v=dict(kind="video",file=media.name)))))
        p = self.send(p, {})
        self.check_handoff(p, focus)
        p = self.approve(p)
        self.assertEqual(p["task"], "edit")
        self.check_handoff(p, focus)

    def test_transformation_without_duel(self):
        p=self.do("begin",brief="丝巾变成礼服。",music_policy="off")
        p=self.send(p,dict(fixture.draft("scope"),craft=["变身","画风"]))
        for step in ("story","design","shots"):
            self.assertEqual(p["task"],step)
            for candidate in (None,fixture.draft(step)):
                text=director_worker.request(p,candidate)
                self.assertIn("单独变身",text)
                for cue in ("双方在同一时间","对手","删一招"):
                    self.assertNotIn(cue,text)
            if step=="story":
                p=self.send(p,fixture.draft("story"))
            elif step=="design":
                p=self.send(p,dict(fixture.draft(step),assets={}))

    def test_transform_alongside_duel_keeps_action(self):
        p=self.do("begin",brief="纸甲撑到一半接住飞轮。")
        p=self.send(p,dict(fixture.draft("scope"),craft=["变身"]))
        p=self.send(p,dict(fixture.draft("story"),craft=["对攻","变身"]))
        self.check_handoff(p,"对攻、变身")
        self.assertIn("对手",director_worker.request(p))

    def test_duel_passages_follow_stage(self):
        p=self.do("begin",brief="只在屋脊过一招",music_policy="off")
        p=self.send(p,dict(fixture.draft("scope"),craft=["对攻"]))
        doc=(conductor.ROOT/"action-sequence.md").read_text("utf-8")
        for step in ("story","design","shots"):
            self.assertEqual(p["task"],step)
            for candidate in (None,fixture.draft(step)):
                body=json.loads(director_worker.request(p,candidate).split("\n",1)[1])
                guide=body["rules"]["action-sequence"]
                self.assertTrue(guide and len(guide)<len(doc))
                self.assertNotIn("## 单独变身",guide)
                self.assertEqual("## 让速度有证据" in guide,step!="design")
                self.assertEqual("## 把设计送进分镜" in guide,step!="story")
            if step=="story":
                p=self.send(p,fixture.draft(step))
            elif step=="design":
                p=self.send(p,dict(fixture.draft(step),assets={}))
        self.assertEqual(p["remaining"],0)

    def test_no_keyword_trigger(self):
        p = self.do("begin", brief="讨论战斗，画面里没有战斗")
        with self.assertRaises(ValueError):
            self.send(p, dict(fixture.draft("scope"), action_focus=["claim"]))
        q = self.send(p, fixture.draft("scope"))
        self.assertNotIn("action-sequence", q["guides"])

    def test_terrain_and_transformation_cannot_reset(self):
        for item, wrong in (("瓦轴","平放"),("鱼身","合鳞"),("蟹足","自由")):
            p = combat.example("seam", joined=True)
            change = p["combat"]["chains"]["借弹"]
            next(r["state"][item] for r in change.values() if item in r.get("state",{}))[0] = wrong
            with self.subTest(item=item), self.assertRaisesRegex(ValueError, "未承接 "+item):
                director.execute("plan", plan=p)

    def test_lost_counter_cue_rejected(self):
        p = combat.example("seam")
        p["combat"]["chains"]["借弹"]["ready"]["after"][-1] = "刚铺好的屋顶"
        with self.assertRaisesRegex(ValueError, "失去接招线索"):
            director.execute("plan", plan=p)
