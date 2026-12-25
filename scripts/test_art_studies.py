"""Offline prompt delivery and scoped taste retrieval."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import designbook
import director


class ArtStudies(unittest.TestCase):
    def test_examples_reach_plan(self):
        rows=designbook.studies()
        self.assertEqual(len({r["title"] for r in rows}),len(rows))
        self.assertEqual({r["role"] for r in rows},{"character","scene","prop"})
        jobs={}
        for i,row in enumerate(rows):
            self.assertTrue(all(row[k].strip() for k in ("group","title","seen","use","limit","prompt")))
            jobs[str(i)]=dict(kind="image",role=row["role"],reason="requested",subject=row["title"],
                              prompt=row["prompt"],route="draw",custom_layout=row["role"]!="character")
        p=dict(version=1,adapters={"draw":dict(kind="image",driver="agent",model="local",images=1)},jobs=jobs)
        result=director.execute("plan",plan=p)
        for i,row in enumerate(rows):
            self.assertEqual(result[str(i)]["request"]["prompt"],row["prompt"])

    def test_same_cast_pose_and_costume_across_media(self):
        trio=designbook.studies("巡灯员")
        self.assertEqual(len(trio),3)
        anchor="一位三十岁女巡灯员"
        stop="月牙贝扣。"
        bodies=set()
        for row in trio:
            text=row["prompt"]
            self.assertIn(anchor,text)
            self.assertIn(stop,text)
            body=text[text.index(anchor):text.index(stop)]
            for marker in ("鼻尖","肩","胯","左靴","右手","左领"):
                self.assertIn(marker,body)
            bodies.add(body)
        self.assertEqual(len(bodies),1)
        self.assertEqual(len({r["prompt"].split(stop)[1] for r in trio}),3)

    def test_studies_find_body_and_surface(self):
        for terms in ("五官与体态 近手","五官与体态 全身","手绘三维 巡灯员","珠光 螺钿冠","水墨 书吏"):
            self.assertTrue(designbook.studies(terms),terms)

    def test_same_scene_light(self):
        pair=designbook.studies("照相馆 女店主")
        self.assertEqual(len(pair),2)
        a,b=[r["prompt"].rsplit("。",2) for r in pair]
        self.assertEqual(a[0],b[0])
        self.assertNotEqual(a[1],b[1])
        self.assertEqual(designbook.studies("不存在的关键词"),[])

    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path=Path(tmp.name)/"local.json"
        self.row=dict(kind="偏好",scope="广告/冬装",choice="领口",title="落肩",decision="采用",
                      date="2026-01-01",source="选稿反馈",seen="宽领",use="短外套",limit="直身版",
                      image="unused.jpg")

    def recall(self,*rows):
        self.path.write_text(json.dumps(rows),encoding="utf8")
        return designbook.recall([self.path],"广告/冬装","2026-01-03")

    def test_project_and_time(self):
        r=self.recall(self.row,dict(self.row,scope="电影"),dict(self.row,date="2026-01-04",decision="撤回"),
                      dict(self.row,kind="实片"),dict(self.row,kind="原设"))
        self.assertEqual(len(r["采用"]),1)
        self.assertNotIn("image",r["采用"][0])
        self.assertFalse(r["撤回"])

    def test_reverse_order(self):
        changed=dict(self.row,date="2026-01-02",decision="避开")
        self.assertEqual(self.recall(self.row,changed),self.recall(changed,self.row))
        r=self.recall(changed,self.row)
        self.assertFalse(r["采用"])
        self.assertTrue(r["避开"])

    def test_withdrawal(self):
        r=self.recall(self.row,dict(self.row,date="2026-01-02",decision="撤回"))
        self.assertTrue(r["撤回"])
        self.assertFalse(r["采用"] or r["避开"])

    def test_conflict_not_approved(self):
        for delta in [dict(decision="避开"),dict(use="长大衣")]:
            r=self.recall(self.row,dict(self.row,**delta))
            self.assertFalse(r["采用"] or r["避开"])
            self.assertEqual(len(r["待核"]),2)

    def test_unconfirmed_does_not_override(self):
        r=self.recall(self.row,dict(self.row,date="2026-01-02",decision="待核"))
        self.assertTrue(r["采用"] and r["待核"])

    def test_expiry_not_an_endorsement(self):
        candidate=dict(self.row,kind="方案",until="2026-01-03")
        r=self.recall(candidate,dict(candidate,until="2026-01-02"))
        self.assertFalse(r["采用"])
        self.assertEqual(len(r["参考"]),1)
        self.assertEqual(len(r["过期"]),1)

    def test_invalid_sources(self):
        for delta in [dict(date="2026-02-30"),dict(source=" "),dict(decision="自动喜欢"),
                      dict(kind="方案"),dict(kind="方案",until="2025-10-09")]:
            with self.assertRaises(ValueError):
                self.recall(dict(self.row,**delta))
