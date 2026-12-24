"""CPU-only tests. All corrupt and synthetic records stay in memory."""
import csv
import io
import json
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import metrics as m
import shock as s


def encode(rows, fields):
    stream = io.StringIO()
    writer = csv.DictWriter(stream, fields, lineterminator='\n')
    writer.writeheader()
    writer.writerows(rows)
    return stream.getvalue().encode()


def synthetic():
    rows = []
    for i, (period, mode) in enumerate(s.PLAN):
        start = datetime(2026, 12, 19, 15, tzinfo=s.ZONE).timestamp() + 200*i
        stamp = datetime.fromtimestamp(start+1, s.ZONE).strftime('%Y%m%d-%H%M%S')
        rows.append(dict(slot=str(i), period=str(period), mode=mode,
                         folder=f'shock-217-{stamp}-{i:06x}', started=str(start), ended=str(start+19)))
    return rows


class TestFX20(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.name = s.BASE[0][0]
        cls.d = s.PHONE/cls.name
        cls.raw = (cls.d/'data/flight.csv').read_bytes()
        cls.rows = s.table(cls.raw, s.SCHEMA)
        cls.meta = s.obj((cls.d/'run.json').read_bytes())
        cls.log = (cls.d/'launch.log').read_bytes()

    def test_both_against_export_and_direct_worst(self):
        for name, period, digest in s.BASE:
            folder = s.PHONE/name/'data'
            raw = (folder/'flight.csv').read_bytes()
            self.assertEqual(s.sha(raw), digest)
            rows = s.flight(raw, period, 'normal')
            stats = m.reduce_run(rows)
            timed = stats['formal']
            with (folder/'results.csv').open() as stream:
                expected = next(csv.DictReader(stream))
            keys = 'seconds frames fps worst_1s p50 p95 p99 longest gpu_med gpu_p95 cpu_p95 encode_p95 hud_p95 drawable_p95 thermal_min thermal_max peak_mib streaming_pct missing'.split()
            for k in keys:
                value = timed[k if k in timed else k+'_ms']
                self.assertAlmostEqual(value, float(expected[k]), delta=.000501, msg=k)
            self.assertAlmostEqual(timed['over33_5_pct'], float(expected['over_33ms_pct']), delta=.000501)
            self.assertEqual(timed['skips'], int(expected['skipped']))
            self.assertEqual(stats['preroll']['missing'], 3)
            self.assertEqual(stats['preroll']['gaps'], stats['preroll']['frames']-4)
            self.assertEqual(timed['gaps'], timed['frames']-1)
            self.assertEqual(stats['shock']['frames'], 39 if period else 37)
            self.assertEqual(stats['core']['frames'], 32 if period else 30)
            p = [r['p'] for r in rows if r['t'] >= 0]
            brute = min((sum(t < v <= t+m.SEC for v in p), t) for t in p if t+m.SEC <= p[-1])
            self.assertEqual(brute, (timed['worst_1s'], round(timed['worst_anchor_present_s']*m.SEC)))

    def test_bad_columns_and_rows(self):
        for raw in (self.raw.replace(b'gpu_start_s', b'gpu_end_s', 1), self.raw[:-1],
                    encode(self.rows[:-45], s.SCHEMA), self.raw+b'\n'):
            with self.assertRaises(ValueError):
                s.flight(raw, 1, 'normal')
        for k, v in dict(id='14', period='0', scene='其他', city='1', quality='0', rt='0', fx='0',
                         w='1535', h='1080', out_w='2852', out_h='2006', mist_test='1',
                         full_mirror='1', weather='1', interrupted='1', status='5', low_power='1',
                         speed='350', z='0', x='1851', mach='0.8', pitch='16', thermal='4',
                         streaming='2', skips='-1', cpu_ms='NaN', drawable_ms='-1',
                         gpu_start_s='0', gpu_end_s='0', present_s='0').items():
            with self.subTest(key=k), self.assertRaises(ValueError):
                rows = self.rows.copy()
                rows[92] = dict(rows[92], **{k: v})
                s.flight(encode(rows, s.SCHEMA), 1, 'normal')
        for key in ['present_s', 'gpu_start_s', 'gpu_end_s', 't']:
            for source in [90, 91]:
                with self.subTest(key=key, source=source), self.assertRaises(ValueError):
                    rows = self.rows.copy()
                    rows[92] = dict(rows[92], **{key: rows[source][key]})
                    s.flight(encode(rows, s.SCHEMA), 1, 'normal')
        with self.assertRaises(ValueError):
            s.flight(self.raw.replace(b'356872.94161888', b'0', 1), 1, 'normal')
        with self.assertRaises(ValueError):
            s.flight(self.raw, 1, 'clear')

    def test_identity_and_completion(self):
        for old in ('Arc07', 'Apple A20 Pro GPU', 'MetalFX available=true', 'hardware RT',
                    'rows=545', 'interrupted=false', self.name, 'legs=1'):
            with self.subTest(tag=old), self.assertRaises(ValueError):
                s.launch(self.log.replace(old.encode(), b'bad'), self.name, 1, 545)
        for k, v in dict(build=216, ids=['14'], mode='timing', run='other', mist_test='clear',
                         full_mirror=0, weather=1).items():
            with self.subTest(key=k), self.assertRaises(ValueError):
                s.manifest(json.dumps(dict(self.meta, **{k: v})), self.name, 1, 'normal')
        after = s.obj((s.PHONE/'after.json').read_bytes())
        after['result']['deviceIdentifier'] = 'unrelated'
        with self.assertRaises(ValueError):
            s.readback((s.PHONE/'before.json').read_bytes(), json.dumps(after))

    def test_ledger(self):
        seq = synthetic()
        for n in (0, 1, 2, 3, 4, 19, 20):
            self.assertEqual(s.sequence(encode(seq[:n], s.LEDGER)), seq[:n])
        for bad in [seq[1:], seq+seq[:1], [seq[0], seq[2]], [seq[1], seq[0]],
                    [seq[0], dict(seq[1], folder=seq[0]['folder'])],
                    [dict(seq[0], folder='../unslotted')], [dict(seq[0], folder=self.name)],
                    [dict(seq[0], mode='clear')], [dict(seq[0], period='0')],
                    [dict(seq[0], ended='nan')], [dict(seq[0], started=seq[0]['ended'])],
                    [dict(seq[0], ended=seq[1]['started']), seq[1]],
                    [dict(seq[0], folder=seq[3]['folder'])]]:
            with self.assertRaises(ValueError):
                s.sequence(encode(bad, s.LEDGER))
        with self.assertRaises(ValueError):
            s.sequence(encode(seq, s.LEDGER)[:-1])

    def test_overlap_percentile_and_exact_open_left_window(self):
        self.assertEqual(m.coverage([(0, 7), (2, 8), (4, 9), (13, 15)]), ([(0, 9), (13, 15)], 6))
        self.assertEqual(m.intersection([(0, 4), (5, 8)], [(1, 6), (7, 10)]), 5)
        self.assertEqual(m.pct(list(range(1, 21)), 95), 19)
        self.assertEqual(m.worst([{'p': i*m.SEC//2} for i in range(5)]), (2, 0, 3, 3))
        self.assertEqual(m.worst([{'p': 2}, {'p': 2+m.SEC+1}])[0], 0)

    def test_partials_heat_direction_and_drift(self):
        for order, vals, result in [('ABBA',[10,15,17,11],(5,6)), ('BAAB',[15,10,11,17],(6,5))]:
            row = m.contrast(vals, order)
            self.assertEqual((row['forward_B_A'], row['reverse_B_A']), result)
            self.assertEqual((row['normal_drift'], row['diag_drift'], row['mean_B_A']), (1,2,5.5))
        single = m.reduce_run(s.flight(self.raw, 1, 'normal'))
        self.assertEqual(m.blocks([single]*3)[1], [])
        mixed = dict(single, formal=dict(single['formal'], thermal_path='1/2'))
        self.assertEqual(m.blocks([single]*3+[mixed])[0][0]['state'], 'mixed_heat')

    def test_synthetic_sequence_end_to_end(self):
        # Virtual files only. This never creates mock rows in phone217 or any output directory.
        seq = synthetic()
        ledger = s.PHONE/'shock-sequence.csv'
        files = {ledger: encode(seq, s.LEDGER)}
        for i, slot in enumerate(seq):
            name, period, mode = slot['folder'], int(slot['period']), slot['mode']
            d = s.PHONE/name
            meta = dict(self.meta, ids=[str(14*(period+1))], run=name,
                        mist_test=None if mode == 'normal' else mode)
            files[d/'run.json'] = json.dumps(meta).encode()
            log = self.log.replace(self.name.encode(), name.encode())
            if not period:
                log = log.replace(b'Duo 28 ', b'Duo 14 ').replace(b'period=1 ', b'period=0 ')
            files[d/'launch.log'] = log
            rows = []
            for source in self.rows:
                r = dict(source, id=meta['ids'][0], period=str(period), mist_test=str(s.MODES[mode]))
                for k in ('gpu_start_s','gpu_end_s','present_s'):
                    if float(r[k]) > 0:
                        r[k] = f'{float(r[k])+200*(i+2):.8f}'
                rows.append(r)
            files[d/'data/flight.csv'] = encode(rows, s.SCHEMA)
        real_read, real_exists = Path.read_bytes, Path.exists
        with patch.object(Path, 'read_bytes', lambda path: files[path] if path in files else real_read(path)), \
             patch.object(Path, 'exists', lambda path: path in files or real_exists(path)):
            info, sources, windows, groups, contrasts = s.collect(False)
            self.assertEqual(len(sources), 22)
            self.assertEqual([r['completed'] for r in groups], [4]*5)
            self.assertEqual(len([r for r in contrasts if r['metric']=='worst_1s']), 5)
            self.assertIn('direct', s.summary(info, windows, groups, contrasts))
            self.assertTrue(all(r['mean_B_A'] == 0 for r in contrasts))
            files[ledger] = encode(seq[:3], s.LEDGER)
            self.assertEqual(s.collect(False)[-1], [])
            files[s.PHONE/seq[1]['folder']/'data/flight.csv'] = files[s.PHONE/seq[0]['folder']/'data/flight.csv']
            with self.assertRaisesRegex(ValueError, 'duplicate flight'):
                s.collect(False)

    def test_outputs_confined_and_exclusive(self):
        for out in (s.HOME, s.HOME/'shock.py', s.PHONE/'not-output'):
            with self.assertRaises(ValueError):
                s.run(out, True)


if __name__ == '__main__':
    unittest.main(verbosity=2)
