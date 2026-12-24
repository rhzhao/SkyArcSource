"""Independent offline CPU verification and negative-control suite for Arc07 watch2."""
import csv
import difflib
import hashlib
import importlib.util
import json
import statistics
import struct
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

if not __debug__ or not sys.dont_write_bytecode:
    raise RuntimeError("Run with python3 -B (assertions enabled, no bytecode)")

D = Path("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07")
OUT = D / "review/watch2-neon/verify_watch2.json"

def sha256_file(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()

def f32_bits(v: float) -> int:
    return struct.unpack("<I", struct.pack("<f", v))[0]

def bits_f32(u: int) -> float:
    return struct.unpack("<f", struct.pack("<I", u))[0]

def load_measure():
    spec = importlib.util.spec_from_file_location("watch2_measure", D / "tools/watch2/measure.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod

def main():
    report = {}

    # 1. Verify fingerprints and lockfiles
    review_lock = D / "maclab/watch2-review.sha256"
    review_lock_sha = sha256_file(review_lock)
    assert review_lock_sha.startswith("6b8ad3f46e6271b"), review_lock_sha
    lock_checks = {"watch2-review.sha256": review_lock_sha}
    for line in review_lock.read_text().splitlines():
        h, rel = line.split("  ", 1)
        got = sha256_file(D / rel)
        assert got == h, (rel, h, got)
        lock_checks[rel] = got

    for lock_rel in [
        "maclab/watch2-lock.sha256",
        "maclab/observe-lock.sha256",
        "maclab/observe-repeat-lock.sha256",
    ]:
        for line in (D / lock_rel).read_text().splitlines():
            h, rel = line.split("  ", 1)
            assert sha256_file(D / rel) == h, (lock_rel, rel)
    for res_dir in ["analysis/observe-pilot", "analysis/observe-main", "analysis/observe-repeat"]:
        base = D / res_dir
        for line in (base / "results.sha256").read_text().splitlines():
            h, name = line.split("  ", 1)
            assert sha256_file(base / name) == h, (res_dir, name)
    report["locks_verified"] = lock_checks

    # 2. Verify patch.diff vs work/labinputs -> work/labw2
    A = D / "work/labinputs/graphics/src/apple"
    B = D / "work/labw2/graphics/src/apple"
    patch = []
    for f in ["witness.metal", "pipeline.rs", "scene.rs", "review.rs"]:
        old = (A / f).read_text() if (A / f).is_file() else ""
        new = (B / f).read_text()
        patch.extend(
            difflib.unified_diff(
                old.splitlines(True),
                new.splitlines(True),
                fromfile=("a/graphics/src/apple/" + f if old else "/dev/null"),
                tofile="b/graphics/src/apple/" + f,
            )
        )
    assert "".join(patch) == (D / "tools/watch2/patch.diff").read_text()
    assert (D / "tools/watch2/witness.metal").read_bytes() == (B / "witness.metal").read_bytes()
    assert (B / "witness.metal").read_bytes().startswith((B / "bench219/F/daylight.metal").read_bytes())
    report["source_consistency"] = True

    # 3. Load frozen measure.py read-only and run CPU negative controls
    m = load_measure()

    def check_word(word, mode="W"):
        raw = np.array([word], dtype="<u4")
        m.condition(raw[:, :4], raw[:, 4:8], raw[:, 8:12], raw[:, 12:14], raw[:, 14:15], mode)

    # Base valid W word: glass=1, mat=32, page=1, tri=1, bound=1100, dir=(0,0,1), first=23, ordered=accepted|22, depth=5.0, exposure=0.5, no terrain
    u = [
        (1 << 31) | (32 << 24) | (1 << 19) | 1,
        f32_bits(1100.0), 0, 0,
        0, 0, 0, f32_bits(1.0),
        23, 0x40000000 | 22, 0, f32_bits(5.0),
        f32_bits(5.0), f32_bits(0.5),
        0,
    ]
    check_word(u, "W")

    # NC-1a: Real data audit of terrain-miss false positive in observe-main & observe-repeat
    miss_relief_audit = {}
    for case in ["observe-main", "observe-repeat"]:
        rows = list(csv.DictReader((D / f"analysis/{case}/overlap.csv").open()))
        flagged_relief = [r for r in rows if "relief" in r["fields"].split("+")]
        both_missed = []
        for r in flagged_relief:
            bw = r["before"].split()
            aw = r["after"].split()
            if bw[10] == "80000000" and aw[10] == "80000000":
                assert bw[14] == bw[12] and aw[14] == aw[12], (r["serial"], r["x"], r["y"])
                both_missed.append((r["kind"], int(r["serial"]), int(r["x"]), int(r["y"]), r["diagnostic"]))
        miss_relief_audit[case] = {
            "total_overlap_rows": len(rows),
            "relief_flagged_rows": len(flagged_relief),
            "both_terrain_missed_echoing_city_depth": len(both_missed),
            "by_kind": dict(Counter(x[0] for x in both_missed)),
            "unique_coords_both_missed": len({(x[0], x[1], x[2], x[3]) for x in both_missed}),
        }

    # NC-1b: Synthetic flying() hit > reach_5 (1100m) with city miss and terrain miss on BOTH draws
    fly_hit = u.copy()
    fly_hit[8:] = [0x80000000, 0x80000000, 0x80000000, 0, 0, f32_bits(0.5), f32_bits(2000.0)]
    fly_miss = fly_hit.copy()
    fly_miss[14] = f32_bits(12600.0)
    check_word(fly_hit, "W")
    check_word(fly_miss, "W")
    nc1_fly_mask = m.mask(fly_hit, fly_miss)
    nc1_fly_event = m.event(fly_hit, fly_miss)
    assert nc1_fly_mask == ("relief",)
    assert nc1_fly_event == "terrain-change-same-city-words"

    # NC-2: event() silent field-swallowing & inability to distinguish same-distance different-face
    # Base with city hit at 50.0m and terrain hit at 40.0m
    u_city_terr = u.copy()
    u_city_terr[10] = 0x40000000 | 100
    u_city_terr[11] = f32_bits(50.0)
    u_city_terr[12] = f32_bits(50.0)
    u_city_terr[14] = f32_bits(40.0)
    check_word(u_city_terr, "W")

    # 2a: illum + ordered (swallows illum)
    v_2a = u_city_terr.copy()
    v_2a[9] = 0x40000000 | 21
    v_2a[13] = f32_bits(0.25)
    check_word(v_2a, "W")
    assert m.mask(u_city_terr, v_2a) == ("illum", "ordered")
    assert m.event(u_city_terr, v_2a) == "ordered-changed-same-ray"

    # 2b: illum + first + ordered + relief (swallows illum, first, relief!)
    v_2b = u_city_terr.copy()
    v_2b[8] = 24
    v_2b[9] = 0x40000000 | 21
    v_2b[13] = f32_bits(0.25)
    v_2b[14] = f32_bits(35.0)
    check_word(v_2b, "W")
    assert m.mask(u_city_terr, v_2b) == ("illum", "first", "ordered", "relief")
    assert m.event(u_city_terr, v_2b) == "ordered-changed-same-ray"

    # 2c: first changed + ordered selected back SAME face + terrain changed (swallows first & falsely says same-city-words!)
    v_2c = u_city_terr.copy()
    v_2c[8] = 24
    v_2c[14] = f32_bits(35.0)
    check_word(v_2c, "W")
    assert m.mask(u_city_terr, v_2c) == ("first", "relief")
    assert m.event(u_city_terr, v_2c) == "terrain-change-same-city-words"

    # 2d: illum + relief (swallows illum!)
    v_2d = u_city_terr.copy()
    v_2d[13] = f32_bits(0.25)
    v_2d[14] = f32_bits(35.0)
    check_word(v_2d, "W")
    assert m.mask(u_city_terr, v_2d) == ("illum", "relief")
    assert m.event(u_city_terr, v_2d) == "terrain-change-same-city-words"

    # 2e: Same-distance different-face vs different-distance different-face vs first-changed+ordered-changed
    v_same_dist_diff_face = u.copy()
    v_same_dist_diff_face[9] = 0x40000000 | 21  # same depth 5.0, different face 21 vs 22
    v_diff_dist_diff_face = u.copy()
    v_diff_dist_diff_face[9] = 0x40000000 | 21
    v_diff_dist_diff_face[12] = f32_bits(4.999)  # closer depth 4.999
    v_first_and_ordered = u.copy()
    v_first_and_ordered[8] = 24
    v_first_and_ordered[9] = 0x40000000 | 21
    for vv in (v_same_dist_diff_face, v_diff_dist_diff_face, v_first_and_ordered):
        check_word(vv, "W")
        assert m.event(u, vv) == "ordered-changed-same-ray"

    # NC-3: C__C within-arm mislabeled as 'different-instrumentation' and receiver surface change erased
    old_plane = m.plane
    c_keys = [("test-C", 0, 0), ("test-C", 0, 1)]
    c_images = [{}, {}]
    try:
        for side, key in enumerate(c_keys):
            data = {k: (None, 0) for k in m.ini + m.colors + list("abcde")}
            m.index[key] = data
            for t in ["main", *"abcde"]:
                c_images[side][t] = np.zeros((1081, 1536, m.sizes[t][0] // 6144), dtype=np.uint32)
                data[t] = (None, side)
            # Pixel x=0: same facade surface (page 1, mat 32, tri 1)
            c_images[side]["a"][0, 0, 0] = (32 << 24) | (1 << 19) | 1
            # Pixel x=1: DIFFERENT facade surface between side 0 and side 1 (tri 1 vs tri 2)
            c_images[side]["a"][0, 1, 0] = (32 << 24) | (1 << 19) | (1 + side)
        c_images[1]["main"][0, 0, 0] = 1
        c_images[1]["main"][0, 1, 0] = 1
        m.plane = lambda key, t: c_images[key[2]][t]
        c_groups = {x: Counter() for x in ("visible", "invisible")}
        c_row = m.entry(*c_keys, "test-C", {}, {}, c_groups, False)
    finally:
        m.plane = old_plane
        for k in c_keys:
            m.index.pop(k, None)
    assert c_row["receiver_difference"] == 1
    assert c_row["main"] == 2
    assert c_groups == {"visible": {"different-instrumentation": 2}, "invisible": {}}

    # NC-4: condition() invariant holes accepted without error
    # 4a: g=1, reached=0 (first=0, ordered=0), yet relief!=0 (impossible with water_1=false)
    bad_no_city_yet_relief = [
        (1 << 31) | (32 << 24) | (1 << 19) | 1,
        0, 0, 0,
        0, 0, 0, 0,
        0, 0, 0x80000000, 0,
        0, f32_bits(0.5),
        f32_bits(12600.0),
    ]
    check_word(bad_no_city_yet_relief, "W")  # ACCEPTED!

    # 4b: dir_y = 0.9 > 0.78 (unit vector (0, 0.9, sqrt(0.19))) yet relief!=0 (impossible: guarded by r_3.y <= 0.78)
    bad_diry_relief = [
        (1 << 31) | (32 << 24) | (1 << 19) | 1,
        f32_bits(1100.0), 0, 0,
        0, 0, f32_bits(0.9), f32_bits(float(np.sqrt(1.0 - 0.81))),
        0x80000000, 0x80000000, 0x40000000 | 100, 0,
        0, f32_bits(0.5),
        f32_bits(50.0),
    ]
    check_word(bad_diry_relief, "W")  # ACCEPTED!

    # 4c: Verify selftest C idx=0 fails page>=1 rather than C-glass check
    c_selftest_v = [0] * 15
    c_selftest_v[0] = 0x80000000
    assert ((c_selftest_v[0] >> 19) & 31) == 0  # fails page>=1 before mode=='C'
    # Verify a valid-page C word with glass=1 IS rejected by mode=='C', even though selftest didn't test it
    c_glass_valid_page = [0] * 15
    c_glass_valid_page[0] = (1 << 31) | (32 << 24) | (1 << 19) | 1
    try:
        check_word(c_glass_valid_page, "C")
        raise RuntimeError("Should have rejected C with glass=1")
    except AssertionError:
        pass

    # NC-5: Raw binary spot-check of bitfields (mat 63 vs 64..67), s211 tie-break, s558 coincident, and observer perturbation
    raw_checks = {}
    for s in [322, 558]:
        a_w = np.memmap(D / f"maclab/obs2-W/data/{s}-0000-a.bin", mode="r", dtype="<u4", shape=(1081, 1536, 4))
        a_c = np.memmap(D / f"maclab/obs3-C/data/{s}-0000-a.bin", mode="r", dtype="<u4", shape=(1081, 1536, 4))
        kw = a_w[:, :, 0]
        kc = a_c[:, :, 0]
        assert np.array_equal(kw & 0x7FFFFFFF, kc)
        mat = (kw >> 24) & 127
        glass = (kw >> 31) != 0
        raw_checks[f"s{s}_bitfield"] = {
            "W_low31_eq_C": True,
            "tag63_glass1": int(np.count_nonzero((mat == 63) & glass)),
            "tag63_glass0": int(np.count_nonzero((mat == 63) & ~glass)),
            "tag64_67_glass1": int(np.count_nonzero((mat >= 64) & (mat <= 67) & glass)),
            "tag64_67_glass0": int(np.count_nonzero((mat >= 64) & (mat <= 67) & ~glass)),
            "tag127": int(np.count_nonzero(mat == 127)),
        }

    # Check s211 (1313,648) & (1313,649) across all 4 reps of obs2-W and obs4-W
    s211_tie = {}
    for x, y in [(1313, 648), (1313, 649)]:
        per_arm = {}
        for arm in ["obs2-W", "obs4-W"]:
            vals = []
            for rep in range(4):
                c = np.memmap(D / f"maclab/{arm}/data/211-{rep:04d}-c.bin", mode="r", dtype="<u4", shape=(1081, 1536, 4))
                d = np.memmap(D / f"maclab/{arm}/data/211-{rep:04d}-d.bin", mode="r", dtype="<u4", shape=(1081, 1536, 2))
                main_px = int(np.fromfile(D / f"maclab/{arm}/main/211-{rep:04d}.bgra", dtype="<u4").reshape(1081, 1536)[y, x])
                vals.append((f"{int(c[y,x,0]):08x}", f"{int(c[y,x,1]):08x}", f"{int(c[y,x,3]):08x}", f"{int(d[y,x,0]):08x}", f"{main_px:08x}"))
            per_arm[arm] = list(dict.fromkeys(vals))
        s211_tie[f"{x},{y}"] = per_arm

    # GPU timing summary across arms (observer perturbation)
    gpu_perturbation = {}
    for arm in ["obs1-F", "obs2-W", "obs3-C", "obs4-W"]:
        rows = list(csv.DictReader((D / f"maclab/{arm}/observed.csv").open()))
        ms = [float(r["gpu_ms"]) for r in rows]
        by_s = defaultdict(list)
        for r in rows:
            by_s[int(r["serial"])].append(float(r["gpu_ms"]))
        gpu_perturbation[arm] = {
            "median_ms": round(statistics.median(ms), 3),
            "min_ms": round(min(ms), 3),
            "max_ms": round(max(ms), 3),
            "s322_median_ms": round(statistics.median(by_s[322]), 3),
            "s558_median_ms": round(statistics.median(by_s[558]), 3),
            "s610_median_ms": round(statistics.median(by_s[610]), 3),
        }

    report["NC1_terrain_miss_audit"] = miss_relief_audit
    report["NC1_flying_misattributed_to_terrain"] = {
        "mask": list(nc1_fly_mask),
        "event": nc1_fly_event,
        "terrain_before": "0x80000000",
        "terrain_after": "0x80000000",
        "terrain_d_before": 2000.0,
        "terrain_d_after": 12600.0,
    }
    report["NC2_event_swallowing_and_conflation"] = {
        "illum_plus_ordered": {"mask": ["illum", "ordered"], "event": "ordered-changed-same-ray"},
        "illum_first_ordered_relief": {"mask": ["illum", "first", "ordered", "relief"], "event": "ordered-changed-same-ray"},
        "first_plus_relief_ordered_equal": {"mask": ["first", "relief"], "event": "terrain-change-same-city-words"},
        "illum_plus_relief": {"mask": ["illum", "relief"], "event": "terrain-change-same-city-words"},
        "same_dist_diff_face_vs_diff_dist_vs_first_and_ordered": "all map to ordered-changed-same-ray",
    }
    report["NC3_C_within_arm_mislabeled"] = {
        "receiver_difference": c_row["receiver_difference"],
        "main": c_row["main"],
        "groups": {k: dict(v) for k, v in c_groups.items()},
    }
    report["NC4_condition_holes_accepted"] = {
        "g1_reached0_relief_nonzero": "ACCEPTED (should reject)",
        "diry_gt_0_78_relief_nonzero": "ACCEPTED (should reject)",
        "selftest_C_idx0_page_is_0": True,
    }
    report["NC5_raw_bitfield_and_s211_tie"] = {
        "bitfields": raw_checks,
        "s211_tie": s211_tie,
        "gpu_perturbation": gpu_perturbation,
    }

    OUT.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n")
    print("ALL VERIFICATIONS AND NEGATIVE CONTROLS EXECUTED: PASS")
    print(json.dumps({k: v for k, v in report.items() if k != "locks_verified"}, indent=2, ensure_ascii=False))

if __name__ == "__main__":
    main()
