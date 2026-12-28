"""Clock signatures are evidence, not a score. Synthetic examples only."""
import csv
import io
import json
from pathlib import Path
import unittest
from unittest.mock import patch

import diagnose
from cases import BASE, FIELDS, PRIVATE, analyze, command, csv_bytes, make
from test_experiments import retry
from test_phase import events
from test_short_alternation import read, tickets


PATTERN = [16.668, 20.835, 29.169, 16.668]


class FourBeat(unittest.TestCase):
    def test_measured_peak_not_simulation_or_callback(self):
        rows = make(PATTERN, [18.] * 4)
        rows[3].update(gpu_end_s=rows[3]["present_s"]-.011, hud=2)
        rows[1]["present_cb_s"] += .08
        report = analyze(rows)
        a = report["audit"]
        e, = events(report, "four_beat")
        self.assertEqual((a["four_windows_n"], a["four_n"]), (1, 1))
        self.assertEqual((e["four_start"], e["left"], e["right"], e["four_end"]), (1, 3, 4, 5))
        self.assertEqual(e["four_p_ms"], "16.66800 20.83500 29.16900 16.66800")
        self.assertEqual(e["four_hud"], "0 0 2 0")
        self.assertEqual(a["four_peak_hud_n"], 1)
        self.assertEqual(a["four_hud_clear_n"], 0)
        self.assertAlmostEqual(e["g_ms"], 20.169, places=4)
        self.assertAlmostEqual(e["delta_delivery_ms"], 9., places=4)
        self.assertAlmostEqual(e["s_ms"], 18.)
        self.assertAlmostEqual(e["sim_s"], .054)
        self.assertAlmostEqual(e["four_start_sim_s"], 0.)
        self.assertAlmostEqual(e["four_end_sim_s"], .072)
        self.assertIsNone(e["four_gap_ms"])
        self.assertIsNone(e["four_previous_right"])
        self.assertEqual(analyze(make([18.]*4, PATTERN))["audit"]["four_n"], 0)

    def test_both_sides_of_each_strict_ten_ns_boundary(self):
        for i in range(4):
            for sign in (-1, 1):
                for d, want in ((.34999, 1), (.35, 0), (.35001, 0)):
                    p = PATTERN.copy()
                    p[i] += sign*d
                    self.assertEqual(analyze(make(p))["audit"]["four_n"], want, (i, sign, d))

    def test_window_is_a_slide_not_an_exclusive_chunk_or_period_claim(self):
        p = PATTERN + PATTERN[1:] + [21.] + PATTERN
        a = analyze(make(p))
        x, y, z = events(a, "four_beat")
        self.assertEqual([e["right"] for e in (x,y,z)], [4, 7, 12])
        self.assertEqual([e["four_previous_right"] for e in (x,y,z)], [None, 4, 7])
        self.assertAlmostEqual(y["four_gap_ms"], sum(PATTERN[1:]), places=4)
        self.assertAlmostEqual(z["four_gap_ms"], sum(PATTERN)+21., places=4)
        self.assertEqual(a["audit"]["four_hud_clear_n"], 3)
        self.assertEqual(a["audit"]["four_windows_n"], len(p)-3)
        self.assertEqual(a["audit"]["bands_n"], 0)
        self.assertEqual(a["audit"]["repeat_n"], 0)

    def test_no_bridge_on_gaps_zero_receipt_or_profile_change(self):
        for field, value in (("received",0), ("present_s",0), ("present_cb_s",0),
                             ("thermal",2), ("segment",2), ("weather",1), ("low_power",1),
                             ("history",1), ("reset",1), ("dropped",1)):
            rows = make(PATTERN)
            rows[2][field] = value
            a = analyze(rows)
            self.assertEqual(a["audit"]["four_windows_n"], 0, field)
            self.assertFalse(events(a, "four_beat"), field)
        rows = make([16.668, 10, 10.835, 29.169, 16.668])
        for what in ("retry", "unknown", "zero", "omitted"):
            b = [dict(row) for row in rows]
            if what == "retry":
                retry(b, 2)
            elif what == "omitted":
                del b[2]
            elif what == "unknown":
                b[2]["received"] = 0
            else:
                b[2]["present_s"] = 0
            self.assertFalse(events(analyze(b), "four_beat"), what)

    def test_reset_gap_clock_on_zero_and_retry_even_in_one_run(self):
        for case in ("retry","zero"):
            rows = make(PATTERN + [11., 13.] + PATTERN)
            if case == "retry":
                retry(rows,5)
            else:
                rows[5]["present_s"] = 0
            a = analyze(rows)
            x,y = events(a, "four_beat")
            self.assertIsNone(y["four_gap_ms"])
            self.assertIsNone(y["four_previous_right"])
            self.assertEqual(a["audit"]["four_windows_n"],2)

    def test_periodic_short_and_switch_evidence_remain_separate(self):
        r = read(tickets(PATTERN + [12.501,25.002]*4, (2,)))
        beat, = events(r,"four_beat")
        self.assertEqual(beat["slot_pref_hz"],120)
        self.assertEqual(beat["right"],4)
        self.assertEqual(len(events(r, "short_alternation")),1)
        self.assertEqual(len(events(r, "slot_switch")),1)
        self.assertEqual(r["audit"]["short_direct_n"],4)
        self.assertEqual(r["audit"]["four_n"],1)

    def test_invalid_gpu_or_hud_fields_are_unknown(self):
        rows = make(PATTERN)
        rows[2]["completed"] = 0
        rows[3]["hud"] = 16
        rows[1]["hud"] = -1
        a = analyze(rows)
        e, = events(a, "four_beat")
        self.assertEqual(e["four_hud"], "? 0 ? 0")
        self.assertIsNone(e["delta_delivery_ms"])
        self.assertIsNone(e["g_ms"])
        self.assertEqual(a["audit"]["four_hud_known_n"], 0)
        self.assertEqual(a["audit"]["four_peak_hud_known_n"], 0)
        self.assertEqual(a["audit"]["four_hud_clear_n"], 0)
        rows[3]["hud"] = 4
        a = analyze(rows)
        self.assertEqual(a["audit"]["four_peak_hud_known_n"],1)
        self.assertEqual(a["audit"]["four_peak_hud_n"],1)
        self.assertEqual(a["audit"]["four_hud_known_n"],0)
        a = analyze(csv_bytes(rows,fields=[f for f in FIELDS if f!="hud"]))
        self.assertEqual(events(a,"four_beat")[0]["four_hud"],"? ? ? ?")
        self.assertEqual(a["audit"]["four_hud_clear_n"],0)

    def test_duplicates_and_filtered_or_split_sources(self):
        rows = make(PATTERN)
        a = analyze(rows,rows,arc07=True)
        self.assertEqual(a["audit"]["four_n"],1)
        b = make(PATTERN,session=PRIVATE+1)
        for r in b:
            r["aircraft"] = 49
        self.assertEqual(analyze(rows,b)["audit"]["four_n"],2)
        self.assertEqual(analyze(rows,b,arc07=True)["audit"]["four_n"],1)
        self.assertEqual(analyze(rows[:3],b[3:])["audit"]["four_n"],0)

    def test_reports_are_limited_and_keep_relative_times(self):
        rows = make(PATTERN*3)
        result = analyze(rows)
        for render in (diagnose.markdown, diagnose.text_report):
            for cap in (0,1,8):
                txt = render(result,cap)
                self.assertIn("出现 3 次",txt)
                self.assertEqual(txt.count("第三拍 #"),min(cap,3))
        code,out,err = command(csv_bytes(rows),"--json","--arc07","--top","0")
        self.assertEqual(code,0,err)
        self.assertEqual(len(events(json.loads(out),"four_beat")),3)
        for token in (str(PRIVATE),str(BASE),"private_user","private_identity","session_ns","present_cb_s"):
            self.assertNotIn(token,out)
        class Output(io.StringIO):
            def __exit__(self,*args):
                pass
        stream=Output()
        with patch("diagnose.private_output",return_value=stream):
            diagnose.save_table(Path("ignored"),result["events"],diagnose.TABLES[2][2])
        hits = [r for r in csv.DictReader(io.StringIO(stream.getvalue())) if r["kind"]=="four_beat"]
        self.assertEqual([r["right"] for r in hits],["4","8","12"])
        self.assertEqual(hits[1]["four_previous_right"],"4")
