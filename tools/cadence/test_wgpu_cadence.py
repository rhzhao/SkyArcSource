"""Independent fixtures. Run with python3 -B -S -m unittest -v test_wgpu_cadence.py."""
import csv
import json
import os
import random
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import wgpu_cadence as wc

# Keep this header independent of the parser to catch transposed/deleted columns.
COLS = (
    "version,build,os,run_unix_ns,pid,frame,segment,boundary,queue_dropped,reference,"
    "reference_millihz,budget_ns,present_return_ns,raw_return_gap_ns,submit_gap_ns,active_interval_ns,"
    "cpu_return_fps,jitter_vs_budget_ns,delta_interval_ns,late_ns,missed_slots_est,before_request_ns,"
    "acquire_ns,input_prime_ns,sim_encode_submit_ns,notify_present_ns,update_elapsed_ns,tick,tick_delta,"
    "blend,paused,live,aircraft,preset,route,profile,camera,period,weather,visibility,rays_requested,"
    "hud,msaa,width,height,prime,reloaded,idle,surface_timeouts,surface_recoveries,discarded_drawables,"
    "reconfigure,startup"
).split(",")


def flight(durations, run=123, rate=60000):
    """Make two startup records plus one observation per provided interval in ms."""
    end, rows = 0, []
    for n, millis in enumerate([16, 700] + durations, 1):
        dt = round(millis * 1_000_000)
        end += dt
        budget = round(10**12 / rate)
        record = dict(version="0.0.1", build=1, os="macos", run_unix_ns=run, pid=72, frame=n,
                      segment=min(n, 2), boundary={1: "start", 2: "startup"}.get(n, ""),
                      queue_dropped=0, reference="visible_monitor", reference_millihz=rate,
                      budget_ns=budget, present_return_ns=end, tick=n, blend="0.000000",
                      paused="false", live="false", aircraft="Arc07", preset=1, route=0, profile="Legacy",
                      camera=0, period="dusk", weather=0, visibility=0, rays_requested="true", hud="true",
                      msaa=1, width=1120, height=660, prime="false", reloaded="false", idle="",
                      surface_timeouts=0, surface_recoveries=0, discarded_drawables=0, reconfigure="",
                      startup="true" if n < 3 else "false", acquire_ns=dt - 4_000_000,
                      input_prime_ns=1_000_000, sim_encode_submit_ns=1_000_000, notify_present_ns=1_000_000)
        if n > 1:
            record.update(raw_return_gap_ns=dt, before_request_ns=1_000_000, submit_gap_ns=dt)
        if n > 2:
            record.update(active_interval_ns=dt, update_elapsed_ns=dt, tick_delta=1,
                          missed_slots_est=max(0, (dt * rate + 5 * 10**11) // 10**12 - 1),
                          jitter_vs_budget_ns=dt - budget, cpu_return_fps=f"{10**9 / dt:.3f}",
                          late_ns=max(dt - budget, 0))
            if n > 3:
                record["delta_interval_ns"] = dt - rows[-1]["active_interval_ns"]
        rows.append(record)
    return rows


def shifted_bursts(groups):
    """One slow interval every 17 returns, with prescribed onset offsets in ms."""
    dt = [10]*20
    for offsets in groups:
        previous = 0
        for offset in offsets:
            dt.extend([10]*16 + [40 + offset - previous])
            previous = offset
        dt.extend([10]*60)
    return dt


def write(path, records, v=2):
    keys = COLS if v >= 2 else COLS[:-2]
    if v == 3:
        keys = keys + ["gpu_adapter", "gpu_backend", "present_mode", "run_order", "exit_ns", "stream_stats"]
    with path.open("x", encoding="utf-8", newline="") as out:
        writer = csv.writer(out)
        writer.writerow([f"skyarc_wgpu_v{v}", *keys])
        for row in records:
            writer.writerow([row.get("source", "cpu_present_return")] + [row.get(k, "") for k in keys])
    return path


class ReportTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = Path(tempfile.mkdtemp(prefix="wgpu-fixtures-")).resolve(strict=True)

    def setUp(self):
        self.base = self.root / self._testMethodName
        self.base.mkdir()

    def run_rows(self, records, v=2):
        return wc.analyse([write(self.base / "input.csv", records, v)])

    def run_cli(self, *args, code=0):
        result = subprocess.run([sys.executable, "-B", "-S", str(Path(wc.__file__).resolve()), *args],
                                text=True, encoding="utf-8", capture_output=True, cwd=self.base)
        self.assertEqual(result.returncode, code, result.stderr)
        return result

    def test_reversed_slots_runs_and_overlaps(self):
        folder = self.base / "Dev-wgpu"
        folder.mkdir()
        first, second = flight([16] * 7), flight([8] * 3, run=124, rate=120000)
        write(folder / "frames-v2-0.csv", list(reversed(first[4:])) + second)
        write(folder / "frames-v2-3.csv", first[:6])
        x = wc.analyse([self.base, folder])
        self.assertEqual(x["status"], "ok")
        self.assertEqual(x["audit"]["files"], 2)
        self.assertEqual(x["audit"]["identical_overlaps"], 2)
        self.assertEqual(x["audit"]["issues"], {"repeated_input": 2})
        self.assertEqual([r["active_intervals"] for r in x["runs"]], [7, 3])
        self.assertEqual([r["cpu_return_fps"] for r in x["runs"]], [62.5, 125.0])

    def test_conflict_is_quarantined_regardless_of_order(self):
        rows = flight([16] * 8)
        other = dict(rows[4], tick=999)
        a = write(self.base / "one.csv", rows)
        b = write(self.base / "two.csv", [other])
        for paths in ([a, b], [b, a]):
            x = wc.analyse(paths)
            self.assertEqual(x["audit"]["issues"], {"conflicting_frame": 1})
            self.assertEqual(x["status"], "partial")
            self.assertEqual(x["runs"][0]["gap_frames"], 1)
            self.assertEqual([(w["first_frame"], w["last_frame"]) for w in x["windows"]], [(3, 4), (7, 10)])

    def test_truncated_invalid_and_invalid_utf8(self):
        rows = flight([16] * 6)
        rows[4]["tick"] = "-1"
        path = write(self.base / "export.csv", rows)
        with path.open("ab") as f:
            f.write(b"\xff\ncpu_present_return,unfinished")
        x = wc.analyse([path])
        self.assertEqual(x["audit"]["issues"], {"invalid_row": 2, "truncated_tail": 1})
        self.assertEqual(x["runs"][0]["active_intervals"], 4)
        self.assertEqual(x["runs"][0]["gap_frames"], 1)

    def test_gap_queue_overlap_and_prefix(self):
        rows = flight([16] * 13)
        rows[9].update(queue_dropped=2, before_request_ns="", boundary="queue_gap")
        x = self.run_rows(rows[4:7] + rows[9:])
        r = x["runs"][0]
        self.assertEqual((r["unavailable_prefix"], r["queue_dropped"], r["gap_frames"]), (4, 2, 2))
        self.assertEqual(r["active_intervals"], 7)
        self.assertEqual(r["missed_slots_est"], 0)
        self.assertEqual(r["excluded_rows"], {"retained_start": 1, "queue_gap": 1})

    def test_boundary_pause_focus_recovery_and_timeout(self):
        rows = flight([16, 999, 880, 800, 16, 770, 755, 16, 777, 400, 16])
        rows[3].update(idle="unfocused", boundary="focus_lost")
        rows[4].update(idle="unfocused")
        rows[5].update(boundary="focus_regained")
        rows[7].update(paused="true", boundary="pause")
        rows[8].update(idle="paused")
        rows[10].update(surface_recoveries=2)
        rows[11].update(surface_timeouts=1, discarded_drawables=1,
                        before_request_ns=396000000, acquire_ns=1000000)
        x = self.run_rows(rows)
        r = x["runs"][0]
        self.assertEqual((r["active_intervals"], r["stall_candidates"], r["missed_slots_est"]), (5, 1, 23))
        self.assertEqual((r["surface_recoveries"], r["surface_timeouts"], r["discarded_drawables"]), (2, 1, 1))
        stall, = [e for e in x["events"] if e["kind"] == "stall"]
        self.assertEqual((stall["frame"], stall["largest_phase"], stall["phases_ms"]["acquire"]),
                         (12, "before_request", 1.0))
        receipt, = [e for e in x["events"] if e["kind"] == "receipt"]
        self.assertEqual((receipt["before_request_ms"], receipt["acquire_ms"]), (396.0, 1.0))
        self.assertIn("请求前 p95/最大 396.000/396.000 ms", wc.summary(x, None))
        self.assertEqual(stall["baseline_method"], "short_window")

    def test_reference_fallback_scene_changes_and_reconfigure(self):
        rows = flight([16] * 12)
        for r in rows[5:]:
            r.update(reference="fallback")
        for r in rows[7:]:
            r.update(reference="visible_monitor", reference_millihz=120000, budget_ns=8333333,
                     missed_slots_est=1)
        for r in rows[9:]:
            r.update(period="day")
        rows[11].update(reconfigure="period+size")
        x = self.run_rows(rows)
        r = x["runs"][0]
        self.assertEqual((r["reference_changes"], r["configurations"], r["active_intervals"]), (2, 4, 8))
        self.assertIsNone(r["cpu_return_fps"])
        self.assertIsNone(r["interval_ms"])
        self.assertEqual([w["first_frame"] for w in x["windows"]], [3, 7, 9, 11, 13])
        self.assertEqual([e["to_millihz"] for e in x["events"] if "to_millihz" in e], [60000, 120000])

    def test_stationary_tick_and_recomputing_rounded_slots(self):
        rows = flight([25, 16, 33.34, 16])
        rows[2].update(tick=2, tick_delta=0, missed_slots_est=0)
        rows[3].update(tick_delta=1)
        x = self.run_rows(rows)
        w = x["windows"][0]
        self.assertEqual(w["missed_slots_est"], 2)  # 25 ms at 60 Hz is exactly 1.5 slots.
        self.assertEqual(w["tick_unchanged"], 1)
        self.assertEqual(x["audit"]["issues"], {"slot_count_recomputed": 1, "tick_delta_recomputed": 1})

    def test_older_schema_and_active_markers(self):
        rows = flight([16, 900, 16, 850, 16, 950, 16])
        rows[1].update(boundary="", active_interval_ns=700000000, update_elapsed_ns=700000000)
        rows[3].update(prime="true")
        rows[5].update(reloaded="true")
        rows[7].update(surface_recoveries=1)
        x = self.run_rows(rows, 1)
        self.assertEqual(x["runs"][0]["active_intervals"], 4)
        self.assertEqual(x["runs"][0]["interval_ms"]["max"], 16.0)
        self.assertIn("v1", x["limits"][-1])

    def test_bad_clock_and_phase_sum(self):
        rows = flight([16] * 9)
        rows[4]["present_return_ns"] = rows[3]["present_return_ns"]
        rows[7]["notify_present_ns"] = "1"
        x = self.run_rows(rows)
        self.assertEqual(x["audit"]["issues"], {"inconsistent_time": 2, "inconsistent_phases": 1})
        self.assertEqual([w["intervals"] for w in x["windows"]], [2, 1, 3])

    def test_regular_division_without_stall(self):
        x = self.run_rows(flight([33.333333] * 90))
        w = x["windows"][0]
        self.assertEqual((w["regular_slots"], w["stall_candidates"]), (2, 0))
        self.assertEqual(w["patterns"], [])
        self.assertEqual(w["worst_1s"]["returns"], 30)
        self.assertEqual(w["missed_slots_est"], 90)
        self.assertEqual(w["adjacent_abs_delta_ms"]["max"], 0.0)

    def test_alternation_and_spike(self):
        dt = [16, 32] * 13
        dt[10] = 300
        x = self.run_rows(flight(dt))
        w = x["windows"][0]
        self.assertEqual(w["patterns"][0]["period_frames"], 2)
        self.assertEqual(w["patterns"][0]["matched_cycles"], 12)
        self.assertEqual(w["stall_candidates"], 1)
        stall, = [e for e in x["events"] if e["kind"] == "stall"]
        self.assertEqual((stall["frame"], stall["baseline_ms"], stall["baseline_method"]), (13, 16, "same_phase"))
        self.assertEqual(stall["phases_ms"]["acquire"], 296.0)

    def test_three_frame_pattern_drift_and_blocks(self):
        dt = [t + i * 0.01 for i, t in enumerate([16, 16, 32] * 86)]
        x = self.run_rows(flight(dt))
        w = x["windows"][0]
        self.assertEqual([p["period_frames"] for p in w["patterns"]], [3, 3])
        self.assertEqual(sum(p["cycles"] for p in w["patterns"]), 86)
        self.assertEqual(w["stall_candidates"], 0)

    def test_local_rhythm_switch_no_false_stalls(self):
        series = [[16, 16, 32] * 20 + [16] * 60,
                  [16] * 60 + [16, 16, 32] * 20,
                  [16, 32] * 30 + [16, 16, 32] * 20,
                  [16, 16, 32] * 4 + [16] * 108,
                  [16] * 20 + [16, 16, 32] * 20 + [16] * 40]
        x = self.run_rows([row for n, dt in enumerate(series) for row in flight(dt, run=500+n)])
        self.assertEqual(len(x["windows"]), 5)
        self.assertTrue(all(w["patterns"] and w["stall_candidates"] == 0 for w in x["windows"]))
        self.assertEqual(len([e for e in x["events"] if e["kind"] == "cadence"]),
                         sum(len(w["patterns"]) for w in x["windows"]))

    def test_long_repeating_intervals_stay_observable(self):
        x = self.run_rows(flight([16, 16, 150] * 10))
        w = x["windows"][0]
        self.assertEqual(w["at_least_100ms"], 10)
        self.assertEqual(w["stall_candidates"], 0)
        self.assertEqual(len([e for e in x["events"] if e["kind"] == "long_interval"]), 10)

    def test_inconsistent_same_phase_is_not_strong_repeat(self):
        dt = [15.83, 15.37, 15.24, 14.97, 15.40, 14.62, 14.37,
              13.45, 16.71, 15.39, 16.83, 16.36, 18.00, 16.25]
        self.assertIsNone(wc.periodic([int(t * 1000000) for t in dt]))

    def test_drift_noise_and_too_few_cycles(self):
        for dt in ([16, 32] * 3, [16, 16.1] * 120, [16 + i for i in range(70)]):
            self.assertIsNone(wc.periodic([int(x * 1000000) for x in dt]))
        self.assertEqual(wc.periodic([16000000, 32000000] * 4)["matched_cycles"], 4)

    def test_long_interval_and_short_plateau(self):
        a = flight([16] * 20 + [1300] + [16] * 10)
        b = flight([150] * 3, run=124)
        x = self.run_rows(a + b)
        self.assertEqual(x["windows"][0]["worst_1s"]["returns"], 0)
        self.assertEqual(x["windows"][0]["stall_candidates"], 1)
        self.assertIsNone(x["windows"][1]["worst_1s"])
        self.assertEqual(x["windows"][1]["stall_candidates"], 0)

    def test_non_target_and_invalid_labels(self):
        rows = flight([16] * 9)
        rows[3].update(aircraft="Other")
        rows[6].update(version="invalid/name")
        x = self.run_rows(rows)
        self.assertEqual(x["audit"]["other_aircraft_rows"], 1)
        self.assertEqual(x["audit"]["issues"], {"invalid_row": 1})
        self.assertEqual(x["runs"][0]["active_intervals"], 5)

    def test_cli_json_export_top_and_no_overwrite(self):
        path = write(self.base / "input.csv", flight([16, 16, 16, 200, 16, 16, 16]))
        with path.open("ab") as f:
            f.write(b"truncated")
        out = self.base / "output"
        result = self.run_cli(path, "--top", "0", "--json", "--out", out)
        self.assertNotIn(str(self.base), result.stdout + result.stderr)
        self.assertIn("truncated_tail", result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual(report["status"], "partial")
        self.assertEqual(report, json.loads((out / "summary.json").read_text(encoding="utf-8")))
        self.assertEqual({p.name for p in out.iterdir()}, {"summary.json", "summary.csv", "events.csv", "report.md"})
        with (out / "events.csv").open(encoding="utf-8", newline="") as f:
            self.assertEqual([row["kind"] for row in csv.DictReader(f)], ["boundary", "boundary", "stall"])
        with (out / "summary.csv").open(encoding="utf-8", newline="") as f:
            self.assertEqual(next(csv.DictReader(f))["phases_ms_acquire_max"], "196.0")
        self.assertIn("帧 6", (out / "report.md").read_text(encoding="utf-8"))
        self.assertNotIn("帧 6，", self.run_cli(path, "--top", "0").stdout)
        first = (out / "report.md").read_bytes()
        again = self.run_cli(path, "--out", out, "--json", code=2)
        self.assertIn("output_exists", again.stderr)
        self.assertEqual(json.loads(again.stdout)["status"], "output_error")
        self.assertEqual((out / "report.md").read_bytes(), first)

    def test_cli_no_intervals_input_and_parameter_errors(self):
        path = write(self.base / "empty.csv", flight([]))
        data = self.run_cli(path, "--json", code=1)
        self.assertEqual(json.loads(data.stdout)["status"], "no_intervals")
        unknown = self.base / "other.csv"
        unknown.write_text("wrong,header\n", encoding="utf-8")
        for bad in (self.base / "missing", self.base, unknown):
            data = self.run_cli(bad, "--json", code=2)
            self.assertEqual(json.loads(data.stdout)["status"], "invalid_input")
            self.assertTrue(data.stderr)
        self.assertTrue(self.run_cli(path, "--top", "-1", code=2).stderr)

    def test_redirected_cli_utf8(self):
        path = write(self.base / "input.csv", flight([16] * 2))
        result = subprocess.run([sys.executable, "-B", "-S", str(Path(wc.__file__).resolve()), path,
                                 "--json"], env=dict(os.environ, PYTHONIOENCODING="ascii"),
                                capture_output=True, cwd=self.base, check=True)
        self.assertIn("显示", json.loads(result.stdout.decode("utf-8"))["limits"][0])

    def test_reserved_slots_are_warnings_but_explicit_bad_files_fail(self):
        for case in ["empty", "future", "unrelated"]:
            folder = self.base / case
            folder.mkdir()
            good = write(folder / "frames-v2-1.csv", flight([16] * 20))
            name = {"empty": "frames-v1-0.csv", "future": "frames-v4-0.csv",
                    "unrelated": "frames-v2-0.csv"}[case]
            bad = folder / name
            bad.write_bytes(b"" if case == "empty" else b"unknown\n")
            out = folder / "report"
            data = self.run_cli(folder, "--json", "--out", out)
            report = json.loads(data.stdout)
            self.assertEqual((report["status"], report["windows"][0]["intervals"]), ("partial", 20))
            self.assertIn("unknown_header", data.stderr)
            self.assertTrue((out / "summary.json").exists())
            self.assertIn("unknown_header", self.run_cli(good, bad, code=2).stderr)

    def test_linked_paths_and_preserved_link_slot(self):
        source = self.base / "source"
        source.mkdir()
        good = write(source / "frames-v3-0.csv", flight([16] * 4))
        link = self.base / "in"
        try:
            link.symlink_to(source, target_is_directory=True)
        except (NotImplementedError, OSError):
            self.skipTest("directory symlink creation unavailable")
        parent = self.base / "parent"
        parent.mkdir()
        (parent / "Dev-wgpu").symlink_to(source, target_is_directory=True)
        (source / "frames-v2-2.csv").symlink_to(good)
        result = self.run_cli(source, "--json", "--out", self.base / "report")
        self.assertIn("unreadable", result.stderr)
        self.assertEqual(json.loads(result.stdout)["status"], "partial")
        for arg in (parent, link, link / good.name):
            result = self.run_cli(arg, "--json", code=2)
            self.assertEqual(json.loads(result.stdout)["audit"]["files"], 0)
        for arg in (link, link / "nested"):
            self.run_cli(good, "--out", arg, code=2)
        self.assertFalse((source / "nested").exists())
        self.assertFalse((source / "summary.json").exists())

    @unittest.skipUnless(sys.platform == "darwin", "macOS aliases")
    def test_only_fixed_macos_aliases_and_mounted_volumes(self):
        for p in (Path("/tmp"), Path("/var/folders")):
            self.assertEqual(wc.check_path(p), p.resolve(strict=True))
        for p in (Path("/tmp/../other"), Path("/Volumes"), Path("/volumes/SkyArc-NoSuchMount")):
            with self.assertRaises(OSError):
                wc.check_path(p)
        if Path("/var").is_symlink():
            with self.assertRaises(OSError):
                wc.check_path(Path("/var/log"))

    def test_explicit_bad_file_is_fatal_even_if_scanned_first(self):
        write(self.base / "frames-v2-1.csv", flight([16] * 10))
        bad = self.base / "frames-v2-0.csv"
        bad.write_bytes(b"unknown\n")
        for args in [(".", bad), (self.base, bad.name), (bad.name, self.base)]:
            result = self.run_cli(*args, "--json", "--out", "report", code=2)
            self.assertEqual(json.loads(result.stdout)["audit"]["input_errors"], 1)
            self.assertFalse((self.base / "report").exists())

    def test_other_aircraft_placeholders_mixed_gap(self):
        rows = flight([16] * 38)
        for row in rows[:3] + rows[10:20]:
            row.update(aircraft="Other")
        rows[3].update(boundary="restart")
        rows[20].update(boundary="restart")
        rows[33].update(queue_dropped=2, boundary="queue_gap", active_interval_ns="")
        x = self.run_rows(rows[:26] + rows[33:])
        run, = x["runs"]
        self.assertEqual((run["other_aircraft_frames"], run["unavailable_prefix"], run["gap_frames"]), (13, 0, 7))
        self.assertEqual(run["excluded_rows"], {"restart": 2, "mixed_gap": 1})
        event, = [e for e in x["events"] if e["frame"] == 34]
        self.assertEqual((event["queue_dropped"], event["unattributed_missing"]), (2, 5))

    def test_twenty_nine_ms_returns_with_independent_step_pattern(self):
        rows = flight([29.166667] * 120)
        pose = 2.0
        for i in range(2, len(rows)):
            step_ms = [16.666667, 42.708333, 23.958333][(i - 2) % 3]
            pose += step_ms * 0.12
            rows[i].update(tick=int(pose), tick_delta=int(pose) - rows[i-1]["tick"],
                           blend=f"{pose - int(pose):.6f}", update_elapsed_ns=round(step_ms * 1000000))
        x = self.run_rows(rows)
        w, = x["windows"]
        self.assertEqual((w["patterns"], w["stall_candidates"]), ([], 0))
        model, = w["motion_patterns"]
        self.assertEqual((model["period_frames"], model["matched_cycles"]), (3, 40))
        self.assertEqual(model["phase_medians_ms"], [16.666667, 42.708333, 23.958333])
        self.assertEqual(w["submit_gap_ms"]["p95"], 29.166667)
        self.assertEqual(w["update_elapsed_ms"]["p95"], 42.708333)
        self.assertAlmostEqual(w["sim_abs_error_ms"]["p95"], 13.541666)
        self.assertIn("仿真推进周期候选", wc.summary(x, 5))

    def test_mixed_phase_and_short_island_hitches(self):
        for first, second, loc, spike in [(30, 30, 60, 55), (30, 30, 61, 55),
                                         (5, 10, 8, 45), (10, 10, 18, 30)]:
            data = [16, 32]*first + [16] + [16, 32]*second
            for injected in (False, True):
                if injected:
                    data[loc] = spike
                samples = [wc.Sample(i+3, i*24000000, d*1000000, i+3, 1, (1,)*5, 0)
                           for i, d in enumerate(data)]
                phases, _ = wc.periodic_blocks(samples)
                found = [e["frame"] for e in wc.slow_intervals(samples, phases, 16666667)]
                self.assertEqual(found, [loc+3] if injected else [])

    def test_rhythmic_peaks_cross_chunk_without_false_stalls(self):
        data = [16]*105 + [16, 16, 16, 16, 40]*7 + [16]*100
        w, = self.run_rows(flight(data))["windows"]
        self.assertEqual(w["stall_candidates"], 0)
        self.assertTrue(any(p["period_frames"] == 5 for p in w["patterns"]))

    def test_slow_clusters_and_short_high_refresh_window(self):
        x = self.run_rows(flight([16]*20 + [60]*9 + [16]*20)
                          + flight([16]*4 + [80]*5, run=124)
                          + flight([8.333333]*3 + [95], run=125, rate=120000))
        self.assertEqual([w["stall_candidates"] for w in x["windows"]], [9, 5, 1])
        self.assertEqual([w["stall_clusters"][0]["duration_ms"] for w in x["windows"][:2]], [540.0, 400.0])
        self.assertEqual(x["windows"][2]["missed_slots_est"], 10)

    def test_v3_terminal_has_no_return_and_keeps_pending_events(self):
        metadata = dict(run_order=123, gpu_adapter="Fixture", gpu_backend="Metal", present_mode="AutoVsync")
        rows = [dict(row, **metadata) for row in flight([16]*5)]
        end = dict(metadata, source="recorder_end", version="0.0.1", build=1, os="macos", run_unix_ns=123,
                   pid=72, frame=9, segment=3, boundary="gpu_stalled", aircraft="Arc07",
                   exit_ns=1400000000, surface_timeouts=1, surface_recoveries=2, queue_dropped=2,
                   discarded_drawables=1, stream_stats="near_tiles=4|uploads=9")
        x = self.run_rows(rows + [end, end], v=3)
        r, = x["runs"]
        self.assertEqual(x["audit"]["identical_overlaps"], 1)
        self.assertEqual((r["rows"], r["active_intervals"], r["exit_reason"]), (7, 5, "gpu_stalled"))
        self.assertEqual((r["queue_dropped"], r["surface_recoveries"]), (2, 2))
        self.assertEqual(r["device"]["present_mode"], "AutoVsync")
        event, = [e for e in x["events"] if e["kind"] == "exit"]
        self.assertEqual((event["frame"], event["time_s"]), (9, 1.4))

    def test_mixed_exit_and_missing_tail(self):
        rows = [dict(row, run_order=123) for row in flight([16]*20)]
        end = dict(source="recorder_end", version="0.0.1", build=1, os="macos",
                   run_unix_ns=123, pid=72, frame=25, segment=3, boundary="gpu_stalled",
                   aircraft="Arc07", exit_ns=2000000000, surface_timeouts=1,
                   surface_recoveries=2, queue_dropped=3, discarded_drawables=0, run_order=123)
        other = [dict(r, aircraft="Other") for r in rows[15:] + [end]]
        x = self.run_rows(rows[:15] + other, v=3)
        run, = x["runs"]
        self.assertTrue(run["other_aircraft_exit"])
        self.assertEqual((run["exit_reason"], run["rows"], run["gap_frames"]), ("gpu_stalled", 15, 3))
        self.assertEqual((run["queue_dropped"], run["surface_timeouts"], run["surface_recoveries"]), (3, 1, 2))
        self.assertFalse(x["audit"]["issues"])
        self.assertFalse(wc.analyse([write(self.base / "other.csv", other, 3)])["runs"])
        y = wc.analyse([write(self.base / "tail.csv", rows[:12] + [end], 3)])
        tail, = [e for e in y["events"] if e["kind"] == "exit"]
        self.assertEqual((tail["gap_frames"], tail["unattributed_missing"]), (13, 10))
        self.assertEqual(y["audit"]["issues"], {"missing_tail_records": 1})
        z = wc.analyse([write(self.base / "bad.csv", rows + [dict(end, **{k: 1}) for k in
                        ("reference", "tick", "paused", "preset", "startup", "reconfigure")], 3)])
        self.assertEqual(z["audit"]["issues"], {"invalid_row": 6})

    def test_same_tick_blend_backstep_breaks_motion_reference(self):
        rows = flight([16]*10)
        rows[5].update(blend="0.85")
        rows[6].update(tick=6, tick_delta=0, blend="0.25")
        rows[7].update(tick_delta=2)
        x = self.run_rows(rows)
        self.assertEqual(x["audit"]["issues"], {"pose_regression": 1})
        self.assertEqual(x["status"], "partial")
        self.assertEqual([w["intervals"] for w in x["windows"]], [4, 5])
        for w in x["windows"]:
            self.assertGreaterEqual(w["sim_step_ms"]["min"], 0)
            self.assertLess(w["sim_minus_return_ms"]["p1"], 0)

    def test_bursts_are_distinct_from_neighbouring_or_internal_rhythm(self):
        a, b = 16.666667, 33.333333
        cases = [
            ([16.666667]*20, [48]*12, [16.666667]*20, 60000),
            ([8.333333]*20, [24]*12, [8.333333]*20, 120000),
            ([16]*20, [45, 58, 44, 62, 46, 56, 43, 61, 47], [16]*20, 60000),
            ([16, 32]*24, [70]*22, [16, 32]*25, 60000),
            ([16, 40]*24, [70]*22, [16, 40]*25, 60000),
            ([16, 16, 40, 40]*24, [70]*22, [16, 16, 40, 40]*25, 60000),
            ([16.666667]*2, [80]*6, [], 60000),
            ([a]*40, [45]*12, [a]*40, 120000),
            ([a]*40, [90]*12, [a]*40, 120000),
            ([b]*40, [60]*12, [b]*40, 60000),
            ([b]*40, [90]*12, [b]*40, 60000),
            ([a, b]*24, [70]*22, [a, b]*25, 120000),
            ([a]*30, [45, 58, 44, 62, 46, 56, 43, 61, 47], [a]*30, 120000),
            ([b]*30, [55, 70, 54, 74, 56, 68, 53, 72, 57], [b]*30, 60000),
            ([a]*2, [50]*8 + [150] + [50]*8, [], 120000),
            ([], [70]*22, [a]*2, 120000),
            ([8.333333]*200 + [a]*40, [45]*20, [a]*40, 120000),
        ]
        x = self.run_rows([r for i, (a, b, c, hz) in enumerate(cases)
                           for r in flight(a+b+c, run=i+1, rate=hz)])
        self.assertEqual(len(x["windows"]), len(cases))
        for w, (a, b, _, _) in zip(x["windows"], cases):
            g, = w["stall_clusters"]
            self.assertEqual((g["first_frame"], g["count"], g["duration_ms"]), (len(a)+3, len(b), sum(b)))
            self.assertEqual(w["stall_candidates"], len(b))
            self.assertTrue(all(p["last_frame"] < g["first_frame"] or p["first_frame"] > g["last_frame"]
                                for p in w["patterns"]))

    def test_new_rates_and_gradual_changes_preserve_all_intervals(self):
        a, b = 16.667, 33.333
        ramp = [a + (b-a)*i/60 for i in range(60)]
        varying = [20, 20, 20.5, 20.5, 20.5, 21, 22, 22]*6
        cases = [(120, [a]*40 + [b]*80), (120, [a]*40 + [25.5]*60 + [a]*40),
                 (60, [b]*40 + [50]*80), (120, [b]*60 + [a]*60),
                 (120, [a]*40 + [b]*8 + [a]*40), (60, [a]*40 + [32, 34]*30 + [a]*40),
                 (120, [a]*40 + ramp + [b]*40 + ramp[::-1] + [a]*40),
                 (144, varying + [39.75]*8 + varying)]
        x = self.run_rows([r for i, (hz, dt) in enumerate(cases)
                           for r in flight(dt, run=i+1, rate=hz*1000)])
        self.assertEqual(len(x["windows"]), len(cases))
        for w, (_, dt) in zip(x["windows"], cases):
            self.assertEqual((w["intervals"], w["stall_candidates"]), (len(dt), 0))
            self.assertAlmostEqual(w["duration_s"], sum(dt)/1000)
        rates = [e for e in x["events"] if e["kind"] == "rate_step" and e["run_id"] == "r2"]
        self.assertEqual([(e["frame"], e["direction"], e["baseline_ms"], e["level_ms"]) for e in rates],
                         [(43, "longer", a, 25.5), (103, "shorter", a, 25.5)])
        self.assertEqual([(e["first_frame"], e["last_frame"], e["support"], e["sample_ms"]) for e in rates],
                         [(43, 67, 25, 637.5), (78, 102, 25, 637.5)])
        self.assertEqual([(e["reference_median_ms"], e["baseline_ms"]) for e in x["events"]
                          if e["kind"] == "rate_step" and e["run_id"] == "r8"], [(20.5, 22)]*2)
        self.assertIn("CPU 返回间隔变化候选", wc.summary(x, 3))

    def test_embedded_adjacent_and_open_edge_bursts(self):
        a, b = 16.667, 33.333
        cases = [
            ([a]*40 + [25.5]*40 + [70]*12 + [25.5]*40 + [a]*40, [(83, 94, 840)]),
            ([a]*40 + [b]*50 + [70]*10 + [b]*4, [(93, 102, 700)]),
            ([70]*10 + [a]*60 + [70]*10, [(3, 12, 700), (73, 82, 700)]),
            ([40]*10 + [a]*60 + [b]*30, [(3, 12, 400)]),
            ([a]*40 + [45]*6 + [20] + [65]*12 + [a]*40, [(43, 48, 270), (50, 61, 780)]),
            ([45]*6 + [a] + [65]*12 + [a]*40, [(3, 8, 270), (10, 21, 780)]),
            ([70]*10 + [a]*2 + [70]*10, [(3, 12, 700), (15, 24, 700)]),
            ([a]*40 + [b]*6 + [70]*10 + [b]*6 + [a]*40, [(49, 58, 700)]),
            ([40, 40, 16, 16]*24 + [70]*2 + [40, 40, 16, 16]*25, [(99, 100, 140)]),
        ]
        x = self.run_rows([r for i, (dt, _) in enumerate(cases)
                           for r in flight(dt, run=i+1, rate=120000)])
        self.assertEqual(len(x["windows"]), len(cases))
        for w, (_, expected) in zip(x["windows"], cases):
            self.assertEqual([(c["first_frame"], c["last_frame"], c["duration_ms"])
                              for c in w["stall_clusters"]], expected)
            self.assertEqual(w["stall_candidates"], sum(last-first+1 for first, last, _ in expected))

    def test_sustained_slow_returns_keep_long_intervals_and_internal_peak(self):
        dt = [16.667]*40 + [110]*35 + [250] + [110]*35 + [16.667]*40
        x = self.run_rows(flight(dt, rate=120000))
        w, = x["windows"]
        self.assertEqual((w["at_least_100ms"], w["stall_candidates"]), (71, 1))
        self.assertEqual([e["frame"] for e in x["events"] if e["kind"] == "stall"], [78])
        self.assertEqual(sum(e["kind"] == "long_interval" for e in x["events"]), 70)
        self.assertEqual([e["frame"] for e in x["events"] if e["kind"] == "rate_step"], [43, 114])

    def test_slow_phases_across_blocks_still_check_real_spikes(self):
        for period in (10, 12):
            for spike in (False, True):
                dt = ([40] + [16]*(period-2) + [40])*30
                if spike:
                    dt[119:121] = [90, 90]
                f = write(self.base / f"p{period}-{spike}.csv", flight(dt))
                stalls = [(e["frame"], e["baseline_ms"], e["baseline_method"])
                          for e in wc.analyse([f])["events"] if e["kind"] == "stall"]
                self.assertEqual(stalls, [(122, 40, "same_phase"), (123, 40, "same_phase")] if spike else [])

    def test_recurring_cpu_returns_preserve_stalls_and_measured_times(self):
        a = 16.667
        cases = [
            (120, ([a]*15 + [20.833, 29.167])*10, 17, 300.005, 10),
            (120, ([8.333]*17 + [25])*12, 18, 166.661, 12),
            (60, ([a]*14 + [33.333])*12, 15, 266.671, 12),
            (120, [a]*98 + ([a]*8 + [25, 29.167])*4 + [a]*85, 10, 187.503, 4),
        ]
        rows = [r for i, (hz, dt, *_) in enumerate(cases) for r in flight(dt, run=i+1, rate=hz*1000)]
        report = self.run_rows(rows)
        self.assertEqual(len(report["windows"]), len(cases))
        for w, (_, _, period, millis, count) in zip(report["windows"], cases):
            self.assertEqual((w["cpu_recurrence_count"], w["stall_candidates"]), (1, count))
            e, = [v for v in report["events"] if v.get("window_id") == w["window_id"]
                  and v["kind"] == "cpu_recurrence"]
            self.assertEqual((e["basis"], e["period_frames"], e["period_ms"]), ("time_and_frames", period, millis))
            self.assertEqual((e["onsets"], e["cycles"], e["max_phase_error_ms"]), (count, count-1, 0))
            self.assertEqual(e["evidence"], "short_shape" if count == 4 else "spacing")
        data = self.run_cli(self.base / "input.csv", "--json", "--out", self.base / "out")
        self.assertEqual(json.loads(data.stdout)["events"], report["events"])
        with (self.base / "out" / "events.csv").open(encoding="utf-8", newline="") as source:
            self.assertEqual(sum(e["kind"] == "cpu_recurrence" for e in csv.DictReader(source)), 4)
        self.assertIn("CPU 返回慢组重复候选", wc.summary(report, 1))

    def test_repeated_bursts_do_not_suppress_one_another(self):
        pulse = [10]*16 + [40]
        cases = [(1, 8), (10, 8), (6, 10), (3, 11)]
        rows = [row for i, (groups, size) in enumerate(cases)
                for row in flight([10]*20 + (pulse*size + [10]*60)*groups, run=i+1, rate=120000)]
        report = self.run_rows(rows)
        self.assertEqual(len(report["windows"]), len(cases))
        for window, (groups, size) in zip(report["windows"], cases):
            self.assertEqual(window["stall_candidates"], groups*size)
            self.assertEqual(window["cpu_recurrence_count"], groups)
            hits = [e for e in report["events"] if e["kind"] == "cpu_recurrence"
                    and e["window_id"] == window["window_id"]]
            starts = [39 + i*(17*size + 60) for i in range(groups)]
            self.assertEqual([(e["first_frame"], e["last_frame"]) for e in hits],
                             [(start, start + 17*(size-1)) for start in starts])
            for e in hits:
                self.assertEqual((e["basis"], e["period_frames"], e["period_ms"]), ("time_and_frames", 17, 200))
                self.assertEqual((e["onsets"], e["double_gaps"]), (size, 0))
                self.assertEqual(e["evidence"], "spacing" if groups == 1 else "burst_spacing")
        self.assertIn("相同返回序号间距", wc.summary(report, None))

    def test_frame_only_streaks_cannot_support_a_lucky_burst(self):
        # All ten streaks have five gaps of 17 returns. Only one has stable timing.
        points = [wc.Sample(3, 0, 40*wc.MS, 3, 1, (), 0)]
        irregular = [(77, 800)] + [(17, t) for t in (120, 410, 155, 590, 230)]
        for gap, millis in [(17, 200)]*5 + irregular*9:
            last = points[-1]
            points.append(wc.Sample(last.n+gap, last.end+millis*wc.MS, 40*wc.MS, last.tick+gap, 1, (), 0))
        samples = {p.n-3: p for p in points}
        events = [{"frame": p.n, "kind": "stall"} for p in points]
        self.assertFalse(list(wc.cpu_recurrences(samples, events)))

        # Exercise the CSV path too, keeping all 60 stall onsets through the slowdowns.
        dt = [10]*20 + [40] + ([10]*16 + [40])*5
        for _ in range(9):
            dt.extend([10]*76 + [40])
            for millis in (160, 180, 200, 220, 240):
                dt.extend([(millis-40)/16]*16 + [40])
        window, = self.run_rows(flight(dt + [10]*30, rate=120000))["windows"]
        self.assertEqual((window["stall_candidates"], window.get("cpu_recurrence_count", 0)), (60, 0))

    def test_one_shorter_burst_does_not_hide_equal_long_bursts(self):
        pulse = [10]*16 + [40]
        cases = [(4, 8), (5, 8), (6, 10)]
        rows = [row for i, (groups, size) in enumerate(cases)
                for row in flight([10]*20 + (pulse*size + [10]*60)*groups + pulse*6 + [10]*60,
                                  run=i+1, rate=120000)]
        report = self.run_rows(rows)
        self.assertEqual(len(report["windows"]), len(cases))
        for window, (groups, size) in zip(report["windows"], cases):
            self.assertEqual(window["stall_candidates"], groups*size+6)
            hits = [e for e in report["events"] if e["kind"] == "cpu_recurrence"
                    and e["window_id"] == window["window_id"]]
            self.assertEqual([e["first_frame"] for e in hits], [39+i*(17*size+60) for i in range(groups)])
            for e in hits:
                self.assertEqual((e["evidence"], e["basis"], e["onsets"]),
                                 ("burst_spacing", "time_and_frames", size))
                self.assertEqual((e["period_frames"], e["period_ms"]), (17, 200))

    def test_common_irregular_spacing_is_not_burst_evidence(self):
        # Keep 70 gaps of 17 frames and nine of 77, but shuffle their order.
        gaps = [17]*70 + [77]*9
        random.Random(0).shuffle(gaps)
        shuffled = [10]*20 + [40]
        for gap in gaps:
            shuffled.extend([10]*(gap-1) + [40])
        # Repeated frame spacing alone has no stable time support.
        variable = [10]*20 + (([10]*16 + [40] + [15]*16 + [40])*4 + [10]*60)*10
        report = self.run_rows(flight(shuffled, run=1, rate=120000) + flight(variable, run=2, rate=120000))
        self.assertEqual([w["stall_candidates"] for w in report["windows"]], [80, 80])
        self.assertFalse(any(e["kind"] == "cpu_recurrence" for e in report["events"]))

    def test_common_period_with_independent_onset_offsets(self):
        rows = []
        for width in (3, 4):
            rng = random.Random(9915)
            groups = [[rng.uniform(-width, width) for _ in range(8)] for _ in range(10)]
            rows.extend(flight(shifted_bursts(groups), run=width, rate=120000))
        report = self.run_rows(rows)
        self.assertEqual([w["stall_candidates"] for w in report["windows"]], [80, 80])
        for width, window in zip((3, 4), report["windows"]):
            hits = [e for e in report["events"] if e["kind"] == "cpu_recurrence"
                    and e["window_id"] == window["window_id"]]
            self.assertEqual([e["first_frame"] for e in hits], [39 + 196*i for i in range(10)])
            self.assertEqual(len({e["period_ms"] for e in hits}), 1)
            # The larger perturbation requires correcting the least-squares slope.
            if width == 4:
                self.assertEqual(max(e["phase_span_ms"] for e in hits), hits[0]["time_tolerance_ms"])
            for e in hits:
                self.assertEqual((e["evidence"], e["basis"]), ("burst_phase", "time_and_frames"))
                self.assertEqual((e["phase_bursts"], e["onsets"], e["period_frames"]), (10, 8, 17))
                self.assertAlmostEqual(e["period_ms"], 200, delta=0.5)
                self.assertLessEqual(e["max_phase_error_ms"], e["phase_span_ms"])
                self.assertLessEqual(e["phase_span_ms"], e["time_tolerance_ms"])
                self.assertGreaterEqual(e["phase_change_ratio"], 1.5)
                self.assertGreaterEqual(e["phase_balance"], 0.333333)
        self.assertIn("10 串共用周期", wc.summary(report, 1))

    def test_shorter_burst_cannot_skew_the_long_bursts(self):
        # A shorter burst disrupts the joint fit in both cases. In the
        # second, only eight long bursts pass the individual timing test.
        rows = []
        for seed, count, width in ((534219, 4, 4), (534284, 10, 3)):
            rng = random.Random(seed)
            groups = [[rng.uniform(-width, width) for _ in range(8)] for _ in range(count)]
            groups.insert(count//2, [rng.uniform(-width, width) for _ in range(6)])
            rows.extend(flight(shifted_bursts(groups), run=seed, rate=120000))
        report = self.run_rows(rows)
        self.assertEqual([w["stall_candidates"] for w in report["windows"]], [38, 86])
        hits = [e for e in report["events"] if e["kind"] == "cpu_recurrence"]
        self.assertEqual([(e["evidence"], e["onsets"]) for e in hits],
                         [("burst_phase", 8)]*4 + [("burst_spacing", 8)]*8)
        self.assertEqual([e["first_frame"] for e in hits[:4]], [39, 235, 593, 789])
        self.assertTrue(all(e["phase_bursts"] == 4 for e in hits[:4]))

    def test_shared_phase_rejects_drift_one_sided_changes_and_mixed_periods(self):
        locked = [-4, 4, 0, 2, -3, 4, -4, 1]
        drift = [4, 0, 0, -2, -4, -2, -3, 1]
        jumps = [-4, 4, 3, 0, -2, -4, 4, 1]
        rows = []
        for run, (offsets, shift) in enumerate(((locked, 0), (drift, 0), (jumps, 0), (locked, 10)), 1):
            dt = [10]*20
            for burst in range(10):
                previous = 0
                for j, offset in enumerate(offsets):
                    change = shift * (-1)**burst if j else 0
                    dt.extend([10]*16 + [40 + offset - previous + change])
                    previous = offset
                dt.extend([10]*60)
            rows.extend(flight(dt, run=run, rate=120000))
            if run == 1:
                # Keep two bursts on each side of a pause in the quiet gap.
                split = flight(dt[:20 + 4*196], run=5, rate=120000)
                split[2 + 20 + 2*196 - 30]["paused"] = "true"
                rows.extend(split)
        report = self.run_rows(rows)
        self.assertEqual([w["stall_candidates"] for w in report["windows"]], [80]*4 + [16, 16])
        self.assertEqual([w.get("cpu_recurrence_count", 0) for w in report["windows"][:4]], [10, 0, 0, 0])
        self.assertFalse(any(e.get("evidence") == "burst_phase" and e["run_id"] == "r5" for e in report["events"]))

    def test_hidden_short_burst_cannot_support_a_joint_clock(self):
        short = [-4, 4, -4, 4, -4, 4, -4]
        jump = [-4, -4, -4, -4, 4, 1.5, 1.5, 1.5, 1.5]
        # Even when the fit is excellent, the three long bursts alone
        # do not pass the occupancy tests in this window.
        self.assertEqual(wc.supported_width(33, 30, 4, [8, 8, 8, 6]), 8)
        self.assertIsNone(wc.supported_width(33, 24, 3, [8, 8, 8]))
        rows = [row for i, long in enumerate((jump, short + [4, -4]), 1)
                for row in flight(shifted_bursts([long]*3 + [short]), run=i, rate=120000)]
        report = self.run_rows(rows)
        self.assertEqual([w["stall_candidates"] for w in report["windows"]], [34, 34])
        self.assertFalse(any(e["kind"] == "cpu_recurrence" for e in report["events"]))

    def test_each_burst_needs_its_own_time_evidence(self):
        good = [-4, 4, 0, 2, -3, 4, -4, 1]
        drift = [4, 0, 0, -2, -4, -2, -3, 1]
        jumps = [-4, 4, 3, 0, -2, -4, 4, 1]
        reverse = [-x for x in drift]
        cases = [[good]*6 + [drift, jumps]*2, [drift, jumps] + [good]*8,
                 [reverse] + [good]*9, [reverse] + [[0]*8]*9]
        rows = [row for i, groups in enumerate(cases, 1)
                for row in flight(shifted_bursts(groups), run=i, rate=120000)]
        report = self.run_rows(rows)
        for w, count in zip(report["windows"], (0, 8, 9, 9)):
            hits = [e for e in report["events"] if e["kind"] == "cpu_recurrence"
                    and e["window_id"] == w["window_id"]]
            self.assertEqual(w["stall_candidates"], 80)
            self.assertEqual([e["first_frame"] for e in hits], [39 + i*196 for i in range(10-count, 10)])
            for e in hits:
                if e["evidence"] == "burst_phase":
                    self.assertEqual((e["phase_bursts"], e["phase_local_test"]), (count, "offsets"))
                    self.assertGreaterEqual(e["phase_local_ratio"], 1.5)
                    self.assertLessEqual(e["phase_direction_excess_ms2"], 0)

    def test_joint_clock_requires_collective_evidence(self):
        # Check pooled variation, direction balance, support across
        # multiple bursts, and a noisy near-threshold occupancy case.
        rng = random.Random(558)
        walks = [[0] for _ in range(3)]
        for row in walks:
            for _ in range(10):
                row.append(row[-1] + rng.gauss(0, 1.2))
        cases = [
            [[3, 4, -4, -3, -3, 4, 2, 4]]*5 + [[-1, 1, 0, .5, -.75, 1, -1, .25]]*5,
            [[-2, 4, 4, 1, 0, 3, 2, 4]]*10,
            [[4, 0, 0, -2, -4, -2, -3, 1]]*4 + [[4, 0, 4, -4, 0, -4, 4]],
            walks, [[0]*11]*3,
        ]
        rows = [row for i, groups in enumerate(cases, 1)
                for row in flight(shifted_bursts(groups), run=i, rate=120000)]
        windows = self.run_rows(rows)["windows"]
        self.assertEqual([w["stall_candidates"] for w in windows], [80, 80, 39, 33, 33])
        self.assertEqual([w.get("cpu_recurrence_count", 0) for w in windows], [0, 0, 0, 0, 3])

    def test_joint_clock_reaches_late_active_constraint(self):
        # Successively tighter pairs put the lower bound at 199.999 ms.
        # Invert the offsets to exercise the upper bound as well.
        h = (.001, .010, .045, .180, .800, 3.900)
        chain = [-4.16] + [4.1735 - v for v in h] + [-2.16]
        pull = [4.1, -2, 3.5, -3.5, 2.5, -4.1, 1, -4.1]
        groups = [chain] + [pull]*9
        mirrored = [[-x for x in row] for row in groups]
        report = self.run_rows(flight(shifted_bursts(groups), run=1, rate=120000) +
                               flight(shifted_bursts(mirrored), run=2, rate=120000))
        hits = [e for e in report["events"] if e["kind"] == "cpu_recurrence"]
        self.assertEqual([e["period_ms"] for e in hits], [199.999]*10 + [200.001]*10)
        self.assertEqual(hits[0]["phase_span_ms"], 8.3335)
        self.assertEqual(hits[10]["phase_span_ms"], 8.3335)
        self.assertTrue(all(e["phase_corroborating"] == 9 for e in hits))

    def test_phase_bounds_match_all_pairs_at_scale_transitions(self):
        cap = 8_333_500
        rng = random.Random(43119)
        for period in (100*wc.MS, 20*cap, 200*wc.MS, 50*cap, 2500*wc.MS):
            times = [i*period + rng.randint(-cap, cap) for i in range(16)]
            for side in (1, -1):
                bounds = []
                for j in range(1, len(times)):
                    for i in range(j):
                        dt, n = times[j]-times[i], j-i
                        if dt <= (20*n + side)*cap:
                            bounds.append(20*dt/(20*n + side))
                        elif dt <= (50*n + side)*cap:
                            bounds.append((dt-side*cap)/n)
                        else:
                            bounds.append(50*dt/(50*n + side))
                self.assertEqual(wc.phase_bound(times, side), max(bounds) if side == 1 else min(bounds))

    def test_joint_clock_survives_rejected_bridge_and_prefix(self):
        rng = random.Random(9915)
        groups = [[rng.uniform(-4, 4) for _ in range(8)] for _ in range(10)]
        # Join two bursts with a double gap. Then try two 200 ms
        # intervals of 19 and 23 returns before an otherwise valid burst.
        for i, prefix in ((1, [360/33]*33 + [40]),
                          (3, [10]*76 + [40] + [160/18]*18 + [40] + [160/22]*22 + [40])):
            dt = shifted_bursts(groups)
            start = 20 + 196*i
            dt[start-60:start+17] = prefix
            report = wc.analyse([write(self.base / f"bridge-{i}.csv", flight(dt, rate=120000))])
            hits = [e for e in report["events"] if e["kind"] == "cpu_recurrence"]
            self.assertEqual([e["first_frame"] for e in hits],
                             [39 + j*196 + (len(prefix)-77 if j >= i else 0) for j in range(10)])
            self.assertTrue(all(e["onsets"] == 8 and not e["double_gaps"] for e in hits))

    def test_strict_bursts_survive_rejected_bridge_and_prefix(self):
        pulse = [10]*16 + [40]
        tail = ([10]*60 + pulse*8)*8 + [10]*30
        for i, prefix in enumerate(([360/33]*33 + [40],
                                    [10]*76 + [40] + [160/18]*18 + [40] + [160/22]*22 + [40])):
            dt = [10]*20 + pulse*8 + prefix + pulse*7 + tail
            report = wc.analyse([write(self.base / f"strict-{i}.csv", flight(dt, rate=120000))])
            hits = [e for e in report["events"] if e["kind"] == "cpu_recurrence"]
            self.assertEqual([e["first_frame"] for e in hits],
                             [39] + [158 + len(prefix) + 196*j for j in range(9)])
            self.assertTrue(all(e["onsets"] == 8 and e["evidence"] == "burst_spacing" for e in hits))

    def test_joint_phase_limit_scales_with_period(self):
        rng = random.Random(9915)
        small = [[-4, 4]*3]*10
        large = [[rng.uniform(-6, 6) for _ in range(6)] for _ in range(10)]
        rows = []
        for i, (groups, dt, count, slow, rest) in enumerate(((small, 8, 8, 36, 40), (large, 16, 59, 56, 120)), 1):
            values = [dt]*20
            for g in groups:
                for a, b in zip([0]+g, g):
                    values.extend([dt]*count + [slow+b-a])
                values.extend([dt]*rest)
            rows.extend(flight(values, run=i, rate=120000//i))
        report = self.run_rows(rows)
        self.assertEqual([w["stall_candidates"] for w in report["windows"]], [60, 60])
        self.assertEqual([w.get("cpu_recurrence_count", 0) for w in report["windows"]], [0, 10])
        for e in report["events"]:
            if e["kind"] == "cpu_recurrence":
                self.assertAlmostEqual(e["time_tolerance_ms"], .02*e["period_ms"], places=5)

    def test_sixth_gap_outside_a_burst_cannot_tighten_clock(self):
        points = [wc.Sample(3, 0, 40*wc.MS, 3, 1, (), 0)]
        for i, dt in enumerate((204.01, 200, 201, 200, 200, 200)):
            last = points[-1]
            n = last.n + (29 if i == 5 else 17)
            points.append(wc.Sample(n, last.end+round(dt*wc.MS), 40*wc.MS, n, 1, (), 0))
        local = wc.return_run(None, points[:6], 0, 1)
        self.assertEqual(local[1]["basis"], "time_and_frames")
        self.assertEqual(wc.return_run(None, points, 0, 1), local)

    def test_recurrence_axes_clusters_and_two_onset_cycles(self):
        pulse = [10]*16 + [40]
        cases = [
            ((pulse + [15]*16 + [40])*6, "frames", 17, None, 12, 1, 0),
            (([20]*13 + [40] + [13]*20 + [40])*6, "time", None, 300, 12, 1, 0),
            (([10]*13 + [40] + [10]*26 + [40])*7, "time_and_frames", 41, 470, 14, 2, 0),
            (pulse*3 + [10]*33 + [70] + pulse*5, "time_and_frames", 17, 200, 9, 1, 1),
            ((pulse + [50])*10, "time_and_frames", 18, 250, 10, 1, 0),
        ]
        x = self.run_rows([r for i, (dt, *_) in enumerate(cases) for r in flight(dt, run=i+1, rate=120000)])
        found = [(e["basis"], e["period_frames"], e["period_ms"], e["onsets"],
                  e["onsets_per_cycle"], e["double_gaps"]) for e in x["events"] if e["kind"] == "cpu_recurrence"]
        self.assertEqual(found, [c[1:] for c in cases])
        self.assertEqual(x["windows"][-1]["stall_candidates"], 20)

    def test_recurrence_small_timestamp_jitter_does_not_double_the_period(self):
        # 970 and 1030 ms alternate with different frame counts.
        rows = flight(([16]*58 + [42] + [16]*62 + [38])*7 + [16]*58 + [42])
        x = self.run_rows(rows)
        e, = [e for e in x["events"] if e["kind"] == "cpu_recurrence"]
        self.assertEqual((e["basis"], e["period_frames"], e["period_ms"]), ("time", None, 1000))
        self.assertEqual((e["onsets"], e["onsets_per_cycle"], e["max_phase_error_ms"]), (15, 1, 30))
        self.assertLessEqual(e["max_phase_error_ms"], e["time_tolerance_ms"])

    def test_recurrence_never_bridges_wa8_boundaries(self):
        pulse = [10]*16 + [40]
        records = []
        for i, change in enumerate(({"surface_recoveries": 1}, {"paused": "true"}, {"idle": "unfocused"},
                                    {"reloaded": "true"}, {"queue_dropped": 1}, "rate", "weather", None)):
            rows = flight(pulse*7, run=i+1, rate=120000)
            k = 2 + 3*len(pulse)
            if change == "rate":
                rows[k:] = flight(pulse*7, run=i+1, rate=60000)[k:]
            elif change == "weather":
                for row in rows[k:]:
                    row["weather"] = 1
            elif change:
                rows[k].update(change)
            else:
                rows.pop(k)
            records.extend(rows)
        report = self.run_rows(records)
        self.assertEqual([(r["windows"], r["stall_candidates"]) for r in report["runs"]], [(2, 7)]*8)
        self.assertFalse(any(e["kind"] == "cpu_recurrence" for e in report["events"]))

    def test_recurrence_short_shape_needs_clock_support(self):
        shape = [10]*8 + [14, 40]
        dt = [10]*98 + [t+j for j in (0, 0.3, -0.3, 0.3) for t in shape] + [10]*110
        x = self.run_rows(flight(dt, rate=120000))
        self.assertEqual(x["windows"][0]["stall_candidates"], 4)
        self.assertFalse(any(e["kind"] == "cpu_recurrence" for e in x["events"]))

    def test_recurrence_avoids_overtones_short_runs_and_rate_changes(self):
        data = [([16]*16 + [40])*5, ([16]*5 + [40])*20, [16.667]*40 + [70]*25 + [16.667]*40]
        x = self.run_rows([r for i, dt in enumerate(data) for r in flight(dt, run=i+1, rate=120000)])
        self.assertFalse(any(e["kind"] == "cpu_recurrence" for e in x["events"]))
        self.assertEqual([w["stall_candidates"] for w in x["windows"]], [5, 0, 0])
        self.assertIn("较慢侧显著降速", wc.summary(x, 3))

    def test_recurrence_time_limits_sweep_and_random_negative(self):
        sweep = [d for i in range(24) for d in [(110+i)/(13+i%3)]*(13+i%3) + [40]]
        rng = random.Random(52)
        noise = [16.667*(1+rng.uniform(-0.05, 0.05)) for _ in range(2500)]
        for i in range(10, len(noise)):
            if rng.random() < 0.04:
                noise[i] = 45
        cases = [([5]*13 + [34])*8, ([5]*13 + [35])*8,
                 ([20]*122 + [60])*8, ([20]*122 + [61])*8, sweep, noise]
        x = self.run_rows([r for i, dt in enumerate(cases) for r in flight(dt, run=i+1, rate=120000)])
        self.assertTrue(all(r["stall_candidates"] >= 8 for r in x["runs"]))
        self.assertEqual([(e["run_id"], e["period_ms"]) for e in x["events"] if e["kind"] == "cpu_recurrence"],
                         [("r2", 100), ("r3", 2500)])

    def test_v3_incomplete_evidence_still_exports_usable_intervals(self):
        rows = [dict(r, run_order=123) for r in flight([16]*10)]
        end = dict(source="recorder_end", version="0.0.1", build=1, os="macos", run_unix_ns=123,
                   pid=72, frame=12, segment=3, boundary="loop_end", aircraft="Arc07",
                   exit_ns=2000000000, run_order=123, surface_timeouts=0, surface_recoveries=0,
                   queue_dropped=0, discarded_drawables=0)
        for i, data in enumerate([rows+[end], rows, rows[4:]+[end], rows[:5]+rows[7:]+[end],
                                  rows+[dict(end, frame=2)], rows+[dict(end, frame=10**15)]]):
            x = wc.analyse([write(self.base / f"{i}.csv", data, 3)])
            self.assertEqual(x["status"], "ok" if i == 0 else "partial")
            self.assertEqual(x["runs"][0]["stall_candidates"], 0)
        self.assertEqual(x["runs"][0]["gap_frames"], 10**15 - 12)

    def test_overlapping_patterns_at_high_refresh_or_next_to_other_modes(self):
        fast = 8.333333
        x = self.run_rows(flight([fast]*105 + ([fast]*4+[14])*7 + [fast]*100, rate=120000)
                          + flight([16, 32]*54 + ([16]*4+[40])*7 + [16]*100, run=124)
                          + flight([16, 40, 40]*30, run=125)
                          + flight([16, 16, 40, 40]*30, run=126))
        self.assertEqual([w["stall_candidates"] for w in x["windows"]], [0, 0, 0, 0])
        self.assertEqual([[p["period_frames"] for p in w["patterns"]] for w in x["windows"]],
                         [[5], [2, 5], [3], [4]])

    def test_clock_rounding_legacy_only(self):
        records = flight([16]*10)
        records[4]["before_request_ns"] -= 4
        records[6]["present_return_ns"] += 1
        for v in (2, 3):
            rows = [dict(r, run_order=123) for r in records]
            x = wc.analyse([write(self.base / f"v{v}.csv", rows, v)])
            if v == 2:
                self.assertEqual(x["runs"][0]["active_intervals"], 10)
                self.assertEqual(x["runs"][0]["clock_rounding_adjusted"], 3)
            else:
                self.assertEqual(x["audit"]["issues"], {"inconsistent_time": 2, "inconsistent_phases": 1})


if __name__ == "__main__":
    unittest.main()
