"""Independent offline verification and CPU counterexamples for norm6 (F-group Neon)."""
import csv
import difflib
import hashlib
import importlib.util
import io
import json
import os
import struct
import sys
from collections import Counter, defaultdict
from pathlib import Path
import numpy as np

if not __debug__ or not sys.dont_write_bytecode:
    raise RuntimeError("Run with python3 -B")

D = Path("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07")
OUT = D / "review/norm6-neon"
L = D / "maclab"
A = D / "analysis"

report = {}


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def verify_sha_manifest(manifest_path: Path, base_dir: Path) -> dict:
    lines = [ln for ln in manifest_path.read_text().splitlines() if ln.strip()]
    ok = 0
    bad = []
    for ln in lines:
        expected, rel = ln.split("  ", 1)
        target = base_dir / rel
        if not target.is_file():
            bad.append((rel, "missing"))
            continue
        actual = sha256_file(target)
        if actual == expected:
            ok += 1
        else:
            bad.append((rel, f"mismatch {actual[:12]}!={expected[:12]}"))
    return {
        "manifest": str(manifest_path.relative_to(D)),
        "manifest_sha256": sha256_file(manifest_path),
        "total": len(lines),
        "ok": ok,
        "bad": bad,
    }


# 1. Verify all lock and results manifests
manifests = [
    (L / "normal6-lock.sha256", D),
    (L / "normal6-reader-lock.sha256", D),
    (L / "normal6-result-lock.sha256", D),
    (L / "round6-pre.sha256", D),
    (A / "norm6-pilot/results.sha256", A / "norm6-pilot"),
    (A / "norm6-focus-pilot/results.sha256", A / "norm6-focus-pilot"),
    (A / "norm6-formal/results.sha256", A / "norm6-formal"),
    (A / "norm6-focus-formal/results.sha256", A / "norm6-focus-formal"),
]
report["manifests"] = [verify_sha_manifest(m, b) for m, b in manifests]
for m in report["manifests"]:
    assert m["ok"] == m["total"] and not m["bad"], m

# 2. Source / patch.diff / witness.metal equivalence checks
work_a = D / "work/labinputs/graphics/src/apple"
work_b = D / "work/labw3/graphics/src/apple"
files_a = {p.relative_to(work_a).as_posix() for p in work_a.rglob("*") if p.is_file()}
files_b = {p.relative_to(work_b).as_posix() for p in work_b.rglob("*") if p.is_file()}
added = sorted(files_b - files_a)
removed = sorted(files_a - files_b)
changed_files = []
for rel in sorted(files_a & files_b):
    if (work_a / rel).read_bytes() != (work_b / rel).read_bytes():
        changed_files.append(rel)

patch_expected = []
for f in ["witness.metal", "pipeline.rs", "scene.rs", "review.rs"]:
    pa = work_a / f
    pb = work_b / f
    ta = pa.read_text() if pa.is_file() else ""
    tb = pb.read_text()
    patch_expected.extend(
        difflib.unified_diff(
            ta.splitlines(True),
            tb.splitlines(True),
            fromfile=("a/graphics/src/apple/" + f if ta else "/dev/null"),
            tofile="b/graphics/src/apple/" + f,
        )
    )
patch_actual = (D / "tools/norm6/patch.diff").read_text()
patch_matches = "".join(patch_expected) == patch_actual

daylight = (work_a / "bench219/F/daylight.metal").read_text()
witness = (D / "tools/norm6/witness.metal").read_text()
assert witness == (work_b / "witness.metal").read_text()
assert witness.startswith(daylight)


def extract_fn(src: str, sig: str) -> str:
    s = src.index(sig)
    return src[s : src.index("\n}", s) + 2]


# Compare district_normal vs n6_normal, f1_landscape vs n6_landscape, facade_fs vs w_facade_C/N, and 9 w_*_fs
fn_diffs = {}
for label, orig_sig, new_sig in [
    ("normal", "metal::float3 district_normal(", "metal::float3 n6_normal("),
    ("landscape", "inline metal::float4 f1_landscape(", "inline metal::float4 n6_landscape("),
    ("facade_C", "fragment facade_fsOutput facade_fs(", "fragment Out231W w_facade_C("),
    ("facade_N", "fragment facade_fsOutput facade_fs(", "fragment Out231W w_facade_N("),
]:
    a_fn = extract_fn(daylight, orig_sig)
    b_fn = extract_fn(witness, new_sig)
    d_lines = [
        ln
        for ln in difflib.unified_diff(a_fn.splitlines(), b_fn.splitlines(), lineterm="", n=0)
        if not ln.startswith(("---", "+++", "@@"))
    ]
    fn_diffs[label] = d_lines

non_facade_diffs = {}
for name in "air skin deck terrain land ridge sea tree traffic".split():
    a_fn = extract_fn(daylight, f"fragment {name}_fsOutput {name}_fs(")
    b_fn = extract_fn(witness, f"fragment Out231W w_{name}_fs(")
    d_lines = [
        ln
        for ln in difflib.unified_diff(a_fn.splitlines(), b_fn.splitlines(), lineterm="", n=0)
        if not ln.startswith(("---", "+++", "@@"))
    ]
    non_facade_diffs[name] = len(d_lines)

report["source_audit"] = {
    "added_in_labw3": added,
    "removed_in_labw3": removed,
    "modified_in_labw3": changed_files,
    "patch_diff_exact_match": patch_matches,
    "witness_starts_with_daylight": witness.startswith(daylight),
    "fn_diffs": fn_diffs,
    "non_facade_diff_line_counts": non_facade_diffs,
}

# 3. Analyze norm6-formal CSVs thoroughly
def read_csv(p: Path):
    with p.open("r", newline="") as f:
        return list(csv.DictReader(f))


formal_summary = read_csv(A / "norm6-formal/summary.csv")
formal_pairs = read_csv(A / "norm6-formal/pairs.csv")
formal_events = read_csv(A / "norm6-formal/events.csv")
formal_rgba = read_csv(A / "norm6-formal/rgba.csv")
formal_scans = read_csv(A / "norm6-formal/scans.csv")
formal_frames = read_csv(A / "norm6-formal/frames.csv")
formal_hist = read_csv(A / "norm6-formal/historical.csv")

# 3a. Verify summary.csv 9-column wipeout and compute TRUE values from pairs.csv & events.csv
true_quad_stats = {}
for grp in ["n62-N", "n64-N", "n62-N__n64-N"]:
    gpairs = [r for r in formal_pairs if r["group"] == grp]
    blank_pairs = sum(1 for r in gpairs if r["mix_diffs"] == "")
    nonblank_pairs = sum(1 for r in gpairs if r["mix_diffs"] != "")
    first_pair_blank = gpairs[0]["mix_diffs"] == ""
    mix_pairs = sum(1 for r in gpairs if r["mix_diffs"] not in ("", "0"))
    mix_sum = sum(int(r["mix_diffs"]) for r in gpairs if r["mix_diffs"] != "")
    in_pairs = sum(1 for r in gpairs if r["inside_diffs"] not in ("", "0"))
    in_sum = sum(int(r["inside_diffs"]) for r in gpairs if r["inside_diffs"] != "")
    inc_pairs = sum(1 for r in gpairs if r["incomplete_diffs"] not in ("", "0"))
    inc_sum = sum(int(r["incomplete_diffs"]) for r in gpairs if r["incomplete_diffs"] != "")
    # Union from events.csv
    gev = [r for r in formal_events if r["group"] == grp and r["aux"] == "1"]
    mix_u = len({(r["serial"], r["x"], r["y"]) for r in gev if r["blockL"] == "1"})
    in_u = len({(r["serial"], r["x"], r["y"]) for r in gev if r["blockL"] == "0"})
    inc_u = len({(r["serial"], r["x"], r["y"]) for r in gev if r["blockL"] == "2"})
    srow = next(r for r in formal_summary if r["group"] == grp)
    summary_cols_blank = all(
        srow[c] == ""
        for c in [
            "mix_diffs_pairs",
            "mix_diffs_sum",
            "mix_diffs_union",
            "inside_diffs_pairs",
            "inside_diffs_sum",
            "inside_diffs_union",
            "incomplete_diffs_pairs",
            "incomplete_diffs_sum",
            "incomplete_diffs_union",
        ]
    )
    true_quad_stats[grp] = {
        "total_pairs": len(gpairs),
        "first_pair_serial_left_right": (gpairs[0]["serial"], gpairs[0]["left"], gpairs[0]["right"]),
        "first_pair_blank": first_pair_blank,
        "blank_pairs_in_pairs_csv": blank_pairs,
        "nonblank_pairs_in_pairs_csv": nonblank_pairs,
        "summary_9_cols_all_blank": summary_cols_blank,
        "true_mix": {"pairs": mix_pairs, "sum": mix_sum, "union": mix_u},
        "true_inside": {"pairs": in_pairs, "sum": in_sum, "union": in_u},
        "true_incomplete": {"pairs": inc_pairs, "sum": inc_sum, "union": inc_u},
    }

# 3b. Analyze events.csv: unstamped (key==0) vs stamped facade on color diffs, blockL vs blockR, derived flag, signed zeros
events_breakdown = defaultdict(Counter)
color_only_details = []
block_mismatch_count = 0
derived0_in_events = 0
signed_zero_only_events = 0
mask_counts_by_group = defaultdict(Counter)

for e in formal_events:
    bef = [int(x, 16) for x in e["before"].split()]
    aft = [int(x, 16) for x in e["after"].split()]
    kL, kR = bef[0], aft[0]
    stamped_state = (
        "both_unstamped_key0"
        if (kL == 0 and kR == 0)
        else ("one_unstamped" if (kL == 0 or kR == 0) else "both_stamped")
    )
    if kL != 0 and (kL >> 31) == 0 and e["relation"] == "NN":
        derived0_in_events += 1
    if e["blockL"] != e["blockR"]:
        block_mismatch_count += 1
    events_breakdown[e["group"]][(e["main"], e["aux"], e["mask"], stamped_state, f"bL={e['blockL']}")] += 1
    mask_counts_by_group[e["group"]][(e["main"], e["mask"])] += 1
    if e["main"] == "1":
        pageL, triL, matL, drvL = (kL >> 19) & 31, kL & 0x7FFFF, (kL >> 24) & 127, kL >> 31
        color_only_details.append(
            {
                "group": e["group"],
                "serial": int(e["serial"]),
                "left": e["left"],
                "right": e["right"],
                "x": int(e["x"]),
                "y": int(e["y"]),
                "aux": int(e["aux"]),
                "mask": e["mask"],
                "stamped": stamped_state,
                "page": pageL,
                "tri": triL,
                "mat": matL,
                "derived": drvL,
                "blockL": int(e["blockL"]),
            }
        )
    # Check if any diff word is +0.0 vs -0.0
    if e["aux"] == "1" and e["relation"] == "NN":
        diff_words = [i for i in range(1, 15) if bef[i] != aft[i]]
        if diff_words and all({bef[i], aft[i]} == {0, 0x80000000} for i in diff_words):
            signed_zero_only_events += 1

# Summarize main==1 unique locations across all groups including n61-F from rgba.csv
rgba_main_by_group = defaultdict(lambda: defaultdict(set))
rgba_n61_F_frames = defaultdict(set)
for r in formal_rgba:
    if r["channel"] == "main":
        rgba_main_by_group[r["group"]][int(r["serial"])].add((int(r["x"]), int(r["y"])))
        if r["group"] == "n61-F":
            rgba_n61_F_frames[int(r["serial"])].add((int(r["x"]), int(r["y"])))

# Check where n61-F's 334 main-color-diff pixels land in n62-N rep 0 key buffer (pinpoint seek!)
n61_F_key_breakdown = {}
for ser, pts in sorted(rgba_n61_F_frames.items()):
    p_a = L / f"n62-N/data/{ser}-0000-a.bin"
    cnt = Counter()
    with p_a.open("rb") as f:
        for x, y in pts:
            f.seek((y * 1536 + x) * 16)
            k = struct.unpack("<I", f.read(4))[0]
            if k == 0:
                cnt["unstamped_non_facade"] += 1
            else:
                mat = (k >> 24) & 127
                page = (k >> 19) & 31
                drv = k >> 31
                cnt[f"facade_p{page}_m{mat}_d{drv}"] += 1
    n61_F_key_breakdown[ser] = dict(cnt)

# Check whether ANY n61-F or n63-C main color diff hit the 258 focus pixels in frame 558
focus_samples = read_csv(A / "norm6-focus-formal/samples.csv")
focus_coords = {(int(r["x"]), int(r["y"])) for r in focus_samples}
assert len(focus_coords) == 258
f558_rgba_on_focus = {}
for grp, fdict in rgba_main_by_group.items():
    pts558 = fdict.get(558, set())
    if pts558:
        f558_rgba_on_focus[grp] = {
            "total_558_main_diff_pts": len(pts558),
            "on_258_focus": len(pts558 & focus_coords),
            "coords": sorted(pts558),
        }

# 3c. Scans summary: derived==0 counts, maxima, threshold counts
scans_summary = {
    "rows": len(formal_scans),
    "N_rows": 0,
    "derived0_by_serial": {},
    "any_normal_delta_above_1e_5": 0,
    "any_fp_rel_above_1e_5": 0,
    "any_cross_norm_floor": 0,
    "any_grazing": 0,
    "max_normal_delta": 0.0,
    "max_fp_delta": 0.0,
    "max_fp_rel": 0.0,
}
for r in formal_scans:
    if r["derived"] != "":
        scans_summary["N_rows"] += 1
        d0 = int(r["facade"]) - int(r["derived"])
        if d0 > 0:
            scans_summary["derived0_by_serial"][int(r["serial"])] = d0
        scans_summary["any_normal_delta_above_1e_5"] += int(r["normal_delta_above_1e5"])
        scans_summary["any_fp_rel_above_1e_5"] += int(r["fp_relative_above_1e5"])
        scans_summary["any_cross_norm_floor"] += int(r["cross_norm_floor"])
        scans_summary["any_grazing"] += int(r["grazing"])
        if r["normal_delta_max"]:
            scans_summary["max_normal_delta"] = max(scans_summary["max_normal_delta"], float(r["normal_delta_max"]))
            scans_summary["max_fp_delta"] = max(scans_summary["max_fp_delta"], float(r["footprint_delta_max"]))
            scans_summary["max_fp_rel"] = max(scans_summary["max_fp_rel"], float(r["footprint_relative_max"]))

# Check what materials the derived==0 facade pixels in pilot n602-N frame 322 have (single frame, fast chunked read)
p322_a = np.memmap(L / "n602-N/data/322-0000-a.bin", mode="r", dtype="<u4", shape=(1081, 1536, 4))
p322_b = np.memmap(L / "n602-N/data/322-0000-b.bin", mode="r", dtype="<u4", shape=(1081, 1536, 4))
p322_c = np.memmap(L / "n602-N/data/322-0000-c.bin", mode="r", dtype="<u4", shape=(1081, 1536, 4))
p322_d = np.memmap(L / "n602-N/data/322-0000-d.bin", mode="r", dtype="<u4", shape=(1081, 1536, 2))
p322_e = np.memmap(L / "n602-N/data/322-0000-e.bin", mode="r", dtype="<u4", shape=(1081, 1536, 1))
k322 = p322_a[:, :, 0]
d0_mask = (k322 != 0) & ((k322 >> 31) == 0)
ys, xs = np.nonzero(d0_mask)
d0_mats = Counter(((k322[ys, xs] >> 24) & 127).tolist())
d0_pages = Counter(((k322[ys, xs] >> 19) & 31).tolist())
# Verify footprint and ||normal|| on those 800 derived==0 pixels
d0_raw = np.concatenate([arr[ys, xs] for arr in (p322_a, p322_b, p322_c, p322_d, p322_e)], axis=1)
d0_f = d0_raw.view("<f4")[:, 1:].astype(np.float64)
d0_dx, d0_dy, d0_n, d0_fp, d0_pw = d0_f[:, 3:6], d0_f[:, 6:9], d0_f[:, 9:12], d0_f[:, 12], d0_f[:, 13]
d0_fp_calc = np.maximum(0.01, np.linalg.norm(np.abs(d0_dx) + np.abs(d0_dy), axis=1))
d0_n_norm = np.linalg.norm(d0_n, axis=1)
d0_mat54_60 = int(np.count_nonzero((d0_pw >= 53.9) & (d0_pw < 60.1)))
d0_dot_pos = int(np.count_nonzero(((d0_pw >= 53.9) & (d0_pw < 60.1)) & (np.sum(d0_n * d0_f[:, :3], axis=1) > 0)))
d0_check = {
    "count_322": int(len(ys)),
    "pages": dict(d0_pages),
    "mats": dict(d0_mats),
    "fp_rel_max": float(np.max(np.abs(d0_fp - d0_fp_calc) / d0_fp_calc)),
    "normal_len_min": float(np.min(d0_n_norm)),
    "normal_len_max": float(np.max(d0_n_norm)),
    "in_53.9_60.1_range": d0_mat54_60,
    "in_53.9_60.1_and_post_flipped": d0_dot_pos,
}

# 3d. Spot-check raw binary pixels in formal (n62-N 558, n64-N 523, n63-C 322)
spot_checks = []
def read_pixel_words(run: str, serial: int, rep: int, x: int, y: int):
    words = []
    for tag, n in [("a", 4), ("b", 4), ("c", 4), ("d", 2), ("e", 1)]:
        p = L / f"{run}/data/{serial}-{rep:04d}-{tag}.bin"
        with p.open("rb") as f:
            f.seek((y * 1536 + x) * n * 4)
            words.extend(struct.unpack(f"<{n}I", f.read(n * 4)))
    pm = L / f"{run}/main/{serial}-{rep:04d}.bgra"
    with pm.open("rb") as f:
        f.seek((y * 1536 + x) * 4)
        px = struct.unpack("<I", f.read(4))[0]
    return words, px

for e in [
    next(r for r in formal_events if r["group"] == "n62-N" and r["main"] == "1" and r["aux"] == "0"),
    next(r for r in formal_events if r["group"] == "n62-N" and r["main"] == "1" and r["aux"] == "1"),
    next(r for r in formal_events if r["group"] == "n64-N" and r["main"] == "1" and r["aux"] == "1"),
    next(r for r in formal_events if r["group"] == "n63-C" and r["main"] == "1"),
]:
    runL, repL = e["left"].rsplit("_", 1)
    runR, repR = e["right"].rsplit("_", 1)
    ser, x, y = int(e["serial"]), int(e["x"]), int(e["y"])
    wL, pxL = read_pixel_words(runL, ser, int(repL), x, y)
    wR, pxR = read_pixel_words(runR, ser, int(repR), x, y)
    hL = " ".join(f"{w:08x}" for w in wL)
    hR = " ".join(f"{w:08x}" for w in wR)
    assert hL == e["before"] and hR == e["after"], (e, hL, hR)
    assert pxL != pxR
    spot_checks.append(
        {
            "group": e["group"],
            "serial": ser,
            "left": e["left"],
            "right": e["right"],
            "xy": (x, y),
            "mask": e["mask"],
            "aux": int(e["aux"]),
            "keyL": f"{wL[0]:08x}",
            "keyR": f"{wR[0]:08x}",
            "pxL": f"{pxL:08x}",
            "pxR": f"{pxR:08x}",
            "binary_matches_events_csv": True,
        }
    )

# GPU timing medians per arm (from observed.csv in maclab/n6*)
gpu_medians = {}
for run in ["n61-F", "n62-N", "n63-C", "n64-N"]:
    obs = read_csv(L / run / "observed.csv")
    ms = [float(r["gpu_ms"]) for r in obs]
    ms558 = [float(r["gpu_ms"]) for r in obs if r["serial"] == "558"]
    gpu_medians[run] = {
        "n": len(ms),
        "median_ms": float(np.median(ms)),
        "median_558_ms": float(np.median(ms558)),
    }

# Historical agreement check
hist_same = Counter((r["run"], r["same"]) for r in formal_hist)

report["formal_audit"] = {
    "summary_9col_wipeout": true_quad_stats,
    "events_rows": len(formal_events),
    "events_blockL_ne_blockR": block_mismatch_count,
    "events_derived0_NN": derived0_in_events,
    "events_signed_zero_only": signed_zero_only_events,
    "events_breakdown_by_group": {
        g: {str(k): v for k, v in sorted(c.items())} for g, c in events_breakdown.items()
    },
    "color_event_rows_count": len(color_only_details),
    "color_events_sample_summary": Counter(
        (d["group"], d["serial"], d["aux"], d["mask"], d["stamped"], d["page"], d["mat"], d["blockL"])
        for d in color_only_details
    ),
    "n61_F_main_diff_key_breakdown": n61_F_key_breakdown,
    "frame558_main_diffs_vs_258_focus": f558_rgba_on_focus,
    "scans_summary": scans_summary,
    "pilot_322_derived0_check": d0_check,
    "raw_binary_spot_checks": spot_checks,
    "gpu_medians_ms": gpu_medians,
    "historical_same_counts": {str(k): v for k, v in sorted(hist_same.items())},
}
report["formal_audit"]["color_events_sample_summary"] = {
    str(k): v for k, v in sorted(report["formal_audit"]["color_events_sample_summary"].items())
}

# 4. Minimal CPU Counterexamples against tools/norm6/inspect_normals.py and focus.py
spec = importlib.util.spec_from_file_location("inspect_normals", str(D / "tools/norm6/inspect_normals.py"))
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

counterexamples = {}

# CE-1: summary.csv 9-column wipeout & TypeError crash
def run_main_summary_snippet(Lk):
    hint = Lk[0]
    out = {}
    for t in ["mix_diffs", "inside_diffs", "incomplete_diffs"]:
        available = hint[t] != ""
        out[t + "_pairs"] = sum(r[t] > 0 for r in Lk) if available else ""
        out[t + "_sum"] = sum(r[t] for r in Lk) if available else ""
    return out

# Build two minimal synthetic NN pairs via mod.measure()
H, W = mod.H, mod.W
orig_plane = mod.plane
try:
    def make_pair(has_diff: bool):
        imgs = [{}, {}]
        keys = [("t-N", 211, 0), ("t-N", 211, 1)]
        for j, key in enumerate(keys):
            mod.index[key] = {}
            for t in mod.colors + list("abcde"):
                ch = mod.sizes[t][0] // 6144 if t in "abcde" else 1
                z = np.zeros((H, W, ch), dtype="u4")
                imgs[j][t] = z
                if t == "a":
                    z[0, 0, 0] = 0xA0080001
                    z[0, 1, 0] = 0xA0080002  # makes (0,0)-(1,1) a mix quad (group2 == 1)
                if has_diff and t == "b" and j == 1:
                    z[0, 0, 0] = 0x3F800000  # dxX changed
            for t in mod.colors + mod.ini + list("abcde"):
                mod.index[key][t] = (None, j if (has_diff and t == "b") else 0)
        mod.plane = lambda key, t: imgs[key[-1]][t]
        buf = io.StringIO()
        wr = csv.writer(buf)
        acc = Counter()
        res = mod.measure(*keys, "t-N", {}, {"events": wr, "rgba": wr}, acc)
        for key in keys:
            mod.index.pop(key)
        return res

    r_zero = make_pair(False)
    r_diff = make_pair(True)
    # Case 1a: zero-diff first, diff second -> silently wipes all 9 columns
    wiped = run_main_summary_snippet([r_zero, r_diff])
    # Case 1b: diff first, zero-diff second -> TypeError crash
    crashed_err = None
    try:
        run_main_summary_snippet([r_diff, r_zero])
    except TypeError as exc:
        crashed_err = repr(exc)
    counterexamples["CE1_summary_wipeout_and_crash"] = {
        "r_zero_mix_diffs": r_zero["mix_diffs"],
        "r_diff_mix_diffs": r_diff["mix_diffs"],
        "case_a_zero_first_wiped_summary": wiped,
        "case_b_diff_first_exception": crashed_err,
    }

    # CE-2: Unstamped key==0 color diff vs stamped key!=0 equal color diff
    def make_color_only(stamped: bool, rel: str):
        imgs = [{}, {}]
        keys = [(f"t-{rel[0]}", 558, 0), (f"t-{rel[1]}", 558, 1)]
        for j, key in enumerate(keys):
            mod.index[key] = {}
            for t in mod.colors + list("abcde"):
                ch = mod.sizes[t][0] // 6144 if t in "abcde" else 1
                z = np.zeros((H, W, ch), dtype="u4")
                imgs[j][t] = z
                if t == "main" and j == 1:
                    z[0, 0, 0] = 0x00010000
                if stamped and t == "a":
                    z[0, 0, 0] = 0xA0080001 if key[0][-1] == "N" else 0x20080001
            for t in mod.colors + mod.ini + list("abcde"):
                mod.index[key][t] = (None, j if t == "main" else 0)
        mod.plane = lambda key, t: imgs[key[-1]][t]
        ev_buf = io.StringIO()
        wr = csv.writer(ev_buf)
        acc = Counter()
        mod.measure(*keys, rel, {}, {"events": wr, "rgba": io.StringIO() and csv.writer(io.StringIO())}, acc)
        for key in keys:
            mod.index.pop(key)
        return ev_buf.getvalue().strip(), dict(acc)

    ev_nn_unstamped, acc_nn_u = make_color_only(False, "NN")
    ev_nn_stamped, acc_nn_s = make_color_only(True, "NN")
    ev_cc_unstamped, acc_cc_u = make_color_only(False, "CC")
    ev_cc_stamped, acc_cc_s = make_color_only(True, "CC")
    counterexamples["CE2_unstamped_conflated_with_equal"] = {
        "NN_unstamped_acc": {str(k): v for k, v in acc_nn_u.items()},
        "NN_stamped_acc": {str(k): v for k, v in acc_nn_s.items()},
        "NN_indistinguishable_in_summary": acc_nn_u == acc_nn_s,
        "NN_unstamped_blockL_is_0_inside": ev_nn_unstamped.split(",")[9] == "0",
        "CC_unstamped_acc": {str(k): v for k, v in acc_cc_u.items()},
        "CC_stamped_acc": {str(k): v for k, v in acc_cc_s.items()},
        "CC_indistinguishable_in_summary": acc_cc_u == acc_cc_s,
    }

    # CE-3: quads[0] left-arm asymmetry when neighbor receiver changes
    def make_asym_quad(swap: bool):
        imgs = [{}, {}]
        keys = [("t-N", 558, 0), ("t-N", 558, 1)]
        for j, key in enumerate(keys):
            mod.index[key] = {}
            for t in mod.colors + list("abcde"):
                ch = mod.sizes[t][0] // 6144 if t in "abcde" else 1
                z = np.zeros((H, W, ch), dtype="u4")
                imgs[j][t] = z
                if t == "a":
                    side = j ^ int(swap)
                    z[0:2, 0:2, 0] = 0xA0080001
                    if side == 1:
                        z[0, 1, 0] = 0xA0080002  # makes quad mixed on side==1 only
                if t == "b" and j == 1:
                    z[0, 0, 0] = 0x3F800000  # dxX diff on (0,0)
            for t in mod.colors + mod.ini + list("abcde"):
                mod.index[key][t] = (None, j if t in ("a", "b") else 0)
        mod.plane = lambda key, t: imgs[key[-1]][t]
        wr = csv.writer(io.StringIO())
        res = mod.measure(*keys, "t-N", {}, {"events": wr, "rgba": wr}, Counter())
        for key in keys:
            mod.index.pop(key)
        return {"inside_diffs": res["inside_diffs"], "mix_diffs": res["mix_diffs"]}

    counterexamples["CE3_quads0_left_arm_bias"] = {
        "L_inside_R_mix": make_asym_quad(False),
        "L_mix_R_inside": make_asym_quad(True),
    }
finally:
    mod.plane = orig_plane

# CE-4: check_chunk gaps (derived==0 bogus footprint & bogus normal; derived==1 zero normal)
x_bogus_d0 = np.zeros((1, 15), "<u4")
x_bogus_d0[0, 0] = 0x20080001  # valid, derived=0, page=1, mat=32
x_bogus_d0[0, 1:] = np.array([0, 0, 10, 0, 0, 0, 0, 0, 0, 100, 0, 0, 9999.0, 32.0], dtype="<f4").view("<u4")
mod.check_chunk(x_bogus_d0, "N")  # passes silently!
x_zero_n_d1 = np.zeros((1, 15), "<u4")
x_zero_n_d1[0, 0] = 0xA0080001  # valid, derived=1
x_zero_n_d1[0, 1:] = np.array([0, 0, 10, 1, 0, 0, 0, 1, 0, 0, 0, 0, 1.414, 32.0], dtype="<f4").view("<u4")
mod.check_chunk(x_zero_n_d1, "N")  # passes check_chunk silently!

# Signed zero bit difference
x_pz = np.zeros((1, 15), "<u4"); x_pz[0, 0] = 0xA0080001
x_nz = x_pz.copy(); x_nz[0, 4] = 0x80000000  # -0.0 in dxX
sz_flag = int(mod.code_diff(x_pz, x_nz, "NN")[0])

counterexamples["CE4_check_chunk_and_signed_zero"] = {
    "derived0_bogus_fp9999_and_n100_passed_check_chunk": True,
    "derived1_zero_normal_passed_check_chunk": True,
    "signed_zero_dxX_triggers_code_diff_flag": sz_flag,
}

# CE-5: focus.py asymmetric membership crash & class-change silent drop
# Reproduce lines 139-162 logic verbatim from tools/norm6/focus.py
detail_l = {(239, 706): (np.zeros(15, "<u4"), 0, True, "diagonal"), (999, 999): (np.zeros(15, "<u4"), 0, True, "other_edge")}
detail_r = {(239, 706): (np.zeros(15, "<u4"), 0, True, "diagonal")}
focus_asym_err = None
try:
    for p in detail_l.keys() | detail_r.keys():
        assert p in detail_l and p in detail_r, "missing matching side"
except AssertionError as exc:
    focus_asym_err = repr(exc)

# Class change drop: pixel in rect both sides, ed=True, g='inside' != t='other_edge'
sets = defaultdict(set)
p = (239, 706)
va, vb, g, t, ed = True, True, "inside", "other_edge", True
if va and vb:
    sets["both"].add(p)
    if g == t:
        sets[g].add(p)
if ed:
    sets["fields"].add(p)
if ed and va and vb and g == t:
    sets["changed_" + g].add(p)
counterexamples["CE5_focus_membership_and_class_change"] = {
    "asymmetric_membership_exception": focus_asym_err,
    "class_change_fields_len": len(sets["fields"]),
    "class_change_sum_changed_buckets": sum(len(sets["changed_" + c]) for c in ["diagonal", "diagonal_plus_other", "inside", "other_edge", "incomplete"]),
}

report["counterexamples"] = counterexamples

out_json = OUT / "verify_norm6.json"
out_json.write_text(json.dumps(report, indent=2, ensure_ascii=False))
print("WROTE", out_json)
print("MANIFESTS:", [(m["manifest"], m["ok"], m["total"]) for m in report["manifests"]])
print("PATCH_MATCH:", report["source_audit"]["patch_diff_exact_match"], "MODIFIED:", report["source_audit"]["modified_in_labw3"], "ADDED:", report["source_audit"]["added_in_labw3"])
print("9-COL WIPEOUT:", json.dumps(true_quad_stats, indent=2))
print("COLOR EVENTS:", json.dumps(report["formal_audit"]["color_events_sample_summary"], indent=2))
print("N61-F 334 PTS:", json.dumps(n61_F_key_breakdown, indent=2))
print("F558 ON FOCUS:", json.dumps(f558_rgba_on_focus, indent=2))
print("SCANS:", json.dumps(scans_summary, indent=2))
print("D0 322:", json.dumps(d0_check, indent=2))
print("GPU MEDIANS:", json.dumps(gpu_medians, indent=2))
print("COUNTEREXAMPLES:", json.dumps(counterexamples, indent=2))
