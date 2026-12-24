"""Local design, gallery and geometry regression checks."""
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory
import unittest

import designbook
import director
import spacecheck

ROOT=Path(__file__).resolve().parents[1]


class Concept(unittest.TestCase):
    def test_prompts_arrive_without_second_layout(self):
        doc=(ROOT/"examples/26-design.md").read_text(encoding="utf-8-sig")
        blocks=re.findall(r"\x60{3}\n(.*?)\n\x60{3}",doc,re.S)
        self.assertEqual(len(blocks),4)
        jobs={str(i):dict(kind="image",route="draw",role=role,subject="造型"+str(i),
                          reason="requested",custom_layout=True,prompt=blocks[i],refs={})
              for i,role in enumerate(("character","character","prop","scene"))}
        data=director.execute("plan",plan=dict(version=1,brief="造型",jobs=jobs,
              adapters={"draw":dict(kind="image",driver="agent",model="offline",images=3)}))
        for k in jobs:
            self.assertEqual(data[k]["request"]["prompt"],blocks[int(k)])

    def test_shared_scale_and_turnaround(self):
        shared="一掌半长的青铜船钥匙，船形镂空柄，末端三枚阶梯齿"
        jobs={str(i):dict(kind="image",route="draw",role=role,subject=role,
                          reason="requested",custom_layout=True,prompt=prompt,refs={})
              for i,(role,prompt) in enumerate([
                  ("character","正背左右四面全身，右腰挂着{{design:船钥匙}}，柄朝上"),
                  ("prop","{{design:船钥匙}}平放在油布上")])}
        data=director.execute("plan",plan=dict(version=1,brief="船钥匙",jobs=jobs,
              design={"船钥匙":shared},
              adapters={"draw":dict(kind="image",driver="agent",model="offline",images=3)}))
        for k in jobs:
            self.assertIn(shared,data[k]["request"]["prompt"])
        self.assertNotIn("近像",data["0"]["request"]["prompt"])

    def setUp(self):
        temp=TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)
        self.src=self.root/"book.json"
        self.item=dict(kind="实片",engine="E",version="v1",mode="首帧",time="2 s",
                       source="片1",image="屏 #1.jpg",title="</script>",group="a",seen="b",use="c",limit="d")
        (self.root/self.item["image"]).write_bytes(b"local")

    def read(self,match=None):
        self.src.write_text(json.dumps([self.item]),encoding="utf8")
        return designbook.read(self.src,self.root,match)

    def test_match_exact(self):
        self.assertEqual(len(self.read(("E","v1","首帧"))),1)
        self.assertFalse(self.read(("E","v2","首帧")))
        self.assertFalse(self.read(("E","v1","多图")))
        self.item["version"]="未知"
        self.assertFalse(self.read(("E","未知","首帧")))

    def test_preference_not_model_evidence(self):
        self.item["kind"]="偏好"
        self.assertFalse(self.read(("E","v1","首帧")))

    def test_no_time_no_claim(self):
        del self.item["time"]
        with self.assertRaises(ValueError):
            self.read()

    def test_escaping(self):
        page=designbook.page(self.read())
        self.assertIn("%20%231.jpg",page)
        self.assertEqual(page.count("</script>"),1)

    def test_full_height(self):
        self.item.update(full_height=True,focus=[.4,.5,.2])
        self.assertTrue(self.read()[0]["full_height"])

    def test_reject_invalid(self):
        self.item["focus"]=[0,0,0]
        with self.assertRaises(ValueError):
            self.read()
        del self.item["focus"]
        self.item["image"]="https://example.org/a.jpg"
        with self.assertRaises(ValueError):
            self.read()


class Stage(unittest.TestCase):
    def setUp(self):
        self.doc=json.loads((ROOT/"assets/spacecheck.json").read_text(encoding="utf-8-sig"))

    def test_reverse(self):
        front,_,_,back=map(spacecheck.camera,self.doc["cameras"])
        self.assertLess(front([-1,0,1])[0],480)
        self.assertGreater(back([-1,0,1])[0],480)
        self.assertIsNone(back([0,4,1]))

    def test_block(self):
        box=dict(base=[0,0,0],size=[1,1,1])
        self.assertTrue(spacecheck.intersects([0,-2,.5],[0,2,.5],box))
        self.assertFalse(spacecheck.intersects([0,-2,2],[0,2,2],box))
        self.assertFalse(spacecheck.intersects([0,-2,.5],[0,-1,.5],box))

    def test_reach(self):
        page=spacecheck.render(self.doc)
        self.assertIn("1.44 m",page)
        self.assertIn("1.14 m",page)
        self.assertIn("交接点被左侧人挡住",page)
        self.assertIn("交接点观察点无遮挡",page)

    def test_invalid_camera(self):
        with self.assertRaises(ValueError):
            spacecheck.camera(dict(at=[0,1,1],toward=[0,1],hfov=50))
