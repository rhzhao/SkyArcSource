#!/usr/bin/env python3
"""MacUmbra374 timing analysis. Reads only timing.csv, trace.tsv and complete.txt.

python3 -B analyze_time.py --out NEW.json RUN1 ... RUN4|RUN8   (chronological order)

Any missing, unpaired or implausible record aborts with exit 1 and writes nothing.
"""
import argparse
import csv
import json
import math
import re
import sys
from pathlib import Path
from statistics import mean, median, stdev

FIRST, STAT, LAST = -75, -45, 44
KS = list(range(FIRST, LAST + 1))
PATTERNS = (("off", "on", "on", "off"),
            ("off", "on", "on", "off", "on", "off", "off", "on"))
TIMING = "route,k,gpu_start_s,gpu_end_s,host_start_s,host_encoded_s,host_submit_s,host_wait_s".split(",")
TRACE = ("route k tick pose_s pos rotation velocity eye view_projection cloud sun period library clear city "
         "planar reset phase stream folio selected triangles batches rejected active").split()
FIXED = {"period": "1", "library": "3", "clear": "true", "city": "true", "stream": "false"}
BUDGET_MS = 1000 / 60
LONG_FACTOR = 1.5
# Frames -47 and -46 supply the boundary of the first interval and jitter, so they are not exempt.
FOLIO_EXEMPT_BEFORE = STAT - 2


class Invalid(Exception):
    pass


def need(ok, text):
    if not ok:
        raise Invalid(text)


def table(path, delimiter, header, routes):
    with path.open(newline="", encoding="utf-8") as f:
        rows = list(csv.reader(f, delimiter=delimiter, quoting=csv.QUOTE_NONE, strict=True))
    need(rows and rows[0] == header, f"{path}: unexpected header")
    rows = rows[1:]
    expected = [(f"{r:02}", str(k)) for r in routes for k in KS]
    need(len(rows) == len(expected), f"{path}: {len(rows)} rows, expected {len(expected)}")
    for n, (row, key) in enumerate(zip(rows, expected), 2):
        need(len(row) == len(header), f"{path}:{n}: {len(row)} columns, expected {len(header)}")
        need(tuple(row[:2]) == key, f"{path}:{n}: frame {row[:2]}, expected {list(key)}")
    return rows


def load(folder):
    text = (folder / "complete.txt").read_text(encoding="utf-8").strip()
    m = re.fullmatch(r"Arc07 timing (off|on) \[(\d+(?:, \d+)*)\]", text)
    need(m, f"{folder}: not a completed Arc07 timing run: {text!r}")
    arm, routes = m[1], [int(x) for x in m[2].split(", ")]
    need(len(set(routes)) == len(routes), f"{folder}: repeated route {routes}")
    suffix = re.search(r"-(off|on)$", folder.name)
    need(not suffix or suffix[1] == arm, f"{folder}: folder name contradicts recorded arm {arm}")

    trace, tick = {}, None
    for row in table(folder / "trace.tsv", "\t", TRACE, routes):
        d = dict(zip(TRACE, row))
        r, k = int(d["route"]), int(d["k"])
        at = f"{folder}/trace.tsv route {r:02} k {k}"
        for name, value in FIXED.items():
            need(d[name] == value, f"{at}: {name}={d[name]}, expected {value}")
        need(d["reset"] == ("true" if k == FIRST else "false"), f"{at}: reset={d['reset']}")
        need(not re.search(r"nan|inf", " ".join(row), re.I), f"{at}: non-finite value")
        need(k == FIRST or int(d["tick"]) > tick, f"{at}: tick did not advance")
        tick = int(d["tick"])
        trace[r, k] = d

    frames, before = {}, None
    for row in table(folder / "timing.csv", ",", TIMING, routes):
        r, k = int(row[0]), int(row[1])
        at = f"{folder}/timing.csv route {r:02} k {k}"
        t = [float(x) for x in row[2:]]
        need(all(map(math.isfinite, t)), f"{at}: non-finite time")
        start, end, h0, encoded, submit, wait = t
        need(0 < start < end, f"{at}: invalid GPU receipt")
        need(0 <= h0 <= encoded <= submit <= wait, f"{at}: host times out of order")
        need(end - start <= wait - submit, f"{at}: GPU span exceeds submit-to-wait span")
        if before:
            need(start >= before[0] and end > before[1], f"{at}: GPU receipts out of order")
            need(h0 >= before[4] and wait >= before[5], f"{at}: host frames out of order")
            if k == FIRST:
                need(start >= before[1] and h0 >= before[5], f"{at}: previous route was not drained")
        if k >= FIRST + 3:
            need(h0 >= frames[r, k - 3][5], f"{at}: more than three frames in flight")
        frames[r, k] = before = t
    return {"path": str(folder), "arm": arm, "order": routes, "trace": trace, "frames": frames,
            "gpu": (frames[routes[0], FIRST][0], before[1])}


def compare_traces(runs):
    """Raw text of every column must match at every frame, in every run."""
    a, explained = runs[0], []
    for n, b in enumerate(runs[1:], 2):
        for key, x in a["trace"].items():
            y = b["trace"][key]
            for name in (c for c in TRACE if x[c] != y[c]):
                # Foliage rebuild depends on the preceding route, so a different order may move it in warmup.
                need(name == "folio" and a["order"] != b["order"] and key[1] < FOLIO_EXEMPT_BEFORE,
                     f"trace mismatch: run 1 vs {n}, route {key[0]:02} k {key[1]}, {name}: {x[name]} vs {y[name]}")
                explained.append({"run": n, "route": key[0], "k": key[1], "column": name, "run_1": x[name],
                                  "this_run": y[name], "reason": "route order differs, warmup only, not measured"})
    return explained


def quantile(values, q):
    v = sorted(values)
    p = (len(v) - 1) * q
    i = int(p)
    return v[i] + (v[min(i + 1, len(v) - 1)] - v[i]) * (p - i)


def series(run, route):
    f = [run["frames"][route, k] for k in range(STAT - 2, LAST + 1)]
    interval = [(b[1] - a[1]) * 1000 for a, b in zip(f, f[1:])]
    return {"busy": [(b[1] - max(b[0], a[1])) * 1000 for a, b in zip(f[1:], f[2:])],
            "latency": [(x[1] - x[0]) * 1000 for x in f[2:]],
            "interval": interval[1:],
            "jitter": [abs(b - a) for a, b in zip(interval, interval[1:])]}


def summarize(s, threshold):
    out = {}
    for key, name in (("busy", "gpu_busy"), ("latency", "cb_latency"),
                      ("interval", "completion_interval"), ("jitter", "interval_jitter")):
        v = s[key]
        out.update({f"{name}_mean_ms": mean(v), f"{name}_p95_ms": quantile(v, .95),
                    f"{name}_p99_ms": quantile(v, .99), f"{name}_max_ms": max(v)})
    out["long_frames"] = sum(x > threshold for x in s["interval"])
    out["over_16_7ms_frames"] = sum(x > BUDGET_MS for x in s["interval"])
    return out


def average(items):
    return {m: mean(x[m] for x in items) for m in items[0]}


def compare(per_run, arms):
    """per_run holds one metric dict per run, in chronological order."""
    by_arm = {a: [x for x, y in zip(per_run, arms) if y == a] for a in ("off", "on")}
    averages = {a: average(v) for a, v in by_arm.items()}
    delta = {}
    for m in per_run[0]:
        d = []
        for i in range(0, len(arms), 2):
            on, off = (i, i + 1) if arms[i] == "on" else (i + 1, i)
            d.append(per_run[on][m] - per_run[off][m])
        base = averages["off"][m]
        spread = {a: max(x[m] for x in v) - min(x[m] for x in v) for a, v in by_arm.items()}
        delta[m] = {
            "pair_on_minus_off": d, "mean": mean(d), "min": min(d), "max": max(d), "sd": stdev(d),
            "mean_percent_of_off": 100 * mean(d) / base if base else None,
            "direction": "on_lower" if max(d) < 0 else "on_higher" if min(d) > 0
            else "equal" if not any(d) else "mixed",
            "same_arm_range": spread,
            "mean_exceeds_same_arm_range": abs(mean(d)) > max(spread.values())}
    return {"off_mean": averages["off"], "on_mean": averages["on"], "delta": delta}


def analyze(paths):
    need(len(paths) in (4, 8), f"expected 4 (ABBA) or 8 (ABBA BAAB) runs, got {len(paths)}")
    paths = [p.resolve(strict=True) for p in paths]
    need(len(set(paths)) == len(paths), "the same run was given twice")
    runs = [load(p) for p in paths]
    arms = tuple(r["arm"] for r in runs)
    need(arms in PATTERNS, f"arm order {' '.join(arms)} is not off-first ABBA or ABBA BAAB")
    for n, (a, b) in enumerate(zip(runs, runs[1:]), 2):
        need(b["gpu"][0] >= a["gpu"][1], f"run {n} does not start after run {n - 1} on the GPU clock")
        need(set(b["order"]) == set(a["order"]), f"run {n}: route set differs")
    for i in range(0, len(runs), 2):
        need(runs[i]["order"] == runs[i + 1]["order"], f"pair {i // 2 + 1}: route order differs within the pair")
    explained = compare_traces(runs)

    routes = sorted(runs[0]["order"])
    result, per_route = {}, {}
    for r in routes:
        raw = [series(run, r) for run in runs]
        # One threshold per route, from off runs only, applied to both arms.
        threshold = LONG_FACTOR * median(x for s, a in zip(raw, arms) if a == "off" for x in s["interval"])
        per_route[r] = [summarize(s, threshold) for s in raw]
        long = [[{"k": k, "interval_ms": x} for k, x in zip(range(STAT, LAST + 1), s["interval"])
                 if x > threshold] for s in raw]
        result[f"{r:02}"] = {"long_frame_threshold_ms": threshold,
                             "runs": [{"run": n, "arm": a, **m, "long_frame_list": x}
                                      for n, (a, m, x) in enumerate(zip(arms, per_route[r], long), 1)],
                             **compare(per_route[r], arms)}
    overall = [average([per_route[r][n] for r in routes]) for n in range(len(runs))]
    return {
        "schema": "MacUmbra374.time.1",
        "design": "ABBA" if len(runs) == 4 else "ABBA BAAB",
        "runs": [{"run": n, "path": r["path"], "arm": r["arm"], "route_order": r["order"],
                  "gpu_start_s": r["gpu"][0], "gpu_end_s": r["gpu"][1]} for n, r in enumerate(runs, 1)],
        "pairs": [[i + 1, i + 2] for i in range(0, len(runs), 2)],
        "validation": {"routes": routes, "frames_per_route": len(KS), "measured_k": [STAT, LAST],
                       "measured_frames_per_route": LAST - STAT + 1,
                       "trace_columns_compared": len(TRACE), "explained_trace_differences": explained},
        "definitions": {
            "gpu_busy": "end - max(start, previous end); frame -45 uses the end of frame -46",
            "cb_latency": "end - start of one command buffer; overlaps its neighbours, do not add",
            "completion_interval": "end - previous end; GPU completion, not display presentation",
            "interval_jitter": "absolute difference of adjacent completion intervals, from frame -45",
            "long_frames": f"completion interval > {LONG_FACTOR} x median interval of the route's off runs",
            "over_16_7ms_frames": "completion interval > 1000/60 ms",
            "quantile": "linear interpolation over 90 frames; p99 rests on the two largest values",
            "delta": "on minus off within adjacent runs; negative means on is lower",
            "sd": "sample standard deviation of the pair deltas, descriptive only"},
        "limits": [
            f"{len(runs) // 2} pairs only: direction and spread are descriptive, not a significance test.",
            "Overall p95, p99 and max are equal-weight means of route values, not pooled quantiles.",
            "Offline replay on one Mac: not displayed FPS, and no evidence for iPhone.",
            "Image quality, thermal state, power and binary identity are not checked here."],
        "routes": result,
        "overall_equal_weight": {"runs": [{"run": n, "arm": a, **m}
                                          for n, (a, m) in enumerate(zip(arms, overall), 1)],
                                 **compare(overall, arms)}}


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--out", type=Path, required=True, help="new JSON file, never overwritten")
    p.add_argument("runs", type=Path, nargs="+", help="run folders in chronological order")
    a = p.parse_args()
    try:
        need(not a.out.exists(), f"{a.out} already exists")
        report = analyze(a.runs)
        text = json.dumps(report, ensure_ascii=False, indent=1, allow_nan=False) + "\n"
        with a.out.open("x", encoding="utf-8") as f:
            f.write(text)
    except (Invalid, OSError, ValueError, csv.Error) as e:
        sys.exit(f"INVALID: {e}")
    d = report["overall_equal_weight"]["delta"]
    print(f"OK {report['design']} routes {report['validation']['routes']} -> {a.out}")
    for m in ("gpu_busy_mean_ms", "completion_interval_p95_ms", "completion_interval_p99_ms", "interval_jitter_mean_ms"):
        x = d[m]
        print(f"{m}: {x['mean']:+.4f} ({x['mean_percent_of_off']:+.2f}%), {x['direction']}, "
              f"pairs {['%+.4f' % v for v in x['pair_on_minus_off']]}")


if __name__ == "__main__":
    main()
