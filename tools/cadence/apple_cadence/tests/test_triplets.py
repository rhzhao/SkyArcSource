"""Analytical traces only. Exercise the same launch and CSV reader as diagnose."""
import json
from pathlib import Path
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import diagnose
import triplets
from cases import PRIVATE, csv_bytes
from flight_policy import Evidence
from test_experiments import retry
from test_flight_policy import fixture


class PeakSpacing(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / "private-trace"
        (self.root / "data").mkdir(parents=True)
        self.file = self.root / "data/cadence.csv"

    def write(self, meta, log, rows):
        (self.root / "run.json").write_text(json.dumps(meta))
        (self.root / "console.log").write_text("\n".join(log))
        self.file.write_bytes(csv_bytes(rows, Evidence.header))

    def test_same_short_spacing_with_and_without_four_signature(self):
        for pattern, count in [((16.668, 20.835, 29.169), 8), ((20.835, 16.668, 29.169), 0)]:
            meta, log, rows = fixture(self.root.name)
            offset = 0.
            for i, r in enumerate(rows):
                if 2 <= i < 26:
                    offset += (pattern[(i-2) % 3] - 16.667) / 1000
                r["present_s"] += offset
                r["present_cb_s"] += offset
            self.write(meta, log, rows)
            audit = diagnose.analyze([self.file], arc07=True, flight_run=self.root)["audit"]
            self.assertEqual((audit["four_n"], audit["bands_n"], audit["repeat_n"]), (count, 0, 0))
            result = triplets.screen(self.root)
            b, fine, tail = result["legs"][1]["blocks"]
            self.assertEqual(b["four_right"], list(range(5, 27, 3)) if count else [])
            self.assertEqual(b["matched_four_right"], b["four_right"])
            self.assertEqual((b["four_windows_n"], b["matched_four_windows_n"]), (25, 25))
            self.assertEqual((fine["four_windows_n"], fine["matched_four_windows_n"]), (27, 25))
            self.assertEqual((tail["four_windows_n"], tail["matched_four_windows_n"]), (3, 0))
            self.assertEqual((b["longest_gap3_n"], b["gap3_n"], b["longest_peak_span"]), (7, 7, [5, 26]))
            self.assertEqual(b["gap_ms"], [66.672] * 7)
            self.assertEqual([k["preferred_hz"] for k in (b, fine, tail)], [60, 120, 60])
            self.assertEqual([k["fine_right_n"] for k in (b, fine, tail)], [0, 29, 2])
            self.assertAlmostEqual(b["dp_rms_ms"], b["d2_delivery_rms_ms"], places=5)
            self.assertNotIn(str(PRIVATE), json.dumps(result))
            self.assertNotIn(self.root.name, json.dumps(result))

    def test_all_five_callback_tickets_including_left_anchor_must_match(self):
        for j in range(5):
            meta, log, rows = fixture(self.root.name, build="373")
            offset = 0.
            for i, r in enumerate(rows):
                if 5 <= i < 9:
                    offset += ((16.668, 20.835, 29.169, 16.668)[i-5] - 16.667) / 1000
                r["present_s"] += offset
                r["present_cb_s"] += offset
            rows[4+j]["flight_tick_ms"] = 12.501
            self.write(meta, log, rows)
            b = triplets.screen(self.root)["legs"][1]["blocks"][0]
            self.assertEqual(b["four_right"], [8])
            self.assertEqual(b["matched_four_right"], [])
            self.assertEqual(b["matched_four_windows_n"], 25 - min(j+4, 5))

    def test_crossing_a_request_cannot_count_in_either_domain(self):
        meta, log, rows = fixture(self.root.name)
        offset = 0.
        for i, r in enumerate(rows):
            if 29 <= i < 33:
                offset += ((16.668, 20.835, 29.169, 16.668)[i-29] - 16.667) / 1000
            r["present_s"] += offset
            r["present_cb_s"] += offset
        self.write(meta, log, rows)
        audit = diagnose.analyze([self.file], arc07=True, flight_run=self.root)["audit"]
        self.assertEqual(audit["four_n"], 1)
        blocks = triplets.screen(self.root)["legs"][1]["blocks"]
        self.assertTrue(blocks)
        self.assertTrue(all(not b["four_right"] for b in blocks))

    def test_commit_wait_comparison_uses_actual_submission_plus_two(self):
        meta, log, rows = fixture(self.root.name)
        offset = 0.
        for i, r in enumerate(rows):
            if 5 <= i < 9:
                offset += ((16.668, 20.835, 29.169, 16.668)[i-5] - 16.667) / 1000
            r["present_s"] += offset
            r["present_cb_s"] += offset
        # The peak ends at submission 8. Delay the acquisition and commit of 10.
        for k in ("acquired_s", "commit_s", "cpu_end_s"):
            rows[9][k] += .011
        self.write(meta, log, rows)
        blocks = triplets.screen(self.root)["legs"][1]["blocks"]
        q = blocks[0]["queue_timing"]
        g = q["groups"]["four"]
        self.assertEqual((g["n"], g["commit_ge25"], g["commit_plus2_ge25"]), (1, 0, 1))
        self.assertAlmostEqual(g["medians"]["wait_plus2_ms"], 15.)
        self.assertAlmostEqual(g["medians"]["commit_step_plus2_ms"], 27.667, places=5)
        self.assertAlmostEqual(g["medians"]["return_from_display_plus2_ms"],
                               (rows[9]["acquired_s"]-rows[7]["present_s"])*1000)
        for b in blocks:
            q = b["queue_timing"]
            self.assertEqual(q["no_followup"], 2)
            valid = sum(v["n"] for k, v in q["groups"].items() if k != "four")
            self.assertEqual(valid + sum(q["rejected"].values()) + 2, b["intervals"])

    def test_missing_acquired_clock_does_not_fall_back_to_reported_wait(self):
        meta, log, rows = fixture(self.root.name)
        rows[8]["acquired_s"] = 0
        rows[8]["wait_ms"] = 31.
        self.write(meta, log, rows)
        q = triplets.screen(self.root)["legs"][1]["blocks"][0]["queue_timing"]
        self.assertEqual(q["rejected"]["clock"], 3)
        self.assertEqual(q["groups"]["lt19"]["wait_plus2_ge25"], 0)

    def test_lag_thresholds_signed_offset_and_no_incomplete_tail(self):
        rows = [SimpleNamespace(reset=0, history=0, commit_s=t, acquired_s=t-.001, present_s=t+.04)
                for t in (1., 1.025, 1.041, 1.066, 1.083, 1.099)]
        block = [dict(index=i, right=i+1, p_ms=p, g_ms=17., delivery_ms=4., _timed_wait=25.)
                 for i, p in enumerate([27.-1e-10, 19., 18.99, 29.17, 16.668], 1)]
        leg = SimpleNamespace(rows=rows)
        q = triplets.queue_timing(leg, block, {2, 5})
        g = q["groups"]
        self.assertEqual([g[k]["n"] for k in ("lt19", "19to27", "ge27", "four")], [1]*4)
        self.assertEqual(g["four"]["commit_plus2_ge25"], 1)
        self.assertEqual(g["four"]["near_return"], 1)
        self.assertAlmostEqual(g["lt19"]["medians"]["return_from_display_plus2_ms"], -8.)
        self.assertEqual(triplets.queue_timing(leg, block[:1], set())["no_followup"], 1)
        rows[2].commit_s = rows[1].commit_s
        self.assertEqual(triplets.queue_timing(leg, block, set())["rejected"]["clock"], 2)
        rows[2].history = 1
        self.assertEqual(triplets.queue_timing(leg, block, set())["rejected"]["history"], 3)

    def test_power_history_zero_retry_stationary_and_control_are_hard_cuts(self):
        meta, log, rows = fixture(self.root.name, build="373")
        rows[7]["present_s"] = 0
        retry(rows, 13).update(event="slot_before_step", period=0, aircraft=0, received=0, completed=0)
        rows[18]["history"] = 1
        rows[26]["thermal"] = 2
        rows[44]["use_rate"] = 0
        rows[54]["sim_s"] = rows[53]["sim_s"]
        self.write(meta, log, rows)
        result = triplets.screen(self.root)
        legs = result["legs"]
        self.assertEqual((result["zero"], result["non_submission"]["slot_before_step"]), (1, 1))
        self.assertEqual([r["thermal"] for r in legs], [0, 0, 0, 2, 0])
        self.assertEqual([(b["left"], b["right"]) for r in legs for b in r["blocks"]],
                         [(2, 7), (9, 13), (14, 17), (18, 25), (27, 29), (30, 43),
                          (45, 53), (54, 60), (61, 67)])

    def test_reflight_keeps_marker_and_inactive_night(self):
        self.write(*fixture(self.root.name, mode="refcap"))
        parts = [r for r in triplets.screen(self.root)["legs"] if r["blocks"]]
        self.assertEqual(len(parts), 11)
        self.assertEqual([(r["marker"], r["period"], r["blocks"][0]["mode"]) for r in parts[-4:]],
                         [(17, 3, 0), (19, 3, 0), (22, 1, 5), (24, 1, 5)])

    def test_no_unverified_path(self):
        meta, log, rows = fixture(self.root.name)
        for key in ("received", "gpu_end_s"):
            broken = list(rows)
            broken[7] = dict(rows[7], **{key: 0})
            self.write(meta, log, broken)
            self.assertRaises(diagnose.InputIssue, triplets.screen, self.root)
        self.write(meta, log[:1], rows)
        self.assertRaises(diagnose.InputIssue, triplets.screen, self.root)
        self.write(meta, log, rows)
        with patch.object(triplets, "stamps", side_effect=[1, 2]):
            self.assertRaises(diagnose.InputIssue, triplets.screen, self.root)

    def test_signed_cross_term_and_short_samples(self):
        pair = [dict(p_ms=20., g_ms=18., s_ms=24.), dict(p_ms=23., g_ms=25., s_ms=23.)]
        v = triplets.variation(pair)
        self.assertEqual([v[k] for k in ("dp_rms_ms", "dg_rms_ms", "d2_delivery_rms_ms", "cross_ms2")],
                         [3., 7., 4., -56.])
        self.assertAlmostEqual(v["relative_step_rms"] ** 2, .02)
        self.assertIsNone(triplets.variation(pair[:1])["dp_rms_ms"])
        self.assertIsNone(triplets.spacing(pair)["longest_peak_span"])

    def test_no_peak_at_ends_no_stitching_across_other_distances(self):
        block = [dict(right=i, display_s=i/50, p_ms=27.5 if i in (2, 5, 8, 10, 13, 16, 19) else 20.)
                 for i in range(20)]
        block[0]["p_ms"] = 32.
        block[16]["p_ms"] = 27.4999
        result = triplets.spacing(block)
        self.assertEqual(result["gap_intervals"], [3, 3, 2, 3])
        self.assertEqual((result["gap3_n"], result["longest_gap3_n"], result["longest_peak_span"]),
                         (3, 2, [2, 8]))

    def test_repeated_gpu_end_splits_even_if_presentations_are_direct(self):
        meta, log, rows = fixture(self.root.name)
        rows[12]["gpu_end_s"] = rows[11]["gpu_end_s"]
        self.write(meta, log, rows)
        leg = triplets.screen(self.root)["legs"][1]
        self.assertEqual(leg["rejected_intervals"]["gpu_gap"], 1)
        self.assertEqual([(b["left"], b["right"]) for b in leg["blocks"][:2]], [(2, 12), (13, 30)])
