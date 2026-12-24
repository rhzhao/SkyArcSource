#!/usr/bin/env python3
"""Independent CPU audit for B3 (R1 + SIMD Divergence Research).

Analyzes:
  1. Frozen Build 228/229/230 real device logs (F vs FW, FR, FC, A) across 7 Nora route zones,
     including the 39-frame zero-facade tail null control (t >= 19.70s).
  2. Per-frame correlation of ΔGPU(FW - F) with submitted triangle counts and material composition
     reconstructed from frozen D1 parent.csv + whole.csv + materials.csv.
  3. Static L1 MSL audit of frozen F vs FW vs FR (daylight & clear_dusk): function sizes,
     texture/buffer/RT/transcendental counts per f1_forward branch, and source-level live-scalar
     inventory across major call barriers.

Read-only on O=/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406.
Writes ONLY inside D/jobs/B3.
"""
import csv
import hashlib
import importlib.util
import json
import math
import os
import re
import statistics
from pathlib import Path

O = Path("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406")
B = O / "work/f230/graphics/src/apple/bench219/F"
OUT = Path("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs/B3")

ZONES = [
    ("Harbor_0_7.37", 0.0, 7.37),
    ("OldTownEntry_7.37_8.60", 7.37, 8.60),
    ("OldTownDome_8.60_9.60", 8.60, 9.60),
    ("OldTownFull_7.37_9.60", 7.37, 9.60),
    ("LakeMid_9.60_16.30", 9.60, 16.30),
    ("EastBankCBD_16.30_17.30", 16.30, 17.30),
    ("HighriseExit_17.30_19.70", 17.30, 19.70),
    ("ZeroFacadeTail_19.70_21.00", 19.70, 21.05),
    ("FormalAll_0_21.00", 0.0, 21.05),
]


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def load_fixed_run(run_name: str):
    """Load flight.csv + nora.csv for a 690-frame fixed-pose run."""
    d = O / "runs" / run_name / "data"
    with (d / "flight.csv").open() as f:
        fl = list(csv.DictReader(f))
    with (d / "nora.csv").open() as f:
        nr = list(csv.DictReader(f))
    assert len(fl) == len(nr) == 690, f"{run_name}: expected 690 rows, got {len(fl)}/{len(nr)}"
    rows = []
    for a, b in zip(fl, nr):
        ser = int(b["serial"])
        t = float(b["t"])
        shot = int(b["shot"])
        gpu_ms = (float(a["gpu_end_s"]) - float(a["gpu_start_s"])) * 1000.0
        rows.append({
            "serial": ser,
            "t": t,
            "shot": shot,
            "gpu_ms": gpu_ms,
            "encode_ms": float(a["encode_ms"]),
            "drawable_ms": float(a["drawable_ms"]),
            "thermal": int(a["thermal"]),
            "uploads": int(b["uploads"]),
            "charged_bytes": int(b["charged_bytes"]),
            "planar": int(b["planar"]),
            "alloc_mb": float(a["allocated_bytes"]) / (1024.0 * 1024.0),
        })
    return rows


def pearson(xs, ys):
    n = len(xs)
    if n < 3:
        return 0.0
    mx = sum(xs) / n
    my = sum(ys) / n
    vx = sum((x - mx) ** 2 for x in xs)
    vy = sum((y - my) ** 2 for y in ys)
    if vx <= 0.0 or vy <= 0.0:
        return 0.0
    cov = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    return cov / math.sqrt(vx * vy)


def spearman(xs, ys):
    def rank(vs):
        order = sorted(range(len(vs)), key=lambda i: vs[i])
        r = [0.0] * len(vs)
        i = 0
        while i < len(vs):
            j = i
            while j + 1 < len(vs) and vs[order[j + 1]] == vs[order[i]]:
                j += 1
            avg = 0.5 * (i + j)
            for k in range(i, j + 1):
                r[order[k]] = avg
            i = j + 1
        return r
    return pearson(rank(xs), rank(ys))


def load_frame_geometry_features():
    """Reconstruct per-frame submitted triangle count & page-weighted material shares."""
    # Page material proportions from D1/materials.csv
    page_mat = {}
    with (O / "jobs/D1/materials.csv").open() as f:
        for r in csv.DictReader(f):
            p = int(r["page"])
            m = int(r["material"])
            cnt = int(r["triangles"])
            page_mat.setdefault(p, {})[m] = cnt
    page_tot = {p: sum(d.values()) for p, d in page_mat.items()}

    # Per-frame submitted triangles from whole.csv
    whole = {}
    with (O / "jobs/D1/whole.csv").open() as f:
        for r in csv.DictReader(f):
            s = int(r["serial"])
            whole[s] = {
                "tris": int(r["triangles"]),
                "draws": int(r["draws"]),
                "six": int(r["six"]),
                "nine": int(r["nine"]),
                "fallback": int(r["fallback"]),
            }

    # Per-frame page triangle counts from parent.csv
    frame_page = {}
    with (O / "jobs/D1/parent.csv").open() as f:
        for r in csv.DictReader(f):
            s = int(r["serial"])
            p = int(r["page"])
            tris = (int(r["end_index"]) - int(r["first_index"])) // 3
            d = frame_page.setdefault(s, {})
            d[p] = d.get(p, 0) + tris

    # Estimate per-frame submitted triangles per material group (page-proportional proxy)
    feats = {}
    for s in range(1, 691):
        w = whole[s]
        fp = frame_page.get(s, {})
        assert sum(fp.values()) == w["tris"], f"serial {s}: parent sum != whole"
        fw6 = 0.0
        wall = 0.0
        mat0 = 0.0
        mat33 = 0.0
        mat48 = 0.0
        glass_rt = 0.0
        kovik_non_rt = 0.0
        for p, p_tris in fp.items():
            tot = page_tot[p]
            for m, m_cnt in page_mat[p].items():
                est = p_tris * (m_cnt / tot)
                if (38 <= m <= 45) or m == 64:
                    wall += est
                    fw6 += est
                elif (54 <= m <= 58) or m == 60:
                    kovik_non_rt += est
                    fw6 += est
                elif m in (33, 34, 35):
                    mat33 += est
                    fw6 += est
                elif (24 <= m <= 28) or m == 6:
                    fw6 += est
                elif m in (32, 37, 63, 59):
                    glass_rt += est
                elif m == 0:
                    mat0 += est
                elif m in (46, 48):
                    mat48 += est
        feats[s] = {
            **w,
            "est_fw6_tris": fw6,
            "est_wall_tris": wall,
            "est_mat0_tris": mat0,
            "est_mat33_tris": mat33,
            "est_mat48_tris": mat48,
            "est_glass_rt_tris": glass_rt,
            "est_kovik_non_rt_tris": kovik_non_rt,
        }
    return feats


def extract_function_body(src: str, func_name: str) -> str:
    """Extract full C/MSL function body by brace matching."""
    pat = re.compile(rf"(?:^|\n)[^\n;{{}}]*\b{re.escape(func_name)}\s*\(", re.MULTILINE)
    for m in pat.finditer(src):
        # Find opening '{' after ')'
        i = m.end()
        depth_p = 1
        while i < len(src) and depth_p > 0:
            if src[i] == "(":
                depth_p += 1
            elif src[i] == ")":
                depth_p -= 1
            i += 1
        while i < len(src) and src[i] in " \t\r\n":
            i += 1
        if i < len(src) and src[i] == "{":
            start = m.start()
            depth_b = 1
            j = i + 1
            while j < len(src) and depth_b > 0:
                if src[j] == "{":
                    depth_b += 1
                elif src[j] == "}":
                    depth_b -= 1
                j += 1
            return src[start:j]
    raise KeyError(f"Function {func_name} not found")


def audit_function_l1(body: str) -> dict:
    return {
        "lines": body.count("\n") + 1,
        "noise_calls": len(re.findall(r"\bnoise3?_\s*\(|\bnoise\s*\(", body)),
        "tex_sample_or_read": len(re.findall(r"\.(?:sample|sample_compare|read)\s*\(", body)),
        "blocks_reads": len(re.findall(r"\bblocks\s*\[(?!\[)", body)),
        "surface_color_reads": len(re.findall(r"\b(?:surfaceColors|vehicleColors)\s*\[(?!\[)", body)),
        "rt_intersect": len(re.findall(r"\.intersect\s*\(|\bcity_query\s*\(|\breliefAny\s*\(|\bnativeHit\s*\(|\bnativeAny\s*\(|\bcity_reflection\s*\(|\bscene_ray\s*\(", body)),
        "transcendentals": len(re.findall(r"\bmetal::(?:pow|sin|cos|exp|log|rsqrt|sqrt)\s*\(", body)),
        "simd_ops": len(re.findall(r"\bmetal::simd_\w+\s*\(", body)),
        "branches_if": len(re.findall(r"\bif\s*\(", body)),
        "loops": len(re.findall(r"\bwhile\s*\(|\bfor\s*\(", body)),
    }


def main():
    # 1. Verify frozen F SHA-256 and FW transform SHA-256 (Negative Control / Pin Check)
    day_f = (B / "daylight.metal").read_text()
    dusk_f = (B / "clear_dusk.metal").read_text()
    assert sha256_bytes(day_f.encode()) == "d9148967f64ce605b3cbac2dcfeda91934b2ad2a6ac4b8209141c321d0a47378"
    assert sha256_bytes(dusk_f.encode()) == "01fbce1ec3ab591e1ca28dbb06c6e46411f6638687c8a4c2bae5d0ae5bff2fdc"

    # Load FW transform in-memory from frozen snapshot (read-only)
    spec = importlib.util.spec_from_file_location("fw_mod", O / "snapshots/b230/FW.py")
    fw_mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(fw_mod)
    day_fw = fw_mod.transform(day_f, "daylight")
    dusk_fw = fw_mod.transform(dusk_f, "clear_dusk")
    assert sha256_bytes(day_fw.encode()) == "f5efee3ee871f522e0195549b175185fa4ec0cbffa6ff1e3fffbef26418fc6c1"
    assert sha256_bytes(dusk_fw.encode()) == "a3a5ebf96222e9ac88ecf4b0daaf4d264ef93c16666145e3264c1289cbcdd514"

    # 2. Load device runs & geometry features
    feats = load_frame_geometry_features()
    pairs = [
        ("230_day_FW_vs_F", "r6-day-F", "r6-day-FW"),
        ("230_dusk_FW_vs_F", "r6-dusk-F", "r6-dusk-FW"),
        ("230_day_FC_vs_F", "r6-day-F", "r6-day-FC"),
        ("230_dusk_FC_vs_F", "r6-dusk-F", "r6-dusk-FC"),
        ("230_day_A_vs_F", "r6-day-F", "r6-day-A"),
        ("230_dusk_A_vs_F", "r6-dusk-F", "r6-dusk-A"),
        ("228_day_FR_vs_F", "r4-day-F", "r4-day-FR"),
        ("228_dusk_FR_vs_F", "r4-dusk-F", "r4-dusk-FR"),
    ]

    zone_rows = []
    corr_summary = {}

    for label, base_name, cand_name in pairs:
        base = load_fixed_run(base_name)
        cand = load_fixed_run(cand_name)
        # Formal non-photo frames (t >= 0 and shot == 0)
        formal = [(a, b) for a, b in zip(base, cand) if a["t"] >= -1e-6 and a["shot"] == 0]
        assert len(formal) == 625, f"{label}: expected 625 formal frames, got {len(formal)}"

        for zname, t0, t1 in ZONES:
            sub = [(a, b) for a, b in formal if t0 - 1e-6 <= a["t"] < t1 - 1e-6]
            if not sub:
                continue
            b_med = statistics.median(a["gpu_ms"] for a, _ in sub)
            c_med = statistics.median(b["gpu_ms"] for _, b in sub)
            deltas = [b["gpu_ms"] - a["gpu_ms"] for a, b in sub]  # positive = cand SLOWER than F
            d_med = statistics.median(deltas)
            d_mean = statistics.mean(deltas)
            slower_pct = 100.0 * sum(1 for d in deltas if d > 0) / len(deltas)
            b_up = sum(a["uploads"] for a, _ in sub)
            c_up = sum(b["uploads"] for _, b in sub)
            b_th = sorted(set(a["thermal"] for a, _ in sub))
            c_th = sorted(set(b["thermal"] for _, b in sub))
            mean_tris = statistics.mean(feats[a["serial"]]["tris"] for a, _ in sub)
            zone_rows.append({
                "pair": label,
                "zone": zname,
                "frames": len(sub),
                "mean_submitted_tris": round(mean_tris, 1),
                "base_med_ms": round(b_med, 4),
                "cand_med_ms": round(c_med, 4),
                "med_diff_cand_minus_base_ms": round(c_med - b_med, 4),
                "paired_delta_med_ms": round(d_med, 4),
                "paired_delta_mean_ms": round(d_mean, 4),
                "cand_slower_frames_pct": round(slower_pct, 1),
                "base_uploads": b_up,
                "cand_uploads": c_up,
                "thermal_base_cand": f"{b_th}/{c_th}",
            })

        # Correlations on formal non-photo frames with >0 submitted tris vs all formal frames
        if "FW_vs_F" in label or "FR_vs_F" in label or "FC_vs_F" in label:
            ys = [b["gpu_ms"] - a["gpu_ms"] for a, b in formal]
            sers = [a["serial"] for a, _ in formal]
            cdict = {}
            for key in [
                "tris",
                "draws",
                "est_fw6_tris",
                "est_wall_tris",
                "est_mat0_tris",
                "est_mat33_tris",
                "est_mat48_tris",
                "est_glass_rt_tris",
                "est_kovik_non_rt_tris",
            ]:
                xs = [feats[s][key] for s in sers]
                cdict[key] = {
                    "pearson_r": round(pearson(xs, ys), 4),
                    "spearman_rho": round(spearman(xs, ys), 4),
                }
            # Also check encode_ms delta and planar flag
            enc_d = [b["encode_ms"] - a["encode_ms"] for a, b in formal]
            cdict["encode_ms_med_delta"] = round(statistics.median(enc_d), 4)
            cdict["zero_facade_39f_paired_delta_med_ms"] = round(
                statistics.median(
                    b["gpu_ms"] - a["gpu_ms"] for a, b in formal if feats[a["serial"]]["tris"] == 0
                ),
                4,
            )
            cdict["zero_facade_39f_count"] = sum(1 for a, _ in formal if feats[a["serial"]]["tris"] == 0)
            corr_summary[label] = cdict

    with (OUT / "device_zone_audit.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(zone_rows[0].keys()))
        w.writeheader()
        w.writerows(zone_rows)

    # 3. Static L1 MSL audit of frozen F vs FW
    target_funcs = [
        "facade_fs",
        "f1_landscape",
        "f1_forward",
        "wall_finish",
        "land_radiance",
        "bed",
        "town_sun",
        "ridge_eclipse",
        "building_eclipse",
        "street_contact",
        "kovik_surface",
        "facade_glass",
        "city_reflection",
        "scene_ray",
        "district_paving",
        "district_road",
        "fog",
    ]
    l1_f = {}
    for fn in target_funcs:
        l1_f[fn] = audit_function_l1(extract_function_body(day_f, fn))

    l1_fw = {}
    for fn in ["f1_forward", "f1_b3_kovik_tile", "f1_b3_kovik_masonry", "f1_b3_roof6"]:
        l1_fw[fn] = audit_function_l1(extract_function_body(day_fw, fn))

    # Static diff metrics F -> FW
    fw_diff_lines = len(day_fw.splitlines()) - len(day_f.splitlines())
    f_f1fwd_body = extract_function_body(day_f, "f1_forward")
    fw_f1fwd_body = extract_function_body(day_fw, "f1_forward")

    # Verify negative control: FW added 0 RT calls, +1 simd_broadcast_first, +1 simd_all, duplicated 3 helpers
    assert l1_fw["f1_forward"]["simd_ops"] == 2
    assert l1_f["f1_forward"]["simd_ops"] == 0
    assert fw_diff_lines == 154

    summary = {
        "pins": {
            "F_daylight_sha256": sha256_bytes(day_f.encode()),
            "F_clear_dusk_sha256": sha256_bytes(dusk_f.encode()),
            "FW_daylight_sha256": sha256_bytes(day_fw.encode()),
            "FW_clear_dusk_sha256": sha256_bytes(dusk_fw.encode()),
        },
        "fw_static_delta": {
            "added_lines_daylight": fw_diff_lines,
            "f1_forward_lines_F": len(f_f1fwd_body.splitlines()),
            "f1_forward_lines_FW": len(fw_f1fwd_body.splitlines()),
            "added_helper_functions": ["f1_b3_kovik_tile", "f1_b3_kovik_masonry", "f1_b3_roof6"],
            "fw_simd_ops_in_f1_forward": l1_fw["f1_forward"]["simd_ops"],
            "fw_extra_call_sites_in_f1_forward": {
                "wall_finish": fw_f1fwd_body.count("wall_finish(") - f_f1fwd_body.count("wall_finish("),
                "land_radiance": fw_f1fwd_body.count("land_radiance(") - f_f1fwd_body.count("land_radiance("),
                "district_road": fw_f1fwd_body.count("district_road(") - f_f1fwd_body.count("district_road("),
                "street_contact": fw_f1fwd_body.count("street_contact(") - f_f1fwd_body.count("street_contact("),
                "fog": fw_f1fwd_body.count("fog(") - f_f1fwd_body.count("fog("),
                "tonemap": fw_f1fwd_body.count("tonemap(") - f_f1fwd_body.count("tonemap("),
            },
        },
        "l1_frozen_F_functions": l1_f,
        "l1_FW_functions": l1_fw,
        "correlations": corr_summary,
    }

    with (OUT / "device_and_l1_audit.json").open("w") as f:
        json.dump(summary, f, indent=2, ensure_ascii=False)

    print("DEVICE & L1 AUDIT PASSED!")
    for pair in ["230_day_FW_vs_F", "230_dusk_FW_vs_F", "228_day_FR_vs_F", "230_day_FC_vs_F"]:
        print(f"\n=== {pair} ===")
        for r in zone_rows:
            if r["pair"] == pair:
                print(
                    f"  {r['zone']:26s} n={r['frames']:3d} tris={r['mean_submitted_tris']:9.0f} "
                    f"F={r['base_med_ms']:6.3f} C={r['cand_med_ms']:6.3f} "
                    f"medΔ={r['med_diff_cand_minus_base_ms']:+7.3f} pairedΔ={r['paired_delta_med_ms']:+7.3f} "
                    f"slower={r['cand_slower_frames_pct']:5.1f}% up={r['base_uploads']}/{r['cand_uploads']}"
                )
    print("\n=== FW vs F Correlations (625 formal frames) ===")
    for k in ["230_day_FW_vs_F", "230_dusk_FW_vs_F"]:
        print(k, json.dumps(corr_summary[k], indent=2))


if __name__ == "__main__":
    main()
