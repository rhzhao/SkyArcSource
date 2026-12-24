"""Recheck 211 summaries, all sliding windows and rejection cases using archived rows."""
from collections import defaultdict
from copy import deepcopy
from decimal import Decimal as D
from pathlib import Path
from statistics import median
from unittest.mock import patch
import argparse
import csv

import locate28 as scan

root = Path(__file__).resolve().parent
history = Path("/Volumes/SkyArcStorage/Deliveries/Materials211/Data")
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("replay", nargs="?", default="replay211", type=Path)
parser.add_argument("probes", nargs="?", default="probes211", type=Path)
args = parser.parse_args()
replay, probes = root / args.replay, root / args.probes


def table(path):
    with path.open(newline="") as f:
        return list(csv.DictReader(f))


def group(rows, field="source"):
    out = defaultdict(list)
    for row in rows:
        out[row[field]].append(row)
    return out


stats = group(table(replay / "stats.csv"))
idx = group(table(replay / "index.csv"))
rolling = group(table(replay / "windows.csv"))
ref = {(r["order"], r["slot"], r["arm"], r["phase"]): r
       for r in table(history / "flight.csv") if r["id"] == "28"}
assert len(stats) == len(idx) == len(rolling) == 8
medians, peaks = defaultdict(list), []
for path in sorted(stats):
    raw = [r for r in table(Path(path)) if r["id"] == "28"]
    assert len(raw) == len(idx[path]) == 420
    for i, (original, row) in enumerate(zip(raw, idx[path]), -60):
        assert all(original[key] == row[key] for key in original)
        assert int(row["pose_i"]) == i and round(i/30*1000) == int(row["ms"])
    for r in stats[path]:
        assert r["diagnostic"] == "0"
        if r["phase"] in ("focus", "warmup"):
            continue
        x = ref[r["order"], r["order_slot"], r["arm"], r["phase"]]
        for a, b in (("n","n"),("p95_ms","p95"),("p99_ms","p99"),("max_ms","worst"),
                     ("pending_frames","pending"),("skip_frames","elided"),("heat","heat")):
            assert D(r[a]) == D(x[b]), (path, a, r[a], x[b])
        assert abs(D(r["mean_ms"]) - D(x["mean"])) <= D(".000006")
        if r["phase"] == "measured":
            assert r["window_ms"] == x["window_ms"]
            assert abs(D(r["max_gpu_30sum"]) - D(x["max_gpu_30sum"])) <= D(".00005")
            medians[r["arm"]].append(D(r["max_gpu_30sum"]))
    # Recompute by cumulative integer nanoseconds from the source files.
    sums = [0]
    for row in raw[60:]:
        sums.append(sums[-1] + int(D(row["gpu_ms"])*1000000))
    peak_indices = []
    for phase, starts in [("measured",range(331)), ("focus", range(234,245))]:
        best = sorted(((sums[i+30]-sums[i], i) for i in starts), reverse=True)
        actual = [r for r in rolling[path] if r["phase"] == phase]
        assert len(actual) == len(best)
        for rank, ((ns, i), win) in enumerate(zip(best,actual), 1):
            assert int(win["rank"]) == rank and int(win["first_i"]) == i
            assert int(win["last_i"]) == i+29 and D(win["gpu_total_ms"])*1000000 == ns
            assert win["first_serial"] == raw[i+60]["serial"] and win["last_serial"] == raw[i+89]["serial"]
        ids = [int(r["pose_i"]) for r in idx[path] if r["peak_" + phase] == "1"]
        assert ids == list(range(best[0][1], best[0][1]+30))
        peak_indices.append(ids)
    assert peak_indices[0] == peak_indices[1]
    pending = [int(r["pose_i"]) for r in idx[path] if r["focus"]=="1" and r["pending"]=="true"]
    assert pending == [236,237,247,248,254]
    worst = max(raw[60:], key=lambda r:D(r["gpu_ms"]))
    peaks.append(worst["pending"])
    print(path, peak_indices[0][0], peak_indices[0][-1], worst["serial"], worst["gpu_ms"], worst["pending"])
assert peaks.count("false") == 7
print("OK 3360 poses, 2736 window ranks, all 8 runs and 4 phases match 211; peaks with pending=false:", peaks.count("false"))
for arm, data in medians.items():
    assert len(data) == 4
    print(arm, "median max 30-pose GPU total (ms)", median(data))

probe_idx = group(table(probes / "index.csv"), "mode")
assert len(probe_idx["stream"]) == 60 and len(probe_idx["stages"]) == 16 and len(probe_idx["motion"]) == 124
for r in probe_idx["stream"]:
    assert int(r["serial"]) == int(r["stream.seq"])+1
stream = next(r for r in table(history / "stream.csv") if r["id"]=="28")
for k in ("uploads","upload_us","upload_charged_bytes","wait_us"):
    assert sum(D(r["stream."+k]) for r in probe_idx["stream"]) == D(stream[k+"_sum"])
for r in probe_idx["stages"]:
    assert not r["pose_i"] and all(r[f"stage.{label}.f_ms"] for label in
                                   ("Survey and flight","Condensation","Planar reflection"))
assert all(not r["pose_i"] for r in probe_idx["motion"])
print("OK 211 stream totals, stage sidecar, off-grid rejection")

# In-memory protocol checks only. Historical timings below cannot be motion benchmarks.
base = next(iter(idx))
poses, meta = scan.get_run(Path(base), [])
motion = []
for p in poses[294:334]:
    for slot, arm in enumerate("ABBA"):
        motion.append(dict(p, slot=str(slot), arm=arm, serial=str(len(motion)+1),
                           sea=str(int(arm=="B")), skip="0"))
output = scan.analyze(motion, dict(meta, mode="motion"), scan.METRICS)
assert len(output[2]) == 44 and len(output[3]) == 4
assert all(s["diagnostic"] and not s["full"] and s["focus"] for s in output[3])
for slot in range(4):
    assert sum(int(r["peak_focus"]) for r in output[0] if r["slot"] == str(slot)) == 30
for invalid in ("missing","duplicate","reverse","wrong_grid","serial_gap"):
    subset = deepcopy(poses[294:334])
    if invalid == "missing": del subset[9]
    if invalid == "duplicate": subset[9] = subset[8]
    if invalid == "reverse": subset[9],subset[10] = subset[10],subset[9]
    if invalid == "wrong_grid": subset[9]["pose_i"] = None
    if invalid == "serial_gap": subset[9]["serial"] = "123456"
    test = scan.analyze(subset, meta, scan.METRICS)
    assert not test[2] and test[3][0]["reason"] != "ok"
print("OK four interleaved lanes, missing, duplicate, reversal, mixed grid and serial gap")
stream_base = Path(probe_idx["stream"][0]["source"]).parent
stream_rows = table(stream_base/"stream.csv")
for error in ("offset","truncated","pending"):
    rows = deepcopy(stream_rows)
    if error == "offset": rows[0]["seq"] = "1"
    if error == "truncated": rows.pop()
    if error == "pending": rows[0]["pending"] = str(1-int(rows[0]["pending"]))
    with patch.object(scan, "read", return_value=rows):
        try:
            scan.attach(stream_base,table(stream_base/"raw.csv"),[],"stream")
        except ValueError:
            pass
        else:
            raise AssertionError(f"accepted invalid stream {error}")
print("OK failed closed for offset, truncated and pending mismatch")
for arm in "AB":
    in_arm = [v for v in idx.values() if v[0]["arm"] == arm]
    points = [(median(D(run[i+60]["gpu_ms"]) for run in in_arm), i) for i in range(234,274)]
    print(arm, "top 3 focus positions by median GPU ms", sorted(points, reverse=True)[:3])
