"""Offline director regression cases. Only marker files in TemporaryDirectory."""
from copy import deepcopy
from unittest import TestCase
from types import SimpleNamespace

import conductor
import test_conductor as fixture
import visual_gate as gate


class Handoffs(TestCase):
    def setUp(self):
        fixture.Direction.setUp(self)
        self.plan["adapters"]={"builtin":dict(driver="agent",kind="image",model="offline",images=5)}
    do = fixture.Direction.do
    start = fixture.Direction.start
    first = fixture.Direction.first
    send = fixture.Direction.send
    review = fixture.Direction.review
    approve = fixture.Direction.approve

    def result(self, p):
        return dict(accept=True, note="离线模拟", sha256=p["record"]["sha256"],
                    observed={k:"模拟观察" for k in p["observed"]})

    def test_review_and_restricted_detail(self):
        p = self.review()
        result = self.result(p)
        for bad in [None, {}, {"全部":"模拟"}, {"灯纹":"待验"}]:
            self.assertRaises(ValueError, self.send, p, dict(result, usable_for=bad))
        p = self.approve(p)
        row = self.shots["shots"]["v"]
        row["refs"] = ["street"]
        for uses in [{}, {"street":[]}, {"street":["灯纹"]}, {"street":["布局","灯纹"]}]:
            row["uses"] = uses
            self.assertRaises(ValueError, self.send, p, self.shots)
        row["uses"] = {"street":["布局"]}
        row["recheck"] = {"street":{"sha256":p["approved"]["street"]["sha256"],
                                   "usable_for":{"布局":"试图改写现有权限"}}}
        self.assertRaises(ValueError, self.send, p, self.shots)
        del row["recheck"]
        self.assertEqual(self.send(p, self.shots)["task"],"plan")

    def test_legacy_use_is_version_specific(self):
        records = {"guard":dict(phase="approved",sha256="a"*64)}
        row = {"uses":{"guard":["全身"]}}
        def validate():
            gate.check_uses("v",row,{"guard"},records,conductor.observations)
        self.assertRaises(ValueError,validate)
        row["recheck"] = {"guard":{"sha256":"a"*64,"usable_for":{"全身":"空领到双足均在画内"}}}
        validate()
        records["guard"]["sha256"]="b"*64
        self.assertRaises(ValueError,validate)

    def test_story_and_compiled_prompt(self):
        p = self.send(self.start(),fixture.draft("scope"))
        story = dict(fixture.draft("story"),anchors={"assets":{"street":{"门":"右门有铜环"}}})
        self.assertRaisesRegex(ValueError,"原句",self.send,p,story)
        story["剧本"]+="右门有铜环"
        p = self.send(p,story)
        self.assertRaisesRegex(ValueError,"丢失",self.send,p,self.design)
        self.asset.update(design="右门有铜环",source="generate")
        p = self.send(p,self.design)
        self.plan["jobs"]["street"]=dict(self.item,kind="image",route="builtin",prompt="左门有铜环",reason="geography")
        self.assertRaisesRegex(ValueError,"丢失",self.send,p,dict(plan=self.plan))
        self.plan["jobs"]["street"]["prompt"]="右门有铜环"
        self.assertEqual(self.send(p,dict(plan=self.plan))["task"],"authorize")

    def test_shot_anchor_survives_reopen(self):
        p = self.send(self.start(),fixture.draft("scope"))
        story = dict(fixture.draft("story"),anchors={"shots":{"v":{"敲门":"右手轻叩"}}})
        story["剧本"] += "右手轻叩"
        p = self.send(self.send(p,story),self.design)
        p = self.approve(self.send(self.send(p,dict(plan=self.plan)),{}))
        self.assertRaisesRegex(ValueError,"敲门",self.send,p,self.shots)
        self.shots["shots"]["v"]["action"]="右手轻叩"
        p = self.send(p,self.shots)
        p = self.do("reopen",ticket=p["ticket"],target="shots",reason="复排")
        self.shots["shots"]["v"]["action"]="左手轻叩"
        self.assertRaisesRegex(ValueError,"敲门",self.send,p,self.shots)

    def test_group_variation_and_evidence(self):
        p = self.first(until="assets")
        for key, spot in [("street","左侧补木"),("lane","右侧补木")]:
            a = deepcopy(self.asset)
            a.update(subject=key if key!="street" else "主街",design="木窗 "+spot,
                     ensemble=dict(group="街巷",shared="木窗",distinct=spot))
            self.design["assets"][key]=a
            src = self.base/(key+".marker")
            src.write_bytes(key.encode())
            a["source"].update(file=src.name,sha256=fixture.d.sha(src))
            self.plan["jobs"][key]=dict(role="scene",subject=a["subject"],kind="image",file=src.name)
        bad=deepcopy(self.design)
        bad["assets"]["lane"]["ensemble"]["distinct"]="左侧补木"
        self.assertRaisesRegex(ValueError,"差异重复",self.send,p,bad)
        p = self.send(self.send(p,self.design),dict(plan=self.plan))
        for i in range(2):
            p = self.send(p,{})
            res = dict(self.result(p),usable_for={"布局":"门窗位置可见"})
            self.assertRaises(ValueError,self.send,p,res)
            res["checks_seen"]={"共同制式":"窗框均由木条榫接","个体差异":p["key"]+"的补片可辨"}
            if i:
                self.assertIn("peers",p)
                self.assertRaises(ValueError,self.send,p,res)
                res["peer_seen"]={k:"补片分处相反两边" for k in p["peers"]}
                other=next(iter(p["peers"].values()))["sha256"]
                self.assertRaisesRegex(ValueError,"相同的文件",conductor.media_result,fixture.d,None,None,
                                        dict(p,record=dict(sha256=other)),res)
            p=self.send(p,res)
        self.assertEqual(p["task"],"done")

    def test_batch_cannot_spend_on_neighbor(self):
        p=self.first(until="assets")
        for k in ("street","other","last"):
            item = dict(self.item,subject="主街" if k=="street" else k)
            self.design["assets"][k]=dict(item,source="generate",design="街景")
            self.plan["jobs"][k]=dict(item,kind="image",route="builtin",prompt="测试",reason="geography")
        self.design["prefer"]=["last"]
        p=self.send(self.send(p,self.design),dict(plan=self.plan))
        self.assertEqual(p["key"],"last")
        for keys in [["last"],["last","last"],["last","missing"],["street","other"]]:
            self.assertRaises(ValueError,self.do,"confirm",ticket=p["ticket"],evidence="模拟",keys=keys,count=2)
        p=self.do("confirm",ticket=p["ticket"],evidence="模拟",count=2,keys=["last","other"])
        h=self.send(p,{})["host_job"]
        self.do("attach",key="last",ticket=h["ticket"],file=self.source.name,used={})
        p=self.do("next")
        p=self.send(p,dict(accept=False,note="需要换版",sha256=p["record"]["sha256"]))
        self.assertEqual((p["task"],p["key"],p["grant_keys"]),("claim","other",["other"]))

    def test_only_bad_branch_blocks(self):
        assets={"kit":{}, "guard":{"uses":{"kit":["特写"]}}, "other":{}}
        wf=dict(remaining=0,decisions={"design":{"assets":assets}},visual_steps=["design"])
        jobs={k:dict(kind="image",route="host",refs={}) for k in assets}
        jobs["guard"]["refs"]={"@图片1":"kit"}
        records={k:dict(phase="pending") for k in assets}
        records["kit"].update(phase="approved",usable_for={"全身":"全套"})
        pr=SimpleNamespace(order=list(assets), db={"workflow":wf},records=records,jobs=jobs,watch_wait={},
             profiles={"host":{"driver":"agent"}},blocked=lambda k:[],replay_blocked=lambda k:False)
        self.assertEqual(conductor.media_task(pr,assets),("claim","other",{}))
        records["other"]["phase"]="approved"
        task,_,stops = conductor.media_task(pr,assets)
        self.assertEqual(task,"blocked")
        self.assertIn("特写",stops["guard"]["reason"])
        assets["guard"]["uses"]["kit"]=["全身"]
        self.assertEqual(conductor.media_task(pr,assets),("claim","guard",{}))

    def test_sightline_and_time(self):
        slit=[1.30,.55,.45,1.05,.98,1.65,.11,.84,.30]
        gate.visibility("街", [dict(point="眼窝",slit=slit),dict(point="平台",view=[2.45,1.85,94])])
        for case in [dict(view=[1.7,1.85,94]),dict(view=[1,1,180]),dict(view=[1,1,float("nan")]),
                     dict(slit=slit[:-1]+[.5]),dict(slit=slit[:4]+[1.1]+slit[5:])]:
            self.assertRaises(ValueError,gate.visibility,"街",[dict(case,point="遮挡")])
        self.asset["visibility"]=[dict(point="下阶后",view=[1.70,1.85,94])]
        self.assertRaisesRegex(ValueError,"半视场",self.send,self.first(),self.design)

    def test_legacy_consumer_cannot_bypass_fresh_limits(self):
        records = {"guard":dict(phase="approved",usable_for={"全身":"空领到鞋尖"})}
        self.assertRaisesRegex(ValueError,"uses",gate.check_uses,"v",{},{"guard"},records,
                               conductor.observations,strict=False,final=True)

    def test_real_derived_job_blocked_before_budget(self):
        self.design["assets"]["variant"]=dict(self.item,design="下雨时的窗台",source="generate",
                                              parent="street",uses={"street":["窗格特写"]})
        self.plan["jobs"]["variant"]=dict(self.item,kind="image",parent="street",stage="rain",
            route="builtin",reason="continuity",prompt="保留@图片1的窗格，雨落在窗台")
        p=self.review()
        self.assertEqual(p["requested_uses"],{"variant":["窗格特写"]})
        p=self.approve(p)
        self.assertEqual(p["task"],"blocked")
        self.assertIn("窗格特写",p["blockers"]["variant"]["reason"])
        self.assertRaises(ValueError,self.do,"confirm",ticket=p["ticket"],evidence="模拟")
        self.assertEqual(self.do("next")["remaining"],0)

    def test_wrong_frame_reference_use(self):
        p=self.approve(self.review())
        self.shots["frames"]={"f":dict(target="v",refs=["street"],purpose="转角",why="视角遮挡",
                                      minimum="一次",uses={"street":["灯纹"]})}
        self.shots["shots"]["v"].update(refs=["f"],uses={"f":["构图"]})
        self.assertRaisesRegex(ValueError,"灯纹",self.send,p,self.shots)

    def test_no_missing_anchor_in_video(self):
        p = self.send(self.start(),fixture.draft("scope"))
        story = dict(fixture.draft("story"),anchors={"shots":{"v":{"叩门":"右手两重一轻"}}})
        story["剧本"] += "右手两重一轻"
        p = self.send(self.send(p,story),self.design)
        p = self.approve(self.send(self.send(p,dict(plan=self.plan)),{}))
        self.shots["shots"]["v"]["action"]="右手两重一轻"
        p = self.send(p,self.shots)
        self.plan["adapters"]["cam"]=dict(driver="agent",kind="video",model="demo",
                                           mode="text",native=False,durations=[8])
        v=self.plan["jobs"]["v"]=dict(kind="video",route="cam",seconds=8,native=False,
                     handles=[0,0],beats=[dict(action=6,hold=2)],
                     prompt="【逐镜演绎】\n镜1｜0–8秒 他举左手拍门。\n【全局约束】\n右手两重一轻")
        self.assertRaisesRegex(ValueError,"叩门",self.send,p,dict(plan=self.plan))
        v["prompt"]="【逐镜演绎】\n镜1｜0–8秒 他站定，右手两重一轻叩门。"
        p=fixture.preflight(self,self.send(p,dict(plan=self.plan)))
        self.assertEqual(p["task"],"authorize")
