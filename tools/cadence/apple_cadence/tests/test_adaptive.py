"""Synthetic B353 adaptive tickets. These cases do not model controller thresholds or timing gains."""
import unittest

from cases import FIELDS, PRIVATE, analyze, csv_bytes
import diagnose
from experiments import AL7, AS1
from test_experiments import leaves, profile, retry, slot_rows
from test_phase import events

SLOT = list(AS1._fields[:5])
POLICY = ["slot_pref_hz", "slot_changes", "slot_reason"]
HEAD = [*FIELDS, "replaced", "stale"]


def adaptive(mode=5, arm=None, n=80):
    rows = profile(n)
    record = leaves(arm)[0] if arm is not None else None
    for i,row in enumerate(rows):
        changes = int(i>=30)+int(i>=61)
        hz = 120 if changes==1 else 60
        # Allow preference to precede entry into fine ticks and to end before they stop.
        fine = 32 <= i <= 63
        skipped = min(32,max(0,i-31))
        row.update(slot_mode=mode, slot_tick_ms=8.33333333 if fine else 16.66666667,
                   slot_callbacks=i+1+skipped, slot_skipped=skipped, replaced=0, stale=0,
                   slot_hold_ms=16.16666667 if mode==4 and hz==120 and fine else 0,
                   slot_pref_hz=hz, slot_changes=changes, slot_reason=(0,1,2)[changes])
        if record:
            row.update({k:record[k] for k in AL7._fields})
    return rows


def run_lab(rows, options=None):
    if options is None:
        options = [*(AL7._fields if "ls_arm" in rows[0] else ()), *SLOT,
                   *(POLICY if "slot_pref_hz" in rows[0] else ())]
    return analyze(csv_bytes(rows,[*HEAD, *options, "use_rate", "another_future_value"]),arc07=True)


class Joint(unittest.TestCase):
    def test_link_min_both_and_both_adaptive_modes_support_A_or_L(self):
        for arm, leaf in ((1,"A"),(2,"L")):
            for mode, label in enumerate(("link","min","both","auto","auto-link"),1):
                rows = adaptive(mode,arm) if mode>=4 else slot_rows(mode)
                if mode<4:
                    for r,rec in zip(rows,leaves(arm)):
                        r.update({k:rec[k] for k in AL7._fields})
                report = run_lab(rows)
                self.assertEqual(report["status"],"ok")
                run, = report["runs"]
                expected = f"AL7/{leaf}+" + ("AS3/" if mode>=4 else "AS1/")+label
                self.assertEqual(run["experiment"],expected)
                self.assertEqual(run["ls_hit_n"],len(rows))
                self.assertEqual(run["experiment_pairs_n"],len(rows)-1)
                self.assertEqual(run["slot_skipped_delta"],rows[-1]["slot_skipped"])
                self.assertEqual("slot_switch_n" in run, mode>=4)
                self.assertIn(expected,diagnose.markdown(report,3))

    def test_strip_and_unlabelled_pilot_cannot_claim_a_joint_trial(self):
        for arm in (3,4):
            report = run_lab(adaptive(5,arm,n=7))
            self.assertEqual(report["audit"]["experiment_issues"],{"ls_slot_arm":8})
            self.assertNotIn("slot_switch_n",report["audit"])
        for edit in (dict(input_source=2),dict(clock=0,camera_fix=0),dict(input_source=1,route=10),
                     dict(route=1),dict(camera_fix=0),dict(clear_pair=0)):
            rows = adaptive(n=7)
            for r in rows:
                r.update(edit)
            self.assertEqual(run_lab(rows)["status"],"partial")

    def test_leaf_publication_and_ticket_counters_are_both_checked(self):
        for edit, code in ((dict(ls_publication=28),"ls_publication"),(dict(ls_pages=0),"ls_publication"),
                           (dict(ls_epoch=8),"ls_rebuild"),(dict(replaced=1),"slot_accounting")):
            rows = adaptive(5,1)
            for r in rows[30:]:
                r.update(edit)
            report = run_lab(rows)
            self.assertEqual(report["audit"]["experiment_issues"],{code:1})
            self.assertEqual(len(report["runs"]),2)
            self.assertEqual(report["audit"]["slot_switch_n"],1)
            self.assertEqual(report["audit"]["intervals"],79)

    def test_rejected_ticket_preserves_slot_but_clears_leaf_receipt(self):
        rows = adaptive(4,2)
        rejected = retry(rows,30)
        rejected.update(dict.fromkeys(AL7._fields,0))
        report = run_lab(rows)
        self.assertEqual(report["status"],"ok")
        first, second = events(report,"slot_switch")
        self.assertEqual((first["attempt"],first["right"],first["sim_s"],first["experiment"]),
                         (31,None,None,"AL7/L+AS3/auto"))
        self.assertEqual(first["attempt_event"],"no_drawable")
        self.assertNotIn("p_ms",first)
        self.assertNotIn("g_ms",first)
        self.assertEqual(second["slot_pref_hz"],60)
        run, = report["runs"]
        self.assertEqual((run["ls_hit_n"],run["bridges"],run["experiment_pairs_n"]),(80,1,78))
        self.assertEqual((run["slot_cross_direct_n"],run["slot_switch_n"]),(1,2))
        rejected["ls_primary"]=1
        self.assertIn("ls_unsubmitted",run_lab(rows)["audit"]["experiment_issues"])


class Adaptive(unittest.TestCase):
    def test_actual_intervals_are_partitioned_by_requested_preference(self):
        for mode, holds in ((4,29),(5,0)):
            rows = adaptive(mode)
            report = run_lab(rows)
            run, = report["runs"]
            self.assertEqual(report["status"],"ok")
            self.assertEqual((run["slot_pref_60_n"],run["slot_pref_120_n"],run["slot_hold_request_n"]),
                             (50,31,holds))
            self.assertEqual((run["slot_fine_tick_n"],run["slot_fine_at_120_n"]),(32,29))
            self.assertEqual((run["slot_60_direct_n"],run["slot_120_direct_n"],run["slot_cross_direct_n"]),
                             (48,30,2))
            self.assertEqual(run["intervals"],80)
            self.assertEqual(run["slot_120_g_n"],30)
            self.assertEqual(run["slot_60_matched_tick_n"],45)
            self.assertEqual(run["slot_120_matched_tick_n"],28)
            self.assertAlmostEqual(run["slot_120_matched_tick_p50_ms"],16.667,places=3)
            for key in ("p50","p95","s50","g50"):
                self.assertAlmostEqual(run[f"slot_120_{key}_ms"],16.667,places=3)
            self.assertAlmostEqual(run["slot_120_err_rms_ms"],0.,places=5)
            self.assertEqual((run["slot_switch_n"],run["slot_reason_1_n"],run["slot_reason_2_n"]),(2,1,1))
            changes=events(report,"slot_switch")
            self.assertEqual([(e["attempt"],e["previous_attempt"],e["slot_pref_hz"]) for e in changes],
                             [(31,30,120),(62,61,60)])
            self.assertEqual(changes[0]["slot_tick_ms"],16.66666667)
            for key in ("p_ms","s_ms","g_ms","t_ms"):
                self.assertAlmostEqual(changes[0][key],16.667,places=3)
            self.assertAlmostEqual(changes[0]["session_s"],rows[30]["elapsed_ms"]/1000.)
            self.assertIn("控制器",diagnose.markdown(report,2))
            self.assertIn("换档",diagnose.text_report(report,2))
            self.assertNotIn(str(PRIVATE),diagnose.json_text(report))
            first60, = [w for w in report["windows"] if w["window"]=="first60"]
            self.assertEqual(first60["slot_pref_120_n"],30)

    def test_bridge_is_not_spent_in_either_request_bucket(self):
        rows = adaptive()
        rows[30]["present_s"]=0
        report=run_lab(rows)
        run,=report["runs"]
        self.assertNotIn("p_ms",events(report,"slot_switch")[0])
        self.assertEqual(run["bridges"],1)
        self.assertEqual(run["slot_cross_direct_n"],1)
        self.assertEqual(run["slot_switch_n"],2)
        self.assertEqual(run["slot_60_direct_n"]+run["slot_120_direct_n"],77)
        rows[30].update(received=0)
        report=run_lab(rows)
        self.assertEqual(report["audit"]["slot_switch_n"],1)
        self.assertEqual(report["audit"]["bridges"],0)

    def test_adaptive_header_requires_complete_tails_with_no_backfill_from_mode(self):
        for opt in (SLOT, POLICY, [*SLOT,*reversed(POLICY)], [*SLOT,*POLICY[:-1]], [*SLOT,*POLICY,"aq_mode"],
                    [*SLOT,*POLICY,"ls_arm"]):
            report=run_lab(adaptive(n=6),opt)
            self.assertEqual(report["status"],"partial")
            self.assertNotIn("slot_switch_n",report["audit"])
            self.assertEqual(report["audit"]["intervals"],6)
        self.assertEqual(run_lab(slot_rows(),[*SLOT,*POLICY])["status"],"partial")

    def test_current_ticket_and_request_determine_hold_including_shift_boundaries(self):
        for tick, hold in ((7.,0),(7.0001,16.16666667),(9.9999,16.16666667),
                           (10.,0),(12.5,0),(14.667,0),(16.667,0)):
            rows=adaptive(4)
            rows[40].update(slot_tick_ms=tick,slot_hold_ms=hold)
            run,=run_lab(rows)["runs"]
            self.assertEqual(run["slot_middle_tick_n"],int(10.<=tick<14.667))
        for mode,index,hold in ((4,30,16.16666667),(4,40,0),(4,62,16.16666667),(5,40,16.16666667)):
            rows=adaptive(mode)
            rows[index].update(slot_hold_ms=hold)
            self.assertEqual(run_lab(rows)["audit"]["experiment_issues"],{"slot_ms":1})

    def test_bad_policies_cannot_be_counted_as_changes(self):
        for edit in (dict(slot_pref_hz=0),dict(slot_pref_hz=60),dict(slot_reason=3),
                     dict(slot_reason="1.0"),dict(slot_changes=0),dict(slot_changes=101),
                     dict(slot_mode=1),dict(slot_reason=8),dict(slot_pref_hz="1.2e2")):
            rows=adaptive()
            rows[30].update(edit)
            report=run_lab(rows)
            self.assertEqual(report["status"],"partial")
            self.assertEqual(report["audit"]["slot_switch_n"],1)
        rows=adaptive()
        rows[0].update(slot_pref_hz=120,slot_changes=1,slot_reason=1)
        self.assertEqual(run_lab(rows)["audit"]["experiment_issues"],{"slot_policy":1})

    def test_suppressed_or_bad_transitions_are_not_events(self):
        for issue in ("reason_only","skipped_change","not_submitted"):
            rows=adaptive()
            for r in rows[72:]:
                if issue=="reason_only":
                    r.update(slot_reason=4)
                else:
                    r.update(slot_changes=5 if issue=="skipped_change" else 3,slot_pref_hz=120,slot_reason=1)
            if issue=="not_submitted":
                retry(rows,71)
            report=run_lab(rows)
            self.assertEqual(report["audit"]["experiment_issues"],{"slot_transition":1})
            self.assertEqual(report["audit"]["slot_switch_n"],2)

    def test_same_header_recoverable_guard_changes_state_without_switch(self):
        # A batch of ready feedback can end a cooldown and promote in one update.
        # An older producer can also repeat the previous reason until the next switch.
        for guard in (5,6,7):
            rows=adaptive()
            for i in range(4,15):
                rows[i]["slot_reason"]=guard
            for r in rows[61:72]:
                r["slot_reason"]=guard
            for r in rows[72:]:
                r.update(slot_pref_hz=120,slot_changes=3,slot_reason=1)
            report=run_lab(rows)
            self.assertEqual(report["status"],"ok")
            self.assertEqual([e["slot_reason"] for e in events(report,"slot_state")],[guard,0])
            self.assertEqual(report["audit"]["slot_switch_n"],3)
            self.assertEqual(report["runs"][0][f"slot_state_reason_{guard}_n"],1)
            self.assertEqual(report["runs"][0][f"slot_reason_{guard}_n"],1)

    def test_new_segment_partial_prefix_and_cooling_have_no_inferred_change(self):
        for edit in (dict(thermal=2),dict(segment=2),dict(low_power=1)):
            rows=adaptive()
            for r in rows[30:]:
                r.update(edit)
            report=run_lab(rows)
            self.assertEqual(report["audit"]["slot_switch_n"],1)
            self.assertEqual(report["runs"][1]["slot_changes_first"],1)
            self.assertEqual(run_lab(rows[31:])["audit"]["slot_switch_n"],1)

    def test_first_admission_cannot_already_have_updated_policy(self):
        rows=adaptive(n=8)
        rows[0].update(slot_callbacks=2,slot_skipped=1,slot_reason=5)
        self.assertEqual(run_lab(rows)["audit"]["experiment_issues"],{"slot_policy":1})
        rows[0].update(slot_pref_hz=120,slot_reason=1,slot_changes=1)
        self.assertEqual(run_lab(rows)["audit"]["experiment_issues"],{"slot_policy":1})

    def test_native_interruptions_remain_named_and_cannot_bridge_a_segment(self):
        for label in ("aq_changed_before_step","nora_interrupted"):
            rows=adaptive(n=10)
            retry(rows,4).update(event=label)
            report=run_lab(rows)
            self.assertEqual(report["audit"]["non_submission"],{label:1})
            self.assertEqual(report["audit"]["boundaries"],{"lifecycle":1})
            self.assertEqual(report["audit"]["bridges"],0)
            self.assertEqual(report["status"],"partial")
            self.assertIn(label,diagnose.markdown(report,0))

    def test_timer_and_interrupted_end_are_unambiguous(self):
        rows=adaptive()
        rows[0].update(dict.fromkeys([*SLOT,*POLICY],0))
        rows[0].update(target_s=0,callback_s=0)
        retry(rows,80).update(event="nora_interrupted")
        report=run_lab(rows)
        self.assertEqual(report["runs"][0]["experiment"],"AS3/timer")
        self.assertNotIn("slot_pref_60_n",report["runs"][0])
        self.assertEqual(report["audit"]["non_submission"],{"nora_interrupted":1})
        rows[0].update(slot_pref_hz=60)
        self.assertIn("slot_timer",run_lab(rows)["audit"]["experiment_issues"])
