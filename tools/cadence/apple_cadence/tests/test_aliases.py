"""A damaged source token never proves provenance or displaces native evidence."""
import itertools
import unittest

import diagnose
from cases import PRIVATE, analyze, source
from intake import InputIssue
from test_as7 import read_file
from test_evidence import raw
from test_flight import FLIGHT, flight


RATE = "snapshot/rate-v2/frames-v2-0.csv"
RING = "snapshot/flight-v2/frames-v2-0.csv"
REPLAY = "snapshot/SkyReflight/run/cadence.csv"


def layout(row, token):
    return dict(row, event="layout_drawable", submission=0, input_source=token, marker=0, live=0,
                aircraft=0, clock=0, camera_fix=0, received=0, completed=0)


class AliasProof(unittest.TestCase):
    def no_injection(self, trusted, extra):
        """Only raw input and unattributed counters may change for a rejected token."""
        expected = analyze(*(raw(x, FLIGHT) for x in trusted), arc07=True)
        for parts in itertools.permutations([*trusted[:-1], trusted[-1] + [extra]]):
            result = analyze(*(raw(x, FLIGHT) for x in parts), arc07=True)
            for k in ("runs", "windows", "events", "associations"):
                self.assertEqual(expected[k], result[k], k)
            a = result["audit"]
            for k in ("sessions", "submitted", "conflicts", "reused_submissions", "experiment_issues"):
                self.assertEqual(a[k], expected["audit"][k], k)
            self.assertEqual((a["unattributed"]["rows"], a["unattributed"]["submitted"]), (1, 1))

    def test_conflicting_attempt_reserves_every_claim_even_with_a_surviving_witness(self):
        rows = flight(16)
        # A third copy arrives after the conflict. No copy can free its number.
        for sub in (10, 40, 41):
            with self.subTest(sub=sub):
                self.no_injection([rows[:16], [dict(rows[9], submission=40)],
                                   [dict(rows[9], submission=41), rows[3]]],
                                  dict(rows[16], input_source="00", submission=sub))

    def test_one_file_cannot_borrow_another_files_witness(self):
        rows = flight(16)
        self.no_injection([rows[:16], [dict(rows[0], sim_s=9.)]], dict(rows[16], input_source="00"))

    def test_reused_submission_is_neither_a_witness_nor_available(self):
        rows = flight(17)
        duplicate = dict(rows[16], submission=8)
        self.no_injection([rows[:16], [duplicate]], dict(rows[17], input_source="00"))
        self.no_injection([rows[:16], [duplicate, rows[3]]], dict(rows[17], input_source="00", submission=8))

    def test_conflicts_elsewhere_do_not_invalidate_a_surviving_local_witness(self):
        rows = flight(16)
        other = [dict(rows[0], sim_s=9.), rows[3], dict(rows[16], input_source="00")]
        r = analyze(raw(rows[:16], FLIGHT), raw(other, FLIGHT))
        a = r["audit"]
        self.assertEqual((a["conflicts"], a["submitted"], a["experiment_issues"]), (1, 16, {"source": 1}))
        self.assertNotIn("unattributed", a)

    def test_a_rejected_copy_does_not_compete_with_a_witnessed_alias(self):
        rows = flight(15)
        rows[7]["input_source"] = "00"
        lost = dict(rows[0], sim_s=9.)
        self.no_injection([rows, [lost]], dict(rows[7], sim_s=10.))

    def test_quarantine_is_local_to_the_writer(self):
        ordinary, replay = flight(15), flight(15, 5, 2)
        ordinary.append(dict(ordinary[9], sim_s=9.))
        replay[9]["input_source"] = "05"
        a = analyze(raw(ordinary, FLIGHT), raw(replay, FLIGHT))["audit"]
        self.assertEqual((a["conflicts"], a["experiment_issues"]), (1, {"source": 1}))
        self.assertEqual([s["submitted"] for s in a["sessions"]], [15, 16])
        self.assertNotIn("unattributed", a)

    def test_repeated_snapshots_keep_the_same_timing_and_single_issue(self):
        for src, marker, token, tail in ((0, 0, "00", FLIGHT), (5, 2, "05", FLIGHT), (5, 2, "05", ())):
            rows = flight(15, src, marker)
            rows[7]["input_source"] = token
            part = raw(rows, tail)
            expected = analyze(part)
            for pieces, duplicates in (((part, part), 16), ((part, raw(rows[5:9], tail), part), 20)):
                result = analyze(*pieces)
                for k in ("runs", "windows", "events", "associations"):
                    self.assertEqual(result[k], expected[k], k)
                a = result["audit"]
                self.assertEqual(a["sessions"], expected["audit"]["sessions"])
                self.assertEqual((a["missing_attempts"], a["duplicates"]), (0, duplicates))
                self.assertEqual(a["experiment_issues"], {"source": 1})
                self.assertNotIn("unattributed", a)

    def test_distinct_aliases_do_not_collapse_or_replace_each_other(self):
        rows = flight(16)
        alias = dict(rows[-1], input_source="00")
        for change in (dict(sim_s=9.), dict(input_source="+0"), dict(attempt=18), dict(submission=18)):
            a = analyze(raw(rows[:-1]+[alias], FLIGHT), raw([rows[2], dict(alias, **change)], FLIGHT))["audit"]
            self.assertEqual((a["submitted"], a["unattributed"]["rows"]), (16, 2))
            self.assertEqual(a["experiment_issues"], {})


class NamedSources(unittest.TestCase):
    def test_noncanonical_zero_is_not_a_default_layout(self):
        for token in ("00", "+0", " 0 ", "0_0", "-0"):
            lay = layout(flight(4)[1], token)
            u = analyze(raw([lay]))["audit"]["unattributed"]
            self.assertEqual((u["default_layout"], u["non_submission"]), (0, {"layout_drawable": 1}))
            with self.assertRaises(InputIssue):
                read_file(RATE, raw([lay]))

    def test_rate_requires_literal_zero_and_layout_only_native_slots_still_work(self):
        for token in ("00", "+0", " 0 ", "0_0", "-0"):
            rows = flight(6)
            rows[4]["input_source"] = token
            with self.assertRaises(InputIssue):
                read_file(RATE, raw(rows))
        for path, tail in ((RATE, ()), (RING, FLIGHT)):
            a = read_file(path, raw([layout(flight(4)[1], "0")], tail))["audit"]
            self.assertEqual(a["non_submission"], {"layout_drawable": 1})
            self.assertNotIn("unattributed", a)

    def test_standard_paths_require_a_witness_in_that_file_and_session(self):
        for path, tail, src, marker, token in ((RING, FLIGHT, 0, 0, "00"), (REPLAY, (), 5, 2, "05"),
                                               (REPLAY, FLIGHT, 5, 2, "05")):
            rows = flight(10, src, marker)
            bad = [dict(r, input_source=token) for r in rows]
            for parts in (bad, bad+[dict(rows[-1], session_ns=PRIVATE+1)]):
                with self.subTest(path=path), self.assertRaises(InputIssue):
                    read_file(path, raw(parts, tail))
            rows[4]["input_source"] = token
            result = read_file(path, raw(rows, tail))
            a = result["audit"]
            self.assertEqual((result["status"], a["submitted"], a["experiment_issues"]), ("partial", 11, {"source": 1}))
            self.assertNotIn("unattributed", a)

    def test_another_slot_cannot_validate_a_file_with_only_aliases(self):
        rows = flight(10)
        files = {RING: raw(rows[:6], FLIGHT),
                 RING.replace("-0.csv", "-1.csv"): raw([dict(r, input_source="00") for r in rows[6:]], FLIGHT)}
        for order in itertools.permutations(files):
            with source(files), self.assertRaises(InputIssue):
                diagnose.analyze(order, arc07=True)
