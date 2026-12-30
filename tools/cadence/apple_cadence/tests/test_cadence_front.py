"""Presentation timing and movement controls independent of any particular display."""
import math
import random
import unittest

import diagnose
from cases import analyze, make
from test_experiments import retry
from test_phase import events


class Spacing(unittest.TestCase):
    def test_two_or_three_steps_use_direct_measured_spacing_without_stall_claim(self):
        for shape in ([20.833333,16.666667], [25.,20.833333], [16.667,20.833,20.833],
                      [25.,25.,16.667], [16.667,20.833,25.], [8.333333,25.,16.666667]):
            p = list(shape)*40
            report=analyze(make(p))
            run,=report["runs"]
            wave,=events(report,"bands")
            self.assertEqual((run["bands_n"],run["repeat_n"],run["stall_n"],run["motion_n"]),(1,0,0,0))
            self.assertEqual(wave["band_steps"],len(shape))
            self.assertAlmostEqual(wave["period_mean_ms"],sum(shape),places=3)
            self.assertAlmostEqual((wave["end_display_s"]-wave["display_s"])*1000/wave["cycles"],
                                   wave["period_mean_ms"],places=6)
            self.assertEqual(len(wave["band_pattern_ms"].split()),len(shape))
            self.assertEqual(len(wave["band_example_ms"].split()),9)
            self.assertAlmostEqual(run["direct_err_rms_ms"],0.,places=5)
            if len(shape)==2:
                self.assertAlmostEqual(run["adj_p_rms_ms"],abs(shape[0]-shape[1]),places=4)

    def test_alternating_peak_spacings_are_not_mistaken_for_half_the_cycle(self):
        p=[20.833333,29.166667,16.666667,16.666667,20.833333,29.166667,16.666667]
        for shape in (p,p[::-1]):
            report=analyze(make(shape*14))
            wave,=events(report,"bands")
            self.assertEqual(wave["band_steps"],7)
            self.assertAlmostEqual(wave["period_mean_ms"],150.,places=3)
            self.assertAlmostEqual(wave["first_gap_ms"]+wave["alternate_gap_ms"],150.,places=3)
            self.assertEqual(report["runs"][0]["bands_ge100_n"],1)
            self.assertEqual(report["runs"][0]["ge100_n"],0)

    def test_sparse_small_excursions_have_long_repetition_spacing_but_no_long_interval(self):
        for hz,n in ((120,12),(120,18),(120,36),(60,18),(60,36)):
            base=1000./hz
            p=[base]*(n-1)+[base+4.1666667]
            report=analyze(make(p*14))
            wave,=events(report,"bands")
            r,=report["runs"]
            self.assertEqual((r["bands_ge100_n"],r["ge100_n"],r["stall_n"],r["repeat_n"]),(1,0,0,0))
            self.assertAlmostEqual(wave["period_mean_ms"],sum(p),places=3)

    def test_exact_hundred_millisecond_cycle_and_larger_delay_series(self):
        p=[8.]*11+[12.]
        r=analyze(make(p*18))
        wave,=events(r,"bands")
        self.assertAlmostEqual(wave["period_ms"],100.,places=4)
        self.assertEqual(r["runs"][0]["bands_ge100_n"],1)
        for hz in (60,120):
            q=1000./hz
            for duration in (150.,300.):
                steps=round(duration/q)
                pattern=[q]*(steps-6)+[6*q]
                rows=make(pattern*15+[q]*20)
                for index in range(len(pattern),len(pattern)*15+1,len(pattern)):
                    rows[index]["gpu_start_s"]-=.015
                r=analyze(rows)
                repeat,=events(r,"repeat")
                self.assertEqual(r["runs"][0]["repeat_ge100_n"],1)
                self.assertAlmostEqual(repeat["period_ms"],duration,places=4)

    def test_zero_step_does_not_erase_real_presentation_bands(self):
        p=[20.833333,16.666667]*40
        r=analyze(make(p,[0.,37.5]*40))
        self.assertTrue(events(r,"bands"))
        self.assertTrue(events(r,"same_sim"))
        self.assertFalse(events(r,"stall"))

    def test_no_band_may_span_a_gap_retry_or_zero_receipt(self):
        for cut in ("retry","zero","missing","segment"):
            rows=make([16.667,20.833]*26)
            if cut=="retry":
                retry(rows,26)
            elif cut=="zero":
                rows[26]["present_s"]=0.
            elif cut=="missing":
                rows[26]["received"]=0
            else:
                for row in rows[26:]:
                    row["segment"]=2
            self.assertFalse(events(analyze(rows),"bands"),cut)

    def test_rate_changes_noise_and_small_alternations_remain_unclassified(self):
        rng=random.Random(839271)
        for hz in (60,120):
            q=1000./hz
            for seq in ([q]*175,[q+rng.uniform(-.49,.49) for _ in range(175)],
                        [q-.49,q+.49]*90,[q,q+.1,q+.9]*60,
                        [q+i*.04 for i in range(175)],[q]*80+[2*q]*90):
                report=analyze(make(seq))
                self.assertFalse(events(report,"bands"))
                self.assertFalse(events(report,"stall"))
                self.assertFalse(events(report,"repeat"))

    def test_no_rising_only_or_single_short_excursion_is_a_band(self):
        for p in ([16.667]*90+[20.833]*90, [16.667,20.833]*13, [8.333]*80+[12.5]+[8.333]*80):
            r=analyze(make(p))
            self.assertFalse(events(r,"bands"))
            self.assertFalse(events(r,"stall"))


class Changes(unittest.TestCase):
    def test_adjacent_differences_and_matched_motion_are_separate(self):
        p=[15.,25.,20.,20.]
        r=analyze(make(p,[20.]*4))
        x,=r["runs"]
        self.assertEqual(x["adj_p_n"],3)
        self.assertAlmostEqual(x["adj_p_rms_ms"],math.sqrt(125/3.),places=4)
        self.assertAlmostEqual(x["adj_p_p95_ms"],9.5,places=4)
        self.assertEqual(x["adj_p_max_right"],3)
        self.assertEqual(x["movement_n"],4)
        self.assertAlmostEqual(x["direct_err_rms_ms"],math.sqrt(12.5),places=4)
        self.assertAlmostEqual(x["travel_err_rms_ms"],math.sqrt(12.5),places=4)
        self.assertAlmostEqual(x["travel_err_p95_ms"],5.,places=4)
        self.assertAlmostEqual(x["travel_minus_sim_rms_ms"],0.,places=4)

    def test_exact_hundred_observed_without_a_baseline_or_motion(self):
        r=analyze(make([99.9,100.,100.1],speed=.5))
        x,=r["runs"]
        self.assertEqual((x["ge100_n"],x["ge100_direct_n"],x["first_ge100_right"]),(2,2,3))
        self.assertEqual(x["ge100_stall_n"],0)
        self.assertEqual(x["movement_n"],0)
        self.assertIsNone(x["travel_err_p95_ms"])
        self.assertIsNone(x["travel_minus_sim_p95_ms"])

    def test_bridge_excluded_from_direct_adjacency_without_joining_its_neighbors(self):
        rows=make([20.,20.,50.,50.,20.,20.])
        rows[3]["present_s"]=0.
        r=analyze(rows)
        x,=r["runs"]
        self.assertEqual((x["adj_p_n"],x["adj_p_all_n"]),(2,4))
        self.assertAlmostEqual(x["adj_p_rms_ms"],0.,places=4)
        self.assertAlmostEqual(x["adj_p_all_rms_ms"],math.sqrt(3200.),places=4)
        self.assertEqual((x["ge100_n"],x["ge100_bridge_n"],x["ge100_direct_n"]),(1,1,0))
        self.assertEqual(x["movement_n"],4)
        rows[3]["received"]=0
        r=analyze(rows)
        self.assertEqual(r["audit"]["ge100_n"],0)
        self.assertEqual(sum(x["adj_p_all_n"] for x in r["runs"]),2)

    def test_short_segment_does_not_invent_a_difference(self):
        x,=analyze(make([16.667]))["runs"]
        self.assertEqual(x["adj_p_n"],0)
        for k in ("rms_ms","p95_ms","max_ms","max_right"):
            self.assertIsNone(x["adj_p_"+k])

    def test_five_second_windows_only_count_train_starts_and_local_pairs(self):
        r=analyze(make([25.,15.]*300))
        x,=r["runs"]
        windows=[w for w in r["windows"] if w["window"]in ("0-5s","5-10s","10-15s")]
        self.assertEqual(len(windows),3)
        self.assertEqual(sum(w["intervals"] for w in windows),x["intervals"])
        self.assertEqual(sum(w["adj_p_n"] for w in windows),x["adj_p_n"]-2)
        self.assertEqual(sum(w["bands_n"] for w in windows),x["bands_n"])
        for text in (diagnose.text_report(r,0),diagnose.markdown(r,0)):
            for term in ("ΔP","重复档位","100 ms","位移"):
                self.assertIn(term,text)
        self.assertIn("各拍中位",diagnose.markdown(r,1))
        self.assertIn("合格五秒窗",diagnose.text_report(r,0))
        self.assertTrue(all(w["window_span_s"]>=4.5 for w in diagnose.local_windows(r)))


def timed_cluster(group):
    rows=make([8.333]*28+group+[8.333]*28)
    for i,p in enumerate(group,29):
        r=rows[i]
        wait=(p-8.)/1000.
        begin=r["begin_s"]
        commit=begin+.002+wait
        r.update(acquired_s=begin+.001+wait,commit_s=commit,cpu_end_s=commit+.001,
                 gpu_start_s=commit+.001,gpu_end_s=commit+.003,wait_ms=wait*1000.)
    return rows


class WaitAndBoundaries(unittest.TestCase):
    def test_one_longer_wait_does_not_erase_a_fully_timed_cluster(self):
        for idx in range(6):
            p=[33.333]*6
            p[idx]=41.667
            r=analyze(timed_cluster(p))
            stalls=events(r,"stall")
            self.assertEqual(len(stalls),6)
            self.assertEqual(len({e["right"]for e in stalls}),6)
            self.assertTrue(all(e["basis"]=="wait_flanks" for e in stalls))
            self.assertAlmostEqual(max(e["p_ms"] for e in stalls),41.667,places=3)
            self.assertFalse(events(r,"repeat"))

    def test_wait_requires_valid_measurement_and_no_overlap_with_flanks(self):
        group=[33.333]*2+[41.667]*2+[33.333]*2
        for idx in (27,29,31,35):
            rows=timed_cluster(group)
            rows[idx]["acquired_s"]=""
            r=analyze(rows)
            self.assertFalse(any(e["basis"]=="wait_flanks"for e in events(r,"stall")))
        r=analyze(timed_cluster([41.667]*6))
        self.assertEqual(len(events(r,"stall")),6)
        self.assertTrue(all(e["basis"]=="flanks"for e in events(r,"stall")))
        r=analyze(make([8.333]*28+group+[8.333]*28))
        self.assertFalse(any(e["basis"]=="wait_flanks"for e in events(r,"stall")))

    def test_named_terminal_events_split_and_cannot_masquerade_as_a_retry(self):
        for label in ("trial_interrupted","changed_flight","app_exit","gpu_failed"):
            rows=make([16.667]*20)
            retry(rows,10).update(event=label)
            r=analyze(rows)
            self.assertEqual(r["status"],"partial")
            self.assertEqual(r["audit"]["non_submission"],{label:1})
            self.assertEqual(r["audit"]["bridges"],0)
            self.assertEqual(len(r["runs"]),2)
            self.assertIn(label,diagnose.markdown(r,0))
