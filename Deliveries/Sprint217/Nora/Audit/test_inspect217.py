"""Read-only regressions for inspect217.py. Mutations exist only in process memory."""
import csv
import io
import unittest
from itertools import islice
import inspect217 as m

class Audit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        m.PATH,m.PAN=m.inputs()
        cls.folder=next(p.parent for p in sorted(m.PHONE.glob('nora-217-*/metrics.json')))
        cls.data={k:(cls.folder/k).read_bytes() for k in m.SOURCES}
        cls.frames=m.parse(cls.data,cls.folder.name)
        cls.official=next(i for i,r in enumerate(cls.frames) if r['t']>=0)
    def change(self,path,idx,key,value):
        raw=self.data.copy()
        k=f'data/{path}.csv'
        rows=list(csv.DictReader(io.StringIO(raw[k].decode())))
        rows[idx][key]=value
        dest=io.StringIO()
        w=csv.DictWriter(dest,fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
        raw[k]=dest.getvalue().encode()
        return raw
    def test_exact_window_and_spillover(self):
        points=[{'serial':i+1,'P':t} for i,t in enumerate([1,2,1+m.SEC,2+m.SEC,2*m.SEC+1])]
        self.assertEqual(list(m.windows(points)),[(0,2),(1,3),(2,4)])
        self.assertEqual(list(m.windows(points[:2])),[])
        points[1]['P']=0
        self.assertEqual(list(m.windows(points)),[])
    def test_broken_serial(self):
        points=[{'serial':1,'P':1},{'serial':3,'P':1+m.SEC}]
        with self.assertRaisesRegex(ValueError,'discontinuity'):
            list(m.windows(points))
    def test_terminal_pair_at_marker_kept(self):
        part=self.frames[self.official:]
        windows=list(m.windows(part))
        for i,j in islice(windows,None,None,23):
            self.assertEqual(j-i,sum(part[i]['P']<x['P']<=part[i]['P']+m.SEC for x in part))
        self.assertTrue(any(part[i]['id']=='03' and part[j]['id']=='04' for i,j in windows))
    def test_no_missing_stamp_repair(self):
        part=self.frames[:self.official]
        self.assertTrue(any(r['P']<=0 for r in part))
        rec=m.segment(part)
        self.assertIsNone(rec['fps'])
        self.assertIsNone(rec['worst_count'])
        self.assertEqual(rec['gpu_pairs'],len(part)-1)
        self.assertEqual(rec['pairs'],sum(a['P']>0 and b['P']>0 for a,b in zip(part,part[1:])))
        i=next(j for j,r in enumerate(part) if r['P']>0)
        self.assertIsNone(part[i]['present_delta_ms'])
    def test_telemetry_failures(self):
        j=self.official+2
        prev=self.frames[j-1]
        for name,key,value in [('flight','present_s','0.00000000'),('flight','present_s',prev['present_s']),
                               ('flight','gpu_start_s','0.00000000'),('flight','skips','-1'),('flight','x','-830.000'),
                               ('flight','period','9'),('nora','aircraft','Arc49'),('nora','serial','0'),
                               ('nora','cx','0'),('nora','id','02'),('nora','t','999'),('nora','gear','NaN')]:
            with self.subTest(field=key),self.assertRaises(ValueError):
                m.parse(self.change(name,j,key,value),self.folder.name)
    def test_quantiles_and_rounding(self):
        self.assertEqual(m.quant([0,10,30],95),28.)
        self.assertEqual(m.quant([0,10,30],99),29.6)
        self.assertEqual(m.stamp('354137.27064125'),35413727064125)
        self.assertEqual([x['check'] for x in m.compare({'p95_ms':33.33613,'frames':29},{'p95_ms':33.33614,'frames':30})],['difference','last_digit'])
    def test_trajectory_landmarks(self):
        for t,_,_,_,bank,angle in m.PATH:
            p,c,speed,mach,b,yaw,pitch=m.pose(t)
            self.assertAlmostEqual(bank,b)
            self.assertAlmostEqual(angle,-pitch)
            self.assertAlmostEqual(30.5,m.math.dist(c,p))
        self.assertEqual([m.marker(x) for x in (6.89999,6.9,11.55,15.55)],m.IDS)
        self.assertEqual(len(m.ticks(12.04583)),2)
    def test_no_use_of_published_metrics_as_input(self):
        import json
        fake=self.data.copy()
        metrics=json.loads(fake['metrics.json'])
        metrics['all']['fps']=999.
        fake['metrics.json']=json.dumps(metrics).encode()
        rec=m.analyze(fake,self.folder.name)
        self.assertEqual(rec['runs'][0]['diff'],1)
        self.assertNotEqual(rec['runs'][0]['fps'],999.)
        self.assertEqual(len(rec['checks']),133)

if __name__=='__main__':
    unittest.main()
