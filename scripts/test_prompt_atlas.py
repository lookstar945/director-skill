"""Offline writing, direction and local GIF checks, with no provider calls."""
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
from unittest import TestCase,skipUnless
import prompt_atlas as a
import gif_delivery
import test_conductor as fixture
from test_production_flow import proposal


class Atlas(TestCase):
    def test_model_table_is_fresh_between_calls(self):
        from unittest.mock import patch
        with TemporaryDirectory() as base,patch.object(a,"MODEL_TABLE",Path(base)/"demo.json"):
            for value in ("one","two","one"):
                a.MODEL_TABLE.write_text('{"id":"'+value+'"}',encoding="utf8")
                with a.reading():
                    self.assertEqual(a.models()["id"],value)
                    a.MODEL_TABLE.write_text("?",encoding="utf8")
                    self.assertEqual(a.models()["id"],value)
                with self.assertRaises(ValueError):a.models()

    def test_material_and_comparison(self):
        import stylebook
        for brief in ("实拍飞鸟像剪纸一样", "倒影宛如水墨一般"):
            self.assertNotIn("style",a.find(brief))
            self.assertFalse(stylebook.query(brief)["profiles"])
        self.assertEqual(a.find("树影像剪纸一样，随后转为剪纸")["style"],["剪纸"])
        self.assertEqual(a.find("先拍剪纸，再变成像素风")["style"],["剪纸","像素画"])
        for source,key,hint in [("羊毛毡","毛毡","压实"),("布偶","布偶","缝线"),
                                ("云锦","织锦","经纬"),("刺绣","刺绣","针脚"),("织物","织物","垂感")]:
            info=a.suggest(source,stage="design")["style"]
            self.assertEqual(list(info),[key])
            self.assertIn(hint,info[key]["setup"])
            self.assertNotIn("move",info[key])
            self.assertIn("move",a.suggest(source,stage="plan")["style"][key])

    def test_paper_motion(self):
        cards=a.suggest("折纸变成剪纸，再推入纸雕",stage="shots")["style"]
        self.assertEqual(list(cards),["折纸","剪纸","纸雕"])
        for key,word in [("剪纸","关节"),("折纸","折痕"),("纸雕","近层")]:
            self.assertIn(word,cards[key]["move"])
        for alias,key in [("纸浮雕","纸雕"),("剪纸动画","剪纸"),("origami","折纸")]:
            self.assertEqual(a.suggest("",{"style":[alias]},stage="shots")["style"],{key:cards[key]})
        self.assertEqual(a.find("赛璐珞三渲二"),a.find("赛璐璐三渲二"))
        profiles=a.lookup("剪纸转纸浮雕")["existing_profiles"]
        self.assertIn("铰点",profiles["剪纸皮影"]["look"])
        self.assertIn("视差",profiles["立体纸艺"]["motion"])

    def test_books(self):
        expected=dict(genre=36,style=38,form=72,fx=55)
        for axis,minimum in expected.items():
            self.assertGreaterEqual(len(a.lookup("*")[axis]),minimum)
            names,aliases,_=a.catalog()[axis]
            for name,card in names.items():
                for t in card["names"]:
                    self.assertIn(name,a.find(t).get(axis,[]),t)
                    self.assertEqual(aliases[a.norm(t)],name)
        self.assertEqual({x["group"] for x in a.catalog()["fx"][0].values()},
                         {"魔法","仙术","科幻","游戏","变身"})
        self.assertEqual(len(set(x["after"] for x in a.catalog()["fx"][0].values())),
                         len(a.catalog()["fx"][0]))

    def test_transformation_is_not_automatically_a_duel(self):
        for t in ("变身", "单纯变身展示", "不要战中变身只看它变身", "斗法结束后变身","变身后才战斗"):
            self.assertEqual(a.find(t).get("fx"),["变身"])
        for t in ("战斗中变身", "边打边变身", "战中变身", "爆甲","斗法时变身","变身时对手进攻"):
            self.assertEqual(a.find(t).get("fx"),["战中变身"])
        self.assertEqual(list(a.suggest("变身",{"fx":["战中变身"]})["fx"]),["战中变身"])
        art=a.lookup("不要魔法，单纯变身展示")["art"]["read"]
        self.assertIn("单独变身",art)
        self.assertNotIn("法术与异象的造型",art)
        self.assertIn("法术与异象的造型",a.lookup("战中变身")["art"]["read"])

    def test_material_change_keeps_the_specialty_without_a_duel(self):
        for brief,key in (("单人兽化","兽化"),("风筝化沙，纯展示","元素化"),("只看巨化特效","巨化")):
            card=a.lookup(brief)
            self.assertIn("单独变身",card["art"]["read"])
            self.assertIn("move",card["fx"][key])
            self.assertNotIn("法术与异象的造型",card["art"]["read"])
        for brief in ("影缚术与兽化","战中巨化","斗法时化水","边打边兽化","将敌人液化","先兽化再施术"):
            self.assertIn("法术与异象的造型",a.lookup(brief)["art"]["read"])
        for craft,expected in ((["变身"],False),(["变身","对攻"],True),(["变身","异能"],True)):
            scope=dict(craft=craft,palette={"fx":["元素化"]})
            packet={"task":"shots","instructions":""}
            a.attach(packet,{"brief":"一滴水","decisions":{"scope":scope}},None)
            self.assertEqual("施受双方" in packet["instructions"],expected)

    def test_cross(self):
        t=a.lookup("粘土恐怖喜剧GIF，影缚术")
        self.assertEqual(list(t["genre"]),["恐怖","喜剧"])
        self.assertIn("黏土定格",t["style"])
        self.assertIn("GIF动图",t["form"])
        self.assertIn("影缚术",t["fx"])
        self.assertIn("after",t["fx"]["影缚术"])
        self.assertIn("existing_profiles",t)
        self.assertEqual(a.find("a claymation GIF"),dict(style=["黏土定格"], form=["GIF动图"]))
        self.assertNotIn("genre",a.find("动作自然，做个MV"))

    def test_negatives(self):
        self.assertEqual(a.find("不要恐怖和黏土，改用写实3D的喜剧GIF，剑阵"),
                        dict(genre=["喜剧"],form=["GIF动图"],style=["写实3D"],fx=["御剑"]))
        self.assertNotIn("options",a.suggest("不用魔法"))
        self.assertNotIn("options",a.suggest("玄幻",{"fx":[]}))
        self.assertNotIn("genre",a.suggest("不想要恐怖"))

    def test_absence_modifies_the_list_not_the_next_request(self):
        self.assertEqual(a.suggest("无仙法、魔法、游戏技能，手只开锁。"),{})
        self.assertEqual(a.find("无机关和打斗。无恐怖元素的水墨喜剧。"),
                         {"genre":["喜剧"],"style":["水墨写意"]})
        self.assertEqual(a.find("首镜无科幻特效，下一镜无意间唤醒冰魔法。"),{"fx":["冰封"]})
        self.assertIn("喜剧",a.find("无声喜剧、无限穿梭和无敌帧")["genre"])
        self.assertIn("歌曲MV",a.find("无任何形式的魔法的 MV")["form"])

    def test_mix_and_collage_are_distinct(self):
        for term in ("混合媒介","混合媒体","混合画风"):
            t=a.lookup(term+"，不用拼贴和纸张。")
            self.assertEqual(list(t["style"]),["混合媒介"])
            self.assertEqual(list(t["existing_profiles"]),["混合媒介"])
        self.assertEqual(a.find("混合媒介配剪贴")["style"],["混合媒介","拼贴"])
        self.assertEqual(list(a.suggest("拼贴",dict(style=["混合媒体"]))["style"]),["混合媒介"])

    def test_style_suffix_does_not_pick_a_spell(self):
        self.assertNotIn("fx",a.find("剪纸风魔法动画"))
        self.assertIn("options",a.suggest("水墨画风魔法"))
        for brief in ("剪纸风，风魔法展开","水墨 风魔法","手绘风魔法，施展风刃"):
            self.assertEqual(a.find(brief)["fx"],["风魔法"])

    def test_compounds_timing_and_spells(self):
        for text in ("安静的厨房，水龙头和火龙果","师傅拎起水龙带，检查排水系统",
                     "采访只讲子弹时间的成本", "特写‘时间冻结’那行字", "按时间回溯订单日志",
                     "拐弯时停两秒，回忆闪现", "傍晚两盏灯同时停止摇晃", "藤蔓爬过温室，新风系统打开"):
            self.assertNotIn("fx",a.lookup(text),text)
        for text,expected in (("拧开水龙头，水龙冲向阶下", "水魔法"), ("火龙果旁游过火龙","火魔法"),
                              ("掠过树顶时停一拍，再使出闪现","遁术"), ("法师施法，藤蔓攀上塔顶","植物魔法"),
                              ("时停后继续向前", "时间冻结"), ("碎玉飞回台阶，时间倒流","时间回溯")):
            self.assertEqual(a.find(text).get("fx"),[expected],text)
        self.assertIn("植物魔法", a.suggest("庭院",{"fx":["藤蔓"]})["fx"])
        self.assertEqual(a.find("角标打出‘时停’两个字，镜内用‘时间倒流’效果"),{"fx":["时间回溯"]})
        self.assertEqual(a.find("讲解什么叫子弹时间，再来一次子弹时间示范")["fx"],["子弹时间"])

    def test_distinct_mechanics_and_action_trails(self):
        for text,keys in [("驭龙之后自己龙化",["御兽","化龙"]),
                          ("分身冲刺拖出残影",["分身","残像"]),
                          ("缩地成寸，再瞬移",["缩地成寸","遁术"]),
                          ("拔刀斩接位移斩",["拔刀斩","位移斩"])]:
            for stage in ("design","shots","plan"):
                cards=a.suggest(text,stage=stage)["fx"]
                self.assertEqual(list(cards),keys)
                self.assertNotEqual(*cards.values())
        for text in ("只拍恐龙化石","金龙化作一把伞","去除屏幕残影","消化龙虾"):
            self.assertNotIn("fx",a.find(text))
        self.assertIn("单独变身",a.lookup("化龙时带出残影")["art"]["read"])
        for brief in ("双手划出残像","给冰舞加残影"):
            packet={"task":"shots","instructions":""}
            a.attach(packet,{"brief":brief,"decisions":{}},None)
            self.assertNotIn("施受双方",packet["instructions"])
            self.assertEqual(list(packet["atlas"]["fx"]),["残像"])

    def test_action_choices_and_replacements(self):
        for q,key in (("把打断施法改为破招","破招"),("打断施法","蓄力技"),
                      ("把空中连击换成连段","连招"),("贴地连招，不要浮空连击","连招"),
                      ("连招手法","连招"),("接连招架","格挡反击"),("空中连段","浮空连击")):
            for stage in ("design","shots","preflight"):
                self.assertEqual(list(a.suggest(q,stage=stage)["fx"]),[key],q)
        self.assertEqual(a.find("先连招，再破招")["fx"],["连招","破招"])
        self.assertEqual(a.find("把连招换成远景")["fx"],["连招"])
        self.assertNotIn("fx",a.suggest("连招呼都没打，接连招手，破招牌，连段子都没说"))
        self.assertNotIn("fx",a.suggest("破招",{"fx":[]}))

    def test_narration_and_viewpoint_are_separate(self):
        for phrase in ("第一人称旁白","独白用第一人称","第一人称的心声","旁白改为第一人称",
                       "第一人称只用于解说","主观视角讲述往事","POV 只是标题","第一人称射击游戏的海报"):
            self.assertNotIn("第一人称",a.find(phrase+"，画面是固定远景").get("form",[]))
            self.assertIn("第一人称",a.find(phrase+"，下一镜切主观机位")["form"])
        for phrase in ("镜头第一人称","纸鸢的第一视角","以第一人称拍游戏海报","第一人称射击游戏","主观视角","POV","主观镜头"):
            self.assertEqual(a.find(phrase)["form"],["第一人称"])
        self.assertIn("第一人称",a.find("不要第一人称旁白，从猫眼里看出去")["form"])
        self.assertNotIn("第一人称",a.find("把主观机位换成越肩拍摄").get("form",[]))
        self.assertIn("第一人称",a.suggest("第一人称自述",{"form":["POV"]})["form"])
        self.assertNotIn("form",a.suggest("第一人称旁白，不用主观机位"))

    def test_viewpoint_is_not_a_spell(self):
        view=a.lookup("出水的瞬间用子弹时间绕拍")
        self.assertEqual(list(view["fx"]),["子弹时间"])
        self.assertNotIn("法术与异象的造型",view.get("art",{}).get("read",{}))
        shape=a.lookup("子弹时间里变身")
        self.assertIn("单独变身",shape["art"]["read"])

    def test_aliases_in_photography_and_motion_references(self):
        for text in ("焦外虚化，黑布吸收窗光。","货舱参考图和翻滚动作样片。","职业技能教程，机械手抓取零件。",
                     "自然光，机位不瞬移。","一镜到底\nNegative:\n人物瞬移，反重力，错误视角。"):
            got=a.lookup(text)
            self.assertFalse({"genre","fx","options"} & got.keys(),text)
            self.assertNotIn("法术与异象的造型",got.get("art",{}).get("read",{}))
        self.assertEqual(a.find("游戏技能。翻滚避开追击。")["fx"],["闪避"])
        self.assertEqual(a.find("法师施法同时背景虚化，展示影缚术。")["fx"],["影缚术"])
        self.assertEqual(a.find("负面：恐怖、仙术。\n正向：剪纸喜剧，纳米装甲。"),
                         {"genre":["喜剧"],"style":["剪纸"],"fx":["纳米装甲"]})
        self.assertIn("相位穿透",a.suggest("纸艺",{"fx":["虚化"]})["fx"])

    def test_unlisted(self):
        s=a.suggest("喜剧粘土",{"genre":[],"fx":["把声音装进地板"]})
        self.assertNotIn("genre",s)
        self.assertIn("custom",s["fx"]["把声音装进地板"])
        for bad in ("恐怖",dict(foo=[]),dict(fx="aa"),dict(genre=[10])):
            with self.assertRaises(ValueError):a.validate(bad)

    def test_exclusions_and_literals_are_not_design_requests(self):
        for text in ("禁止加入游戏技能和魔法。", "“仙术”只是台词。", "她低声说：“御剑！施法！”",
                     "删掉光晕，魔法和仙术一概不要。", "不需要再加入魔法，只拍锁。"):
            got=a.lookup(text)
            self.assertFalse({"fx","options"} & got.keys(),text)
            self.assertNotIn("法术与异象的造型",got.get("art",{}).get("read",{}),text)
        self.assertEqual(list(a.suggest("不要影子魔法和折叠术但要其他魔法")["options"]),["等价交换"])
        self.assertIn("法相",a.suggest("特别想要仙侠，但不要魔法。")["options"])
        self.assertNotIn("options",a.suggest("仙侠，不许使用任何法术。"))
        self.assertEqual(a.find("字幕是「惊悚」。首段用‘剪纸’，第二段不要剪纸改用水墨。"),
                         {"style":["剪纸","水墨写意"]})
        self.assertEqual(a.find("前半段别出现法术后半段只用影缚术"),{"fx":["影缚术"]})
        self.assertEqual(a.find("把传送门撤掉吧。来一句‘就你会隐身？’，拍成喜剧。"),{"genre":["喜剧"]})

    def test_optional_only(self):
        for s in ("魔法","玄幻","科幻特效","游戏特效"):
            t=a.suggest(s)
            self.assertNotIn("fx",t)
            self.assertEqual(len(t["options"]),3)
            self.assertTrue(all("after" in item for item in t["options"].values()))

    def test_writing(self):
        for model,family in zip(("doubao-seedance-2-5","HappyWan-1","可灵4.5","wan3.0-video-prime","wan2.6-i2v",
                                 "MiniMax-H3","veo-3.1","gen-4.5"),a.models()):
            self.assertEqual(a.model_card(model)["family"],family)
            text=a.lookup("",model,"text")["writing"]
            first=a.lookup("",model,"first")["writing"]
            self.assertNotIn("text_example",first)
            self.assertNotIn("first_example",text)
            self.assertNotEqual(text["text_example"],first["first_example"])
            self.assertNotIn("first_example",a.model_card(model,"first"))
        self.assertEqual(a.model_card("swan")["family"],"待核入口")
        self.assertIn("ref-en",a.model_card("H3","reference")["source"])
        self.assertIn("Text-to-Video",a.model_card("Runway","text")["source"])
        self.assertIn("Picture 1",a.lookup("","H3","first")["writing"]["first_example"])
        self.assertIn("<Picture 1>",a.lookup("","H3","last")["writing"]["last_example"])
        self.assertIn("Picture 2 (Shot 1)",a.lookup("","H3","ends")["writing"]["ends_example"])
        ref=a.lookup("","H3","reference")["writing"]
        self.assertIn("<Subject 1>",ref["reference_example"])
        self.assertIn("ref-en.txt",ref["source"])
        for mode in ("reference","edit","extend"):
            self.assertIn("subject_definitions",a.model_card("H3",mode)["write"])
        self.assertNotIn("subject_definitions",a.model_card("H3","text")["write"])
        self.assertIn("保留",a.model_card("unknown","edit")["write"])
        with self.assertRaises(ValueError):a.model_card("kling","fake")

    def test_kling_web_inputs_are_version_specific(self):
        for m in ("可灵4.5","kling-v4.5","Kling VIDEO 4.5 Preview"):
            r=a.model_card(m,"reference")
            self.assertEqual(r["edition"],"4.5 Preview")
            self.assertIn("不支持 Omni",r["input"])
        r=a.model_card("Kling 4.0","edit",True)
        self.assertTrue(r["edit_example"].startswith("Edit @Video1"))
        self.assertNotIn("Edit @Video1",a.model_card("可灵 4.0","reference",True)["reference_example"])
        self.assertIn("Flash",a.model_card("Kling-v4.0-flash","ends")["input"])
        timed=a.model_card("可灵 4.0","keyframes",True)
        self.assertIn("@Image2",timed["keyframes_example"])
        for m in ("Kling 4.0 Flash","可灵4.5","unknown"):
            self.assertNotIn("keyframes_example",a.model_card(m,"keyframes",True))
        for m in ("Kling","Kling 4.51","可灵 3.0 4.5秒","可灵14.5"):
            self.assertNotIn("edition",a.model_card(m))

    def test_compile_examples(self):
        out=a.demos()
        self.assertEqual(len(set(out.values())),len(a.models()))
        for name,s in out.items():self.assertEqual(s,a.models()[name]["example"])

    def test_reference_tasks_follow_their_own_interface(self):
        for model, field in (("doubao-seedance-2-5", "omni_reference_task_type"), ("HappyWan", "reference_task_type")):
            for mode in ("edit", "extend"):
                card = a.model_card(model,mode)
                self.assertIn(field+"="+mode,card["input"])
                self.assertNotIn("task_type",a.model_card(model,"first")["input"])
        self.assertIn("双向",a.model_card("HappyWan","extend")["input"])
        self.assertNotIn("双向",a.model_card("Wan2.7","extend")["input"])

    def test_wan_generation_changes_the_prompt_and_duration_basis(self):
        for m in ("wan3.0-video","Wan 3","通义万相3.0","万相 3.0","wan3.0-video-prime"):
            c=a.model_card(m,"extend")
            self.assertEqual(c["family"],"Wan 3.0")
            self.assertIn("含原片",c["input"])
            self.assertIn("wan3",c["source"])
            self.assertNotIn("reference_task_type",a.model_card(m,"edit")["input"])
        for m in ("swan3.0","Wan3.1","万相 3.04","wan2.7","HappyWan 3.0"):
            self.assertNotEqual(a.model_card(m,"extend")["family"],"Wan 3.0")
        self.assertIn("只传视频",a.model_card("happywan-prime-us","extend")["input"])
        self.assertIn("可配图",a.model_card("happywan-prime","edit")["input"])

    def test_tail_only_is_not_a_first_frame(self):
        c=a.lookup("","HappyWan","last")["writing"]
        self.assertIn("last_frame",c["input"])
        self.assertIn("尾图",c["last_example"])
        self.assertNotIn("first_example",c)
        self.assertNotIn("last_frame",a.model_card("unknown","last")["input"])

    def test_mode_without_inputs_and_continuations(self):
        # A bare model selection must not prescribe a start from scratch.
        for model in a.models():
            self.assertNotIn("text_example",a.lookup("",model)["writing"])
        for mode in ("edit","extend"):
            plan=proposal()
            job=plan["jobs"]["b"]
            plan["jobs"]={"v":job}
            plan["adapters"]["cam"].update(mode=mode,video=2,prompt_format="plain")
            with self.assertRaisesRegex(ValueError,"需要源片"):
                fixture.d.execute("plan",plan=plan)
            plan["jobs"]["src"]=dict(kind="video",file="source.mp4")
            plan["jobs"]["ref"]=dict(kind="video",file="motion.mp4")
            job["refs"]={"@视频1":"src","@视频2":"ref"}
            purpose={"edit":"源片书页只换成绢布","extend":"补到源片片头，落幅将要翻页"}[mode]
            job["prompt"]="【参考素材】\n@视频1 "+purpose+"\n@视频2 仅借抬腕速度。\n"+job["prompt"]
            got=fixture.d.execute("plan",plan=plan)["v"]["request"]
            self.assertEqual(got["mode"],mode)
            self.assertIn("@视频1 "+purpose,got["prompt"])
            self.assertIn("@视频2 仅借抬腕速度",got["prompt"])

    def test_gallery(self):
        with TemporaryDirectory() as folder:
            path=Path(folder)/"导演.html"
            a.gallery(path)
            page=path.read_text("utf8")
            self.assertNotIn("__ATLAS__",page)
            self.assertEqual(page.count("</script>"),1)
            self.assertIn(r"\u003cPicture 1>",page)
            with self.assertRaises(FileExistsError):a.gallery(path)

    def test_mixed_shots(self):
        shots=dict(a=dict(video_model="seedance2.5",video_mode="reference"),
                   b=dict(video_model="HappyWan",video_mode="first"),
                   c=dict(video_model="HappyWan",video_mode="first"),
                   d=dict(video_model="wan2.6",video_mode="first"))
        packet=dict(task="plan",instructions="")
        a.attach(packet,dict(brief="音乐短片",decisions=dict(shots=dict(shots=shots))),None)
        self.assertEqual([(r["guide"]["family"],r["shots"]) for r in packet["atlas"]["routes"]],
                         [("Seedance",["a"]),("HappyWan",["b","c"]),("Wan",["d"])])
        self.assertNotIn("黑伞",str(packet))
        self.assertEqual(len(a.suggest("魔法、仙术、游戏特效、科幻特效")["options"]),12)

    @skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),"no ffmpeg")
    def test_gif(self):
        with TemporaryDirectory() as folder:
            source=Path(folder)/"测试.mp4"
            dest=source.with_suffix(".gif")
            subprocess.run(["ffmpeg","-nostdin","-v","error","-f","lavfi","-i",
                            "testsrc2=s=96x64:r=20:d=3","-c:v","mpeg4",str(source)],check=True)
            d=gif_delivery.convert(source,dest,start=.5,seconds=2,width=72)
            self.assertEqual((d["frames"],d["height"],d["duration"]),(40,48,2))
            raw=dest.read_bytes()
            self.assertIn(b"NETSCAPE2.0\x03\x01\x00\x00",raw)
            with self.assertRaises(ValueError):gif_delivery.convert(source,dest)
            self.assertEqual(raw,dest.read_bytes())
            with self.assertRaises(ValueError):
                gif_delivery.convert(source,dest.with_name("bad.gif"),seconds=6,width=72)
            self.assertFalse(dest.with_name("bad.gif").exists())

    @skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),"no ffmpeg")
    def test_gif_tail_and_sparse_palette(self):
        with TemporaryDirectory() as folder:
            path=Path(folder)
            src=path/"计时.mp4"
            subprocess.run(["ffmpeg","-v","error","-f","rawvideo","-pixel_format","rgb24","-video_size","48x32",
                            "-framerate","24","-i","pipe:0","-c:v","mpeg4","-q:v","1",str(src)],
                           input=b"".join(bytes([20+i*9])*(48*32*3) for i in range(24)),check=True)
            short=gif_delivery.convert(src,path/"cut.gif",seconds=.42,fps=24,width=48)
            self.assertEqual((short["frames"],short["duration"]),(10,.42))
            tiny=gif_delivery.convert(src,path/"tiny.gif",seconds=.5,fps=3,width=48)
            self.assertEqual((tiny["frames"],tiny["duration"]),(2,.5))
            samples=subprocess.check_output(["ffmpeg","-v","error","-ignore_loop","1","-i",tiny["path"],
                                             "-vsync","0","-pix_fmt","gray","-f","rawvideo","pipe:1"])
            self.assertEqual(len(samples),2*48*32)
            self.assertGreater(samples[-1]-samples[0],25)
            with self.assertRaisesRegex(ValueError,"超出"):
                gif_delivery.convert(src,path/"over.gif",start=.6,seconds=.45,width=48)
            self.assertFalse((path/"over.gif").exists())


    @skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),"no ffmpeg")
    def test_gif_clock_and_wrap(self):
        with TemporaryDirectory() as folder:
            root=Path(folder)
            def sample(name,rate,poses,fps,seconds=None,keep=()):
                src=root/(name+".mkv")
                subprocess.run(["ffmpeg","-v","error","-f","rawvideo","-pixel_format","gray",
                                "-video_size","48x32","-framerate",rate,"-i","pipe:0","-c:v","ffv1",str(src)],
                               input=b"".join(bytes([28+i*3])*(48*32) for i in poses),check=True)
                out=gif_delivery.convert(src,src.with_suffix(".gif"),fps=fps,width=48,seconds=seconds,keep=keep)
                buf=subprocess.check_output(["ffmpeg","-v","error","-ignore_loop","1","-i",out["path"],
                        "-vf","settb=1/25,setpts=N","-r","25","-pix_fmt","gray","-f","rawvideo","pipe:1"])
                return [round((v-28)/3) for v in buf[::48*32]],out["review"]
            self.assertEqual(sample("匀速","48",range(48),24)[0],list(range(0,48,2)))
            self.assertEqual(sample("收尾","30000/1001",range(60),30,2)[0],list(range(60)))
            self.assertEqual(sample("刻度","24",range(51),24)[0],list(range(51)))
            ending=[0]*58+[1]*2+[2]*6
            self.assertEqual(sample("落点","60",ending,20,1,[.98])[0],[0]*19+[1])
            for pins in ([.16,.17],[1.0],[-.0000001]):
                with self.assertRaisesRegex(ValueError,"保留时刻"):
                    gif_delivery.convert(root/"落点.mkv",root/"越界.gif",seconds=1,keep=pins)
            poses=[0]*3+list(range(1,19))+[0]*3
            seq,note=sample("停顿","24",poses,24)
            self.assertEqual(seq,poses)
            self.assertIn("尾3帧与头3帧同画，连停0.25秒",note)


class RoundTrip(TestCase):
    setUp=fixture.Direction.setUp
    do=fixture.Direction.do
    send=fixture.Direction.send

    def test_exclusions_reach_each_handoff(self):
        text="不做恐怖，不使用任何魔法、仙术或游戏技能，只拍旧钥匙转动。"
        p=self.do("begin",brief=text,music_policy="off")
        for step in ("scope","story","design","shots"):
            self.assertEqual(p["task"],step)
            self.assertEqual(p["brief"],text)
            self.assertNotIn("atlas",p)
            self.assertNotIn("法术与异象的造型",p.get("art",{}).get("read",{}))
            if step!="shots":
                p=self.send(p,dict(fixture.draft(step),assets={}) if step=="design" else fixture.draft(step))

    def through(self,mode):
        p=self.do("begin",brief="黏土定格惊悚短片，施展影缚术",music_policy="off")
        self.assertIn("惊悚",p["atlas"]["genre"])
        p=self.send(p,dict(fixture.draft("scope"),palette=dict(genre=["喜剧"])))
        self.assertEqual(list(p["atlas"]["genre"]),["喜剧"])
        p=self.send(p,fixture.draft("story"))
        self.assertEqual(list(p["atlas"]["style"]),["黏土定格"])
        p=self.send(p,dict(画风="黏土",构图="侧视",光色="冷",assets={}))
        rows=dict(v=dict(action="纸角展开成屋顶",camera="侧拍",continuity="纸角",refs=[],
                         video_model="kling-v4.5",video_mode=mode,palette=dict(fx=["御剑"],genre=[])))
        p=self.send(p,dict(排时与声音="八秒",镜间承接="纸角",shots=rows))
        self.assertIn("御剑",p["atlas"]["by_shot"]["v"]["fx"])
        self.assertEqual(p["atlas"]["by_shot"]["v"]["genre"],{})
        self.assertEqual(p["atlas"]["routes"][0]["guide"]["family"],"Kling")
        plan=proposal()
        plan["jobs"]={"v":plan["jobs"]["b"]}
        plan["adapters"]["cam"]["model"]="kling-v4.5"
        return self.send(p,dict(plan=plan))

    def test_commit(self):
        p=self.through("text")
        self.assertEqual(p["atlas"]["writing"]["mode"],"text")
        self.assertNotIn("genre",p["atlas"])
        self.assertEqual(list(p["atlas"]["fx"]),["御剑"])
        self.assertNotIn("text_example",p["atlas"]["writing"])
        fixture.preflight(self,p)

    def test_conflict(self):
        with self.assertRaisesRegex(ValueError,"实传模式"):self.through("first")
