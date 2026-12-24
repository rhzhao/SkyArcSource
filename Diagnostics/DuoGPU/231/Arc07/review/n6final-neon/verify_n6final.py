import csv, hashlib, io, json, math, os, subprocess, sys
from collections import Counter, defaultdict
from pathlib import Path
import numpy as np

assert __debug__ and sys.dont_write_bytecode, "run with python3 -B"

D = Path("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07")
OUT = D / "review" / "n6final-neon" / "verify_n6final.json"

def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()

def sha256_file(p: Path) -> str:
    return sha256_bytes(p.read_bytes())

def check_manifest(p: Path, base_dir: Path, expected_self_sha=None):
    raw = p.read_bytes()
    self_sha = sha256_bytes(raw)
    if expected_self_sha is not None:
        assert self_sha == expected_self_sha, (p, self_sha, expected_self_sha)
    lines = raw.decode().splitlines()
    bad = []
    for line in lines:
        h, rel = line.split("  ", 1)
        fp = base_dir / rel
        if not fp.is_file():
            bad.append((rel, "MISSING"))
        else:
            got = sha256_file(fp)
            if got != h:
                bad.append((rel, f"MISMATCH {got} != {h}"))
    return {"path": str(p.relative_to(D)), "self_sha": self_sha, "count": len(lines), "bad": bad}

def read_csv(p: Path):
    with p.open("r", newline="") as f:
        return list(csv.DictReader(f))

res = {}

# 1. Verify all lock files and manifests
res["locks"] = {
    "n6final.sha256": check_manifest(
        D / "maclab/n6final.sha256", D,
        "b32617eb4699cae82d03682ba7d4540b7704005df4ffdfaca5b72d7d61a81986"
    ),
    "n6final-recheck.sha256": check_manifest(D / "maclab/n6final-recheck.sha256", D),
    "normal6-reader-lock.sha256": check_manifest(D / "maclab/normal6-reader-lock.sha256", D),
    "n6final-pilot": check_manifest(D / "analysis/n6final-pilot/results.sha256", D / "analysis/n6final-pilot"),
    "n6final-formal": check_manifest(D / "analysis/n6final-formal/results.sha256", D / "analysis/n6final-formal"),
    "n6final-focus-pilot": check_manifest(D / "analysis/n6final-focus-pilot/results.sha256", D / "analysis/n6final-focus-pilot"),
    "n6final-focus-formal": check_manifest(D / "analysis/n6final-focus-formal/results.sha256", D / "analysis/n6final-focus-formal"),
    "n6final-locate": check_manifest(D / "analysis/n6final-locate/results.sha256", D / "analysis/n6final-locate"),
    "E2-r6-handoff": check_manifest(D / "jobs/E2/r6/handoff.sha256", D / "jobs/E2/r6"),
}
for k, v in res["locks"].items():
    assert not v["bad"], (k, v["bad"])

# Check inputs.sha256 invariance vs norm6-formal
old_inp = [l for l in (D / "analysis/norm6-formal/inputs.sha256").read_text().splitlines() if not l.endswith("/inspect_normals.py")]
new_inp = [l for l in (D / "analysis/n6final-formal/inputs.sha256").read_text().splitlines() if not l.endswith("/inspect_normals.py")]
assert old_inp == new_inp and len(new_inp) == 5148
res["inputs_invariant_count"] = len(new_inp)

# Check byte identity of fields/frames/historical/rgba between norm6-formal and n6final-formal
byte_eq = {}
for fn in ["fields.csv", "frames.csv", "historical.csv", "rgba.csv"]:
    byte_eq[fn] = (D / "analysis/norm6-formal" / fn).read_bytes() == (D / "analysis/n6final-formal" / fn).read_bytes()
    assert byte_eq[fn], fn
res["byte_eq_vs_norm6_formal"] = byte_eq

# 2. Independently run reconcile.py (read-only) and compare to logs/n6final-cross.json
proc = subprocess.run(
    [sys.executable, "-B", str(D / "tools/n6final/reconcile.py")],
    cwd=str(D), capture_output=True, text=True, check=True,
    env={**os.environ, "TMPDIR": str(D / "review/n6final-neon/tmp")}
)
cross_disk = json.loads((D / "logs/n6final-cross.json").read_text())
cross_live = json.loads(proc.stdout)
assert cross_disk == cross_live, "reconcile.py live output != logs/n6final-cross.json"
res["reconcile_live_matches_log"] = True

# 3. Independently verify scans.csv aggregates cited in tools/n6final/report.md
scans = read_csv(D / "analysis/n6final-formal/scans.csv")
scans_by_run = defaultdict(list)
for r in scans:
    scans_by_run[r["run"]].append(r)

scan_agg = {}
for run in ("n62-N", "n64-N"):
    rows_r = scans_by_run[run]
    assert len(rows_r) == 76
    facade = sum(int(r["facade"]) for r in rows_r)
    derived = sum(int(r["derived"]) for r in rows_r)
    nonderived = sum(int(r["nonderived"]) for r in rows_r)
    nonderived_not60 = sum(int(r["nonderived_not60"]) for r in rows_r)
    nonderived_flip = sum(int(r["nonderived_flip_model"]) for r in rows_r)
    nd_len_abv = sum(int(r["nonderived_length_above_1e_minus_5"]) for r in rows_r)
    nd_fp_abv = sum(int(r["nonderived_fp_above_1e_minus_5"]) for r in rows_r)
    d_dn_abv = sum(int(r["normal_delta_above_1e_minus_5"]) for r in rows_r)
    d_fp_abv = sum(int(r["fp_relative_above_1e_minus_5"]) for r in rows_r)
    floor = sum(int(r["cross_norm_floor"]) for r in rows_r)
    graz = sum(int(r["grazing"]) for r in rows_r)
    nd_len_max = max(float(r["nonderived_length_err_max"]) for r in rows_r if r["nonderived_length_err_max"] != "")
    nd_fp_max = max(float(r["nonderived_fp_err_max"]) for r in rows_r if r["nonderived_fp_err_max"] != "")
    dn_max = max(float(r["normal_delta_max"]) for r in rows_r if r["normal_delta_max"] != "")
    fp_rel_max = max(float(r["footprint_relative_max"]) for r in rows_r if r["footprint_relative_max"] != "")
    assert facade == derived + nonderived
    scan_agg[run] = {
        "frames": len(rows_r),
        "facade": facade, "derived": derived, "nonderived": nonderived,
        "nonderived_not60": nonderived_not60, "nonderived_flip_model": nonderived_flip,
        "nd_len_above_1e_minus_5": nd_len_abv, "nd_fp_above_1e_minus_5": nd_fp_abv,
        "d_dn_above_1e_minus_5": d_dn_abv, "d_fp_above_1e_minus_5": d_fp_abv,
        "cross_norm_floor": floor, "grazing": graz,
        "nd_len_err_max": nd_len_max, "nd_fp_err_max": nd_fp_max,
        "normal_delta_max": dn_max, "footprint_relative_max": fp_rel_max,
    }
res["scans_formal_agg"] = scan_agg

# 4. Independently recompute summary.csv from pairs.csv + events.csv + rgba.csv
def verify_summary_from_tables(adir: Path):
    pairs = read_csv(adir / "pairs.csv")
    events = read_csv(adir / "events.csv")
    rgba = read_csv(adir / "rgba.csv")
    summ = read_csv(adir / "summary.csv")

    colors = ["main", "post", "planar", "mainZ", "planarZ"]
    zones = ["inside_diffs", "mix_diffs", "incomplete_diffs", "class_shift_diffs", "stamp_shift_diffs"]
    names = ["receiver", "derived", "local", "dx", "dy", "normal", "footprint", "paintW"]
    metrics = [*colors, "difference", "coincident", "only_color", "only_aux", *zones, *names]

    by_group_pairs = defaultdict(list)
    for r in pairs:
        by_group_pairs[r["group"]].append(r)

    # Unions from rgba & events
    unions = defaultdict(lambda: defaultdict(set))
    for r in rgba:
        unions[r["group"]][r["channel"]].add((int(r["serial"]), int(r["x"]), int(r["y"])))

    rec_counter = defaultdict(Counter)
    for r in events:
        g = r["group"]
        coord = (int(r["serial"]), int(r["x"]), int(r["y"]))
        m_flag = int(r["main"])
        a_flag = int(r["aux"])
        bL, bR = int(r["blockL"]), int(r["blockR"])
        rec_counter[g][(r["mask"], m_flag)] += 1
        if a_flag:
            unions[g]["difference"].add(coord)
            if m_flag:
                unions[g]["coincident"].add(coord)
            else:
                unions[g]["only_aux"].add(coord)
            for nm in names:
                if nm in r["mask"].split("+"):
                    unions[g][nm].add(coord)
            if r["relation"] == "NN":
                if bL == bR and bL in (0, 1, 2):
                    zname = zones[bL]
                elif (bL == 3) ^ (bR == 3):
                    zname = "stamp_shift_diffs"
                elif bL != bR:
                    zname = "class_shift_diffs"
                else:
                    raise AssertionError(("both unstamped with aux=1", r))
                unions[g][zname].add(coord)
        else:
            assert m_flag == 1
            unions[g]["only_color"].add(coord)

    mismatches = []
    for srow in summ:
        g = srow["group"]
        ps = by_group_pairs[g]
        assert int(srow["pairs"]) == len(ps)
        for t in metrics:
            avail = {r[t] != "" for r in ps}
            assert len(avail) == 1, (g, t, avail)
            if True in avail:
                exp_p = str(sum(int(r[t]) > 0 for r in ps))
                exp_s = str(sum(int(r[t]) for r in ps))
                exp_u = str(len(unions[g][t]))
            else:
                exp_p = exp_s = exp_u = ""
            for suf, exp in [("pairs", exp_p), ("sum", exp_s), ("union", exp_u)]:
                if srow[f"{t}_{suf}"] != exp:
                    mismatches.append((g, f"{t}_{suf}", srow[f"{t}_{suf}"], exp))
            if t in colors:
                exp_pk = str(max(int(r[f"{t}_peak"]) for r in ps))
                if srow[f"{t}_peak"] != exp_pk:
                    mismatches.append((g, f"{t}_peak", srow[f"{t}_peak"], exp_pk))
        has_ev = ps[0]["coincident"] != ""
        for lv, colname in [(0, "only_record"), (1, "with_color")]:
            exp_j = json.dumps({k: v for (k, q), v in sorted(rec_counter[g].items()) if q == lv}) if has_ev else ""
            if srow[colname] != exp_j:
                mismatches.append((g, colname, srow[colname], exp_j))
    assert not mismatches, mismatches
    return {"groups": len(summ), "pairs": len(pairs), "events": len(events), "rgba": len(rgba), "mismatches": 0}

res["summary_recompute"] = {
    "pilot": verify_summary_from_tables(D / "analysis/n6final-pilot"),
    "formal": verify_summary_from_tables(D / "analysis/n6final-formal"),
}

# Check negative.csv count
neg_formal = read_csv(D / "analysis/n6final-formal/negative.csv")
assert len(neg_formal) == 91 and all(r["result"] == "checked" for r in neg_formal)
res["negative_controls_count"] = len(neg_formal)

# Check events diff vs norm6-formal
ev_old = read_csv(D / "analysis/norm6-formal/events.csv")
ev_new = read_csv(D / "analysis/n6final-formal/events.csv")
assert len(ev_old) == len(ev_new)
ev_diffs = []
for o, n in zip(ev_old, ev_new):
    if o != n:
        ev_diffs.append({
            "group": n["group"], "serial": n["serial"], "left": n["left"], "right": n["right"],
            "x": n["x"], "y": n["y"],
            "old_blocks": (o["blockL"], o["blockR"]), "new_blocks": (n["blockL"], n["blockR"]),
            "old_mask": o["mask"], "new_mask": n["mask"],
        })
res["events_diffs_vs_norm6"] = {
    "count": len(ev_diffs),
    "distinct_coords": sorted({(d["serial"], d["x"], d["y"]) for d in ev_diffs}),
    "by_group": dict(Counter(d["group"] for d in ev_diffs)),
}
assert len(ev_diffs) == 15

# 5. Independently verify localize.py + Frame 575 & 322 raw binaries + E2 detail.json
loc_frames = read_csv(D / "analysis/n6final-locate/frames.csv")
loc_points = read_csv(D / "analysis/n6final-locate/points.csv")
loc_comps = read_csv(D / "analysis/n6final-locate/components.csv")
loc_summ = json.loads((D / "analysis/n6final-locate/summary.json").read_text())
e2_detail = json.loads((D / "jobs/E2/r6/detail.json").read_text())
e2_points = json.loads((D / "jobs/E2/r6/points.json").read_text())

def load_bgra_rgb(p: Path):
    return np.frombuffer(p.read_bytes(), "u1").reshape(1081, 1536, 4)[:, :, [2, 1, 0, 3]].astype("i2")

def load_f32(p: Path):
    return np.frombuffer(p.read_bytes(), "<f4").reshape(1081, 1536)

# Frame 575 direct binary audit
f575_r0_main = load_bgra_rgb(D / "maclab/n61-F/main/575-0000.bgra")
f575_r1_main = load_bgra_rgb(D / "maclab/n61-F/main/575-0001.bgra")
f575_r0_post = load_bgra_rgb(D / "maclab/n61-F/575-0000.bgra")
f575_r1_post = load_bgra_rgb(D / "maclab/n61-F/575-0001.bgra")
f575_r0_z = load_f32(D / "maclab/n61-F/data/575-0000-mainZ.bin")
f575_r1_z = load_f32(D / "maclab/n61-F/data/575-0001-mainZ.bin")
assert np.array_equal(f575_r0_z.view("<u4"), f575_r1_z.view("<u4"))

d575_main = f575_r0_main - f575_r1_main
d575_main_peak = np.abs(d575_main).max(axis=2)
pts575_main = {(int(x), int(y)) for y, x in zip(*np.nonzero(d575_main_peak))}
assert len(pts575_main) == 333 and int(d575_main_peak.max()) == 132
assert not np.any(d575_main[:, :, 3])

# Cross check against E2 575 F rep0 stats
e2_575 = [p for p in e2_points if p["run"] == "n61-F" and p["serial"] == 575]
assert len(e2_575) == 333
for p in e2_575:
    x, y = p["x"], p["y"]
    assert (x, y) in pts575_main
    assert d575_main[y, x, :3].tolist() == p["dRGB"]
    assert f575_r1_main[y, x, :3].tolist() == p["rgb_base"]

# Cross check against localize points.csv for 575 main
loc_575_main = [r for r in loc_points if r["serial"] == "575" and r["layer"] == "main"]
assert len(loc_575_main) == 333
for r in loc_575_main:
    x, y = int(r["x"]), int(r["y"])
    assert [int(r["dR"]), int(r["dG"]), int(r["dB"]), int(r["dA"])] == d575_main[y, x].tolist()
    assert math.isclose(float(r["depth"]), float(f575_r0_z[y, x]), rel_tol=0, abs_tol=1e-12)

# Check E2 575 F rep0 size buckets & facade counts using n62-N 575 rep 0 a.bin (purely to verify E2's reported numbers!)
n62_575_k = np.frombuffer((D / "maclab/n62-N/data/575-0000-a.bin").read_bytes(), "<u4").reshape(1081, 1536, 4)[:, :, 0]
by_size_e2 = Counter()
fac_cnt = 0
fac_big = 0
mat_cnt = Counter()
quad_cnt = Counter()
for x, y in pts575_main:
    pk = int(d575_main_peak[y, x])
    if pk == 1: by_size_e2["1"] += 1
    elif pk <= 9: by_size_e2["2-9"] += 1
    elif pk <= 49: by_size_e2["10-49"] += 1
    else: by_size_e2["50+"] += 1
    k = int(n62_575_k[y, x])
    if k != 0:
        fac_cnt += 1
        mat_cnt[str((k >> 24) & 127)] += 1
        if pk >= 10: fac_big += 1
    # Check 2x2 quad in n62_575_k
    q2 = n62_575_k[(y // 2) * 2:(y // 2) * 2 + 2, (x // 2) * 2:(x // 2) * 2 + 2] & 0x7fffffff
    if np.all(q2 == 0):
        quad_cnt["no facade"] += 1
    elif q2.min() == q2.max():
        quad_cnt["inside"] += 1
    else:
        quad_cnt["mixed"] += 1

assert dict(by_size_e2) == e2_detail["575 F rep0"]["by_size"]
assert fac_cnt == e2_detail["575 F rep0"]["facade"] == 76
assert fac_big == e2_detail["575 F rep0"]["facade_big"] == 9
assert dict(mat_cnt) == e2_detail["575 F rep0"]["materials"]
assert dict(quad_cnt) == e2_detail["575 F rep0"]["quad_kinds"]

# Check Frame 575 i03 vs i04 overlap
i03_575_main = load_bgra_rgb(D / "maclab/i03/main/575-0000.bgra")
i04_575_main = load_bgra_rgb(D / "maclab/i04/main/575-0000.bgra")
i03_575_post = load_bgra_rgb(D / "maclab/i03/575-0000.bgra")
i04_575_post = load_bgra_rgb(D / "maclab/i04/575-0000.bgra")
pts_i034_main = {(int(x), int(y)) for y, x in zip(*np.nonzero(np.any(i03_575_main != i04_575_main, axis=2)))}
pts_i034_post = {(int(x), int(y)) for y, x in zip(*np.nonzero(np.any(i03_575_post != i04_575_post, axis=2)))}
pts575_post = {(int(x), int(y)) for y, x in zip(*np.nonzero(np.any(f575_r0_post != f575_r1_post, axis=2)))}
assert len(pts_i034_main) == 4 and len(pts_i034_post) == 12
assert len(pts575_post) == 1216 and int(np.abs(f575_r0_post - f575_r1_post).max()) == 113
assert len(pts575_main & pts_i034_main) == 0 and len(pts575_post & pts_i034_post) == 0

# Check Frame 322 reference issue in localize.py frames.csv!
f322_r0_main = load_bgra_rgb(D / "maclab/n61-F/main/322-0000.bgra")
f322_r1_main = load_bgra_rgb(D / "maclab/n61-F/main/322-0001.bgra")
f322_r0_post = load_bgra_rgb(D / "maclab/n61-F/322-0000.bgra")
f322_r1_post = load_bgra_rgb(D / "maclab/n61-F/322-0001.bgra")
obs1_322_r2_main = load_bgra_rgb(D / "maclab/obs1-F/main/322-0002.bgra")
obs1_322_r2_post = load_bgra_rgb(D / "maclab/obs1-F/322-0002.bgra")

d322_obs1_vs_r0_main = int(np.count_nonzero(np.any(obs1_322_r2_main != f322_r0_main, axis=2)))
d322_obs1_vs_r0_main_pk = int(np.abs(obs1_322_r2_main - f322_r0_main).max())
d322_obs1_vs_r1_main = int(np.count_nonzero(np.any(obs1_322_r2_main != f322_r1_main, axis=2)))
d322_obs1_vs_r1_main_pk = int(np.abs(obs1_322_r2_main - f322_r1_main).max())
d322_obs1_vs_r0_post = int(np.count_nonzero(np.any(obs1_322_r2_post != f322_r0_post, axis=2)))
d322_obs1_vs_r0_post_pk = int(np.abs(obs1_322_r2_post - f322_r0_post).max())
d322_obs1_vs_r1_post = int(np.count_nonzero(np.any(obs1_322_r2_post != f322_r1_post, axis=2)))
d322_obs1_vs_r1_post_pk = int(np.abs(obs1_322_r2_post - f322_r1_post).max())

res["localize_322_ref_finding"] = {
    "frames_csv_uses_rep1_as_ref_for_322": True,
    "n61F_322_rep1_is_outlier_in_summary_json": True,
    "obs1F_322_rep2_vs_majority_rep0": {
        "main_pts": d322_obs1_vs_r0_main, "main_peak": d322_obs1_vs_r0_main_pk,
        "post_pts": d322_obs1_vs_r0_post, "post_peak": d322_obs1_vs_r0_post_pk,
    },
    "obs1F_322_rep2_vs_outlier_rep1_in_frames_csv": {
        "main_pts": d322_obs1_vs_r1_main, "main_peak": d322_obs1_vs_r1_main_pk,
        "post_pts": d322_obs1_vs_r1_post, "post_peak": d322_obs1_vs_r1_post_pk,
    },
    "note": "In frames.csv for serial 322, 8 majority frames show main=1/peak=54/post=9/peak=20 and obs1-F rep2 shows main=3/peak=54/post=13/peak=20 because localize.py:33,39 hardcoded ref=('n61-F',sn,1) even though for 322 rep 1 is the outlier."
}

# 6. Spot-check raw binaries for 524 unstamped & 550/558 coincident points & 322 nonderived mat 60
def load_15words(run: str, serial: int, rep: int, x: int, y: int):
    ws = []
    for t, ch in [("a", 4), ("b", 4), ("c", 4), ("d", 2), ("e", 1)]:
        p = D / f"maclab/{run}/data/{serial}-{rep:04d}-{t}.bin"
        arr = np.memmap(p, mode="r", dtype="<u4", shape=(1081, 1536, ch))
        ws.extend(int(v) for v in arr[y, x])
    return ws

spot = {}
# 524 unstamped (569, 451) in n62-N rep 0 vs rep 1
w524_0 = load_15words("n62-N", 524, 0, 569, 451)
w524_1 = load_15words("n62-N", 524, 1, 569, 451)
m524_0 = load_bgra_rgb(D / "maclab/n62-N/main/524-0000.bgra")[451, 569].tolist()
m524_1 = load_bgra_rgb(D / "maclab/n62-N/main/524-0001.bgra")[451, 569].tolist()
assert w524_0 == [0]*15 and w524_1 == [0]*15
spot["524_n62N_569_451"] = {
    "all_zero_words": True,
    "rgb_rep0": m524_0, "rgb_rep1": m524_1,
    "delta_rep0_minus_rep1": [a - b for a, b in zip(m524_0, m524_1)],
}

# 550 coincident (436, 514) in n64-N rep 3 vs rep 0
w550_0 = load_15words("n64-N", 550, 0, 436, 514)
w550_3 = load_15words("n64-N", 550, 3, 436, 514)
m550_0 = load_bgra_rgb(D / "maclab/n64-N/main/550-0000.bgra")[514, 436].tolist()
m550_3 = load_bgra_rgb(D / "maclab/n64-N/main/550-0003.bgra")[514, 436].tolist()
diff_idx_550 = [i for i in range(15) if w550_0[i] != w550_3[i]]
spot["550_n64N_436_514"] = {
    "key_hex": f"{w550_0[0]:08x}", "key_equal": w550_0[0] == w550_3[0],
    "diff_word_indices": diff_idx_550,
    "delta_rep3_minus_rep0": [a - b for a, b in zip(m550_3, m550_0)],
}

# 558 coincident (321, 726) in n62-N rep 1 vs rep 0
w558_0 = load_15words("n62-N", 558, 0, 321, 726)
w558_1 = load_15words("n62-N", 558, 1, 321, 726)
m558_0 = load_bgra_rgb(D / "maclab/n62-N/main/558-0000.bgra")[726, 321].tolist()
m558_1 = load_bgra_rgb(D / "maclab/n62-N/main/558-0001.bgra")[726, 321].tolist()
diff_idx_558 = [i for i in range(15) if w558_0[i] != w558_1[i]]
spot["558_n62N_321_726"] = {
    "key_hex": f"{w558_0[0]:08x}", "key_equal": w558_0[0] == w558_1[0],
    "mat": (w558_0[0] >> 24) & 127,
    "diff_word_indices": diff_idx_558,
    "delta_rep1_minus_rep0": [a - b for a, b in zip(m558_1, m558_0)],
}

# 558 258-point check on F and C from rgba.csv
rgba_formal = read_csv(D / "analysis/n6final-formal/rgba.csv")
focus_samples = read_csv(D / "analysis/n6final-focus-formal/samples.csv")
rect258 = {(int(r["x"]), int(r["y"])) for r in focus_samples}
assert len(rect258) == 258
fc_558_in_258 = [r for r in rgba_formal if r["serial"] == "558" and r["channel"] == "main" and (int(r["x"]), int(r["y"])) in rect258]
assert len(fc_558_in_258) == 0
spot["558_rect258_all_arms_main_diffs"] = len(fc_558_in_258)
res["spot_checks"] = spot

# 7. Small CPU Counterexamples & Stress Tests on revised inspect_normals.py & focus.py
sys.path.insert(0, str(D / "tools/n6final"))
import inspect_normals as ins

ce = {}

# CE1: B1 closure - mixed zero-diff and diff pairs in both orders + blank/int mismatch rejection
z_row = {t: 0 for t in ins.zones}
d_row = {t: (3 if t == "mix_diffs" else 0) for t in ins.zones}
b_row = {t: "" for t in ins.zones}
assert ins.aggregate([z_row, d_row], "mix_diffs") == (1, 3)
assert ins.aggregate([d_row, z_row], "mix_diffs") == (1, 3)
assert ins.aggregate([b_row, b_row], "mix_diffs") == ("", "")
try:
    ins.aggregate([b_row, z_row], "mix_diffs")
    raise RuntimeError("mixed blank/int should have failed")
except AssertionError:
    ce["CE1_B1_aggregate_symmetry_and_mixed_rejection"] = "PASS"

# CE2: B2 closure - unstamped vs stamped-equal vs one-side-stamped
for rel in ("NN", "CC", "NC", "CN"):
    assert ins.label_code(0, rel, 0, 0) == "no-stamp-both"
    expected_eq = "all-recorded-equal" if rel == "NN" else "receiver-equal-only"
    assert ins.label_code(0, rel, 0x20080001, 0x20080001) == expected_eq
ce["CE2_B2_label_code_separation"] = "PASS"

# CE3: GL1 closure - zone_ids symmetry on all 16 combinations of (0,1,2,3)x(0,1,2,3)
grid_a = np.repeat(np.arange(4, dtype="u1"), 4)
grid_b = np.tile(np.arange(4, dtype="u1"), 4)
z_ab = ins.zone_ids(grid_a, grid_b)
z_ba = ins.zone_ids(grid_b, grid_a)
assert np.array_equal(z_ab, z_ba)
# Check exact mapping
expected_map = {
    (0,0):0, (1,1):1, (2,2):2, (3,3):255,
    (0,1):3, (1,0):3, (0,2):3, (2,0):3, (1,2):3, (2,1):3,
    (0,3):4, (3,0):4, (1,3):4, (3,1):4, (2,3):4, (3,2):4,
}
for a0, b0, got in zip(grid_a.tolist(), grid_b.tolist(), z_ab.tolist()):
    assert got == expected_map[(a0, b0)], (a0, b0, got)
ce["CE3_GL1_zone_ids_all16_symmetric"] = "PASS"

# CE4: check_chunk edge case - degenerate cross with bogus non-unit non-zero normal (0.5, 0, 0)
x_deg = np.zeros((1, 15), "<u4")
x_deg[0, 0] = 0xa0080001  # derived=1, page=1, mat=32
x_deg[0, 1:] = np.array([0, 0, 10, 0, 0, 0, 0, 0, 0, 0.5, 0, 0, 0.01, 32], dtype="<f4").view("<u4")
deg_accepted_by_check_chunk = False
try:
    ins.check_chunk(x_deg, "N")
    deg_accepted_by_check_chunk = True
except AssertionError:
    deg_accepted_by_check_chunk = False
_, dn_deg, *_ = ins.reconstruction(x_deg)
ce["CE4_check_chunk_degenerate_half_normal"] = {
    "accepted_by_check_chunk": deg_accepted_by_check_chunk,
    "caught_by_reconstruction_dn": float(dn_deg[0]),
    "note": "Minor future-only looseness: when derived=1 and cross(dy,dx)==0, check_chunk allows non-zero sub-unit normal (0.5,0,0), though reconstruction() immediately flags dn=0.5 > 1e-5;本批 cross_norm_floor=0 未触发."
}

# CE5: check_chunk rejects derived=0 with non-unit normal or bad fp, and derived=1 with non-degenerate zero normal
rejected = {}
for label, bit, vals in [
    ("d0_bad_fp", 0, [0,0,10, 1,0,0, 0,1,0, 0,0,-1, 5.0, 32]),
    ("d0_bad_n_len", 0, [0,0,10, 1,0,0, 0,1,0, 0,0,-0.5, 2**0.5, 32]),
    ("d1_nondeg_zero_n", 1, [0,0,10, 1,0,0, 0,1,0, 0,0,0, 2**0.5, 32]),
]:
    xx = np.zeros((1, 15), "<u4")
    xx[0, 0] = (0xa0080001 if bit else 0x20080001)
    xx[0, 1:] = np.array(vals, dtype="<f4").view("<u4")
    try:
        ins.check_chunk(xx, "N")
        rejected[label] = False
    except AssertionError:
        rejected[label] = True
assert all(rejected.values())
ce["CE5_GL3_check_chunk_rejections"] = rejected

# CE6: focus.py changed_bucket & combined unit test (without executing top-level main of focus.py)
focus_src = (D / "tools/n6final/focus.py").read_text()
f_lines = focus_src.splitlines()
i0 = next(i for i, l in enumerate(f_lines) if l.startswith("def tri("))
i1 = next(i for i, l in enumerate(f_lines) if l.startswith("def check():"))
ns = {"np": np}
exec("\n".join(f_lines[i0:i1]), ns)
cb = ns["changed_bucket"]
cmb = ns["combined"]
assert cmb({(1,1)}, [{(1,1),(2,2)}, {(3,3)}]) == {(1,1),(2,2),(3,3)}
assert cb(True, False, "inside", "not_in_rect") == cb(False, True, "not_in_rect", "inside") == "changed_one_side"
assert cb(False, False, "not_in_rect", "not_in_rect") == "changed_neither"
assert cb(True, True, "diagonal", "other_edge") == cb(True, True, "other_edge", "diagonal") == "changed_class_shifted"
assert cb(True, True, "diagonal", "diagonal") == "changed_diagonal"
ce["CE6_GL2_focus_buckets_and_combined"] = "PASS"

# Also independently verify localize.py 575/322 8-neighbor components & bands & extent vs summary.json
def bfs8(pts):
    rem = set(pts)
    comps = []
    while rem:
        q = [rem.pop()]
        g = set(q)
        while q:
            x, y = q.pop()
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    nb = (x + dx, y + dy)
                    if nb in rem:
                        rem.remove(nb)
                        q.append(nb)
                        g.add(nb)
        comps.append(g)
    return sorted(comps, key=lambda g: (-len(g), min(g)))

def check_loc_entry(entry, a_img, b_img):
    diff = a_img - b_img
    pk = np.abs(diff).max(axis=2)
    pts = {(int(x), int(y)) for y, x in zip(*np.nonzero(pk))}
    comps = bfs8(pts)
    ext = [min(x for x, y in pts), min(y for x, y in pts), max(x for x, y in pts), max(y for x, y in pts)]
    bands = Counter()
    for x, y in pts:
        v = int(pk[y, x])
        lbl = "1" if v == 1 else "2-4" if v <= 4 else "5-15" if v <= 15 else "16-63" if v <= 63 else "64+"
        bands[lbl] += 1
    assert len(pts) == entry["points"]
    assert int(pk.max()) == entry["peak"]
    assert len(comps) == entry["components"]
    assert sum(len(g) == 1 for g in comps) == entry["single"]
    assert len(comps[0]) == entry["largest"]
    assert ext == entry["extent"]
    assert dict(bands) == entry["bands"]

check_loc_entry(loc_summ[0], f575_r0_main, f575_r1_main)
check_loc_entry(loc_summ[1], f575_r0_post, f575_r1_post)
check_loc_entry(loc_summ[2], f322_r1_main, f322_r0_main)
check_loc_entry(loc_summ[3], f322_r1_post, f322_r0_post)
res["localize_summary_json_recompute"] = "EXACT_MATCH_ALL_4"

# Also check focus-formal frames.csv & repetitions.csv
ff_frames = read_csv(D / "analysis/n6final-focus-formal/frames.csv")
ff_reps = read_csv(D / "analysis/n6final-focus-formal/repetitions.csv")
assert len(ff_frames) == 8
for r in ff_frames:
    assert (int(r["total"]), int(r["stable_key_against_W"]), int(r["derived"]),
            int(r["inside"]), int(r["diagonal"]), int(r["diagonal_plus_other"]),
            int(r["other_edge"]), int(r["incomplete"]), int(r["not_in_rect"])) == (258, 258, 258, 184, 48, 2, 24, 0, 0)
assert len(ff_reps) == 16
assert sum(int(r["includes_fourth"]) for r in ff_reps) == 7  # 3 in n62-N, 3 in n64-N, 1 in n62-N__n64-N
assert all(int(r["points"]) == 258 and int(r["main"]) == 0 and int(r["fields"]) == 0 and int(r["coincident"]) == 0 and int(r["membership_shift"]) == 0 and int(r["class_shift"]) == 0 for r in ff_reps)
res["focus_formal_verified"] = {"frames": 8, "repetitions": 16, "includes_fourth_pairs": 7}

# Check report.md text claims about normal_delta_max, fp_rel_max, nonderived counts, etc.
# Also check E2 detail.json 575 F rep0 distance/brightness
big_bright = 0
big_dark = 0
for x, y in pts575_main:
    if int(d575_main_peak[y, x]) >= 10:
        s_delta = int(d575_main[y, x, 0]) + int(d575_main[y, x, 1]) + int(d575_main[y, x, 2])
        if s_delta > 0: big_bright += 1
        elif s_delta < 0: big_dark += 1
res["e2_575_big_brightness_check"] = {"bright": big_bright, "dark": big_dark, "e2_reported": (e2_detail["575 F rep0"]["big_brighter"], e2_detail["575 F rep0"]["big_darker"])}

# CE7: Check why norm6-neon/report.md had e064bbdf8d44f08d for normal6-reader-lock.sha256
# Let's check hashes of all files in maclab/ and tools/norm6/
e064_matches = []
for p in sorted((D / "maclab").glob("*reader*")) + sorted((D / "tools/norm6").glob("*")):
    if p.is_file():
        h = sha256_file(p)
        if h.startswith("e064bbdf") or h.startswith("fa801f34"):
            e064_matches.append((str(p.relative_to(D)), h))
res["reader_lock_hash_check"] = {
    "actual_normal6_reader_lock_sha256": sha256_file(D / "maclab/normal6-reader-lock.sha256"),
    "matches": e064_matches,
}

res["counterexamples"] = ce

OUT.write_text(json.dumps(res, indent=2, ensure_ascii=False) + "\n")
print("ALL CHECKS COMPLETE ->", OUT)
print(json.dumps({
    "locks_ok": all(not v["bad"] for v in res["locks"].values()),
    "reconcile_live_matches_log": res["reconcile_live_matches_log"],
    "summary_recompute": res["summary_recompute"],
    "scans_n62N": {k: res["scans_formal_agg"]["n62-N"][k] for k in ["facade", "derived", "nonderived", "nonderived_flip_model", "normal_delta_max", "footprint_relative_max"]},
    "scans_n64N": {k: res["scans_formal_agg"]["n64-N"][k] for k in ["facade", "derived", "nonderived", "nonderived_flip_model", "normal_delta_max", "footprint_relative_max"]},
    "localize_322_ref_finding": res["localize_322_ref_finding"],
    "counterexamples": res["counterexamples"],
    "reader_lock_hash_check": res["reader_lock_hash_check"],
}, indent=2, ensure_ascii=False))
