#!/usr/bin/env python3
"""Offline. Every changed pixel against the first F of a batch, not magenta alone.
   python3 -B count.py q2a1 [tag ...]      python3 -B count.py q2p1

changed  any RGB byte differs; far = changed and more than 6 px from a code pixel (not post-process spread)
code pixels among the changed ones: blue green magenta yellow (after post-process, so approximate)
on33 = code pixels in the metal-33 area, which q2a1 R2Kpos paints magenta (same frames only)
"""
import csv, json, re, sys
from pathlib import Path
import numpy as np
M = Path(__file__).resolve().parents[3]


def read(run, s): return np.fromfile(M / "runs" / run / f"{s:02d}-0001.bgra", np.uint8).reshape(1081, 1536, 4)[..., :3].astype(np.int16)


def codes(q, on):
    b, g, r = q[..., 0], q[..., 1], q[..., 2]
    return dict(blue=on & (b > 180) & (g < 60) & (r < 60), green=on & (g > 180) & (b < 60) & (r < 60),
                magenta=on & (b > 155) & (r > 155) & (g < 100), yellow=on & (g > 155) & (r > 155) & (b < 100))


def grow(m, n=6):
    for ax in (0, 1):
        p = np.pad(m, [(n + 1, n) if a == ax else (0, 0) for a in (0, 1)]).cumsum(ax, dtype=np.int32)
        k = m.shape[ax]; m = (np.take(p, range(2 * n + 1, k + 2 * n + 1), ax) - np.take(p, range(0, k), ax)) > 0
    return m


def main():
    batch, want = sys.argv[1], sys.argv[2:]; runs = {}
    for p in sorted((M / "logs").glob(batch + "*-*.json")):
        m = re.fullmatch(batch + r"(?:r\d+)?-(\d+)-(\w+)\.json", p.name); d = json.loads(p.read_text()) if m else {}
        if m and d.get("complete") and d["read"]: runs[int(m[1])] = (m[2], p.stem, [int(x) for x in d["env"]["SKYARC_POINTS"].split(",")])
    order = [runs[i] for i in sorted(runs)]; ref = next(r for t, r, _ in order if t == "F"); out = []
    area = "q2a1-10-a_R2Kpos"
    for tag, run, pts in order:
        if run == ref or (want and tag not in want): continue
        for s in pts:
            f, q = read(ref, s), read(run, s); d = np.abs(q - f).max(-1); on = d > 0; c = codes(q, on)
            every = np.any(list(c.values()), 0); row = dict(run=run, tag=tag, serial=s, changed=int(on.sum()), peak=int(d.max()), far=int((on & ~grow(every)).sum()))
            row.update({k: int(v.sum()) for k, v in c.items()})
            if (M / "runs" / area / f"{s:02d}-0001.bgra").exists():
                fa, k = read("q2a1-01-F", s), read(area, s); a33 = codes(k, np.abs(k - fa).max(-1) > 0)["magenta"]
                row.update(on33=int((every & a33).sum()), area33=int(a33.sum()))
            else: row.update(on33="", area33="")
            out.append(row)
    dest = Path(__file__).resolve().parent / f"{batch}-count.csv"
    with dest.open("w", newline="") as h: w = csv.DictWriter(h, out[0]); w.writeheader(); w.writerows(out)
    keys = ("changed", "far", "blue", "green", "magenta", "yellow", "on33", "area33")
    print("run", *keys, "peak")
    for run in dict.fromkeys(x["run"] for x in out):
        z = [x for x in out if x["run"] == run]; print(run, *(sum(x[k] or 0 for x in z) for k in keys), max(x["peak"] for x in z))
    print(dest)


if __name__ == "__main__": main()
