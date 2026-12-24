"""Offline production tests. No provider calls."""
from copy import deepcopy
from pathlib import Path
import unittest
import director


class EntityHandoff(unittest.TestCase):
    def setUp(self):
        self.p=director.read(Path(__file__).resolve().parents[1]/"assets/entity-handoff.json")
        self.spec=self.p["shotmap"]
        self.shots=self.spec["shots"]
        self.jobs=self.p["jobs"]
        self.out=self.jobs["returning"]
        self.rules=self.spec["entity_states"]

    def plan(self):
        return director.execute("plan",plan=self.p)

    def test_dependencies_and_clean_payload(self):
        old=deepcopy(self.p)
        out=self.plan()
        self.assertEqual(out["returning"]["needs"],["half","hit","hurt","pass_on"])
        self.assertNotIn("entity_states",out["returning"]["request"])
        self.assertEqual(old,self.p)

    def test_old_costume_even_with_matching_cast(self):
        self.out["cast"]["阿岚"]="lan"
        self.out["refs"]["@图片1"]="lan"
        self.assertRaisesRegex(ValueError,"误用",self.plan)

    def test_intact_sword(self):
        self.out["refs"]["@图片2"]="sword"
        self.assertRaisesRegex(ValueError,"误用",self.plan)

    def test_premature_damage(self):
        self.jobs["hit"]["refs"]["@图片2"]="half"
        self.assertRaisesRegex(ValueError,"误用",self.plan)

    def test_handoff_backward(self):
        j=self.jobs["pass_on"]
        j["prompt"]=j["prompt"].replace("右手扣稳柄尾，阿岚松开左手","阿岚松开左手，右手扣稳柄尾")
        self.assertRaisesRegex(ValueError,"次序",self.plan)

    def test_handoff_skipped(self):
        self.shots[1].pop("transfer")
        self.assertRaisesRegex(ValueError,"接稳",self.plan)

    def test_impossible_grip(self):
        self.rules["剑位"]["stages"]["岚左"]["grip"][1]="右手"
        self.assertRaisesRegex(ValueError,"受限",self.plan)

    def test_second_holder(self):
        self.out["prompt"]=self.out["prompt"].replace("两人停在","阿岚左手握剑，两人停在")
        self.assertRaisesRegex(ValueError,"混入其他阶段",self.plan)

    def test_injured_arm(self):
        self.out["prompt"]=self.out["prompt"].replace("两人停在","阿岚右手拔刀，两人停在")
        self.assertRaisesRegex(ValueError,"受限动作",self.plan)

    def test_hidden_does_not_erase(self):
        self.shots[2]["entity_hidden"]={"阿岚外观":"仅见眼部"}
        self.out["prompt"]=self.out["prompt"].replace("阿岚右袖裂开，右臂垂下","阿岚垂眼")
        self.plan()
        self.shots[2]["before"]["阿岚外观"]="base"
        self.assertRaisesRegex(ValueError,"未承接",self.plan)

    def test_omit_key(self):
        self.shots[2]["before"].pop("剑位")
        self.assertRaisesRegex(ValueError,"未承接",self.plan)

    def test_edit_proof(self):
        self.shots[1]["state_window"]=[0.2,4]
        self.assertRaisesRegex(ValueError,"剪掉",self.plan)

    def test_reverse_edit(self):
        e=self.p["edit"]
        e["clips"].reverse()
        e["story"].reverse()
        self.assertRaisesRegex(ValueError,"顺序颠倒",self.plan)

    def test_flashback(self):
        self.spec["world"]["过去"]=deepcopy(self.spec["world"]["当下"])
        shot=dict(self.shots[0],id="past",job="past",lane="过去")
        shot.pop("state_window")
        self.shots.insert(2,shot)
        self.jobs["past"]=deepcopy(self.jobs["hit"])
        self.p.pop("edit")
        plan=self.plan()
        self.assertEqual(plan["past"]["needs"],["lan","sword"])
        self.assertIn("pass_on",plan["returning"]["needs"])

    def test_drop_is_not_a_direct_transfer(self):
        self.shots[1].pop("transfer")
        self.shots[1]["after"]["剑位"]="落地"
        self.shots[2]["before"]["剑位"]="落地"
        for name in ("pass_on","returning"):
            j=self.jobs[name]
            j["prompt"]=j["prompt"].replace("右手扣稳柄尾，阿岚松开左手。阿青右手持剑","阿岚左手一松，断剑落在石阶上").replace("阿青右手持剑","断剑落在石阶上")
        self.shots[2]["scene"]="桥头"
        self.plan()
        self.out["prompt"]=self.out["prompt"].replace("断剑落在石阶上","阿青右手持剑")
        self.assertRaisesRegex(ValueError,"缺入镜证据",self.plan)

    def test_unrelated_change_does_not_skip_hold_check(self):
        self.shots[1]["entity_hidden"]={"剑位":"遮挡"}
        self.assertRaisesRegex(ValueError,"变化需露出",self.plan)

    def test_scene_and_entity_checks_both_apply(self):
        for name,stage in (("lan","base"),("hurt","伤后")):
            self.jobs[name]["role"]="frame"
        for name in ("hit","pass_on","returning"):
            self.jobs[name].pop("cast")
        self.spec["scene_states"]={"桥头":dict(key="桥况",stages={"封闭":dict(cue="石门",refs=["lan"])})}
        self.spec["world"]["当下"]["桥况"]="封闭"
        for shot in self.shots[:2]:
            shot["before"]["桥况"]="封闭"
        self.assertRaisesRegex(ValueError,"缺当前场景参考",self.plan)

    def test_one_take(self):
        self.p.pop("edit")
        self.p["adapters"]["cam"]["max_seconds"]=15
        self.shots[1]["job"]="hit"
        self.shots[1]["state_window"]=[7,11]
        j=self.jobs["hit"]
        j["prompt"]+="\n镜2｜6–12秒 "+self.jobs.pop("pass_on")["prompt"].split("0–6秒 ")[1]
        j.update(seconds=12,beats=[dict(action=5,hold=1),dict(action=4,hold=1)])
        plan=self.plan()
        self.assertEqual(plan["hit"]["needs"],["lan","sword"])
        self.assertIn("hit",plan["returning"]["needs"])
