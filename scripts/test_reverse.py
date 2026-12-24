import unittest
import reverse


class Review(unittest.TestCase):
    def setUp(self):
        self.b=dict(shots=[dict(id="shot_001",start_frame=0,end_frame=24)])
        self.row=dict(id="shot_001",label_probs={})
        self.a=dict(sha256="x",timeline=reverse.timeline(self.b),shots=[self.row])

    def bind(self):
        return reverse.bind(self.a,self.b,"x")

    def test_unknown(self):
        self.assertEqual(self.bind()["shot_001"],self.row)

    def test_identity(self):
        self.a["sha256"]="y"
        self.assertRaises(ValueError,self.bind)

    def test_cut(self):
        self.b["shots"][0]["end_frame"]=25
        self.assertRaises(ValueError,self.bind)

    def test_duplicate(self):
        self.a["shots"].append(self.row)
        self.assertRaises(ValueError,self.bind)

    def test_evidence(self):
        self.row["label_probs"]={"ai_video":1}
        self.assertRaises(ValueError,self.bind)
        self.row["evidence"]=["画面有生成标注"]
        self.bind()
        for v in (-1,0,float("inf"),float("nan")):
            self.row["label_probs"]={"ai_video":v}
            self.assertRaises(ValueError,self.bind)

    def test_partial(self):
        self.row["remake"]={"scene":"街"}
        self.assertRaises(ValueError,self.bind)


class Schedule(unittest.TestCase):
    def setUp(self):
        self.doc=dict(sha256="x",shots=[
            dict(id=str(i),src=[i*2,i*2+2],observation="开门",purpose="揭示",
                 remake=dict(scene="厅",lane="当下",start="门关",action="推门",end="门开",
                             sound="脚步",keep="方向",replace="门",route="拍摄")) for i in range(2)])
        self.route=dict(id="a",wallet="W",images=0,handles=[.4,.4],max_shots=2,
                        max_seconds=12,integer=True,per_job=1,per_second=0,verified=[],tested=[])
        self.config=dict(wallets={"W":dict(balance=3,held=0,reserve=0)},routes=[self.route])

    def count(self):
        data=reverse.schedule(self.doc,self.config)
        self.assertFalse(data["submitted"])
        return len(data["estimate"]["jobs"])

    def test_limit(self):
        self.assertEqual(self.count(),1)
        del self.route["max_shots"]
        self.assertEqual(self.count(),2)

    def test_split(self):
        self.doc["shots"][1]["remake"]["lane"]="回忆"
        self.assertEqual(self.count(),2)
        self.config["shots"]={"0":{"lock_next":True}}
        self.assertRaises(ValueError,self.count)

    def test_money(self):
        self.config["wallets"]["W"]["held"]=3
        self.assertRaises(ValueError,self.count)

    def test_needs(self):
        self.config["shots"]={"1":{"needs":["原声"]}}
        self.assertRaises(ValueError,self.count)

    def test_handoff(self):
        del self.doc["shots"][0]["remake"]["end"]
        self.assertRaises(ValueError,self.count)
