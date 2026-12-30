"""Synthetic projects and text only. No provider, generated picture or billable work."""
from unittest import TestCase
from unittest.mock import patch
import art_direction as art
import director
import director_worker
import prompt_atlas
import test_conductor as fixture
from test_production_flow import proposal


class DesignNotes(TestCase):
    def test_concrete(self):
        items=art.guidance("design",set(art.TOPICS))
        self.assertIn("眉弓",items["选角和衣装"])
        self.assertIn("湿瓷砖",items["光色和材料"])
        self.assertIn("受力",items["character-look"])
        self.assertIn("裁片或织向",items["atelier"])
        self.assertIn("主色",items["art-direction"])
        self.assertIn("瓷牙",items["法术与异象的造型"])
        self.assertEqual(len(items),9)

    def test_unseen(self):
        self.assertNotIn("character",art.topics("无人物的室内空镜，桌上放着角色照片"))
        self.assertIn("character",art.topics("角色定妆",[]))
        self.assertIn("scene",art.topics("街景"))
        self.assertIn("prop",art.topics("道具设计"))
        self.assertIn("fx",art.topics("影缚术",atlas={"fx":{"影缚术":{}}}))

    def test_guide_lookup(self):
        direct=prompt_atlas.lookup("给补风筝的女匠写提示词，她要缝住山崩")["art"]["read"]
        self.assertIn("选角和衣装",direct)
        self.assertIn("空间和陈设",direct)
        keep=prompt_atlas.lookup("按原图照拍女匠")["art"]["read"]
        self.assertIn("按事实设计",keep)
        self.assertNotIn("选角和衣装",keep)
        notes=prompt_atlas.lookup("定妆，手套特效，粘土定格")["art"]["read"]
        self.assertIn("选角和衣装",notes)
        self.assertIn("器物与生物",notes)
        self.assertIn("法术与异象的造型",notes)
        self.assertNotIn("art",prompt_atlas.lookup("*"))
        self.assertNotIn("art",prompt_atlas.lookup("仅调整音量"))

    def test_suggestions_are_narrow(self):
        design=dict(画风="电影感，细腻",光色="高级光影",构图="电影级构图",
                    assets={"a":dict(role="character",design="精致绝美"),
                            "b":dict(role="prop",design="高级感，黄铜把手右端磨亮")})
        self.assertEqual(set(art.weak_design(design)),{"画风","光色","构图","assets.a.design"})
        self.assertFalse(art.weak_design(dict(画风="写实3D",光色="右窗暖光",构图="人靠右")))

    def test_uses_are_scoped(self):
        rows={"wide":{"uses":{"coat":["背面"],"other":["纹样"]}},
              "close":{"uses":{"coat":["接缝"]}}}
        records={"coat":dict(phase="approved",usable_for={"背面":"开叉","肩":"翻领"}),
                 "other":dict(phase="review",usable_for={"纹样":"点"})}
        self.assertEqual(art.selected_uses(rows,records),{"wide":{"coat":{"背面":"开叉"}}})

    def test_rechecked_image_is_scoped_to_current_bytes(self):
        item = dict(sha256="old",usable_for={"背影":"斜肩","袖口":"裂缝"})
        frame = dict(uses={"a":["背影"]},recheck={"a":item})
        record = dict(phase="approved",sha256="old")
        def read():
            return art.selected_uses({"f":frame},{"a":record})
        self.assertEqual(read(),{"f":{"a":{"背影":"斜肩"}}})
        record["sha256"]="new"
        self.assertEqual(read(),{})

    def test_only_visual(self):
        for step in ("order","claim","authorize","review","ingest","blocked","done"):
            p={"task":step}
            art.attach(p,{}, {},kind="audio")
            self.assertNotIn("art",p)


class ThroughDirector(TestCase):
    setUp=fixture.Direction.setUp
    do=fixture.Direction.do
    send=fixture.Direction.send
    first=fixture.Direction.first
    start=fixture.Direction.start
    review=fixture.Direction.review
    approve=fixture.Direction.approve

    def to_design(self,brief,**kwargs):
        p=self.do("begin",brief=brief,**kwargs)
        p=self.send(p,fixture.draft("scope"))
        return self.send(p,fixture.draft("story"))

    def test_costume_is_supplied_to_writer(self):
        p=self.to_design("写实3D，设计领航员角色和船舱布景")
        self.assertIn("art",p)
        original=director_worker.request(p)
        self.assertIn("让",original)
        self.assertIn("低头、开口、侧转",original)
        self.assertIn("磨白的包边",original)
        self.assertIn("替换例子",original)
        self.assertIn("删掉风格赞词",director_worker.request(p,dict(画风="电影感")))
        self.assertEqual(self.do("next")["ticket"],p["ticket"])
        with patch.object(art,"excerpt",return_value="另一份美术说明"):
            self.assertNotEqual(self.do("next")["ticket"],p["ticket"])

    def test_image_only_and_vague_design(self):
        p=self.to_design("粘土角色和洗衣房场景",until="assets")
        self.assertIn("黏土定格",p["atlas"]["style"])
        self.assertIn("character-look",p["art"]["read"])
        p=self.send(p,dict(self.design,光色="电影级光影"))
        self.assertEqual(p["task"],"bases")
        self.assertIn("光色",p["art"]["revise"])
        self.assertIn("从设计到单张图",p["art"]["read"])
        self.assertEqual(p["remaining"],0)

    def test_actual_reference_scope(self):
        p=self.review()
        self.assertIn("核对与返修",p["art"]["read"])
        p=self.approve(p)
        row=self.shots["shots"]["v"]
        row["refs"]=["street"]
        row["uses"]={"street":["布局"]}
        p=self.send(p,self.shots)
        self.assertEqual(p["art"]["approved_uses"]["v"],{"street":{"布局":"主街窗台位置可辨"}})

    def test_protected_material(self):
        p=self.to_design("人物服装照拍",adaptation="faithful")
        self.assertIn("按事实设计",p["art"]["read"])
        self.assertNotIn("选角和衣装",p["art"]["read"])

    def test_legacy(self):
        with fixture.legacy_start():
            p=self.first()
            self.assertNotIn("art",p)
            self.assertIn("character-look",p["guides"])

    def test_the_clue_is_in_provider_text(self):
        p=self.to_design("悬疑短片，铝箱盖右后角藏着线索",music_policy="off")
        p=self.send(p,dict(画风="写实，磨砂铝面",光色="卷帘门下冷白光",构图="俯看箱盖，后沿在上",assets={}))
        self.assertIn("从分镜到生成词",p["art"]["read"])
        clue="水珠围出一块左上角缺了一口的长方形干面"
        row=dict(action=clue,camera="俯视铝箱",continuity="干面留在右后角",refs=[])
        p=self.send(p,dict(排时与声音="八秒",镜间承接="右后角",shots={"v":row}))
        plan=proposal()
        plan["jobs"]={"v":plan["jobs"]["b"]}
        text="俯看鱼摊里的磨砂铝箱。门外白光沿箱盖向后走，到右后角，"+clue+"。"
        plan["jobs"]["v"]["prompt"]="【逐镜演绎】\n"+text
        plan["adapters"]["cam"]["prompt_format"]="plain"
        self.assertEqual(director.execute("plan",plan=plan)["v"]["request"]["prompt"],text)
        p=self.send(p,dict(plan=plan))
        self.assertIn("核对与返修",p["art"]["read"])
        self.assertIn(clue,str(p["preflight"]["shots"]))
        self.assertNotIn("领航员",str(p["preflight"]["shots"]))
        fixture.preflight(self,p)
