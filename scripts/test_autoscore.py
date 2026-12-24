"""Metadata fixtures only, no network, providers or music."""
import json
import unittest
from copy import deepcopy
from pathlib import Path
from datetime import datetime,timezone
import autoscore as auto
import musictrends as trends


def example(name):
    return json.loads((Path(__file__).resolve().parents[1]/"assets"/(name+".json")).read_bytes())


NOW=datetime(2026,10,1,9,tzinfo=timezone.utc)


def chart(at="2026-10-01T08:00:00Z",artist="虚构曲库",rank=1):
    return dict(chart="douyin",source="test",at=at,
                rows=[dict(title="示例甲",artist=artist,rank=rank)])


class Charts(unittest.TestCase):
    def test_time(self):
        for at in ("2026-09-30T07:59:00Z","2026-10-01T10:00:00Z"):
            r=trends.refresh([],imports=[chart(at)],now=NOW)
            self.assertTrue(r["warnings"])
            self.assertEqual(r["charts"],[])

    def test_unavailable(self):
        def fail(url):
            raise TimeoutError()
        r=trends.refresh(["douyin"],{"charts":[chart()]},now=NOW,reader=fail)
        self.assertTrue(r["warnings"])
        self.assertEqual(r["charts"][0]["at"],chart()["at"])

    def test_stale_snapshot(self):
        p=example("autoscore")
        r=auto.propose(**p,snapshot={"charts":[chart("2026-09-19T00:00:00Z")]},now=NOW)
        self.assertFalse(r["shortlist"])
        self.assertEqual(r["review"][0]["options"][0]["trend"],0)

    def test_binding(self):
        song=example("autoscore")["library"][0]
        for artist in ("","同名翻唱"):
            self.assertFalse(trends.popularity(song,[chart(artist=artist)],["douyin"])[0])
        song["confirmed"]=[["douyin",chart()["at"],1]]
        self.assertEqual(trends.popularity(song,[chart(artist="")],["douyin"])[0],6)

    def test_movement(self):
        prev={"charts":[chart("2026-10-01T04:00:00Z",rank=12)]}
        data=trends.refresh([],prev,[chart()],now=NOW)
        p=example("autoscore")
        x=auto.propose(**p,snapshot=data,now=NOW)
        self.assertEqual(x["review"][0]["options"][0]["evidence"][0]["rise"],11)

    def test_music_not_hot_search(self):
        r=trends.refresh(["douyin"],now=NOW,reader=lambda _: "普通热点榜")
        self.assertFalse(r["charts"])
        self.assertTrue(r["warnings"])

    def test_untrusted_source(self):
        with self.assertRaises(ValueError):
            trends.refresh(["https://example.invalid"])

    def test_apple(self):
        feed=dict(updated="Thu, 01 Oct 2026 06:00:00 +0000",id=trends.SOURCES["apple-us"],
                  results=[dict(name="A",artistName="B")])
        x=trends.refresh(["apple-us","apple-cn"],now=NOW,reader=lambda _:json.dumps(dict(feed=feed)))
        self.assertEqual([c["chart"] for c in x["charts"]],["apple-us"])

    def test_bilibili(self):
        def read(url):
            rows={"2026":[dict(ID=17,publish_time=NOW.timestamp())]} if "all_period" in url else [
                dict(rank=1,music_title="A",singer="B")]
            return json.dumps(dict(data=dict(list=rows)))
        r=trends.refresh(["bilibili"],now=NOW,reader=read)
        self.assertEqual(r["charts"][0]["rows"][0]["artist"],"B")


class Scoring(unittest.TestCase):
    def setUp(self):
        self.p=example("autoscore")
        self.b=self.p["brief"]
        self.e=self.p["edit"]
        self.t,self.u=self.p["library"]

    def draft(self):
        return auto.propose(**self.p)

    def test_draft(self):
        old=deepcopy(self.p)
        r=self.draft()
        self.assertEqual(old,self.p)
        self.assertTrue(r["pending"])
        self.assertEqual(r["duck_windows"],[[2,4]])
        self.assertEqual(r["edit"]["score"][0]["src"],[10.5,17.5])
        self.assertEqual([c["kind"] for row in r["review"] for c in row["options"]],["instrumental","singing"])
        self.assertEqual(r["adjustments"],[dict(before=14,after=14.2)])
        self.assertAlmostEqual(auto.layout(r["edit"])[1],20)
        self.assertFalse(r["edit"]["score"][0]["verified"])

    def test_avoid_talking(self):
        self.e["duck_db"]=0
        with self.assertRaises(ValueError):
            self.draft()

    def test_unbound(self):
        self.t["file"]="https://invalid.example/file"
        with self.assertRaises(ValueError):
            self.draft()

    def test_no_flex(self):
        self.e["clips"][1]["gain"]=1
        self.assertEqual(self.draft()["edit"]["clips"],self.e["clips"])

    def test_handles(self):
        self.b["flex"][0]["left_usable"]=[0,6]
        self.assertEqual(self.draft()["edit"]["clips"],self.e["clips"])

    def test_protected_cut(self):
        self.b["lock"]=[[13.95,14.25]]
        self.assertEqual(self.draft()["edit"]["clips"],self.e["clips"])

    def test_weak_attack(self):
        self.u["parts"][1]["estimated"]=True
        self.assertEqual(self.draft()["edit"]["clips"],self.e["clips"])

    def test_silence(self):
        self.e["no_score"]=[[6,10]]
        self.assertEqual(len(self.draft()["edit"]["score"]),1)

    def test_lyrics(self):
        for change in [dict(meaning_ok=False),dict(words=[[10,12]])]:
            self.u["parts"][1]=dict(example("autoscore")["library"][1]["parts"][1],**change)
            self.assertFalse(self.draft()["review"][1]["options"])

    def test_use_scope(self):
        self.b["use"]="另一个用途"
        self.assertEqual(self.draft()["edit"],self.e)

    def test_missing_rights(self):
        self.t["authorized"]=False
        self.u["rights"]=""
        self.assertEqual(self.draft()["edit"],self.e)

    def test_specific(self):
        self.b["scenes"][1]["only"]="missing"
        self.assertFalse(self.draft()["review"][1]["options"])

    def test_guard(self):
        for change in (dict(music_mode="off"),dict(video_only=True),dict(music={}),dict(score=[{}])):
            with self.assertRaises(ValueError):
                auto.propose(dict(self.e,**change),self.b,[])

    def test_no_request(self):
        self.b["requested"]=False
        with self.assertRaises(ValueError):
            self.draft()

    def test_no_library(self):
        x=auto.propose(self.e,self.b,[],snapshot=dict(charts=[chart()]),now=NOW)
        self.assertEqual(x["edit"],self.e)
        self.assertTrue(x["shortlist"])

    def test_story_over_rank(self):
        t=deepcopy(self.t)
        t.update(asset="match",title="unranked")
        self.t["parts"][0]["tags"]=["克制"]
        self.p["library"].append(t)
        x=auto.propose(**self.p,snapshot=dict(charts=[chart()]),now=NOW)
        self.assertEqual(x["edit"]["score"][0]["asset"],"match")

    def test_imported_job(self):
        p=example("flow")
        del p["edit"]["video_only"],self.b["flex"]
        p["edit"]["music_mode"]="existing"
        p["jobs"]["a"]=dict(kind="music",file=self.t["file"])
        self.b["scenes"]=self.b["scenes"][:1]
        r=auto.project_plan(p,self.b,[self.t])
        self.assertNotIn("file",r["edit"]["score"][0])
        self.assertNotIn("score",p["edit"])
