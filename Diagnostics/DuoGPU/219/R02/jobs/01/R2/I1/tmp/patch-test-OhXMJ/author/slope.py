#!/usr/bin/env python3
"""Offline, per-run diagnostics. Reads completed exports, writes JSON to stdout."""
import argparse
import csv
import hashlib
import io
import json
import math
from pathlib import Path
from statistics import median
from itertools import combinations

N = 262144
MEMORY = ("contiguous", "scattered", "texlin", "texrand")
RT_SHA = "1fcbc5edfc0687d00037e55df8a1db4f0c6ba343b37ef73f2c70fa12097cb7be"


def require(ok, message):
    if not ok:
        raise ValueError(message)


def finite(value):
    return type(value) in (float, int) and math.isfinite(value) and value >= 0


def close(a, b):
    return finite(a) and finite(b) and math.isclose(a, b, abs_tol=1e-9)


def load(path):
    raw = {name: (path / name).read_bytes() for name in ("checks.json", "device.json", "meter.csv")}
    c = json.loads(raw["checks.json"])
    d = json.loads(raw["device.json"])
    rows = list(csv.DictReader(io.StringIO(raw["meter.csv"].decode()), strict=True))
    keys = ("schema", "build", "run", "status", "mode", "library_sha256", "cancelled")
    require(all(c[k] == d[k] for k in keys) and c["schema"] == 1, "mixed identity")
    require(len(rows) == len(c["tests"]), "CSV length mismatch")
    for row, test in zip(rows, c["tests"]):
        for k, v in row.items():
            expected = c[k] if k in ("run", "mode", "cancelled") else test[k]
            if k.endswith("_ms") and expected is not None:
                require(close(float(v), expected), "CSV time mismatch")
            else:
                text = "" if expected is None else str(expected)
                require(v == (text.lower() if type(expected) is bool else text), "CSV mismatch " + k)
    hashes = {name: hashlib.sha256(data).hexdigest() for name, data in raw.items()}
    return analyse(c, d, hashes)


def analyse(c, d, hashes):
    out = {k: c[k] for k in ("run", "build", "mode", "status", "valid", "drift", "submitted", "completed")}
    out.update(sha256=hashes, blocks=[], slopes=[], contrasts=[], live=c["resources"]["live"],
               use="diagnosis only", incomplete=False)
    ok = c["status"] == "passed"
    if ok:
        require(c["mode"] in ("quick", "full") and c["library_sha256"] == RT_SHA and d["rt"]
                and c["errors"] == 0 and not c["cancelled"] and not c["injected"]
                and c["submitted"] == c["completed"] > 0 and out["live"] == 0, "invalid passing run")
        if int(c["build"]) >= 220:
            require(c["retired"] and c["metadata_stable"] and c["recovery_safe"]
                    and c["seal_before"] == c["seal_after"] == d["app_libraries"]["seal"],
                    "uncertified snapshot")
    samples = {}
    for item in c["samples"]:
        key = (item["block"], item["block_n"])
        if item["role"] != "reference_warmup":
            samples.setdefault(key, []).append(item)
    values = {}
    changed = d["thermal0"] != d["thermal1"]
    for row in c["tests"]:
        test, n = key = (row["test"], row["n"])
        require(key not in values, "duplicate block")
        group = samples.pop(key, [])
        pairs = []
        for role in ("before", "after"):
            controls = [s for s in group if s["role"] == role]
            complete = [s["ordinal"] for s in controls] == [0, 1, 2] and all(
                s["test"] == "writes" and s["n"] == N and s.get("errors") == 0
                and not s.get("cancelled") and finite(s["gpu_ms"]) for s in controls)
            m = median(s["gpu_ms"] for s in controls) if complete else None
            if complete:
                require(close(m, row["control_" + role + "_ms"]), "wrong reference median")
            pairs.append(m)
        a, b = pairs
        incomplete = None in pairs
        thermal = row["thermal0"] != row["thermal1"] or any(
            s.get("thermal0", row["thermal0"]) != row["thermal0"]
            or s.get("thermal1", row["thermal0"]) != row["thermal0"] for s in group)
        drift = not incomplete and not row.get("control_skipped") and abs(b - a) > max(.05, .20 * a)
        changed |= thermal or drift
        out["incomplete"] |= incomplete
        block = dict(test=test, n=n, before_ms=a, after_ms=b, thermal=thermal,
                     writes_drift=drift, incomplete=incomplete, recorded_drift=row["drift"])
        out["blocks"].append(block)
        values[key] = block
        if not ok:
            continue
        require(not incomplete and not row["errors"] and row["drift"] == (thermal or drift),
                "incomplete or inconsistent passing block")
        check = test.startswith("checkTrace")
        count = 2 if check else 16 if test == "repeatWrites" else 8 if c["mode"] == "full" else 4
        order = ([("warmup", 0)] + [("before", i) for i in range(3)]
                 + [("check" if check else "sample", i) for i in range(count)]
                 + [("after", i) for i in range(3)])
        require(order == [(s["role"], s["ordinal"]) for s in group], "wrong sample order")
        require(all(not s.get("errors") and not s.get("cancelled")
                    and ((s["test"], s["n"]) == key or s["role"] in ("before", "after"))
                    and (not s["valid"] or s["role"] == "sample") for s in group), "bad sample")
        points = [(s["ordinal"], s["gpu_ms"]) for s in group if s["valid"]]
        require(len(points) == row["valid"] and all(finite(ms) for _, ms in points), "bad times")
        if check:
            require(not points and row["checks"] == 2, "missing boundary checks")
            continue
        require(test == "empty" or len(points) == count, "missing measurements")
        if points:
            m = median(ms for _, ms in points)
            require(close(m, row["gpu_median_ms"]), "wrong sample median")
            block["median_ms"] = m
        if len(points) > 1:
            # Theil-Sen within a fixed workload. Keep real ordinal gaps.
            block["ms_per_ordinal"] = median((y1 - y0) / (x1 - x0)
                                              for (x0, y0), (x1, y1) in combinations(points, 2))
    out["incomplete"] |= not out["blocks"]
    out["thermal_changed_run"] = d["thermal0"] != d["thermal1"]
    out["observed_drift"] = changed
    if not ok:
        out["use"] = "outcome only, no slope"
        return out
    require(not samples and c["valid"] == sum(t["valid"] for t in c["tests"])
            and changed == c["drift"], "inconsistent run")
    if changed:
        out["use"] = "drift, independent repeat needed"
    full = c["mode"] == "full"
    sizes = [1, 4, 64] if full else [4]
    require(len(values) == (26 if full else 12), "bad workload count")
    def compare(lo, hi, units, delta, kind):
        left, right = values[lo], values[hi]
        diff = right["median_ms"] - left["median_ms"]
        out[kind].append(dict(lo=list(lo), hi=list(hi), delta_ms=diff, units=units,
                               value=diff / delta, signed_nonpositive=diff <= 0,
                               drift_endpoint=left["recorded_drift"] or right["recorded_drift"]))
    for name in MEMORY:
        for a, b in zip(sizes, sizes[1:]):
            compare((name, a << 16), (name, b << 16), "ms/source_MiB", b - a, "slopes")
    for w in sizes:
        for lo, hi in (("contiguous", "scattered"), ("texlin", "texrand")):
            compare((lo, w << 16), (hi, w << 16), "ms", 1, "contrasts")
    for variant in (("Coherent", "Spread") if full else ("Coherent",)):
        compare(("closest" + variant, N), ("narrow" + variant, N), "ms", 1, "contrasts")
    compare(("contiguous", N), ("alu", N), "ms", 1, "contrasts")
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("exports", nargs="+", type=Path, help="directories containing the three files")
    args = ap.parse_args()
    runs = [load(p) for p in args.exports]
    require(len({r["run"] for r in runs}) == len(runs), "duplicate run")
    print(json.dumps(dict(schema=1, runs=runs, scope=[
        "Each run stands alone. No FPS correction or ranking.",
        "Ordinal slopes are median pairwise differences within one measured block.",
        "Working-set slopes include dispatch size and equal-sized writeback.",
        "Contrasts include setup arithmetic. Pure ALU, RT per-ray slopes and overlap are unidentifiable."
    ]), allow_nan=False, indent=2))


if __name__ == "__main__":
    main()
