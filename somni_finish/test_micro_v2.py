import unittest
import numpy as np
from .micro_v2 import MicroDetector, MicroChannel, Params

class MicroTests(unittest.TestCase):
    def synthetic(self,kind):
        rng=np.random.default_rng(7); c=MicroChannel('test'); rows=[]
        for t in range(35):
            x=rng.normal(0,2,100); ts=t+np.arange(100)/100
            if kind=='spindle':
                mask=(ts>=26.2)&(ts<27.5)
                x[mask]+=22*np.sin(2*np.pi*13*ts[mask])*np.sin(np.pi*(ts[mask]-26.2)/1.3)**2
            if kind=='slow':
                mask=(ts>=25)&(ts<32)
                x[mask]+=55*np.sin(2*np.pi*.8*ts[mask])
            rows.append(c.update(t+1,x))
        return rows
    def test_spindle(self):
        rows=self.synthetic('spindle'); events=[e for r in rows for e in r['events'] if e['kind']=='spindle_candidate']
        self.assertEqual(len(events),1)
        self.assertGreater(events[0]['start'],26)
        self.assertGreaterEqual(events[0]['available_at'],events[0]['end'])
        self.assertTrue(10<=events[0]['estimated_hz']<=17)
    def test_slow(self):
        events=[e for r in self.synthetic('slow') for e in r['events'] if e['kind']=='slow_wave_candidate']
        self.assertGreaterEqual(len(events),2)
        self.assertTrue(all(e['available_at']>=e['end'] for e in events))
    def test_no_events_before_calibration(self):
        rows=self.synthetic('spindle'); self.assertTrue(all(not r['events'] for r in rows[:22]))
    def test_invalid_resets(self):
        d=MicroDetector(); frame=d.update(1,np.full((2,100),np.nan))
        self.assertEqual(frame['events'],[]); self.assertEqual(frame['channels'][0]['quality'],'invalid samples')
        with self.assertRaises(ValueError): d.update(2,np.zeros((2,99)))
    def test_artifacts(self):
        c=MicroChannel('test'); self.assertEqual(c.update(1,np.zeros(100))['quality'],'flatline')
        x=np.ones(100); x[50]=300; self.assertEqual(c.update(2,x)['quality'],'amplitude')
    def test_gap_resets_calibration(self):
        c=MicroChannel('test'); rng=np.random.default_rng(9)
        for t in range(24): c.update(t+1,rng.normal(0,2,100))
        self.assertIsNotNone(c.threshold()); c.update(40,rng.normal(0,2,100)); self.assertIsNone(c.threshold())
    def test_noise_only(self):
        self.assertFalse(any(r['events'] for r in self.synthetic('noise')))
