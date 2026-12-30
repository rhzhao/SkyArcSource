"""Native timing controls for coordinated rotation and noisy measurements."""
import math
from random import Random
import unittest

from cases import analyze, make
from findings import regular
from test_phase import events, times


def turns(look, body):
    rows = make([16.667] * len(look))
    angle, orientation = 0., 0.
    for row, dl, db in zip(rows[1:], look, body):
        angle += math.radians(dl)
        orientation -= .5 * math.radians(db)
        row.update(look_x=math.sin(angle), look_z=-math.cos(angle),
                   qy=math.sin(orientation), qw=math.cos(orientation))
    return analyze(rows)


def triplet(noise):
    return [0.] * 50 + [.15, .15 + noise, .15] + [0.] * 67


class Rotation(unittest.TestCase):
    def test_coordinated_turn_uses_same_flanks_even_if_body_not_flat(self):
        for noise in (.0003, .002, .01, .018, -.018):
            with self.subTest(noise=noise):
                r = turns(triplet(.0002), triplet(noise))
                self.assertEqual(events(r, "camera"), [])
                self.assertGreater(r["runs"][0]["look_gt01_n"], 0)

    def test_triplet_tolerates_micro_noise_and_gentle_acceleration(self):
        for slope, noise in ((0., .001), (0., .002), (.001, 0.), (-.001, .002)):
            with self.subTest(slope=slope, noise=noise):
                base = [slope*i for i in range(120)]
                r = turns([x+y for x,y in zip(base, triplet(noise))], base)
                camera = events(r, "camera")
                self.assertEqual([e["right"] for e in camera], [52, 53, 54])
                self.assertTrue(all(e["body_control_deg"] < .003 for e in camera))

    def test_roll_and_eye_also_compare_the_same_body_interval(self):
        for kind in ("eye","roll"):
            for synchronized in (False, True):
                rows = make([16.667]*120)
                angle = body = 0.
                for row,dl,db in zip(rows[1:], triplet(.001), triplet(.018)):
                    angle += math.radians(dl)
                    if synchronized:
                        body += math.radians(db)*.5
                    if kind == "roll":
                        row.update(up_x=math.sin(angle),up_y=math.cos(angle))
                    else:
                        row["eye_x"] = math.degrees(angle)*.1
                    row.update(qz=math.sin(body),qw=math.cos(body))
                self.assertEqual(len(events(analyze(rows),kind)),0 if synchronized else 3)

    def test_smooth_acceleration_alone_is_not_a_step(self):
        base = [.001*i for i in range(120)]
        self.assertEqual(events(turns(base, [0.]*120), "camera"), [])

    def test_six_frame_reversal_keeps_complete_period(self):
        for noise in (.001, .002):
            pattern = [.2, .2+noise, .2, -.2, -.2-noise, -.2] * 30
            r = turns(pattern, [0.]*len(pattern))
            repeats = events(r, "repeat")
            self.assertEqual(len(repeats), 1)
            self.assertAlmostEqual(repeats[0]["period_ms"], 100.002, places=3)
            self.assertGreater(len(events(r, "camera")), 160)
            self.assertEqual(events(turns(pattern, pattern), "camera"), [])


def short_wait(count=6, wait_ms=25.2):
    rows = make([8.333]*30 + [33.333]*count + [8.333]*30)
    for row in rows[31:31+count]:
        start = row["begin_s"]
        wait = .001 * wait_ms
        row.update(acquired_s=start+.001+wait, commit_s=start+.002+wait,
                   cpu_end_s=start+.003+wait, wait_ms=wait_ms)
    return rows


class Delays(unittest.TestCase):
    def test_single_nearby_slow_frame_does_not_erase_six_measured_intervals(self):
        for distance in (3, 4):
            seq = [16.667]*30 + [150.]*6 + [16.667]*distance + [45.] + [16.667]*30
            for p in (seq, seq[::-1]):
                with self.subTest(distance=distance, first=p.index(150.)):
                    r = analyze(make(p))
                    stalls = [e for e in events(r, "stall") if e["basis"] == "flanks"]
                    self.assertEqual(len(stalls), 6)
                    self.assertEqual(len(events(r, "stall")) + len(events(r, "cadence")), 7)
                    self.assertAlmostEqual(sum(e["p_ms"] for e in stalls), 900., places=3)
                    self.assertAlmostEqual(r["runs"][0]["longest_ms"], 150., places=3)
        few = [16.667]*30 + [150.]*6 + [16.667]*2 + [45.] + [16.667]*30
        self.assertFalse(any(e["basis"] == "flanks" for e in events(analyze(make(few)), "stall")))

    def test_short_group_requires_valid_wait_in_each_interval_and_both_flanks(self):
        r = analyze(short_wait())
        stalls = events(r, "stall")
        self.assertEqual([e["right"] for e in stalls], list(range(32,38)))
        self.assertTrue(all(e["basis"] == "wait_flanks" and "等待" in e["concurrent"] for e in stalls))
        self.assertFalse(events(r, "repeat"))
        for idx in (29, 33, 38):
            rows = short_wait()
            rows[idx]["acquired_s"] = ""
            self.assertFalse(any(e["basis"] == "wait_flanks" for e in events(analyze(rows), "stall")))
        for count, wait in ((6,4.), (6,9.), (16,25.2)):
            self.assertFalse(events(analyze(short_wait(count, wait)), "stall"))

    def test_late_commit_keeps_presentations_but_cannot_support_wait_or_gpu(self):
        rows = short_wait()
        for row in rows[31:37]:
            p = row["present_s"]
            row.update(acquired_s=p+.0182, commit_s=p+.0192, cpu_end_s=p+.0194,
                       gpu_start_s=p+.0197, gpu_end_s=p+.0237, complete_cb_s=p+.0239)
        r = analyze(rows)
        self.assertEqual(r["status"], "partial")
        self.assertEqual(r["audit"]["intervals"], 66)
        self.assertEqual(r["audit"]["gpu_unavailable"], 6)
        self.assertEqual(r["audit"]["invalid_wait"], 6)
        self.assertFalse(events(r, "stall"))
        self.assertAlmostEqual(r["runs"][0]["longest_ms"], 33.333, places=3)

    def test_rate_transitions_or_recurring_bands_alone_do_not_imply_stalls(self):
        for seq in ([16.667]*40+[33.333]*80, [33.333]*60+[16.667]*60,
                    [16.667]*40+[25.5]*60+[16.667]*40, [8.333]*40+[33.333]*6+[8.333]*40,
                    [16.667]*40+[50.]*24+[16.667]*40,
                    ([16.667]*3+[50.]*6)*10, ([16.667]*4+[50.]*12)*10):
            with self.subTest(length=len(seq)):
                r = analyze(make(seq))
                self.assertFalse(events(r, "stall"))
                self.assertFalse(events(r, "cadence"))


class Sweep(unittest.TestCase):
    def test_recover_realistic_flanks_with_no_reuse_or_extrapolated_periods(self):
        sweep = [.100*1.025**i for i in range(1,36)]
        for noise in (.00008, .00025, .002, None):
            wobble = [noise*(-1)**i if noise else i*.00003 for i in range(20)]
            gaps = [.100+x for x in wobble] + sweep + [sweep[-1]+x for x in wobble]
            for record in (gaps, gaps[::-1]):
                with self.subTest(noise=noise, first=record[0]):
                    runs = list(regular(list(times(record))))
                    self.assertEqual(len(runs), 2)
                    self.assertLess(runs[0][1]["end_right"], runs[1][0]["right"])
                    for start, result in runs:
                        a, b = start["right"]-1, result["end_right"]-1
                        self.assertGreaterEqual(b-a, 18)
                        self.assertAlmostEqual(result["period_mean_ms"], 1000.*sum(record[a:b])/(b-a), places=4)
                        self.assertLessEqual(result["period_max_ms"]-result["period_min_ms"], 8.)

    def test_monotonic_sweeps_with_noise_and_local_phase_breaks(self):
        for ratio,n in ((1.045,35), (1.025,35), (1.015,55), (1.007,110), (1.003,300)):
            for seed in range(8):
                rng = Random(seed)
                gaps = [.100*ratio**i + rng.uniform(-.002, .002) for i in range(n)]
                for record in (gaps, gaps[::-1]):
                    with self.subTest(ratio=ratio, seed=seed):
                        self.assertFalse(list(regular(list(times(record)))))
