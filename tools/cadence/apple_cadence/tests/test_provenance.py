"""Synthetic controls for incomplete provenance and independently observed clocks."""
import itertools
import unittest

import diagnose
from cases import PRIVATE, analyze, csv_bytes
from intake import InputIssue
from test_as7 import CORE, read_file, session
from test_evidence import raw
from test_flight import FLIGHT, assess, flight
from test_phase import events


class Unattributed(unittest.TestCase):
    def check_clean(self, expected, actual):
        self.assertEqual(actual["status"], "partial")
        for k in ("runs", "windows", "events", "associations"):
            self.assertEqual(actual[k], expected[k], k)
        for k in ("sessions", "submitted", "intervals", "conflicts", "duplicates", "reused_submissions",
                  "controllers", "boundaries", "experiment_issues", "gpu_fault_sessions", "non_submission"):
            self.assertEqual(actual["audit"].get(k), expected["audit"].get(k), k)

    def test_missing_or_out_of_range_file_cannot_change_a_clean_recording(self):
        for source, tail in ((0, ()), (4, ()), (0, FLIGHT), (5, FLIGHT)):
            rows = flight(25, source, 2 if source == 5 else 0)
            good = raw(rows[:15], tail)
            baseline = analyze(good)
            for code in ("", "NaN", -1, 256, f"0{source}", f"+{source}", f"0_{source}", f" {source} "):
                other = [dict(r, input_source=code) for r in rows[9:]]
                other[3]["present_s"] += .005
                for parts in itertools.permutations((good, raw(other, tail))):
                    with self.subTest(source=source, code=code):
                        r = analyze(*parts)
                        self.check_clean(baseline, r)
                        u = r["audit"]["unattributed"]
                        self.assertEqual((u["rows"], u["submitted"], u["same_attempt_rows"]), (17, 17, 6))
                        self.assertIn("6 行与保留尝试同号", diagnose.text_report(r, 0))
                        self.assertNotIn(str(PRIVATE), diagnose.json_text(r))

    def test_a_bad_ticket_cannot_displace_a_clean_attempt_or_submission(self):
        rows = flight(15)
        good = raw(rows, FLIGHT)
        baseline = analyze(good)
        for change in (dict(attempt=14, submission=14), dict(attempt=17, submission=14)):
            bad = dict(rows[13], input_source="00", sim_s=10., **change)
            # A canonical peer in the same file can identify its writer, but
            # a malformed label still cannot invalidate a clean submission.
            other = raw([rows[11], bad], FLIGHT)
            for parts in ((good, other), (other, good)):
                r = analyze(*parts)
                self.assertEqual(r["runs"], baseline["runs"])
                self.assertEqual(r["audit"]["sessions"], baseline["audit"]["sessions"])
                self.assertEqual(r["audit"]["unattributed"]["rows"], 1)
                self.assertEqual((r["audit"]["conflicts"], r["audit"]["reused_submissions"]), (0, 0))

    def test_raw_occurrences_do_not_multiply_with_coincident_clean_sources(self):
        a, b = raw(flight(10)), raw(flight(10, 4))
        unknown = raw([dict(x, input_source="") for x in flight(10)[4:8]])
        r = analyze(unknown, b, unknown, a)
        self.check_clean(analyze(a, b), r)
        u = r["audit"]["unattributed"]
        self.assertEqual((u["rows"], u["same_attempt_rows"]), (8, 8))

    def test_overlap_needs_the_same_scope_and_a_retained_attempt(self):
        rows = flight(10)
        damaged = dict(rows[6], sim_s=10.)
        others = [dict(rows[6], input_source=""), dict(rows[7], input_source="", session_ns=PRIVATE+1),
                  dict(rows[8], input_source="", build=355), dict(rows[9], input_source="", skyarc_v2="1.0")]
        r = analyze(raw(rows+[damaged]), raw(others), raw([dict(rows[5], input_source="")], FLIGHT))
        self.assertEqual((r["audit"]["conflicts"], r["audit"]["intervals"]), (1, 8))
        self.assertEqual(r["audit"]["unattributed"]["same_attempt_rows"], 0)
        self.assertEqual(len(r["audit"]["sessions"]), 1)

    def test_invalid_row_cannot_fill_a_gap_or_quarantine_a_good_attempt(self):
        rows = flight(14)
        invalid = dict(rows[6], input_source="", sim_s=9.)
        r = analyze(raw(rows+[invalid]))
        self.check_clean(analyze(raw(rows)), r)
        self.assertEqual(r["audit"]["unattributed"]["same_attempt_rows"], 1)
        r = analyze(raw(rows[:6]+[invalid]+rows[7:]))
        self.assertEqual((r["audit"]["missing_attempts"], r["audit"]["intervals"]), (1, 12))
        self.assertEqual(r["audit"]["unattributed"]["same_attempt_rows"], 0)

    def test_no_source_no_recording_but_preserve_raw_counts(self):
        rows = [dict(x, input_source="", gpu_errors=4) for x in flight(4)]
        rows[1].update(submission=0, event="no_drawable")
        r = analyze(raw(rows))
        a = r["audit"]
        self.assertEqual((r["status"], a["sessions"], a["submitted"]), ("insufficient", [], 0))
        self.assertEqual(a["files"][0]["unattributed_rows"], 5)
        self.assertEqual(a["unattributed"]["non_submission"], {"no_drawable": 1})
        self.assertNotIn("gpu_fault_sessions", a)
        self.assertIn("来源不明", diagnose.markdown(r, 0))

    def test_layout_only_detached_copy_has_no_witness_but_ring_has_a_contract(self):
        rows = flight(15, 4)
        layout = dict(rows[6], event="layout_drawable", submission=0, input_source=0, marker=0, live=0,
                      aircraft=0, clock=0, camera_fix=0, received=0, completed=0)
        for x in rows[7:]:
            x["submission"] -= 1
        good, other = raw(rows[:6]+rows[7:]), raw([layout])
        r = analyze(good, other)
        self.check_clean(analyze(good), r)
        self.assertEqual(r["audit"]["unattributed"]["default_layout"], 1)
        self.assertEqual(r["audit"]["unattributed"]["non_submission"], {"layout_drawable": 1})
        self.assertEqual(r["audit"]["missing_attempts"], 1)
        ring = read_file("snapshot/rate-v2/frames-v2-0.csv", other)
        self.assertEqual(session(ring)["non_submission"], {"layout_drawable": 1})
        self.assertNotIn("unattributed", ring["audit"])

    def test_default_layout_alone_cannot_link_a_mixed_file_to_a_writer(self):
        rows = flight(12)
        layout = dict(rows[5], event="layout_drawable", submission=0, marker=0, live=0,
                      aircraft=0, clock=0, camera_fix=0, received=0, completed=0)
        mixed = [layout, rows[6], dict(rows[7], input_source=4)]
        with self.assertRaises(InputIssue):
            analyze(raw(rows[:5]+[layout]), raw(mixed))

    def test_bad_origins_remain_errors_even_when_a_record_has_no_source(self):
        rows = flight(12, 5, 2)
        rows[3]["input_source"] = ""
        with self.assertRaises(InputIssue):
            analyze(raw(rows))
        for name in ("snapshot/SkyReflight/x/cadence.csv", "snapshot/rate-v2/frames-v2-0.csv"):
            with self.assertRaises(InputIssue):
                read_file(name, raw([rows[3]]))

    def test_future_byte_is_distinct_and_cannot_become_manual(self):
        submitted = analyze(raw(flight(10)), raw(flight(10, 255)))
        self.assertEqual([x["input_source"] for x in submitted["runs"]], [0, 255])
        self.assertEqual(submitted["runs"][-1]["input_label"], "未知")
        self.assertNotIn("unattributed", submitted["audit"])


class Legacy(unittest.TestCase):
    @staticmethod
    def custom(labels):
        fields = [k for k in CORE if k not in ("session_ns", "history", "received", "completed", "clock", "camera_fix")]
        fields[0] = "skyarc_v1"
        rows = flight(len(labels)-1)
        for x, label in zip(rows, labels):
            x.update(skyarc_v1=x["skyarc_v2"], input_source=label)
        return analyze(csv_bytes(rows, fields))

    def test_appended_labels_are_only_boundaries(self):
        for label in (3, 5, "private_hint", ""):
            r = self.custom([0]*8+[label]*8)
            self.assertEqual((r["status"], r["audit"]["intervals"]), ("partial", 14))
            self.assertEqual(r["audit"]["boundaries"], {"legacy_source_change": 1})
            self.assertTrue(r["audit"]["legacy_source_column"])
            self.assertNotIn("reflight", session(r))
            self.assertTrue(all(x["input_source"] is None and x["input_label"] == "未知" for x in r["runs"]))
            self.assertNotIn("private_hint", diagnose.json_text(r))
            self.assertIn("非原生来源列", diagnose.markdown(r, 0))

    def test_uniform_fake_reflight_and_unmodified_v1(self):
        custom = self.custom([5]*16)
        original = analyze(csv_bytes(flight(15), legacy=True))
        self.assertNotIn("reflight", session(custom))
        self.assertEqual(custom["runs"][0]["intervals"], original["runs"][0]["intervals"])
        self.assertEqual((custom["status"], original["status"]), ("partial", "ok"))
        self.assertNotIn("legacy_source_column", original["audit"])


class OrderSummary(unittest.TestCase):
    def test_late_commit_is_explained_even_with_no_examples(self):
        rows = flight(15)
        t = rows[7]["present_s"]
        rows[7].update(acquire_s="", acquired_s="", commit_s=t+.005, gpu_start_s=t+.006,
                       gpu_end_s=t+.009, complete_cb_s=t+.010)
        r = assess(rows)
        e, = events(r, "gpu_unknown")
        self.assertAlmostEqual(e["commit_minus_present_ms"], 5., places=5)
        self.assertIn("提交时标晚于呈现时标 1 次", diagnose.text_report(r, 0))
        self.assertIn("5.00000 ms", diagnose.detail(e))
        self.assertEqual((r["status"], r["runs"][0]["g_n"], r["audit"]["intervals"]), ("partial", 13, 15))

    def test_actual_failure_is_distinct_from_timestamp_order(self):
        rows = flight(15)
        t = rows[7]["present_s"]
        rows[7].update(status=5, gpu_start_s=t-.002, gpu_end_s=t+.005, complete_cb_s=t+.006)
        for x in rows[7:]:
            x["gpu_errors"] = 1
        r = assess(rows)
        text = diagnose.markdown(r, 0)
        self.assertIn("明确失败的提交 1 次", text)
        self.assertIn("时标顺序无法说明故障原因", text)
        self.assertNotIn("不能据此认定故障", text)
        self.assertEqual(r["audit"]["gpu_fault_sessions"], 1)
        self.assertIsNone(events(r, "gpu_unknown")[0]["reported_gpu_ms"])

    def test_callback_extremes_are_located_but_do_not_disqualify_gpu(self):
        rows = flight(15)
        rows[7]["complete_cb_s"] = rows[7]["present_s"]+5.
        rows[9]["present_cb_s"] = rows[9]["present_s"]-.0005
        rows[11]["complete_cb_s"] = rows[11]["present_s"]+.001
        r = assess(rows)
        self.assertEqual((r["status"], r["runs"][0]["g_n"], r["audit"]["gpu_unavailable"]), ("ok", 15, 0))
        self.assertEqual(len(events(r, "callback_order")), 3)
        for text in (diagnose.text_report(r, 0), diagnose.markdown(r, 0)):
            self.assertIn("完成回调最多晚到 5000.00000 ms（S001，尝试 8）", text)
            self.assertIn("呈现回调最多提前 0.50000 ms（S001，尝试 10）", text)
