"""Locate each selected leg's slowest fully observed second. No device access."""
from bisect import bisect_right
from collections import defaultdict
import csv
from pathlib import Path
from statistics import median
import sys


def windows(source, all_legs=False):
    groups = defaultdict(list)
    with source.open() as f:
        for r in csv.DictReader(f):
            if (all_legs or r["city"] == "1") and float(r["t"]) >= 0:
                groups[r["id"]].append(r)
    assert len(groups) == (56 if all_legs else 32)
    for shot, group in sorted(groups.items()):
        times = [float(r["present_s"]) for r in group]
        assert times[0] > 0 and all(a < b for a, b in zip(times, times[1:]))
        count, i = min((bisect_right(times, start + 1) - k - 1, k)
                       for k, start in enumerate(times) if start + 1 <= times[-1])
        assert count > 0
        frames = group[i+1:i+1+count]
        def mid(field):
            return round(median(float(r[field]) for r in frames), 3)
        done = [float(r["gpu_end_s"]) for r in group[i:i+1+count]]
        yield dict(id=shot, scene=group[0]["scene"], worst_1s=count,
                   t_start=group[i]["t"], mach_start=group[i]["mach"], mach_end=frames[-1]["mach"],
                   streaming=sum(int(r["streaming"]) for r in frames),
                   encode_med=mid("encode_ms"), draw_wait_med=mid("drawable_ms"),
                   gpu_interval_med=round(median((b-a)*1000 for a,b in zip(done,done[1:])), 3),
                   thermal_min=min(int(r["thermal"]) for r in frames),
                   thermal_max=max(int(r["thermal"]) for r in frames))


if __name__ == "__main__":
    full = sys.argv[3:] == ["--full"]
    results = list(windows(Path(sys.argv[1]), full))
    with open(sys.argv[2], "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(results[0]))
        writer.writeheader()
        writer.writerows(results)
    size = len(results) // 4
    for i in range(4):
        print(min(results[size*i:size*i+size], key=lambda r: r["worst_1s"]))
