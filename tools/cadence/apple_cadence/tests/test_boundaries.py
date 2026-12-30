"""Apple native timing boundaries and optional target-admission counters."""
import math
import unittest

import diagnose
from cases import analyze, csv_bytes, FIELDS, make
from findings import regular
from test_phase import events, times


def flagged(rows):
    return csv_bytes(rows, fields=[*FIELDS,"aq_mode","use_rate","later_column"])


class Admission(unittest.TestCase):
    def test_v1_and_old_v2_do_not_guess_admission_from_timing(self):
        rows=make([20.]*18)
        for r in rows:
            r.update(clock=4, step_ms=19.)
        for legacy in (False,True):
            result=analyze(csv_bytes(rows,legacy=legacy))
            self.assertEqual(result["status"],"ok")
            for group in [result["audit"], *result["runs"], *result["windows"]]:
                self.assertEqual(group["submitted"],group["use_rate_unknown_n"])
                self.assertEqual(group["use_rate_1_n"]+group["use_rate_0_n"],0)

    def test_optional_column_and_step_difference_have_distinct_denominators(self):
        rows=make([20.]*10)
        for r,flag in zip(rows,[0,1,1,1,0,1,"",2,"x",1]):
            r["use_rate"]=flag
        rows[2]["raw_ms"]=19.
        rows[3]["step_ms"]=""
        rows[5]["raw_ms"]=-1.
        rows[9]["present_s"]=0.
        rows[-1].update(use_rate=0,event="live_end",submission=0)
        result=analyze(flagged(rows))
        self.assertEqual(result["status"],"ok")
        self.assertEqual(len(result["runs"]),1)
        first60=next(w for w in result["windows"] if w["window"]=="first60")
        for g in (result["audit"], result["runs"][0], first60):
            self.assertEqual((g["use_rate_1_n"],g["use_rate_0_n"],g["use_rate_unknown_n"]),(5,2,3))
            self.assertEqual((g["use_rate_checked_n"],g["use_rate_changed_n"]),(3,1))
        self.assertEqual(events(result,"receipt_zero")[0]["use_rate"],1)
        self.assertNotIn("use_rate",events(result,"attempt")[0])
        self.assertIn("use_rate",diagnose.text_report(result,0))
        self.assertIn("use_rate=1",diagnose.markdown(result,0))

    def test_mixed_headers_ignore_menu_and_keep_continuous_clock(self):
        rows=make([20.]*22)
        for i,r in enumerate(rows):
            r["use_rate"]=i%2
        rows[0]["live"]=0
        report=analyze(flagged(rows[11:]), csv_bytes(rows[:11]),flagged(rows[11:]))
        self.assertEqual(len(report["runs"]),1)
        a=report["audit"]
        self.assertEqual((a["intervals"],a["duplicates"],a["use_rate_1_n"],a["use_rate_0_n"],
                          a["use_rate_unknown_n"]),(21,12,6,6,10))
        self.assertEqual(a["excluded"],{"not_live":1})


class Drift(unittest.TestCase):
    def test_recover_flat_flanks_without_reporting_sweep(self):
        sweep=[.110*1.015**k for k in range(1,56)]
        for ds in (sweep,sweep[::-1]):
            self.assertFalse(list(regular(list(times(ds)))))
            trains=list(regular(list(times([.110]*90+ds+[.249]*40))))
            self.assertEqual(len(trains),2)
            first,last=trains
            self.assertLess(first[1]["end_right"],last[0]["right"])
            for train,expected in zip(trains,(110.,249.)):
                self.assertAlmostEqual(train[1]["period_mean_ms"],expected,places=5)
        self.assertFalse(list(regular(list(times([.110]*5+sweep+[.249]*5)))))

    def test_ramp_separates_two_stable_motion_phases(self):
        p,s=[],[]
        for dt in [16.667]*20+[16.667*1.024**i for i in range(1,36)]+[38.2]*20:
            gap=max(9.,.25*dt)
            p.extend([dt]*6)
            s.extend([dt-gap,dt,dt,dt+gap,dt,dt])
        result=analyze(make(p,s))
        trains=events(result,"repeat")
        self.assertEqual(len(trains),2)
        for e,period in zip(trains,(100.002,229.2)):
            self.assertEqual(e["series"],"推进长短步交替")
            self.assertAlmostEqual(e["period_mean_ms"],period,places=4)
        self.assertLess(trains[0]["end_right"],trains[1]["right"])


class Display(unittest.TestCase):
    def test_3_direct_flanks_and_longer_cluster_keep_individual_gaps(self):
        for left,k,right in ((3,6,40),(40,6,3),(40,8,40)):
            d=analyze(make([16.667]*left+[150.]*k+[16.667]*right))
            self.assertEqual(len(events(d,"stall")),k)
            self.assertAlmostEqual(d["runs"][0]["longest_ms"],150.,places=4)
            self.assertFalse(events(d,"repeat"))

    def test_zero_is_an_observed_bridge_but_missing_receipt_is_a_boundary(self):
        rows=make([16.667]*40+[150.]*6+[16.667]*40)
        rows[39]["present_s"]=0.
        rep=analyze(rows)
        self.assertEqual((len(events(rep,"bridge")),len(events(rep,"stall"))),(1,6))
        rows[39].update(received=0,present_s="NaN",present_cb_s="NaN")
        rep=analyze(rows)
        self.assertEqual(rep["status"],"partial")
        self.assertFalse(events(rep,"bridge"))
        self.assertFalse(events(rep,"stall"))

    def test_sustained_rate_or_few_samples_do_not_form_a_cluster(self):
        for seq in ([20.]*2+[150.]*6+[20.]*40,[20.]*40+[150.]*20+[20.]*40):
            self.assertFalse(events(analyze(make(seq)),"stall"))

    def test_33ms_every_tenth_interval_requires_a_timed_wait(self):
        rows=make(([8.333]*9+[33.333])*14+[8.333]*15)
        self.assertFalse(events(analyze(rows),"stall"))
        for i,r in enumerate(rows):
            start=r["begin_s"]
            wait=.025 if i and i%10==0 and i<=140 else .002
            r.update(target_s=start+.008,acquired_s=start+.001+wait,
                     commit_s=start+.002+wait,cpu_end_s=start+.003+wait,wait_ms=1000.*wait)
        report=analyze(rows)
        self.assertEqual(len(events(report,"stall")),14)
        self.assertEqual(len(events(report,"repeat")),1)
        for r in rows[10:141:10]:
            r["acquired_s"]=""
        self.assertFalse(events(analyze(rows),"stall"))
        for r in rows[10:141:10]:
            r["acquired_s"]=r["commit_s"]+.005
        self.assertFalse(events(analyze(rows),"stall"))


class Camera(unittest.TestCase):
    def test_three_consecutive_steps(self):
        rows=make([20.]*120)
        for i,r in enumerate(rows):
            angle=math.radians(.15*min(3,max(0,i-49)))
            r.update(look_x=math.sin(angle),look_z=-math.cos(angle))
        jumps=events(analyze(rows),"camera")
        self.assertEqual([e["right"] for e in jumps],[51,52,53])
        for e in jumps:
            self.assertAlmostEqual(e["look_residual"],.15,places=5)
        rows[51]["look_x"]=""
        self.assertFalse(events(analyze(rows),"camera"))

    def test_six_frame_wobble_with_airframe_control(self):
        for offset in range(6):
            rows=make([20.]*180)
            for i,r in enumerate(rows):
                pos=(i+offset)%6
                angle=math.radians(.2*min(pos,6-pos))
                r.update(look_x=math.sin(angle),look_z=-math.cos(angle))
            report=analyze(rows)
            train,=events(report,"repeat")
            self.assertAlmostEqual(train["period_mean_ms"],120.,places=4)
            self.assertAlmostEqual(report["runs"][0]["look_p95_deg"],.2,places=4)
        for i,r in enumerate(rows):
            pos=(i+offset)%6
            half=math.radians(-.1*min(pos,6-pos))
            r.update(qy=math.sin(half),qw=math.cos(half))
        sync=analyze(rows)
        self.assertFalse(events(sync,"camera"))
        self.assertFalse(events(sync,"repeat"))

    def test_intervening_steady_frames_do_not_inherit_isolated_spikes(self):
        rows=make([16.667]*120)
        a=0.
        for i,r in enumerate(rows):
            if i:
                a+=math.radians(.05 if i%4==0 else .005)
            r.update(look_x=math.sin(a),look_z=-math.cos(a))
        report=analyze(rows)
        jumps=events(report,"camera")
        self.assertGreater(len(jumps),20)
        self.assertTrue(all(e["look_step"]>.04 for e in jumps))
        self.assertLessEqual(report["runs"][0]["look_gt01_n"],30)
