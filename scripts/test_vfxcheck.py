"""Exercise the public planning path without sending anything."""
import json
from pathlib import Path
import unittest
import director


class VfxReview(unittest.TestCase):
    def setUp(self):
        src = Path(__file__).resolve().parents[1]/"assets"/"vfx.json"
        self.data = json.loads(src.read_text(encoding="utf-8-sig"))
        self.sword, self.shield = self.data["vfx"].values()
        self.contact = self.shield["events"][0]
        self.beats = self.data["direction"]["beats"]

    def plan(self):
        return director.execute("plan", plan=self.data)

    def bad(self, why):
        with self.assertRaisesRegex(ValueError, why):
            self.plan()

    def test_pass_and_transport(self):
        first = self.plan()
        self.data.pop("vfx")
        self.assertEqual(first, self.plan())

    def test_design_missing_next_job(self):
        j = self.data["jobs"]["low"]
        j["prompt"] = j["prompt"].replace("{{design:盾}}", "新盾")
        self.bad("缺视觉特征")

    def test_fate(self):
        self.shield["end"] = "完好"
        self.bad("最终状态不符")

    def test_reset(self):
        self.beats[-1]["expect"]["铜盾"] = "完好有旧缺口"
        self.bad("凹陷发光")

    def test_unregistered(self):
        self.shield["events"].pop()
        self.bad("未登记")

    def test_compete(self):
        self.sword["events"][1]["focus"] = True
        self.bad("争抢焦点")

    def test_wrong_order(self):
        self.shield["events"].reverse()
        self.bad("逆序")

    def test_missing_hit(self):
        self.sword["events"][1]["hit"]["守卫"] = "仰面摔倒"
        self.bad("受体")

    def test_missing_spill(self):
        self.contact.pop("spill")
        self.bad("缺受光面")

    def test_view_light(self):
        self.contact["light"] = "view"
        self.bad("矛盾")

    def test_absent_cue(self):
        self.contact["cue"] = "盾牌粉碎"
        self.bad("残留证据")

    def test_missing_expect(self):
        del self.beats[-1]["expect"]["飞剑"]
        self.bad("起态")

    def test_unmeasured_tail(self):
        self.data["edit"]["observed_spans"] = {"low": [[1, 3]]}
        self.bad("净时长不足")

    def test_ambiguous_state(self):
        self.shield["state"] = self.sword["state"]
        self.bad("共用")


class RegionReview(unittest.TestCase):
    def test_whites_and_color(self):
        import vfxscope as scope
        pixels = bytes([0, 0, 0, 255, 255, 255, 0, 0, 250, 0, 0, 0])
        _, r = scope.region("wall=0,0,1,1", 2)
        self.assertEqual(scope.measure(pixels, r, 2), [63.75, 63.75, 126.25, 50, 25])
        _, r = scope.region("edge=0,0.5,0.5,0.5", 2)
        self.assertEqual(scope.measure(pixels, r, 2), [0, 0, 250, 100, 0])

    def test_region_outside(self):
        import vfxscope as scope
        for value in ["crop=1,1,1,1","nan=-1,0,1,1","b=0,0,0,0","x"]:
            with self.assertRaises(ValueError):
                scope.region(value, 160)

if __name__ == "__main__":
    unittest.main()


