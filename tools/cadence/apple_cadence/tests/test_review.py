"""Regression cases for clocks, cropped traces and descriptive event labels."""
import io
import json
import math
from pathlib import Path
import stat
import unittest
from unittest.mock import patch

import diagnose
from intake import InputIssue
from cases import analyze, command, csv_bytes, make


def selected(report, kind):
    return [e for e in report["events"] if e["kind"] == kind]


def tremor(period, movement=.10, copy_body=False):
    rows = make([20.]*160)
    for i, r in enumerate(rows):
        a = math.radians(movement if (i//period)%2 else 0.)
        r.update(look_x=math.sin(a), look_z=-math.cos(a))
        if copy_body:
            r.update(qy=math.sin(-a*.5), qw=math.cos(a*.5))
    return rows


class Camera(unittest.TestCase):
    def test_smooth_ease_no_steps_or_pre_echoes(self):
        for ramp in (.025, .05, .13):
            def transition(t):
                u = max(0., t-1.337)
                return 8.*(u*u/(2.*ramp) if u < ramp else u-.5*ramp)
            for seq in ([16.668]*180, [12.,18.,24.]*60):
                r = analyze(make(seq, yaw=transition))["runs"][0]
                self.assertGreater(r["look_wide_gt01_n"], 0)
                self.assertEqual((r["camera_n"],r["look_gt01_n"]), (0,0))

    def test_sustained_oscillation_is_one_train(self):
        for frames in (1,2):
            report = analyze(tremor(frames))
            row = report["runs"][0]
            self.assertGreater(row["oscillation_n"], 70)
            self.assertEqual(row["repeat_n"], 1)
            self.assertAlmostEqual(selected(report, "repeat")[0]["period_ms"], 40.*frames, places=4)
            self.assertTrue(all(e["alternating"] for e in selected(report, "camera")))

    def test_synchronized_airframe_reversal_not_camera_specific(self):
        r = analyze(tremor(1, copy_body=True))["runs"][0]
        self.assertGreater(r["look_gt01_n"], 100)
        self.assertEqual((r["camera_n"], r["oscillation_n"], r["repeat_n"]), (0,0,0))

    def test_missing_pose_reference_breaks_oscillation_train(self):
        rows = tremor(1)
        for r in rows[::22]:
            r["qw"] = ""
        self.assertFalse(selected(analyze(rows), "repeat"))


class Display(unittest.TestCase):
    def test_two_close_bridges_use_direct_display_neighbors(self):
        rows = make([20.]*100)
        for r in rows[33:38]+rows[40:45]:
            r["present_s"] = 0.
        report = analyze(rows)
        stalls = selected(report, "stall")
        self.assertEqual(len(stalls), 2)
        for event in stalls:
            self.assertEqual((event["basis"], event["zeros"]), ("both", 5))
            self.assertAlmostEqual(event["baseline_ms"], 20., places=4)
            self.assertAlmostEqual(event["p_ms"], 120., places=4)
        self.assertFalse(any(a["kind"]=="stall" for a in report["associations"]))

    def test_consecutive_hitches_are_one_cluster_not_a_band(self):
        report = analyze(make([20.]*42+[120.]*3+[20.]*45))
        self.assertEqual(len(selected(report, "stall")), 3)
        self.assertFalse(selected(report, "bands"))
        self.assertFalse(selected(report, "repeat"))

    def test_frequent_large_display_band_retained_as_descriptive(self):
        for pat in ([20.,20.,100.],[25.,25.,100.],[16.67,16.67,50.01]):
            report = analyze(make(pat*30))
            self.assertTrue(selected(report, "bands"))
            self.assertFalse(selected(report, "stall"))
            self.assertFalse(selected(report, "repeat"))

    def test_early_and_late_measured_hitches_with_one_sided_basis(self):
        for ix, side in ((1,"after"),(-2,"before")):
            seq = [20.]*120
            seq[ix] = 1500.
            report = analyze(make(seq))
            stall, = selected(report, "stall")
            self.assertEqual(stall["basis"], side)
            self.assertAlmostEqual(stall["p_ms"], 1500., places=4)

    def test_tail_is_censored_and_does_not_change_closed_gaps(self):
        rows = make([20.]*200)
        for r in rows[101:]:
            r["present_s"] = 0.
        report = analyze(rows)
        event, = selected(report, "tail")
        run, = report["runs"]
        self.assertEqual(event["zeros"],100)
        self.assertAlmostEqual(event["tail_observed_ms"], 1950., places=4)
        self.assertEqual((run["worst_1s"],run["stall_n"]), (50,0))
        self.assertAlmostEqual(run["longest_ms"],20.,places=4)
        self.assertIn("不计入最长",diagnose.text_report(report,0))

    def test_whole_tail_without_anchor_has_no_invented_duration(self):
        rows = make([20.]*30)
        for r in rows:
            r["present_s"] = 0.
        report = analyze(rows)
        tail, = selected(report,"tail")
        self.assertIsNone(tail["tail_observed_ms"])
        self.assertIsNone(tail["left"])
        self.assertEqual(report["status"], "insufficient")

    def test_constant_motion_drift_is_a_whole_run_observation(self):
        report = analyze(make([40.]*120, [16.67]*120))
        self.assertFalse(selected(report,"motion"))
        self.assertEqual(len(selected(report,"rate")),1)
        for text in (diagnose.markdown(report,0),diagnose.text_report(report,0)):
            self.assertIn("0.4167",text)
            self.assertIn("累计差",text)

    def test_observable_gaps_do_not_make_impossible_resource_spans_valid(self):
        rows = make([20.]*45+[100.]+[20.]*45)
        r = rows[46]
        r["acquired_s"] += .080
        r["gpu_start_s"] -= .080
        result = analyze(rows)
        event, = selected(result,"stall")
        self.assertIsNone(event["gpu_ms"])
        self.assertIsNone(event["wait_ms"])
        self.assertEqual((result["audit"]["invalid_wait"],result["audit"]["gpu_unavailable"]),(1,1))
        self.assertEqual(result["status"], "partial")

    def test_chronologically_valid_wait_spikes_are_counted(self):
        rows = make(([20.]*9+[100.])*14+[20.]*15)
        for r in rows[10:141:10]:
            r.update(acquired_s=r["begin_s"]+.019, commit_s=r["begin_s"]+.022, cpu_end_s=r["begin_s"]+.023)
        report = analyze(rows)
        self.assertEqual(report["audit"]["invalid_wait"],0)
        self.assertEqual(len(selected(report,"stall")),14)
        self.assertEqual(len(selected(report,"repeat")),1)
        wait, = [a for a in report["associations"] if a["kind"]=="stall" and a["signal"]=="等待"]
        self.assertGreater(wait["at_event"],10)
        self.assertEqual(wait["role"],"coincidence")

    def test_presentation_identity_separate_from_work_signals(self):
        rows = make([20.]*45+[100.]+[20.]*45)
        rows[46]["gpu_start_s"] -= .010
        rows[46]["gpu_end_s"] -= .010
        report = analyze(rows)
        event, = selected(report,"stall")
        for term in ("交付等待","GPU完成间隔"):
            self.assertIn(term,event["decomposition"])
            self.assertNotIn(term,event["concurrent"])
            entry, = [a for a in report["associations"] if a["signal"]==term]
            self.assertEqual(entry["role"],"decomposition")
        self.assertIn("排除段首 0.5 秒",diagnose.markdown(report,2))


class Periods(unittest.TestCase):
    def test_one_and_two_second_periods_have_valid_gpu_timestamps(self):
        for n in (45,95):
            stride = n+1
            rows = make(([20.]*n + [100.])*10 + [20.]*16)
            for r in rows[stride::stride]:
                r["gpu_start_s"] -= .015
            result = analyze(rows)
            self.assertEqual(result["audit"]["gpu_unavailable"],0)
            self.assertEqual(len(selected(result,"stall")),10)
            train, = selected(result,"repeat")
            self.assertEqual(train["cycles"],9)
            self.assertAlmostEqual(train["period_ms"], 20.*n+100.,places=4)
            gpu, = [a for a in result["associations"] if a["signal"]=="GPU"]
            self.assertEqual(gpu["at_event"], 10)

    def test_known_and_unknown_callbacks_use_distinct_timing_domains(self):
        rows = make([20.]*200)
        for i in range(20,170,10):
            for r in rows[i:i+3]:
                r["present_s"] = 0.
        report = analyze(rows)
        train, = selected(report,"repeat")
        self.assertEqual((train["series"],train["cycles"]),("长停顿",14))
        self.assertAlmostEqual(train["period_ms"],200.,places=4)
        for r in rows:
            if not r["present_s"]:
                r["received"] = 0
        report = analyze(rows)
        self.assertFalse(selected(report,"repeat"))
        self.assertFalse(selected(report,"stall"))

    def test_drifting_train_preserves_full_span(self):
        seq = []
        for c in range(20):
            seq += [20.]*(4+c//5)+[80.]
        result = analyze(make(seq+[20.]*12))
        train, = selected(result,"repeat")
        self.assertEqual(train["cycles"],19)
        self.assertAlmostEqual(train["period_min_ms"],160.,places=4)
        self.assertAlmostEqual(train["period_max_ms"],220.,places=4)

    def test_adjacent_alternation_has_one_period_with_both_phases(self):
        for steps in ([19.,45.],[45.,19.]):
            result=analyze(make([32.]*160,steps*80))
            train, = selected(result,"repeat")
            self.assertEqual(train["series"],"推进长短步交替")
            self.assertEqual(train["partner_right"],train["right"]+1)
            self.assertAlmostEqual(train["period_ms"],64.,places=4)

    def test_period_does_not_survive_a_single_thermal_transition(self):
        rows = make(([20.]*10+[100.])*10+[20.]*20)
        for r in rows[57:]:
            r["thermal"] = 2
        self.assertFalse(selected(analyze(rows),"repeat"))


class FilesAndConditions(unittest.TestCase):
    def test_effect_switch_and_unknown_effect(self):
        for field in ("clear_pair", "planar"):
            rows = make([20.]*40)
            for r in rows[:20]:
                r[field] = 1
            report = analyze(rows,arc07=True)
            self.assertEqual([(r[field],r["intervals"]) for r in report["runs"]], [(1,19),(0,20)])
            for r in rows:
                r[field] = ""
            self.assertIn("标记缺失",analyze(rows)["runs"][0]["limits"])

    def test_tiny_finite_fields_and_prerelease(self):
        rows = make([20.]*20)
        for r in rows:
            r["skyarc_v2"] = "0.11.0-rc.2+local"
        rows[2]["qx"] = "0." + "0"*44 + "14012985"
        rows[9]["pitch"] = "1e-105"
        result = analyze(rows)
        self.assertEqual(result["audit"]["invalid_rows"],0)
        self.assertEqual(result["audit"]["intervals"],20)
        self.assertNotIn("local",diagnose.json_text(result))

    def test_empty_file_or_header_is_reported(self):
        for empty in (b"",csv_bytes([])):
            result = analyze(make([20.]*10),empty)
            self.assertEqual((result["status"],result["audit"]["empty_files"]),("partial",1))

    def test_filtered_clock_and_menu_dont_pollute_live_runs(self):
        for field in ("live","view"):
            rows = make([20.]*90)
            for r in rows[10:60]:
                r[field] = 1-r[field]
                r["target_s"] = rows[0]["target_s"]
            report = analyze(rows,arc07=True)
            self.assertEqual(report["audit"]["boundaries"],{"outside":1})
            self.assertEqual((report["status"],report["audit"]["clock_breaks"]), ("ok",0))

    def test_empty_output_rejected_before_input(self):
        with patch("diagnose.analyze") as parse:
            for name in ("", "  "):
                self.assertEqual(command(csv_bytes([]),"--out",name)[0],2)
            parse.assert_not_called()

    def test_regular_input_and_resource_limits(self):
        data = csv_bytes(make([20.]*10))
        self.assertEqual(command(data,"--max-rows","10")[0],2)
        self.assertEqual(command(data,"--max-rows","11")[0],0)
        with patch("intake.signature",return_value=(1048577,1)):
            self.assertEqual(command(data,"--max-mib","1")[0],2)
        with self.assertRaises(InputIssue):
            diagnose.analyze(["one","two"],limits=diagnose.Limits(files=1))
        with patch.object(Path,"stat") as inspect, patch("intake.os.open") as read:
            inspect.return_value.st_mode = stat.S_IFIFO
            with self.assertRaises(InputIssue):
                diagnose.analyze(["pipe"])
            read.assert_not_called()

    def test_symlink_output_refused(self):
        with patch.object(Path,"is_symlink",return_value=True), patch("diagnose.analyze") as parse:
            self.assertEqual(command(csv_bytes([]),"--out","elsewhere")[0],2)
            parse.assert_not_called()

    def test_write_failure_never_publishes_incomplete_table(self):
        report=analyze(make([20.]*12))
        for existing in (False,True):
            with patch("diagnose.check_output"), patch.object(Path,"mkdir"), \
                    patch.object(Path,"exists",return_value=existing), patch.object(Path,"rename") as publish, \
                    patch("diagnose.private_output",return_value=io.StringIO()), \
                    patch("diagnose.save_table",side_effect=OSError(28,"no space")):
                with self.assertRaises(InputIssue):
                    diagnose.export(report,Path("fresh"),3)
                publish.assert_not_called()
