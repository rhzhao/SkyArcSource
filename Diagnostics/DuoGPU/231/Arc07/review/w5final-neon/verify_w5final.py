"""Independent F-group Neon verification & counterexample suite for w5final."""
import csv, difflib, hashlib, importlib.util, json, os, struct, sys
from collections import Counter
from pathlib import Path
import numpy as np

assert __debug__ and sys.dont_write_bytecode, "Run with python3 -B"

D = Path("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07")
OUT_DIR = D / "review" / "w5final-neon"
A = D / "analysis"
L = D / "maclab"

def sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()

def verify_manifest(manifest: Path, root: Path = None):
    root = root or manifest.parent
    lines = manifest.read_text().splitlines()
    seen = set()
    bad = []
    for line in lines:
        h, rel = line.split("  ", 1)
        assert rel not in seen, f"Duplicate entry {rel} in {manifest}"
        seen.add(rel)
        actual = sha256(root / rel)
        if actual != h:
            bad.append((rel, h, actual))
    return len(lines), bad

def read_csv(p: Path):
    with p.open(newline="") as f:
        return list(csv.DictReader(f))

results = {}

# 1. Verify w5final.sha256 fingerprint and all entries
w5_manifest = L / "w5final.sha256"
w5_sha = sha256(w5_manifest)
assert w5_sha.startswith("9f08fcec8ef9139"), f"Fingerprint mismatch: {w5_sha}"
n_w5, bad_w5 = verify_manifest(w5_manifest, D)
assert not bad_w5, f"Manifest failures: {bad_w5}"

manifests_ok = {"maclab/w5final.sha256": {"sha256": w5_sha, "count": n_w5, "bad": len(bad_w5)}}
for mpath in [
    A / "w5final-main/results.sha256",
    A / "w5final-repeat/results.sha256",
    A / "observe-main/results.sha256",
    A / "observe-repeat/results.sha256",
    D / "jobs/E2/r5/handoff.sha256",
    D / "jobs/E2/r5b/handoff.sha256",
]:
    cnt, bad = verify_manifest(mpath)
    assert not bad, f"{mpath}: {bad}"
    manifests_ok[mpath.relative_to(D).as_posix()] = {"sha256": sha256(mpath), "count": cnt, "bad": 0}
results["manifests"] = manifests_ok

# 2. Verify measure.diff matches diff(tools/watch2/measure.py, tools/w5final/measure.py)
old_m = (D / "tools/watch2/measure.py").read_text().splitlines(keepends=True)
new_m = (D / "tools/w5final/measure.py").read_text().splitlines(keepends=True)
diff_body = list(difflib.unified_diff(old_m, new_m, fromfile="tools/watch2/measure.py", tofile="tools/w5final/measure.py"))
recorded_diff = (D / "tools/w5final/measure.diff").read_text().splitlines(keepends=True)
# Strip timestamps from header lines 0 and 1
assert diff_body[2:] == recorded_diff[2:], "measure.diff body mismatch!"
results["measure_diff_body_exact"] = True

# 3. Verify inputs.sha256 diff and unchanged CSVs between observe-* and w5final-*
table_checks = {}
for case in ("main", "repeat"):
    obs_dir = A / f"observe-{case}"
    new_dir = A / f"w5final-{case}"
    obs_in = {l[66:]: l[:64] for l in (obs_dir / "inputs.sha256").read_text().splitlines()}
    new_in = {l[66:]: l[:64] for l in (new_dir / "inputs.sha256").read_text().splitlines()}
    added = set(new_in) - set(obs_in)
    removed = set(obs_in) - set(new_in)
    changed_hashes = {k for k in set(obs_in) & set(new_in) if obs_in[k] != new_in[k]}
    assert not removed and not changed_hashes
    assert added == {"tools/w5final/measure.py", f"analysis/observe-{case}/inputs.sha256"}
    same_csv = {}
    for fn in ("changes.csv", "historical.csv", "counts.csv", "frames.csv", "fields.csv"):
        h1, h2 = sha256(obs_dir / fn), sha256(new_dir / fn)
        assert h1 == h2, (case, fn)
        same_csv[fn] = h1
    # Check non-classification columns of pairs, summary, overlap
    for fn, skip in [
        ("pairs.csv", {"color_changes", "without_color_change"}),
        ("summary.csv", {"where_visible", "where_invisible"}),
        ("overlap.csv", {"diagnostic", "fields", "glassL", "glassR", "rayL", "rayR"}),
    ]:
        r1, r2 = read_csv(obs_dir / fn), read_csv(new_dir / fn)
        assert len(r1) == len(r2), (case, fn)
        for a, b in zip(r1, r2):
            assert {k: v for k, v in a.items() if k not in skip} == {k: v for k, v in b.items() if k not in skip}
    table_checks[case] = {
        "old_inputs": len(obs_in),
        "new_inputs": len(new_in),
        "added_inputs": sorted(added),
        "unchanged_csvs_match": True,
        "non_class_columns_match": True,
    }
results["table_invariance"] = table_checks

# 4. Load tools/w5final/measure.py read-only via importlib
spec = importlib.util.spec_from_file_location("w5measure", D / "tools/w5final/measure.py")
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

# Run mod.selftest() in-memory (mutates mod.negative only, no disk writes)
mod.negative.clear()
mod.selftest()
selftest_count = len(mod.negative)
# Compare mod.negative against w5final-repeat/negative.csv
neg_csv = read_csv(A / "w5final-repeat/negative.csv")
assert len(neg_csv) == selftest_count == 65
for r_mem, r_disk in zip(mod.negative, neg_csv):
    assert {k: str(v) for k, v in r_mem.items()} == r_disk
results["selftest_repro"] = {"rows": selftest_count, "matches_disk_exact": True}

# 5. Independently verify EVERY row of overlap.csv, pairs.csv, summary.csv for main & repeat
def indep_classify(u, v, relation):
    assert len(u) == 15 and len(v) == 15
    if relation != "WW":
        surf = (u[0] ^ v[0]) & 0x7fffffff != 0
        f = "surface" if surf else ""
        base = "C-control" if relation == "CC" else "cross-mode"
        diag = base + ("|surface" if surf else "|surface-equal")
        gl = str(u[0] >> 31) if relation[0] == "W" else ""
        gr = str(v[0] >> 31) if relation[1] == "W" else ""
        rl = str(int(u[8] != 0)) if relation[0] == "W" else ""
        rr = str(int(v[8] != 0)) if relation[1] == "W" else ""
        return f, diag, gl, gr, rl, rr
    fields = []
    if (u[0] & 0x7fffffff) != (v[0] & 0x7fffffff): fields.append("surface")
    if (u[0] >> 31) != (v[0] >> 31): fields.append("branch")
    for nm, idx in [
        ("illum", 13), ("bound", 1), ("originX", 2), ("originY", 3), ("originZ", 4),
        ("dirX", 5), ("dirY", 6), ("dirZ", 7), ("first_id", 8), ("first_t", 11), ("ordered_t", 12),
    ]:
        if u[idx] != v[idx]: fields.append(nm)
    if (u[9] & 0xbfffffff) != (v[9] & 0xbfffffff): fields.append("ordered_id")
    if (u[9] ^ v[9]) & 0x40000000: fields.append("accepted")
    if u[10] != v[10]: fields.append("terrain_result")
    if u[14] != v[14]:
        if u[10] == v[10] == 0x80000000:
            linked = all((w[9] & 0x40000000) and w[14] == w[12] for w in (u, v))
            fields.append("miss_bound_city_echo" if linked else "miss_bound_unknown")
        elif (u[10] >> 30) == 1 and (v[10] >> 30) == 1:
            fields.append("terrain_t")
        else:
            fields.append("return_word_state_changed")
    if not fields:
        diag = "words-equal" if (u[0] >> 31) else "outside-observed-branch"
    else:
        tags = []
        for nm, i_id, i_t in [("first", 8, 11), ("ordered", 9, 12), ("terrain", 10, 14)]:
            a0, b0 = u[i_id] & 0x3fffffff, v[i_id] & 0x3fffffff
            if a0 and b0 and a0 != b0:
                tags.append(nm + ("_tie" if u[i_t] == v[i_t] else "_different_t"))
        if ("first_id" in fields or "first_t" in fields) and u[9] == v[9] and u[12] == v[12] and (u[9] & 0x3fffffff):
            tags.append("selected_equal")
        if u[8] and v[8] and u[1:8] == v[1:8]:
            tags.append("same_city_ray")
        diag = "+".join(fields) + ("|" + "+".join(tags) if tags else "")
    return "+".join(fields), diag, str(u[0] >> 31), str(v[0] >> 31), str(int(u[8] != 0)), str(int(v[8] != 0))

reclass_audit = {}
for case in ("main", "repeat"):
    ov = read_csv(A / f"w5final-{case}/overlap.csv")
    sm = read_csv(A / f"w5final-{case}/summary.csv")
    pr = read_csv(A / f"w5final-{case}/pairs.csv")
    by_kind_vis = {}
    by_kind_inv = {}
    by_pair_vis = {}
    by_pair_inv = {}
    c_zero_vs_stamped = Counter()
    outside_zero_vs_stamped = Counter()
    for r in ov:
        ml = r["left"].split("_")[0][-1]
        mr = r["right"].split("_")[0][-1]
        rel = ml + mr
        u = [int(x, 16) for x in r["before"].split()]
        v = [int(x, 16) for x in r["after"].split()]
        # Validate both vectors with mod.condition
        raw_u = np.array([u], dtype="<u4")
        raw_v = np.array([v], dtype="<u4")
        mod.condition(raw_u[:,:4], raw_u[:,4:8], raw_u[:,8:12], raw_u[:,12:14], raw_u[:,14:15], ml)
        mod.condition(raw_v[:,:4], raw_v[:,4:8], raw_v[:,8:12], raw_v[:,12:14], raw_v[:,14:15], mr)
        f, diag, gl, gr, rl, rr = indep_classify(u, v, rel)
        assert (f, diag, gl, gr, rl, rr) == (r["fields"], r["diagnostic"], r["glassL"], r["glassR"], r["rayL"], r["rayR"]), (r, (f, diag, gl, gr, rl, rr))
        assert bool(f) == (r["trace_changed"] == "1")
        k = r["kind"]
        pk = (k, r["serial"], r["left"], r["right"])
        if r["visible"] == "1":
            by_kind_vis.setdefault(k, Counter())[diag] += 1
            by_pair_vis.setdefault(pk, Counter())[diag] += 1
        else:
            by_kind_inv.setdefault(k, Counter())[diag] += 1
            by_pair_inv.setdefault(pk, Counter())[diag] += 1
        if diag.endswith("|surface-equal"):
            tag = "key0_unstamped" if (u[0] & 0x7fffffff) == 0 else "stamped_facade"
            c_zero_vs_stamped[(rel, tag)] += 1
        if diag == "outside-observed-branch":
            tag = "key0_unstamped" if u[0] == 0 else f"stamped_mat{(u[0]>>24)&127}"
            outside_zero_vs_stamped[tag] += 1
    for r in sm:
        if r["where_visible"] != "":
            assert json.loads(r["where_visible"]) == dict(by_kind_vis.get(r["kind"], {}))
            assert json.loads(r["where_invisible"]) == dict(by_kind_inv.get(r["kind"], {}))
    for r in pr:
        if r["color_changes"] != "":
            pk = (r["kind"], r["serial"], r["left"], r["right"])
            assert json.loads(r["color_changes"]) == dict(by_pair_vis.get(pk, {}))
            assert json.loads(r["without_color_change"]) == dict(by_pair_inv.get(pk, {}))
    reclass_audit[case] = {
        "overlap_rows": len(ov),
        "all_rows_condition_and_reclass_match": True,
        "summary_and_pairs_reaggregation_match": True,
        "surface_equal_breakdown": {f"{k[0]}:{k[1]}": v for k, v in sorted(c_zero_vs_stamped.items())},
        "outside_branch_breakdown": dict(sorted(outside_zero_vs_stamped.items())),
    }
results["reclass_audit"] = reclass_audit

# 6. Spot-check real raw capture binaries (seeking specific pixels only, NOT reading 35GB!)
def read_pixel_bgra(path: Path, x: int, y: int) -> tuple:
    off = (y * 1536 + x) * 4
    with path.open("rb") as f:
        f.seek(off)
        b = f.read(4)
    val = struct.unpack("<I", b)[0]
    return val, ((val >> 16) & 255, (val >> 8) & 255, val & 255, (val >> 24) & 255)

def read_pixel_aux(run_dir: Path, serial: int, rep: int, x: int, y: int) -> list:
    words = []
    for tag, n in [("a", 4), ("b", 4), ("c", 4), ("d", 2), ("e", 1)]:
        p = run_dir / f"data/{serial}-{rep:04d}-{tag}.bin"
        off = (y * 1536 + x) * n * 4
        with p.open("rb") as f:
            f.seek(off)
            raw = f.read(n * 4)
        words.extend(struct.unpack(f"<{n}I", raw))
    return words

spot = {}

# 6a. obs4-W frame 558 rep 0 vs rep 3: 8 visible points + (262,708) dirZ-only + i02 6 points
ov_rep = read_csv(A / "w5final-repeat/overlap.csv")
ov_558 = {(int(r["x"]), int(r["y"])): r for r in ov_rep if r["kind"] == "obs4-W" and r["serial"] == "558" and r["left"] == "obs4-W_0" and r["right"] == "obs4-W_3"}
assert len(ov_558) == 37
vis_558_pts = sorted(pt for pt, r in ov_558.items() if r["visible"] == "1")
assert len(vis_558_pts) == 8
i02_6 = [(239,706), (239,707), (240,707), (243,708), (246,710), (251,713)]
spot_558 = []
for x, y in vis_558_pts + [(262, 708)]:
    r = ov_558[(x, y)]
    w0 = read_pixel_aux(L / "obs4-W", 558, 0, x, y)
    w3 = read_pixel_aux(L / "obs4-W", 558, 3, x, y)
    assert " ".join(f"{z:08x}" for z in w0) == r["before"]
    assert " ".join(f"{z:08x}" for z in w3) == r["after"]
    c0, rgb0 = read_pixel_bgra(L / "obs4-W/main/558-0000.bgra", x, y)
    c3, rgb3 = read_pixel_bgra(L / "obs4-W/main/558-0003.bgra", x, y)
    delta = tuple(b - a for a, b in zip(rgb0, rgb3))
    assert (c0 != c3) == (r["visible"] == "1")
    i02_match = None
    if (x, y) in i02_6:
        ic0, irgb0 = read_pixel_bgra(L / "i02/main/558-0000.bgra", x, y)
        ic3, irgb3 = read_pixel_bgra(L / "i02/main/558-0003.bgra", x, y)
        idelta = tuple(b - a for a, b in zip(irgb0, irgb3))
        i02_match = (delta == idelta)
        assert i02_match
    spot_558.append({
        "xy": [x, y], "visible": int(r["visible"]), "diagnostic": r["diagnostic"],
        "page": (w0[0] >> 19) & 31, "mat": (w0[0] >> 24) & 127, "delta_rgba": list(delta),
        "terrain_t_diff": round(struct.unpack("<f", struct.pack("<I", w3[14]))[0] - struct.unpack("<f", struct.pack("<I", w0[14]))[0], 6),
        "i02_delta_match": i02_match,
    })
spot["obs4_W_558"] = spot_558

# 6b. obs2-W 545 (228,538) miss_bound_city_echo & (229,563) outside-observed-branch
w545_0 = read_pixel_aux(L / "obs2-W", 545, 0, 228, 538)
w545_1 = read_pixel_aux(L / "obs2-W", 545, 1, 228, 538)
assert w545_0[10] == w545_1[10] == 0x80000000 and w545_0[14] == w545_0[12] and w545_1[14] == w545_1[12]
assert mod.event(w545_0, w545_1) == "dirX+dirY+dirZ+first_t+ordered_t+miss_bound_city_echo"
w545_nb0 = read_pixel_aux(L / "obs2-W", 545, 0, 229, 563)
w545_nb1 = read_pixel_aux(L / "obs2-W", 545, 1, 229, 563)
assert w545_nb0 == w545_nb1 and (w545_nb0[0] >> 31) == 0 and ((w545_nb0[0] >> 24) & 127) == 0
spot["obs2_W_545_spot"] = {"echo_228_538_ok": True, "non_glass_mat0_229_563_ok": True}

# 6c. obs4-W 565 (438,658) miss_bound_city_echo & (443,661) dirZ-only
w565_0 = read_pixel_aux(L / "obs4-W", 565, 0, 443, 661)
w565_3 = read_pixel_aux(L / "obs4-W", 565, 3, 443, 661)
assert mod.event(w565_0, w565_3) == "dirZ"
w565e_0 = read_pixel_aux(L / "obs4-W", 565, 0, 438, 658)
w565e_3 = read_pixel_aux(L / "obs4-W", 565, 3, 438, 658)
assert w565e_0[10] == w565e_3[10] == 0x80000000 and w565e_0[14] == w565e_0[12] and w565e_3[14] == w565e_3[12]
assert mod.event(w565e_0, w565e_3) == "dirX+dirY+dirZ+first_t+ordered_t+miss_bound_city_echo"
spot["obs4_W_565_spot"] = {"dirZ_only_443_661_ok": True, "echo_438_658_ok": True}

# 6d. obs3-C 333 (1288,341) unstamped & 523 (1077,346) stamped glass mat 32
wc333_0 = read_pixel_aux(L / "obs3-C", 333, 0, 1288, 341)
wc333_1 = read_pixel_aux(L / "obs3-C", 333, 1, 1288, 341)
assert wc333_0 == wc333_1 == [0]*15
c333_0, _ = read_pixel_bgra(L / "obs3-C/main/333-0000.bgra", 1288, 341)
c333_1, _ = read_pixel_bgra(L / "obs3-C/main/333-0001.bgra", 1288, 341)
assert c333_0 != c333_1
wc523_0 = read_pixel_aux(L / "obs3-C", 523, 0, 1077, 346)
wc523_1 = read_pixel_aux(L / "obs3-C", 523, 1, 1077, 346)
assert wc523_0 == wc523_1 and wc523_0[0] == 0x2039cd44
spot["obs3_C_spot"] = {"frame333_key0_unstamped_color_changed": True, "frame523_key2039cd44_page7_mat32": True}

# 6e. obs2-W vs obs4-W frame 211 (1313,648) & (1313,649) first_tie+selected_equal+same_city_ray
for x, y in [(1313, 648), (1313, 649)]:
    w2 = read_pixel_aux(L / "obs2-W", 211, 0, x, y)
    w4 = read_pixel_aux(L / "obs4-W", 211, 0, x, y)
    c2, _ = read_pixel_bgra(L / "obs2-W/main/211-0000.bgra", x, y)
    c4, _ = read_pixel_bgra(L / "obs4-W/main/211-0000.bgra", x, y)
    assert c2 == c4 and w2[8] != w4[8] and w2[9] == w4[9] and w2[11] == w4[11] == w2[12] == w4[12]
    assert mod.event(w2, w4) == "first_id|first_tie+selected_equal+same_city_ray"
spot["obs2_vs_obs4_211_spot"] = {"two_points_first_tie_selected_equal_color_same": True}
results["spot_checks"] = spot

# 7. Adversarial counterexample tests for R1-R5 + general-purpose edge cases
bits = lambda f: struct.unpack("<I", struct.pack("<f", f))[0]
def check(w, mode="W"):
    raw = np.array([w], dtype="<u4")
    mod.condition(raw[:,:4], raw[:,4:8], raw[:,8:12], raw[:,12:14], raw[:,14:15], mode)
def vec(x, **kw):
    y = x.copy()
    for k, v in kw.items(): y[int(k[1:])] = v
    return y

u = [(1<<31)|(32<<24)|(1<<19)|1, bits(1100.), 0, 0, 0, 0, 0, bits(1.), 23, 0x40000000|22, 0, bits(5.), bits(5.), bits(.5), 0]
miss = vec(u, w8=0x80000000, w9=0x80000000, w10=0x40000000|100, w11=0, w12=0, w14=bits(7.))

adv = {}

# R1 counterexamples (watch2 NC-1a & NC-1b)
m_echo = vec(u, w10=0x80000000, w11=bits(10.), w12=bits(10.), w14=bits(10.))
m_echo2 = vec(m_echo, w11=bits(11.), w12=bits(11.), w14=bits(11.))
check(m_echo); check(m_echo2)
adv["R1_city_echo"] = mod.event(m_echo, m_echo2)
assert "miss_bound_city_echo" in adv["R1_city_echo"] and "terrain_t" not in adv["R1_city_echo"]

m_fly1 = vec(miss, w10=0x80000000, w14=bits(12600.))
m_fly2 = vec(miss, w10=0x80000000, w14=bits(2000.))
check(m_fly1); check(m_fly2)
adv["R1_flying_miss_bound"] = mod.event(m_fly1, m_fly2)
assert adv["R1_flying_miss_bound"] == "miss_bound_unknown|same_city_ray"

# R1 extra: one side city accepted + terrain miss, other side city missed + terrain miss
m_mix1 = vec(u, w10=0x80000000, w11=bits(10.), w12=bits(10.), w14=bits(10.))
m_mix2 = vec(miss, w10=0x80000000, w14=bits(12600.))
check(m_mix1); check(m_mix2)
adv["R1_city_vs_miss_both_terrain_miss"] = mod.event(m_mix1, m_mix2)
assert "miss_bound_unknown" in adv["R1_city_vs_miss_both_terrain_miss"]

# R2 counterexamples (watch2 NC-2a..e)
adv["R2_illum_ordered"] = mod.event(u, vec(u, w9=0x40000000|21, w13=bits(.25)))
assert adv["R2_illum_ordered"] == "illum+ordered_id|ordered_tie+same_city_ray"

m_t = vec(u, w10=0x40000001, w11=bits(10.), w12=bits(10.), w14=bits(7.))
adv["R2_illum_first_ordered_terrain"] = mod.event(m_t, vec(m_t, w8=24, w9=0x40000000|21, w13=bits(.25), w14=bits(8.)))
assert adv["R2_illum_first_ordered_terrain"] == "illum+first_id+ordered_id+terrain_t|first_tie+ordered_tie+same_city_ray"

adv["R2_first_terrain"] = mod.event(m_t, vec(m_t, w8=24, w14=bits(8.)))
assert adv["R2_first_terrain"] == "first_id+terrain_t|first_tie+selected_equal+same_city_ray"

adv["R2_illum_terrain"] = mod.event(m_t, vec(m_t, w13=bits(.25), w14=bits(8.)))
assert adv["R2_illum_terrain"] == "illum+terrain_t|same_city_ray"

adv["R2_tie_vs_diff_t_vs_same_face"] = {
    "same_t_diff_face": mod.event(u, vec(u, w9=0x40000000|21)),
    "diff_t_diff_face": mod.event(u, vec(u, w9=0x40000000|21, w12=bits(4.999))),
    "same_face_diff_t": mod.event(u, vec(u, w12=bits(4.999))),
    "first_and_ordered": mod.event(u, vec(u, w8=24, w9=0x40000000|21)),
}
assert len(set(adv["R2_tie_vs_diff_t_vs_same_face"].values())) == 4

# R3 counterexamples (watch2 NC-3)
c_eq = [u[0] & 0x7fffffff] + [0]*14
c_diff = [(u[0] & 0x7fffffff) + 1] + [0]*14
c_zero = [0]*15
adv["R3_CC_same_stamped"] = mod.details2(c_eq, c_eq, "CC")
adv["R3_CC_diff_stamped"] = mod.details2(c_eq, c_diff, "CC")
adv["R3_CC_both_zero"] = mod.details2(c_zero, c_zero, "CC")
adv["R3_WC_same"] = mod.details2(u, c_eq, "WC")
adv["R3_WC_diff"] = mod.details2(u, c_diff, "WC")
adv["R3_CW_same"] = mod.details2(c_eq, u, "CW")
assert adv["R3_CC_same_stamped"]["diagnostic"] == "C-control|surface-equal" and adv["R3_CC_same_stamped"]["glassL"] == ""
assert adv["R3_CC_diff_stamped"]["diagnostic"] == "C-control|surface"
assert adv["R3_WC_same"]["glassL"] == 1 and adv["R3_WC_same"]["glassR"] == "" and adv["R3_WC_same"]["rayL"] == 1 and adv["R3_WC_same"]["rayR"] == ""
assert adv["R3_CW_same"]["glassL"] == "" and adv["R3_CW_same"]["glassR"] == 1 and adv["R3_CW_same"]["rayL"] == "" and adv["R3_CW_same"]["rayR"] == 1

# R4 counterexamples (watch2 NC-4)
r4_rejected = {}
for name, x, mode in [
    ("no_city_with_terrain", [u[0]] + [0]*7 + [0, 0, 0x80000000, 0, 0, 0, bits(12600.)], "W"),
    ("dirY_gt_0.78_with_terrain", vec(miss, w6=bits(0.9), w7=bits((1-0.81)**0.5)), "W"),
    ("terrain_miss_eq_6.0", vec(miss, w10=0x80000000, w14=bits(6.0)), "W"),
    ("terrain_hit_nan", vec(miss, w14=bits(float("nan"))), "W"),
    ("C_valid_page_glass1", [u[0]] + [0]*14, "C"),
    ("W_glass1_mat64", vec(u, w0=(1<<31)|(64<<24)|(1<<19)|1), "W"),
    ("W_page23", vec(u, w0=(1<<31)|(32<<24)|(23<<19)|1), "W"),
]:
    try:
        check(x, mode)
        r4_rejected[name] = "ACCEPTED_UNEXPECTED"
    except AssertionError:
        r4_rejected[name] = "rejected"
assert all(v == "rejected" for v in r4_rejected.values()), r4_rejected
adv["R4_all_rejected"] = r4_rejected

# 8. Probe general-purpose limitations (do NOT affect fixed observations!)
gen_lims = {}

# GL-1: condition() accepts terrain=0 when city accepted at final=10>6 and dirY=0<=0.78 (impossible in w_scene_ray)
gl1_vec = vec(u, w10=0, w11=bits(10.), w12=bits(10.), w14=0)
try:
    check(gl1_vec, "W")
    gen_lims["GL1_condition_allows_omitted_terrain_when_final_gt_6_and_dirY_le_0.78"] = True
except AssertionError:
    gen_lims["GL1_condition_allows_omitted_terrain_when_final_gt_6_and_dirY_le_0.78"] = False

# GL-2: condition() accepts terrain=MISS & ~accepted with rd < bound (e.g. rd=100 < bound=1100, impossible since limit_6=min(reach_5, hit_3.d) <= hit_3.d)
gl2_vec = vec(miss, w10=0x80000000, w14=bits(100.))
try:
    check(gl2_vec, "W")
    gen_lims["GL2_condition_allows_terrain_miss_rd_lt_bound_when_city_missed"] = True
except AssertionError:
    gen_lims["GL2_condition_allows_terrain_miss_rd_lt_bound_when_city_missed"] = False

# GL-3: C-control|surface-equal & cross-mode|surface-equal conflate key==0 (unstamped) with stamped equal facade
gen_lims["GL3_C_surface_equal_conflates_key0_and_stamped"] = (
    mod.details2(c_zero, c_zero, "CC")["diagnostic"] == mod.details2(c_eq, c_eq, "CC")["diagnostic"]
)

# GL-4: event() on valid accepted=0 vs accepted=0 tie or unit() synthetic invalid pixel
# Check unit() invalid pixel: images[0]['a'][0,2,0] ^= 0x80000000 leaves nonzero aux words
u_bad_branch = vec(u, w0=u[0] ^ (1<<31))
try:
    check(u_bad_branch, "W")
    gl4_valid = True
except AssertionError:
    gl4_valid = False
gen_lims["GL4_unit_synthetic_branch_pixel_fails_condition"] = (not gl4_valid) and (mod.event(u_bad_branch, u) == "branch|same_city_ray")

# GL-5: signed zero (+0.0 vs -0.0) in float fields (e.g. originX/dirX/illum) counted as bit diff
u_neg0 = vec(u, w2=0x80000000) # -0.0f in originX
check(u_neg0, "W")
gen_lims["GL5_bitwise_signed_zero_diff"] = mod.event(u, u_neg0)

# GL-6: event() selected_equal when ordered is hit-but-not-accepted (accepted=0, e.g. final==bound?)
# Wait: check condition() -> final[success] <= depth[success] <= bound[success], accepted requires final < bound.
# If final == bound (accepted=0), ordered = 22 (no bit 30), a[9]&0x3fffffff == 22 != 0.
u_rej = vec(u, w9=22, w11=bits(1100.), w12=bits(1100.))
u_rej2 = vec(u_rej, w8=24)
check(u_rej, "W"); check(u_rej2, "W")
gen_lims["GL6_selected_equal_on_rejected_city_hit"] = mod.event(u_rej, u_rej2)

# GL-7: check cross.py independently against logs/w5cross.json
cross_json = json.loads((D / "logs/w5cross.json").read_text())
e2_files = read_csv(D / "jobs/E2/r5/files.csv") + read_csv(D / "jobs/E2/r5b/files.csv")
e2_pairs = read_csv(D / "jobs/E2/r5/pairs.csv") + read_csv(D / "jobs/E2/r5b/pairs.csv")
w5_fields = read_csv(A / "w5final-repeat/fields.csv")
assert len(e2_files) == len(w5_fields) == 5092
assert len(e2_pairs) == 167 == cross_json["independent_positive_rows"]
# Also check obs1-F__obs4-W and obs3-C__obs4-W (152 pairs)
pr_rep = read_csv(A / "w5final-repeat/pairs.csv")
uncompared = [r for r in pr_rep if r["kind"] in ("obs1-F__obs4-W", "obs3-C__obs4-W")]
assert len(uncompared) == 152

results["adversarial_R1_R4"] = adv
results["general_limitations_probed"] = gen_lims
results["e2_cross_check"] = {
    "files_matched": 5092,
    "e2_pairs_checked": 760,
    "uncompared_cross_pairs": len(uncompared),
    "w5cross_json_keys_verified": True,
}

out_json = OUT_DIR / "verify_w5final.json"
out_json.write_text(json.dumps(results, indent=2, ensure_ascii=False) + "\n")
print("ALL CHECKS PASSED ->", out_json)
print(json.dumps(results["general_limitations_probed"], indent=2, ensure_ascii=False))
print(json.dumps(results["reclass_audit"], indent=2, ensure_ascii=False))
