"""Synthetic direct short P and observed old-ticket boundaries. No device data."""
import csv
import io
import json
from pathlib import Path
import unittest
from unittest.mock import patch

import diagnose
from cases import BASE, PRIVATE, analyze, csv_bytes, make
from test_evidence import raw
from test_experiments import retry
from test_flight import FLIGHT
from test_phase import events
from test_short_alternation import S, L, read, tickets

F, M = 8.334, 16.668


def details(report):
    return events(report, "short_present")


class Timing(unittest.TestCase):
    def test_direct_neighbors_measured_delivery_and_simulation(self):
        rows = tickets([M, F, 20.835], (3,))
        rows[1]["gpu_end_s"] -= .008
        rows[2]["sim_s"] += .010
        e, = details(read(rows))
        self.assertEqual((e["right"], e["previous_p_ms"], e["next_p_ms"]), (3, M, 20.835))
        self.assertEqual((e["short_context"], e["short_tier"], e["short_squeeze"]), ("isolated", "8", True))
        for k,v in dict(p_ms=F, s_ms=F+10, previous_delivery_ms=10, delivery_ms=2,
                        g_ms=F+8, delta_delivery_ms=-8).items():
            self.assertAlmostEqual(e[k],v,5)
        self.assertAlmostEqual(e["p_ms"], e["g_ms"]+e["delta_delivery_ms"],5)

    def test_ticks_and_two_sided_squeeze_limits(self):
        for ms,n in ((14.49999,1),(14.5,0),(14.50001,0)):
            a = read(tickets([M, ms, M]))["audit"]
            self.assertEqual((a["short_direct_n"],a["short_other_n"]),(n,n))
        for center,tier in ((F,"8"),(S,"12")):
            for sign in (-1,1):
                for d,expected in ((.34999,tier),(.35,"other"),(.35001,"other")):
                    e, = details(read(tickets([M, center+sign*d, M])))
                    self.assertEqual(e["short_tier"],expected)
        for d in (3.99999,4.,4.00001):
            for seq in ([S+d,S,M],[M,S,S+d]):
                e, = details(read(tickets(seq)))
                self.assertEqual(e["short_squeeze"],d >= 4.)
                self.assertEqual(e["short_context"],"isolated")

    def test_sustained_fast_output_not_reported_as_squeezes(self):
        for seq in ([F]*100,[S]*80,[1000./90]*90,[F-.34999,F+.34999]*50,[M]*6+[F]*24+[M]*4):
            r = read(tickets(seq))
            a = r["audit"]
            self.assertEqual(a["short_uniform_n"],sum(p < 14.5 for p in seq))
            self.assertFalse(details(r))
            self.assertEqual((a["short_squeeze_n"],a["repeat_n"]),(0,0))
        # A new preference on a stable run still has measurable old tickets.
        r = read(tickets([F]*32,(20,)))
        self.assertTrue(details(r))
        self.assertTrue(all(e["short_context"]=="uniform" and e["up_offset"]<=0 for e in details(r)))
        self.assertEqual((r["audit"]["short_isolated_n"], r["audit"]["short_squeeze_n"]),(0,0))

    def test_known_alternation_and_band_not_recounted_as_isolated(self):
        r = read(tickets([M,S,L,S,L,M]))
        self.assertEqual([e["short_context"] for e in details(r)],["alternating"]*2)
        self.assertEqual(r["audit"]["short_isolated_n"],0)
        for pattern in ([S,L,S],[F,M,M,F,33.336]):
            r = read(tickets(pattern*40))
            self.assertEqual(r["audit"]["short_band_n"],80)
            self.assertFalse(details(r))

    def test_one_real_dip_on_stable_fast_output(self):
        r = read(tickets([S]*40+[F]+[S]*30))
        e, = details(r)
        self.assertEqual((e["short_context"],e["short_squeeze"],e["right"]),("group",True,42))
        self.assertEqual((r["audit"]["short_uniform_n"],r["audit"]["short_isolated_n"]),(70,0))

    def test_band_crossing_either_alternation_bin_edge_is_not_isolated(self):
        for outside,inside in ((12.150,12.152),(12.151,12.15101),
                               (12.852,12.850),(12.851,12.85099)):
            for base,change in ((outside,inside),(inside,outside)):
                seq = [base,20.]*40
                seq[40] = change
                r = read(tickets(seq))
                self.assertEqual((r["audit"]["short_direct_n"],r["audit"]["short_band_n"]),(40,40))
                self.assertEqual(r["audit"]["short_12_n"],1 if base == outside else 39)
                self.assertFalse(details(r))

    def test_band_adjacent_phases_and_genuine_dip(self):
        seq = [12.150,20.]*40
        seq[0] = seq[38] = seq[42] = seq[-2] = 12.152
        seq[40] = F
        r = read(tickets(seq))
        e, = details(r)
        self.assertEqual((e["right"],e["short_context"],e["short_squeeze"]),(42,"isolated",True))
        self.assertEqual(r["audit"]["short_band_n"],39)

    def test_band_threshold_crossing_and_inclusive_phase_tolerance(self):
        for base,change,short,singles in ((14.5,14.49999,1,1),(14.501,14.499,1,1),
                                          (14.49999,14.5,39,0),(14.49999,14.49998,40,0)):
            seq = [base,20.]*40
            seq[40] = change
            r = read(tickets(seq))
            self.assertEqual((r["audit"]["short_direct_n"],r["audit"]["short_isolated_n"]),(short,singles))
        for sign in (-1,1):
            for delta,isolated in ((.39999,0),(.4,0),(.40001,1)):
                seq = [12.150,20.]*40
                seq[40] += sign*delta
                r = read(tickets(seq))
                self.assertEqual(r["audit"]["short_isolated_n"],isolated)

    def test_alternating_match_still_requires_exact_bin(self):
        from findings import band_phases, short_level
        for index,center in ((2,S),(3,L)):
            for sign in (-1,1):
                for delta,inside in ((.34999,True),(.35,False),(.35001,False)):
                    seq = [S,L]*6
                    seq[index] = center+sign*delta
                    block = [dict(right=i,p_ms=p) for i,p in enumerate(seq)]
                    levels = [short_level(p) for p in seq]
                    bands = [dict(right=0,end_right=10,band_steps=2)]
                    for strict in (True,False):
                        _,_,_,matches = next(band_phases(block,levels,bands,alternating=strict))
                        self.assertEqual(matches(index),inside if strict else True)

    def test_uniform_spread_limit_does_not_classify_a_slower_frame_as_a_squeeze(self):
        for delta,count in ((.69999,0),(.7,1),(.70001,1),(.75,1)):
            r = read(tickets([F]*20+[F+delta]+[F]*20))
            self.assertEqual(len(details(r)),count)
            self.assertEqual(r["audit"]["short_squeeze_n"],0)

    def test_band_phase_outlier_remains_observable(self):
        seq = [S,L,S]*64
        seq[90] = F
        r = read(tickets(seq))
        self.assertTrue(events(r, "bands"))
        outlier, = [e for e in details(r) if e["right"]==92]
        self.assertEqual(outlier["short_tier"],"8")

    def test_missing_left_or_right_gpu_keeps_display_and_single_valid_wait(self):
        for i in (1,2):
            for key,value in (("completed",0),("gpu_end_s",0),("status",3),("complete_cb_s",0)):
                rows = tickets([M,F,M])
                rows[i][key] = value
                r = read(rows)
                e, = details(r)
                self.assertAlmostEqual(e["p_ms"],F,5)
                self.assertIsNone(e["g_ms"])
                self.assertIsNone(e["delta_delivery_ms"])
                self.assertEqual(e["previous_delivery_ms"] is None,i == 1)
                self.assertEqual(e["delivery_ms"] is None,i == 2)
                self.assertEqual((r["audit"]["short_g_n"],r["audit"]["short_delta_delivery_n"]),(0,0))

    def test_gpu_order_or_negative_wait_never_imputes_delta(self):
        for correction in (-.009, .00200001, .003):
            rows = tickets([M,F,M])
            rows[2]["gpu_end_s"] += correction
            rows[2]["complete_cb_s"] += .004
            e, = details(read(rows))
            self.assertIsNone(e["delta_delivery_ms"])
            if correction<0:
                self.assertIsNone(e["g_ms"])
            else:
                self.assertIsNone(e["delivery_ms"])

    def test_zero_sim_is_observed_independently_of_gpu(self):
        rows = tickets([M,F,M])
        for field in ("sim_s","tick","prior_tick","blend","x"):
            rows[2][field]=rows[1][field]
        e, = details(read(rows))
        self.assertEqual(e["s_ms"],0.)
        self.assertAlmostEqual(e["g_ms"],F,5)
        self.assertAlmostEqual(e["delta_delivery_ms"],0.,5)


class Boundaries(unittest.TestCase):
    def test_first_second_and_new_tickets_have_distinct_offsets(self):
        rows = tickets([M,F,M,S,M,M,S,M], (3,5,7))
        r = read(rows)
        e,f,g = details(r)
        self.assertEqual([(x["right"],x["up_context"],x["up_offset"],x["up_right"]) for x in (e,f,g)],
                         [(3,"first",0,4),(5,"first",2,4),(8,"repeat",1,8)])
        self.assertTrue(e["up_inflight"])
        self.assertNotIn("up_inflight",f)
        self.assertNotIn("up_inflight",g)
        self.assertEqual((r["audit"]["short_first_anchor_n"],r["audit"]["short_repeat_anchor_n"]),(1,0))

    def test_prior_old_ticket_and_N_are_not_the_same_count(self):
        rows = tickets([M,S,F,M,M],(4,))
        r = read(rows)
        e,f = details(r)
        self.assertEqual([(x["up_offset"],x["up_inflight"]) for x in (e,f)],[(-1,True),(0,True)])
        self.assertEqual((r["audit"]["short_first_anchor_n"],r["audit"]["short_first_inflight_n"]),(1,2))
        self.assertIn("#4（尝试 4）",diagnose.short_notes(r,1)[-1])

    def test_incomplete_old_cpu_bracket_and_non_inflight(self):
        for edit in ("commit_s","cpu_end_s","early_commit","late_cpu","overlap","late_commit","early_display"):
            rows = tickets([M,F,M],(3,))
            new = rows[3]
            old = rows[2]
            if edit in ("commit_s","cpu_end_s"):
                old[edit]=0
            elif edit=="early_commit":
                old["commit_s"]=old["begin_s"]-.0001
            elif edit=="late_cpu":
                old["cpu_end_s"]=new["begin_s"]+.001
            elif edit=="overlap":
                old["cpu_end_s"]=new["callback_s"]+.0002
            elif edit=="late_commit":
                old.update(commit_s=new["callback_s"]+.0001,cpu_end_s=new["callback_s"]+.0002)
            else:
                old.update(present_s=new["callback_s"]-.0001)
                rows[1].update(present_s=old["present_s"]-.008)
                rows[0].update(present_s=old["present_s"]-.024)
            r = read(rows)
            e, = details(r)
            known = edit in ("late_commit","early_display")
            self.assertIs(e["up_inflight"],False if known else None,edit)
            self.assertEqual((r["audit"]["short_first_anchor_n"],r["audit"]["short_inflight_checked_n"]),(1,int(known)))

    def test_strict_callback_bracket_in_native_ticks(self):
        for field in ("cpu_end_s","present_s"):
            for ns in (10,20,30):
                rows = tickets([M,F,M],(3,))
                cb = rows[3]["callback_s"]
                if field=="cpu_end_s":
                    rows[2][field] = cb-ns*1.e-9
                else:
                    for r,dt in zip(rows,(-.024,-.008,0)):
                        r["present_s"] = cb+dt+ns*1.e-9
                e, = details(read(rows))
                self.assertIs(e["up_inflight"], True if ns>20 else None)

    def test_start_high_hidden_change_and_unknown_preference(self):
        rows = tickets([M,M,F,M,M],(1,))
        e, = details(read(rows[1:]))
        self.assertEqual(e["up_context"],"start_high")
        self.assertNotIn("up_offset",e)
        rows = tickets([M,F,M,M],(3,))
        for row in rows:
            row["flight_changes"] += 2
            row["flight_callbacks"] += 2
        e, = details(read(rows))
        self.assertEqual((e["up_context"],e["up_offset"]),("repeat",0))
        e, = details(read(tickets([M,F,M])))
        self.assertEqual(e["up_context"],"unobserved")
        for r in (read(tickets([M,F,M],active=False)), analyze(make([M,F,M])),
                  analyze(csv_bytes(make([M,F,M]),legacy=True))):
            e, = details(r)
            self.assertEqual(e["up_context"],"unknown")
            self.assertNotIn("slot_pref_hz",e)
            self.assertNotIn("up_inflight",e)

    def test_edge_is_not_two_sided_and_D_can_use_first_shown(self):
        for seq in ([F,M],[M,F],[F]):
            r = read(tickets(seq))
            e, = details(r)
            self.assertEqual(e["short_context"],"edge")
            self.assertIsNone(e["short_squeeze"])
            self.assertEqual(e["previous_p_ms"] is None, seq[0]==F)
            self.assertEqual(e["next_p_ms"] is None, seq[-1]==F)
            self.assertAlmostEqual(e["previous_delivery_ms"],2.,5)
            self.assertEqual((r["audit"]["short_previous_n"], r["audit"]["short_squeeze_checked_n"]),
                             (int(seq[0]!=F),0))

    def test_bridged_short_is_not_a_direct_neighbor_or_switch_anchor(self):
        for gap in ("zero","retry","unknown"):
            rows = tickets([M,5.,5.,F,M], (2,))
            if gap == "zero":
                rows[2]["present_s"]=0
            elif gap=="retry":
                retry(rows,2)
            else:
                rows[2]["received"]=0
            r=read(rows)
            e,=details(r)
            self.assertEqual(e["short_context"],"edge")
            self.assertIsNone(e["previous_p_ms"])
            self.assertNotIn("up_offset",e)
            self.assertEqual((r["audit"]["short_bridge_n"],r["audit"]["short_direct_n"]),(int(gap!="unknown"),1))

    def test_no_backlink_across_missing_or_bad_switch(self):
        for field in ("session_ns","attempt","submission","history","reset","dropped","gpu_errors","thermal",
                      "segment","flight_changes","flight_callbacks","received","present_s"):
            rows=tickets([M,F,M,M], (3,))
            for row in rows[3:]:
                row[field] = 0 if field in ("received","present_s") else row[field]+1
            e, = details(read(rows))
            self.assertEqual(e["up_context"],"unobserved",field)
            self.assertIsNone(e["next_p_ms"],field)
            self.assertNotIn("up_offset",e, field)

    def test_only_measured_N_counts_as_an_anchor_opportunity(self):
        for change,measured in ((1,0),(2,1)):
            r=read(tickets([M]*4,(change,)))
            self.assertEqual(r["audit"]["short_first_anchor_checked_n"],measured)
            self.assertFalse(details(r))
        for gap in ("zero","retry","missing"):
            rows=tickets([M]*6,(4,))
            if gap=="zero":
                rows[2]["present_s"]=0
            elif gap=="retry":
                retry(rows,2)
            else:
                rows[2]["received"]=0
            r=read(rows)
            self.assertEqual(r["audit"]["short_first_anchor_checked_n"],0)
            self.assertTrue(events(r,"slot_switch"))
        r=read(tickets([M,F,M,M,M,M,M],(3,4,6)))
        self.assertEqual(r["audit"]["short_repeat_anchor_checked_n"],1)
        self.assertIn("首升 1/1，再升 0/1",diagnose.text_report(r,0))

    def test_missing_ticket_cannot_make_an_observed_first_raise(self):
        rows=tickets([M,F,M,M,F,M],(3,))
        retry(rows,3)
        r=read(rows)
        self.assertEqual(r["audit"]["short_first_anchor_checked_n"],0)
        self.assertTrue(events(r,"slot_switch"))
        self.assertTrue(all("up_offset" not in e for e in details(r)))

    def test_different_attempt_numbers_session_and_source(self):
        rows=tickets([M]*4+[F,M], (6,))
        retry(rows,1)
        replay=tickets([M]*4+[F,M], (), 5)
        r=analyze(raw(rows,FLIGHT),raw(replay,FLIGHT),arc07=True)
        pair=sorted(details(r), key=lambda e:e["input_source"])
        self.assertEqual((pair[0]["right"],pair[0]["attempt"],pair[0]["up_attempt"],pair[0]["up_right"]),(5,6,7,6))
        self.assertEqual(pair[1]["up_context"],"unobserved")
        self.assertEqual(pair[1]["reflight_stage"],2)
        self.assertNotEqual(pair[0]["session"], pair[1]["session"])


class Output(unittest.TestCase):
    def test_new_notes_are_independent_and_top_limits_only_details(self):
        r=read(tickets([M,F,M,S,L,S,L],(3,7)))
        for report in (diagnose.text_report,diagnose.markdown):
            text=report(r,1)
            self.assertIn("首升新票 #4",text)
            self.assertIn("前 P 16.66800，P 8.33400",text)
            self.assertIn("短交替内 2",text)
            self.assertIn("票据偏好 120→60",text)
            self.assertNotIn("首升新票",report(r,0))
            self.assertIn("直接 3 个",report(r,0))
        self.assertEqual(len(details(r)),3)

    def test_six_outputs_only_whitelisted_relative_times(self):
        report = read(tickets([M,F,M],(3,)))
        outputs={}
        class Output(io.StringIO):
            def __exit__(self,*args):
                pass
        def opened(path):
            outputs[path.name]=Output()
            return outputs[path.name]
        with patch("diagnose.private_output",side_effect=opened), patch.object(Path,"mkdir"), \
                patch.object(Path,"exists",return_value=False), patch.object(Path,"rename"), \
                patch.object(Path,"is_symlink",return_value=False):
            diagnose.export(report,Path("private_user"),0)
        self.assertEqual(len(outputs),6)
        # Legacy reason_attempts has integer keys; JSON object keys are strings.
        emitted = json.loads(outputs["summary.json"].getvalue())
        self.assertEqual(emitted["runs"],report["runs"])
        self.assertEqual(emitted["events"],report["events"])
        self.assertEqual(emitted["audit"]["short_detail_n"],1)
        for fp in outputs.values():
            for token in ("private_user","private_identity",str(PRIVATE),str(BASE),"session_ns"):
                self.assertNotIn(token,fp.getvalue())
        csvrows = lambda name:list(csv.DictReader(io.StringIO(outputs[name+".csv"].getvalue())))
        e, = [x for x in csvrows("events") if x["kind"]=="short_present"]
        self.assertEqual(e["up_inflight"],"True")
        self.assertEqual(csvrows("summary")[0]["short_first_inflight_n"],"1")
        self.assertNotIn("首升新票",outputs["report.md"].getvalue())
