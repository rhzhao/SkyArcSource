"""Synthetic launches for the opt-in proof. No capture, package or device required."""
import contextlib
from datetime import datetime, timezone, timedelta
import io
import json
from pathlib import Path
import tempfile
import unittest

import diagnose
from cases import PRIVATE, csv_bytes
from flight_policy import Evidence, PLAN
from test_experiments import retry
from test_flight import FLIGHT, STAGES, flight


def fixture(run, mode="normal", period="1", build="372"):
    named = mode == "refcap"
    stages = STAGES if named else {0: int(period)}
    n = 30 if named else 68
    rows = flight(n*len(stages)-1, source_id=5 if named else 0)
    fresh = flight(n-1)
    for i, (marker, p) in enumerate(stages.items()):
        for j, r in enumerate(rows[i*n:(i+1)*n]):
            r.update(build=build, skyarc_v2="0.10.93", segment=2*i+1, marker=marker, period=p)
            r.update({k: fresh[j][k] if p in (0, 1) and j else 0 for k in FLIGHT})
            if not j:
                r.update(callback_s=0, target_s=0)
    start = datetime.fromtimestamp(PRIVATE/1e9, timezone.utc)
    meta = dict(run=run, mode=mode, ring="flight-v2", build=build, period="0" if named else period,
                before=dict(version="0.10.93", installedBuild=build), ok=False,
                started=start.isoformat(), completed=(start+timedelta(seconds=50)).isoformat(),
                args=["--fly", "--quality", "1", "--period", period])
    log = [f"SkyArc A1 AutoLink build={build} key=1 mode=auto schema=flight-v2",
           f"SkyArc A1 FlightPolicy build={build} periods=day,dusk schema=flight-v2"]
    if named:
        meta.update(args=["--quality", "1", "--scene-display-link", "--check-reflight",
                          "--capture-reflight", run], sealed=[[str(len(rows)), "0"]])
        log += ["SkyArc reflight PASS aircraft=Arc07 stages=25 ms=46000 completed=350 presented=340 errors=0",
                f"SkyArc reflight captured run={run}",
                f"SkyArc cadence sealed attempts={len(rows)} dropped=0"]
    return meta, log, rows


class FlightPolicy(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)/"local-test"
        (self.root/"data").mkdir(parents=True)
        self.file = self.root/"data/cadence.csv"
        self.prepare()

    def prepare(self, **options):
        self.meta, self.log, self.rows = fixture(self.root.name, **options)

    def write(self, header=Evidence.header):
        (self.root/"run.json").write_text(json.dumps(self.meta))
        (self.root/"console.log").write_text("\n".join(self.log))
        self.file.write_bytes(csv_bytes(self.rows, header))

    def check(self, header=Evidence.header):
        self.write(header)
        return diagnose.analyze([self.file], arc07=True, flight_run=self.root)

    def test_strict_normal_and_no_authority_leak(self):
        for build in ("372", "373"):
            self.prepare(build=build)
            self.log += ["SkyArc A1 AutoLink attached arm=AutoLink preferred=60 skipped=0",
                         "SkyArc A1 AutoLink recovery remaining=42"]
            report = self.check()
            policy = report["audit"]["flight_policy"]
            self.assertEqual((policy["build"], policy["mode"], policy["dusk_active"]),
                             (int(build), "normal", 67))
            self.assertGreater(policy["dusk_fine_at_120"], 0)
            self.assertEqual(report["audit"]["slot_switch_n"], 2)
            raw = diagnose.analyze([self.file], arc07=True)
            self.assertNotIn("flight_policy", raw["audit"])
            self.assertEqual(raw["audit"]["experiment_issues"], {"flight_profile": 67})
            for text in (json.dumps(report), diagnose.markdown(report, 1), diagnose.text_report(report, 1)):
                self.assertNotIn(self.root.name, text)
                self.assertNotIn(str(PRIVATE), text)

    def test_standard_reflight_and_control_periods(self):
        for period in ("0", "2", "3"):
            self.prepare(period=period)
            audit = self.check()["audit"]
            self.assertEqual(audit["flight_policy"]["dusk_active"], 0)
            self.assertEqual(audit["sessions"][0]["flight"]["active_n"], 67 if period == "0" else 0)
        self.prepare(mode="refcap")
        self.log[2:2] = [f"SkyArc reflight begin stage={i} action={a} completed=1 presented=0"
                         for i, a in enumerate(PLAN, 1)]
        report = self.check()
        audit = report["audit"]
        self.assertEqual(audit["flight_policy"]["dusk_active"], 58)
        self.assertEqual(list(dict.fromkeys(r["reflight_stage"] for r in report["runs"])), list(STAGES))
        self.assertEqual(audit["sessions"][0]["reflight"]["active_by_stage"],
                         {m: 29 if p in (0, 1) else 0 for m, p in STAGES.items()})
        self.assertIn("25 步", diagnose.markdown(report, 1))
        self.log[4] = self.log[4].replace("Pause", "Period(1)")
        self.assertRaises(diagnose.InputIssue, self.check)

    def test_requires_exact_receipts_and_allowlisted_build(self):
        for build in ("368", "371", "374"):
            self.prepare(build=build)
            self.assertRaises(diagnose.InputIssue, self.check)
        self.prepare()
        auto, policy = self.log
        for log in ([auto], [policy], [policy, auto], [auto, auto, policy], [auto, policy, policy],
                    [auto, policy+" extra"], [auto, policy.replace("372", "373")],
                    [auto.replace("key=1", "key=0"), policy],
                    [auto, policy, "SkyArc A1 DuskAudit build=372 stages=11 schema=flight-v2"],
                    [auto, policy, "SkyArc DuskLink build=372 requested=1 enabled=1"],
                    [auto, policy, "SkyArc A1 AutoLink inactive reason=recorder"],
                    [auto, policy, "SkyArc A1 AutoLink timeout arm=AutoLink preferred=60 skipped=0"],
                    [auto, policy, "Metal submission error"]):
            self.log = log
            self.assertRaises(diagnose.InputIssue, self.check)

    def test_run_scope_session_and_args(self):
        for change in (dict(run="other"), dict(mode="nora"), dict(ring="rate-v2"),
                       dict(overrides={}), dict(dusk_autolink="1"), dict(period="2"),
                       dict(started="2020-01-01"), dict(completed="2020-01-01T00:00:00+00:00"),
                       dict(before={"version": "0.10.92"}), dict(after={"version": "0.10.91"}),
                       dict(before={"version": "0.10.93", "installedBuild": "371"}),
                       dict(args=self.meta["args"]+["--duo", "nora"])):
            self.prepare()
            self.meta.update(change)
            self.assertRaises(diagnose.InputIssue, self.check)
        self.prepare()
        for r in self.rows:
            r["session_ns"] -= 60_000_000_000
        self.assertRaises(diagnose.InputIssue, self.check)
        for paths, arc07 in (([self.file], False), ([self.file, self.file], True), ([self.root], True)):
            self.assertRaises(diagnose.InputIssue, diagnose.analyze, paths, arc07, flight_run=self.root)

    def test_exact_header_and_profile(self):
        for name in [*FLIGHT, "input_source", "use_rate", "replaced", "agl"]:
            self.assertRaises(diagnose.InputIssue, self.check, [k for k in Evidence.header if k != name])
        self.assertRaises(diagnose.InputIssue, self.check, Evidence.header+["slot_mode"])
        for field, value in (("input_source", "00"), ("input_source", 4), ("marker", 22),
                             ("aircraft", 8), ("route", 15), ("view", 1), ("weather", 1), ("period", 0),
                             ("period", "01"), ("flight_changes", "00"), ("flight_pref_hz", "060"),
                             ("clock", 0), ("camera_fix", 0), ("out_w", 0), ("rt", 0), ("t2", 0),
                             ("session_ns", PRIVATE+1), ("skyarc_v2", "0.10.92"), ("build", "371"),
                             ("attempt", 4), ("submission", 8), ("dropped", 1), ("received", 0),
                             ("completed", 0), ("gpu_errors", 1), ("flight_mode", 4), ("flight_hold_ms", 1),
                             ("flight_tick_ms", ""), ("use_rate", ""), ("flight_callbacks", 12)):
            with self.subTest(field=field, value=value):
                prev = self.rows[4][field]
                self.rows[4][field] = value
                self.assertRaises(diagnose.InputIssue, self.check)
                self.rows[4][field] = prev

    def test_refuses_mislabelled_or_unsealed_reflight(self):
        self.prepare(mode="refcap")
        log = self.log
        for change in (log[:-1], log+[log[-1]], [*log[:2], *reversed(log[2:])],
                       [*log[:2], log[2].replace("25", "11"), *log[-2:]],
                       [*log[:3], "SkyArc reflight captured run=other", log[-1]],
                       [*log[:-1], log[-1].replace("330", "329")]):
            self.log = change
            self.assertRaises(diagnose.InputIssue, self.check)
        self.log = log
        self.meta["args"].append("--reflight-dusk")
        self.assertRaises(diagnose.InputIssue, self.check)
        self.meta["args"].pop()
        self.meta["sealed"] = [["329", "0"]]
        self.assertRaises(diagnose.InputIssue, self.check)

    def test_reflight_requires_every_marker_cold_entry_and_coverage(self):
        for fault in ("scope", "cold", "same_segment", "missing_stage", "zero", "night", "inactive"):
            self.prepare(mode="refcap")
            dusk = [r for r in self.rows if r["marker"] == 22]
            if fault == "scope":
                dusk[3]["input_source"] = 0
            if fault == "cold":
                dusk[0].update({k: dusk[1][k] for k in FLIGHT})
                dusk[0].update(callback_s=dusk[1]["callback_s"]-.016, target_s=dusk[1]["target_s"]-.016,
                               flight_reason=7)
            if fault == "same_segment":
                dusk[0]["segment"] -= 2
            if fault == "missing_stage":
                for r in dusk:
                    r["marker"] = 24
            if fault == "zero":
                for r in dusk[:4]:
                    r["present_s"] = 0
            if fault == "night":
                next(r for r in self.rows if r["marker"] == 17 and r["callback_s"]).update(
                    {k: dusk[1][k] for k in FLIGHT})
            if fault == "inactive":
                for r in dusk:
                    r.update(dict.fromkeys(FLIGHT, 0))
            with self.subTest(fault=fault):
                self.assertRaises(diagnose.InputIssue, self.check)

    def test_retry_guard_and_power_cut(self):
        r = retry(self.rows, 1)
        r.update(event="slot_before_step", period=0, aircraft=0, received=0, completed=0)
        self.rows[10]["thermal"] = 2
        audit = self.check()["audit"]
        self.assertEqual(audit["sessions"][0]["flight"]["first_active_event"], "slot_before_step")
        self.assertEqual(audit["boundaries"]["power"], 2)
        self.assertTrue(audit["flight_policy"]["thermal_or_power_hold"])
        r["marker"] = 22
        self.assertRaises(diagnose.InputIssue, self.check)

    def test_cli_rejects_invalid_evidence_without_disclosing_input(self):
        self.write()
        args = [str(self.file), "--arc07", "--flight-run", str(self.root), "--json"]
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(diagnose.main(args), 0)
            self.assertIn("flight_policy", json.loads(out.getvalue())["audit"])
        for text in ("{", '{"run":"private","run":"other"}'):
            (self.root/"run.json").write_text(text)
            with contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()) as err:
                self.assertEqual(diagnose.main(args), 2)
                self.assertFalse(out.getvalue())
                self.assertNotIn("private", err.getvalue())
                self.assertNotIn(str(self.root), err.getvalue())

    def test_rejects_detached_links_repeated_header_and_torn_tail(self):
        self.write()
        raw = self.file.read_bytes()
        for bad in (raw[:-1], raw+raw.splitlines(keepends=True)[0], raw+raw.splitlines(keepends=True)[-1]):
            self.file.write_bytes(bad)
            self.assertRaises(diagnose.InputIssue, diagnose.analyze, [self.file], True, flight_run=self.root)
        self.file.write_bytes(raw)
        other = self.file.rename(self.root/"other.csv")
        self.assertRaises(diagnose.InputIssue, diagnose.analyze, [other], True, flight_run=self.root)
        self.file.symlink_to(other)
        self.assertRaises(diagnose.InputIssue, diagnose.analyze, [self.file], True, flight_run=self.root)
