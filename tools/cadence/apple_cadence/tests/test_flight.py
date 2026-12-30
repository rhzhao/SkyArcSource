"""Synthetic flight-v2, directory and CA11 controls. Never use build numbers to infer policy."""
import contextlib
import io
import json
import stat
import unittest
from unittest.mock import patch

import diagnose
from cases import FIELDS, PRIVATE, analyze, csv_bytes, source
from test_adaptive import HEAD, POLICY, SLOT, adaptive
from test_experiments import profile, retry
from test_phase import events

FLIGHT = ["flight_mode","flight_tick_ms","flight_callbacks","flight_skipped","flight_hold_ms",
          "flight_pref_hz","flight_changes","flight_reason"]
STAGES = {2:0,5:0,7:0,9:0,10:0,12:0,14:0,17:3,19:3,22:1,24:1}


def flight(n=80, source_id=0, stage=0, active=True):
    rows=adaptive(n=n)
    for r in rows:
        for original,key in zip(SLOT+POLICY,FLIGHT):
            r[key]=r.pop(original)
        if not active:
            r.update(dict.fromkeys(FLIGHT,0))
        r.update(input_source=source_id, marker=stage, period=STAGES.get(stage,0))
    return rows


def encoded(rows, fields=FLIGHT):
    return csv_bytes(rows,[*HEAD,*fields,"use_rate","unrelated_future_column"])


def assess(rows, fields=FLIGHT):
    return analyze(encoded(rows,fields),arc07=True)


class Ordinary(unittest.TestCase):
    def test_autolink_active_and_inactive_are_separate_from_lab(self):
        r=assess(flight())
        self.assertEqual(r["status"],"ok")
        x,=r["runs"]
        self.assertEqual(x["experiment"],"flight-v2/auto-link")
        self.assertEqual((x["slot_switch_n"],x["slot_hold_request_n"]),(2,0))
        self.assertFalse(r["audit"]["sessions"][0]["flight_ring"])
        self.assertIn("flight-v2/auto-link",diagnose.text_report(r,1))
        self.assertIn("flight-v2/auto-link",diagnose.markdown(r,2))
        old=profile(80)
        data=analyze(encoded(flight()),csv_bytes(old,[*FIELDS,"use_rate"]))
        self.assertEqual((len(data["runs"]),data["audit"]["conflicts"]),(2,0))
        self.assertEqual(data["audit"]["intervals"],160)
        self.assertNotIn("slot_switch_n",data["runs"][0])

    def test_no_inference_from_compact_or_mixed_header(self):
        for fields in (FLIGHT[-3:], FLIGHT[:5], FLIGHT[:-1], list(reversed(FLIGHT)), [*FLIGHT,"slot_mode"],
                       [*FLIGHT,"ls_arm"],[*FLIGHT,"town_owners"],[*FLIGHT,"aq_request_s"]):
            report=assess(flight(10),fields)
            self.assertEqual(report["status"],"partial")
            self.assertEqual(report["audit"]["intervals"],10)
            self.assertEqual(report["audit"]["experiment_issues"],{"columns":11})
            self.assertNotIn("slot_switch_n",report["audit"])
        report=analyze(csv_bytes(flight(10),[*HEAD,*FLIGHT]))
        self.assertIn("columns",report["audit"]["experiment_issues"])

    def test_ticket_range_units_mode_and_source_need_explicit_values(self):
        for edit in (dict(flight_mode=4),dict(flight_mode=0),dict(flight_hold_ms=16.16666667),
                     dict(flight_tick_ms=.0083),dict(flight_tick_ms=-3),dict(flight_tick_ms=""),
                     dict(flight_callbacks=0),dict(flight_skipped=40),dict(flight_reason=1),
                     dict(flight_pref_hz=120),dict(period=2),dict(weather=1),dict(input_source=1),
                     dict(input_source=2),dict(input_source=3),dict(input_source=4),
                     dict(input_source="00"),dict(use_rate="Y"),dict(callback_s=0,target_s=0)):
            rows=flight(10)
            rows[5].update(edit)
            report=assess(rows)
            self.assertEqual(report["status"],"partial",edit)
            self.assertEqual(report["audit"]["submitted"],11)
            self.assertFalse("slot_pref_60_n" in report["runs"][1])

    def test_inactive_link_allows_native_mailbox_counts_without_policy(self):
        rows=flight(10,source_id=0,active=False)
        rows[5].update(replaced=2,stale=1)
        rows[0].update(callback_s=0,target_s=0)
        report=assess(rows)
        self.assertEqual(report["status"],"ok")
        self.assertEqual([r["experiment"] for r in report["runs"]],["flight-v2/timer","flight-v2/inactive"])
        self.assertNotIn("slot_switch_n",report["audit"])
        for field in FLIGHT[1:]:
            rows[5][field]=1
            self.assertIn("flight_inactive",assess(rows)["audit"]["experiment_issues"])
            rows[5][field]=0

    def test_budget_exit_after_rejected_attempt_only_for_native_ordinary_reason_eight(self):
        for reason in (0,2,5,6,7,8):
            rows=flight()
            retry(rows,60)
            for r in rows[61:]:
                r["flight_reason"]=reason
            report=assess(rows)
            if reason==8:
                self.assertEqual(report["status"],"ok")
                run,=report["runs"]
                self.assertEqual((run["slot_reason_8_n"],run["slot_switch_n"]),(1,2))
                self.assertEqual(events(report,"slot_switch")[-1]["attempt"],62)
                self.assertEqual(events(report,"attempt")[0]["slot_pref_hz"],120)
            else:
                self.assertEqual(report["audit"]["experiment_issues"],{"slot_transition":1})
        rows=flight()
        for r in rows[72:]:
            r["flight_reason"]=8
        self.assertIn("slot_transition",assess(rows)["audit"]["experiment_issues"])

    def test_same_rate_recovery_cannot_increment_changing_preference_counter(self):
        rows=flight()
        for i,r in enumerate(rows):
            if i<30:
                r["flight_reason"]=(0,5,6,7,0)[min(4,i//5)]
            elif i>=61:
                r["flight_reason"]=8 if i<71 else 0
        report=assess(rows)
        run,=report["runs"]
        self.assertEqual(report["status"],"ok")
        self.assertEqual((run["slot_state_n"],run["slot_switch_n"]),(5,2))
        self.assertEqual((run["slot_state_reason_0_n"],run["slot_reason_8_n"]),(2,1))
        self.assertEqual([e["slot_reason"]for e in events(report,"slot_state")],[5,6,7,0,0])
        self.assertIn("同档状态变化",diagnose.markdown(report,9))
        rows[4].update(flight_changes=2,flight_reason=6)
        self.assertIn("slot_transition",assess(rows)["audit"]["experiment_issues"])

    def test_link_reset_counts_are_not_compared_across_gaps(self):
        rows=flight()
        for i,r in enumerate(rows[48:]):
            r.update(segment=2,flight_callbacks=i+1,flight_skipped=0,
                     flight_changes=0,flight_pref_hz=60,flight_reason=0)
        r=assess(rows)
        self.assertEqual((r["status"],r["audit"]["slot_switch_n"]),("ok",1))
        self.assertEqual(r["audit"]["boundaries"],{"segment":1})
        for row in rows[48:]:
            row.update(segment=1)
        r=assess(rows)
        self.assertEqual(r["audit"]["experiment_issues"],{"slot_accounting":1})
        r=assess(rows[:47]+rows[48:])
        self.assertEqual(r["audit"]["boundaries"],{"attempt_gap":1})
        self.assertFalse(r["audit"]["experiment_issues"])

    def test_missing_begin_cannot_crash_ticket_checks(self):
        rows=flight(5)
        rows[2]["begin_s"]=""
        r=assess(rows)
        self.assertEqual(r["audit"]["invalid_rows"],1)
        self.assertEqual(r["audit"]["missing_attempts"],1)


class Reflight(unittest.TestCase):
    def test_eleven_markers_are_distinct_without_requiring_a_terminal_csv_event(self):
        rows=flight(32,5,2)
        for i,row in enumerate(rows):
            stage=list(STAGES)[i//3]
            row.update(marker=stage,period=STAGES[stage])
            if row["period"]!=0:
                row.update(dict.fromkeys(FLIGHT,0))
        for fields in ([],FLIGHT):
            r=assess(rows,fields)
            self.assertEqual(r["status"],"ok")
            self.assertEqual(r["audit"]["boundaries"],{"reflight_stage":10})
            self.assertEqual(r["audit"]["intervals"],22)
            self.assertEqual([(x["reflight_stage"],x["period"])for x in r["runs"]],list(STAGES.items()))
            self.assertIn("同次原生日志",r["runs"][0]["limits"])
            self.assertIn("重飞记录阶段 12",diagnose.markdown(r,0))
            if fields:
                self.assertEqual(r["audit"]["slot_pref_60_n"],21)
                self.assertEqual(r["runs"][-1]["experiment"],"flight-v2/inactive")

    def test_stages_split_on_retry_and_do_not_need_contiguous_segment_numbers(self):
        rows=flight(20,5,10)
        retry(rows,10)
        for r in rows[10:]:
            r["marker"]=12
        report=assess(rows)
        self.assertEqual(report["audit"]["bridges"],0)
        self.assertEqual(report["audit"]["boundaries"],{"reflight_stage":1})
        for r in rows[10:]:
            r["segment"]=8
        report=assess(rows)
        self.assertEqual(report["audit"]["boundaries"],{"segment":1})
        self.assertEqual(report["status"],"ok")

    def test_labels_cannot_enable_autolink_on_non_day_or_other_script(self):
        for stage in (17,19,22,24):
            report=assess(flight(6,5,stage))
            self.assertEqual(report["audit"]["experiment_issues"],{"flight_source":7})
        for edit in (dict(marker=3),dict(period=1),dict(camera_fix=0),dict(clock=0),
                     dict(route=1),dict(weather=1),dict(input_source="05")):
            rows=flight(6,5,2)
            rows[2].update(edit)
            r=assess(rows,[])
            self.assertEqual(r["status"],"partial")
            self.assertEqual(len(events(r,"experiment_issue")),1)
            self.assertNotIn("slot_switch_n",r["audit"])
        rows=flight(6,5,2)
        retry(rows,3).update(marker=0)
        self.assertIn("reflight_marker",assess(rows)["audit"]["experiment_issues"])


class FlightDirectory(unittest.TestCase):
    def setUp(self):
        self.root="opaque_root/SkyFramePacing"
        self.old=self.root+"/frames-v2-0.csv"
        self.rate=self.root+"/rate-v2"
        self.flight=self.root+"/flight-v2"
        self.slot=self.flight+"/frames-v2-2.csv"
        self.older=self.rate+"/frames-v2-2.csv"
        self.data={self.old:csv_bytes(profile()),self.older:encoded(flight(12),[]),self.slot:encoded(flight(12))}
        self.mode={self.root:stat.S_IFDIR,self.rate:stat.S_IFDIR,self.flight:stat.S_IFDIR}

    def cmd(self,*args):
        out, err=io.StringIO(),io.StringIO()
        modes=dict.fromkeys(self.data,stat.S_IFREG)
        modes.update(self.mode)
        with source(self.data),patch("intake.path_mode",side_effect=lambda p:modes.get(str(p),0)), \
                contextlib.redirect_stdout(out),contextlib.redirect_stderr(err):
            code=diagnose.main([*args,"--arc07","--json"])
        for key in (str(PRIVATE),"opaque_root","private_identity"):
            self.assertNotIn(key,out.getvalue()+err.getvalue())
        return code,json.loads(out.getvalue()) if out.getvalue() else None,err.getvalue()

    def test_separate_rings_with_identical_session_build_and_attempts(self):
        code,r,err=self.cmd(self.root)
        self.assertEqual(code,0)
        self.assertIn("flight-v2",err)
        self.assertIn("rate-v2",err)
        self.assertEqual(r["audit"]["rings"],dict(directories=1,rate_v2_files=1,flight_v2_files=1,omitted_top_slots=1))
        self.assertEqual((r["audit"]["intervals"],r["audit"]["conflicts"]),(24,0))
        self.assertEqual(self.cmd(self.old,self.rate,self.slot)[1]["audit"]["intervals"],36)
        report=self.cmd(self.flight)[1]
        self.assertTrue(report["audit"]["sessions"][0]["flight_ring"])
        self.assertIn("flight-v2",diagnose.markdown(report,1))

    def test_do_not_fall_through_empty_redirected_or_wrong_protocol_rings(self):
        for path in (self.flight,self.slot):
            with patch.dict(self.mode,{path:stat.S_IFLNK}):
                self.assertEqual(self.cmd(self.root)[0],2)
        for p,b in ((self.older,self.data[self.slot]),(self.slot,self.data[self.older]),
                    (self.slot,encoded(flight(6),FLIGHT[-3:]))):
            with patch.dict(self.data,{p:b}):
                self.assertEqual(self.cmd(self.root)[0],2)
        self.data.pop(self.slot)
        self.assertEqual(self.cmd(self.root)[0],2)
