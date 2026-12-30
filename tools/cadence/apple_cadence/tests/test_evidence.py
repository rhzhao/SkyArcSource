"""Synthetic native recorder controls. Identifiers and clock origins stay private."""
import itertools
import unittest

import diagnose
from cases import PRIVATE, analyze, csv_bytes
from intake import InputIssue
from test_as7 import CORE, session
from test_flight import FLIGHT, assess, flight
from test_phase import events


def raw(rows, tail=()):
    return csv_bytes(rows, [*CORE, *tail, "use_rate"])


class SourceEvidence(unittest.TestCase):
    def test_one_stray_source_cannot_hide_a_conflicting_overlap(self):
        rows = flight(25)
        second = [x.copy() for x in rows[9:]]
        second[3]["present_s"] += .005
        second[-1]["input_source"] = 4
        for tail in ((), FLIGHT):
            for parts in itertools.permutations((raw(rows[:15], tail), raw(second, tail))):
                report = analyze(*parts, arc07=True)
                audit = report["audit"]
                self.assertEqual((report["status"], audit["mixed_source_sessions"]), ("partial", 1))
                self.assertTrue(session(report)["mixed_source"])
                self.assertEqual((audit["submitted"], audit["duplicates"], audit["conflicts"]), (25, 5, 1))
                self.assertEqual((audit["missing_attempts"], audit["intervals"]), (1, 22))
                self.assertFalse(any(r["first_attempt"] <= 13 <= r["last_attempt"] for r in report["runs"]))
                self.assertNotIn(str(PRIVATE), diagnose.json_text(report))

    def test_no_guess_when_mixed_copy_lacks_a_witness_or_matches_multiple_sources(self):
        rows = flight(18)
        tour = flight(18, 4)
        mixed = rows[9:14] + tour[14:]
        for parts in ((rows[:8], mixed), (rows, tour, mixed), (rows, [dict(x, sim_s=2.) for x in mixed])):
            for order in itertools.permutations(parts):
                with self.assertRaises(InputIssue):
                    analyze(*(raw(part) for part in order))

    def test_quarantine_survives_multiple_mixed_copies_and_reused_submissions(self):
        rows = flight(12)
        rows[-1]["input_source"] = 4
        rows[6]["submission"] = rows[5]["submission"]
        corrupt = rows + [dict(rows[3], sim_s=4.)]
        for parts in ((rows, corrupt, corrupt), (rows[:8], corrupt), (corrupt, rows)):
            a = analyze(*(raw(x) for x in parts))["audit"]
            self.assertEqual((a["conflicts"], a["reused_submissions"], a["submitted"]), (1, 2, 10))

    def test_same_clock_number_is_not_global_across_clean_sources(self):
        manual, replay = flight(10), flight(10, 5, 2)
        for tail in ((), FLIGHT):
            r = analyze(raw(manual, tail), raw(replay, tail))
            self.assertEqual((r["status"], len(r["runs"]), r["audit"]["submitted"]), ("ok", 2, 22))
            self.assertEqual(sum("reflight" in s for s in r["audit"]["sessions"]), 1)
            self.assertNotIn("mixed_source_sessions", r["audit"])

    def test_layout_rejected_before_script_source_assignment_is_not_hand_evidence(self):
        rows = flight(15, 4)
        rows[6].update(event="layout_drawable", submission=0, input_source=0, marker=0, live=0,
                       aircraft=0, clock=0, camera_fix=0, received=0, completed=0)
        for x in rows[7:]:
            x["submission"] -= 1
        r = analyze(raw(rows))
        self.assertEqual((r["status"], len(r["runs"]), r["audit"]["bridges"]), ("ok", 2, 0))
        self.assertEqual(r["audit"]["non_submission"], {"layout_drawable": 1})
        self.assertNotIn("mixed_source_sessions", r["audit"])
        rows[6]["clock"] = 4
        self.assertEqual(analyze(raw(rows))["status"], "partial")
        rows[6]["clock"] = 0
        for x in rows[:6]+rows[7:]:
            x.update(input_source=5, marker=2)
        with self.assertRaises(InputIssue):
            analyze(raw(rows))

    def test_any_reflight_mix_in_one_file_is_rejected(self):
        for other in (0, 1, 2, 3, 4, 6, ""):
            rows = flight(15, 5, 2)
            rows[-1]["input_source"] = other
            for tail in ((), FLIGHT):
                with self.assertRaises(InputIssue):
                    analyze(raw(rows, tail))

    def test_a_mixed_file_is_partial_even_if_a_cut_or_filter_hides_the_transition(self):
        for changes in ({}, {"segment": 2}, {"live": 0}):
            rows = flight(19)
            for r in rows[10:]:
                r.update(input_source=3, **changes)
            report = analyze(raw(rows))
            self.assertEqual(report["status"], "partial")
            self.assertTrue(session(report)["mixed_source"])
            self.assertIn("来源混用", diagnose.text_report(report, 0))


class ControllerEvidence(unittest.TestCase):
    def test_inactive_to_active_uses_adjacent_attempts_even_when_timing_cuts(self):
        rows = flight(14)
        for x in rows[:4]:
            x.update(dict.fromkeys(FLIGHT, 0))
        for x in rows[4:]:
            x.update(segment=2)
        self.assertEqual(assess(rows)["status"], "ok")
        for x in rows[4:]:
            x.update(flight_pref_hz=120, flight_changes=1, flight_reason=1)
        r = assess(rows)
        self.assertEqual((r["status"], r["audit"]["experiment_issues"]), ("partial", {"flight_attach": 1}))
        self.assertEqual(events(r, "experiment_issue")[0]["attempt"], 5)
        self.assertEqual((session(r)["flight"]["unknown_n"], r["audit"]["slot_switch_n"]), (1, 0))
        # A missing attempt or a change in the recorder's loss count removes the proof.
        self.assertFalse(assess(rows[:3]+rows[4:])["audit"]["experiment_issues"])
        for x in rows[4:]:
            x.update(dropped=1)
        self.assertFalse(assess(rows)["audit"]["experiment_issues"])

    def test_active_link_can_continue_across_segment_without_a_switch(self):
        rows = flight(44)
        for r in rows[36:]:
            r.update(segment=2)
        report = assess(rows)
        self.assertEqual(report["status"], "ok")
        self.assertEqual(report["runs"][-1]["slot_pref_first_hz"], 120)
        self.assertEqual(report["audit"]["slot_switch_n"], 1)


class ClockEvidence(unittest.TestCase):
    def test_commit_before_begin_without_acquire_cannot_pollute_durations(self):
        rows = flight(15)
        t = rows[7]["begin_s"]
        rows[7].update(acquire_s="", acquired_s="", commit_s=t-2., gpu_start_s=t-1.999,
                       gpu_end_s=t-1.995, complete_cb_s=t-1.994)
        r = assess(rows)
        x, = r["runs"]
        self.assertEqual((r["status"], x["invalid_wait"], x["gpu_unavailable"]), ("partial", 1, 1))
        self.assertEqual((x["g_n"], x["direct_n"], x["delivery_n"], x["wait_n"]), (13, 15, 14, 14))
        self.assertAlmostEqual(x["delivery_p95_ms"], 2., places=5)
        e, = events(r, "gpu_unknown")
        self.assertEqual(e["clock_order"], "commit_before_begin")
        for name in ("wait_ms", "gpu_ms", "gpu_queue_ms", "delivery_ms", "commit_lag_ms"):
            self.assertIsNone(e[name])
        self.assertIn("早于本次开始", diagnose.markdown(r, 3))

    def test_gpu_end_after_presentation_is_separate_from_display_and_failure(self):
        for start in (-.002, .002):
            rows = flight(15)
            t = rows[7]["present_s"]
            rows[7].update(gpu_start_s=t+start, gpu_end_s=t+.010, complete_cb_s=t+.011)
            r = assess(rows)
            x, = r["runs"]
            self.assertEqual((r["status"], x["invalid_wait"], x["gpu_unavailable"]), ("partial", 0, 1))
            self.assertEqual((x["g_n"], x["slot_60_g_n"], x["direct_n"], x["delivery_n"]), (13, 13, 15, 14))
            self.assertNotIn("gpu_fault_sessions", r["audit"])
            self.assertEqual(r["audit"]["clock_order"], {"present_before_gpu_end": 1})
            e, = events(r, "gpu_unknown")
            self.assertIsNone(e["gpu_ms"])
            self.assertAlmostEqual(e["reported_gpu_ms"], 10.-start*1000., places=5)
            self.assertAlmostEqual(e["gpu_start_minus_present_ms"], start*1000., places=5)
            self.assertAlmostEqual(e["gpu_end_minus_present_ms"], 10., places=5)
            self.assertIn("不能据此认定故障", diagnose.text_report(r, 1))

    def test_callback_order_is_descriptive_only(self):
        rows = flight(15)
        rows[7]["complete_cb_s"] = rows[7]["present_s"]+.00019354
        rows[9]["present_cb_s"] = rows[9]["present_s"]-.0003
        r = assess(rows)
        self.assertEqual((r["status"], r["runs"][0]["g_n"], r["audit"]["gpu_unavailable"]), ("ok", 15, 0))
        a, b = events(r, "callback_order")
        self.assertAlmostEqual(a["complete_cb_minus_present_ms"], .19354, places=5)
        self.assertAlmostEqual(b["present_cb_minus_present_ms"], -.3, places=5)
        self.assertIn("回调顺序", diagnose.text_report(r, 2))
        self.assertNotIn("clock_order", r["audit"])

    def test_rounding_tolerance_and_zero_or_unknown_receipt(self):
        rows = flight(15)
        t = rows[7]["present_s"]
        rows[7].update(gpu_end_s=t+1.e-8, complete_cb_s=t+1.e-8)
        self.assertEqual(assess(rows)["status"], "ok")
        for state in (dict(present_s=0.), dict(received=0, present_s=t-.015)):
            rows[7].update(**state)
            r = assess(rows)
            self.assertEqual(r["audit"]["gpu_unavailable"], 0)
            self.assertFalse(events(r, "callback_order"))
