import math
import random
import unittest

from cases import analyze, make
from findings import regular
from metrics import turn


def labeled(report, kind):
    return [e for e in report["events"] if e["kind"] == kind]


class Display(unittest.TestCase):
    def test_regular_20_to_120_fps_and_first60(self):
        for hz in (20, 24, 25, 30, 40, 60, 80, 90, 120):
            report = analyze(make([1000./hz]*144))
            row = report["runs"][0]
            self.assertAlmostEqual(row["fps"], hz, places=4)
            self.assertLess(row["err_rms_ms"], .00001)
            self.assertEqual(row["worst_1s"], hz)
            self.assertEqual(row["gt40_n"], 144 if hz < 25 else 0)
            self.assertEqual(next(w for w in report["windows"] if w["window"]=="first60")["intervals"], 59)
            self.assertEqual(report["events"], [])

    def test_constant_speed_display_divisors_do_not_imply_motion_or_stalls(self):
        # Exact 60/30 alternation, plus Mac-like irregular display granularity.
        for pattern in ([1000./60., 1000./30.], [16.67, 16.67, 50.01],
                        [12.5, 25., 12.5], [8.33, 16.66, 16.66, 8.33, 33.32]):
            x = pattern*60
            result = analyze(make(x, [sum(pattern)/len(pattern)]*len(x), yaw=lambda t: 3.*t))
            self.assertTrue(all(e["kind"] == "bands" for e in result["events"]), pattern)
            self.assertEqual(result["runs"][0]["stall_n"], 0)
            self.assertLess(result["runs"][0]["look_p95_deg"], 1.e-8)

    def test_hardware_cadence_with_sim_tracking(self):
        x = [16.667, 33.334]*100
        result = analyze(make(x, yaw=lambda t: t))
        r = result["runs"][0]
        self.assertGreater(r["recurrent_n"], 0)
        self.assertEqual((r["motion_n"], r["stall_n"], r["repeat_n"]), (0, 0, 0))

    def test_slow_ramp_and_frequency_transition(self):
        for seq in ([17.+.10*i for i in range(290)], [16.67]*100+[41.67]*100,
                    [30.+10.*math.sin(i/80.) for i in range(300)]):
            result = analyze(make(seq))
            self.assertEqual(result["events"], [])

    def test_one_prolonged_gap_and_excess(self):
        x = [20.]*150
        x[39] = 33.
        x[110] = 99.
        result = analyze(make(x))
        self.assertEqual([e["right"] for e in labeled(result, "stall")], [112])
        self.assertEqual([e["right"] for e in labeled(result, "cadence")], [41])
        self.assertAlmostEqual(labeled(result, "stall")[0]["excess_ms"], 79., places=5)
        self.assertEqual(labeled(result, "motion"), [])
        self.assertEqual(labeled(result, "repeat"), [])

    def test_pause_longer_than_the_baseline_radius(self):
        x = [20.]*120
        x[60] = 3000.
        result = analyze(make(x))
        self.assertEqual(len(labeled(result, "stall")), 1)
        self.assertAlmostEqual(labeled(result, "stall")[0]["p_ms"], 3000.)
        self.assertEqual(result["runs"][0]["worst_1s"], 0)

    def test_repeating_gpu_work_spike_kept_despite_quantized_intervals(self):
        rows = make([16.67, 16.67, 50.01]*50)
        for r in rows[3::3]:
            r["gpu_start_s"] -= .025
        report = analyze(rows)
        self.assertGreater(len(labeled(report, "stall")), 30)
        self.assertTrue(any(e["series"] == "长停顿" for e in labeled(report, "repeat")))

    def test_zero_receipt_bridge_observes_full_hitch_once(self):
        rows = make([20.]*120)
        for r in rows[51:54]:
            r["present_s"] = 0.
        report = analyze(rows)
        r = report["runs"][0]
        self.assertAlmostEqual(r["longest_ms"], 80., places=5)
        self.assertEqual((r["stall_n"], r["bridges"], r["motion_n"]), (1, 1, 0))
        self.assertEqual(labeled(report, "bridge")[0]["zeros"], 3)

    def test_missing_receipt_prevents_long_gap_inference(self):
        rows = make([20.]*120)
        for r in rows[51:54]:
            r["received"] = 0
        report = analyze(rows)
        self.assertAlmostEqual(max(r["longest_ms"] or 0. for r in report["runs"]), 20., places=5)
        self.assertFalse(labeled(report, "stall"))
        self.assertEqual(report["audit"]["intervals"], 116)
        self.assertEqual(len(labeled(report, "receipt_missing")), 3)

    def test_short_window_no_baseline_means_unknown(self):
        result = analyze(make([20., 100., 20.]))
        r = result["runs"][0]
        self.assertEqual((r["baseline_n"], r["stall_n"]), (0, 0))
        self.assertIsNone(r["worst_1s"])
        self.assertIn("局部基线不足", r["limits"])

    def test_incomplete_pose_and_optional_channels_not_fabricated(self):
        rows = make([20.]*40)
        for r in rows:
            r.update(look_z="", up_y="", qx="", vx="", status="", hud_ms="", uploads="", stream="")
        result = analyze(rows)
        r = result["runs"][0]
        self.assertEqual((r["look_n"], r["movement_n"], r["gpu_n"], r["hud_n"]), (0, 0, 0, 0))
        self.assertEqual(r["intervals"], 40)


class Motion(unittest.TestCase):
    def test_real_motion_doublet_with_stable_presentation(self):
        report = analyze(make([32.]*160, [19., 45.]*80))
        row = report["runs"][0]
        self.assertAlmostEqual(row["err_rms_ms"], 13., places=5)
        self.assertAlmostEqual(row["advance_ratio"], 1., places=5)
        self.assertAlmostEqual(row["travel_err_rms_ms"], 13., places=5)
        self.assertGreater(row["motion_n"], 130)
        self.assertEqual(row["stall_n"], 0)
        cycles = labeled(report, "repeat")
        self.assertTrue(cycles)
        self.assertTrue(all(abs(e["period_ms"] - 64.) < 1.e-4 for e in cycles))

    def test_large_step_changes_and_good_interpolation(self):
        rows = make([20., 28., 31., 16.5]*20)
        for r in rows:
            t = r["sim_s"]
            r.update(x=5*t*t+200*t, vx=200+10*t)
        r = analyze(rows)["runs"][0]
        self.assertLess(r["fixed_err_rms_ms"], 1.e-8)
        self.assertLess(r["travel_minus_sim_rms_ms"], 1.e-8)

    def test_fixed_tick_mistake_detected(self):
        rows = make([20., 29., 18., 26.]*40)
        for r in rows:
            r.update(sim_s=r["prior_tick"]/120.)
        result = analyze(rows)
        self.assertGreater(result["runs"][0]["fixed_err_rms_ms"], 1.)

    def test_same_sim_while_stationary_does_not_imply_movement(self):
        report = analyze(make([20.]*80, [0.]*80, speed=0.))
        r = report["runs"][0]
        self.assertEqual((r["zero_sim_n"], r["same_sim_n"], r["movement_n"]), (80, 0, 0))
        self.assertFalse(labeled(report, "motion"))
        self.assertFalse(labeled(report, "camera"))

    def test_same_sim_while_flying_is_visible(self):
        s = [20.]*80
        s[30] = 0.
        report = analyze(make([20.]*80, s))
        self.assertEqual(report["runs"][0]["zero_sim_n"], 1)
        self.assertEqual(labeled(report, "same_sim")[0]["right"], 32)
        self.assertFalse(labeled(report, "camera"))

    def test_displacement_jump_without_clock_jump(self):
        rows = make([20.]*60)
        for r in rows[28:]:
            r["x"] += 8.
        report = analyze(rows)
        self.assertEqual([e["right"] for e in labeled(report, "travel")], [29])
        self.assertLess(report["runs"][0]["err_rms_ms"], 1.e-5)

    def test_phase_reset_independent_of_receipt(self):
        rows = make([20.]*90)
        for r in rows[20:50]:
            r["phase_ms"] = 8.
        rows[20]["step_ms"] -= 8.
        rows[50]["present_s"] = 0.
        result = analyze(rows)
        self.assertEqual([(e["right"], e["phase_residual_ms"]) for e in labeled(result, "phase")], [(51, -8.)])

    def test_quaternion_antipodes(self):
        self.assertEqual(turn((0., 0., 0., 1.), (0., 0., 0., -1.)), (0., 0., 0.))

    def test_smooth_angular_motion_under_variable_presentation(self):
        x = [15., 35.]*80
        result = analyze(make(x, [25.]*160, yaw=lambda t:350.+6.*t+.1*t*t))
        r = result["runs"][0]
        self.assertEqual(r["camera_n"], 0)
        self.assertLess(r["look_p95_deg"], 1.e-8)
        self.assertGreater(r["timing_p95_deg"], .05)

    def test_camera_step_and_body_following_control(self):
        step = lambda t:.1*t+(.025 if t>=1.31 else 0.)
        report = analyze(make([20.]*120, yaw=step))
        camera = labeled(report, "camera")
        self.assertEqual(len(camera), 1)
        self.assertAlmostEqual(camera[0]["look_residual"], .025)
        self.assertEqual(labeled(analyze(make([20.]*120, yaw=step, body=step)), "camera"), [])

    def test_vertical_and_relative_eye_steps_are_distinct(self):
        rows = make([20.]*90)
        for r in rows[30:]:
            r.update(up_x=math.sin(.0005), up_y=math.cos(.0005))
        for r in rows[60:]:
            r["eye_y"] += .021
        result = analyze(rows)
        self.assertEqual([e["right"] for e in labeled(result, "roll")], [31])
        self.assertEqual([e["right"] for e in labeled(result, "eye")], [61])
        self.assertFalse(labeled(result, "camera"))

    def test_camera_zero_basis_is_unknown(self):
        rows = make([20.]*90)
        for r in rows:
            r["look_z"] = 0.
        r = analyze(rows)["runs"][0]
        self.assertEqual((r["look_n"], r["camera_n"]), (0, 0))
        self.assertIsNone(r["look_p95_deg"])


class Controls(unittest.TestCase):
    def test_timing_signals_and_resources_only_coincide(self):
        seq = [20.]*260
        indices = [31, 59, 89, 119, 152, 186, 231]
        for i in indices:
            seq[i] = 80.
        rows = make(seq)
        for i in indices:
            r = rows[i+1]
            r.update(work_ms=20., hud_ms=4., uploads=2, stream=1,
                     gpu_start_s=r["gpu_start_s"]-.010, acquired_s=r["acquired_s"]+.010,
                     commit_s=r["begin_s"]+.016, cpu_end_s=r["begin_s"]+.017)
        report = analyze(rows)
        self.assertEqual(len(labeled(report, "stall")), 7)
        cross = {a["signal"]: a for a in report["associations"] if a["kind"]=="stall"}
        for key in ("CPU", "GPU", "GPU完成间隔", "HUD", "等待", "上传", "流送"):
            self.assertEqual(cross[key]["at_event"], 7)
            self.assertTrue(cross[key]["sufficient"])
        self.assertEqual(cross["上传"]["elsewhere"], 0)
        self.assertFalse(labeled(report, "repeat"))

    def test_no_repeated_period_from_sparse_gaps_or_a_chirp(self):
        rng = random.Random(315)
        for gaps in ([.100]*4, [.100]*3+[.400]+[.100]*4,
                     [rng.uniform(.05, .5) for _ in range(50)],
                     [.055+.018*i for i in range(16)]):
            t = 0.
            hits = [dict(display_s=t, t_s=t, right=1)]
            for i, gap in enumerate(gaps, 2):
                t += gap
                hits.append(dict(display_s=t, t_s=t, right=i))
            self.assertFalse(list(regular(hits)))

    def test_repeats_not_joined_through_missing_receipts(self):
        report = make([50.]*34, [25.,75.]*17)
        for i in (9, 18, 26):
            report[i]["received"] = 0
        self.assertFalse(labeled(analyze(report), "repeat"))

    def test_partial_pose_does_not_imply_no_camera_issue(self):
        rows = make([20.]*80)
        for r in rows:
            r.update(qx="", hud_ms="", uploads="", stream="")
        r = analyze(rows)["runs"][0]
        self.assertGreater(r["look_n"], 0)
        self.assertEqual(r["look_tested_n"], 0)
        for note in ("机体参考不足", "HUD", "上传", "流送"):
            self.assertIn(note, r["limits"])
