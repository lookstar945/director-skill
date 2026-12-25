import json
import unittest
from copy import deepcopy
from pathlib import Path
import blocking, combat, director, takebook, transfercheck


def asset(name):
    return json.loads((Path(__file__).resolve().parents[1]/"assets"/(name+".json")).read_bytes())


class Blocking(unittest.TestCase):
    def setUp(self):
        self.p=asset("staging")
        self.first=self.p["flow"]["参照点不旋转"]["stage"]
        self.last=self.p["flow"]["看懂缩孔"]["stage"]
        self.lift=asset("lift")

    def bad(self,reason):
        with self.assertRaisesRegex(ValueError,reason):
            director.execute("plan",plan=self.p)

    def test_lift(self):
        blocking.lift(self.lift,"铜耳")
        for delta,reason in [
                (dict(obstacles=[[-1.1,0,-1,5]]),"进入段"),
                (dict(obstacles=[[2,6,4,7]]),"上升路径"),
                (dict(overlap=2.5),"搭接不足"),
                (dict(load=[1,0,4,5]),"从下方"),
                (dict(path=[[0,8],[0,3]]),"从下方"),
                (dict(path=[[-5,8],[0,3.2],[0,2],[0,3]]),"进入段")]:
            with self.subTest(delta=delta),self.assertRaisesRegex(ValueError,reason):
                blocking.lift(dict(self.lift,**delta),"铜耳")

    def test_tangent(self):
        self.assertFalse(blocking.intersects([0,0],[2,2],[1,0,2,1]))
        self.assertTrue(blocking.intersects([0,0],[2,2],[1,0,2,1.001]))

    def test_payload(self):
        p=deepcopy(self.p)
        self.assertEqual(director.execute("plan",plan=p)["iris"]["request"],
                         director.execute("plan",plan=asset("flow"))["iris"]["request"])
        self.assertEqual(self.p,p)

    def test_velocity(self):
        self.last["enter"]["velocity"][0]=1
        self.bad("速度或方向")

    def test_state(self):
        self.last["enter"]["state"]["孔径"]="小"
        self.bad("接入时")

    def test_cross_space(self):
        self.last["enter"]["space"]="屏幕"
        self.bad("坐标系")

    def test_effect(self):
        self.last["effect"]["tail"]="六片靛蓝纸叶"
        self.bad("顺序倒置")

    def test_read(self):
        self.last["read"]=1.501
        self.bad("不足以读清")

    def test_disjoint_pre_edit(self):
        del self.p["edit"],self.p["inspection"]
        self.p["flow"]["看懂缩孔"]["src"]=[0,2]
        self.bad("表演时间不足")

    def test_after(self):
        self.last["after"]["gap"]=[0,1]
        self.bad("过早或过迟")

    def test_cycle(self):
        self.first["after"]=dict(goal="看懂缩孔",gap=[0,2])
        self.bad("因果循环")

    def test_art(self):
        self.first["art"]["定位"]="缺角银钉"
        self.bad("造型细节")

    def test_model(self):
        self.first["route"]["model"]="other"
        self.bad("更换入口")

    def test_direct(self):
        self.first["route"]["direct"]={"@图片1":"hero"}
        self.bad("直接进入")

    def test_acting(self):
        self.p=combat.example("xian")
        rule=self.p["combat"]["chains"]["探风"]["cast"]
        rule["stage"]=dict(acting=dict(stimulus="剑修右腕一送",response="守钟人左掌一震"))
        director.execute("plan",plan=self.p)
        rule["stage"]["acting"]["stimulus"]="铜钟低鸣"
        self.bad("顺序倒置")

    def test_contact_evidence(self):
        self.last["lift"]=self.lift
        self.bad("承力动作缺本拍")

    def test_transfer(self):
        new=deepcopy(self.p)
        del new["flow"]["看懂缩孔"]["stage"]["effect"]
        with self.assertRaisesRegex(ValueError,"适配丢失排演"):
            transfercheck.compare(self.p,new,{"from":["iris"],"to":["iris"]})

    def test_take_status(self):
        obs=[dict(id=k,frame=i,note=k,status=s,seconds=i/24) for i,(k,s) in
             enumerate(zip("abcd",["seen","unclear","different","seen"]))]
        res=takebook.grade(obs,dict(contact=["a","b"],result=["c"],order=["d","a"],tail=["a","d"]))
        self.assertEqual([v["status"] for v in res.values()],["未证实","偏差","时序冲突","观察点成立"])
        with self.assertRaises(ValueError):
            takebook.grade(obs,dict(x=["不存在"]))

    def test_group_cost(self):
        row=dict(model="m",mode="text",version="v1",scenario="s",results={})
        a,b=takebook.tally([row,dict(row,fen=120),dict(row,version="v2",fen=0)])
        self.assertEqual([a["known_fen"],a["unknown_cost"],b["takes"]],[120,1,1])


class ActionActing(unittest.TestCase):
    def setUp(self):
        self.cases = asset("action-acting")
        self.p = self.cases[1]["plan"]
        self.r = self.p["flow"]["差一层"]
        self.seq = self.r["stage"]["motion"]
        self.j = self.p["jobs"]["take"]

    def bad(self, reason):
        with self.assertRaisesRegex(ValueError, reason):
            director.execute("plan", plan=self.p)

    def test_standalone(self):
        for example in self.cases:
            p = example["plan"]
            source = deepcopy(p)
            clip = director.execute("plan", plan=p)["take"]
            self.assertEqual(p, source)
            self.assertFalse(clip["refs"] or clip["needs"])
            self.assertEqual(clip["request"]["prompt"], p["jobs"]["take"]["prompt"])
            self.assertEqual(clip["request"]["mode"], "text")
            self.assertEqual(len(example["roles"]),len(p["flow"][example["title"]]["stage"]["motion"]))

    def test_cross_cut(self):
        self.seq[7]["at"] = 3.5
        self.bad("未落在对应镜时")

    def test_wrong_order(self):
        first, second = self.seq[4]["cue"], self.seq[5]["cue"]
        self.j["prompt"] = self.j["prompt"].replace(first, "TEMP").replace(second, first).replace("TEMP",second)
        self.bad("正文因果倒置")

    def test_lost_pose(self):
        self.j["prompt"] = self.j["prompt"].replace("恢复五指形","手一直保持模糊")
        self.bad("动作缺失")

    def test_unclosed(self):
        self.seq[6].pop("close")
        self.bad("临时动作未收束")

    def test_accidental_double(self):
        self.seq[4]["open"] = self.seq[5]["open"]
        self.bad("重复开始")

    def test_early_release(self):
        self.seq[6]["at"] = self.seq[5]["at"]
        self.bad("在先动作")

    def test_outside(self):
        self.r["src"] = [0,6]
        self.bad("越界")

    def test_not_in_settings(self):
        pose = self.seq[0]["cue"]
        self.j["prompt"] = self.j["prompt"].replace(pose,"她看见电梯").replace("竖屏",pose+"，竖屏")
        self.bad("动作缺失")

    def test_wrong_clock(self):
        self.seq[9]["at"] = 2
        self.bad("时间倒置")

    def test_mistimed_reaction(self):
        self.p = self.cases[0]["plan"]
        s = self.p["flow"]["窄台夺旗"]["stage"]["motion"]
        s[3]["at"] = 1.9
        self.bad("对应镜时")

    def test_effect_without_contact(self):
        self.p = self.cases[3]["plan"]
        j = self.p["jobs"]["take"]
        j["prompt"] = j["prompt"].replace("青线触到左边铜伞尖","青线从伞旁掠过")
        self.bad("未保留指定内容")

    def test_synchronous(self):
        self.seq[1]["at"] = self.seq[0]["at"]
        self.seq[0], self.seq[1] = self.seq[1], self.seq[0]
        director.execute("plan", plan=self.p)

    def test_no_action_flag_no_change(self):
        before = director.execute("plan", plan=self.p)
        del self.p["flow"]
        self.assertEqual(before,director.execute("plan", plan=self.p))


class Weapons(unittest.TestCase):
    def setUp(self):
        self.cases = asset("weapon-acting")

    def case(self, i):
        data = self.cases[i]
        self.p = data["plan"]
        stage = self.p["flow"][data["title"]]["stage"]
        self.spec = stage["weapons"]
        return stage["motion"]

    def bad(self, message):
        self.assertRaisesRegex(ValueError, message, director.execute, "plan", plan=self.p)

    def test_examples(self):
        for i,item in enumerate(self.cases):
            points = self.case(i)
            self.assertEqual(len(points), len(item["roles"]))
            before = deepcopy(self.p)
            q = director.execute("plan", plan=self.p)["take"]
            self.assertEqual(before, self.p)
            self.assertFalse(q["refs"] or q["needs"])
            self.assertEqual(q["request"]["prompt"],self.p["jobs"]["take"]["prompt"])
            self.assertEqual(q["request"]["mode"],"text")

    def test_jump(self):
        self.case(0)[5].pop("grip")
        self.bad("换手缺共持或脱手")

    def test_occupied(self):
        self.case(0)[5]["grip"][1].append("刀客右")
        self.bad("同一只手重复占用")

    def test_end(self):
        self.case(0)[7].pop("grip")
        self.bad("握持末态")

    def test_arrow(self):
        a=self.case(2)
        a[1].pop("grip")
        self.bad("握持末态")

    def test_echo_before_source(self):
        self.case(3)[0]["pulse"]=["幕一","echo"]
        self.bad("释放前")

    def test_extra_report(self):
        self.case(3)[6]["pulse"]=["幕一","emit"]
        self.bad("重复发射")

    def test_wrong_target(self):
        self.case(4)[8]["pulse"]=["白一","hit"]
        self.bad("命中与落空冲突")

    def test_missing_result(self):
        self.case(5)[4].pop("pulse")
        self.bad("缺发射或落点")

    def test_no_new_shots(self):
        self.case(4)[6]["pulse"]=["蓝二","emit"]
        self.bad("编号")

    def test_same_frame(self):
        a=self.case(3)
        a[2]["pulse"]=a[3].pop("pulse")
        director.execute("plan",plan=self.p)

    def test_missing_stage(self):
        self.case(1)
        next(iter(self.p["flow"].values()))["stage"].pop("motion")
        self.bad("需要镜内动作点")


class FieldDirection(unittest.TestCase):
    def case(self,i=4):
        self.p=asset("field-acting")[i]["plan"]
        self.stage=next(iter(self.p["flow"].values()))["stage"]
        self.field=self.stage["field"]
        return self.stage["motion"]

    def bad(self,reason):
        with self.assertRaisesRegex(ValueError,reason):
            director.execute("plan",plan=self.p)

    def test_five_plans_no_request_leak(self):
        for i in range(5):
            with self.subTest(i=i):
                self.case(i)
                orig=deepcopy(self.p)
                a=director.execute("plan",plan=self.p)["take"]["request"]
                self.assertEqual(self.p,orig)
                self.p.pop("flow")
                self.assertEqual(a,director.execute("plan",plan=self.p)["take"]["request"])

    def test_enter_matches_field(self):
        self.p=asset("staging")
        stage=self.p["flow"]["看懂缩孔"]["stage"]
        stage["motion"]=[dict(at=3.4,cue="铜钉仍在画面正上方"),
                         dict(at=6.1,cue="六边形亮孔缩到原先一半",move={"孔径":["开","半开"]}),
                         dict(at=7.2,cue="白孔留在正中")]
        stage["field"]={"start":{"孔径":"开"},"end":{"孔径":"半开"}}
        director.execute("plan",plan=self.p)
        stage["field"]["start"]["孔径"]="关闭"
        stage["motion"][1]["move"]["孔径"][0]="关闭"
        self.bad("调度与接缝不符 enter")

    def test_hidden_reset(self):
        self.case(0)[9]["move"]["红信"][0]="匣内"
        self.bad("起点不接上拍")

    def test_lead(self):
        self.case(1)[6].pop("move")
        self.bad("起点不接上拍")

    def test_early_turn(self):
        self.case(2)[7]["needs"]["青翼"]="远处"
        self.bad("前提未成立")

    def test_pulse_still_checked(self):
        self.case(3)[5]["pulse"][1]="miss"
        self.bad("落空冲突")

    def test_no_simultaneous_dependency(self):
        m=self.case()
        m[8]["at"]=m[9]["at"]
        self.bad("前提未成立")

    def test_overbook(self):
        m=self.case()
        m[6].pop("move")
        m[8].pop("needs")
        self.bad("重复占位")

    def test_two_changes(self):
        m=self.case()
        m[2].update(at=m[1]["at"],move={"桥":["下落","断裂"]})
        self.bad("同时重复移动")

    def test_same_instant_order_independent(self):
        m=self.case(2)
        point=m[5]
        point["needs"]={"青翼":"塔腰"}
        extra=dict(at=point["at"],cue="近处银翼擦满下沿",
                   move={"青翼":point["move"].pop("青翼")},needs={"银翼":"左低层"})
        m.insert(6,extra)
        director.execute("plan",plan=self.p)
        m[5],m[6]=m[6],m[5]
        director.execute("plan",plan=self.p)

    def test_final(self):
        self.case()
        self.field["end"]["桥"]="竖起"
        self.bad("调度末态")

    def test_missing(self):
        self.case()
        del self.field["start"]["白幡"]
        self.bad("逐项对应")

    def test_undeclared(self):
        self.case()
        del self.stage["field"]
        self.bad("动作点字段")

    def test_without_motion(self):
        self.case()
        del self.stage["motion"]
        self.bad("需要镜内动作点")

    def test_invalid(self):
        for value in (None,{},{"红旗手":"失踪"},{"桥":[[],{}]}):
            with self.subTest(value=value):
                self.case()[1]["move"]=value
                self.bad("调度")
