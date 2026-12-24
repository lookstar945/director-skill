import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import designbook
import sequence
import treatment


class Atelier(unittest.TestCase):
    def test_cases(self):
        names=treatment.atelier(["*"])
        self.assertEqual(set(names),set(treatment.cards(["*"])["media-language"]))
        for key,row in treatment.atelier(names).items():
            with self.subTest(key=key):
                self.assertEqual(set(row),{"cast","prop","space","review"})
                self.assertTrue(all(v.strip() for v in row.values()))

    def test_unknown(self):
        found=treatment.atelier(["水墨","拼贝壳"])
        self.assertIn("space",found["水墨"])
        self.assertIn("待推导",found["拼贝壳"])


class Proof(unittest.TestCase):
    def setUp(self):
        self.front={"眼":"左痣"}
        self.back={"扣":"银"}
        self.u={"id":"hero","asset":"costume","need":{"眼":"左痣","扣":"银"}}
        self.data={"assets":[{"id":"costume","views":[{"id":"A","seen":self.front},
                                                       {"id":"B","seen":self.back}]}],
                   "uses":[self.u]}

    def test_scope(self):
        self.assertFalse(sequence.art(self.data))
        self.u["proof"]="together"
        self.assertTrue(sequence.art(self.data))
        self.front.update(self.back)
        self.assertFalse(sequence.art(self.data))
        self.u["proof"]="each"
        self.assertTrue(sequence.art(self.data))
        self.back.update(self.front)
        self.assertFalse(sequence.art(self.data))

    def test_conflict(self):
        self.front["扣"]="铜"
        for mode in ("each","combined","together"):
            self.u.update(need={"扣":"银"},proof=mode)
            self.assertTrue(sequence.art(self.data))

    def test_missing(self):
        self.back.clear()
        self.assertTrue(sequence.art(self.data))
        self.u.update(proof="together",views=["A"],single=True,isolated=True,need={"眼":"左痣"})
        self.assertTrue(sequence.art(self.data))
        self.data["assets"][0]["views"][0]["single"]=True
        self.assertFalse(sequence.art(self.data))

    def test_bad(self):
        for fields in ({"proof":"any"},{"views":["A","A"]},{"views":"AB"},
                       {"views":["X"],"single":True},{"need":["眼"]}):
            with self.subTest(fields=fields),self.assertRaises(ValueError):
                sequence.art(dict(self.data,uses=[dict(self.u,**fields)]))


class Board(unittest.TestCase):
    def sample(self,**kw):
        with TemporaryDirectory() as folder:
            dest=Path(folder)
            (dest/"1.png").touch()
            path=dest/"input.json"
            row=dict(title="</script>",kind="方案",image="1.png",group="A",seen="B",use="C",limit="D")
            path.write_text(json.dumps([dict(row,**kw)]),encoding="utf8")
            return designbook.read(path,dest)

    def test_crop(self):
        box=[0,.1,.85,1]
        rows=self.sample(box=box)
        self.assertEqual(rows[0]["box"],box)
        self.assertIn(r"\u003c/script>",designbook.page(rows))
        self.assertNotIn("box",self.sample(focus=[.3,.4,.2])[0])

    def test_bad_crop(self):
        for value in ([0,1,0,1],[0,0,2,1],[0,0,True,1],[0,0,1],[-1,0,1,1],[0,0,1,float("nan")]):
            with self.subTest(box=value),self.assertRaises(ValueError):
                self.sample(box=value)
        for placement in ({"focus":[.3,.2,.1]},{"full_height":False}):
            with self.assertRaises(ValueError):
                self.sample(box=[0,0,1,1],**placement)
