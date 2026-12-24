"""Small in-memory boundary cases. No synthetic data go to the evidence tables."""
import csv
import io
import unittest
from dataclasses import replace
from types import SimpleNamespace

import analyze as a


def synthetic_shock():
    meta = dict(build=217, mode='shock', ids=['14', '28', '42', '56'], run='shock-217-test',
                mist_test=None, full_mirror=False, weather=0)
    data = io.StringIO()
    w = csv.writer(data)
    w.writerow(('id period scene city t present_s gpu_start_s gpu_end_s thermal streaming skips '
                'drawable_ms cpu_ms encode_ms hud_ms allocated_bytes mach status interrupted '
                'low_power quality rt fx w h out_w out_h mist_test full_mirror weather').split())
    for p, s in enumerate(meta['ids']):
        for i in range(-1, 120):
            t = i * a.HZ // 10
            present = (13 * p + 10) * a.HZ + t
            w.writerow([s, p, a.SCENE[13], 0, a.stamp(t), a.stamp(present) if i >= 0 else '0',
                        a.stamp(present - 2 * a.MS), a.stamp(present - a.MS), int(i > 40),
                        int(i % 3 == 0), 0, 15, 16, 1, 0, 5000, 1 if i >= 78 else .9, 4, 0,
                        0, 1, 1, 1, 1536, 1081, 2853, 2007, 0, 0, 0])
    return meta, data.getvalue().encode()


class Timing(unittest.TestCase):
    def test_exact_ticks_and_outage(self):
        origin = a.ticks('355254.80178308')
        def windows(*ds):
            return list(a.sliding([SimpleNamespace(p=origin+d) for d in ds]))
        self.assertEqual(windows(0, a.HZ - 1), [])
        self.assertEqual(windows(0, a.HZ), [(1, 0, 2)])
        self.assertEqual(windows(0, a.HZ + 1), [(0, 0, 1)])
        self.assertEqual(windows(0, a.HZ//2, a.HZ, a.HZ+1), [(2, 0, 3)])

    def test_percentiles_and_boundaries(self):
        self.assertEqual(a.rank(range(1, 101), 95), 95)
        self.assertEqual(a.rank(range(1, 101), 99), 99)
        self.assertEqual(a.rank([100, 1, 1], 99), 100)
        self.assertEqual([a.phase(a.ticks(t)) for t in ('0.19999', '.2', '.49999', '.5')],
                         ['0-0.2', '0.2-0.5', '0.2-0.5', 'steady'])

    def test_union_once_for_triple_overlap(self):
        raw = [(0, 10), (1, 5), (3, 8), (10, 12)]
        self.assertEqual(a.gpu_coverage([SimpleNamespace(start=x, end=y) for x,y in raw]),
                         (12, 7, 3))

    def test_shock_four_periods(self):
        m, raw = synthetic_shock()
        legs, formal = a.parse(m, raw, m['run'], m['mode'], m['build'])
        tables = a.summarize(m, legs, formal, b'id,period,scene\n')
        self.assertEqual(len(tables['audit']), 8)
        self.assertTrue(all(r['issue'] == 'missing key' for r in tables['audit']))
        self.assertEqual({r['period'] for r in tables['metrics']}, set(a.PERIOD))
        self.assertTrue(all(r['scope'] not in ('city','core') for r in tables['metrics']))
        self.assertEqual(len(tables['windows']), 440)
        self.assertTrue(all(r['presented_1s'] == 10 for r in tables['windows']))
        self.assertEqual(len(tables['heat']), 8)
        for shot in m['ids']:
            d = [r for r in tables['metrics'] if r['scope'] == shot]
            self.assertEqual([r['intervals'] for r in d], [119, 1, 3, 115])
            self.assertEqual(d[0]['thermal_first'], 0)
            self.assertEqual(d[0]['thermal_last'], 1)
            self.assertNotIn('worst_1s', d[1])
            self.assertEqual(d[0]['worst_1s'], 10)
            self.assertEqual(sum(r['frames'] for r in d[1:]), d[0]['frames'])
            local = {r['section']: r for r in tables['local'] if r['id'] == shot}
            self.assertEqual(local['shock_7.8_9.1']['frames'], 13)
            self.assertEqual(local['slowest_30_intervals']['intervals'], 30)
        self.assertEqual(a.measure(list(formal.values()))['intervals'], 4*119)

    def test_strict_slow_and_skipped_distinct(self):
        m, raw = synthetic_shock()
        _, parts = a.parse(m, raw, m['run'], m['mode'], m['build'])
        x, y, z = parts['14'][:3]
        y = replace(y, p=x.p+a.LONG, wait=33.5, skips=2)
        z = replace(z, p=y.p+a.LONG+1, wait=33.501, stream=1)
        result = a.measure([[x, y, z]])
        self.assertEqual([result[k] for k in ('over_33_5','over_30fps_budget','skipped',
                                             'long_wait','slow_long_wait_stream')], [1,2,2,1,1])

    def test_bad_formal_or_wrong_build_rejected(self):
        m, raw = synthetic_shock()
        for timestamp in (b'0', b'10.00000000', b'9.99999999'):
            bad = raw.replace(b',10.10000000,', b','+timestamp+b',', 1)
            with self.assertRaisesRegex(ValueError, 'presentation'):
                a.parse(m, bad, m['run'], m['mode'], m['build'])
        with self.assertRaisesRegex(ValueError, 'identity'):
            a.parse(m, raw, m['run'], m['mode'], 216)
        with self.assertRaisesRegex(ValueError, 'GPU'):
            a.parse(m, raw.replace(b',9.99800000,', b',0,', 1), m['run'], m['mode'], 217)

    def test_city_keys_keep_period(self):
        d = dict.fromkeys(a.LEGACY_FIELDS, 1)
        expected = {('city', p, '城市'): d for p in ('黄昏', '合计')}
        suffix = ',1' * len(d) + '\n'
        data = 'id,period,scene,' + ','.join(d) + '\n'
        data += ''.join('city,' + p + ',城市' + suffix for p in ('黄昏','合计','合计'))
        self.assertEqual([r['match'] for r in a.audit(expected, data.encode())], [1,1,0])


if __name__ == '__main__':
    unittest.main(verbosity=2)
