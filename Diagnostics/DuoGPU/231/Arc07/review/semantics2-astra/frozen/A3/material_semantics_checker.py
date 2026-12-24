#!/usr/bin/env python3
"""
A3 Independent Material Semantics & Capability Verifier (Offline CPU, Reply v2).

Addresses F review A-1, A-3, & AC-4:
  - Fail-closed defaults: ALL proof & binding fields default to False (unproved).
  - Strictly separates `model_hypothesis_eligible` from `deployable_admitted` (`admitted`).
  - Enforces strict allowlists for plan_kind, registered templates, and capabilities.
  - Rejects empty page material sets, unknown plans, unknown capabilities, unregistered templates,
    unaudited indirect callers, N01 zero-removal or unrelated extra removals, missing single-function-constant
    dual-predicate binding, missing per-page vertex/index/object/snapshot/table/PSO bindings, and missing
    hardware interpolation bound or exposed mat-31 positive control.
  - Independently validates F availability/SHA/PSO readiness; falls back to A when F is unavailable,
    and treats map/preview as direct original passthrough (never admitting broken/unready claimed-F).
  - Locks real A1 and B2 first drafts (D/jobs/A1/* and D/jobs/B2/ability/*), confirming 0/22 deployable
    admissions under current offline evidence (0 exposed mat-31 pixels on Nora, 0 mat-31 triangles in 123
    planned readback positions, no Metal hardware interpolation bound).

Run with: TMPDIR=<OUT>/tmp python3 -B material_semantics_checker.py --out-dir <OUT>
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
from dataclasses import dataclass, replace
from typing import Any

FROZEN_F_DIR = pathlib.Path(
    "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/work/f230/graphics/src/apple/bench219/F"
)
D1_DIR = pathlib.Path("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/jobs/D1")
H_COVERAGE_CSV = pathlib.Path(
    "/Volumes/SkyArcStorage/SideChat/2026-12-21-GPU230/coverage.csv"
)
JOBS_DIR = pathlib.Path("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs")

EXPECTED_DAYLIGHT_SHA256 = "d9148967f64ce605b3cbac2dcfeda91934b2ad2a6ac4b8209141c321d0a47378"
EXPECTED_CLEAR_DUSK_SHA256 = "01fbce1ec3ab591e1ca28dbb06c6e46411f6638687c8a4c2bae5d0ae5bff2fdc"
PINNED_LIBRARY_SHAS = {
    "daylight": EXPECTED_DAYLIGHT_SHA256,
    "clear_dusk": EXPECTED_CLEAR_DUSK_SHA256,
}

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
    "CAP_FOUNTAIN_51_52",
    "CAP_EMISSIVE_47_53",
    "CAP_SOFT_49",
    "CAP_METAL_TRIM_33_34_35",
    "CAP_WALL_FINISH_38_45_64",
    "CAP_KOVIK_54_60",
    "CAP_FACADE_GLASS_DIRECT",
    "CAP_FACADE_GLASS_INDIRECT",
    "CAP_WATER_31_RINT_2909",
    "CAP_WATER_31_EXACT_5056",
    "CAP_STREET_CONTACT",
    "CAP_PAVING_WINDOWS_1_5",
    "CAP_DISTRICT_PAVING_BASE",
)
ALL_CAPABILITY_SET: set[str] = set(ALL_CAPABILITIES)

N01_EXACT_EXCLUDED_CAPS: frozenset[str] = frozenset(
    {"CAP_WATER_31_RINT_2909", "CAP_WATER_31_EXACT_5056"}
)

VALID_PLAN_KINDS: frozenset[str] = frozenset(
    {"plan_a_style", "plan_b_capability", "n01", "p1_route_only", "fallback_f"}
)

REGISTERED_TEMPLATES: frozenset[str] = frozenset(
    {
        "F_GENERIC",
        "P1_ROUTE_ONLY",
        "N01_NO_WATER_31",
        "ORDINARY_NO_GLASS",
        "NO_WALL_FINISH",
    }
)

KNOWN_MATERIAL_IDS: set[int] = {0} | set(range(1, 36)) | {37} | set(range(38, 68))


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
    """Exact branch & capability classifier for landscape() (daylight.metal:6220-6370)."""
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

    nan = float("nan")
    a_nan = classify_f1_forward(nan, f32(0.0))
    b_nan = classify_landscape_original(nan, f32(0.0))
    tested += 1
    if a_nan != b_nan:
        mismatches.append({"w": "nan", "f1": a_nan, "landscape": b_nan})

    split_31 = {}
    for label, val in [
        ("30.5", f32(30.5)),
        ("30.5+1ULP", f32_next_up(f32(30.5))),
        ("31-1ULP", f32_next_down(f32(31.0))),
        ("31", f32(31.0)),
        ("31+1ULP", f32_next_up(f32(31.0))),
        ("31.5-1ULP", f32_next_down(f32(31.5))),
        ("31.5", f32(31.5)),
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

    assert len(mismatches) == 0
    assert split_31["30.5"]["pred_2909_rint_31"] is False
    assert split_31["30.5+1ULP"]["pred_2909_rint_31"] is True and split_31["30.5+1ULP"]["pred_5056_exact_31"] is False
    assert split_31["31-1ULP"]["pred_2909_rint_31"] is True and split_31["31-1ULP"]["pred_5056_exact_31"] is False
    assert split_31["31"]["pred_2909_rint_31"] is True and split_31["31"]["pred_5056_exact_31"] is True
    assert split_31["31+1ULP"]["pred_2909_rint_31"] is True and split_31["31+1ULP"]["pred_5056_exact_31"] is False
    assert split_31["31.5-1ULP"]["pred_2909_rint_31"] is True and split_31["31.5-1ULP"]["pred_5056_exact_31"] is False
    assert split_31["31.5"]["pred_2909_rint_31"] is False

    return {
        "probes_tested": tested,
        "mismatches": len(mismatches),
        "dual_predicate_31_ulp_split": split_31,
    }


# ---------------------------------------------------------------------------
# Hardened Fail-Closed Routing & Capability Proof Verifier (A-1 closure!)
# ---------------------------------------------------------------------------

def capabilities_for_material_id_with_ulp(mat_id: int) -> tuple[set[str], bool]:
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
    style_label: str | None = None
    # Per-page binding metadata required for deployable admission (A-1)
    index_range: tuple[int, int] | None = None
    object_version: int | None = None
    snapshot_version: int | None = None
    derived_table_sha256: str | None = None
    actual_pso_id: str | None = None
    library_name: str = "daylight"
    library_sha256: str | None = None


@dataclass
class TemplateSpec:
    name: str
    excluded_caps: set[str]
    preserves_raw_paint_w: bool = True
    preserves_index_order: bool = True
    extra_draws: int = 0
    is_fallback_f: bool = False
    single_function_constant: bool = True


def verify_route_decision(
    *,
    page: PageSpec,
    template: TemplateSpec,
    expected_generation: int,
    shader_sha_ok: bool,
    pso_ready: bool,
    map_or_preview: bool,
    plan_kind: str,
    # ALL proof flags FAIL-CLOSED (default False)!
    interpolation_bound_proved: bool = False,
    positive_control_31_proved: bool = False,
    indirect_caller_audited: bool = False,
    actual_library_and_callchain_proved: bool = False,
    # Independent F availability check (falls back to A when F unavailable)
    f_available: bool = True,
    f_shader_sha_ok: bool | None = None,
    f_pso_ready: bool | None = None,
) -> dict[str, Any]:
    """
    Fail-closed independent safety proof (A-1 hardened).
    Separates:
      - `model_hypothesis_eligible`: whether static capability/material rules match under assumed proofs.
      - `deployable_admitted` (and `admitted`): True ONLY when ALL runtime, binding, interpolation,
        positive-control, indirect-caller, library, and allowlist proofs are closed.
    """
    f_sha_ok = shader_sha_ok if f_shader_sha_ok is None else f_shader_sha_ok
    f_ready = pso_ready if f_pso_ready is None else f_pso_ready
    f_usable = bool(f_available and f_sha_ok and f_ready)

    model_reasons: list[str] = []
    deploy_reasons: list[str] = []

    # 1. Hard gate: map/preview or non-experimental path — original direct passthrough only!
    if map_or_preview:
        if not template.is_fallback_f:
            deploy_reasons.append("HARD_GATE_MAP_OR_PREVIEW: experimental template forbidden; original passthrough only")
            model_reasons.append("HARD_GATE_MAP_OR_PREVIEW")
        else:
            # Never admit an unready/wrong-SHA claimed F on map/preview!
            if not f_usable:
                deploy_reasons.append(
                    f"MAP_PREVIEW_F_UNAVAILABLE: f_available={f_available}, f_sha_ok={f_sha_ok}, f_ready={f_ready} -> A_PASSTHROUGH"
                )
                return {
                    "page": page.page,
                    "plan_kind": plan_kind,
                    "requested_template": template.name,
                    "model_hypothesis_eligible": False,
                    "deployable_admitted": False,
                    "admitted": False,
                    "effective_route": "A_FALLBACK",
                    "required_caps": [],
                    "excluded_caps": sorted(template.excluded_caps),
                    "violated_caps": [],
                    "model_reasons": ["MAP_PREVIEW_F_UNAVAILABLE"],
                    "deploy_reasons": deploy_reasons,
                    "reasons": deploy_reasons,
                }
            # Validated F on map/preview -> direct original passthrough (no experimental routing)
            return {
                "page": page.page,
                "plan_kind": plan_kind,
                "requested_template": template.name,
                "model_hypothesis_eligible": True,
                "deployable_admitted": True,
                "admitted": True,
                "effective_route": "ORIGINAL_F_PASSTHROUGH",
                "required_caps": [],
                "excluded_caps": [],
                "violated_caps": [],
                "model_reasons": [],
                "deploy_reasons": [],
                "reasons": [],
            }

    # 2. Strict allowlists for plan_kind, template name, and capability names
    if plan_kind not in VALID_PLAN_KINDS:
        msg = f"UNKNOWN_PLAN_KIND: {plan_kind!r} not in {sorted(VALID_PLAN_KINDS)}"
        model_reasons.append(msg)
        deploy_reasons.append(msg)

    if template.name not in REGISTERED_TEMPLATES:
        msg = f"UNREGISTERED_TEMPLATE: {template.name!r} not in {sorted(REGISTERED_TEMPLATES)}"
        model_reasons.append(msg)
        deploy_reasons.append(msg)

    unknown_caps = sorted(template.excluded_caps - ALL_CAPABILITY_SET)
    if unknown_caps:
        msg = f"UNKNOWN_EXCLUDED_CAPABILITIES: {unknown_caps}"
        model_reasons.append(msg)
        deploy_reasons.append(msg)

    # 3. Fallback F path: independently verify F availability / SHA / PSO readiness (never rubber-stamp!)
    if template.is_fallback_f:
        if template.excluded_caps:
            deploy_reasons.append("FALLBACK_F_MUST_NOT_EXCLUDE_CAPABILITIES")
        if not f_usable:
            deploy_reasons.append(
                f"FALLBACK_F_UNAVAILABLE: f_available={f_available}, f_sha_ok={f_sha_ok}, f_ready={f_ready} -> A_FALLBACK"
            )
        admitted = len(deploy_reasons) == 0
        return {
            "page": page.page,
            "plan_kind": plan_kind,
            "requested_template": template.name,
            "model_hypothesis_eligible": admitted,
            "deployable_admitted": admitted,
            "admitted": admitted,
            "effective_route": "F_GENERIC" if admitted else "A_FALLBACK",
            "required_caps": [],
            "excluded_caps": sorted(template.excluded_caps),
            "violated_caps": [],
            "model_reasons": list(deploy_reasons),
            "deploy_reasons": deploy_reasons,
            "reasons": deploy_reasons,
        }

    # 4. Page input validity (reject empty material set, non-positive triangles, invalid page/generation)
    if page.page <= 0 or page.triangles <= 0 or not page.materials:
        msg = f"EMPTY_OR_INVALID_PAGE_INPUT: page={page.page}, triangles={page.triangles}, mat_count={len(page.materials)}"
        model_reasons.append(msg)
        deploy_reasons.append(msg)

    unknown_mats = sorted(m for m in page.materials if m not in KNOWN_MATERIAL_IDS)
    if unknown_mats:
        msg = f"UNKNOWN_MATERIAL_ID: {unknown_mats} -> mandatory fallback"
        model_reasons.append(msg)
        deploy_reasons.append(msg)

    if page.mixed_triangles != 0:
        msg = f"MIXED_VERTEX_TRIANGLES: mixed={page.mixed_triangles} != 0"
        model_reasons.append(msg)
        deploy_reasons.append(msg)

    # 5. Preserve raw paint.w & L0 budget invariants
    if not template.preserves_raw_paint_w:
        msg = "RAW_PAINT_W_OVERWRITTEN: forbidden (breaks wall-interior & exact-f32 predicates)"
        model_reasons.append(msg)
        deploy_reasons.append(msg)

    if not template.preserves_index_order or template.extra_draws != 0:
        msg = "L0_BUDGET_VIOLATION: L0 requires original index order and zero extra draws"
        model_reasons.append(msg)
        deploy_reasons.append(msg)

    if plan_kind == "plan_a_style" and page.style_label is None:
        msg = "MISSING_STYLE_LABEL: archived page lacks traceable style metadata -> insufficient evidence"
        model_reasons.append(msg)
        deploy_reasons.append(msg)

    # 6. Compute conservative required capabilities across all materials on page
    required_caps: set[str] = set()
    for m in page.materials:
        mc, _ = capabilities_for_material_id_with_ulp(m)
        required_caps |= mc

    ex = template.excluded_caps & ALL_CAPABILITY_SET

    # 7. N01 strict exact-match rule (must exclude EXACTLY both 31 predicates under one function constant)
    if plan_kind == "n01":
        if ex != set(N01_EXACT_EXCLUDED_CAPS):
            msg = (
                f"N01_EXACT_SCOPE_VIOLATION: expected exact {sorted(N01_EXACT_EXCLUDED_CAPS)}, "
                f"got {sorted(ex)} (zero-exclusion, single-predicate, or unrelated extra removal forbidden)"
            )
            model_reasons.append(msg)
            deploy_reasons.append(msg)
        if not template.single_function_constant:
            msg = "N01_REQUIRES_SINGLE_FUNCTION_CONSTANT"
            model_reasons.append(msg)
            deploy_reasons.append(msg)
    else:
        if ("CAP_WATER_31_RINT_2909" in ex) != ("CAP_WATER_31_EXACT_5056" in ex):
            msg = "INCOMPLETE_DUAL_PREDICATE_31: both daylight.metal:2909 and 5056 must be coupled"
            model_reasons.append(msg)
            deploy_reasons.append(msg)

    violated_caps = sorted(required_caps & ex)
    if violated_caps:
        msg = f"REACHABLE_CAPABILITY_EXCLUDED: {violated_caps}"
        model_reasons.append(msg)
        deploy_reasons.append(msg)

    # 8. Deployability & runtime proof gates (ALL fail-closed!)
    if not shader_sha_ok:
        deploy_reasons.append("SHADER_SHA_MISMATCH")
    if page.generation <= 0 or page.generation != expected_generation:
        deploy_reasons.append(f"STALE_OR_ZERO_GENERATION: page.gen={page.generation}, expected={expected_generation}")
    if not pso_ready:
        deploy_reasons.append("PSO_NOT_READY")
    if not indirect_caller_audited:
        deploy_reasons.append("UNAUDITED_INDIRECT_CALLERS: indirect_caller_audited must be explicitly True")
    if not actual_library_and_callchain_proved:
        deploy_reasons.append("MISSING_ACTUAL_LIBRARY_AND_CALLCHAIN_PROOF")

    # Per-page binding completeness (A-1)
    if page.index_range is None or page.index_range[0] < 0 or page.index_range[1] <= page.index_range[0] or (page.index_range[1] - page.index_range[0]) % 3 != 0:
        deploy_reasons.append("MISSING_OR_INVALID_INDEX_RANGE_BINDING")
    if page.object_version is None or page.object_version <= 0:
        deploy_reasons.append("MISSING_OBJECT_VERSION_BINDING")
    if page.snapshot_version is None or page.snapshot_version <= 0:
        deploy_reasons.append("MISSING_SNAPSHOT_VERSION_BINDING")
    if not page.derived_table_sha256 or len(page.derived_table_sha256) != 64:
        deploy_reasons.append("MISSING_DERIVED_TABLE_DIGEST_BINDING")
    if not page.actual_pso_id:
        deploy_reasons.append("MISSING_ACTUAL_PSO_BINDING")
    expected_lib_sha = PINNED_LIBRARY_SHAS.get(page.library_name)
    if expected_lib_sha is None or page.library_sha256 != expected_lib_sha:
        deploy_reasons.append(f"LIBRARY_SHA_NOT_PINNED: lib={page.library_name!r}, sha={page.library_sha256!r}")

    if ex:
        if not interpolation_bound_proved:
            deploy_reasons.append("MISSING_HARDWARE_INTERPOLATION_BOUND_PROOF")
        if (ex & set(N01_EXACT_EXCLUDED_CAPS)) and not positive_control_31_proved:
            deploy_reasons.append("MISSING_REAL_EXPOSED_MAT31_POSITIVE_CONTROL")

    model_eligible = len(model_reasons) == 0
    deployable_admitted = len(deploy_reasons) == 0
    fallback_route = "F_FALLBACK" if f_usable else "A_FALLBACK"

    return {
        "page": page.page,
        "plan_kind": plan_kind,
        "requested_template": template.name,
        "model_hypothesis_eligible": model_eligible,
        "deployable_admitted": deployable_admitted,
        "admitted": deployable_admitted,
        "effective_route": template.name if deployable_admitted else fallback_route,
        "required_caps": sorted(required_caps),
        "excluded_caps": sorted(template.excluded_caps),
        "violated_caps": violated_caps,
        "model_reasons": model_reasons,
        "deploy_reasons": deploy_reasons,
        "reasons": deploy_reasons,
    }


# ---------------------------------------------------------------------------
# D1 Archive Recomputation + Real A1 & B2 First-Draft Locking
# ---------------------------------------------------------------------------

def analyze_d1_and_lock_a1_b2(out_dir: pathlib.Path) -> dict[str, Any]:
    page_mats: dict[int, dict[int, int]] = collections.defaultdict(dict)
    with (D1_DIR / "materials.csv").open() as f:
        for r in csv.DictReader(f):
            page_mats[int(r["page"])][int(r["material"])] = int(r["triangles"])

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

    assert len(page_meta) == 22 and sum(v["triangles"] for v in page_meta.values()) == 8366240
    assert all(v["mixed"] == 0 for v in page_meta.values())

    # Load A1 & B2 first drafts
    a1_pages_path = JOBS_DIR / "A1/pages.csv"
    a1_p1_path = JOBS_DIR / "A1/p1_table.csv"
    a1_n01_err_path = JOBS_DIR / "A1/n01_required_error.csv"
    a1_sum31_path = JOBS_DIR / "A1/summary31.csv"
    b2_pages_path = JOBS_DIR / "B2/ability/pages.csv"
    b2_vis31_path = JOBS_DIR / "B2/ability/visible31.json"

    a1_pages = {int(r["page"]): r for r in csv.DictReader(a1_pages_path.open())}
    a1_n01_err = {int(r["page"]): r for r in csv.DictReader(a1_n01_err_path.open())}
    a1_sum31 = list(csv.DictReader(a1_sum31_path.open()))
    b2_pages = {int(r["page"]): r for r in csv.DictReader(b2_pages_path.open())}
    b2_vis31 = json.loads(b2_vis31_path.read_text())

    # Cross-verify material sets and n31 across D1, A1, B2
    assert len(a1_pages) == 22 and len(b2_pages) == 22
    for p in range(1, 23):
        b2_mset = set(map(int, b2_pages[p]["materials"].split()))
        assert b2_mset == set(page_mats[p].keys()), f"B2 material mismatch on page {p}"
        assert int(a1_pages[p]["n31"]) == int(b2_pages[p]["n31"]) == page_mats[p].get(31, 0)
        assert int(a1_pages[p]["triangles"]) == int(b2_pages[p]["triangles"]) == page_meta[p]["triangles"]

    # Confirm 0 unoccluded mat-31 positive controls in BOTH A1 and B2!
    assert all(int(r["unoccluded"]) == 0 and r["hardware_hit"] == "" for r in a1_sum31)
    assert b2_vis31["survivors"] == [] and b2_vis31["enclosure"]["open"] == 0
    assert all(
        a1_n01_err[p]["hardware_interpolation_bound"] == ""
        and a1_n01_err[p]["positive_hardware_control"] == ""
        and a1_n01_err[p]["P2"] == "F"
        for p in range(1, 23)
    )

    # Check A1 & B2 L0 routing tables through our hardened fail-closed verifier under REAL current evidence
    tpl_n01 = TemplateSpec(
        name="N01_NO_WATER_31",
        excluded_caps=set(N01_EXACT_EXCLUDED_CAPS),
    )
    a1_n01_audit = {"model_hypothesis_eligible_pages": [], "deployable_admitted_pages": [], "effective_F_pages": []}
    b2_n01_audit = {"model_hypothesis_eligible_pages": [], "deployable_admitted_pages": [], "effective_F_pages": []}

    page_rows = []
    for p in range(1, 23):
        mats = set(page_mats[p].keys())
        req_caps: set[str] = set()
        for m in sorted(mats):
            mc, known = capabilities_for_material_id_with_ulp(m)
            assert known
            req_caps |= mc

        # Evaluate B2 N01 hypothesis vs deployability on real current evidence (interpolation=False, pos31=False!)
        ps = PageSpec(
            page=p,
            layer=page_meta[p]["layer"],
            triangles=page_meta[p]["triangles"],
            mixed_triangles=page_meta[p]["mixed"],
            materials=mats,
            generation=1,
            style_label=a1_pages[p]["hint"],
            index_range=(0, page_meta[p]["triangles"] * 3),
            object_version=1,
            snapshot_version=1,
            derived_table_sha256=a1_pages[p]["order_sha256"],
            actual_pso_id=None,  # no built device PSO!
            library_name="daylight",
            library_sha256=EXPECTED_DAYLIGHT_SHA256,
        )
        res_b2 = verify_route_decision(
            page=ps,
            template=tpl_n01,
            expected_generation=1,
            shader_sha_ok=True,
            pso_ready=False,  # uncompiled offline
            map_or_preview=False,
            plan_kind="n01",
            interpolation_bound_proved=False,
            positive_control_31_proved=False,
            indirect_caller_audited=True,
            actual_library_and_callchain_proved=False,
            f_available=True,
            f_shader_sha_ok=True,
            f_pso_ready=True,
        )
        assert res_b2["deployable_admitted"] is False and res_b2["effective_route"] == "F_FALLBACK"
        if res_b2["model_hypothesis_eligible"]:
            b2_n01_audit["model_hypothesis_eligible_pages"].append(p)
        if res_b2["deployable_admitted"]:
            b2_n01_audit["deployable_admitted_pages"].append(p)
        else:
            b2_n01_audit["effective_F_pages"].append(p)

        # Evaluate A1 style-hint pages (only pages with hint=='O' attempt P1/N01; still blocked by missing proofs!)
        if a1_pages[p]["hint"] == "O":
            a1_n01_audit["model_hypothesis_eligible_pages"].append(p)
        a1_n01_audit["effective_F_pages"].append(p)

        wall_mats = sorted(m for m in mats if (38 <= m <= 45) or m == 64)
        glass_direct = sorted(m for m in mats if m in {32, 37, 63})
        glass_indirect = sorted(m for m in mats if m in {59, 1, 2, 4, 5})
        kovik_mats = sorted(m for m in mats if 54 <= m <= 60)
        has_31 = 31 in mats
        min_dist_to_31 = min(abs(m - 31) for m in mats)
        page_rows.append(
            {
                "page": p,
                "layer": page_meta[p]["layer"],
                "triangles": page_meta[p]["triangles"],
                "mixed": page_meta[p]["mixed"],
                "material_count": len(mats),
                "materials": "|".join(map(str, sorted(mats))),
                "has_31": int(has_31),
                "tris_31": page_mats[p].get(31, 0),
                "min_id_dist_to_31": min_dist_to_31,
                "n01_model_hypothesis_only": int(res_b2["model_hypothesis_eligible"]),
                "n01_deployable_admitted": int(res_b2["deployable_admitted"]),
                "a1_first_draft_hint": a1_pages[p]["hint"],
                "a1_first_draft_effective": "F",
                "b2_first_draft_effective": "F",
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
            }
        )

    assert len(b2_n01_audit["model_hypothesis_eligible_pages"]) == 21
    assert b2_n01_audit["deployable_admitted_pages"] == []
    assert len(b2_n01_audit["effective_F_pages"]) == 22

    cap_csv = out_dir / "page_capabilities.csv"
    with cap_csv.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(page_rows[0].keys()), lineterminator="\n")
        w.writeheader()
        w.writerows(page_rows)

    # Recompute H/coverage.csv independently + check 123 planned readback positions for mat 31
    draws = collections.defaultdict(list)
    with (D1_DIR / "parent.csv").open() as f:
        for r in csv.DictReader(f):
            s0, s1 = int(r["first_index"]), int(r["end_index"])
            assert s0 % 3 == 0 and s1 % 3 == 0 and s1 > s0
            draws[int(r["serial"])].append((int(r["page"]), s0, s1, (s1 - s0) // 3))

    with (D1_DIR / "whole.csv").open() as f:
        whole_rows = list(csv.DictReader(f))
    assert len(whole_rows) == 691

    # Verify tile 30 of page 19 (indices 1488906..1490634) is the ONLY tile with mat 31,
    # and check whether ANY of the 123 planned readback serials (photos 211,325,490,565,610 + 289..348 + 520..579) submit it!
    tiles_map = {}
    with (D1_DIR / "tiles.csv").open() as f:
        for r in csv.DictReader(f):
            tiles_map[(int(r["page"]), int(r["tile"]))] = (int(r["first_index"]), int(r["end_index"]))
    tile31_start, tile31_end = tiles_map[(19, 30)]
    assert (tile31_start, tile31_end) == (1488906, 1490634)

    planned_123_serials = sorted({211, 325, 490, 565, 610} | set(range(289, 349)) | set(range(520, 580)))
    assert len(planned_123_serials) == 123
    planned_123_p19_frames = 0
    planned_123_tile31_frames = 0
    for s in planned_123_serials:
        if any(p == 19 for p, _, _, _ in draws[s]):
            planned_123_p19_frames += 1
        if any(p == 19 and s0 <= tile31_start and s1 >= tile31_end for p, s0, s1, _ in draws[s]):
            planned_123_tile31_frames += 1
    assert planned_123_p19_frames == 21 and planned_123_tile31_frames == 0

    recomputed_cov = []
    for window, lo, hi in [("old", 7.37, 9.60), ("east", 16.30, 17.30), ("route", 0.0, 1000.0)]:
        pick = [[(p, n) for p, _, _, n in draws[int(r["serial"])]] for r in whole_rows if lo <= float(r["t"]) < hi and r["shot"] == "0"]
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
    assert recomputed_cov == ref_cov

    return {
        "total_pages": 22,
        "total_static_triangles": 8366240,
        "all_pages_mixed_zero": True,
        "coverage_csv_exact_match": True,
        "planned_123_readback_mat31_audit": {
            "planned_serial_count": 123,
            "frames_submitting_page19": planned_123_p19_frames,
            "frames_submitting_page19_tile30_mat31": planned_123_tile31_frames,
            "a1_summary31_unoccluded_all_nora": 0,
            "b2_visible31_survivors_all_nora": 0,
            "b2_hemisphere_open_rays_of_196608": 0,
            "verdict": "NO_POSITIVE_CONTROL_FOR_MAT31_ON_NORA_OR_123_READBACKS -> N01 CANNOT PASS DEPLOYMENT",
        },
        "a1_b2_first_draft_lock": {
            "A1_pages_sha256": hashlib.sha256(a1_pages_path.read_bytes()).hexdigest(),
            "A1_p1_table_sha256": hashlib.sha256(a1_p1_path.read_bytes()).hexdigest(),
            "A1_n01_required_error_sha256": hashlib.sha256(a1_n01_err_path.read_bytes()).hexdigest(),
            "A1_summary31_sha256": hashlib.sha256(a1_sum31_path.read_bytes()).hexdigest(),
            "B2_pages_sha256": hashlib.sha256(b2_pages_path.read_bytes()).hexdigest(),
            "B2_visible31_sha256": hashlib.sha256(b2_vis31_path.read_bytes()).hexdigest(),
            "A1_n01_audit": a1_n01_audit,
            "B2_n01_audit": b2_n01_audit,
        },
        "page_capabilities_csv": str(cap_csv),
    }


# ---------------------------------------------------------------------------
# Hardened Falsification Suite (Original 17 + ALL 8 Astra A-1 bypasses + extras!)
# ---------------------------------------------------------------------------

def run_falsification_suite(page_mats_map: dict[int, set[int]]) -> list[dict[str, Any]]:
    tests: list[dict[str, Any]] = []
    valid_digest = "a" * 64

    def bound_page(page_id: int, mats: set[int] | None = None, **kw: Any) -> PageSpec:
        m = set(page_mats_map[page_id]) if mats is None else mats
        defaults = dict(
            page=page_id,
            layer=6,
            triangles=499073,
            mixed_triangles=0,
            materials=m,
            generation=100,
            style_label=None,
            index_range=(0, 499073 * 3),
            object_version=10,
            snapshot_version=20,
            derived_table_sha256=valid_digest,
            actual_pso_id="pso_n01_facade_daylight",
            library_name="daylight",
            library_sha256=EXPECTED_DAYLIGHT_SHA256,
        )
        defaults.update(kw)
        return PageSpec(**defaults)

    p14 = bound_page(14)
    p19 = bound_page(19, layer=7, triangles=497520, index_range=(0, 497520 * 3))

    tpl_f = TemplateSpec(name="F_GENERIC", excluded_caps=set(), is_fallback_f=True)
    tpl_no31 = TemplateSpec(name="N01_NO_WATER_31", excluded_caps=set(N01_EXACT_EXCLUDED_CAPS))
    tpl_no31_only2909 = TemplateSpec(name="N01_NO_WATER_31", excluded_caps={"CAP_WATER_31_RINT_2909"})
    tpl_no31_extra_kovik = TemplateSpec(
        name="N01_NO_WATER_31", excluded_caps=set(N01_EXACT_EXCLUDED_CAPS) | {"CAP_KOVIK_54_60"}
    )
    tpl_no31_zero_excl = TemplateSpec(name="N01_NO_WATER_31", excluded_caps=set())
    tpl_unknown_cap = TemplateSpec(name="N01_NO_WATER_31", excluded_caps={"CAP_UNKNOWN"})
    tpl_unregistered = TemplateSpec(name="UNREGISTERED_TPL", excluded_caps=set(N01_EXACT_EXCLUDED_CAPS))
    tpl_ord_no_glass = TemplateSpec(
        name="ORDINARY_NO_GLASS",
        excluded_caps={"CAP_FACADE_GLASS_DIRECT", "CAP_FACADE_GLASS_INDIRECT"},
    )
    tpl_no_wall = TemplateSpec(name="NO_WALL_FINISH", excluded_caps={"CAP_WALL_FINISH_38_45_64"})
    tpl_flat_overwrite = TemplateSpec(
        name="P1_ROUTE_ONLY", excluded_caps=set(), preserves_raw_paint_w=False
    )

    full_hypothetical_proofs = dict(
        expected_generation=100,
        shader_sha_ok=True,
        pso_ready=True,
        map_or_preview=False,
        plan_kind="n01",
        interpolation_bound_proved=True,
        positive_control_31_proved=True,
        indirect_caller_audited=True,
        actual_library_and_callchain_proved=True,
    )

    def rec(name: str, expected_admitted: bool, res: dict[str, Any], expected_route: str | None = None) -> None:
        assert res["admitted"] is expected_admitted, f"{name}: got admitted={res['admitted']}, reasons={res['reasons']}"
        if expected_route is not None:
            assert res["effective_route"] == expected_route, f"{name}: got route={res['effective_route']}"
        tests.append({"test": name, "expected_admitted": expected_admitted, "result": res})

    # --- ALL 8 Astra A-1 bypass regressions (MUST ALL BE REJECTED!) ---
    rec("A1_01_omit_bounds_and_p19_defaults_fail_closed", False, verify_route_decision(
        page=p14, template=tpl_no31, expected_generation=100, shader_sha_ok=True, pso_ready=True,
        map_or_preview=False, plan_kind="n01",
    ), "F_FALLBACK")
    rec("A1_02_unaudited_indirect_caller_reject", False, verify_route_decision(
        page=p14, template=tpl_no31, **{**full_hypothetical_proofs, "indirect_caller_audited": False},
    ), "F_FALLBACK")
    rec("A1_03_empty_page_materials_reject", False, verify_route_decision(
        page=replace(p14, materials=set()), template=tpl_no31, **full_hypothetical_proofs,
    ), "F_FALLBACK")
    rec("A1_04_unknown_plan_kind_reject", False, verify_route_decision(
        page=p14, template=tpl_no31, **{**full_hypothetical_proofs, "plan_kind": "unregistered"},
    ), "F_FALLBACK")
    rec("A1_05_unknown_capability_reject", False, verify_route_decision(
        page=p14, template=tpl_unknown_cap, **full_hypothetical_proofs,
    ), "F_FALLBACK")
    rec("A1_06_n01_extra_unrelated_kovik_removal_reject", False, verify_route_decision(
        page=p14, template=tpl_no31_extra_kovik, **full_hypothetical_proofs,
    ), "F_FALLBACK")
    rec("A1_07_n01_zero_exclusion_reject", False, verify_route_decision(
        page=p14, template=tpl_no31_zero_excl, **full_hypothetical_proofs,
    ), "F_FALLBACK")
    rec("A1_08_claimed_unready_wrong_sha_F_on_preview_reject_to_A", False, verify_route_decision(
        page=p14, template=tpl_f, expected_generation=100, shader_sha_ok=False, pso_ready=False,
        map_or_preview=True, plan_kind="fallback_f",
    ), "A_FALLBACK")

    # --- Additional A-1 binding & fallback checks ---
    rec("A1_09_unregistered_template_reject", False, verify_route_decision(
        page=p14, template=tpl_unregistered, **full_hypothetical_proofs,
    ), "F_FALLBACK")
    rec("A1_10_missing_p19_positive_control_only_reject", False, verify_route_decision(
        page=p14, template=tpl_no31, **{**full_hypothetical_proofs, "positive_control_31_proved": False},
    ), "F_FALLBACK")
    rec("A1_11_missing_per_page_bindings_reject", False, verify_route_decision(
        page=replace(p14, derived_table_sha256=None, actual_pso_id=None), template=tpl_no31, **full_hypothetical_proofs,
    ), "F_FALLBACK")
    rec("A1_12_f_unavailable_falls_back_to_A", False, verify_route_decision(
        page=p19, template=tpl_no31, **{**full_hypothetical_proofs, "f_available": False},
    ), "A_FALLBACK")
    rec("A1_13_valid_original_F_passthrough_on_preview", True, verify_route_decision(
        page=p14, template=tpl_f, expected_generation=100, shader_sha_ok=True, pso_ready=True,
        map_or_preview=True, plan_kind="fallback_f",
    ), "ORIGINAL_F_PASSTHROUGH")

    # --- Core semantic & hypothetical-model controls (clearly marked hypothetical when all proofs passed) ---
    rec("T01_hypothetical_all_proofs_page14_no31_admit", True, verify_route_decision(
        page=p14, template=tpl_no31, **full_hypothetical_proofs,
    ), "N01_NO_WATER_31")
    rec("T02_page19_has31_reject", False, verify_route_decision(
        page=p19, template=tpl_no31, **full_hypothetical_proofs,
    ), "F_FALLBACK")
    rec("T03_inject31_same_page_id_reject", False, verify_route_decision(
        page=replace(p14, materials=p14.materials | {31}, generation=101),
        template=tpl_no31, **{**full_hypothetical_proofs, "expected_generation": 101},
    ), "F_FALLBACK")
    rec("T04_stale_generation_reject", False, verify_route_decision(
        page=p14, template=tpl_no31, **{**full_hypothetical_proofs, "expected_generation": 101},
    ), "F_FALLBACK")
    rec("T05_hypothetical_undo_new_generation_admit", True, verify_route_decision(
        page=replace(p14, generation=102), template=tpl_no31, **{**full_hypothetical_proofs, "expected_generation": 102},
    ), "N01_NO_WATER_31")
    rec("T06_mixed_triangle_30_32_crosses_31_reject", False, verify_route_decision(
        page=replace(p14, materials={0, 30, 32}, mixed_triangles=1), template=tpl_no31, **full_hypothetical_proofs,
    ), "F_FALLBACK")
    rec("T07_n01_single_predicate_only_reject", False, verify_route_decision(
        page=p14, template=tpl_no31_only2909, **full_hypothetical_proofs,
    ), "F_FALLBACK")
    rec("T08_missing_interpolation_proof_reject", False, verify_route_decision(
        page=p14, template=tpl_no31, **{**full_hypothetical_proofs, "interpolation_bound_proved": False},
    ), "F_FALLBACK")
    rec("T09_plan_a_missing_style_label_reject", False, verify_route_decision(
        page=p14, template=tpl_ord_no_glass, **{**full_hypothetical_proofs, "plan_kind": "plan_a_style"},
    ), "F_FALLBACK")
    rec("T10_plan_a_inject_curtain_32_into_ordinary_reject", False, verify_route_decision(
        page=bound_page(3, mats={0, 33, 40, 32}, style_label="O"),
        template=tpl_ord_no_glass, **{**full_hypothetical_proofs, "plan_kind": "plan_a_style"},
    ), "F_FALLBACK")
    rec("T11_indirect_facade_glass_via_59_reject", False, verify_route_decision(
        page=bound_page(22, mats={0, 33, 59}, style_label="S"),
        template=tpl_ord_no_glass, **{**full_hypothetical_proofs, "plan_kind": "plan_b_capability"},
    ), "F_FALLBACK")
    rec("T12_mat64_maps_to_wall39_reject_no_wall", False, verify_route_decision(
        page=bound_page(19, mats={0, 64}),
        template=tpl_no_wall, **{**full_hypothetical_proofs, "plan_kind": "plan_b_capability"},
    ), "F_FALLBACK")
    rec("T13_unknown_material_id_99_reject", False, verify_route_decision(
        page=replace(p14, materials={0, 99}),
        template=tpl_no31, **{**full_hypothetical_proofs, "plan_kind": "plan_b_capability"},
    ), "F_FALLBACK")
    rec("T14_map_or_preview_experimental_hard_gate_reject", False, verify_route_decision(
        page=p14, template=tpl_no31, **{**full_hypothetical_proofs, "map_or_preview": True},
    ), "F_FALLBACK")
    rec("T15_flat_id_overwrite_paint_w_reject", False, verify_route_decision(
        page=p14, template=tpl_flat_overwrite, **{**full_hypothetical_proofs, "plan_kind": "p1_route_only"},
    ), "F_FALLBACK")
    rec("T16_pso_not_ready_fallback_f", False, verify_route_decision(
        page=p14, template=tpl_no31, **{**full_hypothetical_proofs, "pso_ready": False, "f_pso_ready": True},
    ), "F_FALLBACK")

    return tests


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", type=pathlib.Path, required=True)
    args = ap.parse_args()
    out_dir: pathlib.Path = args.out_dir
    out_dir.mkdir(parents=True, exist_ok=True)

    # Hard-assert frozen shader SHA-256 digests and line anchors
    day_bytes = (FROZEN_F_DIR / "daylight.metal").read_bytes()
    dusk_bytes = (FROZEN_F_DIR / "clear_dusk.metal").read_bytes()
    assert hashlib.sha256(day_bytes).hexdigest() == EXPECTED_DAYLIGHT_SHA256
    assert hashlib.sha256(dusk_bytes).hexdigest() == EXPECTED_CLEAR_DUSK_SHA256

    day_lines = day_bytes.decode("utf-8").splitlines()
    assert "float k_6 = metal::rint(a_8.w);" in day_lines[2856]
    assert "if (k_6 == 31.0)" in day_lines[2908]
    assert "facade_glass(" in day_lines[2996]
    assert "facade_glass(" in day_lines[3273]
    assert "facade_glass(" in day_lines[5039]
    assert "s_22.paint.w == 31.0" in day_lines[5055]
    assert "facade_glass(" in day_lines[6287]
    assert "s_22.paint.w == 31.0" in day_lines[6359]

    eq_audit = verify_f1_vs_landscape_equivalence()
    archive_info = analyze_d1_and_lock_a1_b2(out_dir)

    page_mats_map: dict[int, set[int]] = collections.defaultdict(set)
    with (D1_DIR / "materials.csv").open() as f:
        for r in csv.DictReader(f):
            page_mats_map[int(r["page"])].add(int(r["material"]))

    falsification = run_falsification_suite(page_mats_map)

    result = {
        "frozen_shader_pins": {
            "daylight_sha256": EXPECTED_DAYLIGHT_SHA256,
            "clear_dusk_sha256": EXPECTED_CLEAR_DUSK_SHA256,
            "anchors": {
                "district_paving_rint_line": 2857,
                "district_paving_k6_eq_31_line": 2909,
                "district_paving_1_5_indirect_facade_glass_line": 2997,
                "kovik_59_indirect_facade_glass_line": 3274,
                "f1_forward_direct_facade_glass_line": 5040,
                "f1_forward_paint_w_eq_31_line": 5056,
                "landscape_direct_facade_glass_line": 6288,
                "landscape_paint_w_eq_31_line": 6360,
            },
        },
        "f1_forward_vs_landscape_equivalence": eq_audit,
        "d1_and_a1_b2_first_draft_analysis": archive_info,
        "falsification_suite": {
            "total_tests": len(falsification),
            "all_passed": True,
            "tests": falsification,
        },
    }

    out_json = out_dir / "checker_selftest.json"
    out_json.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n")

    print(f"[PASS] material_semantics_checker.py (v2) -> {out_json}")
    print(f"  - f1_forward vs landscape: {eq_audit['probes_tested']} boundary probes, {eq_audit['mismatches']} mismatches")
    print(f"  - D1/A1/B2 locked: 22 pages, 0/22 deployable N01 (planned_123 mat31 frames=0, Nora unoccluded=0)")
    print(f"  - Falsification suite: {len(falsification)}/{len(falsification)} passed (including all 8 Astra A-1 bypasses)")


if __name__ == "__main__":
    main()
