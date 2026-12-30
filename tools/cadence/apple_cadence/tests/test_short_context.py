"""Display phasing, overlaps and evidence limits on synthetic Apple records."""
import unittest

import diagnose
from cases import analyze
from test_evidence import raw
from test_experiments import retry
from test_flight import FLIGHT
from test_phase import events
from test_short_alternation import L, S, SEVEN, read, tickets


class StableTrain(unittest.TestCase):
    def assert_folded(self, values, width, count):
        r = read(tickets(values))
        band, = events(r, "bands")
        self.assertEqual((band["band_steps"], band.get("nested_alternations")), (width, count))
        self.assertFalse(events(r, "short_alternation"))
        return band

    def test_one_near_miss_breaks_only_the_affected_span(self):
        for pattern, copies, index, count in (([S, L, S], 60, 90, 59), ([L, S], 20, 21, 2)):
            values = pattern*copies
            values[index] += .359
            self.assert_folded(values, len(pattern), count)

    def test_all_measured_phases_at_the_ends_of_a_longer_pattern(self):
        for pattern in ([L, S, L, S, S], [S, L, S, L, S], [L, S, L, S, L, L]):
            self.assert_folded(pattern*18, len(pattern), 18)

    def test_mixed_patterns_and_first_partial_reference(self):
        for pattern in ([S, L, S, 16.668], [L, S, L, 16.668], [L, S, L, S, 8.334]):
            b = self.assert_folded(pattern*20, len(pattern), 20)
            self.assertEqual((b["nested_first_right"], b["nested_end_right"]), (2, 20*len(pattern)))
        r = read(tickets([S, L, S, 16.668]*20, (1, 77)))
        b, = events(r, "bands")
        self.assertEqual((b["right"], b["end_right"], b["nested_alternations"]), (11, 79, 18))
        self.assertEqual([g["right"] for g in events(r, "short_alternation")], [2, 78])

    def test_outside_phase_or_wrong_third_level_remains_visible(self):
        values = [S, L, S, 16.668]*20
        values[3] = 8.334
        r = read(tickets(values))
        g, = events(r, "short_alternation")
        self.assertEqual((g["right"], g["end_right"]), (2, 4))
        # All short values fit the strict bin, but the odd sample differs
        # from its own stable phase by 0.6 ms. Keep this occurrence visible.
        values = [S-.3, L, S-.3]*40
        values[60] = S+.3
        r = read(tickets(values))
        g, = events(r, "short_alternation")
        b, = events(r, "bands")
        self.assertEqual((g["right"], g["end_right"], b["nested_alternations"]), (62, 64, 39))

    def test_phase_matching_does_not_parse_rounded_display_values(self):
        for offset, count in ((.34999, 20), (.35000, None)):
            b = self.assert_folded([S, L+offset, S]*20, 3, count)
            self.assertEqual(b["band_pattern_ms"], "25.352 12.501 12.501")

    def test_nested_unknown_and_single_group_totals_are_separate(self):
        for active, count in ((False, 30), (True, 0)):
            r = read(tickets([S, L, S]*30, active=active))
            line, = diagnose.display_notes(r, 0)
            self.assertIn("单列 0 组", line)
            self.assertIn(f"稳定节奏另含 30 组，其中偏好不可核 {count} 组", line)


class SwitchExamples(unittest.TestCase):
    P = [16.668]*3 + [S, L, S, L] + [16.668]*4

    def test_overlapping_callback_even_if_the_switch_is_after_the_group(self):
        for change in (8, 9):
            r = read(tickets(self.P, (1, change)))
            g, = events(r, "short_alternation")
            self.assertEqual(g["alternation_switch_n"], 0)
            for text in (diagnose.markdown(r, 1), diagnose.text_report(r, 1)):
                self.assertIn("回调后仍有 #5–#8 串中旧票呈现", text)
                self.assertIn(f"尝试 {change+1}，#{change+1} 票据偏好", text)

    def test_left_anchor_is_context_not_an_internal_change(self):
        r = read(tickets(self.P, (1, 3)))
        g, = events(r, "short_alternation")
        self.assertEqual(g["alternation_switch_n"], 0)
        self.assertIn("#5–#8 左锚已用新偏好", diagnose.display_notes(r, 1)[-1])

    def test_later_old_ticket_is_not_a_link_without_actual_overlap(self):
        r = read(tickets(self.P, (1, 11)))
        c = events(r, "slot_switch")[-1]
        self.assertEqual(c["first_old_after_callback"], 9)
        self.assertNotIn("串中旧票", diagnose.display_notes(r, 2)[-1])

    def test_all_internal_changes_precede_unrelated_ones_even_with_retries(self):
        for skip in (0, 1):
            rows = tickets([16.668]*2 + [S, L, S, L, S], (1, 3, 5))
            if skip:
                retry(rows, 1)
            r = read(rows)
            lines = diagnose.display_notes(r, 2)[-2:]
            for line, attempt in zip(lines, (4, 6)):
                self.assertIn("串内换档", line)
                self.assertIn(f"尝试 {attempt}，#{attempt-skip} 票据偏好", line)
            self.assertNotIn("串内换档", diagnose.display_notes(r, 0)[-1])

    def test_single_group_multiple_contexts_priority(self):
        r = read(tickets(self.P, (1, 3, 5, 8)))
        contexts = diagnose.display_notes(r, 3)[-3:]
        for line, label in zip(contexts, ("串内换档", "串中旧票", "左锚已用新偏好")):
            self.assertIn(label, line)

    def test_no_cross_session_link_even_at_identical_submission_numbers(self):
        ordinary = tickets([16.668]*len(self.P), (1, 5))
        replay = tickets(self.P, (1, 8), 5)
        r = analyze(raw(ordinary, FLIGHT), raw(replay, FLIGHT), arc07=True)
        line = diagnose.display_notes(r, 1)[-1]
        self.assertIn("重飞记录阶段 2", line)
        self.assertIn("串中旧票", line)
        self.assertIn("尝试 9", line)

    def test_example_prefix_and_full_count_are_explicit(self):
        r = read(tickets([S, L]*7, (12, 14)))
        for text in (diagnose.text_report(r, 1), diagnose.markdown(r, 1)):
            self.assertIn("P 前 9 拍示例", text)
            self.assertIn("右端前 9 拍偏好", text)
            self.assertIn("全串换档 2 次，首个换档尝试 13", text)

    def test_invalid_reflight_label_agrees_with_run(self):
        rows = tickets(SEVEN, source=5, active=False)
        for row in rows:
            row["marker"] = 99
        r = read(rows)
        g, = events(r, "short_alternation")
        self.assertIsNone(g["reflight_stage"])
        self.assertIn("阶段待核（回执待核）", r["runs"][0]["input_label"])
        self.assertIn(r["runs"][0]["input_label"], diagnose.display_notes(r, 1)[-1])


class LateTicketCount(unittest.TestCase):
    def test_direct_left_pair_can_still_be_a_lower_bound(self):
        for gap in ("zero", "missing", "retry", "segment", "prefix"):
            rows = tickets([16.668]*6, (4,))
            if gap == "zero":
                rows[1]["present_s"] = 0.
            elif gap == "missing":
                rows[1]["received"] = 0
            elif gap == "retry":
                retry(rows, 1)
            elif gap == "segment":
                for row in rows[2:]:
                    row["segment"] += 1
            else:
                rows = rows[2:]
            r = read(rows)
            c, = events(r, "slot_switch")
            self.assertEqual(c["old_after_callback_n"], 2)
            self.assertTrue(c["old_after_callback_truncated"])
            self.assertAlmostEqual(c["previous_p_ms"], 16.668, places=4)
            self.assertIn("至少 2 张", diagnose.display_notes(r, 1)[-1])

    def test_complete_start_and_observed_cutoff_are_not_truncated(self):
        for switch in (2, 4):
            r = read(tickets([16.668]*6, (switch,)))
            c, = events(r, "slot_switch")
            self.assertFalse(c["old_after_callback_truncated"])
            self.assertNotIn("至少 2 张", diagnose.display_notes(r, 1)[-1])
