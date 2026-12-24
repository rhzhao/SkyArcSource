#!/usr/bin/env python3
"""
A3 Independent Material Semantics & Capability Verifier (Offline CPU).

Provides a frozen-F-pinned, independent semantic and capability verification oracle for:
  - Plan A (甲: architectural style / material-family routing),
  - Plan B (乙: page actual material-capability routing),
  - N01 (water_31 dual-predicate isolation: daylight.metal:2909 & 5056),
  - N02 / flat-id / L0 deployment invariants,
  - E2 read-only recomputation of O/jobs/D1/{pages,materials,parent,whole}.csv and H/coverage.csv.

Run with: TMPDIR=<A3>/tmp python3 -B material_semantics_checker.py --out-dir <A3>
"""

from __future__ import annotations

import argparse
import collections
import csv
import hashlib
import json
import math
import pathlib
import statistics
import struct
from dataclasses import dataclass, asdict
from typing import Any

FROZEN_F_DIR = pathlib.Path(
    "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/work/f230/graphics/src/apple/bench219/F"
)
D1_DIR = pathlib.Path("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/jobs/D1")
H_COVERAGE_CSV = pathlib.Path(
    "/Volumes/SkyArcStorage/SideChat/2026-12-21-GPU230/coverage.csv"
)

# ---------------------------------------------------------------------------
# Exact IEEE-754 float32 helpers
# ---------------------------------------------------------------------------

def f32(x: float) -> float:
    return struct.unpack("<f", struct.pack("<f", float(x)))[0]


def f32_hex(x: float) -> str:
    return f"{struct.unpack('<I', struct.pack('<f', f32(x)))[0]:08x}"


def f32_next_down(x: float) -> float:
    xv = f32(x)
    if math.isnan(xv) or xv == -math.inf:
        return xv
    if xv == 0.0:
        return struct.unpack("<f", struct.pack("<I", 0x80000001))[0]
    bits = struct.unpack("<I", struct.pack("<f", xv))[0]
    bits = (bits - 1) if xv > 0.0 else (bits + 1)
    return struct.unpack("<f", struct.pack("<I", bits))[0]


def f32_next_up(x: float) -> float:
    xv = f32(x)
    if math.isnan(xv) or xv == math.inf:
        return xv
    if xv == 0.0:
        return struct.unpack("<f", struct.pack("<I", 0x00000001))[0]
    bits = struct.unpack("<I", struct.pack("<f", xv))[0]
    bits = (bits + 1) if xv > 0.0 else (bits - 1)
    return struct.unpack("<f", struct.pack("<I", bits))[0]


def f32_rint(x: float) -> float:
    xv = f32(x)
    if not math.isfinite(xv):
        return xv
    r = float(round(xv))
    return math.copysign(0.0, xv) if r == 0.0 else f32(r)


# ---------------------------------------------------------------------------
# Frozen-F canonical capability & dispatch semantics (daylight & clear_dusk)
# ---------------------------------------------------------------------------

ALL_CAPABILITIES: tuple[str, ...] = (
    "CAP_FOUNTAIN_51_52",         # paint.w == 51 || 52 (exact raw f32)
    "CAP_EMISSIVE_47_53",         # paint.w == 47 || 53 (exact raw f32)
    "CAP_SOFT_49",                # paint.w == 49 (exact raw f32)
    "CAP_METAL_TRIM_33_34_35",    # paint.w == 33 || 34 || 35 (exact raw f32)
    "CAP_WALL_FINISH_38_45_64",   # (38<=w<=45) || rint(w)==64 -> wall_finish((rint==64)?39:w)
    "CAP_KOVIK_54_60",            # 54 <= rint(w) <= 60 (NOTE: 59 calls facade_glass -> RT!)
    "CAP_FACADE_GLASS_DIRECT",    # rint(w) in {32, 37, 63} -> facade_glass -> RT
    "CAP_FACADE_GLASS_INDIRECT",  # indirect callers of facade_glass: kovik 59, paving 1,2,4,5
    "CAP_WATER_31_RINT_2909",     # district_paving:2909 rint(a_8.w) == 31 -> water_radiance -> RT
    "CAP_WATER_31_EXACT_5056",    # f1_forward:5056 / landscape:6360 s_22.paint.w == 31 -> complete=true
    "CAP_STREET_CONTACT",         # (24<=w<=28) || w==46 || w==48
    "CAP_PAVING_WINDOWS_1_5",     # 1 <= rint(w) <= 5 && abs(n.y) < 0.58 (sub-pred (w-k_6)>0.3125)
    "CAP_DISTRICT_PAVING_BASE",   # all other district_paving branches (0, 6..30, 50, 61, 62, 65..67, etc.)
)

# Known integer material IDs in frozen F (explicitly categorized; unknown IDs -> mandatory fallback to F)
KNOWN_MATERIAL_IDS: set[int] = (
    {0}
    | set(range(1, 36))
    | {37}
    | set(range(38, 68))
)


def classify_f1_forward(w: float, ny: float = 0.0) -> dict[str, Any]:
    """Exact branch & capability classifier for f1_forward (daylight.metal:4908-5062)."""
    wv = f32(w)
    nyv = f32(ny)
    m = f32_rint(wv)
    if wv >= f32(47.0) and wv <= f32(53.0):
        if wv == f32(51.0):
            return {"branch": "water_51", "caps": {"CAP_FOUNTAIN_51_52"}, "complete": True, "rt": False}
        if wv == f32(52.0):
            return {"branch": "water_52", "caps": {"CAP_FOUNTAIN_51_52"}, "complete": True, "rt": False}
        if wv == f32(47.0) or wv == f32(53.0):
            return {"branch": "emissive_47_53", "caps": {"CAP_EMISSIVE_47_53"}, "complete": True, "rt": False}
        if wv == f32(49.0):
            return {"branch": "soft_49", "caps": {"CAP_SOFT_49"}, "complete": True, "rt": False}
    if m >= f32(32.0):
        if wv == f32(33.0) or wv == f32(34.0) or wv == f32(35.0):
            b = "metal_33" if wv == f32(33.0) else ("trim_35" if wv == f32(35.0) else "trim_34")
            return {"branch": b, "caps": {"CAP_METAL_TRIM_33_34_35"}, "complete": True, "rt": False}
        if (wv >= f32(38.0) and wv <= f32(45.0)) or m == f32(64.0):
            k2 = f32(39.0) if m == f32(64.0) else wv
            sub = _wall_subbranch_id(k2, m == f32(64.0))
            return {"branch": f"wall:{sub}", "caps": {"CAP_WALL_FINISH_38_45_64"}, "complete": True, "rt": False}
        if m >= f32(54.0) and m <= f32(60.0):
            caps = {"CAP_KOVIK_54_60"}
            rt = False
            if m == f32(59.0):
                caps.add("CAP_FACADE_GLASS_INDIRECT")
                rt = True
            return {"branch": f"kovik_{int(m)}", "caps": caps, "complete": True, "rt": rt}
        if m == f32(32.0) or m == f32(37.0) or m == f32(63.0):
            return {
                "branch": f"facade_glass_{int(m)}",
                "caps": {"CAP_FACADE_GLASS_DIRECT"},
                "complete": True,
                "rt": True,
            }
    return _classify_district_paving_tail(wv, m, nyv)


def classify_landscape_original(w: float, ny: float = 0.0) -> dict[str, Any]:
    """Exact branch & capability classifier for landscape() (daylight.metal:6220-6370, used by facade_clip_fs/land_fs)."""
    wv = f32(w)
    nyv = f32(ny)
    if wv == f32(51.0):
        return {"branch": "water_51", "caps": {"CAP_FOUNTAIN_51_52"}, "complete": True, "rt": False}
    if wv == f32(52.0):
        return {"branch": "water_52", "caps": {"CAP_FOUNTAIN_51_52"}, "complete": True, "rt": False}
    if wv == f32(47.0) or wv == f32(53.0):
        return {"branch": "emissive_47_53", "caps": {"CAP_EMISSIVE_47_53"}, "complete": True, "rt": False}
    if wv == f32(49.0):
        return {"branch": "soft_49", "caps": {"CAP_SOFT_49"}, "complete": True, "rt": False}
    m = f32_rint(wv)
    if m >= f32(54.0) and m <= f32(60.0):
        caps = {"CAP_KOVIK_54_60"}
        rt = False
        if m == f32(59.0):
            caps.add("CAP_FACADE_GLASS_INDIRECT")
            rt = True
        return {"branch": f"kovik_{int(m)}", "caps": caps, "complete": True, "rt": rt}
    if m == f32(32.0) or m == f32(37.0) or m == f32(63.0):
        return {
            "branch": f"facade_glass_{int(m)}",
            "caps": {"CAP_FACADE_GLASS_DIRECT"},
            "complete": True,
            "rt": True,
        }
    if (wv >= f32(38.0) and wv <= f32(45.0)) or m == f32(64.0):
        k2 = f32(39.0) if m == f32(64.0) else wv
        sub = _wall_subbranch_id(k2, m == f32(64.0))
        return {"branch": f"wall:{sub}", "caps": {"CAP_WALL_FINISH_38_45_64"}, "complete": True, "rt": False}
    if wv == f32(33.0) or wv == f32(34.0) or wv == f32(35.0):
        b = "metal_33" if wv == f32(33.0) else ("trim_35" if wv == f32(35.0) else "trim_34")
        return {"branch": b, "caps": {"CAP_METAL_TRIM_33_34_35"}, "complete": True, "rt": False}
    return _classify_district_paving_tail(wv, m, nyv)


def _wall_subbranch_id(k2: float, from_64: bool) -> str:
    if k2 == f32(43.0):
        return "wood_43"
    if k2 == f32(44.0):
        return "wood_44"
    if k2 == f32(45.0):
        return "metal_45"
    if k2 == f32(42.0):
        return "louver_42"
    if k2 == f32(39.0):
        return "brick_39_from_64" if from_64 else "brick_39"
    if k2 == f32(40.0):
        return "brick_40"
    if k2 == f32(41.0):
        return "brick_41"
    if k2 == f32(38.0):
        return "brick_38"
    return "brick_default_fallback"


def _classify_district_paving_tail(wv: float, m: float, nyv: float) -> dict[str, Any]:
    caps: set[str] = {"CAP_DISTRICT_PAVING_BASE"}
    rt = False
    if m == f32(50.0):
        paving_b = "paving_50_turf"
    elif m == f32(66.0) or m == f32(65.0):
        paving_b = f"paving_{int(m)}_stone"
    elif m == f32(67.0):
        paving_b = "paving_67_brick"
    elif m == f32(48.0):
        paving_b = "paving_48_asphalt"
    elif m == f32(46.0):
        paving_b = "paving_46_plaza"
    elif m >= f32(24.0) and m <= f32(28.0):
        paving_b = f"paving_road_{int(m)}"
    elif m == f32(31.0):
        paving_b = "paving_31_water_radiance"
        caps.add("CAP_WATER_31_RINT_2909")
        rt = True
    elif m >= f32(1.0) and m <= f32(5.0) and abs(nyv) < f32(0.58):
        paving_b = f"paving_window_{int(m)}"
        caps.add("CAP_PAVING_WINDOWS_1_5")
        if f32(wv - m) <= f32(0.3125) and m != f32(3.0):
            caps.add("CAP_FACADE_GLASS_INDIRECT")
            rt = True
    elif m in {f32(6.0), f32(12.0), f32(11.0), f32(7.0), f32(19.0)}:
        paving_b = f"paving_slab_{int(m)}"
    elif m == f32(23.0):
        paving_b = "paving_23"
    elif m in {f32(13.0), f32(20.0), f32(21.0)}:
        paving_b = f"paving_glow_{int(m)}"
    elif m in {f32(14.0), f32(18.0), f32(22.0)}:
        paving_b = f"paving_louver_{int(m)}"
    elif m in {f32(30.0), f32(9.0), f32(16.0)}:
        paving_b = f"paving_mottled_{int(m)}"
    elif m == f32(29.0):
        paving_b = "paving_29"
    else:
        paving_b = "paving_else_fallback"

    street = (wv >= f32(24.0) and wv <= f32(28.0)) or wv == f32(46.0) or wv == f32(48.0)
    if street:
        caps.add("CAP_STREET_CONTACT")

    exact_31 = wv == f32(31.0)
    if exact_31:
        caps.add("CAP_WATER_31_EXACT_5056")

    complete = (m >= f32(1.0) and m <= f32(5.0) and abs(nyv) < f32(0.58)) or exact_31
    return {
        "branch": f"{paving_b}|street={int(street)}|complete={int(complete)}",
        "caps": caps,
        "complete": complete,
        "rt": rt,
    }


def verify_f1_vs_landscape_equivalence() -> dict[str, Any]:
    """Exhaustive ULP boundary equivalence audit between f1_forward and landscape()."""
    probes: set[float] = set()
    for k in range(-256, 257):
        v = f32(k * 0.5)
        probes.update([f32_next_down(v), v, f32_next_up(v)])
    for special in [
        0.0, -0.0, 30.5, 31.0, 31.5, 32.0, 37.5, 38.0, 45.0, 45.5,
        53.9, 60.1, 63.5, 64.0, 64.5, math.inf, -math.inf,
    ]:
        v = f32(special)
        if math.isfinite(v):
            probes.update([f32_next_down(v), v, f32_next_up(v)])
        else:
            probes.add(v)

    tested = 0
    mismatches = []
    for wv in sorted(probes):
        for nyv in [f32(0.0), f32_next_down(f32(0.58)), f32(0.58), f32_next_up(f32(0.58)), f32(-0.58), f32(1.0)]:
            a = classify_f1_forward(wv, nyv)
            b = classify_landscape_original(wv, nyv)
            tested += 1
            if a != b:
                mismatches.append({"w": wv, "w_hex": f32_hex(wv), "ny": nyv, "f1": a, "landscape": b})

    # Also test NaN explicitly
    nan = float("nan")
    a_nan = classify_f1_forward(nan, f32(0.0))
    b_nan = classify_landscape_original(nan, f32(0.0))
    tested += 1
    if a_nan != b_nan:
        mismatches.append({"w": "nan", "f1": a_nan, "landscape": b_nan})

    # Explicitly document dual-predicate split on 31 +/- 1 ULP!
    split_31 = {}
    for label, val in [
        ("31-1ULP", f32_next_down(f32(31.0))),
        ("31", f32(31.0)),
        ("31+1ULP", f32_next_up(f32(31.0))),
    ]:
        res = classify_f1_forward(val, f32(0.0))
        split_31[label] = {
            "raw_f32": val,
            "hex": f32_hex(val),
            "pred_2909_rint_31": "CAP_WATER_31_RINT_2909" in res["caps"],
            "pred_5056_exact_31": "CAP_WATER_31_EXACT_5056" in res["caps"],
            "complete": res["complete"],
            "branch": res["branch"],
        }

    assert len(mismatches) == 0, f"f1_forward vs landscape mismatches: {mismatches[:3]}"
    assert split_31["31-1ULP"]["pred_2909_rint_31"] is True
    assert split_31["31-1ULP"]["pred_5056_exact_31"] is False
    assert split_31["31"]["pred_2909_rint_31"] is True
    assert split_31["31"]["pred_5056_exact_31"] is True
    assert split_31["31+1ULP"]["pred_2909_rint_31"] is True
    assert split_31["31+1ULP"]["pred_5056_exact_31"] is False

    return {
        "probes_tested": tested,
        "mismatches": len(mismatches),
        "dual_predicate_31_ulp_split": split_31,
    }


# ---------------------------------------------------------------------------
# Page / Draw Capability Evaluator & Independent Routing Safety Verifier
# ---------------------------------------------------------------------------

def capabilities_for_material_id_with_ulp(mat_id: int) -> tuple[set[str], bool]:
    """
    Conservative capability union for a uniform-vertex triangle with nominal integer `mat_id`,
    checking exact, -1 ULP, +1 ULP across vertical and horizontal normals.
    Returns (required_caps, is_known_material).
    """
    if mat_id not in KNOWN_MATERIAL_IDS:
        return set(ALL_CAPABILITIES), False
    v = f32(float(mat_id))
    caps: set[str] = set()
    for probe_w in (f32_next_down(v), v, f32_next_up(v)):
        for ny in (f32(0.0), f32(1.0)):
            caps |= classify_f1_forward(probe_w, ny)["caps"]
    return caps, True


@dataclass
class PageSpec:
    page: int
    layer: int
    triangles: int
    mixed_triangles: int
    materials: set[int]
    generation: int
    style_label: str | None = None  # None when archived data lacks traceable style field


@dataclass
class TemplateSpec:
    name: str
    excluded_caps: set[str]
    preserves_raw_paint_w: bool = True
    preserves_index_order: bool = True
    extra_draws: int = 0
    is_fallback_f: bool = False


def verify_route_decision(
    *,
    page: PageSpec,
    template: TemplateSpec,
    expected_generation: int,
    shader_sha_ok: bool,
    pso_ready: bool,
    map_or_preview: bool,
    plan_kind: str,  # "plan_a_style" | "plan_b_capability" | "n01"
    interpolation_bound_proved: bool = True,
    indirect_caller_audited: bool = True,
) -> dict[str, Any]:
    """
    Independent safety proof checking whether routing `page` to `template` is admissible.
    Any unknown material, mixed-vertex triangle, stale generation, unready PSO, map/preview,
    raw paint.w overwrite, or missing capability forces rejection -> fallback to F (or A).
    """
    reasons: list[str] = []

    if map_or_preview:
        if not template.is_fallback_f:
            reasons.append("HARD_GATE_MAP_OR_PREVIEW: experimental template forbidden in map/preview")

    if not shader_sha_ok:
        if not template.is_fallback_f:
            reasons.append("SHADER_SHA_MISMATCH: fallback to F/A required")

    if page.generation != expected_generation:
        if not template.is_fallback_f:
            reasons.append(f"STALE_GENERATION: page.gen={page.generation} != expected={expected_generation}")

    if not pso_ready and not template.is_fallback_f:
        reasons.append("PSO_NOT_READY: async compile pending, must fall back to F")

    if not template.preserves_raw_paint_w:
        reasons.append("RAW_PAINT_W_OVERWRITTEN: forbidden (breaks wall-interior & exact-f32 predicates)")

    if not template.preserves_index_order or template.extra_draws != 0:
        reasons.append("L0_BUDGET_VIOLATION: L0 requires original index order and zero extra draws")

    if plan_kind == "plan_a_style" and page.style_label is None and not template.is_fallback_f:
        reasons.append("MISSING_STYLE_LABEL: archived page lacks traceable style metadata -> insufficient evidence, fallback F")

    # Unknown materials or mixed-vertex triangles
    unknown = sorted(m for m in page.materials if m not in KNOWN_MATERIAL_IDS)
    if unknown and not template.is_fallback_f:
        reasons.append(f"UNKNOWN_MATERIAL_ID: {unknown} -> mandatory fallback to F")

    if page.mixed_triangles > 0 and not template.is_fallback_f:
        reasons.append(
            f"MIXED_VERTEX_TRIANGLES: mixed={page.mixed_triangles} > 0; perspective interpolation can cross arbitrary intermediate IDs"
        )

    # Compute conservative required capabilities across all materials on page
    required_caps: set[str] = set()
    for m in page.materials:
        mc, _ = capabilities_for_material_id_with_ulp(m)
        required_caps |= mc

    # Check dual-predicate coupling for CAP_WATER_31
    ex = template.excluded_caps
    if ("CAP_WATER_31_RINT_2909" in ex) != ("CAP_WATER_31_EXACT_5056" in ex):
        reasons.append(
            "INCOMPLETE_N01_DUAL_PREDICATE: must control BOTH daylight.metal:2909 (rint==31) and 5056 (paint.w==31) under one function constant"
        )

    # Check indirect facade_glass caller consistency
    if "CAP_FACADE_GLASS_DIRECT" in ex and "CAP_FACADE_GLASS_INDIRECT" in required_caps and not indirect_caller_audited:
        reasons.append("UNAUDITED_INDIRECT_FACADE_GLASS_CALLER")

    if ex and not interpolation_bound_proved:
        reasons.append("MISSING_INTERPOLATION_BOUND_PROOF: static page absence alone does not prove hardware unreachability")

    violated_caps = sorted(required_caps & ex)
    if violated_caps:
        reasons.append(f"REACHABLE_CAPABILITY_EXCLUDED: {violated_caps}")

    admitted = len(reasons) == 0
    return {
        "page": page.page,
        "plan_kind": plan_kind,
        "requested_template": template.name,
        "admitted": admitted,
        "effective_route": template.name if admitted else "F_FALLBACK",
        "required_caps": sorted(required_caps),
        "excluded_caps": sorted(ex),
        "violated_caps": violated_caps,
        "reasons": reasons,
    }


# ---------------------------------------------------------------------------
# D1 Archive Independent Recomputation (pages, materials, coverage.csv)
# ---------------------------------------------------------------------------

def analyze_d1_archive(out_dir: pathlib.Path) -> dict[str, Any]:
    # Load materials.csv
    page_mats: dict[int, dict[int, int]] = collections.defaultdict(dict)
    page_layer: dict[int, int] = {}
    with (D1_DIR / "materials.csv").open() as f:
        for r in csv.DictReader(f):
            p = int(r["page"])
            page_layer[p] = int(r["layer"])
            page_mats[p][int(r["material"])] = int(r["triangles"])

    # Load pages.csv (deduplicated by page)
    page_meta: dict[int, dict[str, int]] = {}
    with (D1_DIR / "pages.csv").open() as f:
        for r in csv.DictReader(f):
            p = int(r["page"])
            if p not in page_meta:
                page_meta[p] = {
                    "layer": int(r["layer"]),
                    "width": int(r["width"]),
                    "vertices": int(r["vertices"]),
                    "triangles": int(r["triangles"]),
                    "tiles": int(r["tiles"]),
                    "mixed": int(r["mixed"]),
                }

    assert len(page_meta) == 22
    total_static_tris = sum(v["triangles"] for v in page_meta.values())
    assert total_static_tris == 8366240
    assert all(v["mixed"] == 0 for v in page_meta.values())

    # Build per-page capability inventory
    page_rows = []
    for p in range(1, 23):
        mats = set(page_mats[p].keys())
        assert sum(page_mats[p].values()) == page_meta[p]["triangles"]
        req_caps: set[str] = set()
        unknown = []
        for m in sorted(mats):
            mc, known = capabilities_for_material_id_with_ulp(m)
            req_caps |= mc
            if not known:
                unknown.append(m)
        wall_mats = sorted(m for m in mats if (38 <= m <= 45) or m == 64)
        glass_direct = sorted(m for m in mats if m in {32, 37, 63})
        glass_indirect = sorted(m for m in mats if m in {59, 1, 2, 4, 5})
        kovik_mats = sorted(m for m in mats if 54 <= m <= 60)
        has_31 = 31 in mats
        # Check minimum distance from 31 among all static vertex IDs on this page
        min_dist_to_31 = min(abs(m - 31) for m in mats)
        page_rows.append(
            {
                "page": p,
                "layer": page_meta[p]["layer"],
                "triangles": page_meta[p]["triangles"],
                "mixed": page_meta[p]["mixed"],
                "material_count": len(mats),
                "materials": "|".join(map(str, sorted(mats))),
                "unknown_materials": "|".join(map(str, unknown)),
                "has_31": int(has_31),
                "tris_31": page_mats[p].get(31, 0),
                "min_id_dist_to_31": min_dist_to_31,
                "n01_static_page_eligible": int(not has_31 and page_meta[p]["mixed"] == 0 and min_dist_to_31 >= 1),
                "has_wall_38_45_64": int(bool(wall_mats)),
                "wall_materials": "|".join(map(str, wall_mats)),
                "has_64": int(64 in mats),
                "has_glass_direct_32_37_63": int(bool(glass_direct)),
                "glass_direct_materials": "|".join(map(str, glass_direct)),
                "has_glass_indirect_59_or_1_5": int(bool(glass_indirect)),
                "glass_indirect_materials": "|".join(map(str, glass_indirect)),
                "has_kovik_54_60": int(bool(kovik_mats)),
                "kovik_materials": "|".join(map(str, kovik_mats)),
                "required_caps": "|".join(sorted(req_caps)),
                "archived_style_label": "MISSING_IN_ARCHIVE",
            }
        )

    cap_csv = out_dir / "page_capabilities.csv"
    with cap_csv.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(page_rows[0].keys()), lineterminator="\n")
        w.writeheader()
        w.writerows(page_rows)

    # Independent recomputation of H/coverage.csv
    draws = collections.defaultdict(list)
    with (D1_DIR / "parent.csv").open() as f:
        for r in csv.DictReader(f):
            s0, s1 = int(r["first_index"]), int(r["end_index"])
            assert s0 % 3 == 0 and s1 % 3 == 0 and s1 > s0
            draws[int(r["serial"])].append((int(r["page"]), (s1 - s0) // 3))

    with (D1_DIR / "whole.csv").open() as f:
        whole_rows = list(csv.DictReader(f))
    assert len(whole_rows) == 691

    recomputed_cov = []
    for window, lo, hi in [("old", 7.37, 9.60), ("east", 16.30, 17.30), ("route", 0.0, 1000.0)]:
        pick = [draws[int(r["serial"])] for r in whole_rows if lo <= float(r["t"]) < hi and r["shot"] == "0"]
        for label, exclude in [("without31", {31}), ("without32_37_63", {32, 37, 63})]:
            bad = {p for p, md in page_mats.items() if set(md.keys()) & exclude}
            frames_with_bad = sum(any(p in bad for p, _ in a) for a in pick)
            elig = [n for a in pick for p, n in a if p not in bad]
            trans = [sum((p in bad) != (q in bad) for (p, _), (q, _) in zip(a, a[1:])) for a in pick]
            tot = sum(n for a in pick for _, n in a)
            recomputed_cov.append(
                {
                    "window": window,
                    "frames": str(len(pick)),
                    "test": label,
                    "draws": str(sum(len(a) for a in pick)),
                    "triangles": str(tot),
                    "eligible_d": str(len(elig)),
                    "eligible_t": str(sum(elig)),
                    "eligible_t_pct": str(round(100.0 * sum(elig) / tot, 5)),
                    "pages_with_excluded_value": "|".join(map(str, sorted(bad))),
                    "frames_with_excluded_page": str(frames_with_bad),
                    "transitions_median": str(statistics.median(trans)),
                    "transitions_max": str(max(trans)),
                }
            )

    with H_COVERAGE_CSV.open() as f:
        ref_cov = list(csv.DictReader(f))
    assert recomputed_cov == ref_cov, "Recomputed coverage does not match H/coverage.csv!"

    return {
        "total_pages": 22,
        "total_static_triangles": total_static_tris,
        "all_pages_mixed_zero": True,
        "pages_with_31": [r["page"] for r in page_rows if r["has_31"]],
        "pages_with_64": [r["page"] for r in page_rows if r["has_64"]],
        "pages_with_wall_38_45_64": [r["page"] for r in page_rows if r["has_wall_38_45_64"]],
        "pages_with_glass_indirect_59_or_1_5": [r["page"] for r in page_rows if r["has_glass_indirect_59_or_1_5"]],
        "pages_with_unknown_materials": [r["page"] for r in page_rows if r["unknown_materials"]],
        "coverage_csv_exact_match": True,
        "coverage_rows": recomputed_cov,
        "page_capabilities_csv": str(cap_csv),
    }


# ---------------------------------------------------------------------------
# Mandatory Falsification / Negative Test Suite (Plan A, Plan B, N01, L0)
# ---------------------------------------------------------------------------

def run_falsification_suite(page_mats_map: dict[int, set[int]]) -> list[dict[str, Any]]:
    tests: list[dict[str, Any]] = []

    tpl_f = TemplateSpec(name="F_GENERIC", excluded_caps=set(), is_fallback_f=True)
    tpl_no31 = TemplateSpec(
        name="N01_NO_WATER_31",
        excluded_caps={"CAP_WATER_31_RINT_2909", "CAP_WATER_31_EXACT_5056"},
    )
    tpl_no31_broken_single_pred = TemplateSpec(
        name="N01_BROKEN_ONLY_2909",
        excluded_caps={"CAP_WATER_31_RINT_2909"},  # misses 5056!
    )
    tpl_ordinary_no_glass = TemplateSpec(
        name="ORDINARY_NO_GLASS",
        excluded_caps={"CAP_FACADE_GLASS_DIRECT", "CAP_FACADE_GLASS_INDIRECT"},
    )
    tpl_no_wall = TemplateSpec(
        name="NO_WALL_FINISH",
        excluded_caps={"CAP_WALL_FINISH_38_45_64"},
    )
    tpl_flat_id_overwrite = TemplateSpec(
        name="BROKEN_FLAT_ID_OVERWRITE",
        excluded_caps=set(),
        preserves_raw_paint_w=False,
    )

    def rec(name: str, expected_admitted: bool, res: dict[str, Any]) -> None:
        assert res["admitted"] is expected_admitted, f"Test {name} failed: got {res}"
        tests.append({"test": name, "expected_admitted": expected_admitted, "result": res})

    # T1: Plan B (乙) positive — Page 14 (no 31, mixed==0, matching gen, bound proved) -> admitted to N01_NO_WATER_31
    p14 = PageSpec(page=14, layer=6, triangles=499073, mixed_triangles=0, materials=set(page_mats_map[14]), generation=100)
    rec("T01_plan_b_page14_no31_admit", True, verify_route_decision(
        page=p14, template=tpl_no31, expected_generation=100, shader_sha_ok=True, pso_ready=True,
        map_or_preview=False, plan_kind="n01", interpolation_bound_proved=True,
    ))

    # T2: Plan B (乙) counterexample — Page 19 (contains 96 tris of 31) -> MUST REJECT N01_NO_WATER_31
    p19 = PageSpec(page=19, layer=7, triangles=497520, mixed_triangles=0, materials=set(page_mats_map[19]), generation=100)
    rec("T02_plan_b_page19_has31_reject", False, verify_route_decision(
        page=p19, template=tpl_no31, expected_generation=100, shader_sha_ok=True, pso_ready=True,
        map_or_preview=False, plan_kind="n01", interpolation_bound_proved=True,
    ))

    # T3: Plan B (乙) counterexample — inject 31 into Page 14 keeping original page_id=14 -> MUST REJECT
    p14_inj = PageSpec(page=14, layer=6, triangles=499074, mixed_triangles=0, materials=set(page_mats_map[14]) | {31}, generation=101)
    rec("T03_plan_b_inject31_same_page_id_reject", False, verify_route_decision(
        page=p14_inj, template=tpl_no31, expected_generation=101, shader_sha_ok=True, pso_ready=True,
        map_or_preview=False, plan_kind="n01", interpolation_bound_proved=True,
    ))

    # T4: Plan B (乙) counterexample — late-arriving stale table (gen 100 vs live gen 101) -> MUST REJECT
    rec("T04_plan_b_stale_generation_reject", False, verify_route_decision(
        page=p14, template=tpl_no31, expected_generation=101, shader_sha_ok=True, pso_ready=True,
        map_or_preview=False, plan_kind="n01", interpolation_bound_proved=True,
    ))

    # T5: Plan B (乙) undo — remove injected 31 with incremented gen 102 -> re-admitted
    p14_undo = PageSpec(page=14, layer=6, triangles=499073, mixed_triangles=0, materials=set(page_mats_map[14]), generation=102)
    rec("T05_plan_b_undo_new_generation_admit", True, verify_route_decision(
        page=p14_undo, template=tpl_no31, expected_generation=102, shader_sha_ok=True, pso_ready=True,
        map_or_preview=False, plan_kind="n01", interpolation_bound_proved=True,
    ))

    # T6: Mixed-vertex triangle {30, 32} (no vertex == 31, yet interpolation crosses 31) -> MUST REJECT
    p_mix = PageSpec(page=14, layer=6, triangles=100, mixed_triangles=1, materials={0, 30, 32}, generation=103)
    rec("T06_mixed_triangle_30_32_crosses_31_reject", False, verify_route_decision(
        page=p_mix, template=tpl_no31, expected_generation=103, shader_sha_ok=True, pso_ready=True,
        map_or_preview=False, plan_kind="n01", interpolation_bound_proved=True,
    ))

    # T7: Incomplete N01 (excludes only 2909, forgets 5056) -> MUST REJECT (Carbon M2)
    rec("T07_n01_single_predicate_only_reject", False, verify_route_decision(
        page=p14, template=tpl_no31_broken_single_pred, expected_generation=100, shader_sha_ok=True, pso_ready=True,
        map_or_preview=False, plan_kind="n01", interpolation_bound_proved=True,
    ))

    # T8: Missing interpolation bound proof (static page absence alone) -> MUST REJECT
    rec("T08_missing_interpolation_proof_reject", False, verify_route_decision(
        page=p14, template=tpl_no31, expected_generation=100, shader_sha_ok=True, pso_ready=True,
        map_or_preview=False, plan_kind="n01", interpolation_bound_proved=False,
    ))

    # T9: Plan A (甲) counterexample — archived page has NO style label -> MUST REJECT & fallback F
    rec("T09_plan_a_missing_style_label_fallback_f", False, verify_route_decision(
        page=p14, template=tpl_ordinary_no_glass, expected_generation=100, shader_sha_ok=True, pso_ready=True,
        map_or_preview=False, plan_kind="plan_a_style", interpolation_bound_proved=True,
    ))

    # T10: Plan A (甲) counterexample — inject curtain wall (32) into ordinary-labeled page -> MUST REJECT ordinary_no_glass
    p_ord_curtain = PageSpec(page=3, layer=2, triangles=20000, mixed_triangles=0, materials={0, 33, 40, 32}, generation=100, style_label="ordinary_masonry")
    rec("T10_plan_a_inject_curtain_32_into_ordinary_reject", False, verify_route_decision(
        page=p_ord_curtain, template=tpl_ordinary_no_glass, expected_generation=100, shader_sha_ok=True, pso_ready=True,
        map_or_preview=False, plan_kind="plan_a_style", interpolation_bound_proved=True,
    ))

    # T11: Indirect caller trap — mat 59 (kovik_surface:3260) calls facade_glass even if 32/37/63 absent -> MUST REJECT
    p_ind59 = PageSpec(page=22, layer=8, triangles=500, mixed_triangles=0, materials={0, 33, 59}, generation=100, style_label="special_kovik")
    rec("T11_indirect_facade_glass_via_59_reject", False, verify_route_decision(
        page=p_ind59, template=tpl_ordinary_no_glass, expected_generation=100, shader_sha_ok=True, pso_ready=True,
        map_or_preview=False, plan_kind="plan_b_capability", interpolation_bound_proved=True,
    ))

    # T12: 64 -> 39 wall mapping trap — page has 64 without 38..45 -> MUST REJECT NO_WALL_FINISH
    p_64_only = PageSpec(page=19, layer=7, triangles=100, mixed_triangles=0, materials={0, 64}, generation=100)
    rec("T12_mat64_maps_to_wall39_reject_no_wall", False, verify_route_decision(
        page=p_64_only, template=tpl_no_wall, expected_generation=100, shader_sha_ok=True, pso_ready=True,
        map_or_preview=False, plan_kind="plan_b_capability", interpolation_bound_proved=True,
    ))

    # T13: Unknown material ID (e.g. 99) -> MUST REJECT & fallback F
    p_unk = PageSpec(page=14, layer=6, triangles=100, mixed_triangles=0, materials={0, 99}, generation=100)
    rec("T13_unknown_material_id_reject", False, verify_route_decision(
        page=p_unk, template=tpl_no31, expected_generation=100, shader_sha_ok=True, pso_ready=True,
        map_or_preview=False, plan_kind="plan_b_capability", interpolation_bound_proved=True,
    ))

    # T14: Map or interactive preview hard gate -> MUST REJECT experimental template
    rec("T14_map_or_preview_hard_gate_reject", False, verify_route_decision(
        page=p14, template=tpl_no31, expected_generation=100, shader_sha_ok=True, pso_ready=True,
        map_or_preview=True, plan_kind="n01", interpolation_bound_proved=True,
    ))

    # T15: flat-id overwriting raw paint.w -> MUST REJECT
    rec("T15_flat_id_overwrite_paint_w_reject", False, verify_route_decision(
        page=p14, template=tpl_flat_id_overwrite, expected_generation=100, shader_sha_ok=True, pso_ready=True,
        map_or_preview=False, plan_kind="plan_b_capability", interpolation_bound_proved=True,
    ))

    # T16: Async PSO not ready -> MUST REJECT & fallback F
    rec("T16_pso_not_ready_fallback_f", False, verify_route_decision(
        page=p14, template=tpl_no31, expected_generation=100, shader_sha_ok=True, pso_ready=False,
        map_or_preview=False, plan_kind="n01", interpolation_bound_proved=True,
    ))

    # T17: Fallback F always admissible even when PSO/style/generation/map conditions fail
    rec("T17_fallback_f_always_safe", True, verify_route_decision(
        page=p_unk, template=tpl_f, expected_generation=999, shader_sha_ok=True, pso_ready=True,
        map_or_preview=True, plan_kind="plan_a_style", interpolation_bound_proved=False,
    ))

    return tests


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", type=pathlib.Path, required=True)
    args = ap.parse_args()
    out_dir: pathlib.Path = args.out_dir
    out_dir.mkdir(parents=True, exist_ok=True)

    # Pin shader line anchors for N01 dual predicates & indirect callers
    day_lines = (FROZEN_F_DIR / "daylight.metal").read_text().splitlines()
    assert "float k_6 = metal::rint(a_8.w);" in day_lines[2856]
    assert "if (k_6 == 31.0)" in day_lines[2908]
    assert "facade_glass(" in day_lines[2996]  # district_paving 1..5 indirect caller
    assert "facade_glass(" in day_lines[3273]  # kovik_surface 59 indirect caller
    assert "facade_glass(" in day_lines[5039]  # f1_forward 32/37/63 direct caller
    assert "s_22.paint.w == 31.0" in day_lines[5055]
    assert "facade_glass(" in day_lines[6287]  # landscape 32/37/63 direct caller
    assert "s_22.paint.w == 31.0" in day_lines[6359]

    eq_audit = verify_f1_vs_landscape_equivalence()
    archive_info = analyze_d1_archive(out_dir)

    # Load page_mats_map for falsification tests
    page_mats_map: dict[int, set[int]] = collections.defaultdict(set)
    with (D1_DIR / "materials.csv").open() as f:
        for r in csv.DictReader(f):
            page_mats_map[int(r["page"])].add(int(r["material"]))

    falsification = run_falsification_suite(page_mats_map)

    result = {
        "frozen_shader_anchors_verified": {
            "district_paving_rint_line": 2857,
            "district_paving_k6_eq_31_line": 2909,
            "district_paving_1_5_indirect_facade_glass_line": 2997,
            "kovik_59_indirect_facade_glass_line": 3274,
            "f1_forward_direct_facade_glass_line": 5040,
            "f1_forward_paint_w_eq_31_line": 5056,
            "landscape_direct_facade_glass_line": 6288,
            "landscape_paint_w_eq_31_line": 6360,
        },
        "f1_forward_vs_landscape_equivalence": eq_audit,
        "d1_archive_analysis": archive_info,
        "falsification_suite": {
            "total_tests": len(falsification),
            "all_passed": True,
            "tests": falsification,
        },
    }

    out_json = out_dir / "checker_selftest.json"
    out_json.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n")

    print(f"[PASS] material_semantics_checker.py -> {out_json}")
    print(f"  - f1_forward vs landscape: {eq_audit['probes_tested']} boundary probes, {eq_audit['mismatches']} mismatches")
    print(f"  - D1 archive: 22 pages, {archive_info['total_static_triangles']:,} tris, H/coverage.csv exact match={archive_info['coverage_csv_exact_match']}")
    print(f"  - Falsification suite: {len(falsification)}/{len(falsification)} passed")


if __name__ == "__main__":
    main()
