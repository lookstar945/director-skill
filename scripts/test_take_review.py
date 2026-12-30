"""Managed take checks. Local text fixtures only."""
from unittest import TestCase
from copy import deepcopy
import conductor
import test_conductor as fixture
import take_review as gate


class Take(TestCase):
    def setUp(self):
        self.jobs={"a":dict(role="character",subject="阿岚"),
                   "b":dict(role="character",subject="老周")}
        self.row=dict(tone="夜",coverage=[dict(beats=1)],story_beats=[dict(id="回望",shot=1)])
        self.beat=dict(id="回望",proof="画左阿岚看向空凳",view="目光向右，油灯在桌面右端")
        self.dec=dict(scope=dict(video_model="fixed-v1"),shots=dict(shots=dict(take=self.row)),
                      story=dict(spine=dict(beats=[self.beat])),
                      design=dict(assets={"a":dict(ground={"阿岚":"灰色长衫"})},
                                  tones={"夜":dict(基调="夜色深蓝",光源="油灯")}))
        self.job=dict(kind="video",cast={"阿岚":"a","老周":"b"},refs={"@图片1":"a","@图片2":"b"},
                      beats=[dict(line="等我。",speaker="阿岚")],coverage=self.row["coverage"])
        self.head="【参考素材】\n@图片1 阿岚，灰色长衫。\n@图片2 老周。\n【整体设定】\n阿岚居左面向右。\n【逐镜演绎】\n"
        self.body="镜1｜0–5秒 画左阿岚看向空凳，目光向右，油灯在桌面右端。她说「等我。」老周不跟读。"

    def check(self, head=None, body=None):
        body=body or self.body
        j=dict(self.job,prompt=(head or self.head)+body)
        gate.check("take",j,self.jobs,self.dec,body)

    def test_actors_in_a_keyframe_only(self):
        self.beat["business"] = {"阿岚":"看向空凳"}
        self.jobs["frame"] = dict(role="frame")
        self.job.update(cast={}, refs={"@图片1":"frame"}, mode="first")
        caption = "【参考素材】\n@图片1 首帧。\n【逐镜演绎】\n"
        self.check(caption)
        self.assertRaisesRegex(ValueError, "位置", self.check, caption, self.body.replace("画左", "画右"))

    def test_inline_cast_still_resolves_each_reference(self):
        self.job["prompt"]="@图片1 阿岚。@图片2 老周。两人抬头。"
        gate.references("take",self.job,self.jobs,self.dec,self.job["prompt"])
        for s in ("@图片1 老周。@图片2 阿岚。两人抬头。","@图片1 灰袖。@图片2 老周。"):
            self.job["prompt"]=s
            self.assertRaises(ValueError,gate.references,"take",self.job,self.jobs,self.dec,s)

    def test_slot_swap_and_valid_renumber(self):
        self.check()
        self.job["refs"]={"@图片1":"b","@图片2":"a"}
        self.assertRaisesRegex(ValueError,"实绑",self.check)
        self.check(self.head.replace("阿岚，灰色长衫","老周").replace("2 老周","2 阿岚，灰色长衫"))

    def test_roles_follow_actual_endpoints_not_the_order_of_keys(self):
        self.jobs.update(opening=dict(role="frame"), end=dict(role="frame"))
        self.row.update(uses=dict(opening=["首帧"], end=["尾帧"]))
        self.job.update(mode="ends", cast={}, refs={"@图片2":"end","@图片1":"opening"})
        caption = "【参考素材】\\n@图片1 开场，@图片2 终场。\\n【逐镜演绎】\\n"
        self.check(caption)
        self.job["refs"] = {"@图片1":"end","@图片2":"opening"}
        self.assertRaisesRegex(ValueError, "首帧", self.check, caption)
        self.job["mode"] = "reference"
        self.check(caption)
        self.job["mode"] = "ends"
        self.row["uses"] = dict(end=["构图"], opening=["光色"])
        self.check(caption)


    def test_swapped_marks_need_specific_evidence(self):
        self.dec["story"]["context"]={"people":{"阿岚":dict(look="左眉断痕"),"老周":dict(look="右颊黑痣")}}
        self.beat["business"]={"阿岚":"看向空凳","老周":"摇头"}
        swap="阿岚右颊黑痣，老周左眉断痕。"
        self.assertRaisesRegex(ValueError,"识别点互换",gate.staging,"take",self.job,self.dec,[swap],"")
        for s in ["阿岚左眉断痕，老周右颊黑痣。","“"+swap+"”","老周左眉断痕的证件照出自对面的人。"]:
            gate.staging("take",self.job,self.dec,[s],"")
        self.beat.update(change={"妆容":"互换"})
        gate.staging("take",self.job,self.dec,[swap],"")

    def test_wrong_name_or_wardrobe(self):
        self.assertRaisesRegex(ValueError,"实绑",self.check,self.head.replace("1 阿岚","1 老周"))
        self.assertRaisesRegex(ValueError,"服装",self.check,self.head.replace("灰色长衫","红色短袍"))
        self.check(self.head.replace("灰色长衫","只看脸"))

    def test_cross_axis_and_approved_change(self):
        self.assertRaisesRegex(ValueError,"位置",self.check,self.head.replace("阿岚居左面向右","右边坐着阿岚"))
        wrong=self.body.replace("目光向右","目光向左")
        self.assertRaisesRegex(ValueError,"视线",self.check,None,wrong)
        self.beat["view"]="反打，目光向左"
        self.check(body=wrong)

    def test_light_and_explicit_transition(self):
        self.check(body=self.body+"避免白昼强光。")
        self.assertRaisesRegex(ValueError,"桌灯",self.check,None,self.body.replace("油灯在桌面右端","灯盏移到木桌的左边"))
        self.assertRaisesRegex(ValueError,"白昼",self.check,None,self.body+"到了中午，日光直射。")
        self.beat["proof"]+="，切至正午"
        self.check(body=self.body+"到了中午，日光直射。")

    def test_reblocked_second_angle(self):
        self.job["beats"].append(dict(action=2))
        self.row["coverage"].append(dict(beats=1))
        self.row["story_beats"].append(dict(id="转身",shot=2))
        self.dec["story"]["spine"]["beats"].append(dict(id="转身",view="反打",proof="画右阿岚转身"))
        self.check(body=self.body+"\n镜2｜5–7秒 画右阿岚转身。")
        self.assertRaisesRegex(ValueError,"位置",self.check,None,self.body+"\n镜2｜5–7秒 画左阿岚转身。")

    def test_empty_seat_and_arrival(self):
        body=self.body+"一名女子坐在后凳上。"
        self.assertRaisesRegex(ValueError,"空位",self.check,None,body)
        self.beat["proof"]+="，一名女子坐在后凳上"
        self.check(body=body)

    def test_direct_credits_and_visible_text(self):
        job={"beats":[dict(speaker="阿雨",line="再见。",mouth="阿雨")]}
        def check(body):
            gate.dialogue("v",job,[body],people=("阿雨","小叶"))
        for pair in ['""',"“”","‘’","''","『』","「」"]:
            quote=pair[0]+"再见。"+pair[1]
            check("阿雨对小叶说："+quote)
            check("木牌上写着"+quote+"阿雨说："+quote)
            with self.assertRaisesRegex(ValueError,"发声人"):
                check("小叶喊道："+quote)
        check("阿雨说：再见。")
        check("阿雨说：再见，拉紧雨衣。")
        with self.assertRaisesRegex(ValueError,"发声人"):
            check("小叶喊：再见。")
        with self.assertRaisesRegex(ValueError,"未排演"):
            check("阿雨说：再见。画外音说：别走。")
        check('不要让喇叭念出"别走"。阿雨说：「再见。」')
        job["beats"][0]["mouth"]="画外"
        with self.assertRaisesRegex(ValueError,"开口"):
            check("阿雨张嘴喊：「再见。」")
        check("阿雨没有开口。阿雨画外音说：「再见。」")

    def test_real_timbre_slot_not_a_character_caption(self):
        from types import SimpleNamespace
        job=dict(kind="video",route="cam",mode="reference",beats=[dict(voice="n")],
                 refs={"@音频1":"x","@音频2":"y"},prompt="@音频1只取河神的音色。@音频2参考船夫声线。")
        jobs=dict(v=job,x=dict(kind="voice",track="reference",speaker="河神老年"),
                  y=dict(kind="voice",track="reference",speaker="船夫"),
                  n=dict(kind="voice",track="inner",speaker="船夫",transcript="船在哪儿？"))
        dec=dict(scope={},story={},shots=dict(shots={"v":{}}))
        spec=SimpleNamespace(jobs=jobs,performance={"v":job["prompt"]},data={"voices":{"河神老年":{"actor":"河神"}}},
              db={"revision":1,"workflow":{"decisions":dec}},profiles={"cam":{"model":"本地","driver":"agent"}})
        slots={"@音频1":"a","@音频2":"b"}
        note=gate.checklist(spec,"v",slots)
        self.assertEqual(note["slots"]["@音频1"]["speaker"],"河神老年")
        self.assertEqual(note["dubs"]["n"]["text"],"船在哪儿？")
        self.assertNotIn("船在哪儿",job["prompt"])
        jobs["n"]["transcript"]="船来过吗？"
        self.assertNotEqual(note["version"],gate.checklist(spec,"v",slots)["version"])
        job["prompt"]="@音频1只取船夫音色。@音频2参考河神声线。"
        with self.assertRaisesRegex(ValueError,"实绑"):gate.checklist(spec,"v",slots)
        job["prompt"]="船夫的声线参考@音频1，河神音色参考@音频2。"
        with self.assertRaisesRegex(ValueError,"实绑"):gate.checklist(spec,"v",slots)

    def test_repeat_and_scripted_repeat(self):
        body=self.body+"她又说「等我。」"
        self.assertRaisesRegex(ValueError,"重复",self.check,None,body)
        self.job["beats"]*=2
        self.row["coverage"][0]["beats"]=2
        self.check(body=body)

    def test_extra_voice(self):
        self.assertRaisesRegex(ValueError,"跟读",self.check,None,self.body.replace("不跟读","开口跟读"))
        self.assertRaisesRegex(ValueError,"台词",self.check,None,self.body+"老周说「快走。」")
        self.assertRaisesRegex(ValueError,"跟读",self.check,None,self.body.replace("不跟读","不由自主地跟读"))
        self.assertRaisesRegex(ValueError,"台词",self.check,None,self.body+"老周：「慢一点。」")
        self.check(body=self.body+"门外木牌写着“慢一点”。")

    def test_named_speaker_and_source(self):
        self.assertRaisesRegex(ValueError,"发声人",self.check,None,self.body.replace("她说","老周说"))
        body=self.body.replace("她说","阿岚画外音说")
        self.assertRaisesRegex(ValueError,"画外",self.check,None,body)
        self.job["beats"][0].update(mouth="画外")
        self.check(body=body)
        self.job["beats"][0].update(speaker="岚成年")
        gate.check("take",dict(self.job,prompt=self.head+body),self.jobs,self.dec,body,{"岚成年":{"actor":"阿岚"}})

    def test_two_actors_can_face_each_other(self):
        self.check(body=self.body+"对面的老周目光向左。禁止任何人坐在后凳上。")
        self.assertRaisesRegex(ValueError,"视线",self.check,None,self.body+"阿岚目光向左。")

    def test_weak_or_negative_evidence(self):
        spec=dict(version="id",model="m",slots={},shots=["院门合上。","窗边亮起灯。"])
        result=dict(spec,continuity="门响接亮灯",shots=[dict(excerpt="院门",finding="确认门扇落闩"),
                                                     dict(excerpt="亮起灯",finding="灯在同侧")])
        gate.audit_result(spec,result,conductor.observations)
        for patch in [dict(excerpt="。"),dict(finding="…"),dict(finding="未通过"),dict(finding="灯在同侧")]:
            change=deepcopy(result)
            change["shots"][0].update(patch)
            self.assertRaises(ValueError,gate.audit_result,spec,change,conductor.observations)

    def test_explicit_shot_boundaries_do_not_need_times(self):
        text="镜头1| 旧伞翻面。\n白布绷紧。\n2｜桌上碗底透出蓝印。"
        self.assertEqual(gate.split_shots(text),["旧伞翻面。\n白布绷紧。","桌上碗底透出蓝印。"])
        plain="旧伞翻面。\n白布绷紧。"
        self.assertEqual(gate.split_shots(plain),[plain])
        self.assertEqual(gate.split_shots("镜1｜0–2秒 旧伞。\n镜2｜2–4秒 蓝印。"),["旧伞。","蓝印。"])
        self.assertTrue(list(gate.promptcheck.shot_gaps("镜头1| 旧伞。\n2｜")))
        self.assertFalse(list(gate.promptcheck.shot_gaps(text)))

    def test_untimed_referenced_shot_has_its_own_action(self):
        first=self.body.replace("0–5秒 ","")
        self.job["beats"].append(dict(action=1))
        self.row["coverage"].append(dict(beats=1))
        self.row["landmarks"]=[dict(shot=2,cue="空凳翻倒")]
        self.row["action"]="画左阿岚看向空凳。空凳翻倒。"
        self.check(body=first+"\n镜2｜空凳翻倒。")
        self.assertRaisesRegex(ValueError,"关键动作",self.check,None,
                               first+"空凳翻倒。\n镜2｜桌面只剩水渍。")
        self.assertRaisesRegex(ValueError,"错镜",self.check,None,
                               first+"\n镜2｜空凳翻倒。老周再说「等我。」")

    def test_silent_other_shot(self):
        self.row["coverage"].append(dict(beats=1))
        self.job["beats"].append(dict(action=2))
        self.assertRaisesRegex(ValueError,"错镜",self.check,None,self.body+"\n镜2｜5–7秒 老周又说「等我。」")

    def test_scope_and_legacy_model(self):
        self.assertRaisesRegex(ValueError,"模型",gate.model_check,"take",self.dec,"new")
        self.dec["scope"].clear()
        self.assertRaisesRegex(ValueError,"模型",gate.model_check,"take",self.dec,"new","old")
        self.row["video_model"]="new"
        gate.model_check("take",self.dec,"new","old")

    def test_review_must_show_selected_action(self):
        spec=dict(version="v",model="cam",slots={},shots=["街边的纸箱，猫抬爪，纸角折下。"],
                  action_quotes={"1":"猫抬爪，纸角折下"})
        def submit(text,why,**flags):
            row=dict(excerpt=text,finding=why,**flags)
            result=dict(version="v",model="cam",slots={},shots=[row],continuity="地面反光向左延续")
            gate.audit_result(spec,result,conductor.observations)
        cue="猫抬爪，纸角折下"
        submit(cue,"爪尖压弯了箱盖，旁边的纸条写着「不通过」。")
        with self.assertRaisesRegex(ValueError,"指定动作"):
            submit("街边的纸箱","固定镜头能看清地点")
        for line in ("不通过：动作方向反了","结论：需返修，纸盒没动","归属错了，退回修改。","Reject: no contact"):
            with self.assertRaisesRegex(ValueError,"reopen"):
                submit(cue,line)
        with self.assertRaisesRegex(ValueError,"reopen"):
            submit(cue,"猫还未碰到纸角",accept=False)

    def test_stale_and_empty(self):
        spec=dict(version="rev2",model="fixed-v1",slots={"@图片1":dict(asset="a")},shots=[self.body])
        good=dict(version="rev2",model="fixed-v1",slots={"@图片1":"a"},continuity="桌灯与窗同一半轴",
                  shots=[dict(excerpt="看向空凳",finding="画左角色视线落在桌后")])
        gate.audit_result(spec,good,conductor.observations)
        for bad in [dict(version="rev1"),dict(model="new"),dict(slots={"@图片1":"b"}),
                    dict(shots=[]),dict(continuity="通过"),dict(shots=[dict(excerpt="离开",finding="人在门口")])]:
            self.assertRaises(ValueError,gate.audit_result,spec,dict(good,**bad),conductor.observations)


class Handoff(TestCase):
    setUp=fixture.Direction.setUp
    do=fixture.Direction.do
    send=fixture.Direction.send
    start=fixture.Direction.start
    first=fixture.Direction.first
    review=fixture.Direction.review
    approve=fixture.Direction.approve

    def prepare(self,keys):
        p=self.approve(self.review())
        for key in keys:
            self.shots["shots"][key]=deepcopy(self.shots["shots"]["v"])
            self.plan["jobs"][key]=dict(kind="video",route="cam",seconds=8,native=False,handles=[0,0],
                    beats=[dict(action=6,hold=2)],prompt="【逐镜演绎】\n镜1｜0–8秒 镜头沿街下行。")
        self.plan["adapters"]={"cam":dict(driver="agent",kind="video",model="offline",
                                         mode="text",native=False,durations=[8])}
        return self.send(self.send(p,self.shots),dict(plan=self.plan))

    def test_rework_tracks_beats_and_duplicate_cuts(self):
        old={"a":dict(action="风来。旗落。"),"b":dict(action="风来。旗落。")}
        self.assertEqual(conductor.follow_action("a",old,{"b":old["b"]}),[])
        self.assertEqual(conductor.follow_action("a",old,{"x":dict(action="风来。"),"y":dict(action="旗落。")}),["x","y"])
        self.assertEqual(conductor.follow_action("a",old,{"x":old["a"],"a":dict(action="雨停。")}),["x"])
        old["a"]["story_beats"]=[dict(id=n) for n in (1,2)]
        new={"a":dict(story_beats=[dict(id=3)]),"x":dict(story_beats=[dict(id=2)]),"y":dict(story_beats=[dict(id=1)])}
        self.assertEqual(conductor.follow_action("a",old,new),["x","y"])
        for bad in ({"a":["x","x"]},{"a":["lost"]},{"lost":[]},{"a":"x"}):
            with self.assertRaisesRegex(ValueError,"rework_map"):
                conductor.check_note_map(bad,{"a":"灯光变暗"},new)

    def test_rework_across_shot_rename_and_second_return(self):
        p=self.prepare(["v"])
        one="脚步先停，车轮后动"
        two="保留窗下的蓝伞"
        q=self.do("reopen",ticket=p["ticket"],target="shots",reason=one)
        self.shots["shots"]["alt"]=self.shots["shots"].pop("v")
        self.plan["jobs"]["alt"]=self.plan["jobs"].pop("v")
        q=self.send(q,self.shots)
        self.assertEqual(self.do("next")["revision_notes"],{"alt":one})
        q=self.send(q,dict(plan=self.plan))
        self.assertEqual(q["rework_reason"],one)
        q=self.do("reopen",ticket=q["ticket"],target="plan",reason=two)
        q=self.send(q,dict(plan=self.plan))
        self.assertEqual(q["rework_reason"],one+"\n"+two)
        self.assertNotIn(one,q["job"]["prompt"])
        self.assertEqual(q["remaining"],0)
        self.assertEqual(fixture.preflight(self,q)["task"],"authorize")

    def test_rework_follows_one_job(self):
        p=self.prepare(["v"])
        why="前景的货车应在行人停步后才起动"
        q=self.do("reopen",ticket=p["ticket"],target="plan",reason=why)
        self.assertEqual(q["task"],"plan")
        self.assertEqual(q["rework"],dict(target="plan",reason=why,key="v",model="offline",
                                           prior_shots=p["preflight"]["shots"]))
        self.assertEqual(self.do("next")["rework"],q["rework"])
        self.plan["jobs"]["v"]["prompt"]+="行人停步，货车才起动。"
        q=self.send(q,dict(plan=self.plan))
        self.assertNotIn("rework",q)
        self.assertEqual(q["rework_reason"],why)
        self.assertNotIn(why,q["job"]["prompt"])
        self.assertEqual(q["remaining"],0)
        self.assertRaises(ValueError,self.send,p,{})
        a=fixture.preflight(self,q)
        self.assertEqual(a["task"],"authorize")
        self.assertNotIn("rework_reason",a)
        self.assertNotIn("rework_reason",self.do("next"))

    def test_opening_passed_plan_invalidates_reused_review(self):
        q=fixture.preflight(self,self.prepare(["v"]))
        q=self.do("reopen",ticket=q["ticket"],target="plan",reason="重新确认地标方位")
        q=self.send(q,dict(plan=self.plan))
        self.assertEqual((q["task"],q["remaining"]),("preflight",0))

    def test_failure_needs_new_review_and_new_authorization(self):
        p=self.prepare(["v"])
        version=p["preflight"]["version"]
        q=fixture.preflight(self,p)
        claim=self.do("confirm",ticket=q["ticket"],evidence="离线模拟")
        self.assertEqual(self.send(claim,{})["task"],"host_job")
        self.do("resolve",key="v",no_order=True,evidence="离线终止，无外部调用")
        q=self.send(self.do("next"),dict(reason="模拟失败后重置"))
        self.assertEqual((q["task"],q["remaining"]),("preflight",0))
        self.assertNotEqual(version,q["preflight"]["version"])
        self.assertRaises(ValueError,self.send,p,{})
        self.assertEqual(fixture.preflight(self,q)["task"],"authorize")

    def test_group_does_not_skip_second_review(self):
        p=fixture.preflight(self,self.prepare(["v","w"]))
        claim=self.do("confirm",ticket=p["ticket"],count=2,keys=["v","w"],evidence="离线模拟")
        self.assertEqual(self.send(claim,{})["task"],"host_job")
        q=self.do("next")
        self.assertNotEqual(q["key"],p["key"])
        self.assertEqual((q["task"],q["remaining"]),("preflight",1))
        self.assertRaises(ValueError,self.send,q,{})
        self.assertEqual(self.do("next")["ticket"],q["ticket"])
        self.assertEqual(fixture.preflight(self,q)["task"],"claim")
