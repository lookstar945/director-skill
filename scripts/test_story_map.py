"""Offline-only handoff checks with marker files and a mocked duration probe."""
from copy import deepcopy
from unittest import TestCase
import test_visual_gate as fixtures
from test_conductor import draft
import story_map


class Trace(TestCase):
    do=fixtures.Handoffs.do
    send=fixtures.Handoffs.send
    result=fixtures.Handoffs.result

    def setUp(self):
        fixtures.Handoffs.setUp(self)
        a,b="女儿敲了两下窗。","母亲回敲一下。"
        self.packet=self.send(self.do("begin",brief="父母与子女的默契",source_text=a+b,
                                      required={"street":self.item}),draft("scope"))
        people={"女儿":dict(identity="返乡女儿",look="蓝袖",want="让母亲知道自己到了",
                         traits="克制",action="叩两声",avoid="呼喊"),
                "母亲":dict(identity="盲母",look="灰袖",want="回应女儿",
                         traits="沉静",action="回叩",avoid="探头")}
        ctx=dict(mode="当代",people=people,basis={"老屋":dict(time="夏夜",place="巷口",
                 rule="通过窗台传信",status="设定",source="故事推演",limit="只能听声")})
        self.story=dict(draft("story"),剧本="右侧窗台。"+a+b,context=ctx,spine=dict(
             parts=[dict(text=a,to=["呼唤"]),dict(text=b,to=["回应"])],world={"信号":"无"},
             relations=[dict(pair=["女儿","母亲"],link="母女暗号",origin="推定",at="回应",signal="回敲一下")],
             beats=[dict(id="呼唤",proof=a[:-1],view="窗外近景",seconds=4,need={"street":"右侧窗台"},
                         business={"女儿":"敲了两下窗"},change={"信号":"已响"},cause="敲了两下窗"),
                    dict(id="回应",proof=b[:-1],view="室内近景",seconds=4,bridge="余响切到内侧",
                         after=["呼唤"],expect={"信号":"已响"},min_time=1,
                         business={"母亲":"回敲一下"},need={"street":"右侧窗台"})]))
        self.story["experience"]=dict(
            turns={"回应":dict(kind="story",setup="呼唤",before="没有人",after="有人熟悉暗号",
                             signal="回敲一下",misread="玻璃回弹")},
            joins={"回应":dict(kind="接续",axis="敲击落点",out="敲了两下窗",into="回敲一下")})
        self.asset["ground"]={"老屋":"右侧窗台"}
        self.shots["shots"]["v"].update(action="右侧窗台。蓝袖。"+a+"灰袖。"+b,ground=self.asset["ground"],continuity="余响切到内侧",
            story_beats=[dict(id="呼唤",beat=1,shot=1),dict(id="回应",beat=2,shot=2)])


    def test_distributed_identity_stays_with_one_performer(self):
        self.story["context"]["people"]["女儿"]["look"]="浅色额发，蓝袖"
        pair=dict(id="握手",business={"女儿":"浅色额发飞起来，遮住蓝袖","母亲":"灰袖接住手"})
        text="，".join(pair["business"].values())
        story_map.check_actors(self.story,pair,set(),{},text)
        pair["business"]["女儿"]="浅色额发飞起来"
        self.assertRaisesRegex(ValueError,"蓝袖",story_map.check_actors,self.story,pair,set(),{},text)

    def test_closeups_are_scoped_to_an_active_person_and_a_complete_feature(self):
        story=self.story
        who=story["context"]["people"]["女儿"]
        who["look"]="浅色额发，蓝袖"
        b=story["spine"]["beats"][0]
        link=dict(visible_look={"女儿":"蓝袖"})
        for wrong in ({"女儿":"蓝"},{"母亲":"灰袖"},{"女儿":"黄袖"},{}):
            self.assertRaises(ValueError,story_map.screen_beat,story,b,dict(visible_look=wrong))
        self.assertIs(story_map.screen_beat(story,b,link),b)
        story_map.check_actors(story,b,set(),{},"蓝袖",link)
        self.assertRaisesRegex(ValueError,"蓝袖",story_map.check_actors,story,b,set(),{},"浅色额发",link)
        story_map.check_actors(story,b,{"face"},{"face":dict(role="character",subject="女儿")},"指头敲窗",link)
        b["business"].update(母亲="按住窗棂")
        self.assertRaisesRegex(ValueError,"本人姓名",story_map.check_actors,
                               story,b,set(),{},"灰袖。蓝袖。",link)
        for text in ("女儿在右，母亲在左，蓝袖贴着玻璃","女儿在右。蓝袖贴着玻璃","母亲与女儿的蓝袖挤在一起"):
            self.assertFalse(story_map.attributed(text,b["business"],"女儿","蓝袖"))
        self.assertTrue(story_map.attributed("女儿在右，蓝袖贴着玻璃",b["business"],"女儿","蓝袖"))
        b["business"]["女儿"]="蓝袖擦过窗棂"
        story_map.check_actors(story,b,set(),{},"灰袖。蓝袖擦过窗棂",link)
        b["need"]["face"]="蓝袖"
        self.assertRaisesRegex(ValueError,"浅色额发",story_map.design,{},story,
                               {"street":self.asset,"face":dict(role="character",subject="女儿",design="蓝袖")})

    def test_source_and_character_gaps(self):
        for field in ["spine","尾句","关系","识别点","动作","前态","原话","反应"]:
            with self.subTest(field):
                s=deepcopy(self.story)
                m=s["spine"]
                if field=="spine": del s["spine"]
                if field=="尾句": m["parts"].pop()
                if field=="关系": m["relations"].clear()
                if field=="识别点": del s["context"]["people"]["母亲"]["look"]
                if field=="动作": m["beats"][1].pop("business")
                if field=="前态": m["beats"][1]["expect"]["信号"]="无"
                if field=="原话": m["parts"][1]["quotes"]=["回敲两下"]
                if field=="反应": s["剧本"]=s["剧本"].split("母亲")[0]
                self.assertRaises(ValueError,self.send,self.packet,s)
        self.assertEqual(self.do("next")["ticket"],self.packet["ticket"])

    def test_restore_once_and_preserve_original(self):
        self.base=self.base/"legacy"
        self.base.mkdir()
        p=self.do("begin",brief="老委托")
        p=self.do("reopen",ticket=p["ticket"],target="scope",reason="补原文",source_text="原始故事")
        self.assertRaisesRegex(ValueError,"不能替换",self.do,"reopen",ticket=p["ticket"],target="scope",
                               reason="改稿",source_text="新版本")
        self.assertEqual(self.do("next")["source_text"],"原始故事")

    def test_two_sources_and_lost_bridge(self):
        row=self.shots["shots"]["v"]
        a=dict(row,story_beats=row["story_beats"][:1],action="蓝袖。女儿敲了两下窗。右侧窗台")
        b=dict(row,story_beats=[dict(id="回应",beat=1,shot=1)],action="灰袖。母亲回敲一下。右侧窗台")
        seq=dict(shots={"exterior":a,"interior":b})
        plan={"jobs":{}}
        story_map.bind(self.story,seq,plan)
        self.assertEqual([r["asset"] for r in plan["direction"]["beats"]],["exterior","interior"])
        b["continuity"]="直接开始"
        self.assertRaisesRegex(ValueError,"切点",story_map.bind,self.story,seq,plan)

    def test_character_reference_or_text(self):
        assets={"mother":dict(role="character",subject="母亲",design="灰袖"),"street":self.asset}
        self.assertRaisesRegex(ValueError,"造型依据",story_map.design,{},self.story,assets)
        self.story["spine"]["beats"][1]["need"]["mother"]="灰袖"
        story_map.design({},self.story,assets)
        row=self.shots["shots"]["v"]
        row["action"]=row["action"].replace("灰袖","")
        self.assertRaisesRegex(ValueError,"灰袖",story_map.map_shots,self.story,{"v":row},{},assets)
        row["refs"]=["mother"]
        story_map.map_shots(self.story,{"v":row},{},assets)

    def test_source_time_and_real_shot_must_agree(self):
        from conductor import observations
        events={"回应":dict(beat=1,shot=2,proof="母亲回敲一下")}
        result=dict(story_seen={"回应":dict(span=[2,3],seen="灰袖指尖触玻璃")},
                    coverage_seen=[{"in":0,"out":4},{"in":4,"out":8}])
        self.assertRaisesRegex(ValueError,"对应实镜",story_map.evidence,events,result,{"duration":8},observations,True)
        result["story_seen"]["回应"]["span"]=[5,6]
        story_map.evidence(events,result,{"duration":8},observations,True)

    def test_missing_design_and_prompt(self):
        p=self.send(self.packet,self.story)
        design=deepcopy(self.design)
        design["assets"]["street"]["design"]="只有外墙"
        self.assertRaises(ValueError,self.send,p,design)
        self.asset.update(source="generate")
        p=self.send(p,self.design)
        job=dict(self.item,kind="image",route="builtin",prompt="空白",reason="geography")
        self.assertRaisesRegex(ValueError,"素材提示词",story_map.audit_job,self.story,"street",job,{}, {})
        job["prompt"]="右侧窗台"
        self.plan["jobs"]["street"]=job
        self.assertEqual(self.send(p,dict(plan=self.plan))["task"],"authorize")

    def test_from_text_to_cut(self):
        self.story["entity_states"]={"母亲左手":dict(role="character",subject="母亲",
            stages={"包扎":dict(cue="左手缠布",blocks=["左手"],forbid=["左手起钉"])})}
        self.story["spine"]["world"]["母亲左手"]="包扎"
        b=self.story["spine"]["beats"][1]
        b["expect"]["母亲左手"]="包扎"
        b["proof"]="左手缠布，母亲回敲一下"
        self.story["剧本"]=self.story["剧本"].replace("母亲回敲一下",b["proof"])
        row=self.shots["shots"]["v"]
        row["action"]=row["action"].replace("母亲回敲一下",b["proof"])
        p=self.send(self.packet,self.story)
        self.assertEqual(p["rehearsal"][1]["time"],[4,8])
        self.assertEqual(p["rehearsal"][1]["bridge"],"余响切到内侧")
        self.assertEqual(p["rehearsal"][0]["leave"]["信号"],p["rehearsal"][1]["enter"]["信号"])
        self.assertEqual(p["rehearsal"][1]["states"]["母亲左手"]["start"],"包扎")
        p=self.send(self.send(self.send(p,self.design),dict(plan=self.plan)),{})
        r=dict(self.result(p),usable_for={"布局":"窗框位置明确"})
        r["observed"]["老屋"]="窗台在画面偏右"
        self.assertRaisesRegex(ValueError,"剧情",self.send,p,r)
        r["checks_seen"]={"剧情.呼唤":"外沿可敲","剧情.回应":"内沿可触及"}
        p=self.send(p,r)
        bad=deepcopy(self.shots)
        bad["shots"]["v"]["story_beats"].pop()
        self.assertRaisesRegex(ValueError,"漏演",self.send,p,bad)
        p=self.send(p,self.shots)
        self.plan["adapters"]["cam"]=dict(driver="agent",kind="video",model="offline",mode="text",native=False,durations=[8])
        prompt="【逐镜演绎】\n镜1｜0–4秒 右侧窗台。蓝袖。女儿敲了两下窗。\n镜2｜4–8秒 右侧窗台。灰袖。左手缠布，母亲回敲一下。"
        job=dict(kind="video",route="cam",seconds=8,native=False,handles=[0,0],
                 beats=[dict(action=3,hold=1),dict(action=3,hold=1)],prompt=prompt.replace("回敲一下","闭眼"))
        self.plan["jobs"]["v"]=job
        self.assertRaisesRegex(ValueError,"回应",self.send,p,dict(plan=self.plan))
        job["prompt"]=prompt
        p=self.send(p,dict(plan=self.plan))
        import test_conductor
        p=test_conductor.preflight(self,p)
        h=self.send(self.do("confirm",ticket=p["ticket"],evidence="模拟"),{})["host_job"]
        (self.base/"take.marker").write_bytes(b"offline")
        self.do("attach",key="v",ticket=h["ticket"],file="take.marker",used={})
        p=self.do("next")
        r=dict(accept=True,sha256=p["record"]["sha256"],note="模拟",observed={"老屋":"窗孔偏右"})
        self.assertRaisesRegex(ValueError,"story_seen",self.send,p,r)
        r["story_seen"]={"呼唤":dict(span=[1,3],seen="蓝袖指节接触玻璃两次"),
                         "回应":dict(span=[2,4],seen="灰袖的手指轻叩一次")}
        self.assertRaisesRegex(ValueError,"倒置",self.send,p,r)
        r["story_seen"]["回应"]["span"]=[5,6.5]
        self.assertRaisesRegex(ValueError,"states",self.send,p,r)
        r["story_seen"]["回应"]["states"]={"母亲左手":dict(start="包扎",end="包扎",seen="左掌白布压在台面，右手回应")}
        self.assertRaisesRegex(ValueError,"tail",self.send,p,r)
        r["story_seen"]["呼唤"]["tail"]="右框内两指"
        r["story_seen"]["回应"].update(head="右框内两指",effect="室内在回答室外的信号")
        r["checks_seen"]={"身份.女儿":"蓝色棉袖卷一道","身份.母亲":"灰色罗纹袖口"}
        p=self.send(p,r)
        self.assertEqual(p["approved"]["v"]["story_seen"],r["story_seen"])
        edit=dict(target=6,story=["相认"],clips=[dict(id="a",asset="v",src=[0,6],events=[["相认",5,6]])])
        self.assertRaisesRegex(ValueError,"实测时间",self.send,p,dict(edit=dict(edit,observed_spans={"v":[[1,3],[5,6]]})))
        self.assertRaises(ValueError,self.send,p,dict(edit=edit))
        edit["target"]=8
        edit["clips"][0]["src"]=[0,8]
        p=self.send(p,dict(edit=edit))
        self.assertEqual(p["task"],"render")
        # Simulate an output receipt with a marker in the isolated fixture, never render.
        import director
        path=self.base/"director.json"
        db=director.read(path)
        db["current"]=dict(path="take.marker",phase="review",duration=8,sha256=director.sha(self.base/"take.marker"))
        director.write(path,db)
        p=self.do("next")
        self.assertEqual(p["task"],"first_read")
        self.assertFalse({"decisions","brief","locks","source_text","rehearsal"} & p.keys())
        first=dict(sha256=p["render"]["sha256"],source="创作侧复核",basis="离线测试",
                   moments=[dict(span=[0,4],seen="蓝袖叩击",felt="像在等人",doubt="里面有人吗"),
                            dict(span=[4,7],seen="内侧手指叩响",felt="里面有回应",doubt="不知是什么关系")])
        p=self.send(p,first)
        self.assertEqual(p["task"],"finish")
        self.assertEqual(p["windows"]["回应"],[5,6.5])
        result=dict(sha256=first["sha256"],note="模拟终审")
        self.assertRaisesRegex(ValueError,"逐项比对",self.send,p,result)
        row=dict(moments=[1],decision="成立",reason="回应清晰",contrast="有内侧手指敲击，排除回声",cut="落点反打一致")
        result["comparison"]={"回应":row}
        self.assertRaisesRegex(ValueError,"未覆盖",self.send,p,result)
        row["moments"]=[2]
        self.assertEqual(self.send(p,result)["task"],"done")
