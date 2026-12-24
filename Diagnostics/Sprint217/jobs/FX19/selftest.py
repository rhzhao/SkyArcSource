#!/usr/bin/env python3
"""In-memory fixtures only. Never reads or populates stock/run."""
import csv
import io
import json
from pathlib import Path
import unittest
from unittest.mock import patch
import analyze as fx


def fixture(q, k):
    mode = fx.MODES[fx.ORDER[k]]
    shaders = {n+".metal": "a"*64 for n in ("hardware", "clear_dusk", "daylight")}
    meta = dict(spec=f"AA:stream:{q}:28,14:{fx.TAG[k]}", base="AA", left_sea=0, right_sea=0,
                aircraft="Arc07", binary="b"*64, started=10+2*k, sources=shaders, control=shaders)
    size = "%dx%d" % fx.SIZE[q]
    log = f"211 GPU {size} init=1s\n211 28 serial=420 3s\n211 14 serial=840 7s\n1 passed; 0 failed"
    data = {"inputs.json": json.dumps(meta), "ok": str(11+2*k), "checked": "840", "log": log}
    raw, pulse, stages, stream = ([fx.HEAD[name]] for name in ("raw.csv","pulse.csv","stages.csv","stream.csv"))
    for j in range(840):
        ident = 28 if j < 420 else 14
        lib = "hardware" if q == 2 else ("clear_dusk" if ident == 28 else "daylight")
        i = j % 420 - 60
        t = round(1000*i/30)
        active = int(234 <= i <= 273 and mode != "clear")
        layer = int(active and mode == "normal")
        planar = int(i % 11 != 0)
        # Keep a cold spike outside measured windows. Change worst-window location by arm.
        base = q*10 + (ident == 28)
        gpu = base + (100 if i == -60 else 0)
        if mode == "normal" and 234 <= i <= 263:
            gpu += (4 if k == 0 else 2)
        if mode == "clear" and 300 <= i <= 329:
            gpu += 1
        if mode == "direct" and 234 <= i <= 263:
            gpu += 3
        raw.append(f"{ident},{t},0,0,{lib},{q},0,0,A,0,{j+1},{int(k==4)},{gpu},1.2,5000,"
                   + ("true" if j == 0 else "false") + ",0,0")
        pulse.append(f"{j+1},{ident},{t},{mode},{1000*active},{300*layer},{active},0,0,{layer},{planar}")
        for label, name in fx.STAGES.items():
            if (name == "mist" and not layer) or (name == "mirror" and not planar) or (name == "trees" and j%7):
                continue
            stages.append(f"{ident},{j+1},{label},0.1,0.3,0,0.1")
        line = dict.fromkeys(fx.HEAD["stream.csv"].split(","), 0)
        line.update(seq=j, t_ms=2*j, steps=1, limit_bytes=2000, advance_us=22.1,
                    requested=int(j == 0), pending=int(j == 0), jobs_in_flight=int(j == 0),
                    active=int(j > 0), charged_bytes=100*int(j > 0))
        if j == 1:
            line.update(gen_worker=1, uploads=1, upload_resident_bytes=80, upload_charged_bytes=100, upload_us=12.1)
        stream.append(",".join(map(str, line.values())))
    for name, rows in zip(("raw","pulse","stages","stream"), (raw,pulse,stages,stream)):
        data[name+".csv"] = "\n".join(rows)+"\n"
    return data


class Tests(unittest.TestCase):
    def test_complete_synthetic(self):
        # Exercise the loader, hashes, both qualities, every CSV writer and Markdown, without disk output.
        root = Path("/synthetic-FX19")
        files = {}
        names = []
        for q in (1,2):
            for k, tag in enumerate(fx.TAG):
                d = root / f"AA-stream-{q}-{tag}"
                files.update({d/n:b.encode() for n,b in fixture(q,k).items()})
                names.append(d)
        with patch.object(fx, "ROOT", root), patch.object(Path,"glob",return_value=names), \
             patch.object(Path,"is_dir",return_value=True), patch.object(Path,"read_bytes",lambda p:files[p]):
            tables, manifest = fx.calculate()
            self.assertEqual(len(manifest), 12)
            names.pop()
            with self.assertRaisesRegex(ValueError, "missing="):
                fx.calculate()
        self.assertEqual([len(tables[n]) for n in ("poses","paired","windows","selection","holdout","top30")],
                         [10080,1680,1324,16,32,1200])
        for name, rows in tables.items():
            f = io.StringIO()
            fx.write_csv(f, rows)
            f.seek(0)
            self.assertEqual(sum(1 for _ in csv.DictReader(f)), len(rows), name)
        self.assertIn("leg_worst30_normal", fx.summary(tables))
        for row in tables["selection"]:
            if row["scope"] == "leg" and row["contrast"] == "nc":
                self.assertEqual([row[k] for k in ("a_i","b_i","at_a_ms","independent_ms","at_b_ms","selection_span_ms")],
                                 [234,300,90,60,-30,120])
        for row in tables["contrasts"]:
            if row["phase"] == "fixed40":
                self.assertEqual((row["n"],row["nc_ms"],row["nd_ms"],row["nc_heat_mismatch_n"],
                                  row["nd_heat_mismatch_n"]), (40,2.25,-0.75,0,40))
            if row["phase"] == "leg_worst30_normal":
                self.assertEqual((row["first"],row["last"],row["nc_ms"],row["n0_c1_ms"],row["n3_c2_ms"]),
                                 (234,263,3,4,2))
        for row in tables["passes"]:
            if row["phase"] == "warm":
                self.assertEqual(row["upload_resident_bytes_sum"],80 if row["id"] == 28 else 0)
        print("synthetic rows", {k:len(r) for k,r in tables.items()})

    def test_rejections(self):
        data = fixture(1,0)
        for name, old, new in [
            ("checked","840","839"),("ok","11","0"),("inputs.json","Arc07","Arc49"),
            ("log","serial=420","serial=419"),("raw.csv","28,-2000","14,-2000"),
            ("raw.csv","clear_dusk,1","hardware,1"),("raw.csv","111,1.2","nan,1.2"),
            ("pulse.csv","1,28,-2000","1,28,-1967"),("pulse.csv","normal","direct"),
            ("pulse.csv","1,28,-2000","2,28,-2000"),("stages.csv","28,1,Cloud","28,2,Cloud"),
            ("stages.csv","28,1,Cloud","14,1,Cloud"),("stages.csv","Condensation","Cloud volume"),
            ("stages.csv","Planar reflection","Foliage sunlight"),
            ("stream.csv","\n0,0,0,1,","\n1,0,0,1,"),("stream.csv","2000,1,0","2000,0,0"),
            ("stream.csv","80,100,","80,110,")]:
            with self.subTest(name=name, old=old):
                self.assertIn(old,data[name])
                with self.assertRaises(ValueError):
                    fx.parse_run({**data,name:data[name].replace(old,new,1)},1,0)
        for name in fx.HEAD:
            lines = data[name].splitlines()
            for how, rows in (("missing",lines[:-1]), ("extra",lines+[lines[-1]]),
                              ("repeat",lines[:2]+lines[1:]), ("truncated",lines[:-1]+[lines[-1][:-3]])):
                with self.subTest(name=name, how=how), self.assertRaises(ValueError):
                    fx.parse_run({**data,name:"\n".join(rows)+"\n"},1,0)

    def test_cross_run(self):
        runs = [fx.parse_run(fixture(2,k),2,k)[2] for k in range(6)]
        runs[4][14][258]["scissor_px"] += 1
        with self.assertRaisesRegex(ValueError,"id=14 i=258"):
            fx.check_poses(runs)


if __name__ == "__main__":
    unittest.main(verbosity=2)
