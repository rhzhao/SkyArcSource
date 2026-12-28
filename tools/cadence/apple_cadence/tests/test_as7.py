"""Pinned ordinary writer and multi-origin controls. No native performance claims."""
import math
import unittest

import diagnose
from cases import FIELDS, PRIVATE, analyze, csv_bytes, source
from experiments import AL7
from intake import InputIssue
from test_adaptive import HEAD, POLICY, SLOT, adaptive, run_lab
from test_experiments import profile, retry
from test_flight import FLIGHT, STAGES, assess, encoded, flight
from test_phase import events


# Literal native core. Independent of the parser's optional columns and test builder.
CORE = """skyarc_v2 build segment attempt submission event dropped marker live aircraft route view period
weather quality rt t2 reset phase w h out_w out_h thermal low_power target_s callback_s frame_s
begin_s poll_end_s sim_end_s prepare_s acquire_s acquired_s commit_s cpu_end_s gpu_start_s gpu_end_s
complete_cb_s present_s present_cb_s status elapsed_ms interval_ms jitter_ms step_error_ms wait_ms
work_ms gpu_ms delivery_ms queued wall_ms step_ms tick blend sim_s x y z vx vy vz eye_x eye_y eye_z
look_x look_y look_z up_x up_y up_z qx qy qz qw agl input_serial input_s pitch roll yaw lever hud
hud_ms safe_area dirty stream uploads bytes planar clear_pair batches triangles replaced stale late
allocated_bytes session_ns host_ms queue_pre poll_ms prior_tick gpu_errors late_current clock
phase_ms camera_fix keys0 keys1 keys2 brake airbrake throttle_rate raw_ms history received completed
hud_pending input_source""".split()


def read_file(name, raw):
    with source({name:raw}):
        return diagnose.analyze([name], True)


def session(report):
    one, = report["audit"]["sessions"]
    return one


class Origins(unittest.TestCase):
    def test_actual_writer_headers_with_same_width_but_different_provenance(self):
        self.assertEqual(len(CORE),119)
        parts = []
        for rows,tail,n in ((flight(10),FLIGHT,128),(flight(10,5,2),FLIGHT,128),
                            (adaptive(n=10),SLOT+POLICY,128),
                            (adaptive(5,2,10),[*AL7._fields,*SLOT,*POLICY],165),
                            (flight(10,5,2),[],120)):
            header = [*CORE,*tail,"use_rate"]
            self.assertEqual(len(header),n)
            parts.append(csv_bytes(rows,header))
        r = analyze(*parts,arc07=True)
        self.assertEqual((r["status"],len(r["runs"]),r["audit"]["conflicts"]),("ok",5,0))
        self.assertCountEqual([x.get("experiment")for x in r["runs"]],
                              [None,"flight-v2/auto-link","flight-v2/auto-link","AS3/auto-link","AL7/L+AS3/auto-link"])

    def test_detached_same_numbers_survive_across_writers(self):
        # Same version, session, build, attempt, submission and four different origins.
        core = csv_bytes(profile(80), [*FIELDS, "use_rate"])
        lab = csv_bytes(adaptive(), [*HEAD, *SLOT, *POLICY, "use_rate", "unrelated_future_column"])
        hand, replay = encoded(flight()), encoded(flight(source_id=5, stage=2))
        self.assertEqual(len(hand.splitlines()[0].split(b",")),len(lab.splitlines()[0].split(b",")))
        for parts in ((core,lab,hand,replay),(replay,hand,lab,core)):
            r = analyze(*parts,hand,arc07=True)
            a = r["audit"]
            self.assertEqual((r["status"],len(r["runs"]),a["submitted"],a["intervals"]),("ok",4,324,320))
            self.assertEqual((a["conflicts"],a["duplicates"]),(0,81))
            modes = [(c["input_source"],c["experiment"]) for c in a["controllers"]]
            self.assertCountEqual(modes,[(0,"flight-v2/auto-link"),(5,"flight-v2/auto-link"),(3,"AS3/auto-link")])
            self.assertTrue(all(c["slot_switch_n"] == 2 for c in a["controllers"]))
            self.assertNotIn(str(PRIVATE), diagnose.json_text(r))
            self.assertIn("重飞记录 flight-v2/auto-link",diagnose.text_report(r,0))

    def test_same_source_duplicate_conflict_and_out_of_order_are_preserved(self):
        rows=flight(20,5,10)
        damaged=dict(rows[10],flight_tick_ms=16.8)
        r=analyze(encoded(rows[11:]),encoded(rows[:12]),encoded([damaged]),encoded(rows[10:11]))
        self.assertEqual((r["audit"]["conflicts"],r["audit"]["duplicates"]),(1,1))
        self.assertEqual((r["status"],r["audit"]["intervals"]),("partial",18))
        self.assertEqual([x["reflight_stage"] for x in r["runs"]],[10,10])

    def test_directory_disagrees_with_source_or_schema(self):
        hand="snapshot/flight-v2/frames-v2-3.csv"
        old="snapshot/rate-v2/frames-v2-3.csv"
        trial="snapshot/SkyTrials/run/cadence.csv"
        replay="snapshot/SkyReflight/run/cadence.csv"
        lab=csv_bytes(adaptive(),[*HEAD,*SLOT,*POLICY,"use_rate"])
        flagged=encoded(flight(10,5,2))
        plain=encoded(flight(10,5,2),[])
        for path,raw in ((hand,flagged),(hand,encoded(flight(10,4,active=False))),(old,lab),(old,plain),
                         (old,encoded(flight(8,4),[])),(old,csv_bytes(flight(8))),(trial,flagged),(trial,encoded(flight(10))),(trial,plain),
                         (replay,encoded(flight(10))),(replay,lab)):
            with self.subTest(path=path),self.assertRaises(InputIssue):
                read_file(path,raw)
        for path,raw in ((replay,plain),(replay,flagged),(trial,lab),(hand,encoded(flight(10)))):
            self.assertEqual(read_file(path,raw)["status"],"ok")

    def test_reflight_and_hand_labels_cannot_alternate_within_one_recorder_session(self):
        a=flight(9)
        b=flight(9,5,2)
        for rows in (a[:5]+b[5:], b[:5]+a[5:], [dict(a[0],input_source=3)]+a[1:5]+b[5:]):
            with self.assertRaises(InputIssue):
                assess(rows)
        for x in b:x["session_ns"]+=1
        self.assertEqual(len(assess(a+b)["runs"]),2)

    def test_midstream_different_header_cannot_relabel_the_remaining_records(self):
        lab=csv_bytes(adaptive(),[*HEAD,*SLOT,*POLICY,"use_rate","unrelated_future_column"])
        with self.assertRaises(InputIssue):
            analyze(encoded(flight(9))+lab)
        with self.assertRaises(InputIssue):
            analyze(lab+encoded(flight(9)))

    def test_profile_filter_does_not_silence_wrong_active_ticket(self):
        for src,stage,issue in ((0,0,"flight_profile"),(5,2,"reflight_profile")):
            rows=flight(10,src,stage)
            rows[4].update(t2=0)
            r=assess(rows)
            self.assertEqual(r["status"],"partial")
            self.assertEqual(r["audit"]["excluded"],{"filter":1})
            self.assertEqual(r["audit"]["experiment_issues"],{issue:1})
            self.assertEqual(session(r)["flight"]["unknown_n"],1)

    def test_tour_or_other_script_never_qualifies_for_ordinary_even_if_zero(self):
        for src in (1,2,3,4):
            for on in (False,True):
                r=assess(flight(8,src,active=on))
                self.assertEqual(r["audit"]["experiment_issues"],{"flight_source":9})
                self.assertEqual(session(r)["flight"]["unknown_n"],9)
                self.assertNotIn("controllers",r["audit"])
        # A named Tour retains its own core clock and omits the flight group.
        tour=flight(8,4,active=False)
        for x in tour:x.update(clock=0,camera_fix=0,route=10)
        old=read_file("snapshot/SkyTrials/r/cadence.csv",encoded(tour,[]))
        self.assertEqual(old["status"],"ok")
        self.assertNotIn("flight",session(old))
        self.assertIn("Tour258",old["runs"][0]["input_label"])

    def test_active_hand_requires_route_clock_camera_and_neutral_marker(self):
        for change in (dict(route=10),dict(clock=0),dict(camera_fix=0),dict(marker=2)):
            rows=flight(8)
            rows[4].update(change)
            r=assess(rows)
            self.assertEqual(r["status"],"partial")
            self.assertEqual(session(r)["flight"]["unknown_n"],1)
            self.assertEqual(r["runs"][1]["experiment"],"flight-v2/unknown")
        rows=flight(8)
        retry(rows,4).update(route=0,clock=0,camera_fix=0,rt=0,t2=0)
        self.assertEqual(assess(rows)["status"],"ok")

    def test_reflight_cannot_claim_a_lab_channel(self):
        rows=flight(8,5,2)
        for suffix in (["aq_mode"],["town_eligible"],SLOT+POLICY,list(AL7._fields)):
            r=assess(rows,suffix)
            self.assertEqual(r["audit"]["experiment_issues"],{"reflight_columns":9})
            self.assertEqual(session(r)["reflight"]["missing_stages"],list(STAGES))
            self.assertNotIn("controllers",r["audit"])
        rows=adaptive(n=8)
        for x in rows:x.update(input_source=0)
        self.assertEqual(run_lab(rows)["audit"]["experiment_issues"],{"slot_source":9})

    def test_reflight_reports_only_submitted_stages_and_distinguishes_missing_columns(self):
        rows=flight(32,5,2)
        for i,x in enumerate(rows):
            stage=list(STAGES)[i//3]
            x.update(marker=stage,period=STAGES[stage])
            if stage>=14:x.update(dict.fromkeys(FLIGHT,0))
        for j in (6,7,8):retry(rows,j)
        r=assess(rows)
        c=session(r)["reflight"]
        self.assertEqual(c["missing_stages"],[7])
        self.assertEqual(c["day_without_active"],[14])
        self.assertEqual((c["active_by_stage"][2],c["active_by_stage"][19]),(3,0))
        self.assertIn("重飞覆盖",diagnose.markdown(r,2))
        self.assertIn("未见活动提交",diagnose.text_report(r,0))
        c=session(assess(rows,[]))["reflight"]
        self.assertIsNone(c["active_by_stage"])
        self.assertIsNone(c["day_without_active"])


class ColdAndFaults(unittest.TestCase):
    def test_timer_queued_inactive_and_first_unsubmitted_active(self):
        rows=flight(16)
        for r in rows[:3]:r.update(dict.fromkeys(FLIGHT,0))
        rows[0].update(callback_s=0,target_s=0)
        for r in rows[1:]:r.update(replaced=2,stale=3)
        for r in rows[3:]:r["flight_callbacks"]+=5
        retry(rows,3).update(quality=0,clock=0,rt=0)
        report=assess(rows)
        x=session(report)["flight"]
        self.assertEqual(report["status"],"ok")
        self.assertEqual((x["first_mode"],x["zero_prefix_n"],x["timer_n"],x["inactive_link_n"]),(0,3,1,2))
        self.assertEqual((x["active_n"],x["active_submitted_n"],x["unknown_n"]),(14,13,0))
        self.assertEqual((x["first_active_attempt"],x["first_active_callbacks"],x["first_active_submission"]),(4,9,4))
        self.assertEqual((x["first_active_pref_hz"],x["first_active_reason"]),(60,0))
        self.assertEqual((x["first_active_event"],x["first_active_submission_attempt"]),("no_drawable",5))
        self.assertEqual(report["audit"]["slot_switch_n"],0)
        self.assertEqual(report["audit"]["bridges"],0)
        self.assertIn("前置零票",diagnose.markdown(report,1))
        self.assertIn("模式 0",diagnose.text_report(report,1))

    def test_leading_refusal_cannot_silently_change_controller_state(self):
        for rows,report,key in ((flight(12),assess,"flight_reason"),(adaptive(n=12),run_lab,"slot_reason")):
            retry(rows,0)
            for x in rows[1:]:x[key]=6
            r=report(rows)
            self.assertEqual(r["audit"]["experiment_issues"],{"slot_transition":1})
            self.assertEqual(r["audit"]["slot_switch_n"],0)
            self.assertFalse(events(r,"slot_state"))
            for x in rows[1:]:x["segment"]=4
            self.assertFalse(report(rows)["audit"]["experiment_issues"])

    def test_uninterrupted_attach_requires_initial_pref_but_missing_prefix_does_not(self):
        rows=flight(14)
        for x in rows[:4]:x.update(dict.fromkeys(FLIGHT,0))
        for x in rows[4:]:x.update(flight_pref_hz=120,flight_changes=1,flight_reason=1)
        r=assess(rows)
        self.assertEqual(r["audit"]["experiment_issues"],{"flight_attach":1})
        self.assertNotIn("slot_pref_first_hz",r["runs"][1])
        for parts in (rows[4:],rows[:3]+rows[4:]):
            r=assess(parts)
            self.assertFalse(r["audit"]["experiment_issues"])
            self.assertEqual(session(r)["flight"]["first_active_pref_hz"],120)
            self.assertEqual(r["audit"]["slot_switch_n"],0)

    def test_all_zero_distinct_from_no_tail_or_bad_clock(self):
        rows=flight(10,active=False)
        r=assess(rows)
        x=session(r)["flight"]
        self.assertEqual((x["active_n"],x["inactive_link_n"]),(0,11))
        self.assertIsNone(x["first_active_attempt"])
        self.assertNotIn("controllers",r["audit"])
        self.assertNotIn("flight",session(assess(rows,[])))
        rows[0]["callback_s"]=rows[0]["begin_s"]+.001
        self.assertEqual(assess(rows)["audit"]["experiment_issues"],{"flight_link":1})
        rows[0].update(callback_s=0,target_s=0,stale=1)
        self.assertEqual(assess(rows)["audit"]["experiment_issues"],{"flight_link":1})

    def test_gpu_counter_and_status_are_distinct_from_controller_reason(self):
        rows=flight(25)
        for r in rows[4:]:r["flight_reason"]=7
        r=assess(rows)
        self.assertEqual(r["status"],"ok")
        self.assertNotIn("gpu_fault_sessions",r["audit"])
        self.assertEqual(session(r)["flight"]["reason_attempts"],{0:4,7:22})
        self.assertEqual(r["audit"]["slot_state_n"],1)
        for r in rows[12:]:r.update(gpu_errors=3)
        rows[10]["status"]=5
        for r in rows[19:]:r["dropped"]=4
        r=assess(rows)
        self.assertEqual(r["status"],"partial")
        self.assertEqual((session(r)["gpu_errors_max"],session(r)["gpu_failed_submissions"]),(3,1))
        self.assertEqual((r["audit"]["gpu_fault_sessions"],r["audit"]["dropped_sessions"]),(1,1))
        errors=events(r,"recorder_fault")
        self.assertEqual([e["attempt"] for e in errors],[11,13,20])
        self.assertEqual([e["gpu_failed"] for e in errors],[True,False,False])
        self.assertEqual((errors[1]["previous_gpu_errors"],errors[1]["gpu_errors"]),(0,3))
        self.assertEqual((errors[2]["previous_dropped"],errors[2]["dropped"]),(0,4))
        self.assertEqual(r["audit"]["boundaries"],{"gpu_state":1,"dropped":1})

    def test_missing_status_and_counter_are_not_certified_zero(self):
        rows=flight(12)
        for r in rows:r.update(status="",gpu_errors="")
        s=session(assess(rows))
        self.assertIsNone(s["gpu_errors_max"])
        self.assertIsNone(s["gpu_failed_submissions"])

    def test_preexisting_fault_not_recounted_and_no_fabricated_change_across_gap(self):
        rows=flight(19)
        for r in rows:r.update(gpu_errors=2)
        rep=assess(rows)
        self.assertEqual(rep["status"],"partial")
        self.assertFalse(events(rep,"recorder_fault"))
        for r in rows[10:]:r.update(gpu_errors=3,dropped=8)
        rep=assess(rows[:9]+rows[10:])
        self.assertEqual(session(rep)["gpu_errors_max"],3)
        self.assertFalse(events(rep,"recorder_fault"))

    def test_termination_is_visible_even_if_a_valid_ordinary_header_is_present(self):
        for event in ("live_fail","gpu_failed","revoked","app_exit"):
            rows=flight(10)
            retry(rows,7).update(event=event)
            r=assess(rows)
            self.assertEqual(r["status"],"partial")
            self.assertEqual(r["audit"]["bridges"],0)
            self.assertIn(event,diagnose.text_report(r,0))


class PolicyMotion(unittest.TestCase):
    def test_preference_comparison_uses_real_adjacency_and_matched_ticks(self):
        for rows, report in ((flight(),assess),(adaptive(),run_lab)):
            # Baseline, 120 and baseline. A matched interval requires two matching endpoints.
            x,=report(rows)["runs"]
            self.assertEqual((x["slot_60_adj_p_n"],x["slot_120_adj_p_n"]),(46,29))
            self.assertEqual((x["slot_60_matched_tick_adj_p_n"],x["slot_120_matched_tick_adj_p_n"]),(43,27))
            self.assertEqual((x["slot_60_movement_n"],x["slot_120_movement_n"]),(48,30))
            self.assertLess(x["slot_120_travel_err_rms_ms"],.0001)
            self.assertLess(x["slot_60_adj_p_rms_ms"],.0001)
            self.assertEqual(x["slot_60_ge100_n"]+x["slot_120_ge100_n"],0)

    def test_no_join_across_bridge_switch_or_unmatched_ticket(self):
        rows=flight()
        rows[40]["flight_tick_ms"]=12.5
        rows[49]["present_s"]=0
        rows[53]["present_s"]+=.004
        rows[53]["present_cb_s"]+=.004
        r=assess(rows)
        x,=r["runs"]
        self.assertEqual((x["slot_120_direct_n"],x["slot_120_matched_tick_n"]),(28,24))
        self.assertEqual((x["slot_120_adj_p_n"],x["slot_120_matched_tick_adj_p_n"]),(26,21))
        self.assertAlmostEqual(x["slot_120_adj_p_rms_ms"],math.sqrt((4**2+8**2+4**2)/26),places=4)
        self.assertAlmostEqual(x["slot_120_matched_tick_adj_p_rms_ms"],math.sqrt(96/21),places=4)
        self.assertEqual(x["slot_cross_direct_n"],2)
        self.assertIn("匹配 ΔP RMS",diagnose.markdown(r,0))
