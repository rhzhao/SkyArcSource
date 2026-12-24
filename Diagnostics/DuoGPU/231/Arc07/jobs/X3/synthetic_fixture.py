"""Synthetic Old Town 128x96 offline fixture conforming strictly to D/jobs/X1/api.md.

Used as a standalone fallback when D/jobs/X1/fixture.py + sample.npz are not yet present,
and also retained as an explicit stress/edge-case testbench (equal-depth tie-break,
ULP paint.w drift, sentinel flat normal, and excluded non-opaque/RT materials).

Scope: CPU-only offline proxy. Never used to claim on-device parity or GPU speedup.
"""

from __future__ import annotations

import numpy as np

W = 128
H = 96

# Branch IDs mirroring daylight.metal f1_forward() exact decision tree (part == 3.5).
BRANCH_EMISSIVE = 1        # raw in {47, 49, 51, 52, 53}
BRANCH_METAL_TRIM = 2      # raw in {33, 34, 35}
BRANCH_WALL_WOOD = 3       # raw in {43, 44} (wall_finish early return)
BRANCH_WALL_METAL = 4      # raw == 45 (wall_finish early return)
BRANCH_WALL_LOUVRE = 5     # raw == 42 (wall_finish early return)
BRANCH_WALL_BRICK40 = 6    # raw == 40 (wall_finish 0.356x0.132 brick)
BRANCH_WALL_MASONRY = 7    # raw in [38,45]\{40,42,43,44,45} or rint(raw)==64
BRANCH_PAVING = 8          # district_paving (0, 24..28, 46, 48, 50, 65..67, etc.)
BRANCH_EXCLUDED_GLASS = 90 # rint(raw) in {32, 37, 63} (HW RT facade_glass, out of X3 opaque scope)
BRANCH_EXCLUDED_KOVIK = 91 # rint(raw) in [54, 60] (HW RT kovik_surface, out of X3 opaque scope)
BRANCH_EXCLUDED_WATER = 92 # raw == 31 or rint(raw) == 31 (HW RT water_radiance, out of X3 scope)


def _rint(x: np.ndarray) -> np.ndarray:
    """IEEE-754 round-to-nearest-even (matches metal::rint)."""
    return np.rint(x).astype(np.float32)


def branch(raw: np.ndarray) -> np.ndarray:
    """Exact f1_forward() material branch classification preserving raw vs rint semantics."""
    r = np.asarray(raw, dtype=np.float32)
    m = _rint(r)
    out = np.full(r.shape, BRANCH_PAVING, dtype=np.int32)

    # Order matches daylight.metal f1_forward() lines 4928-5056 exactly.
    is_emissive = (
        (r >= 47.0)
        & (r <= 53.0)
        & ((r == 51.0) | (r == 52.0) | (r == 47.0) | (r == 53.0) | (r == 49.0))
    )
    rem = ~is_emissive
    out[is_emissive] = BRANCH_EMISSIVE

    ge32 = rem & (m >= 32.0)

    is_metal_trim = ge32 & ((r == 33.0) | (r == 34.0) | (r == 35.0))
    out[is_metal_trim] = BRANCH_METAL_TRIM
    ge32 = ge32 & (~is_metal_trim)

    is_wall = ge32 & (((r >= 38.0) & (r <= 45.0)) | (m == 64.0))
    # Inside wall_finish(k_2): k_2 = 39.0 if rint(raw)==64 else raw
    k2 = np.where(m == 64.0, np.float32(39.0), r)
    out[is_wall & ((k2 == 43.0) | (k2 == 44.0))] = BRANCH_WALL_WOOD
    out[is_wall & (k2 == 45.0)] = BRANCH_WALL_METAL
    out[is_wall & (k2 == 42.0)] = BRANCH_WALL_LOUVRE
    out[is_wall & (k2 == 40.0)] = BRANCH_WALL_BRICK40
    is_wall_other = is_wall & ~(
        (k2 == 43.0) | (k2 == 44.0) | (k2 == 45.0) | (k2 == 42.0) | (k2 == 40.0)
    )
    out[is_wall_other] = BRANCH_WALL_MASONRY
    ge32 = ge32 & (~is_wall)

    is_kovik = ge32 & (m >= 54.0) & (m <= 60.0)
    out[is_kovik] = BRANCH_EXCLUDED_KOVIK
    ge32 = ge32 & (~is_kovik)

    is_glass = ge32 & ((m == 32.0) | (m == 37.0) | (m == 63.0))
    out[is_glass] = BRANCH_EXCLUDED_GLASS

    # Water predicate on fallthrough (daylight.metal:2909 rint==31 & :5056 raw==31)
    fall = rem & (~is_metal_trim) & (~is_wall) & (~is_kovik) & (~is_glass)
    is_water = fall & ((r == 31.0) | (m == 31.0))
    out[is_water] = BRANCH_EXCLUDED_WATER
    return out


def _rasterize_tri(
    xy: np.ndarray,
    z_verts: np.ndarray,
    tid: int,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Rasterize a single 2D projected triangle at pixel centers (x+0.5, y+0.5), two-sided."""
    x0, y0 = float(xy[0, 0]), float(xy[0, 1])
    x1, y1 = float(xy[1, 0]), float(xy[1, 1])
    x2, y2 = float(xy[2, 0]), float(xy[2, 1])

    area = (x1 - x0) * (y2 - y0) - (y1 - y0) * (x2 - x0)
    if abs(area) < 1e-6:
        empty_i = np.empty(0, dtype=np.int32)
        empty_f = np.empty(0, dtype=np.float32)
        return empty_i, empty_i, empty_f, np.empty((0, 3), dtype=np.float32)

    min_x = max(0, int(np.floor(min(x0, x1, x2))))
    max_x = min(W - 1, int(np.ceil(max(x0, x1, x2))))
    min_y = max(0, int(np.floor(min(y0, y1, y2))))
    max_y = min(H - 1, int(np.ceil(max(y0, y1, y2))))
    if min_x > max_x or min_y > max_y:
        empty_i = np.empty(0, dtype=np.int32)
        empty_f = np.empty(0, dtype=np.float32)
        return empty_i, empty_i, empty_f, np.empty((0, 3), dtype=np.float32)

    xs = np.arange(min_x, max_x + 1, dtype=np.float32)
    ys = np.arange(min_y, max_y + 1, dtype=np.float32)
    gx, gy = np.meshgrid(xs, ys)
    px = gx + np.float32(0.5)
    py = gy + np.float32(0.5)

    inv_area = np.float32(1.0 / area)
    b0 = ((x1 - px) * (y2 - py) - (y1 - py) * (x2 - px)) * inv_area
    b1 = ((x2 - px) * (y0 - py) - (y2 - py) * (x0 - px)) * inv_area
    b2 = np.float32(1.0) - b0 - b1

    inside = (b0 >= -1e-6) & (b1 >= -1e-6) & (b2 >= -1e-6)
    if not np.any(inside):
        empty_i = np.empty(0, dtype=np.int32)
        empty_f = np.empty(0, dtype=np.float32)
        return empty_i, empty_i, empty_f, np.empty((0, 3), dtype=np.float32)

    fx = gx[inside].astype(np.int32)
    fy = gy[inside].astype(np.int32)
    bc = np.stack([b0[inside], b1[inside], b2[inside]], axis=-1).astype(np.float32)
    z = (bc[:, 0] * z_verts[0] + bc[:, 1] * z_verts[1] + bc[:, 2] * z_verts[2]).astype(np.float32)
    return fx, fy, z, bc


def load(include_excluded: bool = False, seed: int = 23107) -> dict[str, np.ndarray]:
    """Generate a deterministic synthetic Old Town 128x96 coverage sample.

    Parameters
    ----------
    include_excluded : bool
        If False (default, matching X1 opaque-only scope), only opaque facade materials are emitted.
        If True, also injects glass(32), kovik(60), and water(31) triangles for negative testing.
    """
    rng = np.random.default_rng(seed)

    # Build a synthetic Old Town architectural block mosaic with realistic overdraw:
    # Layer 0 (far buildings, lower reverse-Z) -> Layer 1 (mid facades) -> Layer 2 (near facades & trim)
    # Plus an explicit equal-depth overlapping pair to verify later-submission tie-breaking,
    # and deliberate perspective-w tilt on material 40 & 43 triangles to trigger real ULP paint.w drift!
    opaque_palette = [
        (40, (0.58, 0.34, 0.26), 12),  # Old Town red brick
        (33, (0.48, 0.50, 0.54), 12),  # Metal trim / copper roof
        (0,  (0.54, 0.52, 0.49), 12),  # Generic facade plaster
        (48, (0.42, 0.41, 0.40), 12),  # Street-contact plinth
        (46, (0.45, 0.44, 0.41), 18),  # Curb / stone base
        (38, (0.62, 0.58, 0.52), 19),  # Staggered stone masonry
        (39, (0.66, 0.63, 0.57), 19),  # Large ashlar masonry
        (41, (0.56, 0.54, 0.48), 19),  # Vertical stone blocks
        (42, (0.36, 0.39, 0.42), 19),  # Louvres
        (43, (0.46, 0.33, 0.22), 13),  # Wood cladding (vertical)
        (44, (0.44, 0.31, 0.20), 19),  # Wood cladding (horizontal)
        (45, (0.35, 0.38, 0.40), 19),  # Corrugated metal
        (47, (0.85, 0.72, 0.45), 11),  # Emissive window / warm trim
        (50, (0.30, 0.45, 0.26), 10),  # Park/courtyard inset
        (64, (0.64, 0.61, 0.55), 19),  # Mapped to 39 inside wall_finish
    ]

    tri_xy = [np.zeros((3, 2), dtype=np.float32)]
    tri_w = [np.ones(3, dtype=np.float32)]
    tri_p = [np.zeros((3, 3), dtype=np.float32)]
    tri_paint = [np.zeros((3, 4), dtype=np.float32)]
    tri_z = [np.zeros(3, dtype=np.float32)]
    tri_tag = [np.int32(0)]
    tri_page = [np.int32(0)]
    tri_first = [np.int32(0)]

    def add_quad(
        x0: float,
        y0: float,
        x1: float,
        y1: float,
        z_base: float,
        w_vals: tuple[float, float, float, float],
        mat_id: int,
        rgb: tuple[float, float, float],
        page: int,
        world_origin_xy: tuple[float, float],
        world_z: float,
        paint_w_override: tuple[float, float, float, float] | None = None,
    ) -> None:
        # 4 corners: TL, TR, BR, BL -> 2 triangles (TL, TR, BR) and (TL, BR, BL)
        wx0, wy0 = world_origin_xy
        sx = max(2.0, (x1 - x0) * 0.45)
        sy = max(2.0, (y1 - y0) * 0.45)
        pts_xy = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
        pts_p = [
            (wx0, wy0 + sy, world_z),
            (wx0 + sx, wy0 + sy, world_z + 0.35 * sx),
            (wx0 + sx, wy0, world_z + 0.35 * sx),
            (wx0, wy0, world_z),
        ]
        pws = paint_w_override if paint_w_override is not None else (float(mat_id),) * 4
        zs = (z_base, z_base + 0.002, z_base + 0.001, z_base - 0.001)

        for idx_tri in ((0, 1, 2), (0, 2, 3)):
            first_idx = len(tri_tag) * 3
            tri_xy.append(np.array([pts_xy[k] for k in idx_tri], dtype=np.float32))
            tri_w.append(np.array([w_vals[k] for k in idx_tri], dtype=np.float32))
            tri_p.append(np.array([pts_p[k] for k in idx_tri], dtype=np.float32))
            paint_arr = np.array(
                [[rgb[0], rgb[1], rgb[2], pws[k]] for k in idx_tri],
                dtype=np.float32,
            )
            tri_paint.append(paint_arr)
            tri_z.append(np.array([zs[k] for k in idx_tri], dtype=np.float32))
            tri_tag.append(np.int32(mat_id))
            tri_page.append(np.int32(page))
            tri_first.append(np.int32(first_idx))

    # 1. Background/far Old Town blocks (reverse-Z ~ 0.18..0.28) — creates real overdraw!
    for gy in range(0, H, 24):
        for gx in range(0, W, 32):
            mat_id, rgb, page = opaque_palette[(gx // 32 + gy // 24) % len(opaque_palette)]
            add_quad(
                gx - 2, gy - 2, gx + 34, gy + 26,
                z_base=0.22 + 0.01 * ((gx + gy) % 5),
                w_vals=(120.0, 145.0, 148.0, 122.0),
                mat_id=mat_id, rgb=rgb, page=page,
                world_origin_xy=(2100.0 + gx * 0.6, 12.0 + gy * 0.4),
                world_z=-2400.0 + gx * 0.2,
            )

    # 2. Midground varied facades (reverse-Z ~ 0.45..0.62) — leaves narrow sky/background strip at top y<6
    for gy in range(6, H, 16):
        for gx in range(0, W, 16):
            # Vary material distribution across tiles with realistic coherence + edge boundaries
            pick = (gx // 16 * 3 + gy // 16 * 5) % len(opaque_palette)
            mat_id, rgb, page = opaque_palette[pick]
            # Strong perspective tilt (w ratio ~ 1.7x) to mirror steep oblique Old Town facades
            w0 = float(rng.uniform(42.0, 68.0))
            w1 = w0 * float(rng.uniform(1.35, 1.85))
            # For mat 40 & 43, test perspective interpolation precision (all vertices identical float32!)
            add_quad(
                gx, gy, gx + 17, gy + 17,
                z_base=0.48 + 0.02 * ((gx // 16 + gy // 16) % 4),
                w_vals=(w0, w1, w1 * 1.03, w0 * 1.01),
                mat_id=mat_id, rgb=rgb, page=page,
                world_origin_xy=(2140.0 + gx * 0.45, 8.0 + (H - gy) * 0.35),
                world_z=-2350.0 - gy * 0.3,
            )

    # 3. Foreground Old Town Hero Facades (reverse-Z ~ 0.72..0.85) with fine trim strips
    # Includes explicit brick-40 with steep perspective tilt & explicit wood-43 strip
    add_quad(
        14, 18, 56, 78, z_base=0.78, w_vals=(18.0, 41.0, 42.5, 18.5),
        mat_id=40, rgb=(0.61, 0.33, 0.24), page=12,
        world_origin_xy=(2180.0, 10.0), world_z=-2310.0,
    )
    add_quad(
        56, 22, 92, 74, z_base=0.76, w_vals=(22.0, 49.0, 50.0, 22.5),
        mat_id=43, rgb=(0.48, 0.34, 0.21), page=13,
        world_origin_xy=(2200.0, 12.0), world_z=-2305.0,
    )
    add_quad(
        20, 40, 48, 48, z_base=0.83, w_vals=(17.0, 26.0, 26.2, 17.1),
        mat_id=33, rgb=(0.50, 0.53, 0.57), page=12,
        world_origin_xy=(2183.0, 25.0), world_z=-2302.0,
    )
    # 4. Explicit equal-depth overlapping pair (z == 0.850 exactly on both!)
    # First submitted: mat 38 (stone); Second submitted: mat 47 (emissive trim) -> MUST win!
    for mat_id, rgb in ((38, (0.62, 0.58, 0.52)), (47, (0.88, 0.74, 0.42))):
        first_idx = len(tri_tag) * 3
        tri_xy.append(np.array([[94.0, 30.0], [116.0, 30.0], [116.0, 52.0]], dtype=np.float32))
        tri_w.append(np.array([25.0, 25.0, 25.0], dtype=np.float32))
        tri_p.append(np.array([[2220.0, 26.0, -2295.0], [2230.0, 26.0, -2295.0], [2230.0, 16.0, -2295.0]], dtype=np.float32))
        tri_paint.append(np.array([[rgb[0], rgb[1], rgb[2], float(mat_id)]] * 3, dtype=np.float32))
        tri_z.append(np.array([0.85, 0.85, 0.85], dtype=np.float32))
        tri_tag.append(np.int32(mat_id))
        tri_page.append(np.int32(19))
        tri_first.append(np.int32(first_idx))

    # 5. Optional excluded non-opaque / HW-RT materials for negative testing
    if include_excluded:
        add_quad(
            62, 34, 80, 58, z_base=0.88, w_vals=(20.0, 28.0, 28.5, 20.2),
            mat_id=32, rgb=(0.14, 0.22, 0.28), page=12,
            world_origin_xy=(2205.0, 18.0), world_z=-2290.0,
        )
        add_quad(
            82, 56, 98, 74, z_base=0.87, w_vals=(21.0, 29.0, 29.2, 21.1),
            mat_id=60, rgb=(0.24, 0.28, 0.32), page=19,
            world_origin_xy=(2215.0, 14.0), world_z=-2292.0,
        )
        add_quad(
            98, 68, 114, 84, z_base=0.86, w_vals=(24.0, 31.0, 31.5, 24.2),
            mat_id=31, rgb=(0.10, 0.26, 0.34), page=19,
            world_origin_xy=(2225.0, 2.0), world_z=-2288.0,
        )

    # Rasterize all triangles in strict submission order (tid = 1..T)
    xs_list, ys_list, tids_list, zs_list, bcs_list = [], [], [], [], []
    for tid in range(1, len(tri_tag)):
        fx, fy, fz, fbc = _rasterize_tri(tri_xy[tid], tri_z[tid], tid)
        if fx.size > 0:
            xs_list.append(fx)
            ys_list.append(fy)
            tids_list.append(np.full(fx.size, tid, dtype=np.int32))
            zs_list.append(fz)
            bcs_list.append(fbc)

    return {
        "x": np.concatenate(xs_list).astype(np.int32),
        "y": np.concatenate(ys_list).astype(np.int32),
        "tid": np.concatenate(tids_list).astype(np.int32),
        "z": np.concatenate(zs_list).astype(np.float32),
        "bc": np.concatenate(bcs_list, axis=0).astype(np.float32),
        "xy": np.stack(tri_xy, axis=0).astype(np.float32),
        "w": np.stack(tri_w, axis=0).astype(np.float32),
        "p": np.stack(tri_p, axis=0).astype(np.float32),
        "paint": np.stack(tri_paint, axis=0).astype(np.float32),
        "tag": np.array(tri_tag, dtype=np.int32),
        "page": np.array(tri_page, dtype=np.int32),
        "first": np.array(tri_first, dtype=np.int32),
        "origin": np.array([2100.0, 0.0, -2400.0], dtype=np.float32),
        "crop": np.array([640, 480], dtype=np.int32),
    }


def vis(s: dict[str, np.ndarray]) -> np.ndarray:
    """Reverse-Z depth resolve: larger z wins; equal depth -> later submission wins."""
    out = np.full((H, W), -1, dtype=np.int64)
    zbuf = np.full((H, W), -np.inf, dtype=np.float32)
    xs = s["x"]
    ys = s["y"]
    zs = s["z"]
    for idx in range(xs.shape[0]):
        x = int(xs[idx])
        y = int(ys[idx])
        z = zs[idx]
        if z >= zbuf[y, x]:
            zbuf[y, x] = z
            out[y, x] = idx
    return out


def attrs(s: dict[str, np.ndarray], i: np.ndarray) -> dict[str, np.ndarray]:
    """Reconstruct per-fragment attributes + exact same-triangle screen-space derivatives."""
    idx = np.asarray(i, dtype=np.int64)
    tid = s["tid"][idx]
    bc = s["bc"][idx]  # (N, 3) screen-space barycentrics
    w = s["w"][tid]    # (N, 3) clip.w
    p_rel = s["p"][tid]       # (N, 3, 3)
    paint = s["paint"][tid]   # (N, 3, 4)
    xy = s["xy"][tid]         # (N, 3, 2)

    # Perspective-correct weights: u_k = (bc_k / w_k) / sum(bc_j / w_j)
    inv_w = np.float32(1.0) / np.maximum(w, np.float32(1e-6))
    bw = bc * inv_w
    denom = np.sum(bw, axis=1, keepdims=True)
    pw = bw / np.maximum(denom, np.float32(1e-12))

    # Interpolated attributes
    p_local = np.sum(pw[:, :, None] * p_rel, axis=1).astype(np.float32)
    p_world = (p_local + s["origin"][None, :]).astype(np.float32)
    paint_interp = np.sum(pw[:, :, None] * paint, axis=1).astype(np.float32)
    base = paint_interp[:, :3].astype(np.float32)
    raw = paint_interp[:, 3].astype(np.float32)

    # Analytic screen-space partial derivatives of p_local on the sample's OWN triangle plane
    # Never crosses triangle boundaries (unlike naive neighbor-lane differencing).
    x0, y0 = xy[:, 0, 0], xy[:, 0, 1]
    x1, y1 = xy[:, 1, 0], xy[:, 1, 1]
    x2, y2 = xy[:, 2, 0], xy[:, 2, 1]
    area = (x1 - x0) * (y2 - y0) - (y1 - y0) * (x2 - x0)
    safe_area = np.where(np.abs(area) < 1e-8, np.float32(1e-8), area)
    inv_area = np.float32(1.0) / safe_area

    # db/dx and db/dy for screen-space barycentrics (N, 3)
    db_dx = np.stack([y1 - y2, y2 - y0, y0 - y1], axis=1) * inv_area[:, None]
    db_dy = np.stack([x2 - x1, x0 - x2, x1 - x0], axis=1) * inv_area[:, None]

    # Quotient rule on N(x,y) / D(x,y) where N = sum(bc_k * inv_w_k * P_k), D = sum(bc_k * inv_w_k)
    num_p = np.sum(bw[:, :, None] * p_rel, axis=1)
    dN_dx = np.sum((db_dx * inv_w)[:, :, None] * p_rel, axis=1)
    dN_dy = np.sum((db_dy * inv_w)[:, :, None] * p_rel, axis=1)
    dD_dx = np.sum(db_dx * inv_w, axis=1, keepdims=True)
    dD_dy = np.sum(db_dy * inv_w, axis=1, keepdims=True)

    inv_d2 = np.float32(1.0) / np.maximum(denom * denom, np.float32(1e-12))
    dx = ((denom * dN_dx - num_p * dD_dx) * inv_d2).astype(np.float32)
    dy = ((denom * dN_dy - num_p * dD_dy) * inv_d2).astype(np.float32)

    # Matches daylight.metal:5108: fwidth(local) = abs(dfdx) + abs(dfdy); fp = max(0.01, length(fwidth))
    fw = np.abs(dx) + np.abs(dy)
    fp = np.maximum(np.float32(0.01), np.linalg.norm(fw, axis=1).astype(np.float32))

    # Geometric face normal from triangle edges (matches district_normal sentinel fallback)
    e1 = p_rel[:, 1, :] - p_rel[:, 0, :]
    e2 = p_rel[:, 2, :] - p_rel[:, 0, :]
    n_raw = np.cross(e1, e2)
    n_len = np.maximum(np.linalg.norm(n_raw, axis=1, keepdims=True), np.float32(1e-9))
    n = (n_raw / n_len).astype(np.float32)

    return {
        "p": p_world,
        "dx": dx,
        "dy": dy,
        "n": n,
        "base": base,
        "raw": raw,
        "fp": fp,
        "depth": s["z"][idx].astype(np.float32),
        "id": tid.astype(np.int32),
        "tag": s["tag"][tid].astype(np.int32),
        "branch": branch(raw),
    }


def _smoothstep(e0: float | np.ndarray, e1: float | np.ndarray, x: np.ndarray) -> np.ndarray:
    t = np.clip((x - e0) / np.maximum(e1 - e0, np.float32(1e-6)), np.float32(0.0), np.float32(1.0))
    return (t * t * (np.float32(3.0) - np.float32(2.0) * t)).astype(np.float32)


def _fract(x: np.ndarray) -> np.ndarray:
    return (x - np.floor(x)).astype(np.float32)


def _hash_noise(uv: np.ndarray) -> np.ndarray:
    """Deterministic procedural proxy for daylight.metal noise() texture lookup."""
    h = np.sin(uv[:, 0] * np.float32(12.9898) + uv[:, 1] * np.float32(78.233)) * np.float32(43758.5453)
    return _fract(h)


def material(a: dict[str, np.ndarray]) -> np.ndarray:
    """CPU proxy of f1_forward() pre-lighting material evaluation, faithful to wall_finish branches."""
    p = a["p"]
    n = a["n"]
    base = a["base"]
    raw = a["raw"]
    fp = a["fp"]
    br = a["branch"]

    N = raw.shape[0]
    out = base.copy()
    if N == 0:
        return out

    # Shared wall coordinates (daylight.metal:3114-3115)
    horiz = np.where(np.abs(n[:, 0]) > np.abs(n[:, 2]), p[:, 2], p[:, 0])
    q18 = np.where(
        (np.abs(n[:, 1]) > 0.71)[:, None],
        np.stack([p[:, 0], p[:, 2]], axis=1),
        np.stack([horiz, p[:, 1]], axis=1),
    ).astype(np.float32)

    # 1. Emissive / special
    m_em = br == BRANCH_EMISSIVE
    if np.any(m_em):
        out[m_em] = base[m_em] * np.float32(1.45)

    # 2. Metal / trim (33, 34, 35)
    m_mt = br == BRANCH_METAL_TRIM
    if np.any(m_mt):
        r_mt = raw[m_mt]
        is_33 = (r_mt == 33.0)[:, None]
        is_35 = (r_mt == 35.0)[:, None]
        n35 = _hash_noise(
            np.stack([p[m_mt, 0] * 2.4 + p[m_mt, 1] * 1.8, p[m_mt, 2] * 2.4 + p[m_mt, 1] * 1.8], axis=1)
        )[:, None]
        col = np.where(is_33, base[m_mt] * np.float32(1.12) + np.float32(0.04),
              np.where(is_35, base[m_mt] * (np.float32(0.71) + np.float32(0.48) * n35),
                       base[m_mt] * np.float32(0.78)))
        out[m_mt] = col

    # 3. Wall wood (43, 44) — exact daylight.metal:3116-3130
    m_wd = br == BRANCH_WALL_WOOD
    if np.any(m_wd):
        k2 = raw[m_wd]
        is44 = k2 == 44.0
        wood = np.where(is44[:, None], q18[m_wd, ::-1], q18[m_wd])
        spacing = np.where(is44, np.float32(0.208), np.float32(0.169))
        row = wood[:, 0] / spacing
        offset = np.abs(_fract(row) - np.float32(0.5))
        fade = np.float32(1.0) - _smoothstep(np.float32(0.17), np.float32(0.87), fp[m_wd] / spacing)
        gap = _smoothstep(np.float32(0.405), np.float32(0.495), offset)
        bevel = np.float32(1.0) - _smoothstep(np.float32(0.013), np.float32(0.061), np.abs(offset - np.float32(0.376)))
        fibre = _hash_noise(wood * np.array([45.0, 1.73], dtype=np.float32)) - np.float32(0.5)
        board = _hash_noise(np.stack([np.floor(row) * 7.1, wood[:, 1] * 0.2], axis=1)) - np.float32(0.5)
        wear = _hash_noise(wood * np.array([0.94, 0.27], dtype=np.float32)) - np.float32(0.5)
        gain = (np.float32(1.0) + np.float32(0.094) * wear) + fade * (
            np.float32(0.15) * board - np.float32(0.36) * gap + np.float32(0.124) * bevel + np.float32(0.13) * fibre
        )
        out[m_wd] = base[m_wd] * gain[:, None]

    # 4. Wall corrugated metal (45) — exact daylight.metal:3131-3143
    m_wm = br == BRANCH_WALL_METAL
    if np.any(m_wm):
        lat = horiz[m_wm]
        rib = np.abs(_fract(lat / np.float32(0.515)) - np.float32(0.5))
        fold = np.float32(1.0) - _smoothstep(np.float32(0.01), np.float32(0.054), rib)
        gleam = np.float32(1.0) - _smoothstep(np.float32(0.01), np.float32(0.044), np.abs(rib - np.float32(0.057)))
        e136 = _hash_noise(p[m_wm, :][:, [0, 2]] * np.float32(0.13))
        e143 = _hash_noise(np.stack([np.floor(p[m_wm, 1] * 0.27), np.full(np.sum(m_wm), 0.32, dtype=np.float32)], axis=1))
        pat_w = (np.float32(0.24) + np.float32(0.38) * e143)[:, None]
        patina = base[m_wm] * (np.float32(1.0) - pat_w) + np.array([0.135, 0.147, 0.143], dtype=np.float32) * pat_w
        e160 = _hash_noise(p[m_wm, :][:, [0, 2]] * np.float32(0.4))
        mod = (np.float32(0.79) + np.float32(0.21) * e136 + np.float32(0.14) * e160) + (
            (np.float32(0.28) * gleam - np.float32(0.52) * fold) * (np.float32(1.0) - _smoothstep(np.float32(0.04), np.float32(0.275), fp[m_wm]))
        )
        out[m_wm] = patina * mod[:, None]

    # 5. Wall louvre (42) — exact daylight.metal:3144-3147
    m_lv = br == BRANCH_WALL_LOUVRE
    if np.any(m_lv):
        fins = np.cos(q18[m_lv, 1] * np.float32(29.4)) * (np.float32(1.0) - _smoothstep(np.float32(0.04), np.float32(0.21), fp[m_lv]))
        out[m_lv] = base[m_lv] * (np.float32(0.78) + np.float32(0.46) * fins)[:, None]

    # 6. Wall masonry (brick 40 + 38,39,41,64 + non-integer ULP fallbacks like 39.999996 / 42.999996)
    m_ms = (br == BRANCH_WALL_BRICK40) | (br == BRANCH_WALL_MASONRY)
    if np.any(m_ms):
        r_ms = raw[m_ms]
        k2 = np.where(_rint(r_ms) == 64.0, np.float32(39.0), r_ms)
        span_x = np.full(k2.shape, 1.44, dtype=np.float32)
        span_y = np.full(k2.shape, 0.68, dtype=np.float32)
        span_x = np.where(k2 == 39.0, np.float32(2.7), span_x)
        span_y = np.where(k2 == 39.0, np.float32(1.65), span_y)
        span_x = np.where(k2 == 40.0, np.float32(0.356), span_x)
        span_y = np.where(k2 == 40.0, np.float32(0.132), span_y)
        span_x = np.where(k2 == 41.0, np.float32(0.84), span_x)
        span_y = np.where(k2 == 41.0, np.float32(1.21), span_y)

        q = q18[m_ms]
        y5 = q[:, 1] / span_y
        stagger = np.where((k2 == 38.0) | (k2 == 40.0), _fract(np.floor(y5) * np.float32(0.5)), np.float32(0.0))
        cell_x = (q[:, 0] / span_x) + stagger
        cell_y = y5
        loc_x = np.abs(_fract(cell_x) - np.float32(0.5))
        loc_y = np.abs(_fract(cell_y) - np.float32(0.5))
        seam = np.minimum((np.float32(0.5) - loc_x) * span_x, (np.float32(0.5) - loc_y) * span_y)
        clarity = np.float32(1.0) - _smoothstep(np.float32(0.23), np.float32(0.98), fp[m_ms] / span_y)
        width = np.where(k2 == 40.0, np.float32(0.008), np.float32(0.019))
        # curb_line(seam, width, fp) proxy
        aa = np.maximum(fp[m_ms] * np.float32(0.5), np.float32(0.002))
        joint = (np.float32(1.0) - _smoothstep(width, width + aa, seam)) * clarity
        e275 = _hash_noise(np.stack([np.floor(cell_x) + 0.23, np.floor(cell_y) + 0.23], axis=1))
        lime = np.where(k2 == 40.0, np.float32(0.44), np.float32(-0.39))
        e287 = _hash_noise(np.stack([horiz[m_ms] * 1.31, q[:, 1] * 0.078], axis=1))
        e290 = _hash_noise(q * np.float32(11.0))
        var = (np.float32(1.0) + ((np.float32(0.31) * (e275 - np.float32(0.5)) + np.float32(0.084) * (e290 - np.float32(0.5))) * clarity)) + np.float32(0.12) * (e287 - np.float32(0.5))
        out[m_ms] = base[m_ms] * (var + lime * joint)[:, None]

    # 7. Paving / generic
    m_pv = br == BRANCH_PAVING
    if np.any(m_pv):
        r_pv = raw[m_pv]
        e_pv = _hash_noise(p[m_pv, :][:, [0, 2]] * np.float32(0.35))
        has_contact = ((r_pv >= 24.0) & (r_pv <= 28.0)) | (r_pv == 46.0) | (r_pv == 48.0)
        contact = np.where(has_contact, np.float32(0.86), np.float32(1.0))
        out[m_pv] = base[m_pv] * ((np.float32(0.92) + np.float32(0.16) * e_pv) * contact)[:, None]

    # 8. Excluded RT materials (distinct proxy marker so leakage into opaque path is detectable)
    m_ex = (br == BRANCH_EXCLUDED_GLASS) | (br == BRANCH_EXCLUDED_KOVIK) | (br == BRANCH_EXCLUDED_WATER)
    if np.any(m_ex):
        out[m_ex] = base[m_ex] * np.float32(0.65) + np.array([0.08, 0.14, 0.20], dtype=np.float32)

    return np.clip(out, np.float32(0.0), np.float32(4.0)).astype(np.float32)


def light(a: dict[str, np.ndarray], m: np.ndarray) -> np.ndarray:
    """CPU proxy of daylight directional+hemisphere lighting + Reinhard-like tonemap -> RGBA uint8."""
    n = a["n"]
    sun = np.array([0.52, 0.72, 0.46], dtype=np.float32)
    sun = sun / np.linalg.norm(sun)
    ndotl = np.clip(np.sum(n * sun[None, :], axis=1), np.float32(0.0), np.float32(1.0))
    hemi = np.float32(0.32) + np.float32(0.18) * np.clip(n[:, 1], np.float32(-1.0), np.float32(1.0))
    lit = m * (hemi + np.float32(0.95) * ndotl)[:, None]
    mapped = lit / (np.float32(1.0) + lit)
    rgb_u8 = np.clip(np.rint(mapped * np.float32(255.0)), 0, 255).astype(np.uint8)
    alpha = np.full((rgb_u8.shape[0], 1), 255, dtype=np.uint8)
    return np.concatenate([rgb_u8, alpha], axis=1)


def shade(a: dict[str, np.ndarray]) -> np.ndarray:
    return light(a, material(a))


def canvas() -> np.ndarray:
    return np.zeros((H, W, 4), dtype=np.uint8)


def reference(s: dict[str, np.ndarray]) -> dict[str, np.ndarray]:
    v = vis(s)
    mask = v >= 0
    idx = v[mask]
    a = attrs(s, idx)
    c = shade(a)

    rgba = canvas()
    rgba[mask] = c

    out_id = np.zeros((H, W), dtype=np.int32)
    out_depth = np.zeros((H, W), dtype=np.float32)
    out_tag = np.zeros((H, W), dtype=np.int32)
    out_raw = np.zeros((H, W), dtype=np.float32)
    out_branch = np.zeros((H, W), dtype=np.int32)

    out_id[mask] = a["id"]
    out_depth[mask] = a["depth"]
    out_tag[mask] = a["tag"]
    out_raw[mask] = a["raw"]
    out_branch[mask] = a["branch"]

    return {
        "vis": v,
        "rgba": rgba,
        "id": out_id,
        "depth": out_depth,
        "tag": out_tag,
        "raw": out_raw,
        "branch": out_branch,
    }
