"""Paired GPU timing analysis for render013 (AppleShaderCycle.md section 3).

Usage: python3 analyze.py INPUT.csv OUTPUTDIR

Input columns: id,pair,rep,slot,variant,frame,thermal,gpu_ms,cpu_ms,bytes.
All frames are assumed to be warmed up already; none are dropped.

A group is one (id, pair, rep). pair is two single-character variants, the
baseline first (AN: A is baseline, N candidate). Each group needs slots 0..3
in ABBA or BAAB order. A slot's value is the median gpu_ms of its frames.
For A/A pairs (both characters equal) slots 0 and 3 count as baseline.

  gain_ms  = mean(baseline slots) - mean(candidate slots)   (> 0: candidate faster)
  gain_pct = gain_ms / mean(baseline slots) * 100
  drift    = |slot3 - slot0| / slot0                       (same implementation)

A group is invalid when drift >= 10%, its thermal values differ, or its
structure is wrong (12 measured frames per slot, indices 3..14, both pairs checked); invalid groups stay in pairs.csv with the reason.

Per id and thermal state the A/A noise bound is the largest |gain_ms| over valid A/A groups.
A candidate pair passes when the id has >= 3 valid A/A groups, the pair has
>= 3 valid groups, every valid gain is > 0, and the median gain exceeds the
noise bound. Only GPU time is judged here; presented FPS, P95 and slowest
second are separate requirements of section 3.
"""

import argparse
import csv
import math
from collections import defaultdict
from pathlib import Path
from statistics import median

COLUMNS = ("id", "pair", "rep", "slot", "variant", "frame", "thermal",
           "gpu_ms", "cpu_ms", "bytes")
DRIFT_LIMIT = 0.10
MIN_GROUPS = 3

PAIR_HEADER = ("id", "pair", "rep", "order", "thermal", "frames",
               "slot0_ms", "slot1_ms", "slot2_ms", "slot3_ms",
               "base_ms", "cand_ms", "gain_ms", "gain_pct", "drift_pct", "inner_drift_pct",
               "cpu_median_ms", "peak_allocated_bytes", "valid", "reason")
SUMMARY_HEADER = ("id", "thermal", "pair", "kind", "groups", "valid_groups",
                  "median_base_ms", "median_gain_ms", "median_gain_pct",
                  "min_gain_ms", "max_gain_ms", "aa_valid_groups",
                  "noise_ms", "noise_pct", "direction", "passes", "reason")


def number(value, row, name):
    try:
        result = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"line {row}: {name} is not a number: {value!r}")
    if not math.isfinite(result):
        raise ValueError(f"line {row}: {name} is not finite: {value!r}")
    return result


def integer(value, row, name):
    text = (value or "").strip()
    if not text.isdigit():
        raise ValueError(f"line {row}: {name} must be a non-negative integer: {value!r}")
    return int(text)


def load(path):
    groups = defaultdict(lambda: defaultdict(list))
    seen = set()
    with path.open(newline="", encoding="utf-8-sig") as stream:
        reader = csv.DictReader(stream)
        missing = set(COLUMNS) - set(reader.fieldnames or ())
        if missing:
            raise ValueError(f"{path}: missing columns {sorted(missing)}")
        for line, row in enumerate(reader, start=2):
            ident = (row["id"] or "").strip()
            pair = (row["pair"] or "").strip()
            variant = (row["variant"] or "").strip()
            if not ident:
                raise ValueError(f"line {line}: empty id")
            if len(pair) != 2:
                raise ValueError(f"line {line}: pair must be two characters: {pair!r}")
            if len(variant) != 1:
                raise ValueError(f"line {line}: variant must be one character: {variant!r}")
            rep = integer(row["rep"], line, "rep")
            slot = integer(row["slot"], line, "slot")
            frame = integer(row["frame"], line, "frame")
            gpu = number(row["gpu_ms"], line, "gpu_ms")
            if gpu <= 0:
                raise ValueError(f"line {line}: gpu_ms must be positive: {gpu}")
            key = (ident, pair, rep, slot, frame)
            if key in seen:
                raise ValueError(f"line {line}: duplicate frame {key}")
            seen.add(key)
            groups[(ident, pair, rep)][slot].append(
                (variant, (row["thermal"] or "").strip(), gpu, frame,
                 number(row["cpu_ms"], line, "cpu_ms"), integer(row["bytes"], line, "bytes")))
    if not groups:
        raise ValueError(f"{path}: no data rows")
    return groups


def analyse_group(key, slots):
    ident, pair, rep = key
    base, cand = pair
    out = dict(id=ident, pair=pair, rep=rep, order="", thermal="", frames=0,
               slot0_ms=None, slot1_ms=None, slot2_ms=None, slot3_ms=None,
               base_ms=None, cand_ms=None, gain_ms=None, gain_pct=None,
               drift_pct=None, inner_drift_pct=None, cpu_median_ms=None, peak_allocated_bytes=None, valid=False, reason="")
    reasons = []
    if set(slots) != {0, 1, 2, 3}:
        out["reason"] = f"slots {sorted(slots)} != 0..3"
        return out

    order = []
    for slot in range(4):
        if sorted(x[3] for x in slots[slot]) != list(range(3,15)):
            out["reason"] = f"slot {slot} does not contain frames 3..14"
            return out
        kinds = {x[0] for x in slots[slot]}
        if len(kinds) != 1:
            out["reason"] = f"slot {slot} mixes variants {sorted(kinds)}"
            return out
        order.append(kinds.pop())
    out["order"] = "".join(order)
    if base == cand:
        if order != [base] * 4:
            out["reason"] = f"A/A pair {pair} has order {out['order']}"
            return out
        base_slots, cand_slots = (0, 3), (1, 2)
    elif out["order"] == base + cand + cand + base:
        base_slots, cand_slots = (0, 3), (1, 2)
    elif out["order"] == cand + base + base + cand:
        base_slots, cand_slots = (1, 2), (0, 3)
    else:
        out["reason"] = f"order {out['order']} is not ABBA/BAAB for pair {pair}"
        return out

    medians = [median(x[2] for x in slots[s]) for s in range(4)]
    for s in range(4):
        out[f"slot{s}_ms"] = medians[s]
    out["frames"] = sum(len(slots[s]) for s in range(4))
    out["base_ms"] = (medians[base_slots[0]] + medians[base_slots[1]]) / 2
    out["cand_ms"] = (medians[cand_slots[0]] + medians[cand_slots[1]]) / 2
    out["gain_ms"] = out["base_ms"] - out["cand_ms"]
    out["gain_pct"] = out["gain_ms"] / out["base_ms"] * 100
    drift = abs(medians[3] - medians[0]) / medians[0]
    out["drift_pct"] = drift * 100

    samples = [x for s in range(4) for x in slots[s]]
    out["cpu_median_ms"] = median(x[4] for x in samples)
    out["peak_allocated_bytes"] = max(x[5] for x in samples)
    inner = abs(medians[2] - medians[1]) / medians[1]
    out["inner_drift_pct"] = 100 * inner
    if inner >= DRIFT_LIMIT:
        reasons.append("inner drift >= 10%")
    thermals = {x[1] for x in samples}
    out["thermal"] = "|".join(sorted(thermals))
    if "" in thermals:
        reasons.append("thermal missing")
    elif len(thermals) != 1:
        reasons.append("thermal mixed")
    if drift >= DRIFT_LIMIT:
        reasons.append(f"drift {drift * 100:.2f}% >= {DRIFT_LIMIT * 100:.0f}%")
    out["valid"] = not reasons
    out["reason"] = "; ".join(reasons)
    return out


def summarise(rows):
    by_pair = defaultdict(list)
    for row in rows:
        by_pair[(row["id"],row["thermal"], row["pair"])].append(row)

    noise = {}
    for (ident, heat, pair), group in by_pair.items():
        if pair[0] != pair[1]:
            continue
        valid = [r for r in group if r["valid"]]
        entry = noise.setdefault((ident,heat), {"count": 0, "ms": None, "pct": None})
        entry["count"] += len(valid)
        for r in valid:
            if entry["ms"] is None or abs(r["gain_ms"]) > entry["ms"]:
                entry["ms"] = abs(r["gain_ms"])
            if entry["pct"] is None or abs(r["gain_pct"]) > entry["pct"]:
                entry["pct"] = abs(r["gain_pct"])

    out = []
    for (ident, heat, pair), group in sorted(by_pair.items()):
        valid = [r for r in group if r["valid"]]
        gains = [r["gain_ms"] for r in valid]
        aa = noise.get((ident,heat), {"count": 0, "ms": None, "pct": None})
        kind = "AA" if pair[0] == pair[1] else "candidate"
        row = dict(id=ident, thermal=heat, pair=pair, kind=kind, groups=len(group),
                   valid_groups=len(valid),
                   median_base_ms=median(r["base_ms"] for r in valid) if valid else None,
                   median_gain_ms=median(gains) if gains else None,
                   median_gain_pct=median(r["gain_pct"] for r in valid) if valid else None,
                   min_gain_ms=min(gains) if gains else None,
                   max_gain_ms=max(gains) if gains else None,
                   aa_valid_groups=aa["count"], noise_ms=aa["ms"],
                   noise_pct=aa["pct"], direction="none", passes=False, reason="")
        if gains:
            if all(g > 0 for g in gains):
                row["direction"] = "faster"
            elif all(g < 0 for g in gains):
                row["direction"] = "slower"
            else:
                row["direction"] = "mixed"

        reasons = []
        if aa["count"] < MIN_GROUPS:
            reasons.append(f"A/A valid {aa['count']} < {MIN_GROUPS}")
        if kind == "AA":
            row["direction"] = "n/a"
            row["passes"] = not reasons
            row["reason"] = "; ".join(reasons) or "noise bound established"
        else:
            if len(valid) < MIN_GROUPS:
                reasons.append(f"valid groups {len(valid)} < {MIN_GROUPS}")
            if gains and row["direction"] != "faster":
                reasons.append(f"direction {row['direction']}")
            if row["median_gain_ms"] is not None and aa["ms"] is not None \
                    and row["median_gain_ms"] <= aa["ms"]:
                reasons.append("median gain <= A/A noise")
            row["passes"] = not reasons
            row["reason"] = "; ".join(reasons) or "GPU gain beyond noise; whole-frame metrics still pending"
        out.append(row)
    return out


def cell(value):
    if value is None:
        return ""
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, float):
        return f"{value:.6f}"
    return value


def write(path, header, rows):
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(header)
        for row in rows:
            writer.writerow([cell(row[name]) for name in header])


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    try:
        groups = load(args.input)
        rows = [analyse_group(key, groups[key]) for key in sorted(groups)]
        summary = summarise(rows)
        args.output.mkdir(parents=True, exist_ok=True)
        targets = {args.output / "pairs.csv", args.output / "summary.csv"}
        if args.input.resolve() in {t.resolve() for t in targets}:
            raise ValueError("output would overwrite the input")
        write(args.output / "pairs.csv", PAIR_HEADER, rows)
        write(args.output / "summary.csv", SUMMARY_HEADER, summary)
    except (OSError, ValueError, csv.Error) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
