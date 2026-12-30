"""Offline form selection, two real handoffs and unchanged media authority."""
from unittest import TestCase
import json
import conductor
import director_worker
import test_conductor as fixture
import test_experience


class VisualFlow(TestCase):
    setUp = fixture.Direction.setUp
    send = fixture.Direction.send
    do = fixture.Direction.do
    approve = fixture.Direction.approve
    dream = test_experience.View.dream

    def check_flow(self, packet):
        payload = json.loads(director_worker.request(packet).split("\n", 1)[1])
        text = (conductor.ROOT / "visual-flow.md").read_text("utf-8-sig")
        sent = payload["rules"]["visual-flow"]
        self.assertTrue(sent and text.startswith(sent))
        self.assertEqual(len(sent) < len(text), packet["task"] == "story")
        self.assertEqual(packet["remaining"], 0)
        self.assertEqual(packet["music_policy"], "existing")

    def test_transition_handoff_keeps_seam_and_style(self):
        for craft in (["转场"],["MV"],["画风"]):
            for task in ("design","shots"):
                packet=dict(adaptation="creative",mode="auto",task=task,
                            lab=dict(techniques=dict.fromkeys(craft)))
                text=director_worker.guide_text(packet,"visual-flow")
                self.assertEqual("## 从一句人话开始" in text,"转场" not in craft)
                self.assertIn("experience.joins",text)
                self.assertIn("## 让风格改变物体怎么动",text)
                self.assertIn("## MV",text)

    def test_free_visual_brief_through_review_and_edit(self):
        p = self.do("begin", brief="像在一块夏天的冰里睡着了。")
        p = self.send(p, fixture.draft("scope"))
        self.check_flow(p)
        story = dict(原稿与修订="只保留触感", 剧本="冰化成席面", 感知变化="由冷变热",
                     context=dict(mode="无时地人物", reason="只拍纹理"))
        p = self.send(p, story)
        self.check_flow(p)
        p = self.send(p, dict(画风="定格", 光色="暖白", 构图="俯视", assets={}))
        self.check_flow(p)
        row = dict(action="冰化成席面", camera="贴地", continuity="保留冰裂", refs=[])
        p = self.send(p, dict(排时与声音="无对白", 镜间承接="原位", shots=dict(v=row)))
        self.check_flow(p)
        clip = self.base / "offline.marker"
        clip.write_bytes(b"test")
        plan = dict(version=1, adapters={}, jobs=dict(v=dict(kind="video", file=clip.name)))
        p = self.send(p, dict(plan=plan))
        self.assertEqual(p["task"], "ingest")
        p = self.send(p, {})
        self.assertEqual(p["task"], "review")
        self.check_flow(p)
        p = self.approve(p)
        self.assertEqual(p["task"], "edit")
        self.check_flow(p)
        self.assertEqual(p["decisions"]["story"]["感知变化"], "由冷变热")

    def test_seams_reach_shots_without_story_breakdown(self):
        p, s = self.dream()
        self.check_flow(p)
        p = self.send(p, s)
        self.check_flow(p)
        p = self.send(p, dict(画风="墨", 光色="蓝", 构图="圆心", assets={}))
        self.check_flow(p)
        self.assertEqual(p["rehearsal"][1]["joins"], s["experience"]["joins"]["涨"])

    def test_auto_does_not_force_visual_choices(self):
        p = self.do("begin", brief="一场谈判，别拍意识流 MV。")
        p = self.send(p, fixture.draft("scope"))
        self.assertNotIn("感知变化", p["required"])
        p = self.send(p, dict(原稿与修订="保留场景", 剧本="他合上报价本",
                            context=dict(mode="无时地人物", reason="只拍桌面文件")))
        self.assertNotIn("visual-flow", p["guides"])

    def test_auto_uses_accepted_turns_not_keywords(self):
        wf = conductor.initial(dict(brief="MV 和意识流不是我想要的"))["workflow"]
        self.assertFalse(conductor.visual_flow(wf, {}))
        story = dict(experience=dict(turns={"落":dict(kind="sensory")}))
        self.assertTrue(conductor.visual_flow(wf, story))
        self.assertTrue(conductor.visual_flow(dict(wf, mode="hybrid"), {}))
        for opts in (dict(mode="story"), dict(adaptation="faithful"), dict(until="assets"),
                     dict(prompt_version=1)):
            self.assertFalse(conductor.visual_flow(dict(wf, **opts), story))
