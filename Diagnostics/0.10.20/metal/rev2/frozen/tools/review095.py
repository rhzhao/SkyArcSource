#!/usr/bin/env python3
"""Audit archived frame traces or import five 4+1 cycles with --collect PATH.

The comparison covers *completed* offscreen frames, not presentation FPS.
Reject unpaired scenes/ticks, incomplete repetitions and malformed timings.
"""
import argparse
import csv
import json
import math
import runpy
import shutil
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "reports/095/data"
RUNS = [(2, "b"), (2, "b"), (2, "d"), (4, "d"), (3, "b")]
FIRST = {
    "280-flightdeck": 512, "281-controls": 199, "282-airframe": 289,
    "283-airfield": 932, "284-harbour": 464, "city": 1744, "market": 852,
    "village": 359, "valley": 574, "terminal": 395, "cold": 1754,
}


def p95(samples):
    return sorted(samples)[math.ceil(len(samples) * .95) - 1] / 1000


def mac(files):
    values = defaultdict(list)
    for path in files:
        ticks = defaultdict(list)
        with path.open() as f:
            for row in csv.DictReader(f):
                name = row["scene"]
                t = int(row["completed_us"])
                if not (0 < int(row["submit_us"]) <= t):
                    raise ValueError(f"{path}: bad timing at {row}")
                ticks[name].append(int(row["tick"]))
                values[name].append(t)
        if ticks != {k: list(range(t, t + 192, 2)) for k, t in FIRST.items()}:
            raise ValueError(f"{path}: missing or mismatched scene/tick")
    all_frames = [t for group in values.values() for t in group]
    scenes = {k: p95(v) for k, v in values.items()}
    return dict(samples=len(all_frames), mean_ms=round(sum(all_frames) / len(all_frames) / 1000, 3),
                p95_ms=p95(all_frames), over_8ms333=sum(t > 8333 for t in all_frames),
                worst_scene_p95_ms=max(scenes.values()), scenes_p95_ms=scenes)


def phone(folder, repeats):
    simulator = runpy.run_path(str(ROOT / "platform/Apple/profile-sim.py"))
    scenes, intervals, startups = {}, [], []
    for scene in simulator["STANDARD"] + simulator["EXTENDED"]:
        batches = []
        for j in range(1, repeats + 1):
            raw = (folder / f"{scene[0]}-{j}.csv").read_text()
            rows = simulator["audit"](raw, scene, 60)
            if any((r["width"], r["height"]) != (1536, 1080) for r in rows):
                raise ValueError(f"size changed in {folder}")
            batches.append(rows)
            startups.append(rows[0]["startup_us"])
            intervals.extend(r["interval_us"] for r in rows[simulator["WARMUP"]:])
        scenes[scene[0]] = simulator["summarize"](batches)
    report = json.loads((folder / "summary.json").read_text())
    if scenes != report["scenes"] or report["requested_hz"] != 60:
        raise ValueError(f"simulator audit differs from {folder}")
    return dict(samples=len(intervals), callback_hz=round(1e6 * len(intervals) / sum(intervals), 2),
                p95_ms=p95(intervals), over_50ms=sum(t > 50000 for t in intervals),
                peak_mib=max(scene["peak_rss_mib"] for scene in scenes.values()),
                first_submit_ms=startups[0] / 1000)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--collect", type=Path, help="Path containing g1a, g1b, highg1, …")
    parser.add_argument("--data", type=Path, default=DATA)
    args = parser.parse_args()
    args.data.mkdir(parents=True, exist_ok=True)
    records = []
    for i, (repeats, selected) in enumerate(RUNS, 1):
        row = {"group": i}
        for label, suffix in [("before", "a"), ("after", selected)]:
            files = []
            for repeat in range(1, repeats + 1):
                path = args.data / f"mac-{i}-{label}-{repeat}.csv"
                if args.collect:
                    shutil.copyfile(args.collect / f"g{i}{suffix}" / str(repeat) / "review.csv", path)
                files.append(path)
            row[label] = mac(files)
        folder = args.data / f"duo-{i}"
        if args.collect:
            shutil.copytree(args.collect / f"highg{i}", folder, dirs_exist_ok=True)
        row["duo"] = phone(folder, 3 if i == 5 else 1)
        records.append(row)
        print(i, row["before"]["p95_ms"], row["after"]["p95_ms"], row["duo"])
    encoded = json.dumps(records, indent=2, ensure_ascii=False) + "\n"
    summary = args.data / "timings.json"
    if args.collect:
        summary.write_text(encoded)
    elif summary.read_text() != encoded:
        raise ValueError("archived summary differs from raw data")


if __name__ == "__main__":
    main()
