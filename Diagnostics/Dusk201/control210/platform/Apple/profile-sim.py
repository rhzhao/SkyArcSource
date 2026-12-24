#!/usr/bin/env python3
"""Repeatable iPhone simulator measurements using the real SwiftUI/Metal path.

From the project root, set IOS_SIM to a booted iPhone simulator UDID and run
python3 platform/Apple/profile-sim.py .local/phone1 --app /path/to/SkyArc.app
Use --extended for the fjord and cold start, --repeat 3 for more samples.
Pass --baseline DIR to validate the common routes against a previous run and
write delta.csv. Delta is current minus baseline. Added routes stay in summary.json.
Keep Device Hub open, in the same pose. Avoid other GPU workloads during A/B.
"""

import argparse
import csv
import io
import json
import math
import os
from pathlib import Path
import plistlib
import secrets
from statistics import median, mean
import subprocess
import time

BUNDLE = "org.skyarc.flightlab"
# Scene name, preset, first physics tick, camera, extra launch arguments.
STANDARD = [
    ("sea", 1, 488, 7, []),
    ("airport", 2, 908, 1, ["--outside"]),
    ("city", 14, 821, 1, []),
]
EXTENDED = [("glass", 20, 88, 1, []), ("fjord", 15, 150, 1, []), ("cold", 16, 1, 0, []),
            ("departure", 16, 1730, 0, []), ("forest", 17, 430, 1, []),
            ("terminal", 18, 125, 1, [])]
WARMUP = 12
SAMPLES = 120


def sim(*args):
    return subprocess.check_output(
        ["xcrun", "simctl", *args], text=True, timeout=90
    ).strip()


def runtime(device):
    devices = json.loads(sim("list", "devices", "booted", "-j"))["devices"]
    for sdk, entries in devices.items():
        for info in entries:
            model = info.get("deviceTypeIdentifier", "").split(".")[-1]
            if info["udid"] == device and ".iOS-" in sdk and model.startswith("iPhone"):
                return dict(runtime=sdk.split(".")[-1], simulator=model)
    raise SystemExit("Set IOS_SIM to the UDID of a booted iPhone simulator.")


def run_scene(device, data, scene):
    name, preset, tick, _, flags = scene
    token = str(secrets.randbits(60))
    report = data / f"flight-check-{token}.txt"
    sim("launch", "--terminate-running-process", device, BUNDLE,
        "--profile-simulator", "--id", token, "--preset", str(preset),
        "--seek", str(tick), *flags)
    try:
        deadline = time.monotonic() + 65
        while not report.is_file():
            if time.monotonic() > deadline:
                raise TimeoutError(f"{name}: no simulator profile. Check the app build and visibility.")
            time.sleep(0.15)
        return report.read_text()
    finally:
        subprocess.run(["xcrun", "simctl", "terminate", device, BUNDLE], check=False,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=15)
        report.unlink(missing_ok=True)


def audit(raw, scene, hz=30):
    name, preset, tick, camera, _ = scene
    rows = [{k: int(v) for k, v in r.items()} for r in csv.DictReader(io.StringIO(raw))]
    if len(rows) != SAMPLES + WARMUP:
        raise ValueError(f"{name}: incomplete profile, got {len(rows)} frames")
    if camera is None:
        camera = rows[0]["camera"]
    width, height = rows[0]["width"], rows[0]["height"]
    if width != 1536 or height < 400 or height >= width or height % 2:
        raise ValueError(f"{name}: expected a landscape, balanced-quality iPhone surface")
    for i, row in enumerate(rows):
        expected = (i, preset, camera, tick + (120 // hz) * i, width, height)
        actual = tuple(row[k] for k in ("frame", "preset", "camera", "tick", "width", "height"))
        if actual != expected:
            raise ValueError(f"{name}: scene, clock or resolution changed: {actual} != {expected}")
        if row["draw_us"] <= 0 or row["peak_rss_bytes"] <= 0 or row["retries"] < 0:
            raise ValueError(f"{name}: invalid timing or memory counters at frame {i}")
        if (i > 0) != (row["interval_us"] > 0) or (i == 0) != (row["startup_us"] > 0):
            raise ValueError(f"{name}: invalid timing markers at frame {i}")
    return rows


def percentile(values, p):
    return sorted(values)[math.ceil(p * len(values)) - 1]


def summarize(runs):
    # Warm-up, including first game open and scene seek, is reported separately.
    rows = [row for run in runs for row in run[WARMUP:]]
    intervals = [r["interval_us"] for r in rows]
    draw = [r["draw_us"] for r in rows]
    extra = {}
    if "cpu_us" in rows[0]:
        cpu = sum(r[-1]["cpu_us"] - r[WARMUP]["cpu_us"] for r in runs)
        duration = sum(row["interval_us"] for r in runs for row in r[WARMUP+1:])
        extra["cpu_core_pct"] = round(100 * cpu / duration, 2)
        extra["rss_mean_mib"] = round(mean(r["rss_bytes"] for r in rows) / 2**20, 2)
    if "world_triangles" in rows[0]:
        extra["world_triangles_mean"] = round(mean(r["world_triangles"] for r in rows))
    if rows[0].get("submit_wait_ns", 0):
        extra["submit_wait_p50_ms"] = median(r["submit_wait_ns"] for r in rows) / 1e6
        if rows[0].get("aa_ns", 0):
            extra["paired_edge_aa_p50_ms"] = median(r["aa_ns"]-r["color_ns"] for r in rows) / 1e6
    return {
        **extra,
        "samples": len(rows), "width": rows[0]["width"], "height": rows[0]["height"],
        "camera": rows[0]["camera"], "first_tick": rows[0]["tick"], "last_tick": rows[-1]["tick"],
        "callback_hz": round(len(rows) * 1e6 / sum(intervals), 2),
        "interval_p50_ms": percentile(intervals, .50) / 1000,
        "interval_p95_ms": percentile(intervals, .95) / 1000,
        "interval_max_ms": max(intervals) / 1000,
        "over_50ms": sum(v > 50000 for v in intervals),
        "slow_pct": round(100 * sum(v > 50000 for v in intervals) / len(intervals), 3),
        "draw_p50_ms": percentile(draw, .50) / 1000,
        "draw_p95_ms": percentile(draw, .95) / 1000,
        "retries": sum(row["retries"] for run in runs for row in run),
        "peak_rss_mib": round(max(r["peak_rss_bytes"] for r in rows) / 2**20, 2),
        "open_to_first_submit_ms": [run[0]["startup_us"] / 1000 for run in runs],
        "open_p50_ms": percentile([run[0]["startup_us"] for run in runs], .50) / 1000,
    }


def compare(baseline, result, output):
    for key in ("runtime", "simulator", "requested_hz", "warmup_frames", "physics_ticks_per_frame"):
        if baseline[key] != result[key]:
            raise ValueError(f"Baseline mismatch for {key}")
    for k, default in (("visibility", 0), ("probe_aa", False), ("no_edge_aa", False)):
        if baseline.get(k, default) != result[k]:
            raise ValueError(f"Baseline mismatch for {k}")
    metrics = ("interval_p50_ms", "interval_p95_ms", "interval_max_ms", "slow_pct",
               "draw_p50_ms", "draw_p95_ms", "peak_rss_mib", "open_p50_ms")
    rows = []
    for name, before in baseline["scenes"].items():
        if name not in result["scenes"]:
            continue
        after = result["scenes"][name]
        for key in ("width", "height", "camera", "first_tick", "last_tick"):
            if before[key] != after[key]:
                raise ValueError(f"{name}: baseline mismatch for {key}")
        for metric in metrics:
            a = before[metric]
            b = after[metric]
            rows.append((name, metric, a, b, round(b - a, 3), before["samples"], after["samples"]))
    if not rows:
        raise ValueError("No common scenes in baseline")
    with (output / "delta.csv").open("w") as destination:
        writer = csv.writer(destination, lineterminator="\n")
        writer.writerow(("scene", "metric", "before", "after", "delta", "samples_before", "samples_after"))
        writer.writerows(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--app", type=Path, required=True)
    parser.add_argument("--repeat", type=int, default=1)
    parser.add_argument("--extended", action="store_true")
    parser.add_argument("--hz", type=int, choices=(30,60), default=30)
    parser.add_argument("--baseline", type=Path)
    parser.add_argument("--visibility", type=int, choices=range(4), default=0,
                        help="0 weather, 1 16km, 2 8km, 3 3.5km")
    aa = parser.add_mutually_exclusive_group()
    aa.add_argument("--probe-aa", action="store_true", help="Paired microbenchmark, invalidates normal frame cadence")
    aa.add_argument("--no-edge-aa", action="store_true")
    args = parser.parse_args()
    if not 1 <= args.repeat <= 20:
        parser.error("--repeat must be in 1..20")
    baseline = None
    if args.baseline:
        if args.output.resolve() == args.baseline.resolve():
            parser.error("Output directory would overwrite the baseline")
        baseline = json.loads((args.baseline / "summary.json").read_text())
    device = os.environ.get("IOS_SIM")
    metadata = runtime(device)
    plist = plistlib.loads((args.app / "Info.plist").read_bytes())
    if (plist["CFBundleIdentifier"] != BUNDLE or
            "iPhoneSimulator" not in plist["CFBundleSupportedPlatforms"]):
        parser.error("--app must be the native SkyArc iPhone simulator build")
    scenes = STANDARD + (EXTENDED if args.extended else [])
    if args.hz == 60:
        scenes = [(k,p,t,c,f + ["--hz60"]) for k,p,t,c,f in scenes]
    options = ["--visibility", str(args.visibility)]
    if args.probe_aa:
        options += ["--wait-gpu", "--probe-aa"]
    elif args.no_edge_aa:
        options += ["--no-edge-aa"]
    scenes = [(k,p,t,c,f + options) for k,p,t,c,f in scenes]
    args.output.mkdir(exist_ok=True, parents=True)
    sim("install", device, str(args.app.resolve()))
    data = Path(sim("get_app_container", device, BUNDLE, "data")) / "Documents"
    batches = {s[0]: [] for s in scenes}
    dims = set()
    for iteration in range(1, args.repeat + 1):
        for scene in scenes:
            name = scene[0]
            raw = run_scene(device, data, scene)
            (args.output / f"{name}-{iteration}.csv").write_text(raw)
            batch = audit(raw, scene, args.hz)
            dims.add((batch[0]["width"], batch[0]["height"]))
            if len(dims) != 1:
                raise ValueError("Simulator display changed during the run")
            batches[name].append(batch)
            print(iteration, name, summarize([batch]), flush=True)
    metadata.update(
        visibility=args.visibility, probe_aa=args.probe_aa, no_edge_aa=args.no_edge_aa,
        app_version=plist["CFBundleShortVersionString"], requested_hz=args.hz, repeat=args.repeat,
        warmup_frames=WARMUP, physics_ticks_per_frame=120 // args.hz,
        notes=("Simulator only. Interval is between successful draw starts. Draw measures host "
               "time in arcgame_draw, not GPU completion. RSS is the process lifetime high-water "
               "mark at submission. Startup spans engine open through first submission."),
        scenes={name: summarize(batch) for name, batch in batches.items()},
    )
    (args.output / "summary.json").write_text(json.dumps(metadata, indent=2) + "\n")
    if baseline:
        compare(baseline, metadata, args.output)


if __name__ == "__main__":
    main()
