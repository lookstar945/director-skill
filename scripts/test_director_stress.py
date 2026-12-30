"""Isolated long-take, revision and cross-episode checks. No media or paid routes."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
import conductor
import director
import entity_handoff
import experience
import script_continuity as continuity
import story_map
import storylink
import storyproof
import test_experience as fixture
import test_conductor


class Stress(TestCase):
    def test_long_take_windows(self):
        body="【逐镜演绎】\n镜1｜0–3秒 举手\n镜2｜3–45秒 落手"
        job=dict(prompt=body,spans=[[0,40],[40,45]])
        beat=dict(id="A",proof="举手",shot=1,beat=1)
        self.assertRaisesRegex(ValueError,"跨出镜次",storylink.review_beat,{},beat,job,{}, {})
        job["spans"]=[[0,3],[3,45]]
        storylink.review_beat({},beat,job,{}, {})
        storylink.review_beat({},dict(id="B",proof="落手",shot=2,beat=2),job,{}, {})

    def test_dissolve_cannot_hide_full_beat(self):
        data=dict(jobs={"v":dict(kind="video",beats=[{}],prompt="落手",spans=[[0,1]])},
                  direction=dict(world={},beats=[dict(id="放",asset="v",beat=1,proof="落手")]),
                  edit=dict(clips=[dict(asset="v"),dict(asset="next")]))
        rows=[dict(track="picture",src_in=0,src_out=2,dst_in=0,dst_out=2),
              dict(track="picture",dst_in=0,dst_out=3)]
        self.assertRaisesRegex(ValueError,"未完整入剪",storyproof.review,data,rows)
        rows[1]["dst_in"]=1
        storyproof.review(data,rows)

    def test_dream_does_not_heal_main_character(self):
        story=dict(context=dict(people={"鹭":dict(look="左眉断纹")}),剧本="右袖破损。右袖完好。右袖破损。")
        lanes={"现实":["今衣"],"梦":["旧衣"]}
        story["entity_states"]={k:dict(role="character",subject="鹭",stages={
            "破":dict(cue="右袖破损",refs=["torn"]),"base":dict(cue="右袖完好",refs=["clean"])})
            for k in ("今衣","旧衣")}
        events=[]
        for key,lane,field,stage,ref,cue in [
            ("A","现实","今衣","破","torn","右袖破损"),
            ("B","梦","旧衣","base","clean","右袖完好"),
            ("C","现实","今衣","破","torn","右袖破损")]:
            events.append(dict(id=key,lane=lane,view="侧面",seconds=3,proof=cue,expect={field:stage},
                               business={"鹭":cue},need={ref:cue},bridge="布边接入"))
        spine=story["spine"]=dict(parts=[dict(text="梦醒",to=list("ABC"))],relations=[],beats=events,
                                  world={"今衣":"破","旧衣":"base"},lanes=lanes,carry_lane="现实")
        wf=dict(brief="梦醒")
        story_map.validate(wf,story,conductor.observations)
        states=continuity.states(story)
        self.assertEqual(states["C"]["今衣"]["start"],"破")
        self.assertNotIn("今衣",states["B"])
        seq=dict(shots={e["id"]:dict(refs=list(e["need"]),continuity=e["bridge"],action=e["proof"],
            camera=e["view"],story_beats=[dict(id=e["id"],beat=1,shot=1)]) for e in events})
        jobs={k:dict(role="character",subject="鹭") for k in ("clean","torn")}
        plan=dict(jobs=jobs)
        story_map.bind(story,seq,plan)
        self.assertEqual(plan["direction"]["lanes"],lanes)
        events[1]["expect"]["今衣"]="破"
        self.assertRaisesRegex(ValueError,"越线",story_map.validate,wf,story,conductor.observations)
        self.assertRaisesRegex(ValueError,"越线",storylink.review_beat,{},events[1],{}, {},lanes)
        del events[1]["expect"]["今衣"]
        events[2]["expect"]["今衣"]="base"
        self.assertRaisesRegex(ValueError,"前态",story_map.validate,wf,story,conductor.observations)

    def test_multi_actor_ownership(self):
        rules={"手":dict(subject="甲",stages={"伤":dict(blocks=["右手"])}),
               "剑":dict(subject="剑",stages={"乙持":dict(grip=["乙","右手"]),"甲持":dict(grip=["甲","右手"])})}
        entity_handoff.physical(rules,{"手":"伤","剑":"乙持"},"交接")
        self.assertRaises(ValueError,entity_handoff.physical,rules,{"手":"伤","剑":"甲持"},"交接")
        cast={"递剑":{"甲":"松手","乙":"接剑"}}
        seen={"递剑":{"actors":{"甲":dict(mark="画左黑袖",action="左手松开")}}}
        self.assertRaises(ValueError,experience.cast_evidence,cast,seen,conductor.observations)
        seen["递剑"]["actors"]["乙"]=dict(mark="画左黑袖。",action="右手接稳")
        self.assertRaises(ValueError,experience.cast_evidence,cast,seen,conductor.observations)
        seen["递剑"]["actors"]["乙"]["mark"]="画右白袖"
        experience.cast_evidence(cast,seen,conductor.observations)

    def test_ambiguous_first_view_and_punctuation(self):
        story=dict(experience=dict(joins={"B":dict(kind="接续",axis="方向")}),spine=dict(beats=[dict(id="A"),dict(id="B")]))
        seen={"A":dict(tail="向右"),"B":dict(head="向右。")}
        experience.check_pairs(story,{}, {},seen)
        seen["B"]["head"]="向左"
        self.assertRaises(ValueError,experience.check_pairs,story,{}, {},seen)
        cur=dict(sha256="x",first_read=dict(sha256="x",moments=[dict(span=[0,45])]))
        findings={k:dict(reason="看到了",contrast="排除回声",moments=[1],decision="成立") for k in "ab"}
        args=cur,dict(joins={},turns={"a":dict(kind="story"),"b":dict(kind="story")}),dict(a=[0,1],b=[44,45]),findings,conductor.observations
        self.assertRaisesRegex(ValueError,"逐项",experience.compare,*args)
        findings["a"]["at"]=.5
        findings["b"]["at"]=40
        self.assertRaisesRegex(ValueError,"交集",experience.compare,*args)
        findings["b"]["at"]=44.5
        experience.compare(*args)

    def test_cache_never_replaces_final_verification(self):
        with TemporaryDirectory() as tmp, patch.object(director,"sha",wraps=director.sha) as sha:
            p=Path(tmp)/"source"
            p.write_bytes(b"one")
            for _ in range(30):
                continuity.verified_hash(director,p,False)
            self.assertEqual(sha.call_count,1)
            p.write_bytes(b"two changed")
            continuity.verified_hash(director,p,False)
            continuity.verified_hash(director,p,True)
            self.assertEqual(sha.call_count,3)

    def test_partial_first_view_does_not_lock_out_recovery(self):
        cur=dict(sha256="x",duration=45)
        r=dict(source="隔离会话",basis="模拟实看",sha256="x",
               moments=[dict(span=[0,5],seen="天幕亮起",felt="骤然惊醒",doubt="仍在做梦吗")])
        self.assertRaisesRegex(ValueError,"漏段",experience.read_first,cur,r,True,conductor.observations,[[30,32]])
        self.assertNotIn("first_read",cur)
        r["moments"].append(dict(span=[10,45],seen="又回到窗边",felt="眩晕",doubt="没看见门"))
        experience.read_first(cur,r,True,conductor.observations,[[30,32]])
        self.assertEqual(cur["first_read"],r)


class Revision(TestCase):
    setUp=fixture.View.setUp
    do=fixture.View.do
    send=fixture.View.send
    dream=fixture.View.dream

    def test_reopen_one_take_only(self):
        p,s=self.dream()
        def stage(p):
            p=self.send(p,s)
            p=self.send(p,dict(test_conductor.draft("design"),assets={},omitted={r:"纯水墨" for r in conductor.ROLES}))
            shots=dict(test_conductor.draft("shots"),shots={})
            plan=dict(version=1,adapters={"cam":dict(driver="agent",kind="video",model="offline",
                      mode="text",native=False,durations=[8])},jobs={})
            for b in s["spine"]["beats"]:
                k=b["id"]
                shots["shots"][k]=dict(action=b["proof"],camera=b["view"],refs=[],
                    continuity=b.get("bridge","开场"),story_beats=[dict(id=k,shot=1,beat=1)])
                plan["jobs"][k]=dict(kind="video",route="cam",seconds=8,native=False,handles=[0,0],
                    beats=[dict(action=6,hold=2)],prompt="【逐镜演绎】\n镜1｜0–8秒 "+b["proof"])
            return self.send(self.send(p,shots),dict(plan=plan))
        p=stage(p)
        for _ in range(2):
            k=p["key"]
            p=test_conductor.preflight(self,p)
            grant=self.do("confirm",ticket=p["ticket"],evidence="测试")
            h=self.send(grant,{})["host_job"]
            (self.base/k).write_bytes(k.encode())
            self.do("attach",key=k,ticket=h["ticket"],file=k,used={})
            p=self.do("next")
            reading=dict(span=[1,7],seen="模拟"+k)
            if k=="落":
                reading.update(tail="画面中央")
            else:
                reading.update(head="画面中央。",effect="尺度变化明显")
            p=self.send(p,dict(accept=True,note="模拟",sha256=p["record"]["sha256"],story_seen={k:reading}))
        self.assertEqual(p["task"],"edit")
        old=self.do("read")["records"]["落"]
        back=self.do("reopen",ticket=p["ticket"],target="story",reason="改第二段")
        self.assertRaisesRegex(ValueError,"依据已变",self.send,p,{})
        self.assertEqual(self.do("next")["ticket"],back["ticket"])
        s["spine"]["beats"][1]["proof"]+="，露出白色浪尖"
        s["剧本"]+="，露出白色浪尖"
        p=stage(back)
        p=test_conductor.preflight(self,p)
        self.assertEqual((p["task"],p["key"],p["remaining"]),("authorize","涨",0))
        self.assertEqual(self.do("read")["records"]["落"],old)
