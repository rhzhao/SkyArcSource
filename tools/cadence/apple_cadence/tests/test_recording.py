"""Stable directory snapshots, lifecycle boundaries and target admission guards."""
import contextlib
import io
import json
from pathlib import Path
import stat
import unittest
from unittest.mock import patch

from cases import FIELDS, analyze, csv_bytes, make, source
import diagnose


def rate(rows):
    return csv_bytes(rows, fields=[*FIELDS, "use_rate"])


class Snapshot(unittest.TestCase):
    def setUp(self):
        self.root = "private_snapshot/SkyFramePacing"
        self.rate = self.root + "/rate-v2"
        self.old = self.root + "/frames-v2-0.csv"
        self.current = self.rate + "/frames-v2-0.csv"
        rows = make([16.667]*20)
        for i,r in enumerate(rows):
            r["use_rate"] = int(i > 0)
        self.files = {self.old: csv_bytes(rows), self.current: rate(rows)}
        self.modes = {self.root: stat.S_IFDIR, self.rate: stat.S_IFDIR}

    def cmd(self, *args):
        paths = {p: stat.S_IFREG for p in self.files}
        paths.update(self.modes)
        out, err = io.StringIO(), io.StringIO()
        with source(self.files), patch("intake.path_mode", side_effect=lambda p: paths.get(str(p), 0)), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = diagnose.main([*args, "--json"])
        self.assertNotIn("private_snapshot", out.getvalue() + err.getvalue())
        return code, json.loads(out.getvalue()) if out.getvalue() else None, err.getvalue()

    def test_parent_chooses_rate_v2_only_and_discloses_omission(self):
        self.files[self.root + "/unrelated.csv"] = b"invalid"
        self.files[self.rate + "/frames-v2-8.csv"] = b"invalid"
        code, report, err = self.cmd(self.root)
        self.assertEqual(code, 0)
        self.assertIn("rate-v2", err)
        a = report["audit"]
        self.assertEqual(a["rings"], dict(directories=1, rate_v2_files=1, omitted_top_slots=1))
        self.assertEqual((a["use_rate_1_n"],a["use_rate_0_n"],a["use_rate_unknown_n"]),(20,1,0))
        self.assertIn("rate-v2", diagnose.markdown(report, 0))
        self.assertEqual(self.cmd(self.rate)[1]["runs"], report["runs"])
        self.assertEqual(self.cmd(self.old)[1]["audit"]["use_rate_unknown_n"], 21)

    def test_explicit_old_and_new_groups_do_not_conflict_even_with_equal_session_numbers(self):
        code, r, _ = self.cmd(self.old, self.current)
        self.assertEqual((code, r["audit"]["conflicts"], len(r["runs"])), (0,0,2))
        self.assertEqual(r["audit"]["intervals"], 40)
        self.assertEqual([s["rate_ring"] for s in r["audit"]["sessions"]], [False, True])

    def test_direct_slots_on_mac_or_an_older_snapshot(self):
        self.modes.pop(self.rate)
        code, report, err = self.cmd(self.root)
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(report["audit"]["use_rate_unknown_n"], 21)

    def test_never_fall_back_on_missing_new_slot_invalid_header_or_redirect(self):
        for path, mode in ((self.rate, stat.S_IFLNK), (self.root, stat.S_IFLNK),
                           (self.current, stat.S_IFIFO), (self.current, stat.S_IFLNK)):
            with patch.dict(self.modes, {path: mode}):
                self.assertEqual(self.cmd(self.root)[0], 2)
        self.files[self.current] = b"bad"
        self.assertEqual(self.cmd(self.root)[0], 2)
        self.files.pop(self.current)
        self.assertEqual(self.cmd(self.root)[0], 2)

    def test_expansion_honors_file_limits(self):
        self.files[self.rate + "/frames-v2-7.csv"] = self.files[self.current]
        self.assertEqual(self.cmd(self.root, "--max-files", "1")[0], 2)
        self.assertEqual(self.cmd(self.root)[1]["audit"]["duplicates"], 21)


class Clock(unittest.TestCase):
    def test_guard_fields_are_observations_only(self):
        rows = make([20.]*11)
        for r in rows:
            r.update(clock=4, use_rate=1, raw_ms=83.333, step_ms=83.333, wall_ms=100.5)
        rows[0]["use_rate"] = 0
        rows[1]["wall_ms"] = 100.
        rows[2].update(raw_ms=100., step_ms=100.)
        rows[3]["wall_ms"] = 99.999999
        rows[4]["wall_ms"] = 150.
        rows[5]["raw_ms"] = ""
        rows[6].update(raw_ms=100.001, step_ms=100.001)
        rows[7].update(raw_ms=0., step_ms=0.)
        rows[8]["step_ms"] = 82.
        rows[9].update(callback_s=0, target_s=0)
        rows[10]["clock"] = 0
        rows[11]["use_rate"] = ""
        result = analyze(rate(rows))
        self.assertEqual(result["audit"]["use_rate_guard_compatible_n"], 2)
        self.assertEqual(sum(r["use_rate_guard_compatible_n"] for r in result["runs"]), 2)
        self.assertEqual(sum(r["use_rate_guard_compatible_n"] for r in result["windows"]
                             if r["window"]=="first60"), 2)
        self.assertIn("旁路", diagnose.text_report(result, 0))
        self.assertEqual(analyze(rows)["audit"]["use_rate_guard_compatible_n"], 0)

    def test_retry_cannot_bridge_region_history_or_input_change(self):
        for edit in (dict(marker=130), dict(history=1), dict(reset=1), dict(input_source=4)):
            rows = make([16.667]*24)
            rows[12].update(event="no_drawable", submission=0, **edit)
            for row in rows[13:]:
                row["submission"] -= 1
            r = analyze(rows)
            self.assertEqual((r["audit"]["bridges"], r["audit"]["intervals"]), (0,22))
            self.assertEqual(len(r["runs"]), 2)

    def test_tour_source_remains_separate_from_manual_input(self):
        rows = make([16.667]*20)
        for row in rows[11:]:
            row["input_source"] = 4
        r = analyze(rows)
        self.assertEqual([run["input_source"] for run in r["runs"]], [0,4])
        self.assertIn("Tour258", r["runs"][1]["input_label"])
        self.assertEqual(r["audit"]["intervals"], 19)

    def test_tour_lead_early_may_only_bridge_the_first_link_pair_on_source_four(self):
        for src, k, timer, bridges, status in ((4, 1, True, 0, "ok"), (4, 1, False, 1, "ok"),
                                               (3, 1, False, 0, "partial"), (4, 8, False, 0, "partial")):
            rows = make([3., 13.667] + [16.667]*18)
            for i, r in enumerate(rows):
                r.update(route=10 if src == 4 else 0, input_source=src)
                if i > k:
                    r["submission"] -= 1
            if timer:
                rows[0].update(callback_s=0., target_s=0.)
            rows[k].update(event="tour_lead_early", submission=0, live=0)
            report = analyze(rows)
            self.assertEqual(report["audit"]["non_submission"], {"tour_lead_early":1})
            self.assertEqual((report["audit"]["bridges"], report["status"]), (bridges,status))
            self.assertEqual(report["audit"]["experiment_issues"]["tour_origin"], int(status == "partial"))
