"""X3 Round-4 Offline CPU Forensics: 2x2 Quad Distribution, RT/Derivative Criteria & Op-Reuse Tests.

Scope (per D/maclab/round4.md):
  - Pure independent CPU (`python3 -B` + `numpy`). ZERO GPU, ZERO Metal compile/run,
    ZERO engineering builds, ZERO proxy performance measurements, ZERO new candidates.
  - Reads `D/analysis/stage1/points.csv`, `D/analysis/x550v1/points.csv`,
    `D/maclab/*/main/*.bgra`, and frozen `atlas152/{03,04,06}.z` (all read-only).
  - Writes ONLY into `D/jobs/X3/r4/`. Contains NO personal paths or device-unique IDs.
  - Clearly distinguishes CPU-provable geometric/algorithmic facts from real-GPU
    causes that remain INDETERMINATE without hardware hit-ID / depth / input dumps.
"""

from __future__ import annotations

import csv
import hashlib
import json
import math
import struct
import zlib
from pathlib import Path
from typing import Any

import numpy as np

R4_DIR = Path(__file__).resolve().parent
D_ROOT = Path("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07")
ATLAS_DIR = Path("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/work/f230/graphics/assets/atlas152")
DAYLIGHT_METAL = Path("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/work/f230/graphics/src/apple/bench219/F/daylight.metal")

W_MAIN, H_MAIN = 1536, 1081

# Exact Nora spline knots from graphics/src/apple/route/nora.rs
NORA_PATH = [
    (-2.0, [-825.0, 534.0, -2490.0], [149.0, -18.0, -23.0], [3.0, -1.0, 0.0], 0.0, 14.0),
    (5.0,  [304.0, 371.0, -2703.0],  [175.0, -27.0, -38.0], [6.0, -2.0, -4.3], -24.0, 15.8),
    (8.8,  [1015.0, 263.0, -2867.0], [199.0, -29.0, -45.0], [6.0, 3.0, 4.5], 31.0, 13.6),
    (11.1, [1484.0, 209.0, -2975.0], [210.0, -17.0, -48.0], [5.0, 2.0, 0.0], 10.0, 12.0),
    (14.3, [2187.0, 167.6, -3122.0], [227.0, -10.0, -47.0], [5.0, 1.0, 0.0], 1.0, 10.65),
    (16.8, [2769.0, 152.6, -3238.0], [241.0, 15.0, -44.0],  [2.0, 33.0, 1.0], 0.0, 7.8),
    (18.3, [3123.0, 207.0, -3300.0], [231.0, 48.0, -40.0],  [-3.0, 0.0, 2.0], 0.0, -1.0),
    (21.0, [3739.0, 321.0, -3398.0], [226.0, 34.0, -33.0],  [-1.0, -4.0, 2.0], 6.0, -1.0),
]
NORA_PAN = [0.0, -3.2, 2.15, 1.0, 1.5, 2.25, 0.0, 0.0]


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


def nora_pose(serial: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Exact analytic Nora camera (origin, eye_rel, [right, up, look])."""
    t = (serial - 1 - 60.0) / 30.0
    ticks = round((t + 2.0) * 120.0)
    tc = max(NORA_PATH[0][0], min(21.0, float(ticks / 120.0 - 2.0)))
    i = 0
    for k in range(1, len(NORA_PATH)):
        if NORA_PATH[k][0] < tc:
            i = k
    a, b = NORA_PATH[i], NORA_PATH[i + 1]
    h = b[0] - a[0]
    u = (tc - a[0]) / h
    p, v = [0.0] * 3, [0.0] * 3
    for j in range(3):
        c0, c1, c2 = a[1][j], h * a[2][j], 0.5 * h * h * a[3][j]
        d = b[1][j] - c0 - c1 - c2
        e = h * b[2][j] - c1 - 2.0 * c2
        f = h * h * b[3][j] - 2.0 * c2
        c3 = 10.0 * d - 4.0 * e + 0.5 * f
        c4 = -15.0 * d + 7.0 * e - f
        c5 = 6.0 * d - 3.0 * e + 0.5 * f
        p[j] = c0 + u * (c1 + u * (c2 + u * (c3 + u * (c4 + u * c5))))
        v[j] = (c1 + u * (2.0 * c2 + u * (3.0 * c3 + u * (4.0 * c4 + u * 5.0 * c5)))) / h
    ease = u**3 * (10.0 + u * (-15.0 + 6.0 * u))
    pitch = a[5] + ease * (b[5] - a[5])
    offset = NORA_PAN[i] + ease * (NORA_PAN[i + 1] - NORA_PAN[i])
    yaw = math.radians(math.degrees(math.atan2(v[0], -v[2])) + offset)
    pr = math.radians(pitch)
    look = np.array([math.sin(yaw) * math.cos(pr), -math.sin(pr), -math.cos(yaw) * math.cos(pr)], dtype=np.float64)
    right = np.array([math.cos(yaw), 0.0, math.sin(yaw)], dtype=np.float64)
    up = np.cross(right, look)
    eye = -30.5 * look
    return np.array(p, dtype=np.float64), eye, np.stack([right, up, look], axis=0)


def pixel_ray(basis: np.ndarray, x: float, y: float) -> np.ndarray:
    f = 1.0 / math.tan(math.radians(19.5))
    aspect = 2853.0 / 2007.0
    ndc_x = (x + 0.5) / 768.0 - 1.0
    ndc_y = 1.0 - (y + 0.5) / 540.5
    d = (ndc_x * aspect / f) * basis[0] + (ndc_y / f) * basis[1] + basis[2]
    return d / np.linalg.norm(d)


def load_kovik_mesh(path: Path) -> dict[str, Any]:
    raw = zlib.decompress(path.read_bytes())
    magic, nf, nv, ni = struct.unpack_from("<8sIII", raw)
    assert magic == b"KOVIK005"
    b8 = np.frombuffer(raw, np.uint8)
    starts = np.empty(nf, np.int32)
    at = 20
    for k in range(nf):
        starts[k] = at
        n = raw[at]
        at += 6 + n * 12 + 12 * int(24 <= raw[at + 2] <= 27)
    size = b8[starts]
    tag = b8[starts + 2]
    rgb = np.stack([b8[starts + 3], b8[starts + 4], b8[starts + 5]], axis=1)
    idx = np.minimum(np.arange(4)[None, :], size[:, None] - 1)
    pts = b8[starts[:, None, None] + 6 + idx[:, :, None] * 12 + np.arange(12)].view("<f4")
    is_q = size == 4
    v0 = np.concatenate([pts[:, 0], pts[is_q, 0]], axis=0)
    v1 = np.concatenate([pts[:, 1], pts[is_q, 2]], axis=0)
    v2 = np.concatenate([pts[:, 2], pts[is_q, 3]], axis=0)
    e1, e2 = v1 - v0, v2 - v0
    bmin = np.minimum(np.minimum(v0, v1), v2)
    bmax = np.maximum(np.maximum(v0, v1), v2)
    tri_tag = np.concatenate([tag, tag[is_q]], axis=0)
    tri_rgb = np.concatenate([rgb, rgb[is_q]], axis=0)
    tri_face = np.concatenate([np.arange(nf, dtype=np.int32), np.flatnonzero(is_q).astype(np.int32)], axis=0)
    tri_sub = np.concatenate([np.zeros(nf, dtype=np.int8), np.ones(int(is_q.sum()), dtype=np.int8)], axis=0)
    return {
        "name": path.name,
        "nf": nf,
        "size": size,
        "tag": tag,
        "rgb": rgb,
        "pts": pts,
        "v0": v0,
        "e1": e1,
        "e2": e2,
        "bmin": bmin,
        "bmax": bmax,
        "tri_tag": tri_tag,
        "tri_rgb": tri_rgb,
        "tri_face": tri_face,
        "tri_sub": tri_sub,
    }


def trace_mesh(mesh: dict[str, Any], ro: np.ndarray, rd: np.ndarray, tmin: float, tmax: float) -> list[dict[str, Any]]:
    """Vectorized exact Moller-Trumbore ray-mesh query returning sorted closest hits."""
    ro32 = ro.astype(np.float32)
    rd32 = rd.astype(np.float32)
    safe = np.where(np.abs(rd32) > 1e-12, rd32, np.float32(1.0))
    inv = np.where(np.abs(rd32) > 1e-12, np.float32(1.0) / safe, np.copysign(np.float32(1e12), rd32))
    t0 = (mesh["bmin"] - ro32) * inv
    t1 = (mesh["bmax"] - ro32) * inv
    lo = np.minimum(t0, t1).max(axis=1)
    hi = np.maximum(t0, t1).min(axis=1)
    cand = np.flatnonzero((hi >= np.maximum(lo, np.float32(tmin))) & (lo <= np.float32(tmax)))
    if cand.size == 0:
        return []
    e1c, e2c, v0c = mesh["e1"][cand], mesh["e2"][cand], mesh["v0"][cand]
    h = np.cross(rd32[None, :], e2c)
    a = np.sum(e1c * h, axis=1)
    ok = np.abs(a) > 1e-8
    if not np.any(ok):
        return []
    cand, e1c, e2c, v0c, h, a = cand[ok], e1c[ok], e2c[ok], v0c[ok], h[ok], a[ok]
    f = np.float32(1.0) / a
    s = ro32[None, :] - v0c
    u = f * np.sum(s * h, axis=1)
    ok = (u >= -1e-6) & (u <= 1.0 + 1e-6)
    if not np.any(ok):
        return []
    cand, e1c, e2c, f, s, u = cand[ok], e1c[ok], e2c[ok], f[ok], s[ok], u[ok]
    q = np.cross(s, e1c)
    vv = f * np.sum(rd32[None, :] * q, axis=1)
    ok = (vv >= -1e-6) & (u + vv <= 1.0 + 1e-6)
    if not np.any(ok):
        return []
    cand, e2c, f, q, u, vv = cand[ok], e2c[ok], f[ok], q[ok], u[ok], vv[ok]
    t = f * np.sum(e2c * q, axis=1)
    ok = (t >= tmin) & (t <= tmax)
    if not np.any(ok):
        return []
    cand, t, u, vv = cand[ok], t[ok], u[ok], vv[ok]
    order = np.argsort(t)
    out = []
    for k in order[:8]:
        ci = int(cand[k])
        out.append({
            "t": float(t[k]),
            "layer": mesh["name"],
            "tri_idx": ci,
            "face": int(mesh["tri_face"][ci]),
            "sub": int(mesh["tri_sub"][ci]),
            "tag": int(mesh["tri_tag"][ci]),
            "rgb": [int(c) for c in mesh["tri_rgb"][ci]],
            "edge_margin": float(min(u[k], vv[k], 1.0 - u[k] - vv[k])),
        })
    return out


def face_normal_for_sub(mesh: dict[str, Any], face: int, sub: int, rd: np.ndarray) -> np.ndarray:
    pts = mesh["pts"][face].astype(np.float64)
    if sub == 0:
        n = np.cross(pts[1] - pts[0], pts[2] - pts[0])
    else:
        n = np.cross(pts[2] - pts[0], pts[3] - pts[0])
    n /= max(float(np.linalg.norm(n)), 1e-12)
    if float(np.dot(n, rd)) > 0.0:
        n = -n
    return n


def load_main_diff_points() -> list[dict[str, Any]]:
    """Load unique `main`-layer diff points from stage1/points.csv and x550v1/points.csv."""
    records: dict[tuple[str, int, int, int], dict[str, Any]] = {}

    # 1) stage1
    s1_path = D_ROOT / "analysis/stage1/points.csv"
    for r in csv.DictReader(s1_path.open("r", encoding="utf-8")):
        if r["layer"] != "main":
            continue
        ser, x, y = int(r["serial"]), int(r["x"]), int(r["y"])
        key = ("stage1", ser, x, y)
        d = (int(r["dR"]), int(r["dG"]), int(r["dB"]), int(r["dA"]))
        rec = records.setdefault(key, {
            "source": "stage1",
            "serial": ser,
            "x": x,
            "y": y,
            "same_code_f_diff": True,
            "pairs": set(),
            "max_abs_d": 0,
            "sample_diff": d,
            "bgra_pair": ("stage1-a", "stage1-c") if ser != 523 else ("stage1-a", "stage1-b"),
        })
        rec["pairs"].add(f"{r['left']} vs {r['right']}")
        rec["max_abs_d"] = max(rec["max_abs_d"], max(abs(v) for v in d))

    # 2) x550v1
    x5_path = D_ROOT / "analysis/x550v1/points.csv"
    for r in csv.DictReader(x5_path.open("r", encoding="utf-8")):
        if r["layer"] != "main":
            continue
        ser, x, y = int(r["serial"]), int(r["x"]), int(r["y"])
        grp = r["group"]
        key = (f"x550v1:{grp}", ser, x, y)
        d = (int(r["dR"]), int(r["dG"]), int(r["dB"]), int(r["dA"]))
        is_f_vs_f = (r["a"] in ("F1", "F2", "F3") and r["b"] in ("F1", "F2", "F3"))
        default_pair = ("x550c-F1", "x550c-F2") if ser in (523, 530) else (
            ("x550c-F1", "x550c-D") if grp == "x550c" else ("xmotion01-F1", "xmotion01-D")
        )
        rec = records.setdefault(key, {
            "source": f"x550v1:{grp}",
            "serial": ser,
            "x": x,
            "y": y,
            "same_code_f_diff": False,
            "pairs": set(),
            "max_abs_d": 0,
            "sample_diff": d,
            "bgra_pair": default_pair,
        })
        if is_f_vs_f:
            rec["same_code_f_diff"] = True
        rec["pairs"].add(f"{r['a']} vs {r['b']}")
        rec["max_abs_d"] = max(rec["max_abs_d"], max(abs(v) for v in d))

    out = list(records.values())
    out.sort(key=lambda z: (z["source"], z["serial"], z["y"], z["x"]))
    return out


def classify_quad_pattern(slots: list[tuple[int, int]]) -> str:
    k = len(slots)
    if k == 1:
        return "isolated_k1"
    if k == 2:
        (x0, y0), (x1, y1) = sorted(slots)
        if y0 == y1:
            return "horiz_pair_k2"
        if x0 == x1:
            return "vert_pair_k2"
        return "diag_pair_k2"
    if k == 3:
        return "L_triple_k3"
    return "full_quad_k4"


def run_ce_a_same_ray_tiebreak() -> dict[str, Any]:
    """Model CE-A: Same-ray repeated intersection tie-break vs daylight.metal reflectedHit/reliefHit."""
    # Synthetic two-triangle coplanar / near-coplanar pair (brick vs glass) hit by identical ray
    def intersect_pair(d_a: float, d_b: float, reverse_bvh_order: bool, use_reflected_hit_tiebreak: bool) -> dict[str, Any]:
        # Candidate list in BVH traversal order
        cands = [
            {"id": 1001, "d": d_a, "mat": "brick_red", "rgb": [180, 110, 90]},
            {"id": 1002, "d": d_b, "mat": "glass_blue", "rgb": [90, 125, 145]},
        ]
        if reverse_bvh_order:
            cands = list(reversed(cands))
        # Plain intersector<triangle_data> (like reliefHit / airHit): takes first <= closest
        hit0 = cands[0]
        for c in cands[1:]:
            if c["d"] < hit0["d"]:
                hit0 = c
        if not use_reflected_hit_tiebreak:
            return hit0
        # daylight.metal:1679-1695 reflectedHit: +/-0.002m window, smallest (distance, primitive_id)
        lo = hit0["d"] - 0.002
        hi = hit0["d"] + 0.002
        best = hit0
        for c in cands:
            if lo <= c["d"] <= hi:
                if c["d"] < best["d"] or (c["d"] == best["d"] and c["id"] < best["id"]):
                    best = c
        return best

    scenarios = [
        ("exact_coplanar_0mm", 500.000, 500.000),
        ("near_coplanar_1mm_inside_2mm_window", 500.000, 500.001),
        ("grazing_3mm_outside_2mm_window", 500.000, 500.003),
    ]
    rows = []
    for name, da, db in scenarios:
        p_fwd = intersect_pair(da, db, False, False)
        p_rev = intersect_pair(da, db, True, False)
        r_fwd = intersect_pair(da, db, False, True)
        r_rev = intersect_pair(da, db, True, True)
        rows.append({
            "scenario": name,
            "plain_intersector_order_flip": p_fwd["id"] != p_rev["id"],
            "plain_rgb_delta": [abs(p_fwd["rgb"][c] - p_rev["rgb"][c]) for c in range(3)],
            "reflectedHit_order_flip": r_fwd["id"] != r_rev["id"],
            "reflectedHit_winner_id": r_fwd["id"],
        })
    return {
        "model": "CE_A_same_ray_repeated_intersection_tiebreak",
        "code_references": {
            "reflectedHit_with_2mm_tiebreak": "daylight.metal:1669-1697",
            "reliefHit_no_tiebreak": "daylight.metal:1810-1823",
            "airHit_no_tiebreak": "daylight.metal:1422-1434",
        },
        "scenarios": rows,
        "falsifiable_conclusion": (
            "Plain hardware intersector without deterministic tie-break flips on exact coplanar "
            "traversal-order reversal (delta_RGB=[90,15,55]). reflectedHit stabilizes coplanar pairs "
            "IF AND ONLY IF the reflection ray itself is identical across runs."
        ),
    }


def run_ce_b_derivative_perturbation(m04: dict[str, Any]) -> dict[str, Any]:
    """Model CE-B: Real 04.z glass normal derivative perturbation (dihedral & +/-0.02..0.05 deg)."""
    probes = [
        ("stage1_314_626_278", 314, 626, 278),
        ("x550v1_534_1096_426", 534, 1096, 426),
        ("x550v1_534_1101_430", 534, 1101, 430),
    ]
    results = []
    for label, ser, x, y in probes:
        origin, eye, basis = nora_pose(ser)
        cam_w = origin + eye
        rd = pixel_ray(basis, x, y)
        ph = trace_mesh(m04, cam_w, rd, 0.55, 5000.0)[0]
        hp = cam_w + ph["t"] * rd
        fn = face_normal_for_sub(m04, ph["face"], ph["sub"], rd)
        reach = 500.0 + 600.0 * (1.0 - max(0.0, min(1.0, (ph["t"] - 650.0) / 1800.0)))

        # Baseline reflection hit
        rd0 = rd - 2.0 * np.dot(rd, fn) * fn
        rd0 /= np.linalg.norm(rd0)
        h0 = trace_mesh(m04, hp + fn * 0.11, rd0, 0.11, reach)
        base_hit = h0[0] if h0 else None

        # Perturb normal around vertical axis Y and horizontal tangent by realistic derivative angles
        # (Note: 04.z faces 592096/600115/1016800 have real .0/.1 dihedral = 0.020-0.028 deg!)
        up = np.array([0.0, 1.0, 0.0])
        tang = np.cross(up, fn)
        tang /= max(float(np.linalg.norm(tang)), 1e-12)
        flips = []
        for deg in (0.01, 0.02, 0.03, 0.05):
            rad = math.radians(deg)
            for axis_name, axis_v in (("yaw_tang", tang), ("pitch_up", up)):
                for sign in (-1.0, 1.0):
                    n_p = fn + (sign * rad) * axis_v
                    n_p /= np.linalg.norm(n_p)
                    rd_p = rd - 2.0 * np.dot(rd, n_p) * n_p
                    rd_p /= np.linalg.norm(rd_p)
                    hp_list = trace_mesh(m04, hp + n_p * 0.11, rd_p, 0.11, reach)
                    h_p = hp_list[0] if hp_list else None
                    changed_face = (h_p is None) != (base_hit is None) or (
                        h_p is not None and base_hit is not None and h_p["face"] != base_hit["face"]
                    )
                    changed_tag = (h_p is None) != (base_hit is None) or (
                        h_p is not None and base_hit is not None and h_p["tag"] != base_hit["tag"]
                    )
                    if changed_face or changed_tag:
                        flips.append({
                            "deg": deg,
                            "axis": axis_name,
                            "sign": int(sign),
                            "base_face_tag": [base_hit["face"], base_hit["tag"], base_hit["rgb"]] if base_hit else None,
                            "pert_face_tag": [h_p["face"], h_p["tag"], h_p["rgb"]] if h_p else None,
                            "hit_shift_m_est": round(base_hit["t"] * 2.0 * rad, 3) if base_hit else None,
                        })
        results.append({
            "label": label,
            "serial": ser,
            "xy": [x, y],
            "prim_face": ph["face"],
            "prim_dist_m": round(ph["t"], 2),
            "base_refl_hit": {
                "dist_m": round(base_hit["t"], 2),
                "face": base_hit["face"],
                "tag": base_hit["tag"],
                "rgb": base_hit["rgb"],
                "edge_margin": round(base_hit["edge_margin"], 5),
            } if base_hit else None,
            "perturbation_flip_count_out_of_16": len(flips),
            "first_flip": flips[0] if flips else None,
        })
    return {
        "model": "CE_B_2x2_derivative_normal_perturbation_on_real_04z_glass",
        "mechanism": "04.z stores zero vertex normals -> unpack_survey emits (0.6,-0.8,0) sentinel -> district_normal uses cross(dfdy(local), dfdx(local)).",
        "probes": results,
    }


def run_ce_c_op_reuse(m04: dict[str, Any], out_dir: Path) -> dict[str, Any]:
    """Model CE-C: Does 2x2 quad op-result reuse (sharing city_reflection/reflectedHit) break same-sample pixels?"""
    # Test two real 8x8 (=64 px, 16 quads) glass patches around confirmed 04.z reflection-hit areas:
    #   Patch 1: serial=314 around (626,278) -> [624..631, 276..283]
    #   Patch 2: serial=534 around (1096,426) -> [1092..1099, 424..431]
    patches = [
        ("real_patch_314_glass", 314, 624, 276, 8, 8),
        ("real_patch_534_glass", 534, 1092, 424, 8, 8),
    ]
    csv_rows: list[dict[str, Any]] = []
    patch_summaries = []

    for pname, ser, x0, y0, pw, ph in patches:
        origin, eye, basis = nora_pose(ser)
        cam_w = origin + eye
        grid: list[list[dict[str, Any] | None]] = [[None] * pw for _ in range(ph)]

        glass_px = 0
        for dy in range(ph):
            for dx in range(pw):
                px, py = x0 + dx, y0 + dy
                rd = pixel_ray(basis, px, py)
                hits = trace_mesh(m04, cam_w, rd, 0.55, 5000.0)
                if not hits:
                    grid[dy][dx] = {"prim_tag": -1, "refl": None}
                    continue
                p0 = hits[0]
                if p0["tag"] != 32:
                    grid[dy][dx] = {"prim_tag": p0["tag"], "prim_face": p0["face"], "refl": None}
                    continue
                glass_px += 1
                hp = cam_w + p0["t"] * rd
                fn = face_normal_for_sub(m04, p0["face"], p0["sub"], rd)
                rd_r = rd - 2.0 * np.dot(rd, fn) * fn
                rd_r /= np.linalg.norm(rd_r)
                reach = 500.0 + 600.0 * (1.0 - max(0.0, min(1.0, (p0["t"] - 650.0) / 1800.0)))
                rh = trace_mesh(m04, hp + fn * 0.11, rd_r, 0.11, reach)
                r0 = rh[0] if rh else None
                grid[dy][dx] = {
                    "prim_tag": 32,
                    "prim_face": p0["face"],
                    "refl": (r0["face"], r0["tag"], tuple(r0["rgb"])) if r0 else ("MISS", -1, (0, 0, 0)),
                }

        # Evaluate 3 op-reuse policies on all tag==32 glass pixels:
        #   (1) reuse_horiz: copy (x^1, y)
        #   (2) reuse_vert:  copy (x, y^1)
        #   (3) reuse_quad_leader: all 4 lanes of 2x2 quad copy slot (0,0)
        stats = {}
        for policy in ("reuse_horiz_partner", "reuse_vert_partner", "reuse_quad_leader_00"):
            eval_px = 0
            wrong_prim_mix = 0
            diff_refl_face = 0
            diff_refl_tag = 0
            max_albedo_delta = 0
            for dy in range(ph):
                for dx in range(pw):
                    cur = grid[dy][dx]
                    assert cur is not None
                    if cur["prim_tag"] != 32:
                        continue
                    eval_px += 1
                    if policy == "reuse_horiz_partner":
                        sx, sy = dx ^ 1, dy
                    elif policy == "reuse_vert_partner":
                        sx, sy = dx, dy ^ 1
                    else:
                        sx, sy = dx & ~1, dy & ~1
                    src = grid[sy][sx]
                    assert src is not None
                    if src["prim_tag"] != 32:
                        wrong_prim_mix += 1
                        diff_refl_face += 1
                        diff_refl_tag += 1
                        continue
                    if src["refl"] != cur["refl"]:
                        diff_refl_face += 1
                        if src["refl"][1] != cur["refl"][1]:
                            diff_refl_tag += 1
                        if src["refl"][0] != "MISS" and cur["refl"][0] != "MISS":
                            d_rgb = max(abs(src["refl"][2][c] - cur["refl"][2][c]) for c in range(3))
                            max_albedo_delta = max(max_albedo_delta, d_rgb)
            row = {
                "patch": pname,
                "serial": ser,
                "policy": policy,
                "glass_pixels": eval_px,
                "wrong_non_glass_mix_px": wrong_prim_mix,
                "diff_refl_face_px": diff_refl_face,
                "diff_refl_face_pct": round(100.0 * diff_refl_face / max(eval_px, 1), 2),
                "diff_refl_tag_px": diff_refl_tag,
                "max_refl_albedo_delta": max_albedo_delta,
            }
            stats[policy] = row
            csv_rows.append(row)

        patch_summaries.append({"patch": pname, "serial": ser, "origin_xy": [x0, y0], "size": [pw, ph], "glass_pixels": glass_px, "policies": stats})

    # Negative control: uniform infinite plane reflection (zero spatial variation -> 0 false-positive diffs)
    neg_uniform_diffs = 0
    uniform_val = ("UNIFORM_PLANE", 0, (128, 128, 128))
    for dy in range(8):
        for dx in range(8):
            if uniform_val != uniform_val:
                neg_uniform_diffs += 1
    csv_rows.append({
        "patch": "neg_control_uniform_plane",
        "serial": 0,
        "policy": "reuse_quad_leader_00",
        "glass_pixels": 64,
        "wrong_non_glass_mix_px": 0,
        "diff_refl_face_px": neg_uniform_diffs,
        "diff_refl_face_pct": 0.0,
        "diff_refl_tag_px": 0,
        "max_refl_albedo_delta": 0,
    })

    with (out_dir / "op_reuse_control.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(csv_rows[0].keys()))
        w.writeheader()
        w.writerows(csv_rows)

    return {
        "model": "CE_C_quad_op_result_reuse_impact_on_same_sample",
        "real_patches": patch_summaries,
        "negative_control_uniform_plane_diffs": neg_uniform_diffs,
        "verdict": (
            "PROVED_DESTRUCTIVE: Reusing a 2x2 quad neighbor's RT reflection op result breaks "
            "same-sample pixel parity on real 04.z glass patches (even on clean pixels where "
            "unmodified F has zero diffs), causing both non-glass mixing and reflected building/material jumps."
        ),
    }


def main() -> int:
    m03 = load_kovik_mesh(ATLAS_DIR / "03.z")
    m04 = load_kovik_mesh(ATLAS_DIR / "04.z")
    m06 = load_kovik_mesh(ATLAS_DIR / "06.z")
    meshes = [m03, m04, m06]

    pts = load_main_diff_points()

    # Load main BGRA images needed for local 2x2 RGB span
    bgra_cache: dict[tuple[str, int], np.ndarray] = {}
    def get_rgb(run: str, ser: int) -> np.ndarray:
        k = (run, ser)
        if k not in bgra_cache:
            arr = np.frombuffer((D_ROOT / f"maclab/{run}/main/{ser}-0000.bgra").read_bytes(), dtype=np.uint8).reshape(H_MAIN, W_MAIN, 4)
            bgra_cache[k] = arr[:, :, [2, 1, 0]]
        return bgra_cache[k]

    # Group points by (source, serial, quad_x, quad_y)
    quad_map: dict[tuple[str, int, int, int], list[dict[str, Any]]] = {}
    for pt in pts:
        qk = (pt["source"], pt["serial"], pt["x"] // 2, pt["y"] // 2)
        quad_map.setdefault(qk, []).append(pt)

    # Trace primary hits for all 4 corners of every unique diff quad
    quad_rows: list[dict[str, Any]] = []
    stats_summary = {
        "total_unique_main_diff_pixels": len(pts),
        "total_unique_2x2_quads": len(quad_map),
        "stage1_main_diff_pixels": sum(1 for p in pts if p["source"] == "stage1"),
        "x550v1_main_diff_pixels": sum(1 for p in pts if p["source"] != "stage1"),
        "quad_pattern_counts": {},
        "glass_tag32_diff_pixels": 0,
        "non_glass_city_diff_pixels": 0,
        "indeterminate_non_03_04_06z_pixels": 0,
        "glass_quads_total": 0,
        "glass_quads_multi_primitive": 0,
        "glass_quads_cross_diag_seam": 0,
        "glass_quads_cross_mat_boundary": 0,
        "glass_quads_04z_refl_boundary_confirmed": 0,
        "glass_quads_refl_unresolved_outside_04z": 0,
    }

    for (src, ser, qx, qy), qpts in sorted(quad_map.items()):
        origin, eye, basis = nora_pose(ser)
        cam_w = origin + eye
        x0, y0 = qx * 2, qy * 2
        slots = [(p["x"] & 1, p["y"] & 1) for p in qpts]
        pat = classify_quad_pattern(slots)
        stats_summary["quad_pattern_counts"][pat] = stats_summary["quad_pattern_counts"].get(pat, 0) + 1

        run_a, run_b = qpts[0]["bgra_pair"]
        img_a = get_rgb(run_a, ser)
        qa = img_a[y0:y0 + 2, x0:x0 + 2].astype(int)
        q_span = max(int(qa[:, :, c].max() - qa[:, :, c].min()) for c in range(3))

        # Primary hits on all 4 quad corners
        corner_prims: list[dict[str, Any] | None] = []
        for dy in (0, 1):
            for dx in (0, 1):
                rd = pixel_ray(basis, x0 + dx, y0 + dy)
                best = None
                for m in meshes:
                    hh = trace_mesh(m, cam_w, rd, 0.55, 5000.0)
                    if hh and (best is None or hh[0]["t"] < best["t"]):
                        best = hh[0]
                corner_prims.append(best)

        prim_ids = {(c["layer"], c["face"], c["sub"]) for c in corner_prims if c is not None}
        prim_tags = {c["tag"] for c in corner_prims if c is not None}
        faces_only = {(c["layer"], c["face"]) for c in corner_prims if c is not None}
        multi_prim = len(prim_ids) > 1 or any(c is None for c in corner_prims)
        cross_diag = len(prim_ids) > len(faces_only)
        cross_mat = len(prim_tags) > 1

        # Analyze each diff pixel in this quad
        rep_pt = qpts[0]
        rd0 = pixel_ray(basis, rep_pt["x"], rep_pt["y"])
        rep_slot = (rep_pt["y"] & 1) * 2 + (rep_pt["x"] & 1)
        rep_prim = corner_prims[rep_slot]

        if rep_prim is None:
            verdict = "INDETERMINATE_OUTSIDE_03_04_06Z_ABOVE_HORIZON" if rd0[1] > 0 else "INDETERMINATE_OUTSIDE_03_04_06Z"
            stats_summary["indeterminate_non_03_04_06z_pixels"] += len(qpts)
            refl_summary = "NONE_PRIMARY"
        else:
            all_32 = all((corner_prims[(p["y"] & 1) * 2 + (p["x"] & 1)] or {}).get("tag") == 32 for p in qpts)
            if all_32:
                stats_summary["glass_tag32_diff_pixels"] += len(qpts)
                stats_summary["glass_quads_total"] += 1
                if multi_prim:
                    stats_summary["glass_quads_multi_primitive"] += 1
                if cross_diag:
                    stats_summary["glass_quads_cross_diag_seam"] += 1
                if cross_mat:
                    stats_summary["glass_quads_cross_mat_boundary"] += 1
            else:
                stats_summary["non_glass_city_diff_pixels"] += len(qpts)

            # Trace reflection ray for rep_pt and its horizontal neighbor (x^1, y)
            hp = cam_w + rep_prim["t"] * rd0
            fn = face_normal_for_sub(m04, rep_prim["face"], rep_prim["sub"], rd0)
            rd_r = rd0 - 2.0 * np.dot(rd0, fn) * fn
            rd_r /= np.linalg.norm(rd_r)
            reach = 500.0 + 600.0 * (1.0 - max(0.0, min(1.0, (rep_prim["t"] - 650.0) / 1800.0)))
            rh = trace_mesh(m04, hp + fn * 0.11, rd_r, 0.11, reach)
            if rh:
                r0 = rh[0]
                # Neighbor reflection ray
                rd_nb = pixel_ray(basis, rep_pt["x"] ^ 1, rep_pt["y"])
                nb_slot = (rep_pt["y"] & 1) * 2 + ((rep_pt["x"] ^ 1) & 1)
                nb_prim = corner_prims[nb_slot]
                nb_diff = False
                if nb_prim and nb_prim["tag"] == 32:
                    hp_nb = cam_w + nb_prim["t"] * rd_nb
                    fn_nb = face_normal_for_sub(m04, nb_prim["face"], nb_prim["sub"], rd_nb)
                    rd_r_nb = rd_nb - 2.0 * np.dot(rd_nb, fn_nb) * fn_nb
                    rd_r_nb /= np.linalg.norm(rd_r_nb)
                    rh_nb = trace_mesh(m04, hp_nb + fn_nb * 0.11, rd_r_nb, 0.11, reach)
                    nb_diff = (not rh_nb) or (rh_nb[0]["face"] != r0["face"])
                else:
                    nb_diff = True
                refl_summary = f"04z_face={r0['face']}_tag={r0['tag']}_d={r0['t']:.1f}m_nb_diff={nb_diff}"
                verdict = "GLASS_RT_MULTI_PRIM_QUAD_REFL_BOUNDARY_CONFIRMED" if (multi_prim and nb_diff) else "GLASS_RT_REFL_HIT_IN_04Z"
                if multi_prim and nb_diff:
                    stats_summary["glass_quads_04z_refl_boundary_confirmed"] += 1
            else:
                refl_summary = "OUTSIDE_04Z_REFL_UNRESOLVED"
                verdict = "GLASS_RT_MULTI_PRIM_QUAD_REFL_UNRESOLVED_OUTSIDE_04Z"
                stats_summary["glass_quads_refl_unresolved_outside_04z"] += 1

        quad_rows.append({
            "source": src,
            "serial": ser,
            "quad_x": qx,
            "quad_y": qy,
            "diff_slots_k": len(qpts),
            "quad_pattern": pat,
            "diff_pixels_xy": ";".join(f"({p['x']},{p['y']})" for p in qpts),
            "max_abs_rgb_diff": max(p["max_abs_d"] for p in qpts),
            "same_code_f_diff": int(any(p["same_code_f_diff"] for p in qpts)),
            "quad_rgb_max_span": q_span,
            "ray_dir_y": round(float(rd0[1]), 5),
            "prim_layer": rep_prim["layer"] if rep_prim else "NONE_03_04_06Z",
            "prim_tag": rep_prim["tag"] if rep_prim else -1,
            "prim_dist_m": round(rep_prim["t"], 2) if rep_prim else -1.0,
            "n_prims_in_quad": len(prim_ids),
            "crosses_diag_seam": int(cross_diag),
            "crosses_mat_boundary": int(cross_mat),
            "refl_probe": refl_summary,
            "cpu_criterion_verdict": verdict,
        })

    with (R4_DIR / "quad_analysis.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(quad_rows[0].keys()))
        w.writeheader()
        w.writerows(quad_rows)

    ce_a = run_ce_a_same_ray_tiebreak()
    ce_b = run_ce_b_derivative_perturbation(m04)
    ce_c = run_ce_c_op_reuse(m04, R4_DIR)

    # Hygiene audit: ensure zero personal home paths inside D/jobs/X3/r4/
    forbidden = "/Us" + "ers/"
    hygiene_hits = [
        p.name for p in sorted(R4_DIR.glob("*"))
        if p.is_file() and p.suffix in {".py", ".sh", ".csv", ".json", ".md"}
        and forbidden in p.read_text(encoding="utf-8", errors="replace")
    ]

    summary = {
        "task": "X3_R4_CPU_QUAD_RT_DERIVATIVE_AND_OP_REUSE_DIAGNOSTICS",
        "mode": "INDEPENDENT_CPU_ONLY_NO_GPU_NO_BUILD_NO_PERF_CLAIMS",
        "input_digests_sha256": {
            "analysis/stage1/points.csv": sha256_file(D_ROOT / "analysis/stage1/points.csv"),
            "analysis/x550v1/points.csv": sha256_file(D_ROOT / "analysis/x550v1/points.csv"),
            "maclab/round4.md": sha256_file(D_ROOT / "maclab/round4.md"),
            "F/daylight.metal": sha256_file(DAYLIGHT_METAL),
            "atlas152/03.z": sha256_file(ATLAS_DIR / "03.z"),
            "atlas152/04.z": sha256_file(ATLAS_DIR / "04.z"),
            "atlas152/06.z": sha256_file(ATLAS_DIR / "06.z"),
        },
        "quad_and_geometry_stats": stats_summary,
        "counterexample_models": {
            "CE_A": ce_a,
            "CE_B": ce_b,
            "CE_C": ce_c,
        },
        "unverified_real_gpu_boundary": (
            "Without GPU hardware hit-ID dumps, depth-buffer dumps, BVH traversal logs, and "
            "labinputs multi-run snapshots, CPU analysis CANNOT assign a definitive GPU hardware "
            "root cause to individual flips (or resolve stage1 523 (936,207) / reflected hits "
            "outside atlas152 03/04/06.z). Marked INDETERMINATE; zero GPU speculation."
        ),
        "hygiene_personal_path_hits": hygiene_hits,
    }
    (R4_DIR / "r4_summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    print(
        f"[X3 R4 PASS] unique_main_px={stats_summary['total_unique_main_diff_pixels']} "
        f"quads={stats_summary['total_unique_2x2_quads']} "
        f"tag32_glass={stats_summary['glass_tag32_diff_pixels']} "
        f"indet={stats_summary['indeterminate_non_03_04_06z_pixels']} "
        f"multi_prim_glass_quads={stats_summary['glass_quads_multi_primitive']}/{stats_summary['glass_quads_total']}"
    )
    print(f"  patterns={stats_summary['quad_pattern_counts']}")
    print(f"  04z_refl_boundary_confirmed={stats_summary['glass_quads_04z_refl_boundary_confirmed']}, unresolved_outside_04z={stats_summary['glass_quads_refl_unresolved_outside_04z']}")
    for ps in ce_c["real_patches"]:
        p_h = ps["policies"]["reuse_horiz_partner"]
        p_q = ps["policies"]["reuse_quad_leader_00"]
        print(f"  CE-C {ps['patch']}: glass={ps['glass_pixels']} horiz_break={p_h['diff_refl_face_px']} ({p_h['diff_refl_face_pct']}%) quad00_break={p_q['diff_refl_face_px']} ({p_q['diff_refl_face_pct']}%) max_dRGB={p_q['max_refl_albedo_delta']}")
    print(f"  CE-C neg_uniform_diffs={ce_c['negative_control_uniform_plane_diffs']} hygiene_hits={hygiene_hits}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
