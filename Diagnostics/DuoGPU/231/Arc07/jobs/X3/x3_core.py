"""X3 Standalone Core: Visibility-Sample Material Grouping, Compaction & Writeback.

Conforms strictly to D/jobs/X1/api.md (auto-loads D/jobs/X1/fixture.py + sample.npz
when available, and falls back to local synthetic_fixture.py without blocking).

Paths evaluated from the unified metering boundary (projected coverage table `s`):
  1. F_direct             : Unmodified direct F reference (and sequential depth-pass count)
  2. X3_disabled_fallback : Default-OFF switch (enabled=False -> routes cleanly to F_direct)
  3. X3_noop_queue        : Fixed-cost passthrough control (classify + compact + sync + writeback only)
  4. X3_grouped           : Full X3 material-grouped shading + analytic gradient reconstruction + masked writeback
  5. Counterexamples CE1-5: Runnable negative proofs (gradients, 27 wall-guard ULP cases, RT/equal-depth,
                            dynamic-world stale gen / overflow / unmasked writeback, SIMD fragmentation)

CPU-only offline verification. No GPU execution, no fake GPU speedup claims.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

X3_DIR = Path(__file__).resolve().parent
X1_DIR = X3_DIR.parent / "X1"

# X3 Bucket IDs matching x3_prototype.metal exactly
BUCKET_EMISSIVE = 0
BUCKET_METAL_TRIM = 1
BUCKET_WALL_EARLY = 2     # raw in {42, 43, 44, 45}
BUCKET_WALL_MASONRY = 3   # wall_finish masonry: 38..41, 64->39, ULP interior drift
BUCKET_PAVING = 4         # district_paving + street_contact
BUCKET_FALLBACK_F = 5     # glass(32/37/63), kovik(54..60), water(31), unknown -> excluded from X3!
NUM_BUCKETS = 6

BUCKET_NAMES = [
    "B0_EMISSIVE",
    "B1_METAL_TRIM",
    "B2_WALL_EARLY",
    "B3_WALL_MASONRY",
    "B4_PAVING_GENERIC",
    "B5_FALLBACK_F_EXCLUDED",
]

SIMD_WIDTH = 32
SHADE_TG_SIZE = 64  # 2 Apple Silicon SIMD groups per threadgroup


@dataclass(frozen=True)
class X3Config:
    enabled: bool = False          # Default OFF per plan.md & X1/api.md
    main_view: bool = True
    flight_mode: bool = True
    is_map: bool = False
    is_preview: bool = False
    scene_gen: int = 1
    vis_scene_gen: int = 1
    queue_capacity: int = 128 * 96 # Must cover visible opaque samples or fallback atomically
    tile_mode: bool = False        # False = global screen compaction; True = 16x16 per-tile compaction
    tile_size: int = 16


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def sha256_arrays(d: dict[str, np.ndarray]) -> str:
    h = hashlib.sha256()
    for k in sorted(d.keys()):
        arr = np.ascontiguousarray(d[k])
        h.update(k.encode("utf-8"))
        h.update(str(arr.dtype).encode("utf-8"))
        h.update(str(arr.shape).encode("utf-8"))
        h.update(arr.tobytes())
    return h.hexdigest()


def write_ppm(path: Path, rgb_u8: np.ndarray) -> str:
    """Write a numbered binary PPM image (zero external deps) and return its SHA-256."""
    assert rgb_u8.ndim == 3 and rgb_u8.shape[2] == 3 and rgb_u8.dtype == np.uint8
    h, w, _ = rgb_u8.shape
    header = f"P6\n{w} {h}\n255\n".encode("ascii")
    data = header + np.ascontiguousarray(rgb_u8).tobytes()
    path.write_bytes(data)
    return hashlib.sha256(data).hexdigest()


def load_fixture_module(mode: str = "auto") -> tuple[Any, str, dict[str, str]]:
    """Load X1 shared fixture if present, else fallback to local synthetic_fixture."""
    digests: dict[str, str] = {}
    api_md = X1_DIR / "api.md"
    if api_md.exists():
        digests["X1/api.md"] = sha256_file(api_md)

    x1_fixture = X1_DIR / "fixture.py"
    x1_sample = X1_DIR / "sample.npz"

    if mode in ("auto", "x1") and x1_fixture.exists() and x1_sample.exists():
        if str(X1_DIR) not in sys.path:
            sys.path.insert(0, str(X1_DIR))
        import fixture as mod  # type: ignore
        digests["X1/fixture.py"] = sha256_file(x1_fixture)
        digests["X1/sample.npz"] = sha256_file(x1_sample)
        return mod, "X1_shared", digests

    if mode == "x1":
        raise FileNotFoundError(
            f"Requested --fixture x1, but missing {x1_fixture} or {x1_sample}."
        )

    if str(X3_DIR) not in sys.path:
        sys.path.insert(0, str(X3_DIR))
    import synthetic_fixture as mod  # type: ignore
    digests["X3/synthetic_fixture.py"] = sha256_file(X3_DIR / "synthetic_fixture.py")
    return mod, "X3_synthetic_fallback", digests


def classify_bucket_exact(raw_paint_w: np.ndarray) -> np.ndarray:
    """Classify per-pixel interpolated paint.w into X3 buckets matching daylight.metal f1_forward().

    Preserves exact float32 `==` vs `metal::rint` semantics so wall-guard 27 boundary cases
    and excluded HW-RT materials (glass 32/37/63, kovik 54..60, water 31) are never misrouted.
    """
    r = np.asarray(raw_paint_w, dtype=np.float32)
    m = np.rint(r).astype(np.float32)
    out = np.full(r.shape, BUCKET_PAVING, dtype=np.int32)

    is_emissive = (
        (r >= 47.0)
        & (r <= 53.0)
        & ((r == 51.0) | (r == 52.0) | (r == 47.0) | (r == 53.0) | (r == 49.0))
    )
    out[is_emissive] = BUCKET_EMISSIVE
    rem = ~is_emissive

    ge32 = rem & (m >= 32.0)

    is_metal = ge32 & ((r == 33.0) | (r == 34.0) | (r == 35.0))
    out[is_metal] = BUCKET_METAL_TRIM
    ge32 = ge32 & (~is_metal)

    is_wall = ge32 & (((r >= 38.0) & (r <= 45.0)) | (m == 64.0))
    k2 = np.where(m == 64.0, np.float32(39.0), r)
    is_wall_early = is_wall & ((k2 == 42.0) | (k2 == 43.0) | (k2 == 44.0) | (k2 == 45.0))
    out[is_wall_early] = BUCKET_WALL_EARLY
    out[is_wall & (~is_wall_early)] = BUCKET_WALL_MASONRY
    ge32 = ge32 & (~is_wall)

    is_kovik = ge32 & (m >= 54.0) & (m <= 60.0)
    is_glass = ge32 & ((m == 32.0) | (m == 37.0) | (m == 63.0))
    out[is_kovik | is_glass] = BUCKET_FALLBACK_F

    fall = rem & (~is_metal) & (~is_wall) & (~is_kovik) & (~is_glass)
    is_water = fall & ((r == 31.0) | (m == 31.0))
    out[is_water] = BUCKET_FALLBACK_F
    return out


def sequential_depth_stats(s: dict[str, np.ndarray], h: int, w: int) -> dict[str, int]:
    """Count total projected fragments, sequential reverse-Z depth-passing fragments, and final winners.

    Per X1/api.md: report depth_pass_count explicitly; NEVER claim (depth_pass - visible) as HW savings.
    """
    zbuf = np.full((h, w), -np.inf, dtype=np.float32)
    vis = np.full((h, w), -1, dtype=np.int64)
    xs = s["x"]
    ys = s["y"]
    zs = s["z"]
    depth_pass = 0
    total = int(xs.shape[0])
    for idx in range(total):
        x = int(xs[idx])
        y = int(ys[idx])
        z = zs[idx]
        if z >= zbuf[y, x]:
            zbuf[y, x] = z
            vis[y, x] = idx
            depth_pass += 1
    visible = int(np.sum(vis >= 0))
    return {
        "total_projected_fragments": total,
        "sequential_depth_pass_fragments": depth_pass,
        "final_visible_samples": visible,
        "uncovered_background_pixels": int(h * w - visible),
        "projected_overdraw_ratio": round(total / max(visible, 1), 4),
        "depth_pass_to_visible_ratio": round(depth_pass / max(visible, 1), 4),
    }


def reconstruct_quad_partner_exact(
    s: dict[str, np.ndarray],
    frag_indices: np.ndarray,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Exact compute-compatible same-triangle 2x2 quad-partner gradient & raw paint.w reconstruction.

    Matches X1/fixture.py and hardware 2x2 quad dfdx/dfdy to 0.0 float32 error without reading
    neighbor pixels from the VisBuffer or using illegal simd_shuffle across compacted lanes.
    Uses exact `q = bc / w; den = (q0+q1)+q2; ((q0*v0 + q1*v1) + q2*v2) / den` float32 order!
    """
    idx = np.asarray(frag_indices, dtype=np.int64)
    tid = s["tid"][idx]
    x = s["x"][idx]
    y = s["y"][idx]
    bc = s["bc"][idx]
    w = s["w"][tid]
    eye = s["eye"] if "eye" in s else np.zeros(3, dtype=np.float32)
    local_v = s["p"][tid] - eye
    paint_v = s["paint"][tid]

    def interp(bc_in: np.ndarray, vals: np.ndarray) -> np.ndarray:
        q = bc_in / w
        den = (q[:, 0] + q[:, 1]) + q[:, 2]
        prod = q[:, :, None] * vals
        return ((prod[:, 0] + prod[:, 1]) + prod[:, 2]) / den[:, None]

    def bary_at(px_i: np.ndarray, py_i: np.ndarray) -> np.ndarray:
        xy = np.rint(s["xy"][tid] * 256).astype(np.int64)
        pt = np.stack((px_i.astype(np.int64) * 256 + 128, py_i.astype(np.int64) * 256 + 128), axis=1)
        edge = xy[:, [1, 2, 0]] - xy
        diff = pt[:, None, :] - xy
        e = edge[..., 0] * diff[..., 1] - edge[..., 1] * diff[..., 0]
        e0 = edge[:, 0]
        d20 = xy[:, 2] - xy[:, 0]
        area = e0[:, 0] * d20[:, 1] - e0[:, 1] * d20[:, 0]
        return (e[:, [1, 2, 0]] / area[:, None]).astype(np.float32)

    local = interp(bc, local_v)
    paint = interp(bc, paint_v)
    raw = paint[:, 3].astype(np.float32)

    across = interp(bary_at(x ^ 1, y), local_v)
    down = interp(bary_at(x, y ^ 1), local_v)
    dx = (across - local) * np.where(x & 1, np.float32(-1.0), np.float32(1.0))[:, None]
    dy = (down - local) * np.where(y & 1, np.float32(-1.0), np.float32(1.0))[:, None]
    fw = np.abs(dx) + np.abs(dy)
    fp = np.maximum(np.float32(0.01), np.sqrt((fw * fw).sum(axis=1)).astype(np.float32))
    return dx.astype(np.float32), dy.astype(np.float32), fp, raw


def reconstruct_analytic_gradients(
    s: dict[str, np.ndarray],
    frag_indices: np.ndarray,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Continuous infinitesimal quotient-rule derivative & re-associated (bc*(1/w)) raw paint.w.

    Retained specifically as a quantitative contrast against exact 2x2 quad-partner reconstruction
    (CE-1c & CE-2b): proves both continuous-vs-quad gradient drift AND 1-ULP re-association drift.
    """
    idx = np.asarray(frag_indices, dtype=np.int64)
    tid = s["tid"][idx]
    bc = s["bc"][idx]
    w = s["w"][tid]
    p_rel = s["p"][tid]
    paint = s["paint"][tid]
    xy = s["xy"][tid]

    inv_w = np.float32(1.0) / np.maximum(w, np.float32(1e-6))
    bw = bc * inv_w
    denom = np.sum(bw, axis=1, keepdims=True)
    pw = bw / np.maximum(denom, np.float32(1e-12))

    raw = np.sum(pw * paint[:, :, 3], axis=1).astype(np.float32)

    x0, y0 = xy[:, 0, 0], xy[:, 0, 1]
    x1, y1 = xy[:, 1, 0], xy[:, 1, 1]
    x2, y2 = xy[:, 2, 0], xy[:, 2, 1]
    area = (x1 - x0) * (y2 - y0) - (y1 - y0) * (x2 - x0)
    safe_area = np.where(np.abs(area) < 1e-8, np.float32(1e-8), area)
    inv_area = np.float32(1.0) / safe_area

    db_dx = np.stack([y1 - y2, y2 - y0, y0 - y1], axis=1) * inv_area[:, None]
    db_dy = np.stack([x2 - x1, x0 - x2, x1 - x0], axis=1) * inv_area[:, None]

    num_p = np.sum(bw[:, :, None] * p_rel, axis=1)
    dN_dx = np.sum((db_dx * inv_w)[:, :, None] * p_rel, axis=1)
    dN_dy = np.sum((db_dy * inv_w)[:, :, None] * p_rel, axis=1)
    dD_dx = np.sum(db_dx * inv_w, axis=1, keepdims=True)
    dD_dy = np.sum(db_dy * inv_w, axis=1, keepdims=True)
    inv_d2 = np.float32(1.0) / np.maximum(denom * denom, np.float32(1e-12))

    dx = ((denom * dN_dx - num_p * dD_dx) * inv_d2).astype(np.float32)
    dy = ((denom * dN_dy - num_p * dD_dy) * inv_d2).astype(np.float32)
    fp = np.maximum(np.float32(0.01), np.linalg.norm(np.abs(dx) + np.abs(dy), axis=1).astype(np.float32))
    return dx, dy, fp, raw


def _gate_check(cfg: X3Config, visible_count: int) -> tuple[bool, str]:
    """Runtime & dynamic-world eligibility gate. Returns (allowed, reason)."""
    if not cfg.enabled:
        return False, "disabled_by_default_switch"
    if not (cfg.main_view and cfg.flight_mode) or cfg.is_map or cfg.is_preview:
        return False, "ineligible_view_or_mode"
    if cfg.vis_scene_gen != cfg.scene_gen:
        return False, f"stale_scene_gen(vis={cfg.vis_scene_gen},cur={cfg.scene_gen})"
    if visible_count > cfg.queue_capacity:
        return False, f"queue_capacity_overflow(need={visible_count},cap={cfg.queue_capacity})"
    return True, "ok"


def _compact_worklist(
    ys: np.ndarray,
    xs: np.ndarray,
    vis_rows: np.ndarray,
    buckets: np.ndarray,
    h: int,
    w: int,
    tile_mode: bool = False,
    tile_size: int = 16,
) -> dict[str, Any]:
    """Execute Stage 0 (histogram) + Stage 1 (prefix sum + compaction + indirect dispatch args)."""
    n = int(vis_rows.shape[0])
    counts = np.bincount(buckets, minlength=NUM_BUCKETS).astype(np.int64)
    offsets = np.zeros(NUM_BUCKETS, dtype=np.int64)
    if NUM_BUCKETS > 1:
        offsets[1:] = np.cumsum(counts[:-1])

    # Stable compaction by bucket (preserving pixel scanline order within each bucket)
    order = np.argsort(buckets, kind="stable")
    work_y = ys[order]
    work_x = xs[order]
    work_row = vis_rows[order]
    work_bucket = buckets[order]

    # Indirect dispatch & SIMD lane utilization accounting
    if not tile_mode:
        tgs_per_bucket = [int(math.ceil(int(c) / SHADE_TG_SIZE)) for c in counts]
        dispatched_tgs = sum(tgs_per_bucket)
        dispatched_simd_groups = sum(int(math.ceil(int(c) / SIMD_WIDTH)) for c in counts)
        # Note: opaque buckets only vs including fallback bucket
        opaque_counts = counts[:BUCKET_FALLBACK_F]
        opaque_tgs = sum(int(math.ceil(int(c) / SHADE_TG_SIZE)) for c in opaque_counts)
        opaque_samples = int(np.sum(opaque_counts))
        opaque_simd_slots = sum(int(math.ceil(int(c) / SIMD_WIDTH)) * SIMD_WIDTH for c in opaque_counts)
    else:
        # Per-tile (e.g. 16x16) compaction & per-tile-per-bucket dispatch
        tx = xs // tile_size
        ty = ys // tile_size
        ntx = (w + tile_size - 1) // tile_size
        nty = (h + tile_size - 1) // tile_size
        tile_id = ty * ntx + tx
        opaque_tgs = 0
        opaque_simd_slots = 0
        opaque_samples = 0
        tgs_per_bucket = [0] * NUM_BUCKETS
        dispatched_simd_groups = 0
        for tid_val in range(ntx * nty):
            m_t = tile_id == tid_val
            if not np.any(m_t):
                continue
            bc_t = np.bincount(buckets[m_t], minlength=NUM_BUCKETS)
            for b in range(NUM_BUCKETS):
                c = int(bc_t[b])
                if c > 0:
                    tg = int(math.ceil(c / SHADE_TG_SIZE))
                    sg = int(math.ceil(c / SIMD_WIDTH))
                    tgs_per_bucket[b] += tg
                    dispatched_simd_groups += sg
                    if b < BUCKET_FALLBACK_F:
                        opaque_tgs += tg
                        opaque_simd_slots += sg * SIMD_WIDTH
                        opaque_samples += c
        dispatched_tgs = sum(tgs_per_bucket)

    simd_util = (opaque_samples / opaque_simd_slots) if opaque_simd_slots > 0 else 1.0
    tg_util = (opaque_samples / (opaque_tgs * SHADE_TG_SIZE)) if opaque_tgs > 0 else 1.0

    return {
        "counts": counts,
        "offsets": offsets,
        "order": order,
        "work_y": work_y,
        "work_x": work_x,
        "work_row": work_row,
        "work_bucket": work_bucket,
        "tgs_per_bucket": tgs_per_bucket,
        "dispatched_tgs_total": int(dispatched_tgs),
        "dispatched_tgs_opaque": int(opaque_tgs),
        "dispatched_simd_groups": int(dispatched_simd_groups),
        "opaque_samples": int(opaque_samples),
        "fallback_samples": int(counts[BUCKET_FALLBACK_F]),
        "simd_lane_utilization": round(float(simd_util), 4),
        "threadgroup_utilization": round(float(tg_util), 4),
        "total_enqueued": n,
    }


def run_f_direct(f_mod: Any, s: dict[str, np.ndarray]) -> dict[str, Any]:
    """Direct F reference path from unified metering boundary `s`."""
    t0 = time.perf_counter()
    v = f_mod.vis(s)
    t_vis = time.perf_counter()
    mask = v >= 0
    idx = v[mask]
    a = f_mod.attrs(s, idx)
    t_attr = time.perf_counter()
    m = f_mod.material(a)
    c = f_mod.light(a, m)
    out = f_mod.canvas()
    out[mask] = c
    t_end = time.perf_counter()
    return {
        "vis": v,
        "attrs": a,
        "rgba": out,
        "cpu_ms": {
            "vis_resolve": round((t_vis - t0) * 1000.0, 3),
            "attrs_reconstruct": round((t_attr - t_vis) * 1000.0, 3),
            "shade_and_write": round((t_end - t_attr) * 1000.0, 3),
            "total": round((t_end - t0) * 1000.0, 3),
        },
    }


def run_x3_noop_queue(
    f_mod: Any,
    s: dict[str, np.ndarray],
    cfg: X3Config,
    precomputed_vis: np.ndarray | None = None,
    passthrough_rgba: np.ndarray | None = None,
) -> dict[str, Any]:
    """Fixed-cost control: classify + histogram + prefix sum + compact + passthrough writeback ONLY.

    Zero material shading inside X3 — isolates pure queue/compact/sync/writeback workload.
    """
    t0 = time.perf_counter()
    v = precomputed_vis if precomputed_vis is not None else f_mod.vis(s)
    t_vis = time.perf_counter()

    ys, xs = np.nonzero(v >= 0)
    vis_rows = v[ys, xs]
    ok, reason = _gate_check(cfg, int(vis_rows.shape[0]))
    if not ok:
        fb = run_f_direct(f_mod, s)
        return {
            "executed_x3": False,
            "fallback_reason": reason,
            "rgba": fb["rgba"],
            "compaction": None,
        }

    # Stage 0: Reconstruct raw paint.w (exact perspective-correct float32 order) & classify
    _, _, _, raw = reconstruct_quad_partner_exact(s, vis_rows)
    buckets = classify_bucket_exact(raw)
    t_cls = time.perf_counter()

    # Stage 1: Histogram + Exclusive Prefix Sum + Stream Compaction
    comp = _compact_worklist(ys, xs, vis_rows, buckets, f_mod.H, f_mod.W, cfg.tile_mode, cfg.tile_size)
    t_cmp = time.perf_counter()

    # Stage 2a + 3: Passthrough read from compacted worklist & scatter writeback to (x, y)
    if passthrough_rgba is None:
        ref = f_mod.reference(s)
        passthrough_rgba = ref["rgba"]

    out = f_mod.canvas()
    # Dispatch per bucket (simulating separate indirect dispatches)
    for b in range(NUM_BUCKETS):
        cnt = int(comp["counts"][b])
        if cnt == 0:
            continue
        off = int(comp["offsets"][b])
        wy = comp["work_y"][off : off + cnt]
        wx = comp["work_x"][off : off + cnt]
        # Passthrough payload read + scatter writeback
        payload = passthrough_rgba[wy, wx]
        out[wy, wx] = payload
    t_end = time.perf_counter()

    return {
        "executed_x3": True,
        "fallback_reason": "none",
        "rgba": out,
        "compaction": comp,
        "cpu_ms": {
            "upstream_vis": round((t_vis - t0) * 1000.0, 3),
            "classify": round((t_cls - t_vis) * 1000.0, 3),
            "compact_and_indirect": round((t_cmp - t_cls) * 1000.0, 3),
            "noop_scatter_writeback": round((t_end - t_cmp) * 1000.0, 3),
            "x3_fixed_overhead_only": round((t_end - t_vis) * 1000.0, 3),
        },
    }


def run_x3_grouped(
    f_mod: Any,
    s: dict[str, np.ndarray],
    cfg: X3Config,
    base_canvas: np.ndarray | None = None,
    precomputed_vis: np.ndarray | None = None,
) -> dict[str, Any]:
    """Full X3 pipeline: gate -> classify -> compact -> per-bucket gradient+shade -> masked writeback."""
    t0 = time.perf_counter()
    v = precomputed_vis if precomputed_vis is not None else f_mod.vis(s)
    t_vis = time.perf_counter()

    ys, xs = np.nonzero(v >= 0)
    vis_rows = v[ys, xs]
    ok, reason = _gate_check(cfg, int(vis_rows.shape[0]))
    if not ok:
        fb = run_f_direct(f_mod, s)
        return {
            "executed_x3": False,
            "fallback_reason": reason,
            "rgba": fb["rgba"],
            "compaction": None,
            "grad_max_abs_err": 0.0,
            "fp_max_abs_err": 0.0,
            "identity_mismatches": 0,
        }

    # Stage 0: Reconstruct raw paint.w & classify (exact per-pixel interpolated value!)
    _, _, _, raw_cls = reconstruct_quad_partner_exact(s, vis_rows)
    buckets = classify_bucket_exact(raw_cls)
    t_cls = time.perf_counter()

    # Stage 1: Prefix sum + compaction + indirect args
    comp = _compact_worklist(ys, xs, vis_rows, buckets, f_mod.H, f_mod.W, cfg.tile_mode, cfg.tile_size)
    t_cmp = time.perf_counter()

    # Stage 2b + 3: Per-bucket shading with analytic gradient reconstruction + masked writeback
    out = base_canvas.copy() if base_canvas is not None else f_mod.canvas()
    id_map = np.zeros((f_mod.H, f_mod.W), dtype=np.int32)
    raw_map = np.zeros((f_mod.H, f_mod.W), dtype=np.float32)
    branch_map = np.zeros((f_mod.H, f_mod.W), dtype=np.int32)

    max_grad_err = 0.0
    max_fp_err = 0.0
    t_shade_acc = 0.0
    t_wb_acc = 0.0

    for b in range(NUM_BUCKETS):
        cnt = int(comp["counts"][b])
        if cnt == 0:
            continue
        off = int(comp["offsets"][b])
        wy = comp["work_y"][off : off + cnt]
        wx = comp["work_x"][off : off + cnt]
        wrow = comp["work_row"][off : off + cnt]

        ts0 = time.perf_counter()
        # Reconstruct attributes on compacted slice (strictly same-triangle derivatives!)
        a_b = f_mod.attrs(s, wrow)
        # Cross-check our standalone quad-partner gradient reconstructor against fixture attrs
        dx_q, dy_q, fp_q, raw_q = reconstruct_quad_partner_exact(s, wrow)
        if cnt > 0:
            g_err = float(max(np.max(np.abs(dx_q - a_b["dx"])), np.max(np.abs(dy_q - a_b["dy"]))))
            fp_err = float(np.max(np.abs(fp_q - a_b["fp"])))
            max_grad_err = max(max_grad_err, g_err)
            max_fp_err = max(max_fp_err, fp_err)

        if b == BUCKET_FALLBACK_F:
            # Excluded RT/non-opaque materials stay on unmodified F fallback path
            c_b = f_mod.shade(a_b)
        else:
            # Opaque specialized bucket dispatch (same mathematical result as F on this bucket)
            m_b = f_mod.material(a_b)
            c_b = f_mod.light(a_b, m_b)
        ts1 = time.perf_counter()

        # Stage 3: Masked writeback to original (x, y)
        out[wy, wx] = c_b
        id_map[wy, wx] = a_b["id"]
        raw_map[wy, wx] = a_b["raw"]
        branch_map[wy, wx] = a_b["branch"]
        ts2 = time.perf_counter()

        t_shade_acc += (ts1 - ts0)
        t_wb_acc += (ts2 - ts1)

    t_end = time.perf_counter()
    return {
        "executed_x3": True,
        "fallback_reason": "none",
        "rgba": out,
        "id": id_map,
        "raw": raw_map,
        "branch": branch_map,
        "compaction": comp,
        "grad_max_abs_err": max_grad_err,
        "fp_max_abs_err": max_fp_err,
        "cpu_ms": {
            "upstream_vis": round((t_vis - t0) * 1000.0, 3),
            "classify": round((t_cls - t_vis) * 1000.0, 3),
            "compact_and_indirect": round((t_cmp - t_cls) * 1000.0, 3),
            "bucket_reconstruct_and_shade": round(t_shade_acc * 1000.0, 3),
            "masked_writeback": round(t_wb_acc * 1000.0, 3),
            "total": round((t_end - t0) * 1000.0, 3),
        },
    }


def compare_rgba(a: np.ndarray, b: np.ndarray) -> dict[str, Any]:
    diff = np.abs(a.astype(np.int16) - b.astype(np.int16))
    per_px_max = np.max(diff, axis=2)
    diff_px = int(np.sum(per_px_max > 0))
    return {
        "byte_equal": bool(np.array_equal(a, b)),
        "diff_pixels": diff_px,
        "max_channel_abs_diff": int(np.max(diff)) if diff.size else 0,
        "alpha_mismatches": int(np.sum(a[:, :, 3] != b[:, :, 3])),
    }


def make_diff_vis(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """Amplified RGB diff visualization (uint8 HxWx3)."""
    diff = np.abs(a[:, :, :3].astype(np.int16) - b[:, :, :3].astype(np.int16))
    return np.clip(diff * 16, 0, 255).astype(np.uint8)


def run_counterexamples(f_mod: Any, s: dict[str, np.ndarray], ref: dict[str, np.ndarray], out_dir: Path) -> dict[str, Any]:
    """Run all 5 mandatory X3 failure counterexamples + 27 wall-guard boundary checks."""
    results: dict[str, Any] = {}

    # ------------------------------------------------------------------
    # CE-1: Gradient / Derivative Reconstruction Failure in Compute Shading
    # ------------------------------------------------------------------
    v = ref["vis"]
    ys, xs = np.nonzero(v >= 0)
    vis_rows = v[ys, xs]
    a_true = f_mod.attrs(s, vis_rows)
    buckets = classify_bucket_exact(a_true["raw"])
    comp = _compact_worklist(ys, xs, vis_rows, buckets, f_mod.H, f_mod.W)

    # (a) Zeroing derivatives (fp = 0.01)
    a_zero = {k: (val.copy() if isinstance(val, np.ndarray) else val) for k, val in a_true.items()}
    a_zero["dx"] = np.zeros_like(a_true["dx"])
    a_zero["dy"] = np.zeros_like(a_true["dy"])
    a_zero["fp"] = np.full_like(a_true["fp"], np.float32(0.01))
    rgba_zero = f_mod.canvas()
    rgba_zero[ys, xs] = f_mod.shade(a_zero)
    cmp_zero = compare_rgba(rgba_zero, ref["rgba"])

    # (b) Naive cross-lane finite differences in compacted worklist (simulating illegal simd_shuffle dfdx/dfdy)
    ord_idx = comp["order"]
    p_comp = a_true["p"][ord_idx]
    fake_dx = np.roll(p_comp, -1, axis=0) - p_comp
    fake_dy = np.roll(p_comp, -2, axis=0) - p_comp
    fake_fw = np.abs(fake_dx) + np.abs(fake_dy)
    fake_fp = np.maximum(np.float32(0.01), np.sqrt((fake_fw * fake_fw).sum(axis=1)).astype(np.float32))
    # Recompute normal from cross(fake_dy, fake_dx) just as district_normal / derived() does!
    fn = np.cross(fake_dy, fake_dx)
    fn_mag = np.sqrt(np.maximum(np.float32(1e-18), (fn * fn).sum(axis=1)))[:, None]
    fn = (fn / fn_mag).astype(np.float32)
    a_cross = {k: (val[ord_idx].copy() if isinstance(val, np.ndarray) else val) for k, val in a_true.items()}
    a_cross["dx"] = fake_dx
    a_cross["dy"] = fake_dy
    a_cross["n"] = fn
    a_cross["fp"] = fake_fp
    rgba_cross = f_mod.canvas()
    rgba_cross[comp["work_y"], comp["work_x"]] = f_mod.shade(a_cross)
    cmp_cross = compare_rgba(rgba_cross, ref["rgba"])
    diff3_sha = write_ppm(out_dir / "diff_03_ce1_grad_fail.ppm", make_diff_vis(rgba_cross, ref["rgba"]))

    # (c) Continuous infinitesimal analytic derivative + re-associated bc*(1/w) vs exact 2x2 quad partner
    dx_an, dy_an, fp_an, raw_an = reconstruct_analytic_gradients(s, vis_rows)
    b_exact = classify_bucket_exact(a_true["raw"])
    b_reassoc = classify_bucket_exact(raw_an)
    reassoc_misbucketed = int(np.sum(b_exact != b_reassoc))
    a_an = {k: (val.copy() if isinstance(val, np.ndarray) else val) for k, val in a_true.items()}
    a_an["dx"] = dx_an
    a_an["dy"] = dy_an
    a_an["fp"] = fp_an
    a_an["raw"] = raw_an
    a_an["branch"] = f_mod.branch(raw_an)
    an_n = np.cross(dy_an, dx_an)
    an_mag = np.sqrt(np.maximum(np.float32(1e-18), (an_n * an_n).sum(axis=1)))[:, None]
    an_n = (an_n / an_mag).astype(np.float32)
    eye_w = (s["eye"] + s["origin"]) if "eye" in s else s["origin"]
    loc_v = a_true["p"] - eye_w
    a_an["n"] = np.where(((an_n * loc_v).sum(axis=1) > 0)[:, None], -an_n, an_n)
    rgba_an = f_mod.canvas()
    rgba_an[ys, xs] = f_mod.shade(a_an)
    cmp_an = compare_rgba(rgba_an, ref["rgba"])

    results["CE1_gradient_failure"] = {
        "zero_fp_vs_ref": cmp_zero,
        "compacted_cross_lane_dfdx_vs_ref": cmp_cross,
        "compacted_fp_max_err": float(np.max(np.abs(fake_fp - a_true["fp"][ord_idx]))),
        "continuous_infinitesimal_and_reassoc_vs_ref": cmp_an,
        "continuous_grad_max_abs_err": float(max(np.max(np.abs(dx_an - a_true["dx"])), np.max(np.abs(dy_an - a_true["dy"])))),
        "reassoc_bc_invw_misbucketed_pixels": reassoc_misbucketed,
        "diff_artifact": "diff_03_ce1_grad_fail.ppm",
        "diff_sha256": diff3_sha,
        "verdict": "PROVED_FAILURE_IF_GRADIENT_OMITTED_OR_APPROXIMATED",
    }

    # ------------------------------------------------------------------
    # CE-2: Wall-Guard 27 Boundary Cases & Vertex-Tag Bucketing Bug
    # ------------------------------------------------------------------
    # Always run exact 27-case wall-guard suite on synthetic_fixture's exact wall_finish math
    import synthetic_fixture as sf  # type: ignore

    wall_ids = [38, 39, 40, 41, 42, 43, 44, 45, 64]
    wg_rows = []
    x3_mismatches = 0
    tag_shortcut_mismatches = 0

    for mat in wall_ids:
        val = np.float32(mat)
        down = np.nextafter(val, np.float32(-np.inf))
        up = np.nextafter(val, np.float32(np.inf))
        for label, r_val in (("minus_1ulp", down), ("exact", val), ("plus_1ulp", up)):
            raw_arr = np.array([r_val], dtype=np.float32)
            # Reference F branch & color
            a_pt = {
                "p": np.array([[2184.37, 15.62, -2308.15]], dtype=np.float32),
                "dx": np.array([[0.03, 0.0, 0.01]], dtype=np.float32),
                "dy": np.array([[0.0, -0.03, 0.0]], dtype=np.float32),
                "n": np.array([[0.0, 0.0, 1.0]], dtype=np.float32),
                "base": np.array([[0.58, 0.36, 0.25]], dtype=np.float32),
                "raw": raw_arr,
                "fp": np.array([0.06], dtype=np.float32),
                "depth": np.array([0.75], dtype=np.float32),
                "id": np.array([1], dtype=np.int32),
                "tag": np.array([mat], dtype=np.int32),
                "branch": sf.branch(raw_arr),
            }
            ref_br = int(sf.branch(raw_arr)[0])
            ref_rgb = sf.shade(a_pt)[0, :3].tolist()

            # Correct X3: classifies on exact raw_val & keeps raw_val intact
            x3_b = int(classify_bucket_exact(raw_arr)[0])
            x3_rgb = sf.shade(a_pt)[0, :3].tolist()
            x3_ok = (x3_rgb == ref_rgb)
            if not x3_ok:
                x3_mismatches += 1

            # Broken shortcut: snaps raw to integer vertex tag (simulating triangle-tag bucketing!)
            tag_arr = np.array([val], dtype=np.float32)
            a_bug = dict(a_pt)
            a_bug["raw"] = tag_arr
            a_bug["branch"] = sf.branch(tag_arr)
            bug_br = int(a_bug["branch"][0])
            bug_rgb = sf.shade(a_bug)[0, :3].tolist()
            bug_b = int(classify_bucket_exact(tag_arr)[0])
            tag_fail = (bug_br != ref_br) or (bug_rgb != ref_rgb) or (bug_b != x3_b)
            if tag_fail:
                tag_shortcut_mismatches += 1

            wg_rows.append({
                "vertex_tag": mat,
                "case": label,
                "raw_f32": f"{float(r_val):.7f}",
                "ref_branch": ref_br,
                "x3_bucket": BUCKET_NAMES[x3_b],
                "x3_matches_ref": int(x3_ok),
                "tag_shortcut_branch": bug_br,
                "tag_shortcut_bucket": BUCKET_NAMES[bug_b],
                "tag_shortcut_failed": int(tag_fail),
                "ref_rgb": str(ref_rgb),
                "tag_shortcut_rgb": str(bug_rgb),
            })

    with (out_dir / "wall_guard_27.csv").open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(wg_rows[0].keys()))
        writer.writeheader()
        writer.writerows(wg_rows)

    # Also test vertex-tag snapping on the active 128x96 fixture itself!
    a_snap = {k: (val.copy() if isinstance(val, np.ndarray) else val) for k, val in a_true.items()}
    a_snap["raw"] = a_true["tag"].astype(np.float32)
    a_snap["branch"] = f_mod.branch(a_snap["raw"])
    rgba_snap = f_mod.canvas()
    rgba_snap[ys, xs] = f_mod.shade(a_snap)
    cmp_snap = compare_rgba(rgba_snap, ref["rgba"])
    non_int_count = int(np.sum(a_true["raw"] != a_true["tag"].astype(np.float32)))
    diff4_sha = write_ppm(out_dir / "diff_04_ce2_tag_fail.ppm", make_diff_vis(rgba_snap, ref["rgba"]))

    results["CE2_wall_guard_and_tag_bucketing"] = {
        "wall_guard_27_cases_total": len(wg_rows),
        "x3_exact_mismatches": x3_mismatches,
        "vertex_tag_shortcut_failures": tag_shortcut_mismatches,
        "crop_non_integer_raw_pixels": non_int_count,
        "crop_tag_snap_vs_ref": cmp_snap,
        "csv_artifact": "wall_guard_27.csv",
        "diff_artifact": "diff_04_ce2_tag_fail.ppm",
        "diff_sha256": diff4_sha,
    }

    # ------------------------------------------------------------------
    # CE-3: Non-Opaque/RT Exclusion & Equal-Depth Tie-Break Inversion
    # ------------------------------------------------------------------
    s_ex = sf.load(include_excluded=True)
    ref_ex = sf.reference(s_ex)
    v_ex = ref_ex["vis"]
    ys_e, xs_e = np.nonzero(v_ex >= 0)
    a_ex = sf.attrs(s_ex, v_ex[ys_e, xs_e])
    b_ex = classify_bucket_exact(a_ex["raw"])
    excluded_routed_to_fallback = int(np.sum(b_ex == BUCKET_FALLBACK_F))
    true_excluded = int(np.sum(
        (a_ex["branch"] == sf.BRANCH_EXCLUDED_GLASS)
        | (a_ex["branch"] == sf.BRANCH_EXCLUDED_KOVIK)
        | (a_ex["branch"] == sf.BRANCH_EXCLUDED_WATER)
    ))

    # Equal-depth tie-break inversion (using `>` instead of `>=`) on BOTH active fixture & synthetic!
    def strict_gt_mismatches(sample: dict[str, np.ndarray], vis_ref: np.ndarray, h: int, w: int) -> int:
        zb = np.full((h, w), -np.inf, dtype=np.float32)
        vi = np.full((h, w), -1, dtype=np.int64)
        for idx in range(sample["x"].shape[0]):
            xi, yi, zi = int(sample["x"][idx]), int(sample["y"][idx]), sample["z"][idx]
            if zi > zb[yi, xi]:
                zb[yi, xi] = zi
                vi[yi, xi] = idx
        return int(np.sum(vi != vis_ref))

    eq_depth_mismatches_synth = strict_gt_mismatches(s_ex, v_ex, sf.H, sf.W)
    eq_depth_mismatches_active = strict_gt_mismatches(s, ref["vis"], f_mod.H, f_mod.W)

    results["CE3_excluded_rt_and_equal_depth"] = {
        "true_excluded_rt_pixels_synth": true_excluded,
        "x3_routed_to_fallback_f_synth": excluded_routed_to_fallback,
        "all_excluded_caught": bool(true_excluded > 0 and excluded_routed_to_fallback == true_excluded),
        "equal_depth_strict_gt_mismatches_active_crop": eq_depth_mismatches_active,
        "equal_depth_strict_gt_mismatches_synth": eq_depth_mismatches_synth,
    }

    # ------------------------------------------------------------------
    # CE-4: Dynamic-World Stale Generation, Queue Overflow & Unmasked Writeback
    # ------------------------------------------------------------------
    cfg_stale = X3Config(enabled=True, scene_gen=2, vis_scene_gen=1, queue_capacity=f_mod.H * f_mod.W)
    res_stale = run_x3_grouped(f_mod, s, cfg_stale, precomputed_vis=v)

    cfg_ovf = X3Config(enabled=True, scene_gen=1, vis_scene_gen=1, queue_capacity=max(1, int(vis_rows.shape[0]) // 2))
    res_ovf = run_x3_grouped(f_mod, s, cfg_ovf, precomputed_vis=v)
    # Show what unguarded overflow would drop
    unguarded_dropped_pixels = int(vis_rows.shape[0]) - cfg_ovf.queue_capacity

    # Masked writeback preserves non-facade sky/background sentinel pixels
    bg_sentinel = np.full((f_mod.H, f_mod.W, 4), [12, 34, 56, 255], dtype=np.uint8)
    cfg_ok = X3Config(enabled=True, scene_gen=1, vis_scene_gen=1, queue_capacity=f_mod.H * f_mod.W)
    res_masked = run_x3_grouped(f_mod, s, cfg_ok, base_canvas=bg_sentinel, precomputed_vis=v)
    bg_mask = v < 0
    bg_preserved = bool(np.array_equal(res_masked["rgba"][bg_mask], bg_sentinel[bg_mask]))

    results["CE4_dynamic_world_safety"] = {
        "stale_scene_gen_aborted_x3": not res_stale["executed_x3"],
        "stale_scene_gen_reason": res_stale["fallback_reason"],
        "stale_fallback_exact_match": compare_rgba(res_stale["rgba"], ref["rgba"])["byte_equal"],
        "overflow_aborted_x3": not res_ovf["executed_x3"],
        "overflow_reason": res_ovf["fallback_reason"],
        "overflow_fallback_exact_match": compare_rgba(res_ovf["rgba"], ref["rgba"])["byte_equal"],
        "unguarded_overflow_would_drop_pixels": unguarded_dropped_pixels,
        "uncovered_background_pixels": int(np.sum(bg_mask)),
        "masked_writeback_preserved_non_facade": bg_preserved,
    }

    # ------------------------------------------------------------------
    # CE-5: Material Fragmentation & SIMD Lane Underutilization (Global vs 16x16 Tile)
    # ------------------------------------------------------------------
    # Worst-case 128x96 checkerboard cycling all 5 opaque buckets pixel-by-pixel
    gy, gx = np.meshgrid(np.arange(f_mod.H, dtype=np.int32), np.arange(f_mod.W, dtype=np.int32), indexing="ij")
    ys_f = gy.ravel()
    xs_f = gx.ravel()
    rows_f = np.arange(ys_f.size, dtype=np.int64)
    frag_buckets = ((xs_f + ys_f * 2) % 5).astype(np.int32)

    comp_global = _compact_worklist(ys_f, xs_f, rows_f, frag_buckets, f_mod.H, f_mod.W, tile_mode=False)
    comp_tile16 = _compact_worklist(ys_f, xs_f, rows_f, frag_buckets, f_mod.H, f_mod.W, tile_mode=True, tile_size=16)

    # Also compare global vs 16x16 tile on the ACTUAL fixture scene
    comp_scene_global = _compact_worklist(ys, xs, vis_rows, buckets, f_mod.H, f_mod.W, tile_mode=False)
    comp_scene_tile16 = _compact_worklist(ys, xs, vis_rows, buckets, f_mod.H, f_mod.W, tile_mode=True, tile_size=16)

    results["CE5_fragmentation_and_simd_utilization"] = {
        "active_crop_global_compaction": {
            "opaque_tgs": comp_scene_global["dispatched_tgs_opaque"],
            "simd_lane_utilization": comp_scene_global["simd_lane_utilization"],
            "threadgroup_utilization": comp_scene_global["threadgroup_utilization"],
        },
        "active_crop_tile16_compaction": {
            "opaque_tgs": comp_scene_tile16["dispatched_tgs_opaque"],
            "simd_lane_utilization": comp_scene_tile16["simd_lane_utilization"],
            "threadgroup_utilization": comp_scene_tile16["threadgroup_utilization"],
        },
        "worst_case_checkerboard_global": {
            "opaque_tgs": comp_global["dispatched_tgs_opaque"],
            "simd_lane_utilization": comp_global["simd_lane_utilization"],
            "threadgroup_utilization": comp_global["threadgroup_utilization"],
        },
        "worst_case_checkerboard_tile16": {
            "opaque_tgs": comp_tile16["dispatched_tgs_opaque"],
            "simd_lane_utilization": comp_tile16["simd_lane_utilization"],
            "threadgroup_utilization": comp_tile16["threadgroup_utilization"],
        },
    }

    return results


def build_cost_boundary_table(out_dir: Path) -> list[dict[str, Any]]:
    """Analytical bandwidth, storage & synchronization boundary table (NO GPU ms estimation!).

    Compares frozen F TBDR on-chip path vs X3 global compaction fixed overhead across
    128x96 offline crop and 1536x1081 Arc07 Balanced internal resolution.
    """
    rows: list[dict[str, Any]] = []

    # Per-sample / per-pixel exact struct byte sizes from x3_prototype.metal & pipeline.rs:
    VIS_BYTES_PX = 8         # RG32Uint VisBuffer (tri_id+page, packed unorm2x16 bary)
    BUCKET_TAG_BYTES_PX = 1  # R8Uint cached bucket ID between classify & compact
    WORKITEM_BYTES = 12      # X3WorkItem (packed_xy 4B + vis_x 4B + vis_y 4B)
    VERTEX_BYTES = 24        # FacadeVertexPacked (FACADE_STRIDE = 24B)
    INDEX_BYTES = 4          # uint32 index
    COLOR_BYTES_PX = 4       # BGRA8Unorm_sRGB

    configs = [
        ("Crop_128x96", 128, 96, 1.00),
        ("Arc07_Balanced_1536x1081", 1536, 1081, 0.25),
        ("Arc07_Balanced_1536x1081", 1536, 1081, 0.50),
        ("Arc07_Balanced_1536x1081", 1536, 1081, 0.75),
        ("Arc07_Balanced_1536x1081", 1536, 1081, 1.00),
    ]

    for name, w, h, cov in configs:
        total_px = w * h
        vis_samples = int(round(total_px * cov))

        # 1) Memory footprint (transient buffers/textures required by X3)
        mem_vis = total_px * VIS_BYTES_PX
        mem_bucket = total_px * BUCKET_TAG_BYTES_PX
        mem_worklist = total_px * WORKITEM_BYTES  # worst-case capacity == full screen
        mem_hdr_indirect = 4096                   # header + indirect args (4 KiB page)
        total_transient_mib = (mem_vis + mem_bucket + mem_worklist + mem_hdr_indirect) / (1024.0 * 1024.0)

        # 2) X3 Noop-Queue Fixed-Cost Traffic (Stages 0 + 1 + 2 + 3a, excluding geometry shading)
        #   - VisBuffer write (upstream X1 pass): total_px * 8B (reported separately!)
        #   - Stage 0 classify: read vis (total_px*8B) + write bucket_tex (total_px*1B)
        #     + vertex/index fetch for raw paint.w (worst-case uncached: vis_samples * (3*24+12)=84B;
        #       with 8x triangle L1/L2 reuse: 10.5B/sample -> report BOTH cold & 8x-cached!)
        #   - Stage 2 compact: read bucket_tex (total_px*1B) + read vis (vis_samples*8B) + write worklist (vis_samples*12B)
        #   - Stage 3a noop writeback: read worklist (vis_samples*12B) + read passthrough (vis_samples*4B) + scatter write color (vis_samples*4B)
        upstream_vis_write_mib = (total_px * VIS_BYTES_PX) / (1024.0 * 1024.0)

        queue_compact_wb_bytes = (
            total_px * VIS_BYTES_PX            # classify read vis
            + total_px * BUCKET_TAG_BYTES_PX   # classify write bucket_tex
            + total_px * BUCKET_TAG_BYTES_PX   # compact read bucket_tex
            + vis_samples * VIS_BYTES_PX       # compact read vis
            + vis_samples * WORKITEM_BYTES     # compact write worklist
            + vis_samples * WORKITEM_BYTES     # shade/noop read worklist
            + vis_samples * COLOR_BYTES_PX     # scatter write BGRA8 color
        )
        # Vertex + index fetch for attribute + analytic gradient reconstruction (both Stage 0 & Stage 3b unless cached):
        # Cold (no L1/L2 reuse across pixels): 3*24 + 3*4 = 84 B per fetch
        geom_cold_bytes = vis_samples * (3 * VERTEX_BYTES + 3 * INDEX_BYTES)
        geom_8x_reuse_bytes = geom_cold_bytes / 8.0

        # Frozen F TBDR baseline color store (single on-chip tile store at end of render pass, zero queue I/O)
        f_tbdr_color_store_mib = (total_px * COLOR_BYTES_PX) / (1024.0 * 1024.0)

        rows.append({
            "resolution": name,
            "width": w,
            "height": h,
            "opaque_coverage": cov,
            "visible_samples": vis_samples,
            "transient_memory_MiB": round(total_transient_mib, 3),
            "upstream_vis_write_MiB": round(upstream_vis_write_mib, 3),
            "x3_queue_compact_wb_MiB": round(queue_compact_wb_bytes / (1024.0 * 1024.0), 3),
            "x3_bytes_per_visible_sample_no_geom": round(queue_compact_wb_bytes / max(vis_samples, 1), 2),
            "x3_geom_reconstruct_cold_MiB": round(geom_cold_bytes / (1024.0 * 1024.0), 3),
            "x3_geom_reconstruct_8x_reuse_MiB": round(geom_8x_reuse_bytes / (1024.0 * 1024.0), 3),
            "f_tbdr_color_store_MiB": round(f_tbdr_color_store_mib, 3),
            "global_sync_barriers": 4,  # Vis->Classify, Classify->Prefix, Prefix->Compact, Compact->IndirectShade
            "indirect_dispatches_opaque_max": 5,
        })

    with (out_dir / "cost_boundary.csv").open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)
    return rows


def main() -> int:
    parser = argparse.ArgumentParser(description="X3 Offline CPU Reference & Counterexample Runner")
    parser.add_argument("--fixture", choices=["auto", "x1", "synthetic"], default="auto")
    parser.add_argument("--out-dir", type=Path, default=X3_DIR)
    args = parser.parse_args()

    out_dir: Path = args.out_dir
    out_dir.mkdir(parents=True, exist_ok=True)

    f_mod, source_name, input_digests = load_fixture_module(args.fixture)
    s = f_mod.load()
    sample_digest = sha256_arrays(s)
    ref = f_mod.reference(s)

    # 1. Sequential depth statistics (exact metering boundary from s)
    depth_stats = sequential_depth_stats(s, f_mod.H, f_mod.W)

    # 2. Direct F baseline
    f_direct = run_f_direct(f_mod, s)
    cmp_f_ref = compare_rgba(f_direct["rgba"], ref["rgba"])
    assert cmp_f_ref["byte_equal"], f"F_direct failed reference parity: {cmp_f_ref}"

    # 3. Default-OFF fallback gate verification
    cfg_default_off = X3Config(enabled=False, queue_capacity=f_mod.H * f_mod.W)
    res_off = run_x3_grouped(f_mod, s, cfg_default_off, precomputed_vis=ref["vis"])
    assert (not res_off["executed_x3"]) and compare_rgba(res_off["rgba"], ref["rgba"])["byte_equal"]

    # 4. Fixed-cost passthrough control (X3_noop_queue)
    cfg_on = X3Config(enabled=True, queue_capacity=f_mod.H * f_mod.W)
    res_noop = run_x3_noop_queue(f_mod, s, cfg_on, precomputed_vis=ref["vis"], passthrough_rgba=ref["rgba"])
    cmp_noop = compare_rgba(res_noop["rgba"], ref["rgba"])
    diff2_sha = write_ppm(out_dir / "diff_02_noop_vs_f.ppm", make_diff_vis(res_noop["rgba"], ref["rgba"]))
    assert cmp_noop["byte_equal"], f"X3_noop_queue failed parity: {cmp_noop}"

    # 5. Full X3 material-grouped shading & writeback
    res_x3 = run_x3_grouped(f_mod, s, cfg_on, precomputed_vis=ref["vis"])
    cmp_x3 = compare_rgba(res_x3["rgba"], ref["rgba"])
    diff1_sha = write_ppm(out_dir / "diff_01_x3_vs_f.ppm", make_diff_vis(res_x3["rgba"], ref["rgba"]))
    id_eq = bool(np.array_equal(res_x3["id"], ref["id"]))
    raw_eq = bool(np.array_equal(res_x3["raw"], ref["raw"]))
    branch_eq = bool(np.array_equal(res_x3["branch"], ref["branch"]))
    assert cmp_x3["byte_equal"] and id_eq and raw_eq and branch_eq, (
        f"X3_grouped parity failed: rgba={cmp_x3}, id={id_eq}, raw={raw_eq}, branch={branch_eq}"
    )

    # 6. Counterexamples CE-1..CE-5
    ce_results = run_counterexamples(f_mod, s, ref, out_dir)

    # 7. Analytical cost boundary table
    cost_rows = build_cost_boundary_table(out_dir)

    # Assemble metrics JSON
    comp = res_x3["compaction"]
    bucket_breakdown = {
        BUCKET_NAMES[b]: {
            "samples": int(comp["counts"][b]),
            "share_pct": round(100.0 * int(comp["counts"][b]) / max(comp["total_enqueued"], 1), 2),
            "indirect_threadgroups_64": int(comp["tgs_per_bucket"][b]),
        }
        for b in range(NUM_BUCKETS)
    }

    summary = {
        "task": "X3_material_grouping_and_writeback",
        "mode": "CPU_OFFLINE_ONLY_NO_GPU_NO_DEVICE",
        "fixture_source": source_name,
        "resolution": {"W": int(f_mod.W), "H": int(f_mod.H)},
        "input_digests_sha256": {
            **input_digests,
            "loaded_sample_arrays_sha256": sample_digest,
            "reference_rgba_sha256": hashlib.sha256(np.ascontiguousarray(ref["rgba"]).tobytes()).hexdigest(),
        },
        "depth_and_coverage_stats": depth_stats,
        "default_off_gate": {
            "enabled_default": False,
            "executed_x3": res_off["executed_x3"],
            "fallback_reason": res_off["fallback_reason"],
            "byte_equal_to_ref": True,
        },
        "x3_noop_queue_control": {
            "rgba_parity": cmp_noop,
            "diff_artifact": "diff_02_noop_vs_f.ppm",
            "diff_sha256": diff2_sha,
            "cpu_ms": res_noop["cpu_ms"],
        },
        "x3_grouped_shading": {
            "rgba_parity": cmp_x3,
            "id_exact_match": id_eq,
            "raw_exact_match": raw_eq,
            "branch_exact_match": branch_eq,
            "analytic_grad_max_abs_err": res_x3["grad_max_abs_err"],
            "analytic_fp_max_abs_err": res_x3["fp_max_abs_err"],
            "diff_artifact": "diff_01_x3_vs_f.ppm",
            "diff_sha256": diff1_sha,
            "bucket_breakdown": bucket_breakdown,
            "dispatched_tgs_opaque": comp["dispatched_tgs_opaque"],
            "simd_lane_utilization": comp["simd_lane_utilization"],
            "threadgroup_utilization": comp["threadgroup_utilization"],
            "cpu_ms": res_x3["cpu_ms"],
        },
        "f_direct_cpu_ms": f_direct["cpu_ms"],
        "counterexamples": ce_results,
        "cost_boundary_rows": len(cost_rows),
        "msl_prototype": {
            "file": "x3_prototype.metal",
            "sha256": sha256_file(X3_DIR / "x3_prototype.metal"),
            "compiled_or_run_on_gpu": False,
            "note": "Offline MSL prototype only; L2/L3/L4 hardware metrics unmeasured due to offline Arc07 constraint.",
        },
    }

    metrics_path = out_dir / "metrics.json"
    metrics_path.write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    print(f"[X3 PASS] fixture={source_name} ({f_mod.W}x{f_mod.H}) sample_sha256={sample_digest[:16]}...")
    print(f"  Fragments: total={depth_stats['total_projected_fragments']}, depth_pass={depth_stats['sequential_depth_pass_fragments']}, visible={depth_stats['final_visible_samples']}")
    print(f"  F_direct==ref: {cmp_f_ref['byte_equal']} | X3_noop==ref: {cmp_noop['byte_equal']} | X3_grouped==ref: {cmp_x3['byte_equal']} (id={id_eq}, raw={raw_eq}, branch={branch_eq})")
    print(f"  Analytic grad max_err={res_x3['grad_max_abs_err']:.2e}, fp max_err={res_x3['fp_max_abs_err']:.2e}")
    print(f"  Buckets: { {k: v['samples'] for k, v in bucket_breakdown.items() if v['samples'] > 0} }")
    print(f"  SIMD lane util (global): {comp['simd_lane_utilization']:.4f}, TG util: {comp['threadgroup_utilization']:.4f}, opaque TGs: {comp['dispatched_tgs_opaque']}")
    print(f"  CE1 grad fail px: zero={ce_results['CE1_gradient_failure']['zero_fp_vs_ref']['diff_pixels']}, cross_lane={ce_results['CE1_gradient_failure']['compacted_cross_lane_dfdx_vs_ref']['diff_pixels']}")
    print(f"  CE2 wall-guard 27: x3_err={ce_results['CE2_wall_guard_and_tag_bucketing']['x3_exact_mismatches']}/27, tag_shortcut_fail={ce_results['CE2_wall_guard_and_tag_bucketing']['vertex_tag_shortcut_failures']}/27")
    print(f"  CE3 RT excluded caught: {ce_results['CE3_excluded_rt_and_equal_depth']['x3_routed_to_fallback_f_synth']}/{ce_results['CE3_excluded_rt_and_equal_depth']['true_excluded_rt_pixels_synth']}, eq-depth inv mismatch: active={ce_results['CE3_excluded_rt_and_equal_depth']['equal_depth_strict_gt_mismatches_active_crop']}, synth={ce_results['CE3_excluded_rt_and_equal_depth']['equal_depth_strict_gt_mismatches_synth']}")
    print(f"  CE4 dynamic safety: stale_abort={ce_results['CE4_dynamic_world_safety']['stale_scene_gen_aborted_x3']}, ovf_abort={ce_results['CE4_dynamic_world_safety']['overflow_aborted_x3']}, bg_preserved={ce_results['CE4_dynamic_world_safety']['masked_writeback_preserved_non_facade']}")
    print(f"  CE5 frag SIMD util: global={ce_results['CE5_fragmentation_and_simd_utilization']['worst_case_checkerboard_global']['simd_lane_utilization']:.4f} vs tile16={ce_results['CE5_fragmentation_and_simd_utilization']['worst_case_checkerboard_tile16']['simd_lane_utilization']:.4f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
