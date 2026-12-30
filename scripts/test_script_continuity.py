"""Isolated continuity tests. All files are opaque version markers."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
import conductor
import director
import script_continuity as sc
import story_map
import test_conductor as fixture


class Continuity(TestCase):
    def setUp(self):
        self.rules={
            "袖":dict(role="character",subject="芸",stages={
                "base":dict(cue="右袖完整",refs=["clean"]),
                "破":dict(cue="右袖三角裂口",refs=["torn"]),
                "新":dict(cue="换成短褂",refs=["coat"])}),
            "手":dict(role="character",subject="芸",stages={
                "好":dict(cue="右手灵活"),"伤":dict(cue="右手垂落",blocks=["右手"],forbid=["右手拔剑"])})}
        self.first=dict(id="伤",business={"芸":"摔倒"},expect={"袖":"base","手":"好"},
            change={"袖":"破","手":"伤"},cause="摔倒",need={"clean":"右袖完整"},
            proof="芸右袖完整，右手灵活，摔倒后右袖三角裂口，右手垂落")
        self.second=dict(id="回场",business={"芸":"停步"},expect={"袖":"破","手":"伤"},
            need={"torn":"右袖三角裂口"},proof="芸右袖三角裂口，右手垂落，停步")
        self.events=[self.first,dict(id="空镜",proof="月升"),self.second]
        self.story=dict(context=dict(people={"芸":dict(look="左眉痣")}),entity_states=self.rules,
                        spine=dict(world={"袖":"base","手":"好"},beats=self.events))
        self.assets={v["refs"][0]:dict(role="character",subject="芸",stage=k,design="左眉痣 "+v["cue"])
                     for k,v in self.rules["袖"]["stages"].items()}

    def test_revisit_a_frame_at_both_ends(self):
        from production_plan import compile_plan
        import take_review
        slots={"@图片2":"f","@图片1":"f"}
        p=dict(version=1,jobs={"f":dict(kind="image",role="frame",file="f.png"),
            "v":dict(kind="video",native=False,route="c",seconds=4,handles=[0,0],
                     beats=[dict(action=3,hold=1)],refs=slots,prompt="@图片1 起幅，旗子绕一圈回到 @图片2。")})
        route=dict(kind="video",mode="ends",model="offline",driver="agent",images=2,
                   durations=[4],prompt_format="plain")
        data,graph,_=compile_plan(p,{"c":route})
        self.assertEqual(graph["v"],{"f"})
        self.assertEqual(data["jobs"]["v"]["refs"],slots)
        for cap in (dict(route,mode="reference"),dict(route,images=1),dict(route,total=1)):
            with self.assertRaises(ValueError):compile_plan(p,{"c":cap})
        row=dict(video_mode="ends",uses={"f":["首帧"]})
        job=data["jobs"]["v"]
        args=("v",job,data["jobs"],{"shots":{"shots":{"v":row}},"story":{}},job["prompt"])
        self.assertRaisesRegex(ValueError,"同图首尾",take_review.references,*args)
        row["uses"]["f"].append("末帧")
        take_review.references(*args)
        # The same clean sleeve cannot illustrate its own torn state.
        self.story["spine"]["beats"]=[self.first]
        row.update(refs=["f"],action=self.first["proof"],camera="侧面",
                   story_beats=[dict(id="伤",beat=1,shot=1)])
        with self.assertRaisesRegex(ValueError,"其他阶段"):
            story_map.map_shots(self.story,{"v":row},{"f":{"refs":["clean"]}},self.assets)

    def test_closing_frame_does_not_jump_to_the_head(self):
        self.story["spine"]["beats"]=[self.first]
        f={"z":dict(refs=["torn"],target="v",purpose="尾帧")}
        row=dict(refs=[],video_mode="text",action=self.first["proof"],camera="左眉痣",
                 story_beats=[dict(id="伤",beat=1,shot=1)])
        args=(self.story,{"v":row},f,self.assets)
        story_map.map_shots(*args)  # Text alone carries the opening look.
        row.update(refs=["z"],video_mode="last")
        story_map.map_shots(*args)
        for bad in ("clean","coat"):
            f["z"]["refs"]=[bad]
            self.assertRaisesRegex(ValueError,"其他阶段",story_map.map_shots,*args)
        row.update(uses={"z":["首帧"]})
        self.assertRaisesRegex(ValueError,"尾帧",story_map.map_shots,*args)

    def test_intermediate_stages_follow_the_action(self):
        frames={k:dict(refs=[r],target="v",purpose="中间帧") for k,r in [("a","clean"),("z","torn")]}
        row=dict(refs=["z","a"],video_mode="keyframes",frame_times=dict(z=3,a=2),
                 action=self.first["proof"],camera="侧面左眉痣",story_beats=[dict(id="伤",beat=1,shot=1)])
        self.story["spine"]["beats"]=[self.first]
        args=(self.story,{"v":row},frames,self.assets)
        story_map.map_shots(*args)
        self.assertEqual(story_map.reference_scope(row,frames,self.assets),(set(),set(),set()))
        row["frame_times"]["z"]=1
        self.assertRaisesRegex(ValueError,"顺序",story_map.map_shots,*args)
        frames["z"]["refs"]=["coat"]
        self.assertRaisesRegex(ValueError,"顺序",story_map.map_shots,*args)

    def test_endpoint_versions_and_review_scope(self):
        frames = {f:dict(refs=[ref], target="v", purpose=role)
                  for f,ref,role in (("a","clean","首帧"), ("z","torn","尾帧"))}
        row = dict(refs=["z","a"], video_mode="ends", action=self.first["proof"], camera="侧面",
                   story_beats=[dict(id="伤", beat=1, shot=1)])
        self.story["spine"]["beats"] = [self.first]
        args = (self.story, {"v":row}, frames, self.assets)
        story_map.map_shots(*args)
        row["uses"] = {"a":["首帧"], "z":["末帧"]}
        for key,bad in (("z","clean"), ("z","coat"), ("a","torn")):
            old = frames[key]["refs"]
            frames[key]["refs"] = [bad]
            self.assertRaisesRegex(ValueError,"其他阶段",story_map.map_shots,*args)
            frames[key]["refs"] = old
        row["video_mode"] = "reference"
        self.assertRaisesRegex(ValueError,"其他阶段",story_map.map_shots,*args)
        row["video_mode"] = "ends"
        self.story["spine"]["beats"].append(self.second)
        self.second.update(change={"袖":"新"}, cause="取衣", proof=self.second["proof"]+"，取衣，换成短褂")
        row["story_beats"].append(dict(id="回场", beat=2, shot=1))
        row["action"] += self.second["proof"]
        self.assertRaisesRegex(ValueError,"其他阶段",story_map.map_shots,*args)
        frames["z"]["refs"] = ["coat"]
        story_map.map_shots(*args)
        dec = dict(story=self.story, design=dict(assets=self.assets))
        records = {k:dict(phase="approved", sha256=k, path=k) for k in self.assets}
        for uses, expected in ((["造型"],{"coat","clean"}), (["机位"],set())):
            packet = dict(instructions="")
            frame = dict(frames["z"], uses={"coat":uses})
            sc.review_packet(packet,{},dec,records,frame,dict(continuity_version=3),sc.states(self.story))
            self.assertEqual(set(packet.get("identity_refs",{})),expected)

    def test_layout_is_not_a_portrait_but_can_show_architecture(self):
        b = dict(id="动", proof="芸转身", business={"芸":"转身"}, need={"clean":"白长衫","s":"拱廊"})
        story = dict(context=self.story["context"], spine=dict(beats=[b]))
        self.assets["s"] = dict(role="scene", subject="廊")
        frame = dict(refs=["clean","s"], uses={"clean":["光色"], "s":["构图"]})
        row = dict(refs=["f"], uses={"f":["首帧"]}, story_beats=[dict(id="动",beat=1,shot=1)],
                   action="芸转身",camera="侧面")
        seq = dict(shots={"v":row},frames={"f":frame})
        for outer,inner in (("首帧","光色"),("构图","身份")):
            row["uses"]["f"] = [outer]
            frame["uses"]["clean"] = [inner]
            row["camera"] = "侧面"
            self.assertRaisesRegex(ValueError,"左眉痣",story_map.map_shots,story,seq["shots"],seq["frames"],self.assets)
            row["camera"] = "左眉痣，白长衫"
            story_map.map_shots(story,seq["shots"],seq["frames"],self.assets)
            def audit(text):
                body = "镜1｜0–5秒 芸转身，"+text
                story_map.audit_job(story,"v",dict(kind="video",prompt=body),{"v":body},seq,self.assets)
            self.assertRaisesRegex(ValueError,"左眉痣",audit,"白长衫")
            self.assertRaisesRegex(ValueError,"白长衫",audit,"左眉痣")
            audit(row["camera"])
        row["uses"]["f"] = ["构图","造型"]
        audit("回望")

    def test_missing_return_and_physical_limit(self):
        result=sc.states(self.story,self.assets)
        self.assertEqual(result["回场"]["手"]["end"],"伤")
        del self.second["expect"]["手"]
        self.assertRaisesRegex(ValueError,"遗漏继承",sc.states,self.story)
        self.second["expect"]["手"]="伤"
        self.rules["剑"]=dict(role="prop",subject="剑",stages={"右":dict(cue="剑在右手",grip=["芸","右手"])})
        self.story["spine"]["world"]["剑"]="右"
        self.assertRaisesRegex(ValueError,"受限",sc.states,self.story)

    def test_occlusion_neither_resets_nor_hides_change(self):
        self.second.update(entity_hidden={"手":"石墙挡住前臂"},proof="芸右袖三角裂口，停步")
        self.assertEqual(sc.states(self.story)["回场"]["手"]["end"],"伤")
        self.second.update(change={"手":"好"},cause="停步")
        self.assertRaisesRegex(ValueError,"遮挡",sc.states,self.story)

    def test_costume_change_does_not_heal(self):
        self.second.update(change={"袖":"新"},cause="取衣",proof=self.second["proof"]+"，取衣，换成短褂")
        self.events.append(dict(id="次日",business={"芸":"起身"},expect={"袖":"新","手":"伤"},
            need={"coat":"换成短褂"},proof="芸换成短褂，右手垂落，起身"))
        self.assertEqual(sc.states(self.story)["次日"]["手"]["end"],"伤")
        self.events[-1]["expect"]["手"]="好"
        self.assertRaisesRegex(ValueError,"遗漏继承",sc.states,self.story)

    def test_no_old_reference_even_if_text_right(self):
        row=dict(refs=["clean"],action=self.second["proof"],camera="背影",
                 story_beats=[dict(id="回场",beat=1,shot=1)])
        self.assertRaisesRegex(ValueError,"其他阶段",story_map.map_shots,self.story,{"v":row},{},self.assets)
        row["refs"]=["frame"]
        self.assertRaisesRegex(ValueError,"其他阶段",story_map.map_shots,self.story,{"v":row},
                              {"frame":dict(refs=["clean"])},self.assets)
        row["refs"]=["torn"]
        sc.match_refs(self.story,row,set(row["refs"]),self.assets)
        row["story_beats"].insert(0,dict(id="伤",beat=1,shot=1))
        sc.match_refs(self.story,row,{"clean"},self.assets)

    def test_forbidden_move_is_scoped_to_actor_and_time(self):
        self.story["context"]["people"]["小芸"]=dict(look="黑绳")
        for name in ("小芸","芸"):
            for link in ("","用","的"):
                for i in ("伤","空镜","回场"):
                    row=dict(story_beats=[dict(id=i,beat=1,shot=1)])
                    move=name+link+"右手拔剑。"
                    # Injury occurs *during* the first beat.
                    body="镜1｜0–3秒 @图片1 "+move+next(b["proof"] for b in self.events if b["id"]==i)
                    if name=="芸" and i!="伤":
                        self.assertRaisesRegex(ValueError,"受限",sc.compiled,self.story,row,body)
                    else:
                        sc.compiled(self.story,row,body)
        self.second["business"]["小芸"]="右手拔剑"
        initial=self.second["proof"]
        for tail in ["小芸右手拔剑。","小芸随即右手拔剑。","小芸在芸面前用右手拔剑。"]:
            self.second["proof"]=initial+"。"+tail
            sc.states(self.story)
        for tail in ["芸右手拔剑。","右手拔剑。","芸、小芸右手拔剑。","小芸右手拔剑。芸右手拔剑。","芸当着小芸的面右手拔剑。"]:
            self.second["proof"]=initial+"。"+tail
            self.assertRaisesRegex(ValueError,"受限",sc.states,self.story)

    def test_compiled_forbidden_and_stage_design(self):
        row=dict(story_beats=[dict(id="回场",beat=1,shot=1)])
        body=self.second["proof"]
        sc.compiled(self.story,row,body)
        for bad in ["右手拔剑","右袖完整"]:
            self.assertRaises(ValueError,sc.compiled,self.story,row,body+bad)
        sc.design(dict(continuity_version=1),self.story,self.assets)
        self.assets["torn"]["design"]="左眉痣 左袖破"
        self.assertRaisesRegex(ValueError,"阶段特征",sc.design,{},self.story,self.assets)
        del self.story["entity_states"]
        self.assertRaisesRegex(ValueError,"多版本",sc.design,dict(continuity_version=1),self.story,self.assets)

    def test_review_both_versions_and_actual(self):
        review=dict(instructions="")
        dec=dict(story=self.story,design=dict(assets=self.assets))
        records={k:dict(phase="approved",sha256=k,path=k) for k in self.assets}
        row=dict(story_beats=[dict(id="回场")],refs=["torn"])
        sc.review_packet(review,{},dec,records,row,dict(continuity_version=1),sc.states(self.story))
        self.assertEqual(set(review["identity_refs"]),{"clean","torn"})
        seen={"回场":dict(seen="墙边停步",states={"袖":dict(start="破",end="破",seen="右肘缺角外翻"),
                                             "手":dict(start="伤",end="伤",seen="右臂不摆动")})}
        sc.evidence(review["state_checks"],seen,conductor.observations)
        seen["回场"]["states"]["手"]["end"]="好"
        self.assertRaisesRegex(ValueError,"阶段不符",sc.evidence,review["state_checks"],seen,conductor.observations)

    def test_episode_link_and_revision(self):
        with TemporaryDirectory() as folder:
            a,b=Path(folder)/"Ep1",Path(folder)/"Ep2"
            a.mkdir()
            for f in ("film","cast"):
                (a/f).write_bytes(f.encode())
            decisions=dict(story=self.story,design=dict(assets=self.assets))
            db=dict(workflow=dict(decisions=decisions),records=dict(clean=dict(phase="approved",path="cast",sha256=director.sha(a/"cast"))),
                    current=dict(phase="approved",path="film",sha256=director.sha(a/"film")))
            director.write(a/"director.json",db)
            p=director.execute("begin",b,brief="次日",previous="Ep1")
            self.assertEqual(p["carry_in"]["ends"]["手"]["stage"],"伤")
            from unittest.mock import patch
            from types import SimpleNamespace
            fixture_db=director.read(b/"director.json")
            with patch.object(conductor,"choose",return_value=("done","finish",None,{})):
                self.assertEqual(conductor.next_task(fixture_db,SimpleNamespace(base=b))["task"],"done")
            self.assertRaisesRegex(ValueError,"上集末态",sc.inherit,p,self.story)
            next_story=deepcopy(self.story)
            next_story["spine"]["world"]={"袖":"破","手":"伤"}
            sc.inherit(p,next_story)
            self.assertRaisesRegex(ValueError,"身份母图",sc.design,p,next_story,self.assets)
            next_story["context"]["people"]["芸"]["look"]="右眉痣"
            self.assertRaisesRegex(ValueError,"跨集身份",sc.inherit,p,next_story)
            (a/"film").write_bytes(b"new")
            db["current"]["sha256"]=director.sha(a/"film")
            director.write(a/"director.json",db)
            with patch.object(conductor,"choose",return_value=("done","finish",None,{})):
                blocked=conductor.next_task(fixture_db,SimpleNamespace(base=b))
                self.assertEqual(blocked["task"],"blocked")
                self.assertIn("previous",blocked["blockers"])
            self.assertRaisesRegex(ValueError,"上集已变",director.execute,"submit",b,
                                   ticket=p["ticket"],result=fixture.draft("scope"))
            q=director.execute("reopen",b,ticket=p["ticket"],target="scope",reason="上集重剪")
            self.assertNotEqual(q["carry_in"]["version"],p["carry_in"]["version"])
