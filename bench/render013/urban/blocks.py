"""Offline review of four-run experiments. Retain rejected and interrupted runs."""
from pathlib import Path
from statistics import mean
import json
import sys

from report import rows, write


def block(root, prefix, order):
    out = {"batch": prefix, "order": order}
    tests = {"A": [], "X": []}
    heat = set()
    for index, arm in enumerate(order, 1):
        name = prefix + str(index) + arm
        run = root / name
        if not (run / "data/results.csv").exists():
            out["reason"] = f"Incomplete {name}"
            return out
        info = json.loads((run / "run.json").read_text())
        expected = "A" if arm == "B" else arm
        frames = rows(run / "data/flight.csv")
        if not (info["mode"] == "city" and info["build"] == 179 and info["burst"] == (arm == "B")
                and info["ids"] == ["06"] and info["arms"] == expected
                and all(r["id"] == "06" and r["variant"] == expected for r in frames)):
            raise ValueError(f"{name} not a matching 06 run")
        stamps = [float(r["present_s"]) for r in frames if float(r["t"]) >= 0]
        if not stamps or stamps[0] <= 0 or any(a >= b for a, b in zip(stamps, stamps[1:])):
            raise ValueError(f"{name} invalid presentation timestamps")
        heat.update(r["thermal"] for r in frames)
        row, = [r for r in rows(run / "data/results.csv") if r["id"] == "06"]
        if int(row["missing"]) or int(row["bad_gpu"]):
            raise ValueError(name)
        tests["A" if arm == "A" else "X"].append(row)
    out["heat"] = "/".join(sorted(heat))
    reasons = [] if len(heat) == 1 and heat.issubset({"0", "1", "2"}) else ["heat"]
    for tag, group in tests.items():
        a, b = [float(r["fps"]) for r in group]
        drift = abs(b / a - 1) * 100
        out[tag + "_drift_pct"] = round(drift, 3)
        if drift >= 10:
            reasons.append(tag + " drift")
    out["reason"] = ", ".join(reasons) if reasons else "matched"
    for field in ("fps", "worst_1s", "p95", "streaming_pct", "encode_p95", "drawable_p95"):
        a, x = [mean(float(r[field]) for r in tests[k]) for k in ("A", "X")]
        out["A_" + field], out["X_" + field] = round(a, 4), round(x, 4)
        out["delta_" + field] = round(x - a, 4)
    return out


if __name__ == "__main__":
    root = Path(sys.argv[1])
    profiles = [("burst", "ABBA"), ("redo", "BAAB"), ("leaf1", "ACCA"),
                ("leaf2", "CAAC"), ("leaf3", "CAAC"), ("leaf4", "CAAC")]
    table = [block(root, *profile) for profile in profiles]
    fields = dict.fromkeys((k for row in table for k in row), "")
    write(root / "moving-179.csv", [{**fields, **row} for row in table])
    for r in table:
        print(*(r.get(k, "-") for k in ("batch", "reason", "A_fps", "X_fps",
                                         "delta_fps", "delta_worst_1s", "delta_p95")))
