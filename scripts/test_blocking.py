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
