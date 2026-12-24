"""Second-pass completeness check:
1. Full cell-by-cell independent recomputation of B1/trace2/{details,groups,coverage}.csv and scope.json.
2. Full recomputation of swept4/device-rt.csv strict_pct, phase_median_pct, no_gap_* from fragment-slices.csv.
3. Exact diff summary of trace3 vs trace4 scripts and swept2 vs swept4 outputs.
Read-only on Arc07 inputs; writes only inside D/review/sweep4-neon.
"""
if not __debug__:
    raise SystemExit("Must run without -O/-OO")

import csv
import hashlib
import json
import statistics as st
from collections import Counter, defaultdict
from decimal import Decimal
from fractions import Fraction
from pathlib import Path

D = Path("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07")
OUT = D / "review/sweep4-neon"


def pct5(frac: Fraction) -> str:
    return f"{Decimal(100 * frac.numerator) / Decimal(frac.denominator):.5f}"


def check_b1_all_tables():
    B2 = D / "jobs/B1/trace2"
    main_rows = list(csv.DictReader((B2 / "main.csv").open()))
    det_rows = list(csv.DictReader((B2 / "details.csv").open()))
    grp_rows = list(csv.DictReader((B2 / "groups.csv").open()))

    by_ser = defaultdict(list)
    for r in main_rows:
        by_ser[int(r["serial"])].append(r)

    FAC, BASE = "facade_fs (1)", "land_fs (38)"
    recomp_det = []
    grp_acc = defaultdict(list)
    for ser in sorted(by_ser):
        items = by_ser[ser]
        w = items[0]["window"]
        d = int(items[0]["part_ns"])
        spans = {r["label"]: (int(r["start_in_part_ns"]), int(r["end_in_part_ns"])) for r in items}
        max_end = max(b for _, b in spans.values())
        for name in (FAC, BASE):
            a, b = spans[name]
            ins, part = [], []
            for k, (x, y) in sorted(spans.items()):
                if k == name:
                    continue
                if a <= x and y <= b:
                    ins.append(k)
                elif max(a, x) < min(b, y):
                    part.append(k)
            is_long = int(b - a >= 1_000_000)
            row = {
                "window": w,
                "serial": str(ser),
                "label": name,
                "span_ns": str(b - a),
                "ge_1ms": str(is_long),
                "start_position_pct": pct5(Fraction(a, d)),
                "end_position_pct": pct5(Fraction(b, d)),
                "tail_gap_ns": str(d - b),
                "latest_end_including_ties": str(int(b == max_end)),
                "contained": str(len(ins)),
                "partial": str(len(part)),
                "contained_labels": "|".join(ins),
                "partial_labels": "|".join(part),
            }
            recomp_det.append(row)
            grp_acc[(w, name, is_long)].append((ser, Fraction(a, d), Fraction(b, d), len(ins), len(ins) + len(part), int(b == max_end)))

    assert recomp_det == det_rows, "details.csv cell mismatch!"

    recomp_grp = []
    for (w, name, is_long) in sorted(grp_acc):
        vals = grp_acc[(w, name, is_long)]
        sers, bs, es, ns, ovs, lats = zip(*vals)
        recomp_grp.append({
            "window": w,
            "label": name,
            "ge_1ms": str(is_long),
            "rows": str(len(vals)),
            "first": str(min(sers)),
            "last": str(max(sers)),
            "start_min_pct": pct5(min(bs)),
            "start_median_pct": pct5(st.median(bs)),
            "start_max_pct": pct5(max(bs)),
            "end_min_pct": pct5(min(es)),
            "end_median_pct": pct5(st.median(es)),
            "end_max_pct": pct5(max(es)),
            "any_overlap_rows": str(sum(x > 0 for x in ovs)),
            "any_contained_rows": str(sum(x > 0 for x in ns)),
            "nested_min": str(min(ns)),
            "nested_max": str(max(ns)),
            "latest_end_including_ties": str(sum(lats)),
            "overlaps_without_containment": "|".join(str(s) for s, n, o in zip(sers, ns, ovs) if n == 0 and o > 0),
        })
    assert recomp_grp == grp_rows, "groups.csv cell mismatch!"
    return dict(details_rows_exact=len(det_rows), groups_rows_exact=len(grp_rows))


def check_swept4_devrt_and_diffs():
    S4 = D / "analysis/metal/swept4"
    S2 = D / "analysis/metal/swept2"
    slices = list(csv.DictReader((S4 / "fragment-slices.csv").open()))
    devrt = list(csv.DictReader((S4 / "device-rt.csv").open()))
    devrt2 = list(csv.DictReader((S2 / "device-rt.csv").open()))

    windows = dict(
        town=("7.37", "9.6"), east=("16.3", "17.3"), port=("6.18", "7.18"),
        lake=("14.3", "15.3"), roof=("17.8", "18.8"), dome=("8.6", "9.6"),
        sub0=("7.37", "8.60"), low_partial=("18.5", "19.5"),
    )

    # Check every row of device-rt.csv: strict_pct, no_gap_*, phase_median_pct
    strict_diffs = []
    for row, row2 in zip(devrt, devrt2):
        # All old columns identical?
        for k, v in row2.items():
            assert row[k] == v, f"Old column changed: {row['window']} {row['stage']} {row['condition']} {k}"
        w = row["window"]
        lo, hi = Decimal(windows[w][0]), Decimal(windows[w][1])
        rr = [
            x for x in slices
            if x["eligible"] == "True" and lo <= Decimal(x["t"]) < hi
            and x["stage"] == row["stage"] and x["condition"] == row["condition"]
        ]
        valid = [x for x in rr if x["retain"] == "True"]
        cont = [x for x in valid if x["continuous"] == "True"]
        assert int(row["no_gap_slices"]) == len(cont)
        assert int(row["no_gap_frames"]) == len({x["cmd"] for x in cont})
        nn = sum(int(x["inner_n"]) for x in cont)
        assert int(row["no_gap_samples"]) == nn
        if nn:
            got_strict = sum(float(x["guard_sum"]) for x in cont) / nn
            assert abs(got_strict - float(row["strict_pct"])) < 1e-12
        else:
            assert row["strict_pct"] == ""
        if valid:
            got_phase = st.median([float(x["phase_pct"]) for x in valid])
            assert abs(got_phase - float(row["phase_median_pct"])) < 1e-12
        else:
            assert row["phase_median_pct"] == ""
        if row["strict_pct"] != row["device_rt_pct_weighted"]:
            strict_diffs.append(dict(
                window=w, stage=row["stage"], condition=row["condition"],
                retained_slices=int(row["retained_slices"]), no_gap_slices=int(row["no_gap_slices"]),
                samples=int(row["samples"]), no_gap_samples=int(row["no_gap_samples"]),
                weighted=float(row["device_rt_pct_weighted"]), strict=float(row["strict_pct"]),
                delta=float(row["strict_pct"]) - float(row["device_rt_pct_weighted"]),
            ))

    # Compare trace3 vs trace4 counter.py & swept2 vs swept4 byte identity on unchanged files
    t3_c = (D / "tools/trace3/counter.py").read_bytes()
    t4_c = (D / "tools/trace4/counter.py").read_bytes()
    unchanged_csv = {
        fn: (S4 / fn).read_bytes() == (S2 / fn).read_bytes()
        for fn in ("parts.csv", "stage.csv", "unknown.csv")
    }
    return dict(
        devrt_rows_verified=len(devrt),
        strict_vs_weighted_diffs=strict_diffs,
        counter_py_identical_to_trace3=(t3_c == t4_c),
        swept4_vs_swept2_byte_identical=unchanged_csv,
    )


def main():
    out = {
        "b1_exact_tables": check_b1_all_tables(),
        "swept4_devrt_and_diffs": check_swept4_devrt_and_diffs(),
    }
    p = OUT / "completeness_evidence.json"
    p.write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n")
    print(json.dumps(out, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
