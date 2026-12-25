"""Offline failure injection for saved v1 projects and transport recovery."""
import os
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import subprocess
import sys
import unittest
from unittest.mock import patch, MagicMock

import director
import impact
import providers
import project_io


def proposal():
    return dict(version=1,jobs={key:dict(kind="image",role="scene",subject=key,
                reason="requested",route="fal-still",prompt="阴天的庭院"+key) for key in ("a","b")})


class Integrity(unittest.TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base=Path(tmp.name).resolve()
        self.pr=director.Project(self.base,proposal())

    def test_nested_duplicate_config_and_preflight(self):
        f=self.base/"routes.json"
        f.write_text('{"x":{"driver":"queue","base":"https://one.invalid","base":"https://two.invalid"}}')
        with patch.dict(os.environ,CINE_CONFIG=str(f)):
            for call in (providers.profiles,lambda:impact.load(f),lambda:director.read(f)):
                with self.subTest(call=call):
                    self.assertRaisesRegex(ValueError,"重复",call)

    def test_ambiguous_submission_never_retried(self):
        opener=MagicMock()
        opener.open.return_value.__enter__.return_value.read.return_value=b'{"request_id":"first","request_id":"last"}'
        with patch.dict(os.environ,FAL_KEY="offline"),patch.object(providers.http,"build_opener",return_value=opener),patch.object(providers,"poll") as poll:
            self.pr.step("a")
            self.pr.advance(1,0,0)
            self.assertEqual(self.pr.records["a"]["phase"],"unknown")
            self.assertEqual(opener.open.call_count,1)
            poll.assert_not_called()

    def test_unbound_legacy_queue_requires_original_profile(self):
        self.pr.update("a","queued",request_id="id1")
        self.pr.profiles["fal-still"]["base"]="https://other.invalid"
        with patch.object(providers,"poll",return_value=None) as poll:
            self.pr.advance(1,0,0)
            poll.assert_not_called()
        self.assertEqual(self.pr.records["a"]["phase"],"queued")

    def test_valid_legacy_queue_can_poll(self):
        self.pr.update("a","queued",request_id="id1")
        with patch.object(providers,"poll",return_value=None) as poll:
            self.pr.advance(1,0,0)
            poll.assert_called_once()
        self.assertEqual(self.pr.records["a"]["phase"],"queued")

    def test_recovery_cannot_steal_receipt(self):
        self.pr.update("a","queued",request_id="same")
        self.pr.update("b","sending")
        p=director.Project(self.base)
        self.assertEqual(p.records["b"]["phase"],"unknown")
        self.assertRaises(ValueError,p.resolve,"b","回单核对","same")
        self.assertEqual(p.records["b"]["phase"],"unknown")
        p.resolve("b","回单核对","different")
        self.assertEqual(p.records["b"]["phase"],"queued")

    def test_recovery_rejects_changed_endpoint(self):
        self.pr.update("a","unknown",endpoint="stale")
        self.assertRaises(ValueError,self.pr.resolve,"a","核对","id1")
        self.assertEqual(self.pr.records["a"]["phase"],"unknown")

    def test_failed_write_removes_only_own_stage(self):
        prior=self.pr.path.read_bytes()
        keep=self.base/".another.tmp"
        keep.write_bytes(b"other")
        self.assertRaises(ValueError,director.write,self.pr.path,{"bad":float("nan")})
        self.assertEqual(prior,self.pr.path.read_bytes())
        self.assertEqual(list(self.base.glob("*.tmp")),[keep])

    def reviews(self):
        for key in ("a","b"):
            self.pr.update(key,"review",sha256=key)
        return {k:dict(sha256=k,accept=k=="a",note="实物核对") for k in ("a","b")}

    def test_batch_commits_once_preserving_events(self):
        items=self.reviews()
        with patch.object(director,"write",wraps=director.write) as write:
            self.pr.review(items)
            self.assertEqual(write.call_count,1)
        d=director.read(self.pr.path)
        self.assertEqual([e[1:] for e in d["log"][-2:]],[["a","approved"],["b","rejected"]])

    def test_batch_failure_preserves_both_records(self):
        items=self.reviews()
        old=deepcopy(self.pr.db)
        with patch.object(director,"write",side_effect=OSError("disk")):
            self.assertRaises(OSError,self.pr.review,items)
        self.assertEqual(old,director.read(self.pr.path))
        self.assertEqual(self.pr.db,old)
        self.assertIs(self.pr.records,self.pr.db["records"])

    def test_computed_reports_cannot_be_inherited_from_input(self):
        p=proposal()
        stale=dict(_inspection={},_style_review={},_previs={},_sizes={})
        p.update(stale)
        p["jobs"]["a"]["_capture"]={"source":"gone"}
        original=deepcopy(p)
        data,_,_=impact.compiled(p,include_data=True)
        self.assertFalse(stale.keys() & data.keys())
        self.assertNotIn("_capture",data["jobs"]["a"])
        self.assertEqual(p,original)

    def test_boolean_is_not_a_version(self):
        self.assertRaises(ValueError,impact.compiled,dict(proposal(),version=True))

    def test_exclusive_stage_keeps_foreign_temp(self):
        keep=self.base/".existing.tmp"
        keep.write_bytes(b"owned")
        with patch.object(project_io.uuid,"uuid4",return_value=MagicMock(hex="existing")):
            self.assertRaises(FileExistsError,director.write,self.pr.path,{})
        self.assertEqual(keep.read_bytes(),b"owned")

    def test_publication_is_all_or_nothing(self):
        target=self.base/"delivery-test"
        with self.assertRaises(OSError):
            with project_io.publish_directory(target) as stage:
                stage.mkdir()
                (stage/"film.mp4").write_bytes(b"partial")
                raise OSError("disk")
        self.assertFalse(target.exists())
        self.assertFalse(list(self.base.glob(".cine-stage-*")))
        with project_io.publish_directory(target) as stage:
            stage.mkdir()
            (stage/"checksums.json").write_bytes(b"{}")
            self.assertFalse(target.exists())
        with self.assertRaises(FileExistsError):
            with project_io.publish_directory(target):
                self.fail()
        self.assertEqual((target/"checksums.json").read_bytes(),b"{}")

    def test_style_failure_does_not_leave_half_a_report(self):
        import styleproof
        def fail(pr,key,dest,*args):
            dest.mkdir(parents=True)
            (dest/"01.png").write_bytes(b"partial")
            raise ValueError("decode")
        folder=self.pr.media/"inspection"
        with patch.object(styleproof,"sample",side_effect=fail):
            self.assertRaisesRegex(ValueError,"decode",styleproof.inspect,self.pr,"a",folder,{})
        self.assertEqual(list(self.pr.media.iterdir()),[])

    def test_agent_and_queue_packet_match(self):
        j=dict(kind="video",mode="text",prompt="远山",native=False,seconds=5,
               delivery="clip",options={},_capture={},_seams={},wait_for=["a"])
        self.assertEqual(providers.make_body(dict(driver="queue",model="demo"),j,{}),
                         dict(director.packet(j),model="demo",inputs={}))
        self.assertEqual(set(director.packet(j)),{"kind","mode","prompt","native","seconds","delivery","options"})

    def test_concurrent_receipts_are_bound_once(self):
        with patch.dict(os.environ,FAL_KEY="offline"),patch.object(providers,"submit",return_value="one"), \
                patch.object(providers,"poll",return_value=None) as poll:
            self.pr.advance(2,2,0)
            self.assertEqual(sorted(x["phase"] for x in self.pr.records.values()),["queued","unknown"])
            self.assertEqual(poll.call_count,1)
            self.pr.advance(2,0,0)
            self.assertEqual(poll.call_count,2)

    def test_isolated_reverse_cli(self):
        script=Path(__file__).resolve().with_name("reverse.py")
        subprocess.run([sys.executable,"-I","-B",str(script),"-h"],cwd=self.base,
                       check=True,capture_output=True,timeout=20)

    def test_stored_v1_defaults_match_preview(self):
        self.assertEqual(self.pr.source["prop_default"],"single")
        old=director.read(self.pr.path)
        del old["plan"]["prop_default"]
        director.write(self.pr.path,old)
        preview=impact.compiled(old,include_data=True)[0]
        restored=director.Project(self.base)
        self.assertEqual(preview["prop_default"],"three")
        self.assertEqual(restored.data,preview)
        self.assertEqual(impact.compare(old,proposal())["direct"],[])
        self.assertEqual(director.Project(self.base,proposal()).source["prop_default"],"three")

    def test_pending_review_lost_requires_explicit_revision(self):
        self.pr.update("a","review",path="missing.png",sha256="lost")
        p=director.Project(self.base)
        self.assertEqual(p.db["changed"],["a"])
        with patch.object(providers,"submit") as submit:
            self.assertRaises(ValueError,p.advance,1,1,0)
            submit.assert_not_called()
        self.assertEqual(p.db["history"][-1][1]["sha256"],"lost")
        self.assertNotIn("changed",director.Project(self.base,proposal()).db)

    def test_old_duplicate_queue_must_be_resolved_before_polling(self):
        for k in ("a","b"):
            self.pr.update(k,"queued",request_id="same")
        with patch.object(providers,"poll",return_value=None) as poll:
            self.pr.advance(2,0,0)
            poll.assert_not_called()
            self.assertTrue(all(row["phase"]=="queued" for row in self.pr.records.values()))
            self.pr.resolve("b","核单确认重复记录未受理",no_order=True)
            self.pr.advance(2,0,0)
            poll.assert_called_once()

    def test_no_direct_replay_of_in_doubt_order(self):
        self.pr.update("a","unknown")
        with patch.object(providers,"submit") as submit:
            self.assertRaises(ValueError,self.pr.step,"a")
            submit.assert_not_called()
        self.assertEqual(self.pr.records["a"]["phase"],"unknown")
