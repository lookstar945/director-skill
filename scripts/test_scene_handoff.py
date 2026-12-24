import unittest
from pathlib import Path
from copy import deepcopy
import director


class Handoff(unittest.TestCase):
    def setUp(self):
        self.p=director.read(Path(__file__).resolve().parents[1]/"assets/scene-handoff.json")
        self.jobs=self.p["jobs"]
        self.spec=self.p["shotmap"]
        self.shots=self.spec["shots"]

    def plan(self):
        return director.execute("plan",plan=self.p)

    def test_wait_and_no_mutation(self):
        original=deepcopy(self.p)
        self.assertEqual(self.plan()["reverse"]["needs"],["broken","strike"])
        self.assertEqual(original,self.p)

    def test_wrong_file(self):
        self.jobs["reverse"]["refs"]["@图片1"]="bridge"
        self.assertRaisesRegex(ValueError,"误用",self.plan)

    def test_wrong_description(self):
        self.jobs["reverse"]["prompt"]=self.jobs["reverse"]["prompt"].replace("第三块桥板只剩半人宽的断口","第三块桥板完好")
        self.assertRaisesRegex(ValueError,"混入",self.plan)

    def test_missing_state(self):
        self.shots[1].pop("before")
        self.assertRaisesRegex(ValueError,"入镜",self.plan)

    def test_missing_result(self):
        self.jobs["strike"]["prompt"]=self.jobs["strike"]["prompt"].replace("第三块桥板只剩半人宽的断口","烟雾四起")
        self.assertRaisesRegex(ValueError,"因果",self.plan)

    def test_flashback_then_return(self):
        self.spec["world"]["过去"]={"桥面":"base"}
        self.shots.insert(1,dict(self.shots[0],job="past",id="past",lane="过去"))
        self.jobs["past"]=deepcopy(self.jobs["strike"])
        result=self.plan()
        self.assertEqual(result["past"]["needs"],["bridge"])
        self.assertEqual(result["reverse"]["needs"],["broken","strike"])

    def test_closeup_keeps_state(self):
        self.shots.insert(1,dict(self.shots[1],job="face",id="face",scene_hidden="眼部特写",start="眼部",end="移开视线"))
        self.jobs["face"]=dict(self.jobs["reverse"],prompt="【逐镜演绎】\n镜1｜0–5秒 眼部特写，眼睑一颤，移开视线。",route="plain",refs={})
        self.p["adapters"]["plain"]=dict(self.p["adapters"]["cam"],mode="text",images=0)
        result=self.plan()
        self.assertEqual(result["face"]["needs"],["strike"])
        self.assertIn("broken",result["reverse"]["needs"])

    def test_end_frame_may_show_result(self):
        self.p["adapters"]["cam"].update(mode="ends",images=2)
        for ref in ("bridge","broken"):
            self.jobs[ref]["role"]="frame"
        self.jobs["close"]=dict(kind="image",role="frame",file="inputs/close.png")
        self.spec["scene_states"]["石桥"]["stages"]["断桥"]["refs"].append("close")
        for job in ("strike","reverse"):
            j=self.jobs[job]
            j["refs"]["@图片2"]="broken" if job=="strike" else "close"
            j["prompt"]=j["prompt"].replace("石桥形态、石狮和桥板位置。","起幅。@图片2 落幅。")
        self.assertIn("broken",self.plan()["strike"]["needs"])
        self.jobs["reverse"]["refs"]["@图片2"]="bridge"
        self.assertRaisesRegex(ValueError,"尾帧",self.plan)

    def test_same_take(self):
        self.shots[1]["job"]="strike"
        self.jobs["strike"]["prompt"]+="\n镜2｜5–10秒 "+self.jobs.pop("reverse")["prompt"].split("0–5秒 ")[1]
        self.jobs["strike"].update(seconds=10,beats=[dict(action=4,hold=1),dict(action=3,hold=1)])
        self.assertEqual(self.plan()["strike"]["needs"],["bridge"])
