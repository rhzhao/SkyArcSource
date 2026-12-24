#!/usr/bin/env python3
"""A r3: replaces the colour columns of probe/count.py. Offline, existing images only.
   python3 -B colour.py q2a1 q2p1

The final image is anti-aliased, post-processed and sRGB, so an RGB box is not a shader code.
box_*       changed pixels whose final RGB falls in the old count.py box. A hint, never a verdict.
impossible  box hits of a colour that this tag's shader does not contain.
warm        impossible hits where F itself already has R > 155 at that pixel.
Verdict uses only: changed pixels against the first F, plus GAP with its fault control.
"""
import csv, json, re, sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import numpy as np
HERE = Path(__file__).resolve().parent; M = HERE.parents[2]
CODE = {"blue": "0.0, 0.0, 1.0", "green": "0.0, 1.0, 0.0", "magenta": "1.0, 0.0, 1.0", "yellow": "1.0, 1.0, 0.0", "cyan": "0.0, 1.0, 1.0"}


def read(run, s): return np.fromfile(M / "runs" / run / f"{s:02d}-0001.bgra", np.uint8).reshape(1081, 1536, 4).astype(np.int16)


def emits(table):
    """Code colours written in facade_fs of the libraries this run really used."""
    got = set()
    for l in Path(table).read_text().splitlines():
        t = Path(l.split("\t")[5]).read_text(); t = t[t.index("fragment facade_fsOutput facade_fs(\n"):]; t = t[:t.index("\n}\n")]
        got |= {k for k, v in CODE.items() if f"metal::float4({v}, 1.0)" in t}
    return got


def boxes(q):
    b, g, r = q[..., 0], q[..., 1], q[..., 2]
    return dict(blue=(b > 180) & (g < 60) & (r < 60), green=(g > 180) & (b < 60) & (r < 60),
                magenta=(b > 155) & (r > 155) & (g < 100), yellow=(g > 155) & (r > 155) & (b < 100), cyan=(b > 155) & (g > 155) & (r < 100))


def measure(job):
    tag, run, table, ref, pts = job
    can = emits(table) if table else set(); row = dict(run=run, tag=tag, frames=len(pts), can_emit=" ".join(sorted(can)) or "-", changed=0, peak=0, impossible=0, warm=0, **{f"box_{k}": 0 for k in CODE})
    for s in pts:
        f, q = read(ref, s), read(run, s)
        if np.array_equal(f, q): continue
        d = np.abs(q - f).max(-1); on = d > 0; row["changed"] += int(on.sum()); row["peak"] = max(row["peak"], int(d.max()))
        for k, v in boxes(q).items():
            v = v & on; row[f"box_{k}"] += int(v.sum())
            if k not in can: row["impossible"] += int(v.sum()); row["warm"] += int((v & (f[..., 2] > 155)).sum())
    return row


def main():
    out = []
    with ProcessPoolExecutor(4) as pool:
        for batch in sys.argv[1:]:
            runs = {}
            for p in (M / "logs").glob(batch + "*-*.json"):
                m = re.fullmatch(batch + r"(?:r\d+)?-(\d+)-(\w+)\.json", p.name); d = json.loads(p.read_text()) if m else {}
                if m and d.get("complete") and d["read"]: runs[int(m[1])] = (m[2], p.stem, d["env"])
            order = [runs[i] for i in sorted(runs)]; ref = next(r for t, r, _ in order if t == "F"); pts = [int(x) for x in order[0][2]["SKYARC_POINTS"].split(",")]
            rows = list(pool.map(measure, [(t, r, e.get("MAC_MULTI"), ref, pts) for t, r, e in order if r != ref])); out += rows
            for r in rows: print(*r.values())
            total = {r["tag"]: r for r in rows}; gap, neg = total.get("ap_GAP"), total.get("ap_GAPneg")
            if gap and neg: print("GAP", "no pixel above 0.00015 and no change of F, in these frames" if not gap["changed"] and neg["changed"] > 100000 else "NOT PROVEN")
            print("direct, identical to F:", *[t for t, r in total.items() if not r["changed"] and r["can_emit"] == "-"])
            print("direct, not identical :", *([f"{t}({r['changed']} px, peak {r['peak']})" for t, r in total.items() if r["changed"] and r["can_emit"] == "-"] or ["none"]))
    (HERE / "out").mkdir(exist_ok=True)
    with (HERE / "out/colour.csv").open("w", newline="") as h: w = csv.DictWriter(h, out[0]); w.writeheader(); w.writerows(out)


if __name__ == "__main__": main()
