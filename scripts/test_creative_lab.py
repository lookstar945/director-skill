"""Offline comparisons with real managed handoffs, checked before authorization."""
from datetime import date
from pathlib import Path
import json
from unittest import TestCase

import creative_lab as lab
import take_review
import conductor
import director_worker
import test_conductor as fixture


class CreativeLab(TestCase):
    setUp = fixture.Direction.setUp
    send = fixture.Direction.send
    do = fixture.Direction.do

    def test_all_pairs_only_change_one_passage(self):
        self.assertEqual(set(lab.library()), set(
            "对攻 变身 破坏 转场 异能 画风 运镜 MV 追速 表演 喜剧 产品 教程 图解 纪实 静帧".split()))
        for key, case in lab.library().items():
            with self.subTest(topic=key):
                pair=lab.study(key)
                a,b=pair["prompts"].values()
                self.assertEqual(a.replace(case["A"],"<var>"), b.replace(case["B"],"<var>"))
                self.assertNotEqual(a,b)
                self.assertEqual(a.count(case["A"]),1)
                self.assertEqual(b.count(case["B"]),1)
                self.assertNotIn("{cue}",a+b)
                self.assertNotIn(case["judge"],a+b)

    def test_gallery_embeds_current_compiled_text(self):
        page = lab.gallery()
        self.assertNotIn("__STUDIES__", page)
        for key in lab.library():
            for s in lab.study(key)["prompts"].values():
                self.assertIn(json.dumps(s,ensure_ascii=False), page)

    def test_scope_to_exact_performance_and_preflight(self):
        p=self.do("begin",brief="风把一只铁鱼吹出水面，带一点舞的感觉")
        excerpt="蓝漆移到帆尖，后半截鳃片还卡在鱼身"
        sources=[dict(kind="本机复盘",source="离线样本",seen=date.today().isoformat(),
                      lesson="用旧色标出关节")]
        p=self.send(p,dict(fixture.draft("scope"),craft=["变身","MV"],observations=sources))
        self.assertIn("action-sequence",p["guides"])
        self.assertIn("visual-flow",p["guides"])
        self.assertEqual(p["lab"]["sources"],sources)
        self.assertIn("explore",p["lab"])
        self.assertEqual(set(p["lab"]["techniques"]),{"变身","MV"})
        self.assertEqual(set(p["lab"]["techniques"]["变身"]),{"challenge"})
        draft=dict(原稿与修订="保留风，省略出海",剧本=excerpt,context=dict(mode="无时地人物",reason="虚构机械"),
                   pitch=dict(moment=excerpt,alternate="整座桥折成船",why="同一细节能看清变化"))
        bad=dict(draft,pitch=dict(draft["pitch"],moment="旧形消失"))
        with self.assertRaisesRegex(ValueError,"选定画面"):
            self.send(p,bad)
        p=self.send(p,draft)
        self.assertEqual(p["lab"]["moment"],excerpt)
        self.assertEqual(set(p["lab"]["techniques"]["变身"]),{"asset"})
        p=self.send(p,dict(画风="机械",光色="蓝漆",构图="湿鳃近景",assets={}))
        self.assertEqual(p["task"],"shots")
        req=json.loads(director_worker.request(p).split("\n",1)[1])
        self.assertIn("judge",req["task"]["lab"]["techniques"]["MV"])
        self.assertNotIn(draft["pitch"]["alternate"],json.dumps(req,ensure_ascii=False))
        self.assertEqual(p["decisions"]["story"]["pitch"],draft["pitch"])
        self.assertEqual(json.dumps(req,ensure_ascii=False).count("用旧色标出关节"),1)
        row=dict(action=excerpt,camera="侧面跟进",continuity="旧蓝漆",refs=[],
                 landmarks=[dict(shot=1,cue="蓝漆移到帆尖"),dict(shot=1,cue="还卡在鱼身")])
        p=self.send(p,dict(排时与声音="八秒，无乐",镜间承接="接鱼尾",shots={"v":row}))
        self.assertEqual(p["task"],"plan")
        prompts=["【逐镜演绎】\n镜1｜0–4秒 "+excerpt+"。\n镜2｜4–8秒 吃满风后抬起。"]
        for text,valid in [(prompts[0].replace("还卡在鱼身","张开"),False),
                           (prompts[0].replace(excerpt,"还卡在鱼身，蓝漆移到帆尖"),False),
                           (prompts[0].replace("还卡在鱼身","").replace("吃满风","还卡在鱼身，吃满风"),False),
                           (prompts[0].replace("还卡在鱼身","不要出现还卡在鱼身"),False),
                           (prompts[0],True)]:
            plan=dict(version=1,adapters={"cam":dict(driver="agent",kind="video",model="offline",
                         mode="text",native=False,durations=[8])},jobs={"v":dict(kind="video",route="cam",
                         seconds=8,native=False,handles=[0,0],beats=[dict(action=3,hold=1)]*2,prompt=text)})
            if not valid:
                with self.assertRaisesRegex(ValueError,"关键动作"):
                    self.send(p,dict(plan=plan))
                continue
            q=self.send(p,dict(plan=plan))
            self.assertEqual(q["task"],"preflight")
            self.assertEqual(q["job"]["prompt"],text)
            self.assertEqual(q["preflight"]["action_quotes"],{"1":excerpt})
            self.assertEqual(set(q["lab"]["techniques"]["变身"]),{"judge"})
            self.assertEqual(q["remaining"],0)
            self.assertEqual(fixture.preflight(self,q)["task"],"authorize")

    def test_reveal_uses_performed_time(self):
        stage=dict(light="侧光",move="绕入",choice="松手",min_read=1)
        row=dict(action="铜门。指针停下。缺口露出。松手。密室打开。",
                 effect=dict(form="铜门",lead="指针停下",signal="缺口露出",tail="密室打开",staging=stage))
        body="镜1｜0–2秒 铜门，指针停下。心声：“密室打开。”\n镜2｜2–4秒 侧光，绕入，缺口露出，松手，密室打开。"
        def check(text):
            conductor.check_cues("v",row,dict(prompt=text,kind="video",seconds=4),{"v":text})
        check(body)
        with self.assertRaisesRegex(ValueError,"choice"):
            check(body.replace("松手","旁白：“松手”"))
        with self.assertRaisesRegex(ValueError,"tail"):
            check(body.replace("松手，密室打开","松手"))

    def test_landmark_pair(self):
        cue="木板跷起"
        mark=dict(shot=1,cue=cue)
        row=dict(action="灰兔用力一蹬，木板跷起，栗鼠飞过树根。",landmarks=[mark])
        def check(text):
            lab.check_landmarks("v",row,[text])
        check(row["action"])
        with self.assertRaisesRegex(ValueError,"互换"):
            check("近景，栗鼠用力一蹬，木板跷起，灰兔飞过树根。")
        mark["between"]=["灰兔","栗鼠"]
        lab.check_landmarks("v",row)
        sample="逆光。灰兔伸腿，木板跷起，栗鼠往上跳。"
        lo,hi=lab.check_landmarks("v",row,[sample])[1]
        self.assertEqual(sample[lo:hi],"灰兔伸腿，木板跷起，栗鼠")
        check("两只并排。灰兔后腿发力，木板跷起，栗鼠翻上树杈。")
        for text in ("灰兔和栗鼠同框。栗鼠蹬地，木板跷起，灰兔腾空。",
                     "灰兔跳下，木板跷起。","木板跷起，栗鼠起跳。"):
            with self.assertRaisesRegex(ValueError,"归属"):
                check(text)
        for bad in (["灰兔","灰兔"],["灰兔","兔"],None,"灰兔"):
            mark["between"]=bad
            with self.assertRaisesRegex(ValueError,"between"):
                lab.check_landmarks("v",row)

    def test_exclusions_with_subject(self):
        cue="挥动木槌"
        for prefix,suffix in [("不要出现烟花、转身和",""),("全程不出现",""),
                              ("没有发生",""),("删掉铁匠","的镜头"),("不要让铁匠","")]:
            text=prefix+cue+suffix
            self.assertEqual(lab.action_pos(text,cue),-1)
            self.assertEqual(lab.action_pos(text+"。"+cue,cue),len(text)+1)
        for lead in ("不要漏掉","别删掉铁匠","不要让观众错过","避免漏掉","不要忽略","避免强光，","不要烟雾，仍要"):
            self.assertEqual(lab.action_pos(lead+cue+"的动作",cue),len(lead))

    def test_failed_action_does_not_complete_beat(self):
        cue="推开木门"
        for prefix in ("他始终没有","她险些","两人没能","差点就"):
            failed=prefix+cue+"。"
            self.assertEqual(lab.action_pos(failed,cue),-1)
            self.assertEqual(lab.action_pos(failed+cue,cue),len(failed))
        for prefix in ("并非没有","不是没能","她没有犹豫就"):
            self.assertEqual(lab.action_pos(prefix+cue,cue),len(prefix))
        self.assertEqual(lab.action_pos("她未能推开木门","未能推开木门"),1)
        row={"landmarks":[dict(cue=cue,shot=1)]}
        self.assertEqual(take_review.quoted_cues(row,["字卡“推开木门”。推开“禁止进入”木门。"],{}),[cue])

    def test_landmark_in_this_shot(self):
        cue="摘下兜帽"
        for text in ("别把抬手拍成摘下兜帽","镜头开始前已摘下兜帽","像是摘下兜帽，实际只掀开边角",
                     "摘下兜帽的动作留给下一镜","不要删掉抬手但他没能摘下兜帽","差一点就摘下兜帽"):
            self.assertLess(lab.action_pos(text,cue),0)
        for text in ("不要删掉摘下兜帽","摘下兜帽时把动作留给下一镜的人模仿","切到下一镜前摘下兜帽",
                     "不能错过摘下兜帽","像是摘下兜帽，实际只掀开边角。再拍摘下兜帽"):
            self.assertEqual(lab.action_pos(text,cue),text.rfind(cue))

    def test_quoted_action(self):
        cue="木船横过门槛"
        row={"landmarks":[dict(cue=cue,shot=1)]}
        sign="木牌上写着“"+cue+"”。"
        self.assertEqual(take_review.quoted_cues(row,[sign],{}),[cue])
        self.assertFalse(take_review.quoted_cues(row,[sign+cue],{}))
        for speech in ("心声：“"+cue+"”","甲："+cue,"<d>"+cue+"</d>"):
            job={"beats":[dict(line=cue,speaker="甲")]}
            self.assertNotIn(cue,take_review.visible_action(speech,job))
            self.assertIn(cue,take_review.visible_action(speech+"。"+cue,job))
        self.assertEqual(lab.action_pos("不要转身，转身","转身"),5)
        self.assertEqual(lab.action_pos("不要转身","不要转身"),0)

    def test_faithful_tutorial_without_fiction_or_unused_asset_classes(self):
        p=self.do("begin",brief="原样演示纸角对齐，静音",adaptation="faithful",music_policy="off")
        p=self.send(p,dict(fixture.draft("scope"),craft=["教程","图解"]))
        self.assertEqual(p["required"],["原稿与修订","剧本"])
        self.assertNotIn("visual-flow",p["guides"])
        self.assertIn("原始证据",p["instructions"])
        p=self.send(p,dict(原稿与修订="照做",剧本="纸角落在中心",
                          context=dict(mode="无时地人物",reason="只见纸张和折痕")))
        self.assertEqual(p["required"],["画风","光色","构图"])
        p=self.send(p,dict(画风="实录",光色="白",构图="俯视",assets={}))
        self.assertEqual(p["task"],"shots")
        self.assertIn("关键过程",p["instructions"])
        self.assertEqual(p["music_policy"],"off")

    def test_fact_routing_does_not_suppress_explicit_visual_crossover(self):
        p=self.do("begin",brief="水杯操作演示之后进入水世界")
        p=self.send(p,dict(fixture.draft("scope"),craft=["产品","转场"]))
        self.assertIn("visual-flow",p["guides"])
        self.assertIn("实证与示意",p["instructions"])
        p=self.send(p,dict(fixture.draft("story"),craft=["教程"]))
        self.assertNotIn("visual-flow",p["guides"])
        self.assertNotIn("visual-remix",p["guides"])

    def test_no_demo_props_in_other_projects(self):
        wf=dict(prompt_version=2,until="film",decisions={"scope":{"craft":list(lab.library())}})
        for task, fields in lab.FIELDS.items():
            out=lab.direction(wf,task,{})
            self.assertEqual(set(out["techniques"]),set(lab.library()))
            for k,card in out["techniques"].items():
                self.assertEqual(set(card),set(fields))
                self.assertTrue(all(isinstance(t,str) and t.strip() for t in card.values()))
                for word in ("摆锤","两具机关","五个空间","铜兔","盐田","面包尖"):
                    self.assertNotIn(word,str(card))

    def test_one_off_technique_reaches_worker_without_duplicate_or_leaked_notes(self):
        p=self.do("begin",brief="把丝线织成一部没有人物的天气预报")
        card=dict(challenge="观众怎么认出季节",asset="四种不同粗细的线",
                  move="潮线织入经线",judge="湿区扩大了吗",fix="先去掉边框")
        self.assertIn("experiment",p["instructions"])
        p=self.send(p,dict(fixture.draft("scope"),craft=["图解","静帧"],experiment=card))
        self.assertEqual(p["lab"]["experiment"],{k:card[k] for k in ("move","challenge")})
        for candidate in (None,fixture.draft("story")):
            raw=director_worker.request(p,candidate)
            self.assertEqual(raw.count(card["move"]),1)
            self.assertNotIn(card["asset"],raw)
        self.assertNotIn("action-sequence",p["guides"])
        p=self.send(p,dict(fixture.draft("story"),craft=["图解"]))
        self.assertEqual(p["lab"]["experiment"],{k:card[k] for k in ("move","asset")})
        for candidate in (None,fixture.draft("design")):
            raw=director_worker.request(p,candidate)
            self.assertEqual(raw.count(card["move"]),1)
            self.assertNotIn(card["challenge"],raw)
        self.assertEqual(set(p["lab"]["techniques"]),{"图解"})
        p=self.send(p,dict(画风="织物",光色="反射",构图="俯视",assets={}))
        self.assertEqual(p["task"],"shots")
        self.assertEqual(p["lab"]["experiment"],{k:card[k] for k in ("move","judge")})
        raw=director_worker.request(p)
        for field, text in card.items():
            self.assertEqual(raw.count(text),int(field in ("move","judge")))
        self.assertEqual(p["decisions"]["scope"]["experiment"],card)
        row=dict(action=card["move"],camera="俯拍",continuity="织纹",refs=[])
        p=self.send(p,dict(排时与声音="八秒无声",镜间承接="织纹",shots={"v":row}))
        self.assertEqual(p["task"],"plan")
        self.assertEqual(p["lab"]["experiment"],{"move":card["move"]})

    def test_minimal_technique_override_clear_and_validation(self):
        card=dict(move="白色随每一次呼气退去",judge="能找到白色的边界吗")
        lab.check_selection(dict(experiment=card),"scope")
        wf=dict(prompt_version=2,until="film",decisions={"scope":dict(experiment=card)})
        for task in lab.FIELDS:
            out=lab.direction(wf,task,{})
            self.assertTrue(out["experiment"])
            self.assertNotIn("experiment",lab.direction(wf,task,{"experiment":{}}))
        self.assertEqual(lab.direction(wf,"authorize",{}),{})
        update=dict(card,move="影子起立",asset="软灯罩")
        for task in ("design","bases"):
            self.assertEqual(lab.direction(wf,task,dict(experiment=update))["experiment"],
                             dict(move="影子起立",asset="软灯罩"))
        self.assertEqual(lab.direction(wf,"edit",{"experiment":dict(card,judge="只看水位")})
                         ["experiment"],{"judge":"只看水位"})
        lab.check_selection(dict(experiment={}),"story")
        for bad in (None,{},[],dict(move="a"),dict(card,asset=" "),dict(card,order=True)):
            with self.assertRaisesRegex(ValueError,"自拟拍法"):
                lab.check_selection(dict(experiment=bad),"scope")
        p=self.do("begin",brief="空房间")
        p=self.send(p,dict(fixture.draft("scope"),experiment=card))
        p=self.send(p,dict(fixture.draft("story"),experiment={}))
        self.assertNotIn(card["move"],director_worker.request(p))

    def test_recall_distinguishes_versions(self):
        d=self.base/"a"
        d.mkdir()
        def rec(sig,note):
            return dict(signature=sig,note=note,phase="rejected",duration=7,sha256="mock")
        data=dict(records=dict(v=rec("now","帆被遮住")),history=[["v",rec("old","帆丢失")]],
                  plan=dict(jobs=dict(v=dict(kind="video",route="x",prompt="帆动",refs={"@图片1":"abc"})),
                            adapters=dict(x=dict(model="new"))))
        (d/"director.json").write_text(json.dumps(data),encoding="utf-8")
        before=(d/"director.json").read_bytes()
        result=lab.recall(self.base,["帆"])
        self.assertEqual(result["matches"],2)
        self.assertFalse(result["results"][1]["prompt_excerpt"])
        self.assertEqual(lab.recall(self.base,["帆"],"new")["matches"],1)
        self.assertEqual(before,(d/"director.json").read_bytes())

    def test_no_implicit_scope(self):
        for args in (dict(adaptation="faithful"),dict(until="assets"),dict(prompt_version=1)):
            wf=dict(until="film",decisions={},prompt_version=2,adaptation="creative")
            wf.update(args)
            self.assertEqual(lab.direction(wf,"story",{}),{})
        with self.assertRaises(ValueError):
            lab.check_selection(dict(craft=["claim"]),"scope")
        with self.assertRaises(ValueError):
            lab.check_selection(dict(observations=[dict(kind="官方",seen="2025-01-01",lesson="x",
                                                         source="file:///path")]),"scope")
        with self.assertRaisesRegex(ValueError,"逆序"):
            lab.check_landmarks("v",dict(action="abc",landmarks=[dict(shot=2,cue="a"),dict(shot=1,cue="b")]))
