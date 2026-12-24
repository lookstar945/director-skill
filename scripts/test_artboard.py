"""Check actual example packets and private review pages, without making any generation call."""
from pathlib import Path
from tempfile import TemporaryDirectory
import re
import unittest
from urllib.parse import unquote

import artboard
import director


def plan():
    root=Path(__file__).resolve().parents[1]
    manual=(root/"examples/24-production-design.md").read_text(encoding="utf-8-sig")
    blocks=re.findall(r"```\n(.*?)\n```",manual,re.S)
    jobs={}
    for i,text in enumerate(blocks):
        if "【逐镜演绎】" in text:
            n=i
            continue
        role=["character","prop","prop","scene","frame","video","character","prop","scene",
              "character","prop","scene"][i]
        jobs[str(i)]=dict(kind="image",role=role,prompt=text,subject="保管员" if i==0 else str(i),route="draw",
                          custom_layout=True,reason="requested")
    refs={"@图片1":"0","@图片2":"1","@图片3":"3"}
    jobs["4"]["refs"]=refs.copy()
    jobs["clip"]=dict(kind="video",route="cam",cast={"保管员":"0"},refs=refs,
                      native=True,seconds=9,handles=[.5,.5],prompt=blocks[n],
                      beats=[dict(action=2.5,reaction=1),dict(action=3,reaction=1,hold=.5)])
    return dict(version=1,brief="素材示例编排，验证单幅构图",jobs=jobs,
                adapters={"draw":dict(kind="image",model="offline",images=3,driver="agent"),
                          "cam":dict(kind="video",model="offline",images=3,driver="agent",
                                     max_seconds=9,native=True,mode="reference")})


class Artwork(unittest.TestCase):
    def test_reference_scope_and_layout(self):
        p=plan()
        out=director.execute("plan",plan=p)
        for key,j in p["jobs"].items():
            self.assertEqual(out[key]["request"]["prompt"],j["prompt"])
            self.assertNotIn("custom_layout",out[key]["request"])
        self.assertEqual(out["clip"]["refs"],out["4"]["refs"])
        self.assertEqual(out["clip"]["spans"],[[.5,4.],[4.,8.5]])
        self.assertEqual(set(out["4"]["needs"]),{"0","1","3"})

    def test_disallow_mixed_views(self):
        p=plan()
        p["jobs"]["1"]["prop_views"]="three"
        with self.assertRaisesRegex(ValueError,"预设视图冲突"):
            director.execute("plan",plan=p)

    def test_private_paths(self):
        with TemporaryDirectory() as t:
            src=Path(t)/"守库人 #1 & 2.png"
            src.write_bytes(b"test-only")
            dest=Path(t)/"view"
            page=artboard.build([src],dest).read_text(encoding="utf8")
            ref=unquote(re.search('img src="([^"]+)"',page)[1])
            self.assertEqual((dest/ref).resolve(),src.resolve())
            self.assertIn("&amp;",page)
            self.assertNotIn(str(src),page)
            with self.assertRaises(FileExistsError):
                artboard.build([src],dest)
            self.assertEqual(src.read_bytes(),b"test-only")

    def test_reject_missing_image(self):
        with TemporaryDirectory() as t:
            with self.assertRaises(ValueError):
                artboard.build([Path(t)/"absent.png"],Path(t)/"new")
            self.assertFalse((Path(t)/"new").exists())


if __name__=="__main__":
    unittest.main()

