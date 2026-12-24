"""Local tests of the time normalization, raw frame classifier and error metrics."""
from pathlib import Path
import unittest
import numpy as np
from analyze import timing,merge,pct,groups,span,extract,read,raw,base
from images import edges,metrics

class Pairs(unittest.TestCase):
    def frames(self,n,rate,start):
        return [dict(present_s=start+i/rate) for i in range(n)]
    def test_pooled_presented_time(self):
        # Unrelated clocks and rates. No interval may bridge the cut.
        a=timing(self.frames(61,30,50))
        b=timing(self.frames(61,60,300))
        total=merge([a,b])
        self.assertAlmostEqual(total['fps'],40)
        self.assertEqual(total['intervals'],120)
        self.assertAlmostEqual(total['elapsed_s'],3)
        self.assertEqual(total['worst_1s'],30)
        self.assertAlmostEqual(total['p95_ms'],1000/30)
    def test_invalid_callback(self):
        self.assertIsNone(timing(self.frames(30,30,10)))
        for bad in (0.,5.075,100.):
            rows=self.frames(81,40,5)
            rows[4]['present_s']=bad
            self.assertIsNone(timing(rows))
    def test_nearest_rank_and_heat(self):
        self.assertEqual(pct(range(1,21),.95),19)
        self.assertEqual(span(['2','1/2','2']),'1/2')
    def test_unique_capture_counter(self):
        segments,pairs=extract(raw/'sa')
        self.assertEqual(len(segments),192)
        self.assertEqual(len(pairs),48)
        self.assertEqual(len([p for p in pairs if not p['matched']]),1)
        bad=next(p for p in pairs if not p['matched'])
        self.assertEqual((bad['id'],bad['group'],bad['heat']),('41','C','1/2'))
        first=next(p for p in pairs if p['id']=='07' and p['group']=='C')
        self.assertTrue(-4<first['X_minus_A_main_f_ms']<-3.5)
    def test_pixels(self):
        a=np.zeros((7,7,3),dtype=np.int16)
        a[:,3:,0]=240
        mask=edges(a)
        b=a.copy()
        b[6,3,0]-=12
        b[0,5,1]+=2
        m=metrics(b-a,mask)
        self.assertEqual((m['changed'],m['gt2'],m['gt8'],m['max'],m['edge_gt8']),(2,1,1,12,1))
        self.assertEqual((m['max_x'],m['max_y']),(3,6))
        self.assertAlmostEqual(m['mae'],14/147)

if __name__=='__main__':unittest.main()
