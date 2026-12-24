"""Geometric fixtures, no media or network needed."""
import unittest
import pointtrack as pt


class Detail(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            pt.backend()
        except (ValueError,ImportError) as e:
            raise unittest.SkipTest(str(e))

    def setUp(self):
        np=pt.np
        self.frames=np.zeros((12,pt.H,pt.W),dtype=np.uint8)
        self.pattern=np.random.default_rng(3).integers(30,245,(24,32),dtype=np.uint8)
        for n,frame in enumerate(self.frames):
            frame[50:74,50+n*2:82+n*2]=self.pattern
        self.config={"剑柄":{"box":pt.norm((50,50,32,24))}}

    def result(self,cuts=()):
        return pt.track(self.frames,list(range(12)),cuts,self.config)

    def test_motion(self):
        trace=self.result()["剑柄"]["trace"]
        self.assertEqual(trace[-1]["status"],"follow")
        self.assertEqual(pt.pixels(trace[-1]["box"])[0],72)

    def test_covered_then_seen(self):
        self.frames[4:6]=0
        out=self.result()
        self.assertEqual(out["剑柄"]["trace"][4]["status"],"lost")
        self.assertEqual(out["剑柄"]["final"],"suggest")
        self.assertFalse(pt.safe_ids(out,[2,7,9]))

    def test_duplicate_not_reassigned(self):
        self.frames[3:,50:74,27:59]=self.pattern
        self.assertFalse(pt.safe_ids(self.result(),[1,6,10]))

    def test_cut(self):
        out=self.result([5])
        self.assertEqual(out["剑柄"]["final"],"cut")
        self.assertFalse(pt.safe_ids(out,[3,9]))

    def test_anchor(self):
        self.config["剑柄"]["anchors"]=[dict(n=5,box=pt.norm((60,50,32,24)),why="虎口旁缺口重新可见")]
        self.assertEqual(pt.safe_ids(self.result([5]),[3,9]),[9])

    def test_anchor_needs_proof(self):
        self.config["剑柄"]["anchors"]=[dict(n=5,box=pt.norm((60,50,32,24)),why="")]
        self.assertRaisesRegex(ValueError,"重定位",self.result)

    def test_unusable_texture(self):
        self.frames[:]=0
        self.assertRaisesRegex(ValueError,"过平",self.result)
