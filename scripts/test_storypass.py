import json
from pathlib import Path
import unittest

import sequence
import storypass as s


ROOT=Path(__file__).resolve().parents[1]


class StoryPass(unittest.TestCase):
    def setUp(self):
        self.d=json.loads((ROOT/'assets/storypass.json').read_text(encoding="utf8"))
        self.p=s.board((ROOT/'examples/29-storypass.md').read_text(encoding="utf8"))

    def problems(self):
        return s.audit(self.d,self.p)['notes']

    def test_read_both(self):
        j={'kind':'video','prompt':self.p['S01']}
        plan={"plan":{"jobs":{"S01":j,"unused":{"kind":"image"}}}}
        self.assertEqual(self.p,s.sources(plan))
        self.assertEqual(self.problems(),[])

    def test_deletion_while_keeping_results(self):
        self.p['S01']=self.p['S01'].replace('玻璃上倒映出一张黑白遗照','她偏过头。')
        self.assertTrue(any('真相' in n for n in self.problems()))

    def test_late_evidence(self):
        self.d['arcs'][0]['path'][1:3]=['真相','问话']
        self.assertTrue(any('逆序' in n for n in self.problems()))

    def test_first(self):
        self.p['S01']=self.p['S01'].replace('压了一下','压了一下，身后是黑白遗照')
        self.assertTrue(any('提前' in n for n in self.problems()))

    def test_missing_mark(self):
        del self.d['marks']['离开']
        self.assertTrue(any('离开' in n for n in self.problems()))

    def test_setup_cannot_prove(self):
        piece=self.d['marks']['作答']['text']
        self.p['S01']=piece+self.p['S01'].replace(piece,'不等了。')
        self.assertTrue(any('作答' in n for n in self.problems()))

    def test_clock(self):
        before=s.audit(self.d,self.p)['clocks'][0]
        self.assertAlmostEqual(before['required'],3.6)
        groups=self.d['clocks']['S01/2']
        groups[1:2]=[[i] for i in groups[1]]
        after=s.audit(self.d,self.p)['clocks'][0]
        self.assertAlmostEqual(after['delta'],-.5)
        self.assertTrue(any('少' in n for n in self.problems()))

    def test_quote_sequence_and_repeat(self):
        self.p["S01"]=self.p["S01"].replace('她侧身退开','她答：“嗯。”她侧身退开')
        self.assertTrue(any('未排入' in n for n in self.problems()))
        self.d['clocks']['S01/2'].insert(0,[dict(what='她',seconds=.2,line='嗯。')])
        self.assertTrue(any('先后' in n for n in self.problems()))
        self.d['clocks']['S01/2'].append([dict(what='她',seconds=.2,line='嗯。')])
        self.assertTrue(any('次数' in n for n in self.problems()))

    def test_bad_timing(self):
        for dur in (False,-1,'1',float('nan')):
            with self.subTest(dur=dur),self.assertRaises(ValueError):
                self.d['clocks']['S01/2'][0][0]['seconds']=dur
                self.problems()

    def test_bad_shot(self):
        for replacement in ['镜3｜3–7秒','镜2｜4–7秒','镜2｜3–3秒']:
            with self.subTest(replacement=replacement),self.assertRaises(ValueError):
                s.shots(['S01'],{'S01':self.p['S01'].replace('镜2｜3–7秒',replacement)})

    def test_local_page(self):
        self.d['title']='</script><img>'
        self.assertNotIn(self.d['title'],s.page(s.audit(self.d,self.p)))

    def test_learning_does_not_transfer(self):
        before=dict(id='餐桌',lane='过去',at=[0,2],change='捡起骨头',learn={'观众':['真相']})
        after=dict(id='门外',lane='现在',at=[2,4],change='回家',unaware={'儿子':['真相']},
                   requires={'观众':['真相']},learn={'儿子':['真相']})
        d=dict(lanes={'过去':{},'现在':{}},beats=[before,after])
        self.assertEqual(sequence.story(d),[])
        before['learn']['儿子']=['真相']
        self.assertTrue(any('提前知道' in n for n in sequence.story(d)))
        after['unaware']['儿子']='真相'
        with self.assertRaises(ValueError):
            sequence.story(d)
