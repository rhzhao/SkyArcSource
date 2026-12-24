"""Reduce 181 moving counters. These serial captures never measure presentation FPS."""
import csv
import json
import math
from pathlib import Path
from statistics import median
import sys

from reduce import read as rows, write


def read_sweep(run):
    info = json.loads((run / "run.json").read_text())
    if info["build"] != 181 or info["mode"] != "sweep" or info["ids"] != ["06"]:
        raise ValueError(f"{run}: expected a build 181 sweep for 06")
    counters = {}
    for r in rows(run / "data/stages.csv"):
        key = (r["id"], int(r["repeat"]))
        phases = counters.setdefault(key, {})
        if r["stage"] in phases:
            raise ValueError(f"{run}: duplicate stage {key}")
        phases[r["stage"]] = (float(r["v_ms"]), float(r["f_ms"]))
    frames = []
    for r in rows(run / "data/flight.csv"):
        key = (r["id"], int(r["rep"]))
        if key[1] == 0:  # The startup frame has no matched counter record.
            continue
        if key[0] != "06" or r["variant"] != info["arms"] or any(
            int(r[col]) != v for col, v in zip(
                "quality rt fx w h out_w out_h low_power interrupted mist_test full_mirror status".split(),
                (1, 1, 1, 1536, 1081, 2853, 2007, 0, 0, 0, 0, 4))
        ):
            raise ValueError(f"{run}: different configuration {key}")
        phases = counters.pop(key)
        gpu = (float(r["gpu_end_s"]) - float(r["gpu_start_s"])) * 1000
        if not math.isfinite(gpu) or gpu <= 0:
            raise ValueError(f"{run}: invalid GPU duration {key}")
        frame = dict(t=float(r["t"]), thermal=r["thermal"], streaming=int(r["streaming"]),
                     gpu=gpu, encode=float(r["encode_ms"]), leaf_draw=int("Foliage sunlight" in phases))
        for tag, name in (("main", "Survey and flight"), ("mirror", "Planar reflection"),
                          ("leaf", "Foliage sunlight"), ("compose", "Composite")):
            # A cached leaf map has zero new work. Other required stages must be present.
            times = phases.get(name, (0., 0.)) if tag == "leaf" else phases[name]
            frame[tag + "_v"], frame[tag + "_f"] = times
        frames.append(frame)
    if counters or not frames:
        raise ValueError(f"{run}: unmatched counters or empty sweep")
    for second in sorted(set(math.floor(r["t"]) for r in frames)) + ["measured"]:
        group = [r for r in frames if (r["t"] >= 0 if second == "measured" else math.floor(r["t"]) == second)]
        yield dict(run=run.name, variant=info["arms"], burst=int(info["burst"]), second=second,
                   heat="/".join(sorted(set(r["thermal"] for r in group))), frames=len(group),
                   pending=sum(r["streaming"] for r in group), leaf_draws=sum(r["leaf_draw"] for r in group),
                   **{k + "_ms": round(median(r[k] for r in group), 4) for k in group[0]
                      if k not in {"t", "thermal", "streaming", "leaf_draw"}})



if __name__ == '__main__':
    root=Path(sys.argv[1])
    rows_out=[r for arm in ('A','F','H','G','End') for r in read_sweep(root/('move06'+arm))]
    write(root/'move06.csv', rows_out)
    for r in rows_out:
        if r["second"]=="measured":
            print(r["run"],r["heat"],r["frames"],r['pending'],r['leaf_draws'],r['gpu_ms'],r['main_f_ms'],r['leaf_f_ms'])
