"""Fault injection independent of any aircraft or frozen reference files."""
import math
import unittest
from tools.compare import HEADER, STEP, read_specs, summarize, trace

SPECS = read_specs()


def sample(**edits):
    row = [0.0]*96
    row[12] = 1.0
    for field, v in edits.items():
        idx = next(i for i, (name, _, _) in enumerate(SPECS) if name == field)
        row[idx] = v
    return row


def encode(*rows):
    return HEADER.pack(b'SKY08R01', 120, 96, len(rows), 16) + b''.join(
        STEP.pack(t, *r) for t, r in enumerate(rows, 1))


class Validation(unittest.TestCase):
    def check(self, *rows):
        return summarize('test', encode(*[sample() for _ in rows]), encode(*rows), len(rows), 16, SPECS)

    def test_exact(self):
        r = self.check(sample())
        self.assertTrue(r['passed'])
        self.assertIsNone(r['first_delta'])
        self.assertIsNone(r['first_over'])

    def test_first_difference_then_out_of_bounds(self):
        r = self.check(sample(), sample(z=1e-8), sample(x=.15, y=.15), sample(y=.4))
        self.assertFalse(r['passed'])
        self.assertEqual((r['first_delta'], r['first_over']), (2, 3))
        self.assertEqual(r['fields'][1]['first_over'], 4)
        self.assertEqual(r['fields'][1]['peak_tick'], 4)
        self.assertEqual(r['fields'][96]['first_over'], 3)
        self.assertEqual(r['fields'][1]['max_abs'], .4)
        self.assertEqual(r['failed_steps'], 2)

    def test_sign_and_wrapped_angle(self):
        r = self.check(sample(qw=-1, heading=math.tau))
        self.assertTrue(r['passed'])
        self.assertEqual(r['fields'][99]['max_abs'], 0)
        self.assertEqual(r['fields'][86]['max_abs'], 0)

    def test_angular_difference(self):
        a = math.radians(.13)/2
        r = self.check(sample(qx=math.sin(a), qw=math.cos(a)))
        self.assertAlmostEqual(r['fields'][99]['max_abs'], .13)
        self.assertFalse(r['passed'])

    def test_events_and_contact(self):
        for key in ('wheels', 'gear_cmd', 'wheel0', 'sas', 'end', 'auto'):
            with self.subTest(key=key):
                r = self.check(sample(), sample(**{key: 1}))
                self.assertEqual(r['first_over'], 2)
        self.assertEqual(self.check(sample(spray_right=.1))['first_over'], 1)

    def test_nonfinite_and_invalid_quaternion(self):
        for r in (sample(speed=math.inf), sample(x=math.nan), sample(qw=0), sample(sas=.8)):
            with self.assertRaises(ValueError):
                self.check(r)

    def test_truncation_wrong_sequence_wrong_header(self):
        data = encode(sample(), sample())
        for b in (data[:-1], data+bytes(1), b'x'+data[1:], data[:24] + data[24+772:] + data[24:24+772]):
            with self.assertRaises(ValueError):
                list(trace(b, 2, 16, 'bad'))
        with self.assertRaises(ValueError):
            list(trace(data, 2, 8, 'bad'))
