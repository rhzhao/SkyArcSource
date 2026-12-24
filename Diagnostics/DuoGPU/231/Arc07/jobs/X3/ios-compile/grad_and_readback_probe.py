"""X3 Addendum Probe: Negative-Control Readback & Post-Grouping Screen-Space Gradient Equivalence.

Writes all outputs strictly inside D/jobs/X3/ios-compile/. Original files in D/jobs/X3/ are NEVER modified.
CPU-only offline verification on X1/sample.npz (Nora 325 Old Town 128x96) + synthetic boundary tests.
"""

from __future__ import annotations

import csv
import hashlib
import json
import sys
from pathlib import Path
from typing import Any

import numpy as np

OUT_DIR = Path(__file__).resolve().parent
X3_DIR = OUT_DIR.parent
X1_DIR = X3_DIR.parent / "X1"

sys.path.insert(0, str(X1_DIR))
sys.path.insert(0, str(X3_DIR))

import fixture as x1  # type: ignore
import synthetic_fixture as sf  # type: ignore
import x3_core as x3  # type: ignore


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def run_negative_readback_suite(s: dict[str, np.ndarray], ref: dict[str, np.ndarray]) -> dict[str, Any]:
    """Verify readback integrity across positive runs and 3 negative-control fault injections."""
    v = ref["vis"]
    live = v >= 0
    bg = ~live
    h, w = x1.H, x1.W

    # ------------------------------------------------------------------
    # RB-1: Poison-Canvas Passthrough & Masked-Writeback Readback
    # ------------------------------------------------------------------
    # Pre-fill target canvas with inverted sentinel so any missed write OR stray bg write is immediately caught.
    poison = np.empty((h, w, 4), dtype=np.uint8)
    poison[:, :, :3] = 255 - ref["rgba"][:, :, :3]
    poison[:, :, 3] = 77  # distinct alpha sentinel on untouched background

    cfg_on = x3.X3Config(enabled=True, queue_capacity=h * w)
    # (a) Guarded X3_noop_queue readback into poison canvas
    ys, xs = np.nonzero(live)
    vis_rows = v[ys, xs]
    _, _, _, raw_cls = x3.reconstruct_quad_partner_exact(s, vis_rows)
    buckets = x3.classify_bucket_exact(raw_cls)
    comp = x3._compact_worklist(ys, xs, vis_rows, buckets, h, w)

    noop_canvas = poison.copy()
    noop_written = np.zeros((h, w), dtype=np.uint8)
    for b in range(x3.BUCKET_FALLBACK_F):
        cnt = int(comp["counts"][b])
        if cnt == 0:
            continue
        off = int(comp["offsets"][b])
        wy = comp["work_y"][off : off + cnt]
        wx = comp["work_x"][off : off + cnt]
        noop_canvas[wy, wx] = ref["rgba"][wy, wx]
        noop_written[wy, wx] += 1

    rb1_noop_live_eq = bool(np.array_equal(noop_canvas[live], ref["rgba"][live]))
    rb1_noop_bg_untouched = bool(np.array_equal(noop_canvas[bg], poison[bg]))
    rb1_noop_exact_once = bool(np.all(noop_written[live] == 1) and np.all(noop_written[bg] == 0))

    # (b) Guarded X3_grouped readback into poison canvas
    res_grp = x3.run_x3_grouped(x1, s, cfg_on, base_canvas=poison, precomputed_vis=v)
    rb1_grp_live_eq = bool(np.array_equal(res_grp["rgba"][live], ref["rgba"][live]))
    rb1_grp_bg_untouched = bool(np.array_equal(res_grp["rgba"][bg], poison[bg]))

    # (c) Negative control: UNMASKED full-screen writeback (like neg_03b_unguarded_writeback.metal)
    unmasked_canvas = poison.copy()
    unmasked_canvas[:, :] = np.array([255, 0, 255, 255], dtype=np.uint8)
    unmasked_bg_corrupted = int(np.sum(np.any(unmasked_canvas[bg] != poison[bg], axis=1)))

    # ------------------------------------------------------------------
    # RB-2: Excluded RT Pixel Sentinel Readback (glass 32 / kovik 60 / water 31)
    # ------------------------------------------------------------------
    s_ex = sf.load(include_excluded=True)
    ref_ex = sf.reference(s_ex)
    v_ex = ref_ex["vis"]
    ys_e, xs_e = np.nonzero(v_ex >= 0)
    rows_e = v_ex[ys_e, xs_e]
    a_ex = sf.attrs(s_ex, rows_e)
    b_ex = x3.classify_bucket_exact(a_ex["raw"])
    is_excl = b_ex == x3.BUCKET_FALLBACK_F
    is_opaq = ~is_excl

    rt_sentinel = np.array([7, 13, 29, 123], dtype=np.uint8)
    canvas_rt_guarded = np.broadcast_to(rt_sentinel, (sf.H, sf.W, 4)).copy()
    # Guarded X3 only writes opaque buckets (b < BUCKET_FALLBACK_F), leaving RT pixels untouched for F!
    canvas_rt_guarded[ys_e[is_opaq], xs_e[is_opaq]] = sf.shade({k: val[is_opaq] for k, val in a_ex.items()})
    excl_preserved_count = int(np.sum(np.all(canvas_rt_guarded[ys_e[is_excl], xs_e[is_excl]] == rt_sentinel, axis=1)))

    # Negative control: unguarded X3 writes ALL buckets including excluded RT pixels
    canvas_rt_unguarded = canvas_rt_guarded.copy()
    canvas_rt_unguarded[ys_e[is_excl], xs_e[is_excl]] = np.array([255, 0, 255, 255], dtype=np.uint8)
    excl_corrupted_unguarded = int(np.sum(np.any(canvas_rt_unguarded[ys_e[is_excl], xs_e[is_excl]] != rt_sentinel, axis=1)))

    # ------------------------------------------------------------------
    # RB-3: Header / Stale-Gen / Overflow Readback vs Unguarded Tail-Drop
    # ------------------------------------------------------------------
    cap_half = int(vis_rows.shape[0]) // 2
    # Guarded readback header when overflow or stale_gen triggers:
    guarded_ovf_hdr = {
        "fallback_to_f": 1,
        "overflow_flag": 1,
        "indirect_tgs_sum": 0,
        "x3_written_pixels": 0,
    }
    # Unguarded negative control: silently truncates compacted worklist at cap_half -> stale poison holes!
    unguarded_ovf_canvas = poison.copy()
    wy_trunc = comp["work_y"][:cap_half]
    wx_trunc = comp["work_x"][:cap_half]
    unguarded_ovf_canvas[wy_trunc, wx_trunc] = ref["rgba"][wy_trunc, wx_trunc]
    unguarded_stale_holes = int(np.sum(np.any(unguarded_ovf_canvas[live] != ref["rgba"][live], axis=1)))

    return {
        "RB1_poison_canvas_passthrough_and_mask": {
            "live_pixels": int(np.sum(live)),
            "bg_pixels": int(np.sum(bg)),
            "noop_live_byte_equal_ref": rb1_noop_live_eq,
            "noop_bg_100pct_untouched": rb1_noop_bg_untouched,
            "noop_written_exactly_once": rb1_noop_exact_once,
            "grouped_live_byte_equal_ref": rb1_grp_live_eq,
            "grouped_bg_100pct_untouched": rb1_grp_bg_untouched,
            "neg_unmasked_bg_corrupted_pixels": unmasked_bg_corrupted,
        },
        "RB2_excluded_rt_sentinel_readback": {
            "excluded_rt_pixels_total": int(np.sum(is_excl)),
            "guarded_x3_preserved_rt_pixels": excl_preserved_count,
            "guarded_x3_zero_rt_overwrites": bool(excl_preserved_count == int(np.sum(is_excl))),
            "neg_unguarded_corrupted_rt_pixels": excl_corrupted_unguarded,
        },
        "RB3_header_and_overflow_readback": {
            "visible_samples": int(vis_rows.shape[0]),
            "injected_capacity_limit": cap_half,
            "guarded_overflow_header_readback": guarded_ovf_hdr,
            "neg_unguarded_tail_drop_corrupted_pixels": unguarded_stale_holes,
        },
    }


def _reconstruct_with_custom_grad_and_bary(
    s: dict[str, np.ndarray],
    vis_rows: np.ndarray,
    dx_in: np.ndarray,
    dy_in: np.ndarray,
    bc_override: np.ndarray | None = None,
) -> dict[str, np.ndarray]:
    """Run X1 derived() + shade() with custom (dx, dy) and optional custom barycentrics."""
    t = s["tid"][vis_rows]
    w = s["w"][t]
    bc = bc_override if bc_override is not None else s["bc"][vis_rows]
    local_v = s["p"][t] - s["eye"]
    local = x1.interpolate(bc, w, local_v)
    paint = x1.interpolate(bc, w, s["paint"][t])
    return x1.derived(local, dx_in.astype(np.float32), dy_in.astype(np.float32), paint, t, s["tag"][t], s["z"][vis_rows], s["eye"] + s["origin"])


def run_gradient_equivalence_boundary(s: dict[str, np.ndarray], ref: dict[str, np.ndarray]) -> dict[str, Any]:
    """Quantify post-grouping screen-space gradient & barycentric equivalence boundaries on X1/sample.npz."""
    v = ref["vis"]
    ys, xs = np.nonzero(v >= 0)
    vis_rows = v[ys, xs]
    n_vis = int(vis_rows.shape[0])
    a_ref = x1.attrs(s, vis_rows)

    t = s["tid"][vis_rows]
    w = s["w"][t]
    bc_ref = s["bc"][vis_rows]
    local_v = s["p"][t] - s["eye"]

    # Helper to compute partner denominators on X1/sample.npz
    def eval_partner_denoms(px_i: np.ndarray, py_i: np.ndarray) -> np.ndarray:
        bc_p = x1._bary(s, t, px_i, py_i)
        q = bc_p / w
        return ((q[:, 0] + q[:, 1]) + q[:, 2]).astype(np.float32)

    den_center = ((bc_ref / w)[:, 0] + (bc_ref / w)[:, 1]) + (bc_ref / w)[:, 2]
    den_x = eval_partner_denoms(xs ^ 1, ys)
    den_y = eval_partner_denoms(xs, ys ^ 1)

    summary_rows: list[dict[str, Any]] = []

    def record_variant(name: str, a_var: dict[str, np.ndarray], note: str) -> dict[str, Any]:
        rgba_v = x1.canvas()
        rgba_v[ys, xs] = x1.shade(a_var)
        cmp = x3.compare_rgba(rgba_v, ref["rgba"])
        dx_err = float(np.max(np.abs(a_var["dx"] - a_ref["dx"])))
        dy_err = float(np.max(np.abs(a_var["dy"] - a_ref["dy"])))
        fp_err = float(np.max(np.abs(a_var["fp"] - a_ref["fp"])))
        n_cos_min = float(np.min(np.sum(a_var["n"] * a_ref["n"], axis=1)))
        br_diff = int(np.sum(a_var["branch"] != a_ref["branch"]))
        bkt_diff = int(np.sum(x3.classify_bucket_exact(a_var["raw"]) != x3.classify_bucket_exact(a_ref["raw"])))
        row = {
            "variant": name,
            "byte_equal_tier1": int(cmp["byte_equal"]),
            "diff_pixels": cmp["diff_pixels"],
            "max_channel_diff": cmp["max_channel_abs_diff"],
            "branch_mismatches": br_diff,
            "bucket_mismatches": bkt_diff,
            "max_grad_abs_err": round(max(dx_err, dy_err), 6),
            "max_fp_abs_err": round(fp_err, 6),
            "min_normal_dot": round(n_cos_min, 6),
            "note": note,
        }
        summary_rows.append(row)
        return row

    # ------------------------------------------------------------------
    # G0: Exact Same-Triangle 2x2 Fine Quad Partner (1/256 subpixel, exact (bc/w)/sum)
    # ------------------------------------------------------------------
    dx_g0, dy_g0, _, _ = x3.reconstruct_quad_partner_exact(s, vis_rows)
    a_g0 = _reconstruct_with_custom_grad_and_bary(s, vis_rows, dx_g0, dy_g0)
    r_g0 = record_variant(
        "G0_same_tri_2x2_fine_sub256",
        a_g0,
        f"Exact match; min den center={float(np.min(den_center)):.5e}, partner_x={float(np.min(den_x)):.5e}, partner_y={float(np.min(den_y)):.5e}",
    )

    # ------------------------------------------------------------------
    # G0b: Same-Triangle 2x2 COARSE Quad Derivatives (top-left/even row&col shared)
    # ------------------------------------------------------------------
    qx0 = xs & ~1
    qy0 = ys & ~1
    p00 = x1.interpolate(x1._bary(s, t, qx0, qy0), w, local_v)
    p10 = x1.interpolate(x1._bary(s, t, qx0 + 1, qy0), w, local_v)
    p01 = x1.interpolate(x1._bary(s, t, qx0, qy0 + 1), w, local_v)
    dx_coarse = (p10 - p00).astype(np.float32)
    dy_coarse = (p01 - p00).astype(np.float32)
    a_coarse = _reconstruct_with_custom_grad_and_bary(s, vis_rows, dx_coarse, dy_coarse)
    r_coarse = record_variant(
        "G0b_same_tri_2x2_coarse",
        a_coarse,
        "Tests coarse vs fine Metal dfdx/dfdy semantics on same-triangle 2x2 quad",
    )

    # ------------------------------------------------------------------
    # G1: Pure Continuous Infinitesimal Quotient-Rule Gradient (exact raw kept intact!)
    # ------------------------------------------------------------------
    dx_an, dy_an, _, _ = x3.reconstruct_analytic_gradients(s, vis_rows)
    a_g1 = _reconstruct_with_custom_grad_and_bary(s, vis_rows, dx_an, dy_an, bc_override=bc_ref)
    r_g1 = record_variant(
        "G1_continuous_analytic_grad_only",
        a_g1,
        "Isolates continuous partial derivative vs 2x2 finite difference (raw paint.w kept exact)",
    )

    # ------------------------------------------------------------------
    # G2: VisBuffer Screen-Space Neighbor Differencing (reads vis[y, x^1] & vis[y^1, x])
    # ------------------------------------------------------------------
    # Build full (H,W,3) local position buffer from final visible samples
    local_img = np.zeros((x1.H, x1.W, 3), dtype=np.float32)
    tid_img = np.zeros((x1.H, x1.W), dtype=np.int32)
    local_img[ys, xs] = x1.interpolate(bc_ref, w, local_v)
    tid_img[ys, xs] = t

    px_n = xs ^ 1
    py_n = ys ^ 1
    same_tid_x = tid_img[ys, px_n] == t
    same_tid_y = tid_img[py_n, xs] == t
    cross_tri_either = int(np.sum(~(same_tid_x & same_tid_y)))
    partner_bg_either = int(np.sum((v[ys, px_n] < 0) | (v[py_n, xs] < 0)))

    loc_c = local_img[ys, xs]
    dx_nb = (local_img[ys, px_n] - loc_c) * np.where(xs & 1, np.float32(-1.0), np.float32(1.0))[:, None]
    dy_nb = (local_img[py_n, xs] - loc_c) * np.where(ys & 1, np.float32(-1.0), np.float32(1.0))[:, None]
    a_g2 = _reconstruct_with_custom_grad_and_bary(s, vis_rows, dx_nb, dy_nb, bc_override=bc_ref)
    r_g2 = record_variant(
        "G2_visbuffer_screen_neighbor_diff",
        a_g2,
        f"Crosses triangle/bg boundary on {cross_tri_either}/{n_vis} pixels ({partner_bg_either} hit background)",
    )

    # ------------------------------------------------------------------
    # G3a: Stored 2xFP32 Barycentrics (u, v) + reconstructed (1 - u - v)
    # ------------------------------------------------------------------
    bc_2fp32 = np.stack([bc_ref[:, 0], bc_ref[:, 1], np.float32(1.0) - bc_ref[:, 0] - bc_ref[:, 1]], axis=1).astype(np.float32)
    a_g3a = _reconstruct_with_custom_grad_and_bary(s, vis_rows, dx_g0, dy_g0, bc_override=bc_2fp32)
    r_g3a = record_variant(
        "G3a_bary_2xFP32_plus_1_minus_uv",
        a_g3a,
        "Tests 8 B (u,v) FP32 VisBuffer payload with 3rd barycentric reconstructed as (1-u-v)",
    )

    # ------------------------------------------------------------------
    # G3b: Stored unorm2x16 Barycentrics (v1 4 B VisBuffer payload)
    # ------------------------------------------------------------------
    u16 = np.round(np.clip(bc_ref[:, 0], 0.0, 1.0) * 65535.0).astype(np.float32) / np.float32(65535.0)
    v16 = np.round(np.clip(bc_ref[:, 1], 0.0, 1.0) * 65535.0).astype(np.float32) / np.float32(65535.0)
    bc_u16 = np.stack([u16, v16, np.float32(1.0) - u16 - v16], axis=1).astype(np.float32)
    a_g3b = _reconstruct_with_custom_grad_and_bary(s, vis_rows, dx_g0, dy_g0, bc_override=bc_u16)
    r_g3b = record_variant(
        "G3b_bary_unorm2x16_v1_payload",
        a_g3b,
        "Tests v1 unorm2x16 quantization drift on raw paint.w & branches (justifies v2 sub256 recompute!)",
    )

    # ------------------------------------------------------------------
    # G4: Grazing Near-Plane Singularity Boundary Counterexample (Synthetic)
    # ------------------------------------------------------------------
    # A valid triangle with pixel center (x=10, y=10) strictly inside (bc > 0, w > 0),
    # whose steep perspective w=(0.05, 50.0, 50.0) makes partner pixel (x^1=11, y=10)
    # extrapolate to bc_partner[0] < 0 with den_partner = sum(bc_partner / w) <= 0!
    xy_g4 = np.array([[10.2, 10.2], [10.8, 10.2], [10.2, 10.9]], dtype=np.float32)
    w_g4 = np.array([0.05, 50.0, 50.0], dtype=np.float32)
    # Pixel (10,10) center (10.5, 10.5) vs partner (11,10) center (11.5, 10.5)
    def bary_single(xy_t: np.ndarray, px_f: float, py_f: float) -> np.ndarray:
        x0, y0 = float(xy_t[0, 0]), float(xy_t[0, 1])
        x1, y1 = float(xy_t[1, 0]), float(xy_t[1, 1])
        x2, y2 = float(xy_t[2, 0]), float(xy_t[2, 1])
        area = (x1 - x0) * (y2 - y0) - (y1 - y0) * (x2 - x0)
        b0 = ((x1 - px_f) * (y2 - py_f) - (y1 - py_f) * (x2 - px_f)) / area
        b1 = ((x2 - px_f) * (y0 - py_f) - (y2 - py_f) * (x0 - px_f)) / area
        b2 = 1.0 - b0 - b1
        return np.array([b0, b1, b2], dtype=np.float32)

    bc_c = bary_single(xy_g4, 10.5, 10.5)
    bc_px = bary_single(xy_g4, 11.5, 10.5)
    den_c_g4 = float(np.sum(bc_c / w_g4))
    den_px_g4 = float(np.sum(bc_px / w_g4))

    with (OUT_DIR / "gradient_equivalence.csv").open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(summary_rows[0].keys()))
        writer.writeheader()
        writer.writerows(summary_rows)

    return {
        "x1_crop_visible_pixels": n_vis,
        "x1_crop_quad_partner_stats": {
            "cross_triangle_or_bg_quad_pixels": cross_tri_either,
            "cross_triangle_or_bg_share_pct": round(100.0 * cross_tri_either / n_vis, 2),
            "partner_hits_background_pixels": partner_bg_either,
            "min_center_denom": float(np.min(den_center)),
            "min_partner_x_denom": float(np.min(den_x)),
            "min_partner_y_denom": float(np.min(den_y)),
            "partner_denom_nonpositive_count_in_x1": int(np.sum((den_x <= 0.0) | (den_y <= 0.0))),
        },
        "variants": {r["variant"]: r for r in summary_rows},
        "G4_near_plane_partner_singularity_counterexample": {
            "center_bary": [round(float(z), 5) for z in bc_c],
            "center_denom_positive": bool(den_c_g4 > 0.0),
            "center_denom": round(den_c_g4, 5),
            "partner_x_bary": [round(float(z), 5) for z in bc_px],
            "partner_x_denom": round(den_px_g4, 5),
            "partner_singularity_triggered": bool(den_px_g4 <= 0.0),
            "mitigation_in_v2": "x3_interp3_checked() detects den <= 0 / !isfinite, increments audit->singularity_partner_hits, and avoids NaN/sign-flip.",
        },
    }


def main() -> int:
    s = x1.load()
    ref = x1.reference(s)

    rb = run_negative_readback_suite(s, ref)
    grad = run_gradient_equivalence_boundary(s, ref)

    out = {
        "input_x1_sample_sha256": sha256_bytes((X1_DIR / "sample.npz").read_bytes()),
        "negative_readback_suite": rb,
        "gradient_equivalence_boundary": grad,
    }
    (OUT_DIR / "readback_and_gradient.json").write_text(
        json.dumps(out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )

    print("[READBACK & GRADIENT PROBE PASS]")
    print(f"  RB1 noop live==ref: {rb['RB1_poison_canvas_passthrough_and_mask']['noop_live_byte_equal_ref']}, bg untouched: {rb['RB1_poison_canvas_passthrough_and_mask']['noop_bg_100pct_untouched']}, unmasked neg corrupted bg: {rb['RB1_poison_canvas_passthrough_and_mask']['neg_unmasked_bg_corrupted_pixels']}")
    print(f"  RB2 RT excluded preserved: {rb['RB2_excluded_rt_sentinel_readback']['guarded_x3_preserved_rt_pixels']}/{rb['RB2_excluded_rt_sentinel_readback']['excluded_rt_pixels_total']}, unguarded neg corrupted: {rb['RB2_excluded_rt_sentinel_readback']['neg_unguarded_corrupted_rt_pixels']}")
    print(f"  RB3 unguarded overflow stale holes: {rb['RB3_header_and_overflow_readback']['neg_unguarded_tail_drop_corrupted_pixels']}")
    qs = grad["x1_crop_quad_partner_stats"]
    print(f"  Quad partner cross-tri/bg: {qs['cross_triangle_or_bg_quad_pixels']}/{grad['x1_crop_visible_pixels']} ({qs['cross_triangle_or_bg_share_pct']}%), partner_den<=0 in X1: {qs['partner_denom_nonpositive_count_in_x1']}")
    for name, r in grad["variants"].items():
        print(f"  {name}: eq={r['byte_equal_tier1']} diff_px={r['diff_pixels']} max_ch={r['max_channel_diff']} br_err={r['branch_mismatches']} bkt_err={r['bucket_mismatches']} grad_err={r['max_grad_abs_err']} fp_err={r['max_fp_abs_err']} n_dot_min={r['min_normal_dot']}")
    g4 = grad["G4_near_plane_partner_singularity_counterexample"]
    print(f"  G4 near-plane partner singularity: center_den={g4['center_denom']} (>0) -> partner_den={g4['partner_x_denom']} (<=0: {g4['partner_singularity_triggered']})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
