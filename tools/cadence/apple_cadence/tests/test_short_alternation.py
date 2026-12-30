"""Analytic display clocks, deliberately independent of ticket preference and tick duration."""
import unittest

import diagnose
from cases import PRIVATE, analyze, make
from test_adaptive import run_lab
from test_evidence import raw
from test_experiments import retry
from test_flight import FLIGHT, flight
from test_phase import events

S, L = 12.501, 25.002
SEVEN = [S, L, S, L, S, L, S]


def tickets(intervals, switches=(), source=0, active=True):
    # Switch indices identify the first new admission. Its tick still has
    # the previous span. No assumption is made about the screen hardware.
    rows = flight(len(intervals), source, 2 if source == 5 else 0, active=active)
    for i, (row, timing) in enumerate(zip(rows, make(intervals))):
        row.update(timing)
        row.update(input_source=source, marker=2 if source == 5 else 0, clear_pair=1,
                   clock=4, camera_fix=1, use_rate=1, replaced=0, stale=0)
        if active:
            count = sum(i >= s for s in switches)
            high = count % 2 == 1
            row.update(flight_callbacks=i+1, flight_skipped=0, flight_changes=count,
                       flight_reason=1 if high else (2 if count else 0),
                       flight_pref_hz=120 if high else 60,
                       flight_tick_ms=8.334 if high != (i in switches) else 16.668)
    return rows


def read(rows):
    return analyze(raw(rows, FLIGHT), arc07=True)


class Observation(unittest.TestCase):
    def test_in_flight_anchor_and_delayed_tick_match(self):
        rows = tickets(SEVEN, (2,))
        r = read(rows)
        e, = events(r, "short_alternation")
        c, = events(r, "slot_switch")
        self.assertEqual((r["status"], e["left"], e["right"], e["end_right"]), ("ok", 1, 2, 8))
        self.assertEqual((e["alternation_n"], e["alternation_switch_n"], e["first_switch_attempt"]), (7, 1, 3))
        self.assertEqual((e["left_pref_hz"], e["slot_pref_hz"], e["alternation_pref_hz"]), (60, 60, "60 120 120 120 120 120 120"))
        self.assertEqual(list(map(float, e["alternation_example_ms"].split())), SEVEN)
        self.assertEqual(list(map(float, e["alternation_tick_ms"].split())), [16.668]*2 + [8.334]*5)
        self.assertAlmostEqual(e["alternation_ms"], 125.01, places=5)
        self.assertAlmostEqual(e["end_display_s"]-e["left_display_s"], .12501)
        self.assertEqual((c["left"], c["right"], c["slot_tick_ms"], c["first_matched_tick_right"]), (2, 3, 16.668, 4))
        self.assertEqual((c["old_after_callback_n"], c["first_old_after_callback"]), (2, 1))
        self.assertAlmostEqual(c["previous_p_ms"], S, places=5)
        self.assertAlmostEqual(c["previous_display_minus_callback_ms"], 25.998, places=5)
        self.assertAlmostEqual(e["display_s"]-c["switch_callback_s"], .025998)
        self.assertEqual((r["audit"]["bands_n"], r["audit"]["repeat_n"], r["audit"]["slot_cross_direct_n"]), (0, 0, 1))
        for text in (diagnose.text_report(r, 1), diagnose.markdown(r, 1)):
            self.assertIn("#2–#8", text)
            self.assertIn("前票 #2", text)
            self.assertIn("首个匹配跨度 #4", text)
            self.assertIn("无法据此推断系统刷新率或用户手感", text)
        self.assertNotIn("#2–#8", diagnose.text_report(r, 0))
        self.assertNotIn(str(PRIVATE), diagnose.json_text(r))

    def test_first_interval_switch_and_return_to_same_preference(self):
        for changes in ((1,), (1, 3)):
            r = read(tickets([L, S, L], changes))
            e, = events(r, "short_alternation")
            self.assertEqual((e["left_pref_hz"], e["slot_pref_hz"]), (60, 120))
            self.assertEqual((e["alternation_switch_n"], e["first_switch_attempt"]), (len(changes), 2))
            self.assertIsNone(events(r, "slot_switch")[0]["previous_p_ms"])

    def test_unavailable_preference_is_not_zero_switches(self):
        for data in (raw(tickets(SEVEN, active=False), FLIGHT), raw(tickets(SEVEN), ()), make(SEVEN)):
            r = analyze(data, arc07=True)
            e, = events(r, "short_alternation")
            self.assertNotIn("slot_pref_hz", e)
            self.assertNotIn("alternation_switch_n", e)
            self.assertIn("偏好不可核 1 组", diagnose.text_report(r, 0))
        rows = tickets(SEVEN)
        for row in rows[3:]:
            row["flight_reason"] = 5
        r = read(rows)
        e, = events(r, "short_alternation")
        self.assertEqual(e["alternation_switch_n"], 0)
        self.assertNotIn("first_switch_attempt", e)
        self.assertEqual(len(events(r, "slot_state")), 1)
        self.assertFalse(events(r, "slot_switch"))

    def test_reflight_and_ordinary_same_numbers_are_distinct(self):
        ordinary, replay = tickets(SEVEN, (2,)), tickets(SEVEN, (2,), 5)
        r = analyze(raw(ordinary, FLIGHT), raw(replay, FLIGHT), arc07=True)
        for kind in ("short_alternation", "slot_switch"):
            pair = events(r, kind)
            self.assertEqual([(e["input_source"], e["reflight_stage"]) for e in pair], [(0, None), (5, 2)])
            self.assertNotEqual(pair[0]["session"], pair[1]["session"])
        self.assertIn("重飞记录阶段 2 flight-v2/auto-link", diagnose.text_report(r, 2))
        for row in replay[2:]:
            row["marker"] = 5
        r = read(replay[:5])
        self.assertFalse(events(r, "short_alternation"))
        self.assertFalse(events(r, "slot_switch"))

    def test_lab_tickets_retain_their_origin_and_invalid_ones_offer_no_preference(self):
        rows = tickets(SEVEN, (2,))
        for row in rows:
            row["input_source"] = 3
            row.update({k.replace("flight_", "slot_"): v for k, v in row.items() if k.startswith("flight_")})
        r = run_lab(rows)
        for kind in ("short_alternation", "slot_switch"):
            e, = events(r, kind)
            self.assertEqual((e["input_source"], e["experiment"]), (3, "AS3/auto-link"))
        for row in rows:
            row["input_source"] = 0
        r = run_lab(rows)
        self.assertFalse(events(r, "slot_switch"))
        e, = events(r, "short_alternation")
        self.assertNotIn("alternation_switch_n", e)
        self.assertNotIn("slot_pref_hz", e)

    def test_examples_are_bounded_but_switch_count_uses_whole_series(self):
        r = read(tickets([S, L]*7, (12, 14)))
        e, = events(r, "short_alternation")
        self.assertEqual((e["alternation_n"], e["alternation_switch_n"], e["first_switch_attempt"]), (14, 2, 13))
        for key in ("alternation_example_ms", "alternation_pref_hz", "alternation_tick_ms"):
            self.assertEqual(len(e[key].split()), 9)
        self.assertEqual(e["alternation_pref_hz"].split(), ["60"]*9)
        self.assertIn("尝试 13", diagnose.text_report(r, 1))

    def test_presentations_survive_zero_sim_but_not_a_broken_ticket_chain(self):
        rows = tickets([L, S, L], (2,))
        for k in ("sim_s", "prior_tick", "tick", "blend", "x"):
            rows[2][k] = rows[1][k]
        r = read(rows)
        self.assertEqual(len(events(r, "short_alternation")), 1)
        self.assertEqual(len(events(r, "slot_switch")), 1)
        for row in rows[2:]:
            row["flight_changes"] += 2
        r = read(rows)
        self.assertTrue(events(r, "experiment_issue"))
        self.assertFalse(events(r, "short_alternation"))
        self.assertFalse(events(r, "slot_switch"))

    def test_maximal_chains_and_strict_bin_edges(self):
        r = read(tickets([S, L, S, S, L, S, 16.668, L, S, L]))
        self.assertEqual([(e["right"], e["end_right"]) for e in events(r, "short_alternation")],
                         [(2, 4), (5, 7), (9, 11)])
        for sign in (-1, 1):
            for a, b in ((S, L), (L, S)):
                for offset, n in ((.34999, 1), (.35, 0), (.35001, 0)):
                    r = read(tickets([a, b+sign*offset, a]))
                    self.assertEqual(len(events(r, "short_alternation")), n, (a, b, sign, offset))

    def test_normal_or_unrelated_cadences_do_not_trigger(self):
        for values in ([S, L], [S, S, S], [16.668]*12, [8.334]*12, [16.668, 8.334]*8,
                       [16.668, 12.501, 16.668], [12.501, 29.169]*6, [20.835, 29.169]*8):
            r = read(tickets(values, (1,)))
            self.assertFalse(events(r, "short_alternation"))
            self.assertFalse(any("nested_alternations" in e for e in r["events"]))

    def test_a_stable_three_step_train_is_reported_once_but_a_switch_stays_visible(self):
        for switches in ((), (29,)):
            r = read(tickets([S, L, S]*60, switches))
            band, = events(r, "bands")
            self.assertEqual(band["nested_alternations"], 60-len(switches))
            self.assertEqual((band["nested_first_right"], band["nested_end_right"]), (2, 181))
            self.assertEqual(len(events(r, "short_alternation")), len(switches))
            self.assertEqual((r["audit"]["bands_n"], r["audit"]["repeat_n"]), (1, 0))
            self.assertEqual((r["runs"][0]["motion_n"], r["runs"][0]["stall_n"]), (0, 0))


class Boundaries(unittest.TestCase):
    def test_no_bridge_around_zero_missing_or_retry(self):
        for edit in (dict(present_s=0.), dict(received=0), dict(present_cb_s=0), None):
            rows = tickets([S, L, S, L], (2,))
            if edit:
                rows[2].update(edit)
            else:
                retry(rows, 2)
            r = read(rows)
            self.assertFalse(events(r, "short_alternation"))
            for c in events(r, "slot_switch"):
                self.assertNotIn("switch_callback_s", c)
                self.assertNotIn("old_after_callback_n", c)
                self.assertNotIn("first_matched_tick_right", c)
            if not edit or "present_s" in edit:
                self.assertEqual(r["audit"]["bridges"], 1)

    def test_attempt_submission_session_segment_and_history_boundaries(self):
        for field in ("attempt", "submission", "session_ns", "segment", "dropped", "gpu_errors", "thermal",
                      "low_power", "reset", "history"):
            rows = tickets([S, L, S, L], (2,))
            for row in rows[2:]:
                row[field] += 1
            r = read(rows)
            self.assertFalse(events(r, "short_alternation"), field)
            self.assertFalse(events(r, "slot_switch"), field)
        rows = tickets([S, L, S, L], (2,))
        rows[2]["present_s"] = rows[1]["present_s"]
        self.assertFalse(events(read(rows), "short_alternation"))

    def test_old_ticket_and_matching_tick_search_stop_at_gaps(self):
        rows = tickets([S, L, S, L, S, L], (3,))
        rows[1]["present_s"] = rows[4]["present_s"] = 0.
        c, = events(read(rows), "slot_switch")
        self.assertEqual((c["old_after_callback_n"], c["first_old_after_callback"]), (1, 3))
        self.assertIsNone(c["previous_p_ms"])
        self.assertNotIn("first_matched_tick_right", c)
        rows = tickets([S, L, S, L], (1, 2))
        up, down = events(read(rows), "slot_switch")
        self.assertNotIn("first_matched_tick_right", up)
        self.assertEqual(down["first_matched_tick_right"], 4)
        self.assertLessEqual(down["old_after_callback_n"], 1)

    def test_before_equal_and_just_after_callback(self):
        for ns in (-100, 0, 10, 20, 30):
            rows = tickets([16.668, 65., 16.668], (2,))
            rows[2]["callback_s"] = rows[1]["present_s"] - ns*1.e-9
            c, = events(read(rows), "slot_switch")
            self.assertEqual(c["old_after_callback_n"], int(ns > 20), ns)
            self.assertAlmostEqual(c["previous_display_minus_callback_ms"], ns*1.e-6, places=5)

    def test_late_old_ticket_does_not_imply_alternation(self):
        rows = tickets([16.668, S, 16.668, 20.835], (3,))
        rows[3]["flight_tick_ms"] = 8.334
        r = read(rows)
        self.assertFalse(events(r, "short_alternation"))
        c, = events(r, "slot_switch")
        self.assertEqual(c["first_matched_tick_right"], c["right"])
        self.assertGreater(c["previous_display_minus_callback_ms"], 0.)
