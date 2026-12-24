import unittest
from copy import deepcopy
import director
import transform


def compile_example(plan):
    return director.compile_plan(plan,director.routes(plan))[0]


class TestTransform(unittest.TestCase):
    def setUp(self):
        self.p=transform.example("van")
        self.name=next(iter(self.p["transforms"]))
        self.event=self.p["transforms"][self.name]
        self.steps=self.event["stages"]
        self.job=self.p["jobs"]["take"]

    def test_all_examples(self):
        for name in transform.library():
            for plain in (False,True):
                with self.subTest(name=name,plain=plain):
                    plan=transform.example(name,plain)
                    old=deepcopy(plan)
                    body=director.execute("plan",plan=plan)["take"]["request"]["prompt"]
                    self.assertEqual(old,plan)
                    self.assertEqual("【逐镜演绎】" in body,not plain)
                    for _,phrase,_ in transform.library()[name]["phases"]:
                        self.assertIn(phrase,body)

    def test_shortfilm(self):
        hook=transform.title(self.name,1)
        self.p["shortform"]=dict(mode="film",question="救援车怎么搜桥洞",answer="站起照明",
            path=[dict(id=hook,roles=["hook"],gain="桥下有动静"),
                  dict(id=transform.title(self.name,3),roles=["rise"],gain="轮胎离开地面"),
                  {"id":transform.title(self.name,5),"roles":["peak","pay"],"gain":"借身高照入桥洞","from":hook}])
        self.assertEqual(len(compile_example(self.p)["flow"]),5)

    def test_capacity(self):
        del self.p["edit"],self.p["inspection"]
        self.steps[1]["min_read"]=11
        with self.assertRaisesRegex(ValueError,"超过镜长"):
            compile_example(self.p)

    def test_transfer(self):
        from transfercheck import compare
        new=deepcopy(self.p)
        del new["transforms"]
        with self.assertRaisesRegex(ValueError,"适配稿漏变化"):
            compare(self.p,new,{"from":["take"],"to":["take"]})

    def test_middle(self):
        self.job["prompt"]=self.job["prompt"].replace(self.steps[1]["proof"],"白光遮满画面。")
        with self.assertRaisesRegex(ValueError,"漏掉变化"):
            compile_example(self.p)

    def test_reveal(self):
        self.job["prompt"]=self.job["prompt"].replace("长板分别","前轮离地。长板分别")
        with self.assertRaisesRegex(ValueError,"提前"):
            compile_example(self.p)

    def test_fixed(self):
        p=transform.example("years")
        j=p["jobs"]["take"]
        j["prompt"]=j["prompt"].replace("锁焦距","拉远")
        with self.assertRaisesRegex(ValueError,"固定条件"):
            compile_example(p)

    def test_paths(self):
        self.event["paths"]["辨认线索"][2]="新零件"
        with self.assertRaisesRegex(ValueError,"轨迹"):
            compile_example(self.p)

    def test_trim(self):
        self.p["edit"]["rhythm"]["marks"][transform.title(self.name,3)]["src"]=[5,5.25]
        with self.assertRaisesRegex(ValueError,"不够读清"):
            compile_example(self.p)

    def test_order(self):
        for step in self.steps:
            del step["beat"]
        m=list(self.p["edit"]["rhythm"]["marks"].values())
        m[1]["src"],m[2]["src"]=m[2]["src"],m[1]["src"]
        with self.assertRaisesRegex(ValueError,"变化倒序"):
            compile_example(self.p)

    def test_carry(self):
        del self.p["edit"],self.p["inspection"]
        a,b=self.steps[:2],self.steps[2:]
        for n,(job,stages,seconds) in enumerate([("take",a,5),("end",b,8)],1):
            j=self.p["jobs"][job]=deepcopy(self.job)
            j["seconds"]=seconds
            j["beats"]=transform.example("van")["jobs"]["take"]["beats"][:2 if n==1 else 5]
            if n==2:
                j["beats"]=j["beats"][2:]
            shot="S"+str(n)
            for i,r in enumerate(stages,1):
                r.update(shot=shot,beat=i)
            text="".join(r["proof"] for r in stages)
            j["prompt"]="【整体设定】\n"+self.event["fixed"]+f"\n【逐镜演绎】\n镜1｜0–{seconds}秒 "+text
            self.p["shotmap"]["shots"][n-1:]=[dict(id=shot,job=job,scene="现场",lane="主线",
                                                     seconds=seconds,start=text[:6],end=text[-6:])]
        with self.assertRaisesRegex(ValueError,"交接状态"):
            compile_example(self.p)
        shared="车尾还保持整块车厢的形状。"
        b[0]["carry"]=shared
        b[0]["proof"]=shared+b[0]["proof"]
        j["prompt"]=j["prompt"].replace(text,shared+text)
        self.assertEqual(len(compile_example(self.p)["flow"]),5)
