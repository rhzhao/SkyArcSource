"""Read-only unit tests. The only perturbations are in memory, never in evidence."""
import csv
import json
import unittest
from decimal import Decimal as D
from pathlib import Path
from unittest.mock import patch
import panel as p


def job(name):
    return p.STOCK/'run'/name


class PanelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = job('Checked-time-2-clean')
        cls.heads = p.metadata(cls.d, {})
        cls.raw = (cls.d/'raw.csv').read_bytes()
        dirs = [(job(f'{case}-time-{q}-clean'),True) for q in ('2','1')
                for case in ('AA','Checked','BBXvsXBB')]
        entries,cls.pairs = p.ingest(dirs)
        if not all(r['status']=='counted' for r in entries):
            raise AssertionError(entries)

    def test_match_published_calibrations(self):
        rows,_,_ = p.aggregate(self.pairs)
        got = {(r['job'],r['id']):r for r in rows}
        n = 0
        for name in ('cal-q2','cal-q1a'):
            with (p.STOCK/name/'timing.csv').open() as f:
                for r in csv.DictReader(f):
                    actual = got[r['job'],r['id']]
                    for key in ('n total ABBA BAAB aa aa_ABBA aa_BAAB gain_ABBA gain_BAAB aa_max threshold '
                                'A_ms B_ms paired_ms pct P95_A P95_B P99_A P99_B cpu_A cpu_B cpu_delta '
                                'cpu95_A cpu95_B cpu99_A cpu99_B frames_arm skip_A skip_B').split():
                        v = actual.get(key)
                        self.assertEqual(None if r[key]=='' else D(r[key]),None if v is None else round(D(v),9),key)
                    self.assertEqual(actual['timing'],r['timing'])
                    n += 1
        self.assertEqual(n,48)

    def test_real_frames_partitioned_across_rounds_with_same_rep(self):
        # Repartition, never replicate. Real 27 ABBA/BAAB observations in two namespaces.
        pairs = [(b,part) for b,part in self.pairs if b['id']=='27' and b['quality']=='2']
        split = [(dict(b,job=b['job']+'-part'+str(b['rep']//2),rep=b['rep']%2),part) for b,part in pairs]
        before = p.aggregate(pairs)[0]
        after,orders,_ = p.aggregate(split)
        self.assertEqual(len(after),3)
        self.assertEqual(len(orders),6)
        for a,b in zip(before,after):
            self.assertEqual(b['n_jobs_valid'],2)
            self.assertEqual(len(set(b['refs'].split('|'))),4)
            self.assertEqual(len(set(b['aa_refs'].split('|'))),4)
            for k in ('aa_max threshold paired_ms pct P99_A P99_B cpu95_A cpu95_B cpu99_A cpu99_B frames_arm timing').split():
                self.assertEqual(a[k],b[k],k)

    def test_reject_control_mismatch(self):
        pairs = [(b,part) for b,part in self.pairs if b['id']=='27' and b['quality']=='2']
        for k in ('base_sha','control_set','exe','heat','lib','quality','id','ms','weather','vis','left_sea'):
            bad = [(dict(b,**{k:'1' if k=='heat' else 'wrong'}) if b['left']==b['right']=='A' else b,part)
                   for b,part in pairs]
            if k in ('id','quality'):
                val = '20' if k=='id' else '1'
                bad = [(dict(b,**{k:val}) if b[k]=='wrong' else b,part) for b,part in bad]
            ab = next(r for r in p.aggregate(bad)[0] if r['kind']=='combination')
            self.assertEqual(ab['aa'],0,k)
            self.assertEqual(ab['timing'],'insufficient',k)

    def test_separate_thermal_strata_and_targets(self):
        pairs = [(b,part) for b,part in self.pairs if b['id']=='27' and b['quality']=='2' and b['kind']=='combination']
        for field in ('heat','target_sha','target_set'):
            mix = [(dict(b,**{field:'1'}) if b['rep']<2 else b,part) for b,part in pairs]
            rows = p.aggregate(mix)[0]
            self.assertEqual([r['n'] for r in rows],[2,2])

    def test_reject_malformed_block_only(self):
        for key,val in [('ms','2450'),('weather','1'),('vis','1'),('heat','1'),('frame','8'),
                        ('quality','1'),('lib','clear_dusk'),('skip','1'),('pending','true'),
                        ('sea','1'),('gpu_ms','NaN'),('encode_ms','0'),('allocated','-1'),('arm','B')]:
            lines = self.raw.decode().splitlines()
            values = lines[1].split(',')
            values[p.COLUMNS.index(key)] = val
            lines[1] = ','.join(values)
            blocks = list(p.parse_raw(('\n'.join(lines)+'\n').encode(),self.heads))
            self.assertFalse(blocks[0][0]['valid'],key)
            self.assertTrue(all(b['valid'] for b,_ in blocks[1:]),key)

    def test_reject_bad_metadata(self):
        old = Path.read_bytes
        for key in ('aircraft','binary','base','right_sea','control','sources'):
            data = json.loads((self.d/'inputs.json').read_bytes())
            data[key] = 'wrong'
            def read(path):
                return json.dumps(data).encode() if path==self.d/'inputs.json' else old(path)
            with patch.object(Path,'read_bytes',read),self.assertRaises((KeyError,ValueError)):
                p.metadata(self.d,{})

    def test_deduplicate_and_distinguish_stages(self):
        entries,blocks = p.ingest([(self.d,True),(self.d,True),(job('Checked-stages-2-launch'),True),
                                    (job('BBXvsXMixPH1building-stages-2-primary'),True),(self.d,False)])
        self.assertEqual([r['status'] for r in entries],['counted','duplicate','excluded','excluded','incomplete'])
        self.assertEqual(len(blocks),32)
        self.assertTrue(p.diagnostic('MixLake'))
        self.assertTrue(p.diagnostic('MixPH1building'))

    def test_only_matched_self_noise(self):
        pairs = [(b,part) for b,part in self.pairs if b['id']=='27' and b['quality']=='2']
        # Use the B/B readings to verify B as the reference key, with no fabricated performance output.
        bb = next(r for r in p.aggregate(pairs)[0] if r['left']==r['right']=='B')
        self.assertTrue(all(s.startswith('BBXvsXBB-') for s in bb['aa_refs'].split('|')))
        self.assertEqual(bb['aa_max'],bb['BB_max'])
        self.assertNotEqual(bb['aa_max'],bb['AA_max'])

    def test_unmatched_components(self):
        entries,data = p.ingest([(job('M03stable-time-2-split'),True)])
        self.assertEqual(entries[0]['status'],'counted')
        cells = p.components(p.aggregate(self.pairs+data)[0])
        samples = [c for c in cells if c['quality']=='2' and c['id']=='23']
        self.assertEqual([c['heat'] for c in samples],['0','1'])
        self.assertEqual(samples[0]['M03stable_n'],'')
        self.assertEqual(samples[1]['AA_n'],'')
        self.assertEqual(samples[1]['M03stable_timing'],'insufficient')
        self.assertFalse(any(c['matched_coverage'] for c in samples))

    def test_quantile_trace(self):
        pairs = [(b,part) for b,part in self.pairs if b['id']=='28' and b['quality']=='2' and b['kind']=='combination']
        rows,_,peaks = p.aggregate(pairs)
        for arm in 'AB':
            for metric,label in [('gpu_ms','P'),('encode_ms','cpu')]:
                for pct in (95,99):
                    trace = [r for r in peaks if r['arm']==arm and r['metric']==metric and r['percentile']==pct]
                    self.assertEqual(sum(r['weight'] for r in trace),1)
                    self.assertEqual(sum(D(r[metric])*r['weight'] for r in trace),rows[0][f'{label}{pct}_{arm}'])

    def test_empty_or_missing_rep(self):
        blocks = list(p.parse_raw(self.raw.splitlines()[0],self.heads))
        self.assertEqual(len(blocks),32)
        self.assertTrue(all(b['reason']=='missing-rep' for b,_ in blocks))
        self.assertTrue(all(r['timing']=='insufficient' for r in p.aggregate(blocks)[0]))


if __name__=='__main__':
    unittest.main(verbosity=2)
