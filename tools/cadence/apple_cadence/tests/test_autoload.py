"""Experiment-only AutoLoad. Older lab and ordinary protocols remain independent."""
import unittest

import diagnose
from cases import analyze, csv_bytes
from experiments import AL7
from test_adaptive import POLICY, SLOT, adaptive, run_lab
from test_as7 import CORE
from test_experiments import retry
from test_flight import assess, flight
from test_phase import events


class AutoLoad(unittest.TestCase):
    def test_joint_writer_and_distinct_controller_name(self):
        header = [*CORE, *AL7._fields, *SLOT, *POLICY, "use_rate"]
        self.assertEqual(len(header),165)
        for arm, label in ((1,"A"),(2,"L")):
            rows = adaptive(6, arm)
            result = analyze(csv_bytes(rows, header), arc07=True)
            run, = result["runs"]
            self.assertEqual(result["status"],"ok")
            name = f"AL7/{label}+AS3/auto-load"
            self.assertEqual(run["experiment"],name)
            self.assertIn(name,diagnose.markdown(result,2))
            self.assertIn(name,diagnose.text_report(result,2))
            self.assertEqual((run["slot_hold_request_n"],run["slot_switch_n"]),(0,2))
            self.assertEqual((run["slot_120_adj_p_n"],run["slot_60_adj_p_n"]),(29,46))
            self.assertEqual(run["ls_hit_n"],len(rows))
            self.assertEqual([e["experiment"] for e in events(result,"slot_switch")],[name,name])

    def test_plain_lab_strip_wrong_source_and_ordinary_cannot_claim_six(self):
        for arm in (None,3,4):
            r=run_lab(adaptive(6,arm,n=8))
            self.assertEqual(r["status"],"partial")
            self.assertNotIn("controllers",r["audit"])
        for source in (0,1,2,4):
            rows=adaptive(6,2,n=8)
            for row in rows:row["input_source"]=source
            self.assertNotIn("controllers",run_lab(rows)["audit"])
        for source,stage in ((0,0),(5,2)):
            rows=flight(8,source,stage)
            for row in rows:row["flight_mode"]=6
            result=assess(rows)
            self.assertEqual(result["status"],"partial")
            self.assertNotIn("controllers",result["audit"])
            self.assertEqual(result["audit"]["sessions"][0]["flight"]["active_n"],0)

    def test_hold_budget_and_non_joint_policy_fail_closed(self):
        for edit in (dict(slot_hold_ms=16.16666667),dict(slot_reason=8),dict(slot_mode=7),
                     dict(slot_changes=9),dict(clock=0),dict(camera_fix=0)):
            rows=adaptive(6,2)
            rows[70].update(edit)
            r=run_lab(rows)
            self.assertEqual(r["status"],"partial",edit)
            self.assertEqual(r["runs"][1]["experiment"],"AL7+AS3/unknown")
        rows=adaptive(6,2)
        rows[40]["slot_hold_ms"]=16.16666667
        self.assertEqual(run_lab(rows)["audit"]["experiment_issues"],{"slot_ms":1})
        self.assertNotIn("controllers",run_lab(rows,[*AL7._fields,*SLOT])["audit"])

    def test_rejection_keeps_ticket_and_low_rate_recovery_is_not_a_switch(self):
        rows=adaptive(6,1)
        retry(rows,30).update(dict.fromkeys(AL7._fields,0))
        for r in rows[61:]:
            r["slot_reason"]=4 if r["attempt"]<71 else 0
        report=run_lab(rows)
        self.assertEqual(report["status"],"ok")
        x,y=events(report,"slot_switch")
        self.assertIsNone(x["right"])
        self.assertNotIn("p_ms",x)
        self.assertEqual((x["attempt"],y["slot_reason"]),(31,4))
        recovery,=events(report,"slot_state")
        self.assertEqual((recovery["slot_reason"],recovery["slot_changes"]),(0,2))

    def test_timer_does_not_identify_mode_and_mode_changes_do_not_join(self):
        rows=adaptive(6,2)
        rows[0].update(dict.fromkeys(SLOT+POLICY,0))
        rows[0].update(target_s=0,callback_s=0)
        for r in rows[51:]:r["slot_mode"]=5
        r=run_lab(rows)
        self.assertEqual([x["experiment"]for x in r["runs"]],
                         ["AL7/L+AS3/timer","AL7/L+AS3/auto-load","AL7/L+AS3/auto-link"])
        self.assertEqual(len(r["audit"]["controllers"]),2)
        self.assertEqual(r["audit"]["intervals"],78)
