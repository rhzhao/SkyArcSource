"""Lightweight CPU checks for FX06. No harness, no device."""
import csv
import sys
import unittest
from pathlib import Path
import report as app


def job(direction, seq, heat="1", tag="p", probe="MixPH1building"):
    r = {k:"0" for k in app.CASE}
    r.update(seq=seq, job=str(seq), order=direction, kind="diagnostic", tag=tag,
             baseline="B", probe=probe, heat=heat, valid=1, exclude="", position=1)
    values = [20,14,14,20] if direction=="F" else [14,20,20,14]
    r.update(app.measure([dict(slot=str(i), main_f=x, gpu=x+5)
                          for i,x in enumerate(values) for _ in range(4)], direction))
    return r


class Diagnostics(unittest.TestCase):
    def test_sign_and_heat(self):
        f,r = job("F",1),job("R",3)
        c = dict(f,seq=2,kind="control",probe="B",main_f_delta=-.7,gpu_delta=1.3)
        timeline = [dict(job=str(i),mode=k,started=i*5,end=i*5+1)
                    for i,k in enumerate(["stages","nora-photo","stages"])]
        app.controls([c,f,r])
        pair, = app.pair_rows([r,f],timeline)
        self.assertEqual((pair["F_main_f_delta"],pair["R_main_f_delta"],pair["weak_loo_ms"]),(6,6,6))
        self.assertEqual(pair["triage"],"repeat-priority")
        self.assertEqual(pair["other_modes"],"1")
        self.assertEqual(pair["gap_seconds"],9)
        self.assertEqual(r["main_f_threshold"],.7)
        self.assertEqual(r["gpu_threshold"],1.3)
        r = job("R",3,"0")
        app.controls([c,f,r])
        pair, = app.pair_rows([f,r],timeline)
        self.assertEqual(r["control_n"],0)
        self.assertIn("heat-change",pair["triage"])
        self.assertNotIn("weak_order_ms",pair)
        self.assertEqual(len(list(app.summarize([f,r]))),2)

    def test_case_scope(self):
        f,r = job("F",1),job("R",2,tag="other")
        timeline = [dict(job="a",started=0,end=1),dict(job="b",started=4,end=5)]
        app.controls([f,r])
        pair, = app.pair_rows([r,f],timeline)
        self.assertIn("cross-tag",pair["triage"])
        for change in (dict(id="28"), dict(probe_sha="changed"),dict(probe="MixPH2glass"),
                       dict(lib="clear_dusk"),dict(binary="changed"),dict(quality="1")):
            self.assertEqual(len(list(app.pair_rows([f,dict(r,**change)],timeline))),2)

    def test_sensitivity(self):
        values = ((10,10,30,30),(15,)*4,(15,)*4,(10,10,30,30))
        stats = app.measure([dict(slot=str(i),main_f=x,gpu=x) for i,v in enumerate(values) for x in v],"F")
        self.assertEqual(stats["main_f_drift_pct"],0)
        self.assertEqual(stats["main_f_loo_min"],-5)
        self.assertEqual(stats["main_f_loo_max"],15)
        self.assertEqual(app.ratio(10,11),10)


def check_snapshot(folder):
    with (folder/"blocks.csv").open() as f:
        rows = {(r["job"],r["id"]):r for r in csv.DictReader(f)}
    with (app.STOCK/"stage1.csv").open() as f:
        official = list(csv.DictReader(f))
    checked = 0
    for x in official:
        r = rows[(x["job"],x["id"])]
        sign = -1 if r["order"]=="R" else 1
        for k in ("main_f","gpu"):
            error = abs(sign*float(x[k+"_delta"])-float(r[k+"_pooled"]))
            if error>0.000011:
                raise AssertionError((x["job"],r["id"],k,error))
            checked += 1
    print(f"stage1.csv signed pooled agreement {checked} deltas, {len(official)} blocks")


if __name__=="__main__":
    if len(sys.argv)>1:
        check_snapshot(Path(sys.argv.pop()))
    unittest.main()
