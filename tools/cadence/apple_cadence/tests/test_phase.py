"""Synthetic checks of phase, bracketing and endpoint semantics."""
import math
import unittest

from cases import analyze, make
from findings import regular


def events(report, kind):
    return [e for e in report["events"] if e["kind"] == kind]


def times(gaps):
    t = 0.
    for i, dt in enumerate([0., *gaps]):
        t += dt
        yield dict(display_s=t, t_s=t, right=i+1)


class Period(unittest.TestCase):
    def test_full_cycle_at_every_initial_phase_including_neutral_frames(self):
        for pattern in ([19.,19.,45.,45.], [19.,32.,45.,32.], [18.]*3+[46.]*3,
                        [19.,32.,32.,32.,45.,32.,32.,32.]):
            for offset in range(len(pattern)):
                s = (pattern[offset:]+pattern[:offset])*24
                report = analyze(make([32.]*len(s), s))
                train, = events(report,"repeat")
                self.assertAlmostEqual(train["period_ms"],32.*len(pattern),places=4)
                self.assertEqual(train["series"],"推进长短步交替")
                begin, end = train["right"],train["end_right"]
                self.assertEqual(end-begin,train["cycles"]*len(pattern))
                anchor_short = train["anchor_phase"]=="short"
                for n in [begin,end]+[int(x) for x in train["example_submissions"].split()]:
                    self.assertEqual(s[n-2]<32.,anchor_short)
                self.assertNotEqual(s[train["partner_right"]-2]<32.,anchor_short)

    def test_period_takes_presentation_stamps_not_host_or_simulation(self):
        rows = make([32.]*140,[18.,46.]*70)
        for i,r in enumerate(rows):
            lag = .003*math.sin(i/3.)
            r["present_s"] += lag
            r["present_cb_s"] += lag
        train, = events(analyze(rows),"repeat")
        first, last = (rows[train[k]-1] for k in ("right","end_right"))
        elapsed = last["present_s"]-first["present_s"]
        self.assertAlmostEqual(elapsed,train["end_display_s"]-train["display_s"],places=7)
        self.assertAlmostEqual(elapsed*1000./train["cycles"],train["period_mean_ms"],places=7)
        self.assertNotAlmostEqual(train["period_mean_ms"],64.,places=4)

    def test_global_sweep_is_rejected_without_slicing(self):
        for factor in (1.03,1.045):
            gaps = [.1*factor**i for i in range(72)]
            self.assertGreater(max(gaps), 2.*min(gaps))
            self.assertFalse(list(regular(list(times(gaps)))))
            self.assertFalse(list(regular(list(times(gaps[::-1])))))

    def test_neighboring_trains_do_not_share_a_timestamp(self):
        trains = list(regular(list(times([.13]*20+[.33]*20))))
        self.assertEqual(len(trains),2)
        self.assertLess(trains[0][1]["end_right"],trains[1][0]["right"])
        self.assertLess(trains[0][1]["end_display_s"],trains[1][0]["display_s"])

    def test_mixed_magnitude_gaps_share_delay_clock(self):
        sequence = ([16.667]*10+[38.]+[16.667]*10+[42.])*10+[16.667]*15
        report = analyze(make(sequence))
        self.assertEqual((len(events(report,"cadence")), len(events(report,"stall"))),(10,10))
        train, = events(report,"repeat")
        self.assertEqual(train["cycles"],19)
        self.assertAlmostEqual(train["period_min_ms"],204.67,places=4)
        self.assertAlmostEqual(train["period_max_ms"],208.67,places=4)
        self.assertAlmostEqual(train["period_mean_ms"],(10.*208.67+9.*204.67)/19.,places=4)

    def test_longer_timers_are_outside_short_period_scope(self):
        self.assertFalse(list(regular(list(times([3.]*15)))))


class Display(unittest.TestCase):
    def test_60fps_wait_spikes_keep_valid_commits(self):
        rows = make(([16.667]*9+[66.668])*14+[16.667]*15)
        for i,r in enumerate(rows):
            start = r["present_s"]-.090
            wait = .054 if i and i%10==0 and i<=140 else .004
            r.update(begin_s=start, target_s=start+.014, callback_s=start-.001,
                     acquire_s=start+.001, acquired_s=start+.001+wait,
                     sim_end_s=start+.0003, commit_s=start+.003+wait,
                     cpu_end_s=start+.004+wait, wait_ms=wait*1000.)
        report = analyze(rows)
        self.assertEqual(report["status"],"ok")
        self.assertEqual(report["audit"]["invalid_wait"],0)
        self.assertEqual(len(events(report,"stall")),14)
        train, = events(report,"repeat")
        self.assertEqual(train["cycles"],13)

    def test_short_clusters_are_bracketed_not_merged_into_one_freeze(self):
        for count,delay in ((4,120.),(6,150.),(8,95.)):
            report = analyze(make([20.]*45+[delay]*count+[20.]*45))
            self.assertEqual(len(events(report,"stall")),count)
            self.assertTrue(all(e["basis"]=="flanks" for e in events(report,"stall")))
            self.assertAlmostEqual(report["runs"][0]["longest_ms"],delay,places=4)
            self.assertFalse(events(report,"repeat"))

    def test_recurring_grouped_display_bands_and_persistent_rate_change(self):
        for seq in ([16.,16.,50.,50.]*30, [20.]*50+[80.]*100):
            report = analyze(make(seq))
            self.assertFalse(events(report,"stall"))
            self.assertFalse(events(report,"repeat"))

    def test_one_sided_long_frame_and_unobserved_single_zero_tail(self):
        rows = make([16.667,85.]+[16.667]*100)
        rows[-1]["present_s"] = 0.
        report = analyze(rows)
        stall, = events(report,"stall")
        self.assertEqual(stall["basis"],"after")
        self.assertFalse(events(report,"tail"))
        run, = report["runs"]
        self.assertEqual(run["tail_zeros"],1)
        self.assertIsNone(run["tail_observed_ms"])

    def test_run_rate_has_aggregate_time_only(self):
        rate, = events(analyze(make([40.]*80,[20.]*80)), "rate")
        self.assertAlmostEqual(rate["rate_observed_s"],3.2)
        self.assertAlmostEqual(rate["rate_advanced_s"],1.6)
        self.assertEqual(rate["rate_intervals"],80)
        for key in ("p_ms","s_ms","err_ms","gpu_ms","cpu_ms","wait_ms"):
            self.assertNotIn(key, rate)


class Camera(unittest.TestCase):
    def test_four_frame_wobble_preserves_step_and_cycle(self):
        for phase in range(4):
            rows = make([20.]*160)
            for i,r in enumerate(rows):
                a = math.radians(.2*math.sin((phase+i)*math.pi*.5))
                r.update(look_x=math.sin(a),look_z=-math.cos(a))
            report = analyze(rows)
            run, = report["runs"]
            self.assertGreater(run["camera_n"],140)
            self.assertAlmostEqual(run["look_step_p95_deg"],.20,places=4)
            self.assertAlmostEqual(run["look_p95_deg"],.20,places=4)
            train, = events(report,"repeat")
            self.assertEqual(train["series"],"视向往复")
            self.assertAlmostEqual(train["period_ms"],80.,places=4)

    def test_two_adjacent_steps_neither_disappear_nor_generate_echoes(self):
        rows = make([20.]*120)
        for i,r in enumerate(rows):
            a = math.radians(.15*min(2,max(0,i-49)))
            r.update(look_x=math.sin(a),look_z=-math.cos(a))
        report = analyze(rows)
        jumps = events(report,"camera")
        self.assertEqual([e["right"] for e in jumps],[51,52])
        self.assertAlmostEqual(sum(e["look_residual"] for e in jumps),.30,places=4)
        self.assertFalse(events(report,"repeat"))

    def test_four_frame_velocity_residual_is_distinct_from_rotation(self):
        rows = make([20.]*160)
        a = 0.
        for i,r in enumerate(rows):
            if i:
                a += math.radians(.02 if (i-1)%4 < 2 else .14)
            r.update(look_x=math.sin(a),look_z=-math.cos(a))
        report = analyze(rows)
        run, = report["runs"]
        self.assertAlmostEqual(run["look_step_p95_deg"],.14,places=4)
        self.assertAlmostEqual(run["look_p95_deg"],.06,places=4)
        train, = events(report,"repeat")
        self.assertAlmostEqual(train["period_ms"],80.,places=4)

    def test_alternating_direction_and_translation_keep_physical_step(self):
        for name in ("look","eye","up"):
            rows = make([20.]*120)
            a = math.radians(.20)
            for r in rows[::2]:
                if name=="look":
                    r.update(look_x=math.sin(a),look_z=-math.cos(a))
                elif name=="eye":
                    r["eye_y"] += .025
                else:
                    r.update(up_x=math.sin(a),up_y=math.cos(a))
            report = analyze(rows)
            run, = report["runs"]
            if name=="eye":
                self.assertAlmostEqual(run["eye_step_p95_mm"],25.,places=4)
                self.assertAlmostEqual(run["eye_p95_mm"],25.,places=4)
            else:
                self.assertAlmostEqual(run[name+"_p95_deg"],.2,places=4)
            train, = events(report,"repeat")
            self.assertAlmostEqual(train["period_ms"],40.,places=4)

    def test_synchronized_smooth_turn_and_fractional_display_clock(self):
        turn = lambda t: 25.*math.sin(.6*t)
        rows = make([16.667,33.334]*120,yaw=turn,body=turn)
        for r in rows:
            a = math.radians(15.*math.sin(.6*r["sim_s"]))
            r.update(up_x=math.sin(a),up_y=math.cos(a))
        run, = analyze(rows)["runs"]
        for k in ("camera_n","roll_n","eye_n","repeat_n","stall_n","motion_n"):
            self.assertEqual(run[k],0)

    def test_smooth_turning_point_with_no_large_adjacent_rate_change(self):
        for dt in (.04,.05):
            rows = make([dt*1000.]*80, yaw=lambda t: 4.*math.sin(3.*(t-39.5*dt)))
            report = analyze(rows)
            self.assertGreater(report["runs"][0]["look_wide_gt01_n"],0)
            self.assertFalse(events(report,"camera"))
