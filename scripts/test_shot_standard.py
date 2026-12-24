"""All shot-writing paths use the same evidence standard, with no style quota."""
from pathlib import Path
from argparse import Namespace
import re
import unittest
import director
import promptcheck

ROOT=Path(__file__).resolve().parents[1]


def demo(prompt,fmt="standard"):
    profile=dict(driver="agent",kind="video",model="offline-demo",mode="text",
                 native=False,durations=[8],prompt_format=fmt)
    job=dict(kind="video",route="demo",seconds=8,native=False,handles=[0,0],
             beats=[dict(action=6,hold=2)],prompt=prompt)
    return dict(version=1,adapters=dict(demo=profile),jobs=dict(clip=job))


def compile_text(prompt,fmt="standard"):
    return director.execute("plan",plan=demo(prompt,fmt))["clip"]["request"]["prompt"]


class ShotStandard(unittest.TestCase):
    def test_all_paths(self):
        paths=["SKILL.md"]+["references/"+key+".md" for key in
               ("flow","package","story-direction","model-transfer","quality-control","reverse","specialties")]
        for path in paths:
            with self.subTest(path=path):
                self.assertIn("video-prompt.md#逐镜创作标准",(ROOT/path).read_text("utf8"))

    def test_internal_sections(self):
        for file in ROOT.rglob("*.md"):
            for path,heading in re.findall(r"\]\(([^()#]*\.md)#([^()]+)\)",file.read_text("utf-8-sig")):
                if "://" not in path:
                    titles=re.findall(r"^#+[ \t]+(.+?)\s*$",(file.parent/path).read_text("utf-8-sig"),re.M)
                    self.assertIn(heading,titles,str(file))

    def test_new_briefs(self):
        sample=(ROOT/"examples/34-shot-standard.md").read_text("utf8")
        blocks=promptcheck.prompts(sample)
        self.assertEqual(len(blocks),6)
        for idx,block in enumerate(blocks):
            with self.subTest(brief=idx):
                self.assertEqual(compile_text(block),block)
                self.assertEqual(compile_text(block,"plain"),block.split("】",1)[1].strip())

    def test_sparse_and_deliberate(self):
        for body in ("黑场。","镜1｜0–8秒 静止白场。","Hold black.","镜1｜看板上写着“待补”。",
                     "镜1｜0–8秒\n画面全黑，只在最后一帧出现白点。"):
            self.assertTrue(compile_text("【逐镜演绎】\n"+body))

    def test_batch_holes(self):
        for i in range(3):
            for text in ("", "待补。","[TBD]","…","同前镜"):
                rows=["镜1｜0–2秒 门关着。","镜2｜2–5秒 门打开。","镜3｜5–8秒 门外空无一人。"]
                rows[i]=rows[i].split("秒")[0]+"秒 "+text
                with self.subTest(i=i,text=text):
                    self.assertRaisesRegex(ValueError,"第"+str(i+1)+"镜缺",compile_text,
                        "【逐镜演绎】\n"+"\n".join(rows)+"\n【全局约束】\n无声。")

    def test_no_number(self):
        self.assertRaisesRegex(ValueError,"第1镜缺",compile_text,"【逐镜演绎】\n待补", "plain")

    def test_plain_and_untimed(self):
        opts=Namespace(plain=True,chars=None,images=None,audio=None,video=None,separate=[],seconds=None)
        self.assertIn("第2镜缺",promptcheck.inspect("镜1｜沿河岸低飞。\n镜2｜",opts)[0])
        self.assertFalse(promptcheck.inspect("静止。",opts))
