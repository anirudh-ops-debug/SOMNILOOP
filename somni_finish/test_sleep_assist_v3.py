import unittest
from .sleep_assist_v3 import SleepAssist, Sample, synthetic

class TestAssist(unittest.TestCase):
    def run_case(self,name):
        controller=SleepAssist()
        return [controller.update(s) for s in synthetic(name)]
    def test_stable(self):
        self.assertTrue(all(not r['virtual_audio'] for r in self.run_case('stable')))
    def test_clear(self):
        rows=self.run_case('clears')
        self.assertEqual(sum(r['virtual_audio'] for r in rows),10)
        self.assertIn('flag_cleared',[r['outcome'] for r in rows])
    def test_persistent(self):
        rows=self.run_case('persistent')
        self.assertIn('flag_persistent_or_inconclusive',[r['outcome'] for r in rows])
        starts=[r['time'] for r in rows if r['state']=='assisting' and r['previous']!='assisting']
        self.assertTrue(all(b-a>=60 for a,b in zip(starts,starts[1:])))
    def test_artifact(self):
        rows=self.run_case('artifact')
        self.assertIn('aborted_context_or_quality',[r['outcome'] for r in rows])
        self.assertTrue(all(not r['virtual_audio'] for r in rows if 15<=r['time']<=30))
    def test_awake_stale(self):
        c=SleepAssist()
        for t in range(1,10):
            self.assertFalse(c.update(Sample(t,True,True,'Awake',.9,0))['virtual_audio'])
        for t in range(10,20):
            self.assertFalse(c.update(Sample(t,True,True,'N2',.9,30))['virtual_audio'])
    def test_discontinuity(self):
        c=SleepAssist()
        for t in range(1,4): d=c.update(Sample(t,True,True,'N2',.9,0))
        self.assertTrue(d['virtual_audio'])
        self.assertEqual(c.update(Sample(10,True,True,'N2',.9,0))['outcome'],'aborted_context_or_quality')

if __name__=='__main__': unittest.main()
