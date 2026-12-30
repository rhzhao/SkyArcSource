import json
import unittest

import diagnose
from intake import InputIssue
from cases import BASE, FIELDS, PRIVATE, analyze, command, csv_bytes, make


class Intake(unittest.TestCase):
    def setUp(self):
        self.a = make([20.]*10)

    def test_orders_slots_including_interleaved_sessions_without_float_rounding(self):
        b = make([30.]*6, session=PRIVATE+1)
        result = analyze(self.a[6:] + b[4:], b[:4] + self.a[:6])
        self.assertEqual([r["intervals"] for r in result["runs"]], [10, 6])
        self.assertEqual(len(result["audit"]["sessions"]), 2)
        self.assertEqual(result["audit"]["missing_attempts"], 0)
        self.assertGreater(result["audit"]["reversed_input"], 0)

    def test_build_and_version_partition(self):
        b = make([30.]*6, build=341)
        c = [dict(r, skyarc_v2="0.11.1") for r in b]
        result = analyze(b, self.a, c)
        self.assertEqual(result["audit"]["intervals"], 22)
        self.assertEqual(len(result["runs"]), 3)

    def test_reversed_rows_and_exact_overlap(self):
        result = analyze(self.a[::-1], self.a[3:8])
        self.assertEqual(result["audit"]["duplicates"], 5)
        self.assertEqual(result["audit"]["intervals"], 10)
        self.assertEqual(result["audit"]["conflicts"], 0)

    def test_conflict_cannot_be_reintroduced_by_third_copy(self):
        result = analyze(self.a, [dict(self.a[5], sim_s=7.)], self.a[5:6])
        self.assertEqual(result["audit"]["conflicts"], 1)
        self.assertEqual([r["intervals"] for r in result["runs"]], [4, 4])
        self.assertEqual(result["status"], "partial")

    def test_reused_submission_is_ambiguous(self):
        self.a[5]["submission"] = self.a[4]["submission"]
        report = analyze(self.a)
        self.assertEqual(report["audit"]["reused_submissions"], 2)
        self.assertEqual(report["audit"]["intervals"], 7)

    def test_gpu_error_counter_cuts_the_timeline(self):
        for r in self.a[4:]:
            r["gpu_errors"] = 1
        report = analyze(self.a)
        self.assertEqual([r["intervals"] for r in report["runs"]], [3, 6])

    def test_prefix_and_lost_page_are_not_a_hitch(self):
        rows = make([20.]*144)
        for r in rows[96:]:
            r["dropped"] = 48
        result = analyze(rows[96:], rows[5:48])
        self.assertEqual(result["audit"]["missing_attempts"], 48)
        self.assertEqual(result["audit"]["prefix_unknown"], 1)
        self.assertEqual(result["audit"]["dropped_sessions"], 1)
        self.assertEqual([r["intervals"] for r in result["runs"]], [42, 48])
        self.assertFalse(result["events"])

    def test_dropped_counter_change_despite_continuous_attempts(self):
        for r in self.a[6:]:
            r["dropped"] = 3
        result = analyze(self.a)
        self.assertEqual(result["audit"]["boundaries"]["dropped"], 1)
        self.assertEqual(result["audit"]["intervals"], 9)

    def test_torn_tail_extra_fields_and_repeated_header(self):
        raw = csv_bytes(self.a[:6]) + csv_bytes(self.a[6:], tail=b"0.10.92,340,")
        result = analyze(raw)
        self.assertEqual(result["audit"]["intervals"], 10)
        self.assertEqual(result["audit"]["unterminated_tails"], 1)
        self.assertEqual(result["audit"]["files"][0]["repeated_header"], 1)
        self.assertEqual(result["status"], "partial")

    def test_bad_middle_row_breaks_continuity(self):
        rows = csv_bytes(self.a).splitlines(keepends=True)
        rows[6] = b"0.10.92,broken\xff\n"
        result = analyze(b"".join(rows))
        self.assertEqual(result["audit"]["invalid_rows"], 1)
        self.assertEqual(result["audit"]["intervals"], 8)
        self.assertEqual(len(result["runs"]), 2)

    def test_legacy_is_single_file_only(self):
        a = csv_bytes(self.a, legacy=True)
        self.assertEqual(analyze(a)["runs"][0]["intervals"], 10)
        with self.assertRaises(InputIssue):
            analyze(a, a)

    def test_unknown_columns_accepted_but_duplicate_columns_rejected(self):
        self.assertEqual(analyze(csv_bytes(self.a, FIELDS + ["extra"]))["audit"]["intervals"], 10)
        with self.assertRaises(InputIssue):
            analyze(csv_bytes(self.a, FIELDS + ["submission"]))

    def test_incomplete_session_id_is_unsafe(self):
        self.a[5]["session_ns"] = ""
        r = analyze(self.a)
        self.assertEqual(r["audit"]["invalid_rows"], 1)
        self.assertEqual(r["audit"]["intervals"], 8)

    def test_untrusted_configuration_and_nonlive_excluded(self):
        self.a[3]["live"] = 0
        self.a[7]["quality"] = ""
        result = analyze(self.a)
        self.assertEqual(result["audit"]["excluded"], {"not_live": 1, "unknown_config": 1})
        self.assertEqual(result["audit"]["intervals"], 6)

    def test_nondefault_settings_preserved_and_filter_can_select(self):
        for k, v in (("aircraft", 0), ("aircraft", 49), ("quality", 2), ("rt", 0),
                     ("t2", 0), ("view", 4)):
            rows = [dict(r, **{k: v}) for r in self.a]
            self.assertEqual(analyze(rows)["runs"][0][k], v)
            self.assertEqual(analyze(rows, arc07=True)["status"], "insufficient")

    def test_all_boundaries_are_strict(self):
        for k, v in (("segment", 2), ("thermal", 2), ("low_power", 1), ("input_source", 3), ("rt", 0),
                     ("view", 7), ("period", 2), ("weather", 1), ("clock", 4), ("camera_fix", 2),
                     ("out_w", 1920), ("route", 1), ("quality", 0), ("aircraft", 0)):
            rows = self.a[:6] + [dict(r, **{k: v}) for r in self.a[6:]]
            result = analyze(rows)
            self.assertEqual([r["intervals"] for r in result["runs"]], [5, 4], k)

    def test_first_submission_and_history_and_reset(self):
        for k in ("history", "reset"):
            rows = self.a[:]
            rows[5] = dict(rows[5], **{k: 1})
            self.assertEqual(analyze(rows)["audit"]["intervals"], 9)

    def test_monotone_clocks_and_submission_sequence(self):
        for k in ("elapsed_ms", "begin_s", "target_s", "callback_s", "present_s", "sim_s", "tick"):
            rows = self.a[:]
            rows[4] = dict(rows[4], **{k: rows[1][k]})
            self.assertLess(analyze(rows)["audit"]["intervals"], 10, k)
        for r in self.a[4:]:
            r["submission"] += 1
        self.assertEqual(analyze(self.a)["audit"]["intervals"], 9)

    def test_timer_origin_distinct(self):
        for r in self.a[:5]:
            r.update(target_s=0., callback_s=0.)
        first, second = analyze(self.a)["runs"]
        self.assertEqual((first["target_n"], first["timing"]), (0, "timer"))
        self.assertEqual(second["timing"], "link")
        self.assertEqual(first["intervals"] + second["intervals"], 9)

    def test_terminal_and_layout_never_bridge(self):
        for activity in ("live_end", "trial_drain", "idle", "revoked", "layout_drawable", "private_identity"):
            rows = self.a[:4] + [dict(self.a[4], submission=0, event=activity, live=0, aircraft=0,
                                      t2=0, begin_s=self.a[4]["begin_s"])] + [
                                      dict(r, submission=r["submission"]-1) for r in self.a[5:]]
            report = analyze(rows)
            self.assertEqual(report["audit"]["submitted"], 10)
            self.assertEqual(report["audit"]["intervals"], 8)
            self.assertNotIn("private_identity", diagnose.json_text(report))

    def test_retry_direct_interval_exclusion(self):
        self.a[4].update(submission=0, event="slot_before_step")
        for r in self.a[5:]:
            r["submission"] -= 1
        report = analyze(self.a)
        r = report["runs"][0]
        self.assertEqual((r["intervals"], r["direct_n"], r["bridges"]), (9, 8, 1))
        bridge = next(e for e in report["events"] if e["kind"] == "bridge")
        self.assertAlmostEqual(bridge["p_ms"], 40., places=5)
        self.assertEqual(bridge["retries"], 1)

    def test_missing_and_zero_receipts_are_distinct(self):
        for i in (0, 3, 4, 10):
            self.a[i]["present_s"] = 0.
        self.a[7].update(received=0, present_s=0.)
        report = analyze(self.a)
        r = report["audit"]
        self.assertEqual((r["zero"], r["missing"], r["shown"], r["bridges"]), (4, 1, 6, 1))
        self.assertEqual(r["intervals"], 4)
        self.assertEqual(len(report["runs"]), 3)
        self.assertAlmostEqual(report["runs"][0]["longest_ms"], 60., places=5)

    def test_gpu_missing_does_not_remove_display(self):
        for r in self.a:
            r.update(status=0, completed=0)
        report = analyze(self.a)
        r = report["runs"][0]
        self.assertEqual((r["gpu_n"], r["intervals"]), (0, 10))
        self.assertIsNone(r["gpu_p50_ms"])
        self.assertIn("GPU", r["limits"])

    def test_cold_receipt_unknown(self):
        r = self.a[0]
        r.update(work_ms=300., present_s=0., received=0)
        report = analyze([r])
        self.assertEqual(report["status"], "insufficient")
        self.assertIsNone(report["runs"][0]["first_display_ms"])
        self.assertEqual(report["runs"][0]["first_cpu_ms"], 300.)
        self.assertEqual(report["windows"][0]["submitted"], 1)
        self.assertEqual(report["windows"][0]["max_cpu_ms"], 300.)

    def test_cli_privacy_stdout_and_determinism(self):
        data = csv_bytes(self.a)
        code, out, err = command(data, "--json")
        self.assertEqual((code, err), (0, ""))
        obj = json.loads(out)
        self.assertEqual(obj["backend"], "apple_native")
        for secret in ("private_identity", "private_user", "session_ns", str(PRIVATE), str(BASE)):
            self.assertNotIn(secret, out + diagnose.markdown(obj, 3) + diagnose.text_report(obj, 3))
        self.assertEqual(out, command(data, "--json")[1])

    def test_cli_unknown_input_and_insufficient(self):
        code, out, err = command(b"wgpu_v1,frame\n0,1\n", "--json")
        self.assertEqual((code, out), (2, ""))
        self.assertNotIn("private_user", err)
        self.assertIn("wgpu", err)
        self.assertEqual(command(csv_bytes(self.a[:1]))[0], 1)
        self.assertEqual(command(csv_bytes([]))[0], 1)
        self.assertEqual(command(csv_bytes(self.a), "--top", "-1")[0], 2)

    def test_non_submission_events_keep_relative_time_without_fabricated_submission(self):
        end = dict(self.a[-1], submission=0, event="live_end", live=0, aircraft=0)
        report = analyze(self.a[:-1] + [end])
        self.assertEqual(len(report["events"]), 1)
        event = report["events"][0]
        self.assertEqual((event["kind"], event["attempt_event"], event["attempt"]), ("attempt", "live_end", 11))
        self.assertAlmostEqual(event["session_s"], .20, places=5)
        self.assertAlmostEqual(event["t_s"], .20, places=5)
        self.assertIsNone(event["sim_s"])
        self.assertIsNone(event["right"])
        self.assertEqual(list(diagnose.highlights(report, 10)), [])
        cold = analyze([end])["events"][0]
        self.assertIsNone(cold["run"])
        self.assertIsNone(cold["t_s"])

    def test_reject_snapshot_mutating_during_read(self):
        from unittest.mock import patch
        with patch("intake.signature", side_effect=[(1, 1), (1, 2)]):
            rc, out, err = command(csv_bytes(self.a), "--json")
        self.assertEqual((rc, out), (2, ""))
        self.assertIn("稳定快照", err)
        self.assertNotIn("private_user", err)

    def test_retry_does_not_bridge_transient_clock_or_power_discontinuity(self):
        for change in ({"thermal": 2}, {"low_power": 1},
                       {"target_s": 0, "callback_s": 0}, {"target_s": self.a[1]["target_s"]}):
            rows = self.a[:]
            rows[4] = dict(rows[4], submission=0, event="slot_before_step", **change)
            for n in range(5, len(rows)):
                rows[n] = dict(rows[n], submission=rows[n]["submission"]-1)
            report = analyze(rows)
            self.assertEqual(len(report["runs"]), 2)
            self.assertEqual(report["audit"]["bridges"], 0)
            self.assertEqual(report["audit"]["intervals"], 8)

    def test_impossible_receipt_stamp_isolated(self):
        self.a[5]["present_cb_s"] = self.a[3]["begin_s"]
        report = analyze(self.a)
        self.assertEqual((report["audit"]["missing"], report["audit"]["intervals"]), (1, 8))
        self.assertEqual(report["audit"]["bridges"], 0)

    def test_time_window_boundaries_are_left_closed(self):
        rows = make([20.]*80)
        for i, r in enumerate(rows):
            r["begin_s"] = 1. + i*.020
        windows = analyze(rows)["windows"]
        self.assertEqual([(w["first"], w["last"]) for w in windows],
                         [(1,10),(11,25),(26,50),(51,81),(1,60)])

    def test_partial_and_exclusion_reasons(self):
        self.a[4]["aircraft"] = ""
        data = csv_bytes(self.a)
        code, text, err = command(data)
        self.assertEqual(code, 0)
        self.assertIn("条件缺失或无效", text)
        self.assertIn("部分记录", err)
        self.assertEqual(json.loads(command(data, "--json")[1])["status"], "partial")

    def test_all_exports_private_and_consistent(self):
        import csv
        import io
        from pathlib import Path
        from unittest.mock import patch
        data = make([20.]*80, [9.,31.]*40)
        for r in data[::2]:
            r.update(work_ms=8, poll_ms=3, hud_ms=4)
        report = analyze(data)
        outputs = {}

        class Result(io.StringIO):
            def __exit__(self, *args):
                pass

        def exporting(path):
            outputs[path.name] = Result()
            return outputs[path.name]

        with patch("diagnose.private_output",side_effect=exporting), patch.object(Path,"mkdir"), \
                patch.object(Path,"exists",return_value=False), patch.object(Path,"rename"), \
                patch.object(Path,"is_symlink",return_value=False):
            diagnose.export(report, Path("private_user"), 4)
        self.assertEqual(len(outputs), 6)
        self.assertEqual(json.loads(outputs["summary.json"].getvalue()), report)
        self.assertIn("同现计数示例", outputs["report.md"].getvalue())
        for name,key in (("summary","runs"),("events","events"),("windows","windows"),
                         ("associations","associations")):
            records = list(csv.DictReader(io.StringIO(outputs[name + ".csv"].getvalue())))
            self.assertEqual(len(records), len(report[key]))
        for fp in outputs.values():
            for secret in ("private_user","private_identity",str(PRIVATE),str(BASE),"session_ns"):
                self.assertNotIn(secret, fp.getvalue())

    def test_refuse_overwrite_before_first_output(self):
        from pathlib import Path
        from unittest.mock import patch
        report = analyze(self.a)
        with patch.object(Path,"open") as write, patch.object(Path,"mkdir"), \
                patch.object(Path,"exists",return_value=True):
            with self.assertRaises(InputIssue):
                diagnose.export(report, Path("private_user"), 3)
            write.assert_not_called()
