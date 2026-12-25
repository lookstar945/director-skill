"""Offline integration tests for story fidelity, sound routing and research freshness."""
from datetime import date
from pathlib import Path
import json
import unittest
from unittest.mock import patch

import director
import trendcheck


def example(name):
    path=Path(__file__).resolve().parents[1]/"assets"/(name+".json")
    return json.loads(path.read_text(encoding="utf-8-sig"))


class Story(unittest.TestCase):
    def setUp(self):
        self.p=example("storylink")
        self.a,self.b,self.c=self.p["direction"]["beats"]
        self.video=self.p["jobs"]["table"]
        self.edit=self.p["edit"]
        self.lock=self.p["locks"][0]

    def plan(self):
        return director.execute("plan",plan=self.p)

    def bad(self,why):
        with self.assertRaisesRegex(ValueError,why):
            self.plan()

    def test_mouth_conflicts_with_speaker(self):
        self.video["beats"][0]["mouth"]="儿子"
        self.bad("动嘴者")

    def test_mouth_conflicts_between_records(self):
        self.video["beats"][0]["mouth"]="画外"
        self.bad("口型归属")
        self.a["mouth"]="画外"
        self.plan()

    def test_never_send_notes(self):
        full=self.plan()
        for name in ("direction","locks","script"):
            self.p.pop(name)
        self.assertEqual(full,self.plan())
        self.assertNotIn("{{",full["table"]["request"]["prompt"])

    def test_before_edit(self):
        self.p.pop("edit")
        self.lock["text"]="临时加的一句"
        self.bad("锁定内容缺失")

    def test_original(self):
        self.p["script"]="另一个故事"
        self.bad("原稿不符")

    def test_quoted_source_gap(self):
        from beatgaps import original_lines
        self.assertEqual(original_lines(self.p),[])
        self.p["script"]+='\n儿子重复“你爸加班。”'
        self.assertEqual(original_lines(self.p),[{"line":2,"quote":"你爸加班。"}])

    def test_actor_stage(self):
        self.p["voices"]["老年母亲"]=dict(self.p["voices"].pop("母亲"),actor="母亲")
        self.video["prompt"]=self.video["prompt"].replace("voice:母亲","voice:老年母亲")
        self.video["beats"][0]["speaker"]=self.lock["speaker"]="老年母亲"
        self.plan()
        self.p["voices"]["老年母亲"]["actor"]="儿子"
        self.bad("动嘴者")

    def test_locked_speech_source(self):
        self.lock["source"]="改成帮她把碗推到父亲的位置"
        self.bad("台词在原稿")

    def test_missing_lock_binding(self):
        del self.lock["at"]
        self.bad("缺关键拍")

    def test_line_in_setup(self):
        self.video["prompt"]=self.video["prompt"].replace("你爸加班。","嗯。").replace("【逐镜演绎】","你爸加班。\n【逐镜演绎】")
        self.bad("原句须在逐镜")

    def test_voice_identity(self):
        self.lock["speaker"]="儿子"
        self.bad("发声人错位")

    def test_cut_belongs_to_other_beat(self):
        self.lock["event"]="多摆"
        self.bad("未落在锁定拍")

    def test_wrong_shot(self):
        self.b["shot"]=1
        self.bad("证据落错镜次")

    def test_eye_line_and_light(self):
        self.c["av"]["light"]="正午顶光"
        self.bad("缺视听证据 light")

    def test_missing_voice_performance(self):
        self.a["av"]["voice"]="带哭腔"
        self.bad("缺视听证据 voice")

    def test_forgot_carry(self):
        del self.c["expect"]["包"]
        self.bad("漏核状态")

    def test_wrong_lane(self):
        self.edit["clips"][1]["lane"]="童年"
        self.bad("分线矛盾")

    def test_cut_boundary(self):
        self.edit["clips"][1]["enter_state"]["包"]="腿边"
        self.bad("入态与关键拍矛盾")

    def test_contradictory_end(self):
        self.edit["clips"][1]["leave_state"]={"包":"胸前"}
        self.bad("出态与关键拍矛盾")

    def test_minimum_hold(self):
        self.edit["observed_spans"]={"door":[[0.5,3.8]]}
        self.bad("净时长不足")

    def test_mic_and_picture(self):
        self.edit["observed_speech"]={"table":{"1":[2,3.3]}}
        data,_,_=director.compile_plan(self.p,director.routes(self.p))
        item=director.timeline(data,None)["clips"][0]
        self.assertEqual(item["protect"],[[2,3.3]])
        self.assertEqual(item["keep"],[[.5,4.5],[4.5,8.5]])

    def test_bad_audio_measurement(self):
        self.edit["observed_speech"]={"table":{"1":[1,5]}}
        self.bad("实测对白超出")

    def test_echo(self):
        self.p.pop("edit")
        self.p["jobs"]["remember"]={"kind":"voice","track":"inner","speaker":"母亲",
                                    "file":"inputs/remember.wav","transcript":"你爸加班。"}
        self.video["beats"][1].update(voice="remember",speech=1,parallel=1,echo_of=1)
        self.plan()
        self.video["beats"][1]["echo_of"]=2
        self.bad("早先同句")

    def test_two_timelines_and_narrator(self):
        self.p=example("production")
        d=self.p["direction"]=example("direction")
        d["lanes"]={"现在":["现在.铜表"],"过去":["过去.铜表"]}
        for b,l in zip(d["beats"],["现在","过去","现在"]):
            b["lane"]=l
        self.p["locks"][1].update(at="记起父亲",speaker="成年回忆者",event="听到")
        self.p["edit"]["voices"][0]["cue"]="听到"
        self.p["edit"]["story"].insert(2,"听到")
        self.plan()
        d["beats"][1].update(change={"现在.铜表":"桌上"},cause="拧动")
        self.bad("越线")

    def test_assemble_observed_bounds(self):
        self.p.pop("edit")
        project=object.__new__(director.Project)
        project.watch_wait={}
        project.source=self.p
        project.profiles=director.routes(self.p)
        project.jobs=director.compile_plan(self.p,project.profiles)[0]["jobs"]
        project.base=Path.cwd()
        project.db={"revision":1}
        project.records={k:dict(path=k,duration=v["seconds"],phase="approved")
                         for k,v in project.jobs.items()}
        for c in self.edit["clips"]:
            c.pop("src")
        self.edit.pop("target")
        self.edit["observed_spans"]={"door":[[.25,5.6]]}
        with patch("roughcut.probe",return_value=(10,True)):
            result=project.assemble(self.edit)["edit"]
        self.assertEqual(result["clips"][1]["src"],[.25,5.6])
        self.assertEqual(result["target"],13.35)


class Freshness(unittest.TestCase):
    def setUp(self):
        self.note={"since":"2026-01-01","checked":"2026-01-04","review_by":"2026-01-06",
                   "platform":"甲","meaning":"自嘲","audience":"本地",
                   "evidence":[dict(kind=kind,date="2026-01-02",origin=key,url="https://example.org/"+key,
                                    meaning="自嘲",platform="甲") for kind,key in [("usage","A"),("trend","B")]]}
        self.signal=self.note["evidence"][1]

    def status(self,day=5,platform="甲",audience="本地"):
        return trendcheck.check(self.note,date(2026,1,day),platform,audience)

    def test_fresh_not_auto_verified(self):
        self.assertIn("人工",self.status())

    def test_rename(self):
        self.signal["meaning"]="讽刺"
        self.assertIn("语境",self.status())

    def test_new_release(self):
        self.assertIn("复查",self.status(7))
        self.assertIn("平台",self.status(platform="乙"))
        self.assertIn("圈层",self.status(audience="其他"))

    def test_reposts(self):
        self.signal["url"]="https://example.org/A?utm_source=shared#copy"
        self.assertIn("不宣称",self.status())
        self.signal.update(url="https://example.org/B",origin="A")
        self.assertIn("不宣称",self.status())

    def test_older_usage(self):
        self.note["evidence"][0]["date"]="2025-12-31"
        self.assertIn("退回",self.status())

    def test_future_evidence(self):
        self.signal["date"]="2026-01-05"
        with self.assertRaisesRegex(ValueError,"晚于"):
            self.status()


if __name__=="__main__":
    unittest.main()

