"""FX16 lightweight unit tests. All altered cases and timing controls stay in memory."""
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch
import unittest

import evidence as e
import measure as m


def fake(k=0, pair='AA', peak=234, heat=1, gain=0, drift_slot=None, gap=None):
    order = e.ORDERS[(k + (pair == 'AB')) % 2]
    key = pair + str(k)
    slots, hashes = [], {}
    for s, arm in enumerate(order):
        seq = []
        for leg, i in e.GRID:
            ns = 20*m.MS + (1000*k + s + 10*leg + (500 if pair == 'AB' else 0))
            ns -= int(gain*m.MS) if arm == 'B' else 0
            ns += 5*m.MS if leg == 28 and peak is not None and peak <= i < peak+30 else 0
            ns += 4*m.MS if drift_slot == s else 0
            seq.append(e.Frame(ns, heat, (leg, i, s) == gap, 0))
        slots.append(tuple(seq))
        for name in ('raw.csv', 'log'):
            tag = f'{s}{arm}/{name}'
            hashes[tag] = key + tag
    t = (2*k + int(pair == 'AB'))*100 + 1
    return e.Block(key, pair, order, t, t+99, tuple(slots), dict(sha256=hashes))


def alter(block, s, idx, **delta):
    slots = list(block.slots)
    changed = list(slots[s])
    changed[idx] = changed[idx]._replace(**delta)
    slots[s] = tuple(changed)
    return replace(block, slots=tuple(slots))


class Admission(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = (e.HEADER+'\n' + ''.join(
            f'{leg},{round(i*1000/30)},0,0,hardware,2,0,0,A,0,{j},1,11.123456,0.010000,12,false,0,0\n'
            for j, (leg, i) in enumerate(e.GRID, 1))).encode()

    def test_bad_ok_or_tampered_capture(self):
        # Intercept reads only. No changes to the captured data or the store.
        dirs = [p for p in e.RUNS.glob('AA-*-time') if e.PATTERN.fullmatch(p.name) and (p/'ok').is_file()]
        if not dirs:
            self.skipTest('no sealed AA yet')
        p = sorted(dirs)[0]
        match = e.PATTERN.fullmatch(p.name)
        libs = e.reference()
        original = Path.read_bytes
        for rel, reason in [('ok', 'invalid ok'), ('inputs.json', 'wrong SHA256'),
                            ('0'+match[2][0]+'/raw.csv', 'wrong SHA256')]:
            def mutated(path):
                if path == p/rel:
                    return b'{}' if rel == 'ok' else original(path)+b'x'
                return original(path)
            with self.subTest(rel=rel), patch.object(Path, 'read_bytes', mutated):
                with self.assertRaisesRegex(ValueError, reason):
                    e.load_block(p, match, libs, {})

    def test_shape_pose_duplicate_truncated_extra(self):
        self.assertEqual(len(e.read_frames(self.data, 'A', '0')), 2550)
        lines = self.data.splitlines(keepends=True)
        for data in (self.data+lines[1], b''.join(lines[:-1]),
                     b''.join(lines[:2]+lines[1:2]+lines[3:]), self.data.replace(b'-2000', b'-1999', 1)):
            with self.assertRaises(ValueError):
                e.read_frames(data, 'A', '0')

    def test_bad_arm_rep_quality_gpu_pending_skip(self):
        for old, new in ((b'2,0,0,A,', b'2,0,0,B,'), (b'2,0,0,A,', b'2,1,0,A,'),
                         (b'hardware,2', b'hardware,1'), (b'11.123456', b'nan'),
                         (b'11.123456', b'0.000000'), (b'false', b'true?'),
                         (b'false,0,0', b'false,0,1')):
            with self.subTest(new=new), self.assertRaises(ValueError):
                e.read_frames(self.data.replace(old, new, 1), 'A', '0')

    def test_pins_and_order(self):
        path = e.RUNS/('B-BAAB-'+e.ID_STR.replace(',', '_')+'-flight0-time')
        meta = e.expected_meta(path, e.PATTERN.fullmatch(path.name), {'AA': {'x': 'a'}, 'M03stable': {'x': 'b'}})
        for key, value in [('binary', 'other'), ('aircraft', 'Arc49'), ('control', {'x': 'b'}),
                           ('sources', {'x': 'a'}), ('sea', '00'), ('slots', []), ('probe', 0)]:
            with self.assertRaises(ValueError):
                e.check_meta(dict(meta, started=10, **{key: value}), meta)
        with self.assertRaises(ValueError):
            e.expected_meta(path, e.PATTERN.fullmatch(path.name.replace('BAAB', 'ABBA')), {})
        self.assertIsNone(e.PATTERN.fullmatch(path.name.replace('-time', '-probe')))
        self.assertIsNone(e.PATTERN.fullmatch(path.name.replace('27_20', '20_27')))
        with self.assertRaises(ValueError):
            e.unique([('a', 1), ('a', 2)])

    def test_interblock_and_intrablock_copied_leg(self):
        one, two, third = fake(), fake(1), fake(2)
        self.assertEqual(len(e.distinct([third, two, one])), 3)
        for origin in (one, two):
            slots = list(two.slots)
            slots[1] = tuple(f._replace(ns=origin.slots[0][j].ns) if leg == 28 and i >= 0 else f
                             for j, ((leg, i), f) in enumerate(zip(e.GRID, slots[1])))
            copy = replace(two, slots=tuple(slots))
            kept = e.distinct([one, copy, third])
            self.assertEqual([b.key for b in kept], ['AA2'] if origin is one else ['AA0', 'AA2'])
            self.assertIn('duplicate_timing', str(copy.record['reason']))

    def test_no_reused_pass_log_or_time_interval(self):
        one, two = fake(), fake(1, 'AB')
        self.assertEqual(e.distinct([one, replace(two, start=one.end-1)]), [])
        two.record['sha256']['1B/log'] = one.record['sha256']['3A/log']
        self.assertEqual(e.distinct([one, two]), [])
        self.assertIn('duplicate_log', str(one.record['reason']))

    def test_sea_log_and_skip_are_bound_to_pose(self):
        data = self.data.replace(b',A,', b',B,').replace(b'false,0,0', b'false,1,0')
        frames = e.read_frames(data, 'B', '1')
        log = ('test apple::review::flight_211 ...\n'
               '211 Apple M5 Pro 2853x2007 init=1s\n'
               'SkyArc A1 Metal hardware RT • 5038538 triangles\n'
               '211 loaded hardware 10ms\n'
               + ''.join(f'SEA {leg} {round(i*1000/30)} B 0 skip=false\n' for leg,i in e.GRID)
               + ''.join(f'211 {leg} serial={j} 1s\n' for leg,j in e.SERIALS.items())
               + 'test result: ok. 1 passed; 0 failed; 0 ignored; finished in 65.5s\n')
        self.assertEqual(e.check_log(log, frames, '1'), 65.5)
        for old,new in [('2853x2007','1536x1081'), ('M5 Pro','M4'), ('skip=false','skip=true'),
                        ('serial=210 ', 'serial=211 '), ('1 passed','0 passed')]:
            with self.assertRaises(ValueError):
                e.check_log(log.replace(old,new,1), frames, '1')

    def test_repeated_analysis_block(self):
        b = fake()
        with self.assertRaises(ValueError):
            m.analyze([b, b])

    def test_output_labels(self):
        for bad in ('', '..', '../FX03', '/tmp', 'a/b', '.', 'x'*65):
            with self.assertRaises(ValueError):
                m.destination(bad)


class Measurements(unittest.TestCase):
    def test_phase_boundaries_and_counts(self):
        self.assertEqual([len(m.RANGES['route11', p]) for p in m.PHASES], [2550, 2130, 66, 99, 1965])
        self.assertEqual([len(m.RANGES[c, 'measured']) for c in ('city2','city3','city8')], [360,510,1470])
        self.assertEqual([e.GRID[j][1] for j in m.RANGES['20', 'next300']], list(range(6, 15)))
        self.assertEqual([e.GRID[j][1] for j in m.BAND], list(range(234, 274)))
        self.assertEqual(len(m.WINDOWS), 11)
        for start, indices in m.WINDOWS.items():
            self.assertEqual([e.GRID[j][1] for j in indices], list(range(start, start+30)))

    def test_exact_drift_and_raw_p99(self):
        self.assertTrue(m.drift(110, 100)[1])
        self.assertTrue(m.drift(100, 110)[1])
        self.assertFalse(m.drift(109999, 100000)[1])
        self.assertEqual(m.pct([m.MS, 2*m.MS]), 1.99)
        b = fake()
        indices = m.RANGES['27', 'first200']
        # A single outlier survives the raw P99, even though drift invalidates the block.
        v = m.View(alter(b, 0, indices[0], ns=100*m.MS))
        row = m.evaluate(v, '27', 'first200', 'raw', indices).row
        self.assertGreater(row['A_p99_ms'], 90)
        self.assertFalse(row['valid'])
        self.assertEqual(row['n_per_arm'], 12)

    def test_thermal_mismatch_and_partial_pose(self):
        b = fake()
        j = m.WINDOWS[234][3]
        v = m.View(alter(b, 3, j, heat=2))
        self.assertFalse(v.single)
        self.assertFalse(v.p0[j])
        self.assertEqual(sum(v.p0), len(e.GRID)-1)
        self.assertFalse(m.evaluate(v, '27', 'measured', 'raw', m.RANGES['27', 'measured']).row['valid'])
        target, foreign = m.View(fake(1,'AB')), m.View(fake(2, heat=0))
        self.assertIsNone(m.select_window(target, [v, foreign, target], 'observed')[1]['first'])

    def test_loo_never_selects_target_and_ab_never_trains(self):
        a, b = m.View(fake(0, peak=234)), m.View(fake(1, peak=244))
        test, other = m.View(fake(0, 'AB', peak=244)), m.View(fake(1, 'AB', peak=234))
        pool = [a,b,test,other]
        for policy in m.FILTERS:
            self.assertEqual(m.select_window(a, pool, policy)[1]['first'], 244)
            self.assertEqual(m.select_window(b, pool, policy)[1]['first'], 234)
            self.assertIsNone(m.select_window(a, [a,test,other], policy)[1]['first'])
            self.assertEqual(m.select_window(test, [a,test,other], policy)[1]['first'], 234)
            self.assertEqual(m.select_window(other, [b,test,other], policy)[1]['first'], 244)
        tie = m.View(fake(4, peak=None))
        self.assertEqual(m.select_window(test, [tie], 'valid')[1]['first'], 234)

    def test_no_search_after_pending_gap(self):
        a, test = m.View(fake()), m.View(fake(0, 'AB', gap=(28,235,3)))
        train, detail = m.select_window(test, [a,test], 'valid')
        first = detail['first']
        self.assertEqual(first, 234)
        row = m.evaluate(test,'28','slow30','p0',m.WINDOWS[first],'valid',train,first).row
        self.assertEqual(row['n'], 29)
        self.assertFalse(row['scoreable'])
        self.assertIsNone(row['gain30_ms'])
        self.assertIn('gap_in_fixed30', row['reason'])
        self.assertEqual(len(test.keep(m.WINDOWS[244], 'p0')), 30)

    def test_bad_aa_visible_but_ineligible_for_valid_train(self):
        a, test = m.View(fake(drift_slot=0)), m.View(fake(0, 'AB'))
        self.assertEqual(m.select_window(test, [a], 'observed')[1]['first'], 234)
        self.assertIsNone(m.select_window(test, [a], 'valid')[1]['first'])

    def test_gate_needs_independent_blocks_and_orders(self):
        key = ('1','27','measured','raw','')
        def sample(k, pair, gain):
            return m.evaluate(m.View(fake(k,pair,gain=gain)), '27','measured','raw',m.RANGES['27','measured'])
        aa = [sample(k,'AA',0.1) for k in range(3)]
        ab = [sample(k,'AB',1) for k in range(3)]
        self.assertEqual(m.summarize(key,aa+ab[:2],'valid')['screen'], 'insufficient')
        single_order = [sample(k,'AB',1) for k in (0,2,4)]
        self.assertIn('missing_ABBA', m.summarize(key,aa+single_order,'valid')['insufficient'])
        self.assertEqual(m.summarize(key,aa+ab,'valid')['screen'], 'mean_only_review')
        self.assertEqual(m.summarize(key,aa+ab,'observed')['screen'], 'descriptive')
        for control, trials in ((aa,ab[:2]+[sample(2,'AB',-1)]),
                                (aa[:2]+[sample(2,'AA',1.1)],ab),
                                (aa,[sample(k,'AB',.55) for k in range(3)])):
            self.assertEqual(m.summarize(key,control+trials,'valid')['screen'], 'within_noise_or_mixed')

    def test_synthetic_end_to_end_and_null_noise(self):
        blocks = [fake(k,pair,gain=.125 if pair=='AA' else 1.25)
                  for k in range(3) for pair in ('AA','AB')]
        tables = m.analyze(e.distinct(blocks))
        self.assertEqual(len(tables['poses']), 6*2550)
        for r in tables['selection']:
            self.assertNotIn(r['block'], r['train'].split('|'))
            self.assertEqual(r['n_train'], 2 if r['pair']=='AA' else 3)
        for row in tables['summary']:
            if row['phase'] != 'slow30' or row['policy'] != 'valid':
                continue
            self.assertEqual(row['AA_n'], 3)
            self.assertEqual(row['AB_n'], 3)
            self.assertAlmostEqual(row['AA_max_abs_gain30_ms'], 3.75)
            self.assertAlmostEqual(row['AB_gain30_ms'], 37.5)
            self.assertIsNotNone(row['AA_max_abs_holdout_minus_train30_ms'])
            self.assertEqual(row['screen'], 'mean_only_review')
        self.assertTrue(all(not rows for rows in m.analyze([]).values()))


if __name__ == '__main__':
    unittest.main(verbosity=2)
