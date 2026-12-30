"""No media. Exercise abstract work through the same director handoffs as film."""
from copy import deepcopy
from unittest import TestCase
import test_conductor as fixture
from test_conductor import draft
import conductor
import experience


class View(TestCase):
    setUp=fixture.Direction.setUp
    send=fixture.Direction.send
    do=fixture.Direction.do

    def dream(self):
        idea="一滴墨穿过一只蓝环，出来时蓝环变成了海。"
        p=self.do("begin",brief=idea,mode="sensory",independent=True)
        self.assertIn("dream-space",p["guides"])
        p=self.send(p,draft("scope"))
        self.assertIn("感知变化",p["required"])
        self.assertNotIn("人物动机",p["required"])
        a,b="墨滴穿过蓝环","蓝环扩张成海"
        event=dict(no_asset="只用几何与水墨",seconds=4)
        spine=dict(parts=[dict(text=idea,to=["落","涨"])],world={"尺度":"微观"},relations=[],
            beats=[dict(event,id="落",view="俯视追落",proof=a),
                   dict(event,id="涨",view="横移看波峰",proof=b,bridge="圆缘掠过镜头",
                        expect={"尺度":"微观"},change={"尺度":"海面"},cause="扩张")])
        turns={"涨":dict(kind="sensory",before="能一手捧住",after="无边无际",
                        signal="扩张成海",open="可理解为瞳孔或水滴",misread="突然换景")}
        joins={"涨":dict(kind="变形",out="蓝环",into="蓝环",axis="圆心位置",reason="从微观跳入宏观")}
        story={k:"水墨扩张" for k in p["required"]}
        story.update(剧本=a+"。"+b,context=dict(mode="无时地人物",reason="无人物的水墨试验"),
                     spine=spine,experience=dict(turns=turns,joins=joins))
        return p,story

    def test_no_actor_no_assets_two_jobs(self):
        p,s=self.dream()
        self.assertRaisesRegex(ValueError,"experience",self.send,p,{k:v for k,v in s.items() if k!="experience"})
        p=self.send(p,s)
        p=self.send(p,dict(draft("design"),assets={},omitted={r:"纯水墨" for r in conductor.ROLES}))
        self.assertEqual(p["task"],"shots")
        shots=dict(draft("shots"),shots={})
        plan=dict(version=1,adapters={"cam":dict(driver="agent",kind="video",model="offline",
                  mode="text",native=False,durations=[4])},jobs={})
        for b in s["spine"]["beats"]:
            k=b["id"]
            shots["shots"][k]=dict(action=b["proof"],camera=b["view"],refs=[],
                continuity=b.get("bridge","开场"),story_beats=[dict(id=k,shot=1,beat=1)])
            plan["jobs"][k]=dict(kind="video",route="cam",seconds=4,native=False,handles=[0,0],
                beats=[dict(action=3,hold=1)],prompt="【逐镜演绎】\n镜1｜0–4秒 "+b["proof"])
        p=self.send(p,shots)
        p=fixture.preflight(self,self.send(p,dict(plan=plan)))
        self.assertEqual(p["task"],"authorize")

    def test_turn_and_axis(self):
        p,s=self.dream()
        for field in ["open","setup","signal","misread","into","reason"]:
            v=deepcopy(s)
            j=v["experience"]["joins"]["涨"]
            t=v["experience"]["turns"]["涨"]
            if field=="open": del t["open"]
            if field=="setup": t["setup"]="涨"
            if field=="signal": t["signal"]="落雪"
            if field=="misread": t["misread"]=t["after"]
            if field=="into": j["into"]="溶解"
            if field=="reason": del j["reason"]
            self.assertRaises(ValueError,self.send,p,v)
        self.assertRaises(ValueError,experience.validate,dict(mode="hybrid"),s,conductor.observations)
        s["experience"]["turns"]["落"]=dict(kind="story",before="逃离",after="自愿进入",misread="被迫",signal="穿过")
        experience.validate(dict(mode="hybrid"),s,conductor.observations)

    def test_invariant_and_intentional_rupture(self):
        _,s=self.dream()
        shots={k:dict(story_beats=[dict(id=k)]) for k in ("落","涨")}
        records={"落":dict(story_seen={"落":dict(tail="左上角")}),
                 "涨":dict(story_seen={"涨":dict(head="右下角")})}
        self.assertRaisesRegex(ValueError,"不接",experience.check_pairs,s,records,shots)
        s["experience"]["joins"]["涨"]["kind"]="断裂"
        experience.check_pairs(s,records,shots)
        s["experience"]["joins"].clear()
        links={k:dict(asset=k,shot=1) for k in shots}
        self.assertRaisesRegex(ValueError,"接缝",experience.seams,s,links)

    def test_blind_source_version_and_open_meaning(self):
        _,s=self.dream()
        cur=dict(sha256="a"*64,duration=8)
        r=dict(sha256=cur["sha256"],source="创作侧复核",basis="模拟",
               moments=[dict(span=[4,7],seen="一圈放大为海面",felt="像往眼睛里掉",doubt="也可能是水")])
        self.assertRaisesRegex(ValueError,"独立",experience.read_first,cur,r,True,conductor.observations)
        r["source"]="隔离会话"
        experience.read_first(cur,r,True,conductor.observations)
        args=(cur,s["experience"],{"涨":[5,7]}, {"涨":dict(moments=[1],decision="开放解读",
              reason="目标尺度成立",contrast="连续放大并未切换场景",cut="圆心在正中")},conductor.observations)
        experience.compare(*args)
        cur["sha256"]="b"*64
        self.assertRaisesRegex(ValueError,"失效",experience.compare,*args)

    def test_optional_loop_is_a_playback_edge_even_in_one_take(self):
        _,s=self.dream()
        book=s["experience"]
        self.assertIsNone(experience.loop_start(s))
        edge=book["joins"]["落"]=dict(kind="接续",out="海",into="墨滴",axis="下落方向")
        experience.validate(dict(mode="sensory"),s,conductor.observations)
        self.assertEqual(experience.loop_start(s),"落")
        self.assertIs(experience.prompts(s,{"落"})["落"]["head"],edge)
        self.assertIs(experience.prompts(s,{"涨"})["涨"]["tail"],edge)
        rows={k:dict(story_beats=[dict(id=k)]) for k in ("落","涨")}
        rec={"落":dict(phase="pending"),"涨":dict(phase="approved",
             story_seen={"涨":dict(head="中央",tail="斜下")})}
        pending={"落":dict(head="斜下",tail="中央")}
        experience.check_pairs(s,rec,rows,pending)
        pending["落"]["head"]="斜上"
        self.assertRaisesRegex(ValueError,"涨 → 落",experience.check_pairs,s,rec,rows,pending)
        edge.update(kind="断裂",reason="以反向动作惊醒")
        experience.check_pairs(s,rec,rows,pending)
        edge["out"]="无关"
        self.assertRaisesRegex(ValueError,"前后演绎",experience.validate,{},s,conductor.observations)
        s["spine"]["beats"].pop(0)
        book["joins"].pop("落")
        needs=experience.prompts(s,{"涨"})["涨"]
        self.assertEqual(set(needs),{"head","tail","effect"})
        self.assertRaisesRegex(ValueError,"不接",experience.check_pairs,s,{}, {},rec["涨"]["story_seen"])

    def test_wrap_needs_both_ends_after_cut_without_spoilers(self):
        cur=dict(duration=8,sha256="a"*64,path="movie")
        packet=experience.first_packet(cur,"t",1,True,True)
        self.assertNotIn("experience",packet)
        self.assertIn("两轮",packet["instructions"])
        result=dict(source="隔离会话",basis="模拟",sha256=cur["sha256"],
            moments=[dict(span=[0,2],seen="落下",felt="失重",doubt="雾")])
        self.assertRaisesRegex(ValueError,"结尾",experience.read_first,cur,result,True,conductor.observations,[],True)
        result["moments"].append(dict(span=[7,8],seen="坠落",felt="突然",doubt="闪了一下"))
        experience.read_first(cur,result,True,conductor.observations,loop=True)
        finding=dict(moments=[1],cut="同速向下",decision="成立",reason="没有重复起落")
        args=(cur,dict(turns={},joins={"起":{"axis":"落速"}}),{"起":[0,1]},{"起":finding},
              conductor.observations,"起")
        self.assertRaisesRegex(ValueError,"结尾",experience.compare,*args)
        finding["moments"]=[2,1]
        experience.compare(*args)

    def test_handoffs_track_changed_neighbor_wire_and_allow_paraphrase(self):
        from types import SimpleNamespace
        from take_review import handoffs
        _,story=self.dream()
        dec=dict(story=story,shots=dict(shots={
            k:dict(story_beats=[dict(id=k,shot=n)]) for k,n in (("落",2),("涨",1))}))
        pr=SimpleNamespace(jobs={"落":dict(route="f",refs={"@图片1":"圈"}),"涨":{}},
            profiles={"f":dict(driver="fal",kind="video",mode="reference")},
            performance={"落":"镜1｜0–1秒 远景\n镜2｜1–4秒 @图片1 的蓝环"})
        self.assertFalse(handoffs(pr,"涨",dec,["蓝环扩张成海"]))
        got=handoffs(pr,"涨",dec,["染蓝的圆边铺满水面"])
        self.assertEqual(got["turns"][0]["cue"],"扩张成海")
        left=got["joins"][0]["out"]
        self.assertEqual(left["shot"],2)
        self.assertEqual(left["refs"]["@图片1"],"圈")
        self.assertEqual(left["text"],"@Image1 的蓝环")
        self.assertNotIn("text",got["joins"][0]["into"])

    def test_cue_must_reach_the_edited_beat_within_the_shot(self):
        from types import SimpleNamespace
        from take_review import handoffs
        _,story=self.dream()
        end=dict(id="落",shot=1,beat=2,screen=dict(proof="@图片1 铜环停在画中"))
        start=dict(id="涨",shot=1,beat=1,screen=dict(proof="蓝环扩张成海"))
        dec=dict(story=story,shots=dict(shots={"x":dict(story_beats=[end]),"y":dict(story_beats=[start])}))
        pr=SimpleNamespace(jobs={k:dict(route="f",refs={"@图片1":"圈"}) for k in ("x","y")},
            profiles={"f":dict(driver="fal",kind="video",mode="reference")},
            performance={"x":"蓝环滚过。@图片1 铜环停在画中", "y":"蓝环扩张成海"})
        review=handoffs(pr,"y",dec,["蓝环扩张成海"])
        out=review["joins"][0]["out"]
        self.assertEqual((out["beat"],out["proof"]),(2,"@Image1 铜环停在画中"))
        end["screen"]["proof"]="@图片1 蓝环停在画中"
        # The isolated wording alone is insufficient if missing from the wire text.
        self.assertIn("joins",handoffs(pr,"y",dec,["蓝环扩张成海"]))
        pr.performance["x"]="蓝环滚过。@图片1 蓝环停在画中"
        self.assertEqual(handoffs(pr,"y",dec,["蓝环扩张成海"]),{})
        start["screen"]["proof"]="一点水纹"
        take=handoffs(pr,"y",dec,["一点水纹。稍后蓝环扩张成海"])
        self.assertEqual(take["joins"][0]["into"]["proof"],"一点水纹")
        self.assertEqual(take["turns"][0]["beat"],1)
