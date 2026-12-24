"""CPU-only tests. Pass an empty scratch parent via TMPDIR. Keep evidence."""
import csv
import io
import os
from pathlib import Path
import tempfile
import unittest

import numpy as np
from PIL import Image

import diff


def rows(path):
    with path.open(newline='') as f:
        return list(csv.DictReader(f))


class DiffTests(unittest.TestCase):
    def test_windows(self):
        # Brute force includes ties, clipped edges and cross-tile clusters.
        rng = np.random.default_rng(211)
        for h, w in ((1, 1), (10, 42), (26, 5), (36, 40), (71, 73)):
            for density in (0.001, 0.01, 0.15, 1):
                mask = (rng.random((h, w)) < density).astype('uint8')
                mx, my = min(w, 16), min(h, 16)
                windows = np.lib.stride_tricks.sliding_window_view(mask, (my, mx))
                counts = windows.sum(axis=(-1, -2))
                y, x = np.unravel_index(counts.argmax(), counts.shape)
                expected = [x, y, mx, my, counts.max()] if counts.max() else ['', '', '', '', 0]
                self.assertEqual(diff.densest(Image.fromarray(mask), 0), expected)
        # A 16x16 window includes hits on both sides of a four-tile junction.
        mask = np.zeros((64, 64), dtype='uint8')
        mask[31:33, 31:33] = 9
        self.assertEqual(diff.densest(Image.fromarray(mask), 8), [17, 17, 16, 16, 4])

    def test_pixels(self):
        arrays = [np.zeros((33, 34, 4), dtype='uint8') for _ in range(2)]
        a, b = arrays
        a[0, :6, 1] = [1, 2, 3, 8, 9, 32]
        b[32, 33, 2] = 255
        a[32, 32, 3] = 254
        streams = {k: io.StringIO() for k in diff.HEADERS}
        tables = {k: csv.writer(v) for k, v in streams.items()}
        stats = diff.inspect('21', Image.fromarray(a), Image.fromarray(b), tables)
        self.assertEqual(stats[:5], [7, 5, 3, 1, 255])
        self.assertEqual(stats[-2:], [1, 254])
        self.assertAlmostEqual(float(stats[5]), 310/(33*34*3))
        raw = list(csv.reader(streams['peaks'].getvalue().splitlines()))
        self.assertEqual(raw[0][:5], ['21', 'rgb', '33', '32', '255'])
        self.assertEqual(raw[1][-4:], ['0', '0', '0', '-254'])
        self.assertEqual(raw[0][-4:], ['0', '0', '255', '0'])
        regions = list(csv.reader(streams['regions'].getvalue().splitlines()))
        self.assertEqual(regions[1][2:6], ['32', '32', '2', '1'])

    def test_guards(self):
        tmp = Path(tempfile.mkdtemp(dir=os.environ['TMPDIR']))
        a, b, out = (tmp / name for name in ('A', 'B', 'output'))
        a.mkdir()
        b.mkdir()
        with self.assertRaisesRegex(ValueError, 'missing'):
            diff.compare(a, b, out)
        with self.assertRaisesRegex(ValueError, 'unique'):
            diff.compare(a, b, out, ['07', '07'])
        # 07 and 21 are the only IDs in this synthetic test.
        for folder in (a, b):
            Image.new('RGB', (40, 32)).save(folder / '07.png')
        with self.assertRaisesRegex(ValueError, 'missing'):
            diff.compare(a, b, out, ['07', '21'])
        Image.new('RGB', (40, 32)).save(a / '21.png')
        with self.assertRaisesRegex(ValueError, 'missing'):
            diff.compare(a, b, out, ['07', '21'])
        Image.new('RGB', (41, 32)).save(b / '21.png')
        with self.assertRaisesRegex(ValueError, 'size'):
            diff.compare(a, b, out, ['07', '21'])
        self.assertFalse(out.exists())
        diff.compare(a, a, out, ['21', '07'])
        self.assertEqual([r['id'] for r in rows(out/'summary.csv')], ['07', '21'])
        self.assertEqual(rows(out/'peaks.csv'), [])
        with self.assertRaisesRegex(ValueError, 'empty output'):
            diff.compare(a, a, out, ['07'])
        (a / 'flight.csv').write_text('id,weather\n07,0\n')
        with self.assertRaisesRegex(ValueError, 'pose'):
            diff.compare(a, a, tmp/'incomplete', ['07'])
        (b / '07.png.bak.png').touch()
        with self.assertRaisesRegex(ValueError, 'invalid'):
            diff.compare(b, b, tmp/'invalid', ['07'])


if __name__ == '__main__':
    unittest.main()
