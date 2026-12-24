"""FX17 read-only cross-check. Rebuild estimates from exported valid blocks."""
import csv
import hashlib
import json
import math
import sys
from collections import Counter, defaultdict
from pathlib import Path
from statistics import median


def check(ok, msg):
    if not ok:
        raise ValueError(msg)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(folder, name):
    with (folder / (name+".csv")).open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def match(r, field, expected):
    check((r[field] == "") if expected is None else
          math.isclose(float(r[field]), expected, abs_tol=3e-9, rel_tol=1e-10),
          f"{field}={r[field]}, expected {expected} in {r}")


def verify(folder):
    manifest = json.loads((folder/"manifest.json").read_text())
    check(digest(Path(__file__).with_name("fx17_score_copy.py")) == manifest["score_sha256"], "scorer changed")
    for name, h in manifest["output_sha256"].items():
        check(digest(folder/name) == h, name+" changed")
    for name, n in manifest["table_rows"].items():
        check(len(read(folder, name)) == n, name+" count")
    def key(r):
        return (r["q"], r["id"], r["heat"], r["pair"], r["direction"], r["skip"])
    orders, envelope, votes = defaultdict(list), defaultdict(list), defaultdict(list)
    for b in read(folder, "blocks"):
        if b["valid"] == "0":
            continue
        check("+" not in b["heat"] and "x" not in b["skip"], "mixed valid block")
        k = key(b)
        # Recover logical order independently from physical rep and orientation.
        idx = (int(b["rep"]) + int(b["direction"]=="R")) % 2
        check(b["logical_order"] == ("ABBA", "BAAB")[idx], "orientation")
        gain = float(b["ref_gpu"]) - float(b["test_gpu"])
        match(b, "gain", gain)
        orders[k, b["run"]].append((idx, gain))
        envelope[k].append(abs(gain))
    ps = read(folder, "processes")
    for p in ps:
        k = key(p)
        raw = orders.pop((k, p["run"]))
        groups = [[g for i, g in raw if i == j] for j in range(2)]
        match(p, "legacy_gain", median(g for _, g in raw))
        match(p, "dual", int(all(groups)))
        for name, xs in zip(("ABBA","BAAB"), groups):
            match(p, name+"_n", len(xs))
            match(p, name+"_gain", median(xs) if xs else None)
        val = None
        if all(groups):
            a, b = map(median, groups)
            val = (a+b)/2
            votes[k].append(val)
            match(p, "order_gap_ms", abs(a-b))
        match(p, "gain", val)
    check(not orders, "missing process rows")
    for d in read(folder, "directions"):
        k = key(d)
        match(d, "n_proc", len(votes[k]))
        match(d, "gain", median(votes[k]) if votes[k] else None)
        match(d, "max_abs_block", max(envelope[k], default=None))
    scores = read(folder, "scores")
    for r in scores:
        cell = (r["q"], r["id"], r["heat"])
        f, rev = [votes[cell+(r["pair"], side, r["skip"])] for side in ("F", "R")]
        for label, group in (("F", f), ("R", rev)):
            match(r, label+"_gain", median(group) if group else None)
        match(r, "gain", (median(f)+median(rev))/2 if f and rev else None)
        match(r, "half_F_minus_R", (median(f)-median(rev))/2 if f and rev else None)
        for label, state in (("AA", "00"), ("BB", r["bb_skip"])):
            match(r, label+"_max_abs_block", max(envelope[cell+(label,"N",state)], default=None))
        check(r["quality_status"] == "unverified", "quality claim")
        if r["status"] == "timing_signal_only":
            check(f and rev and not r["issues"] and r["skip"] == "00", "invalid timing signal")
    print(folder, "verified hashes and rows, order medians, mirrors and noise.",
          len(ps), "strata,", sum(map(len, votes.values())), "dual,", dict(Counter(r["status"] for r in scores)))


if __name__ == "__main__":
    if len(sys.argv) < 2:
        raise SystemExit("Usage: python3 -B verify.py DIRECTORY ...")
    for arg in sys.argv[1:]:
        verify(Path(arg))
