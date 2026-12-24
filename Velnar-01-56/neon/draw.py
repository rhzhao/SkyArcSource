#!/usr/bin/env python3
"""
Reproducible 14-Period Dual-Scale Historical Atlas Renderer for Velnar (World 143 Neon).
Reads ../base/{base, modern, water, river.csv} and ./plan.json
to render 28 unified HD plates (plates/01.png - plates/28.png):
  - Odd plates  (01, 03, ..., 27): Full-region map (base for 01-13, modern ONLY for 14)
  - Even plates (02, 04, ..., 28): Local Kovik Estuary & City-Center map (6.56 x 6.56 km)
Zero scipy dependency (uses numpy + Pillow + numba).
"""

import csv
import json
import math
import os
from pathlib import Path

import numpy as np
from numba import njit
from PIL import Image, ImageDraw, ImageFilter, ImageFont

# Paths
SCRIPT_DIR = Path(__file__).resolve().parent
BASE_DIR = SCRIPT_DIR.parent / "base"
PLAN_PATH = SCRIPT_DIR / "plan.json"
PLATES_DIR = SCRIPT_DIR / "plates"

BASE_PATH = BASE_DIR / "base"
MODERN_PATH = BASE_DIR / "modern"
WATER_PATH = BASE_DIR / "water"
RIVER_CSV = BASE_DIR / "river.csv"

MAP_N = 3073
DS = 6  # 513x513 fast routing grid (numba Dijkstra ~15ms/query)

# Unified HD Plate dimensions
VIEW_PX = 1860
PAD_L, PAD_T, PAD_B, GAP = 36, 36, 36, 28
PANEL_W = 520
PLATE_W = PAD_L + VIEW_PX + GAP + PANEL_W + 32  # 2512
PLATE_H = PAD_T + VIEW_PX + PAD_B               # 1932

NO_LINE_START = set("。，、；：！？》）】”’·")


# ---------------------------------------------------------------------------
# Pure Numpy/PIL Morphology & Smoothing Helpers (No scipy needed)
# ---------------------------------------------------------------------------

def mask_dilate(mask: np.ndarray, iters: int = 1) -> np.ndarray:
    im = Image.fromarray((mask.astype(np.uint8) * 255))
    for _ in range(iters):
        im = im.filter(ImageFilter.MaxFilter(3))
    return np.array(im) > 128


def mask_erode(mask: np.ndarray, iters: int = 1) -> np.ndarray:
    im = Image.fromarray((mask.astype(np.uint8) * 255))
    for _ in range(iters):
        im = im.filter(ImageFilter.MinFilter(3))
    return np.array(im) > 128


def mask_open(mask: np.ndarray, iters: int = 1) -> np.ndarray:
    return mask_dilate(mask_erode(mask, iters), iters)


def mask_close(mask: np.ndarray, iters: int = 1) -> np.ndarray:
    return mask_erode(mask_dilate(mask, iters), iters)


def gauss_blur_2d(arr: np.ndarray, radius: float) -> np.ndarray:
    mn, mx = float(arr.min()), float(arr.max())
    if mx - mn < 1e-8:
        return arr.copy()
    norm = ((arr - mn) / (mx - mn) * 255.0).clip(0, 255).astype(np.uint8)
    im = Image.fromarray(norm).filter(ImageFilter.GaussianBlur(radius=radius))
    return np.array(im, dtype=np.float32) / 255.0 * (mx - mn) + mn


def smooth_1d(arr: np.ndarray, sigma: float = 2.5) -> np.ndarray:
    r = max(1, int(math.ceil(3 * sigma)))
    x = np.arange(-r, r + 1, dtype=np.float64)
    k = np.exp(-0.5 * (x / sigma) ** 2)
    k /= k.sum()
    padded = np.pad(arr, r, mode="edge")
    return np.convolve(padded, k, mode="valid")


@njit
def compute_edt_approx(mask_u8):
    """Two-pass Chamfer distance transform (very accurate & instant)."""
    H, W = mask_u8.shape
    d = np.full((H, W), 1e6, dtype=np.float32)
    for y in range(H):
        for x in range(W):
            if mask_u8[y, x] == 0:
                d[y, x] = 0.0
    for y in range(H):
        for x in range(W):
            v = d[y, x]
            if v == 0.0:
                continue
            if y > 0:
                if d[y - 1, x] + 1.0 < v:
                    v = d[y - 1, x] + 1.0
                if x > 0 and d[y - 1, x - 1] + 1.414 < v:
                    v = d[y - 1, x - 1] + 1.414
                if x + 1 < W and d[y - 1, x + 1] + 1.414 < v:
                    v = d[y - 1, x + 1] + 1.414
            if x > 0 and d[y, x - 1] + 1.0 < v:
                v = d[y, x - 1] + 1.0
            d[y, x] = v
    for y in range(H - 1, -1, -1):
        for x in range(W - 1, -1, -1):
            v = d[y, x]
            if v == 0.0:
                continue
            if y + 1 < H:
                if d[y + 1, x] + 1.0 < v:
                    v = d[y + 1, x] + 1.0
                if x + 1 < W and d[y + 1, x + 1] + 1.414 < v:
                    v = d[y + 1, x + 1] + 1.414
                if x > 0 and d[y + 1, x - 1] + 1.414 < v:
                    v = d[y + 1, x - 1] + 1.414
            if x + 1 < W and d[y, x + 1] + 1.0 < v:
                v = d[y, x + 1] + 1.0
            d[y, x] = v
    return d


@njit
def dijkstra_grid(cost, sy, sx):
    H, W = cost.shape
    N = H * W
    dist = np.full(N, 1e30, dtype=np.float64)
    pred = np.full(N, -1, dtype=np.int32)
    vis = np.zeros(N, dtype=np.uint8)
    h_node = np.empty(N * 4, dtype=np.int32)
    h_dist = np.empty(N * 4, dtype=np.float64)
    h_size = 0

    start = sy * W + sx
    dist[start] = 0.0
    h_node[0] = start
    h_dist[0] = 0.0
    h_size = 1

    dys = np.array([0, 1, 0, -1, 1, 1, -1, -1], dtype=np.int32)
    dxs = np.array([1, 0, -1, 0, 1, -1, 1, -1], dtype=np.int32)
    dd = np.array([1.0, 1.0, 1.0, 1.0, 1.41421356, 1.41421356, 1.41421356, 1.41421356], dtype=np.float64)

    while h_size > 0:
        u = h_node[0]
        du = h_dist[0]
        h_size -= 1
        if h_size > 0:
            ln = h_node[h_size]
            ld = h_dist[h_size]
            i = 0
            while True:
                l = 2 * i + 1
                if l >= h_size:
                    break
                r = l + 1
                sm = r if (r < h_size and h_dist[r] < h_dist[l]) else l
                if ld <= h_dist[sm]:
                    break
                h_node[i] = h_node[sm]
                h_dist[i] = h_dist[sm]
                i = sm
            h_node[i] = ln
            h_dist[i] = ld
        if vis[u]:
            continue
        vis[u] = 1
        uy = u // W
        ux = u - uy * W
        cu = cost[uy, ux]
        for k in range(8):
            vy = uy + dys[k]
            vx = ux + dxs[k]
            if 0 <= vy < H and 0 <= vx < W:
                v = vy * W + vx
                if not vis[v]:
                    nd = du + 0.5 * (cu + cost[vy, vx]) * dd[k]
                    if nd < dist[v]:
                        dist[v] = nd
                        pred[v] = u
                        idx = h_size
                        h_size += 1
                        while idx > 0:
                            p = (idx - 1) >> 1
                            if h_dist[p] <= nd:
                                break
                            h_node[idx] = h_node[p]
                            h_dist[idx] = h_dist[p]
                            idx = p
                        h_node[idx] = v
                        h_dist[idx] = nd
    return pred


# ---------------------------------------------------------------------------
# Fonts & Text Helpers
# ---------------------------------------------------------------------------

_FONT_CACHE = {}


def font_sans(size, bold=False):
    key = ("sans", size, bold)
    if key in _FONT_CACHE:
        return _FONT_CACHE[key]
    p = "/System/Library/Fonts/Hiragino Sans GB.ttc"
    f = None
    if os.path.exists(p):
        try:
            f = ImageFont.truetype(p, size=size, index=(2 if bold else 0))
        except Exception:
            f = None
    if f is None:
        p2 = "/System/Library/Fonts/STHeiti Medium.ttc"
        if os.path.exists(p2):
            f = ImageFont.truetype(p2, size=size, index=0)
        else:
            f = ImageFont.load_default()
    _FONT_CACHE[key] = f
    return f


def font_serif(size, bold=False):
    key = ("serif", size, bold)
    if key in _FONT_CACHE:
        return _FONT_CACHE[key]
    p = "/System/Library/Fonts/Supplemental/Songti.ttc"
    f = None
    if os.path.exists(p):
        for idx in ([1, 0] if bold else [0]):
            try:
                f = ImageFont.truetype(p, size=size, index=idx)
                break
            except Exception:
                pass
    if f is None:
        f = font_sans(size, bold=bold)
    _FONT_CACHE[key] = f
    return f


def wrap_cn(draw, text, font, max_w):
    lines, cur = [], ""
    for ch in text:
        cand = cur + ch
        bw = draw.textbbox((0, 0), cand, font=font)[2]
        if bw <= max_w or (ch in NO_LINE_START and cur):
            cur = cand
        else:
            if cur:
                lines.append(cur)
            cur = ch
    if cur:
        lines.append(cur)
    return lines


def draw_text_halo(draw, xy, text, font, fill, halo, sw=3):
    draw.text(xy, text, font=font, fill=fill, stroke_width=sw, stroke_fill=halo)


# ---------------------------------------------------------------------------
# High-Latitude Subarctic Relief + Studio.json Western Hydrology Renderer
# ---------------------------------------------------------------------------

def render_subarctic_relief(elev, wat, river_pts, studio_hydro):
    """Render high-latitude low-snowline boreal shaded relief RGBA (3073x3073)."""
    is_w = elev < wat
    gy, gx = np.gradient(elev, 16.0)
    az = math.radians(315.0)
    alt = math.radians(38.0)
    hs = (math.sin(alt) + math.cos(alt) * (-gx * math.cos(az) - gy * math.sin(az)) /
          np.sqrt(1.0 + gx * gx + gy * gy))
    hs = np.clip(hs, 0.20, 1.24)

    e = np.clip(elev, 0.0, 3300.0)
    stops = [0, 30, 160, 420, 760, 960, 1180, 1650, 3300]
    cols = np.array([
        [164, 170, 144],  # flat coastal terrace / subarctic meadow
        [104, 130, 94],   # boreal spruce lowland
        [84,  110, 78],   # deep dark taiga
        [114, 118, 94],   # subalpine tundra/lichen
        [136, 132, 124],  # alpine slate & scree
        [188, 198, 206],  # low snowline (~960-1050m)
        [226, 234, 242],  # permanent snowpack
        [244, 248, 253],  # high snowfield
        [252, 254, 255],  # glacial peaks
    ], dtype=np.float32)

    rgb = np.zeros((MAP_N, MAP_N, 3), dtype=np.float32)
    for c in range(3):
        rgb[:, :, c] = np.interp(e, stops, cols[:, c])
    rgb *= (0.44 + 0.66 * hs)[:, :, None]

    # Cold subarctic sea & fjord bathymetry (highlights -24m Velnar Bank subtly!)
    depth = np.clip(wat - elev, 0.0, 260.0)
    w_r = np.interp(depth, [0, 12, 35, 110, 260], [66, 48, 36, 24, 16])
    w_g = np.interp(depth, [0, 12, 35, 110, 260], [120, 98, 78, 56, 42])
    w_b = np.interp(depth, [0, 12, 35, 110, 260], [148, 126, 108, 86, 70])
    rgb[is_w, 0] = w_r[is_w]
    rgb[is_w, 1] = w_g[is_w]
    rgb[is_w, 2] = w_b[is_w]

    # Elevated glacial lakes (Tavo 1264m, Skalen 738m)
    gl_lake = is_w & (wat > 4.0)
    rgb[gl_lake, 0] = 66
    rgb[gl_lake, 1] = 148
    rgb[gl_lake, 2] = 184

    # Crisp subtle coastline highlight
    coast = is_w & mask_dilate(~is_w, iters=1)
    rgb[coast] = rgb[coast] * 0.65 + np.array([150, 188, 204], dtype=np.float32) * 0.35

    img = Image.fromarray(np.clip(rgb, 0, 255).astype(np.uint8)).convert("RGBA")
    dr = ImageDraw.Draw(img)

    # Paint Studio.json Western Hydrology (R13 Vira Lake+River, R14 Skala River, R16 Luma Twin Lakes, R15 Mire Kettle Lakes)
    lake_fill = (52, 134, 168, 232)
    lake_edge = (118, 198, 224, 230)
    river_outer = (36, 102, 138, 232)
    river_inner = (88, 184, 218, 240)

    # R13 upstream lake & slender mountain-hugging river to northern sea
    r13_lake = [tuple(p) for p in studio_hydro["r13_lake"]]
    dr.polygon(r13_lake, fill=lake_fill, outline=lake_edge)
    r13_riv = [tuple(p) for p in studio_hydro["r13_river"]]
    dr.line(r13_riv, fill=river_outer, width=9, joint="curve")
    dr.line(r13_riv, fill=river_inner, width=5, joint="curve")

    # R14 river flowing out from NW corner of Skalen Lake along ridges to Velnar Sea
    r14_riv = [tuple(p) for p in studio_hydro["r14_river"]]
    dr.line(r14_riv, fill=river_outer, width=10, joint="curve")
    dr.line(r14_riv, fill=river_inner, width=5, joint="curve")

    # R16 two large lakes on the western plain
    for lk in studio_hydro["r16_lakes"]:
        pts = [tuple(p) for p in lk]
        dr.polygon(pts, fill=lake_fill, outline=lake_edge)
        dr.line(pts + [pts[0]], fill=lake_edge, width=3)

    # R15 dense cluster of small glacial kettle lakes (deterministic seed!)
    rng = np.random.default_rng(14315)
    bx0, by0, bx1, by1 = studio_hydro["r15_kettle_bounds"]
    cx_m, cy_m = (bx0 + bx1) * 0.5, (by0 + by1) * 0.5
    rx_m, ry_m = (bx1 - bx0) * 0.48, (by1 - by0) * 0.48
    kettles = []
    for _ in range(120):
        if len(kettles) >= 34:
            break
        kx = rng.uniform(bx0 + 18, bx1 - 18)
        ky = rng.uniform(by0 + 18, by1 - 18)
        if ((kx - cx_m) / rx_m) ** 2 + ((ky - cy_m) / ry_m) ** 2 > 0.92:
            continue
        if any(math.hypot(kx - ox, ky - oy) < 28 for ox, oy, _, _ in kettles):
            continue
        rw = rng.uniform(10, 23)
        rh = rng.uniform(8, 19)
        kettles.append((kx, ky, rw, rh))
        pts = []
        ang0 = rng.uniform(0, math.pi * 2)
        for j in range(10):
            a = ang0 + j * 2 * math.pi / 10
            jit = rng.uniform(0.82, 1.16)
            pts.append((kx + math.cos(a) * rw * jit, ky + math.sin(a) * rh * jit))
        dr.polygon(pts, fill=lake_fill, outline=lake_edge)

    # Paint true curved Kova River onto full base
    r_list = [(float(p[0]), float(p[1])) for p in river_pts]
    dr.line(r_list, fill=(40, 114, 150, 240), width=6, joint="curve")
    dr.line(r_list, fill=(96, 192, 224, 240), width=3, joint="curve")
    return img


# ---------------------------------------------------------------------------
# Terrain-Aware Router (Numba Dijkstra, Land & Water)
# ---------------------------------------------------------------------------

class TerrainRouter:
    def __init__(self, base, water):
        self.base = base
        self.water = water
        self.is_water = base < water
        self.is_land = ~self.is_water
        gy, gx = np.gradient(base, 16.0)
        self.slope_deg = np.degrees(np.arctan(np.hypot(gx, gy)))

        self.base_ds = base[::DS, ::DS]
        self.water_ds = water[::DS, ::DS]
        self.is_water_ds = self.base_ds < self.water_ds
        self.is_land_ds = ~self.is_water_ds
        self.slope_ds = self.slope_deg[::DS, ::DS]
        self.h, self.w = self.base_ds.shape

        slope = np.clip(self.slope_ds, 0, 60)
        elev = np.clip(self.base_ds, 0, 3500)
        lcost = 1.0 + 0.052 * (slope ** 1.85) + 0.0022 * elev
        self.land_cost = np.where(self.is_water_ds, 32000.0, lcost).astype(np.float32)

        edt = compute_edt_approx(self.is_water_ds.astype(np.uint8))
        wcost = 1.0 + 4.8 / (edt + 0.7)
        self.water_cost = np.where(self.is_land_ds, 32000.0, wcost).astype(np.float32)

        self._land_cache = {}
        self._water_cache = {}
        self._route_land_memo = {}
        self._route_water_memo = {}

    def _snap(self, x, y, mask_ds, radius=24):
        gx = int(np.clip(round(x / DS), 0, self.w - 1))
        gy = int(np.clip(round(y / DS), 0, self.h - 1))
        if mask_ds[gy, gx]:
            return gx, gy
        y0, y1 = max(0, gy - radius), min(self.h, gy + radius + 1)
        x0, x1 = max(0, gx - radius), min(self.w, gx + radius + 1)
        sub = mask_ds[y0:y1, x0:x1]
        if not sub.any():
            return gx, gy
        ys, xs = np.where(sub)
        k = int(np.argmin((xs + x0 - gx) ** 2 + (ys + y0 - gy) ** 2))
        return int(xs[k] + x0), int(ys[k] + y0)

    def _trace(self, cost_grid, cache, p1, p2, mask_ds):
        sx, sy = self._snap(p1[0], p1[1], mask_ds)
        ex, ey = self._snap(p2[0], p2[1], mask_ds)
        key_s = (sy, sx)
        if key_s not in cache:
            cache[key_s] = dijkstra_grid(cost_grid, sy, sx)
        preds = cache[key_s]
        sn, en = sy * self.w + sx, ey * self.w + ex
        pts, cur, guard = [], en, 0
        while cur >= 0 and cur != sn and guard < 6000:
            py, px = divmod(int(cur), self.w)
            pts.append((px * DS + DS * 0.5, py * DS + DS * 0.5))
            cur = int(preds[cur])
            guard += 1
        pts.append((sx * DS + DS * 0.5, sy * DS + DS * 0.5))
        pts.reverse()
        pts[0], pts[-1] = (float(p1[0]), float(p1[1])), (float(p2[0]), float(p2[1]))
        return self._smooth(pts, 2.4)

    @staticmethod
    def _smooth(pts, sigma=2.4):
        if len(pts) < 6:
            return pts
        arr = np.array(pts, dtype=np.float64)
        xs = smooth_1d(arr[:, 0], sigma=sigma)
        ys = smooth_1d(arr[:, 1], sigma=sigma)
        xs[0], ys[0] = arr[0, 0], arr[0, 1]
        xs[-1], ys[-1] = arr[-1, 0], arr[-1, 1]
        step = max(1, len(xs) // 110)
        out = [(float(xs[i]), float(ys[i])) for i in range(0, len(xs), step)]
        if out[-1] != (float(xs[-1]), float(ys[-1])):
            out.append((float(xs[-1]), float(ys[-1])))
        return out

    def route_land(self, p1, p2):
        key = (p1, p2)
        if key not in self._route_land_memo:
            self._route_land_memo[key] = self._trace(self.land_cost, self._land_cache, p1, p2, self.is_land_ds)
        return self._route_land_memo[key]

    def route_water(self, p1, p2, waypoints=None):
        wp_t = tuple(tuple(w) for w in waypoints) if waypoints else ()
        key = (p1, p2, wp_t)
        if key not in self._route_water_memo:
            seq = [p1] + list(wp_t) + [p2]
            full = []
            for i in range(len(seq) - 1):
                seg = self._trace(self.water_cost, self._water_cache, seq[i], seq[i + 1], self.is_water_ds)
                full.extend(seg[1:] if full else seg)
            self._route_water_memo[key] = self._smooth(full, 2.8)
        return self._route_water_memo[key]


# ---------------------------------------------------------------------------
# Vector Primitives
# ---------------------------------------------------------------------------

def draw_dashed(draw, pts, color, width=4, dash=14, gap=10, halo=None, halo_extra=3):
    if len(pts) < 2:
        return
    arr = np.array(pts, dtype=np.float64)
    diffs = np.diff(arr, axis=0)
    seglens = np.hypot(diffs[:, 0], diffs[:, 1])
    cum = np.concatenate([[0.0], np.cumsum(seglens)])
    total = cum[-1]
    if total < 2:
        return
    t = 0.0
    while t < total:
        t1 = min(total, t + dash)
        ts = np.linspace(t, t1, max(2, int((t1 - t) / 4) + 1))
        seg = list(zip(np.interp(ts, cum, arr[:, 0]).tolist(),
                       np.interp(ts, cum, arr[:, 1]).tolist()))
        if halo is not None:
            draw.line(seg, fill=halo, width=width + halo_extra, joint="curve")
        draw.line(seg, fill=color, width=width, joint="curve")
        t += dash + gap


def draw_solid(draw, pts, color, width=4, halo=None, halo_extra=3):
    if len(pts) < 2:
        return
    if halo is not None:
        draw.line(pts, fill=halo, width=width + halo_extra, joint="curve")
    draw.line(pts, fill=color, width=width, joint="curve")


def draw_rail(draw, pts, width=5):
    if len(pts) < 2:
        return
    draw.line(pts, fill=(248, 250, 252, 235), width=width + 4, joint="curve")
    draw.line(pts, fill=(30, 41, 59, 255), width=width + 1, joint="curve")
    draw_dashed(draw, pts, color=(248, 250, 252, 255), width=max(2, width - 2), dash=10, gap=10)


def draw_express(draw, pts, width=6):
    if len(pts) < 2:
        return
    draw.line(pts, fill=(68, 20, 10, 230), width=width + 4, joint="curve")
    draw.line(pts, fill=(255, 112, 52, 255), width=width, joint="curve")
    draw.line(pts, fill=(255, 236, 179, 225), width=2, joint="curve")


def draw_bridge_line(draw, pts, width=10):
    if len(pts) < 2:
        return
    draw.line(pts, fill=(15, 23, 42, 255), width=width + 5, joint="curve")
    draw.line(pts, fill=(250, 204, 21, 255), width=width, joint="curve")
    draw.line(pts, fill=(255, 255, 255, 235), width=max(2, width - 6), joint="curve")


def draw_demolished_road(draw, pts, width=6):
    """Draw unmistakable demolished road indicator: crimson dashed line with X cross-ticks."""
    if len(pts) < 2:
        return
    draw_dashed(draw, pts, (244, 63, 94, 235), width=width, dash=14, gap=12, halo=(15, 23, 42, 200), halo_extra=4)
    arr = np.array(pts, dtype=np.float64)
    diffs = np.diff(arr, axis=0)
    cum = np.concatenate([[0.0], np.cumsum(np.hypot(diffs[:, 0], diffs[:, 1]))])
    total = cum[-1]
    d = 28.0
    while d < total - 18:
        x = float(np.interp(d, cum, arr[:, 0]))
        y = float(np.interp(d, cum, arr[:, 1]))
        s = 7
        draw.line([(x - s, y - s), (x + s, y + s)], fill=(254, 205, 211, 250), width=3)
        draw.line([(x - s, y + s), (x + s, y - s)], fill=(254, 205, 211, 250), width=3)
        d += 44.0


def draw_dam_bar(draw, pts):
    """Draw concrete R07 river-mouth dam symbol with buttress teeth."""
    if len(pts) < 2:
        return
    draw.line(pts, fill=(15, 23, 42, 255), width=24)
    draw.line(pts, fill=(148, 163, 184, 255), width=16)
    draw_dashed(draw, pts, (248, 113, 113, 255), width=6, dash=10, gap=8)


def draw_ferris_wheel(draw, cx, cy, r=24):
    """Draw crisp landmark Ferris Wheel vector symbol on dry lakeside land."""
    # Support A-frame legs
    draw.line([(cx, cy), (cx - r * 0.72, cy + r * 1.15)], fill=(15, 23, 42, 250), width=7)
    draw.line([(cx, cy), (cx + r * 0.72, cy + r * 1.15)], fill=(15, 23, 42, 250), width=7)
    draw.line([(cx, cy), (cx - r * 0.72, cy + r * 1.15)], fill=(250, 204, 21, 255), width=4)
    draw.line([(cx, cy), (cx + r * 0.72, cy + r * 1.15)], fill=(250, 204, 21, 255), width=4)
    draw.line([(cx - r * 0.9, cy + r * 1.15), (cx + r * 0.9, cy + r * 1.15)], fill=(250, 204, 21, 255), width=4)
    # Outer rim & spokes
    draw.ellipse([cx - r - 2, cy - r - 2, cx + r + 2, cy + r + 2], outline=(15, 23, 42, 245), width=7)
    draw.ellipse([cx - r, cy - r, cx + r, cy + r], outline=(254, 240, 138, 255), width=4)
    for k in range(8):
        a = k * math.pi / 4
        ex, ey = cx + math.cos(a) * r, cy + math.sin(a) * r
        draw.line([(cx, cy), (ex, ey)], fill=(255, 255, 255, 225), width=2)
        draw.ellipse([ex - 4, ey - 4, ex + 4, ey + 4], fill=(244, 63, 94, 255), outline=(255, 255, 255, 255), width=1)
    draw.ellipse([cx - 6, cy - 6, cx + 6, cy + 6], fill=(250, 204, 21, 255), outline=(15, 23, 42, 255), width=2)


def draw_chevrons(draw, pts, color, spacing=145, size=6):
    arr = np.array(pts, dtype=np.float64)
    if len(arr) < 4:
        return
    diffs = np.diff(arr, axis=0)
    cum = np.concatenate([[0.0], np.cumsum(np.hypot(diffs[:, 0], diffs[:, 1]))])
    total = cum[-1]
    if total < spacing * 0.9:
        return
    d = spacing * 0.55
    while d < total - spacing * 0.45:
        x0, y0 = float(np.interp(d - 4, cum, arr[:, 0])), float(np.interp(d - 4, cum, arr[:, 1]))
        x1, y1 = float(np.interp(d + 4, cum, arr[:, 0])), float(np.interp(d + 4, cum, arr[:, 1]))
        ang = math.atan2(y1 - y0, x1 - x0)
        mx, my = (x0 + x1) * 0.5, (y0 + y1) * 0.5
        a1, a2 = ang + math.pi * 0.78, ang - math.pi * 0.78
        draw.line([(mx + math.cos(a1) * size, my + math.sin(a1) * size),
                   (mx + math.cos(ang) * size * 0.55, my + math.sin(ang) * size * 0.55),
                   (mx + math.cos(a2) * size, my + math.sin(a2) * size)], fill=color, width=2)
        d += spacing


# ---------------------------------------------------------------------------
# Collision-Free Label Placer
# ---------------------------------------------------------------------------

class LabelPlacer:
    def __init__(self, w=VIEW_PX, h=VIEW_PX, margin=16):
        self.w = w
        self.h = h
        self.margin = margin
        self.boxes = []

    def reserve(self, x0, y0, x1, y1, pad=4):
        self.boxes.append((x0 - pad, y0 - pad, x1 + pad, y1 + pad))

    def _overlaps(self, box):
        x0, y0, x1, y1 = box
        if x0 < self.margin or y0 < self.margin or x1 > self.w - self.margin or y1 > self.h - self.margin:
            return True
        for bx0, by0, bx1, by1 in self.boxes:
            if not (x1 <= bx0 or x0 >= bx1 or y1 <= by0 or y0 >= by1):
                return True
        return False

    def place_around(self, ax, ay, w, h, anchor_r=12, pad=5, prefer_dirs=None):
        if prefer_dirs is None:
            prefer_dirs = [
                (1, 0), (1, -0.7), (1, 0.7), (-1, 0), (-1, -0.7), (-1, 0.7),
                (0, -1), (0, 1), (0.7, -1), (-0.7, -1), (0.7, 1), (-0.7, 1),
            ]
        for mult in [1.0, 1.5, 2.1, 2.9, 3.9, 5.0]:
            leader = mult >= 2.1
            dist = anchor_r + 7 * mult + (18 * (mult - 1.5) if mult > 1.5 else 0)
            for dx, dy in prefer_dirs:
                n = math.hypot(dx, dy)
                ux, uy = dx / n, dy / n
                cx, cy = ax + ux * dist, ay + uy * dist
                x0 = cx if ux > 0.35 else (cx - w if ux < -0.35 else cx - w / 2)
                y0 = cy if uy > 0.35 else (cy - h if uy < -0.35 else cy - h / 2)
                box = (x0, y0, x0 + w, y0 + h)
                if not self._overlaps(box):
                    self.reserve(*box, pad=pad)
                    return x0, y0, leader
        best_box = (float(np.clip(ax + anchor_r + 8, self.margin, self.w - self.margin - w)),
                    float(np.clip(ay - h / 2, self.margin, self.h - self.margin - h)), 0, 0)
        best_box = (best_box[0], best_box[1], best_box[0] + w, best_box[1] + h)
        best_ov = 1e18
        for deg in range(0, 360, 24):
            ang = math.radians(deg)
            for dist in [anchor_r + 32, anchor_r + 72, anchor_r + 115]:
                x0 = float(np.clip(ax + math.cos(ang) * dist - w / 2, self.margin, self.w - self.margin - w))
                y0 = float(np.clip(ay + math.sin(ang) * dist - h / 2, self.margin, self.h - self.margin - h))
                box = (x0, y0, x0 + w, y0 + h)
                ov = sum(max(0.0, min(box[2], bx1) - max(box[0], bx0)) *
                         max(0.0, min(box[3], by1) - max(box[1], by0))
                         for bx0, by0, bx1, by1 in self.boxes)
                if ov < best_ov:
                    best_ov, best_box = ov, box
        self.reserve(*best_box, pad=pad)
        return best_box[0], best_box[1], True

    def place_centered_if_free(self, cx, cy, w, h, pad=5):
        for dx, dy in [(0, 0), (0, -24), (0, 24), (36, 0), (-36, 0), (0, -48), (0, 48)]:
            x0, y0 = cx + dx - w / 2, cy + dy - h / 2
            box = (x0, y0, x0 + w, y0 + h)
            if not self._overlaps(box):
                self.reserve(*box, pad=pad)
                return x0, y0
        return None


# ---------------------------------------------------------------------------
# Styles & Symbols
# ---------------------------------------------------------------------------

REG_ZONE_STYLES = {
    "farm":  {"fill": (228, 178, 58, 92),  "edge": (196, 134, 18, 200), "name": "耐寒农耕与牧场带"},
    "solar": {"fill": (56, 189, 248, 96),  "edge": (14, 165, 233, 220), "name": "夏阳光伏—合成甲烷阵"},
    "eco":   {"fill": (45, 212, 168, 84),  "edge": (16, 168, 128, 210), "name": "河湖湿地生态保育区"},
}

IND_STYLES = {
    "fish":    {"bg": (2, 132, 199, 238),  "bd": (224, 242, 254, 255), "g": "渔", "name": "高纬渔猎与破冰港"},
    "timber":  {"bg": (120, 80, 40, 238),  "bd": (254, 243, 199, 255), "g": "林", "name": "林木泥炭与西陆商道"},
    "farm":    {"bg": (180, 120, 12, 238), "bd": (254, 243, 199, 255), "g": "农", "name": "寒原粮牧仓"},
    "mining":  {"bg": (190, 24, 93, 238),  "bd": (252, 231, 243, 255), "g": "矿", "name": "煤/铜/锂/铀矿采冶"},
    "hydro":   {"bg": (13, 148, 136, 238), "bd": (204, 251, 241, 255), "g": "水", "name": "高山水电与峡谷电站"},
    "propane": {"bg": (217, 70, 239, 238), "bd": (250, 232, 255, 255), "g": "丙", "name": "丙烷与合成甲烷化工"},
    "energy":  {"bg": (234, 88, 12, 238),  "bd": (255, 237, 213, 255), "g": "热", "name": "煤气/区域热电"},
    "solar":   {"bg": (2, 132, 199, 238),  "bd": (254, 240, 138, 255), "g": "光", "name": "夏阳光伏储甲烷"},
    "nuclear": {"bg": (220, 38, 38, 238),  "bd": (254, 240, 138, 255), "g": "核", "name": "核能热电联产"},
    "battery": {"bg": (37, 99, 235, 238),  "bd": (219, 234, 254, 255), "g": "电", "name": "高寒电池制造"},
    "space":   {"bg": (99, 102, 241, 238), "bd": (224, 231, 255, 255), "g": "航", "name": "极轨甲烷航天/测控"},
    "airport": {"bg": (245, 158, 11, 242), "bd": (255, 251, 235, 255), "g": "空", "name": "填海融雪机场岛"},
    "transit": {"bg": (15, 118, 110, 238), "bd": (204, 251, 241, 255), "g": "运", "name": "联运枢纽/暗滩勘测"},
    "eco":     {"bg": (5, 150, 105, 238),  "bd": (209, 250, 229, 255), "g": "保", "name": "湿地与水源保育"},
}

LOCAL_ZONE_STYLES = {
    "clan":     {"fill": (217, 119, 6, 112),  "edge": (254, 215, 170, 232), "name": "早期双岸氏族冬屋"},
    "oldtown":  {"fill": (220, 68, 55, 108),  "edge": (254, 202, 202, 235), "name": "老城核心/密集街区"},
    "heritage": {"fill": (194, 65, 12, 126),  "edge": (253, 224, 71, 248),  "name": "保留河弯历史街区"},
    "grid":     {"fill": (245, 158, 11, 98),  "edge": (254, 240, 138, 230), "name": "扩张规划格网街区"},
    "arcade":   {"fill": (251, 191, 36, 126), "edge": (255, 251, 235, 245), "name": "黄金中心商办暖廊"},
    "newtown":  {"fill": (45, 212, 191, 102), "edge": (153, 246, 228, 242), "name": "整齐舒适新区(含R1)"},
    "resort":   {"fill": (244, 114, 182, 92), "edge": (251, 207, 232, 240), "name": "奥克托克度假岛(R12)"},
    "farm":     {"fill": (163, 210, 72, 95),  "edge": (110, 168, 36, 210),  "name": "耐寒大麦与芜菁田"},
    "yard":     {"fill": (148, 116, 86, 115), "edge": (226, 204, 180, 220), "name": "船坞/煤栈/料场"},
    "ind":      {"fill": (159, 18, 57, 122),  "edge": (253, 164, 175, 235), "name": "煤气/重工/旧罐区"},
    "propane":  {"fill": (192, 38, 211, 115), "edge": (245, 208, 254, 240), "name": "丙烷合成与罐区"},
    "port":     {"fill": (37, 99, 235, 118),  "edge": (191, 219, 254, 240), "name": "深水港/空铁联运港"},
    "energy":   {"fill": (234, 88, 12, 125),  "edge": (254, 215, 170, 240), "name": "区域集中热电总站"},
    "nuclear":  {"fill": (220, 38, 38, 142),  "edge": (254, 240, 138, 250), "name": "科拉模块化核热电"},
    "park":     {"fill": (16, 185, 129, 110), "edge": (167, 243, 208, 245), "name": "中央公园/平缓湖岸坡"},
}

LOCAL_MARKER_COLORS = {
    "wharf":       (14, 165, 233, 240),
    "camp":        (180, 83, 9, 240),
    "wood":        (120, 80, 40, 240),
    "civic":       (234, 179, 8, 245),
    "mill":        (13, 148, 136, 240),
    "beacon":      (249, 115, 22, 245),
    "port":        (37, 99, 235, 240),
    "ind":         (190, 24, 93, 240),
    "energy":      (234, 88, 12, 240),
    "rail":        (30, 41, 59, 245),
    "propane":     (192, 38, 211, 245),
    "nuclear":     (220, 38, 38, 250),
    "battery":     (37, 99, 235, 245),
    "park":        (5, 150, 105, 245),
    "lake":        (14, 165, 233, 250),
    "interchange": (245, 158, 11, 250),
    "beach":       (250, 204, 21, 250),
    "resort":      (236, 72, 153, 250),
    "demol":       (244, 63, 94, 250),
    "airport":     (245, 158, 11, 250),
}


def draw_settlement(draw, x, y, tier):
    if tier == "capital":
        r = 16
        draw.ellipse([x - r - 2, y - r - 2, x + r + 2, y + r + 2], fill=(15, 23, 42, 230))
        draw.ellipse([x - r, y - r, x + r, y + r], fill=(185, 28, 28, 255), outline=(254, 243, 199, 255), width=3)
        pts = [(x + (9 if i % 2 == 0 else 4) * math.cos(-math.pi / 2 + i * math.pi / 5),
                y + (9 if i % 2 == 0 else 4) * math.sin(-math.pi / 2 + i * math.pi / 5)) for i in range(10)]
        draw.polygon(pts, fill=(250, 204, 21, 255))
        return r + 3
    elif tier == "city":
        r = 12
        draw.ellipse([x - r - 2, y - r - 2, x + r + 2, y + r + 2], fill=(15, 23, 42, 220))
        draw.ellipse([x - r, y - r, x + r, y + r], fill=(220, 38, 38, 255), outline=(255, 255, 255, 255), width=3)
        draw.ellipse([x - 4, y - 4, x + 4, y + 4], fill=(254, 240, 138, 255))
        return r + 3
    elif tier == "town":
        r = 9
        draw.ellipse([x - r - 1, y - r - 1, x + r + 1, y + r + 1], fill=(15, 23, 42, 210))
        draw.ellipse([x - r, y - r, x + r, y + r], fill=(251, 191, 36, 255), outline=(153, 27, 27, 255), width=2)
        draw.ellipse([x - 3, y - 3, x + 3, y + 3], fill=(153, 27, 27, 255))
        return r + 2
    else:
        r = 6
        draw.ellipse([x - r - 1, y - r - 1, x + r + 1, y + r + 1], fill=(15, 23, 42, 190))
        draw.ellipse([x - r, y - r, x + r, y + r], fill=(255, 251, 235, 255), outline=(146, 64, 14, 255), width=2)
        return r + 2


def draw_ind_hex(draw, x, y, cat, r=10):
    st = IND_STYLES[cat]
    pts = [(x, y - r - 1), (x + r, y - r * 0.45), (x + r, y + r * 0.45),
           (x, y + r + 1), (x - r, y + r * 0.45), (x - r, y - r * 0.45)]
    draw.polygon(pts, fill=st["bg"], outline=st["bd"])
    draw.line(pts + [pts[0]], fill=st["bd"], width=2)
    f = font_sans(12, bold=True)
    bb = draw.textbbox((0, 0), st["g"], font=f)
    draw.text((x - (bb[2] - bb[0]) / 2 - bb[0], y - (bb[3] - bb[1]) / 2 - bb[1]),
              st["g"], font=f, fill=(255, 255, 255, 255))
    return r + 3


# ---------------------------------------------------------------------------
# Terrain-Clipped Regional Masks
# ---------------------------------------------------------------------------

def make_organic_noise(h, w):
    rng = np.random.default_rng(14302)
    raw = rng.standard_normal((h, w)).astype(np.float32)
    n = gauss_blur_2d(raw, radius=10.0)
    return n / (np.std(n) + 1e-6) * 0.20


def build_regional_zones(router, zones_list, organic_noise, land_v):
    if not zones_list:
        return Image.new("RGBA", (VIEW_PX, VIEW_PX), (0, 0, 0, 0))
    H, W = router.h, router.w
    yy, xx = np.mgrid[0:H, 0:W]
    arr_out = np.zeros((VIEW_PX, VIEW_PX, 4), dtype=np.uint8)

    for z in zones_list:
        st = REG_ZONE_STYLES[z["kind"]]
        max_e = z.get("max_elev", 420)
        min_e = z.get("min_elev", 1.5)
        max_s = z.get("max_slope", 15)
        mask = np.zeros((H, W), dtype=np.float32)
        for cx, cy, rx, ry in z["centers"]:
            d2 = ((xx - cx / DS) / (rx / DS)) ** 2 + ((yy - cy / DS) / (ry / DS)) ** 2
            mask = np.maximum(mask, np.clip(1.20 - d2 + organic_noise, 0.0, 1.0))
        suit = (router.is_land_ds & (router.base_ds >= min_e) &
                (router.base_ds <= max_e) & (router.slope_ds <= max_s))
        bm = mask_open(mask_close((mask > 0.25) & suit, iters=2) & router.is_land_ds, iters=1)
        if not bm.any():
            continue
        v_bm = (np.array(Image.fromarray((bm.astype(np.uint8) * 255)).resize(
            (VIEW_PX, VIEW_PX), Image.Resampling.BILINEAR)) > 128) & land_v
        edge = v_bm & (~mask_erode(v_bm, iters=2))
        arr_out[v_bm] = st["fill"]
        arr_out[edge] = st["edge"]
    return Image.fromarray(arr_out)


def build_regional_urban(router, urban_list, land_v):
    if not urban_list:
        return Image.new("RGBA", (VIEW_PX, VIEW_PX), (0, 0, 0, 0))
    H, W = router.h, router.w
    yy, xx = np.mgrid[0:H, 0:W]
    mask = np.zeros((H, W), dtype=np.float32)
    for z in urban_list:
        d2 = ((xx - z["x"] / DS) / (z["rx"] / DS)) ** 2 + ((yy - z["y"] / DS) / (z["ry"] / DS)) ** 2
        mask = np.maximum(mask, np.clip(1.15 - d2, 0.0, 1.0))
    bm = mask_close((mask > 0.20) & router.is_land_ds & (router.slope_ds < 22) & (router.base_ds < 340), iters=1) & router.is_land_ds
    v_bm = (np.array(Image.fromarray((bm.astype(np.uint8) * 255)).resize(
        (VIEW_PX, VIEW_PX), Image.Resampling.BILINEAR)) > 128) & land_v
    edge = v_bm & (~mask_erode(v_bm, iters=2))
    arr = np.zeros((VIEW_PX, VIEW_PX, 4), dtype=np.uint8)
    arr[v_bm] = (239, 68, 68, 95)
    arr[edge] = (185, 28, 28, 215)
    return Image.fromarray(arr)


# ---------------------------------------------------------------------------
# Scale Bar & Unified Atlas Plate Composer
# ---------------------------------------------------------------------------

def draw_scale_card(img_rgba, mode="regional", local_span_px=410):
    draw = ImageDraw.Draw(img_rgba)
    if mode == "regional":
        px_per_km = VIEW_PX / (MAP_N * 0.016)
        bar_km = 10.0
        ticks = [(0, "0"), (2, "2"), (5, "5"), (10, "10 公里")]
        sub = "全境比例尺  ·  图幅 49.2 × 49.2 公里（北上）"
    else:
        px_per_km = VIEW_PX / (local_span_px * 0.016)
        bar_km = 1.5
        ticks = [(0, "0"), (0.5, "0.5"), (1.0, "1"), (1.5, "1.5 公里")]
        sub = f"河口局部比例尺  ·  图幅 {local_span_px * 0.016:.2f} × {local_span_px * 0.016:.2f} 公里（北上）"

    bar_w = int(round(bar_km * px_per_km))
    px0, py0 = 26, VIEW_PX - 102
    pw, ph = max(500, bar_w + 152), 82
    draw.rounded_rectangle([px0, py0, px0 + pw, py0 + ph], radius=10,
                           fill=(15, 23, 42, 224), outline=(197, 160, 89, 238), width=2)

    nx, ny = px0 + 40, py0 + 44
    draw.text((nx - 7, py0 + 6), "N", font=font_sans(18, bold=True), fill=(250, 204, 21, 255))
    draw.polygon([(nx, ny - 12), (nx - 9, ny + 22), (nx, ny + 15)], fill=(250, 204, 21, 255))
    draw.polygon([(nx, ny - 12), (nx + 9, ny + 22), (nx, ny + 15)], fill=(226, 232, 240, 255))

    sx, sy, bh = px0 + 92, py0 + 38, 10
    for i in range(len(ticks) - 1):
        a = ticks[i][0] * px_per_km
        b = ticks[i + 1][0] * px_per_km
        col = (250, 204, 21, 255) if i % 2 == 0 else (248, 250, 252, 255)
        draw.rectangle([sx + a, sy, sx + b, sy + bh], fill=col, outline=(15, 23, 42, 255), width=1)
    f_t = font_sans(15, bold=True)
    for km, lbl in ticks:
        off = km * px_per_km
        draw.line([(sx + off, sy - 4), (sx + off, sy + bh + 4)], fill=(226, 232, 240, 255), width=2)
        draw.text((sx + off - (5 if "公" not in lbl else 20), sy - 23), lbl, font=f_t, fill=(248, 250, 252, 255))
    draw.text((sx, sy + 16), sub, font=font_sans(14), fill=(203, 213, 225, 255))
    return (px0 - 6, py0 - 6, px0 + pw + 6, py0 + ph + 6)


def compose_plate(map_img, period, plate_num, mode="regional"):
    plate = Image.new("RGBA", (PLATE_W, PLATE_H), (14, 21, 37, 255))
    draw = ImageDraw.Draw(plate)
    plate.alpha_composite(map_img, (PAD_L, PAD_T))

    mx0, my0, mx1, my1 = PAD_L, PAD_T, PAD_L + VIEW_PX, PAD_T + VIEW_PX
    draw.rectangle([mx0 - 3, my0 - 3, mx1 + 3, my1 + 3], outline=(197, 160, 89, 255), width=2)
    draw.rectangle([mx0 - 9, my0 - 9, mx1 + 9, my1 + 9], outline=(100, 116, 139, 180), width=1)

    px0, py0, px1, py1 = mx1 + GAP, my0, mx1 + GAP + PANEL_W, my1
    draw.rounded_rectangle([px0, py0, px1, py1], radius=14,
                           fill=(21, 30, 48, 255), outline=(197, 160, 89, 225), width=2)

    cx, cw = px0 + 24, PANEL_W - 48
    y = py0 + 22

    # Header tag with exact plate number matching filename!
    tag = f"VELNAR 世界143图志  ·  图 {plate_num}/28  ·  第{period['id']}期"
    draw.text((cx, y), tag, font=font_sans(17, bold=True), fill=(197, 160, 89, 255))
    y += 28

    scope_pill = "全境同框舆图（16m网格）" if mode == "regional" else "科瓦河口城区放大图（6.56km）"
    pill_col = (14, 116, 144, 232) if mode == "regional" else (180, 83, 9, 232)
    draw.rounded_rectangle([cx, y, cx + cw, y + 30], radius=6, fill=pill_col)
    draw.text((cx + 12, y + 5), f"{scope_pill} · {period['tech_phase']}", font=font_sans(15, bold=True), fill=(248, 250, 252, 255))
    y += 38

    full_title = f"{period['id']} · {period['title']}"
    t_sz = 26 if len(full_title) <= 16 else (23 if len(full_title) <= 20 else 20)
    f_title = font_serif(t_sz, bold=True)
    for ln in wrap_cn(draw, full_title, f_title, cw):
        draw.text((cx, y), ln, font=f_title, fill=(248, 250, 252, 255))
        y += t_sz + 7
    y += 4

    # Years Banner (strictly XXX年前!)
    draw.rounded_rectangle([cx, y, cx + cw, y + 44], radius=8,
                           fill=(185, 28, 28, 232), outline=(250, 204, 21, 228), width=2)
    f_yr = font_sans(24, bold=True)
    yb = draw.textbbox((0, 0), period["years"], font=f_yr)
    draw.text((cx + (cw - (yb[2] - yb[0])) / 2, y + 7), period["years"], font=f_yr, fill=(254, 249, 195, 255))
    y += 54

    # Summary bullets
    f_sec = font_sans(17, bold=True)
    f_body = font_sans(15)
    sec_lbl = "■ 全境格局与无油科技动因" if mode == "regional" else "■ 河口城区街巷、设施与道路留拆"
    draw.text((cx, y), sec_lbl, font=f_sec, fill=(250, 204, 21, 255))
    y += 26
    bullets = period["regional_summary"] if mode == "regional" else period["local_summary"]
    for b in bullets:
        lns = wrap_cn(draw, "• " + b, f_body, cw)
        for i_l, ln in enumerate(lns):
            draw.text((cx + (0 if i_l == 0 else 14), y), ln, font=f_body, fill=(226, 232, 240, 245))
            y += 21
        y += 5

    y += 4
    draw.line([(cx, y), (cx + cw, y)], fill=(71, 85, 105, 200), width=2)
    y += 12
    draw.text((cx, y), "■ 图 例", font=f_sec, fill=(250, 204, 21, 255))
    y += 26

    f_lc = font_sans(15, bold=True)
    f_li = font_sans(14)

    if mode == "regional":
        draw.text((cx, y), "聚落与城市等级", font=f_lc, fill=(148, 163, 184, 255))
        y += 22
        for idx_s, (tier, lbl) in enumerate([("capital", "都城/核心枢纽"), ("city", "区域城市/大港"),
                                             ("town", "市镇/矿站/关口"), ("village", "早期聚落/营地")]):
            col, row = idx_s % 2, idx_s // 2
            sx, sy = cx + col * 235, y + row * 31
            draw_settlement(draw, sx + 15, sy + 9, tier)
            draw.text((sx + 38, sy + 1), lbl, font=f_li, fill=(241, 245, 249, 255))
        y += 66

        draw.text((cx, y), "陆路工程与海运航线（西连大陆无西海）", font=f_lc, fill=(148, 163, 184, 255))
        y += 22
        r_items = [
            ("sled",    "雪橇道/季节商路"),
            ("road",    "硬化干道/矿道"),
            ("rail",    "电气化干线铁路"),
            ("express", "现代快速干线"),
            ("bridge",  "跨海机场隧桥(14期)"),
            ("inland",  "内海航线/电动渡轮"),
            ("ocean",   "外洋与主干海运线"),
        ]
        for rt, lbl in r_items:
            ly = y + 8
            seg = [(cx + 2, ly), (cx + 66, ly)]
            if rt == "sled":
                draw_dashed(draw, seg, (204, 120, 62, 255), 3, 10, 8, (255, 248, 231, 180), 2)
            elif rt == "road":
                draw_solid(draw, seg, (225, 55, 65, 255), 4, (255, 248, 231, 190), 2)
            elif rt == "rail":
                draw_rail(draw, seg, 5)
            elif rt == "express":
                draw_express(draw, seg, 5)
            elif rt == "bridge":
                draw_bridge_line(draw, seg, 7)
            elif rt == "inland":
                draw_dashed(draw, seg, (92, 225, 230, 255), 3, 10, 7)
            elif rt == "ocean":
                draw_dashed(draw, seg, (155, 246, 255, 255), 4, 14, 9, (12, 74, 110, 210), 3)
            draw.text((cx + 78, y), lbl, font=f_li, fill=(241, 245, 249, 255))
            y += 24
        y += 6

        draw.text((cx, y), "土地利用与能源/生态分区", font=f_lc, fill=(148, 163, 184, 255))
        y += 22
        for k in ["farm", "solar", "eco"]:
            st = REG_ZONE_STYLES[k]
            draw.rounded_rectangle([cx + 4, y + 2, cx + 38, y + 17], radius=4, fill=st["fill"], outline=st["edge"], width=2)
            draw.text((cx + 48, y), st["name"], font=f_li, fill=(241, 245, 249, 255))
            y += 24
        draw.rounded_rectangle([cx + 4, y + 2, cx + 38, y + 17], radius=4, fill=(239, 68, 68, 120), outline=(220, 38, 38, 255), width=2)
        draw.text((cx + 48, y), "城市建成扩张范围", font=f_li, fill=(241, 245, 249, 255))
        y += 28

        draw.text((cx, y), "产业、无油能源与航天节点", font=f_lc, fill=(148, 163, 184, 255))
        y += 22
        ind_show = ["fish", "timber", "mining", "hydro", "propane", "solar", "nuclear", "battery", "space", "airport", "transit", "eco"]
        for i_k, k in enumerate(ind_show):
            col, row = i_k % 2, i_k // 2
            ix, iy = cx + col * 236, y + row * 28
            draw_ind_hex(draw, ix + 11, iy + 9, k, r=9)
            draw.text((ix + 28, iy + 1), IND_STYLES[k]["name"], font=font_sans(13), fill=(241, 245, 249, 255))

    else:
        draw.text((cx, y), "城区功能区块与更新分区", font=f_lc, fill=(148, 163, 184, 255))
        y += 22
        loc_show = ["clan", "oldtown", "heritage", "grid", "arcade", "newtown", "resort", "farm", "ind", "propane", "port", "nuclear", "park", "yard"]
        for i_k, k in enumerate(loc_show):
            col, row = i_k % 2, i_k // 2
            ix, iy = cx + col * 236, y + row * 26
            st = LOCAL_ZONE_STYLES[k]
            draw.rounded_rectangle([ix + 2, iy + 2, ix + 26, iy + 17], radius=4, fill=st["fill"], outline=st["edge"], width=2)
            draw.text((ix + 33, iy + 1), st["name"], font=font_sans(13), fill=(241, 245, 249, 255))
        y += 7 * 26 + 10

        draw.text((cx, y), "道路（沿用/新建/拆除）与桥坝设施", font=f_lc, fill=(148, 163, 184, 255))
        y += 22
        l_routes = [
            ("dirt",       "早期土径/伐木道"),
            ("road",       "沿用百年干道/新区主街"),
            ("tram",       "沿用中轴电车大道"),
            ("rail",       "沿用东峡电气铁路"),
            ("heat",       "集中供热融雪主干管"),
            ("express",    "河口大桥/高速立交/快道"),
            ("ring",       "奥克托克环岛观景公路(R12)"),
            ("dam",        "R7河口水坝(5-12期建/13期拆)"),
            ("demolished", "已拆除旧路(穿心横街/高架)"),
            ("airport",    "艾诺瓦机场跨海隧桥(14期)"),
        ]
        for rt, lbl in l_routes:
            ly = y + 8
            seg = [(cx + 2, ly), (cx + 66, ly)]
            if rt == "dirt":
                draw_dashed(draw, seg, (217, 150, 90, 255), 3, 9, 7)
            elif rt == "road":
                draw_solid(draw, seg, (240, 244, 248, 255), 4, (30, 41, 59, 225), 2)
            elif rt == "tram":
                draw_solid(draw, seg, (56, 189, 248, 255), 5, (15, 23, 42, 230), 3)
            elif rt == "rail":
                draw_rail(draw, seg, 5)
            elif rt == "heat":
                draw_dashed(draw, seg, (251, 146, 60, 255), 4, 12, 6, (154, 52, 18, 230), 2)
            elif rt == "express":
                draw_express(draw, seg, 5)
            elif rt == "ring":
                draw_solid(draw, seg, (244, 114, 182, 255), 5, (80, 7, 36, 225), 3)
            elif rt == "dam":
                draw.line(seg, fill=(148, 163, 184, 255), width=8)
                draw_dashed(draw, seg, (248, 113, 113, 255), 4, 8, 6)
            elif rt == "demolished":
                draw_dashed(draw, seg, (244, 63, 94, 255), 4, 10, 8)
                draw.line([(cx + 28, ly - 5), (cx + 38, ly + 5)], fill=(254, 205, 211, 255), width=2)
                draw.line([(cx + 28, ly + 5), (cx + 38, ly - 5)], fill=(254, 205, 211, 255), width=2)
            elif rt == "airport":
                draw_bridge_line(draw, seg, 7)
            draw.text((cx + 76, y), lbl, font=font_sans(13), fill=(241, 245, 249, 255))
            y += 23

    # Footer
    draw.line([(cx, py1 - 96), (cx + cw, py1 - 96)], fill=(71, 85, 105, 180), width=1)
    f_ft = font_sans(12)
    foot = [
        "基准：高纬低雪线 · 西接大陆无西海 · 无石油(丙烷/甲烷/核/光/电)",
        "机场岛：第01–13期用base(无岛-24m暗滩)，第14期用modern(填海成岛)",
        "新规划约束：R7拆坝改桥 · R8删公园挖中央湖设摩天轮 · R12岛立交环路",
        "统一底图：world143/base/{base, modern, water, river.csv} 3073²(16m)",
    ]
    fy = py1 - 86
    for ln in foot:
        draw.text((cx, fy), ln, font=f_ft, fill=(148, 163, 184, 238))
        fy += 19

    return plate.convert("RGB")


# ---------------------------------------------------------------------------
# Full-Region Map Renderer (Odd Plates 01, 03, ..., 27)
# ---------------------------------------------------------------------------

def render_regional(relief_small, router, organic_noise, land_v, plan, period):
    canvas = relief_small.copy()
    sc = VIEW_PX / MAP_N
    places = plan["places"]
    reg = period["regional"]

    canvas.alpha_composite(build_regional_zones(router, reg.get("land_zones", []), organic_noise, land_v))
    canvas.alpha_composite(build_regional_urban(router, reg.get("urban_zones", []), land_v))

    vec = Image.new("RGBA", (VIEW_PX, VIEW_PX), (0, 0, 0, 0))
    vd = ImageDraw.Draw(vec)

    # Period 14 ONLY: dual snow-melted runways on Aernova Island!
    if period["use_modern"]:
        for rx_world in [1586, 1612]:
            vd.line([(rx_world * sc, 1830 * sc), (rx_world * sc, 2016 * sc)],
                    fill=(30, 41, 59, 238), width=6)
            draw_dashed(vd, [(rx_world * sc, 1834 * sc), (rx_world * sc, 2012 * sc)],
                        (254, 240, 138, 255), width=2, dash=8, gap=6)

    for wr in reg.get("water_routes", []):
        p1 = (places[wr["from"]]["x"], places[wr["from"]]["y"])
        p2 = (places[wr["to"]]["x"], places[wr["to"]]["y"])
        pts_w = router.route_water(p1, p2, wr.get("waypoints"))
        pts = [(x * sc, y * sc) for x, y in pts_w]
        if wr["type"] == "ocean":
            draw_dashed(vd, pts, (155, 246, 255, 235), width=4, dash=16, gap=10, halo=(12, 74, 110, 175), halo_extra=3)
            draw_chevrons(vd, pts, (207, 250, 254, 220), spacing=165, size=6)
        else:
            draw_dashed(vd, pts, (92, 225, 230, 225), width=3, dash=12, gap=8, halo=(15, 23, 42, 135), halo_extra=2)
            draw_chevrons(vd, pts, (165, 243, 252, 210), spacing=135, size=5)

    order = {"sled": 0, "road": 1, "rail": 2, "express": 3}
    for lr in sorted(reg.get("land_routes", []), key=lambda r: order.get(r["type"], 0)):
        p1 = (places[lr["from"]]["x"], places[lr["from"]]["y"])
        p2 = (places[lr["to"]]["x"], places[lr["to"]]["y"])
        pts_w = router.route_land(p1, p2)
        pts = [(x * sc, y * sc) for x, y in pts_w]
        rt = lr["type"]
        if rt == "sled":
            draw_dashed(vd, pts, (204, 120, 62, 245), width=3, dash=11, gap=8, halo=(255, 248, 231, 180), halo_extra=3)
        elif rt == "road":
            draw_solid(vd, pts, (225, 55, 65, 248), width=4, halo=(255, 248, 231, 195), halo_extra=3)
        elif rt == "rail":
            draw_rail(vd, pts, width=5)
        elif rt == "express":
            draw_express(vd, pts, width=5)
        if lr["to"] in ("WestN", "WestS"):
            ex, ey = p2[0] * sc, p2[1] * sc
            vd.polygon([(ex - 10, ey), (ex + 8, ey - 8), (ex + 8, ey + 8)],
                       fill=(250, 204, 21, 255), outline=(15, 23, 42, 255))

    for br in reg.get("bridges", []):
        if "start_xy" in br:
            p1 = (br["start_xy"][0] * sc, br["start_xy"][1] * sc)
        else:
            p1 = (places[br["from"]]["x"] * sc, places[br["from"]]["y"] * sc)
        p2 = (places[br["to"]]["x"] * sc, places[br["to"]]["y"] * sc)
        pts = [p1] + [(w[0] * sc, w[1] * sc) for w in br.get("waypoints", [])] + [p2]
        if len(pts) == 3:
            t = np.linspace(0, 1, 24)
            pts = list(zip(((1 - t) ** 2 * pts[0][0] + 2 * (1 - t) * t * pts[1][0] + t ** 2 * pts[2][0]).tolist(),
                           ((1 - t) ** 2 * pts[0][1] + 2 * (1 - t) * t * pts[1][1] + t ** 2 * pts[2][1]).tolist()))
        draw_bridge_line(vd, pts, width=8)

    canvas.alpha_composite(vec)

    # Markers & Labels
    sym = Image.new("RGBA", (VIEW_PX, VIEW_PX), (0, 0, 0, 0))
    sd = ImageDraw.Draw(sym)
    placer = LabelPlacer(VIEW_PX, VIEW_PX, margin=16)

    scale_box = draw_scale_card(canvas, mode="regional")
    placer.reserve(*scale_box, pad=8)

    prio = {"capital": 0, "city": 1, "town": 2, "village": 3}
    s_anchors = []
    for st in sorted(reg.get("settlements", []), key=lambda s: prio.get(s["tier"], 3)):
        x, y = places[st["id"]]["x"] * sc, places[st["id"]]["y"] * sc
        r = draw_settlement(sd, x, y, st["tier"])
        placer.reserve(x - r, y - r, x + r, y + r, pad=4)
        s_anchors.append((st, x, y, r))

    i_anchors = []
    for ind in reg.get("industries", []):
        x, y = ind["x"] * sc, ind["y"] * sc
        r = draw_ind_hex(sd, x, y, ind["cat"], r=10)
        placer.reserve(x - r, y - r, x + r, y + r, pad=4)
        i_anchors.append((ind, x, y, r))

    for st, x, y, r in s_anchors:
        tier = st["tier"]
        if tier == "capital":
            f, fill, halo, sw = font_sans(24, True), (254, 240, 138, 255), (127, 29, 29, 255), 4
        elif tier == "city":
            f, fill, halo, sw = font_sans(20, True), (255, 255, 255, 255), (20, 30, 48, 255), 4
        elif tier == "town":
            f, fill, halo, sw = font_sans(17, True), (254, 249, 195, 255), (15, 23, 42, 245), 3
        else:
            f, fill, halo, sw = font_sans(15, False), (248, 250, 252, 255), (15, 23, 42, 235), 3
        bb = sd.textbbox((0, 0), st["name"], font=f, stroke_width=sw)
        tw, th = bb[2] - bb[0], bb[3] - bb[1]
        pdirs = [(-1, 0), (-1, -0.7), (-1, 0.7), (0, -1), (0, 1)] if x > VIEW_PX * 0.85 else None
        tx, ty, ldr = placer.place_around(x, y, tw, th, anchor_r=r, pad=5, prefer_dirs=pdirs)
        if ldr:
            lx, ly = float(np.clip(x, tx, tx + tw)), float(np.clip(y, ty, ty + th))
            sd.line([(x, y), (lx, ly)], fill=(255, 255, 255, 190), width=2)
        draw_text_halo(sd, (tx - bb[0], ty - bb[1]), st["name"], f, fill, halo, sw=sw)

    for br in reg.get("bridges", []):
        p1, p2 = places[br["from"]], places[br["to"]]
        mx = ((p1["x"] + p2["x"]) * 0.5 if not br.get("waypoints") else br["waypoints"][0][0]) * sc
        my = ((p1["y"] + p2["y"]) * 0.5 if not br.get("waypoints") else br["waypoints"][0][1]) * sc
        f = font_sans(15, True)
        bb = sd.textbbox((0, 0), br["label"], font=f)
        pw, ph = (bb[2] - bb[0]) + 12, (bb[3] - bb[1]) + 8
        tx, ty, ldr = placer.place_around(mx, my, pw, ph, anchor_r=10, pad=5)
        if ldr:
            sd.line([(mx, my), (tx + pw / 2, ty + ph / 2)], fill=(250, 204, 21, 220), width=2)
        sd.rounded_rectangle([tx, ty, tx + pw, ty + ph], radius=6, fill=(15, 23, 42, 228), outline=(250, 204, 21, 255), width=2)
        sd.text((tx + 6 - bb[0], ty + 4 - bb[1]), br["label"], font=f, fill=(254, 240, 138, 255))

    for ind, x, y, r in i_anchors:
        st = IND_STYLES[ind["cat"]]
        f = font_sans(14, True)
        bb = sd.textbbox((0, 0), ind["tag"], font=f)
        pw, ph = (bb[2] - bb[0]) + 12, (bb[3] - bb[1]) + 6
        tx, ty, ldr = placer.place_around(x, y, pw, ph, anchor_r=r, pad=5)
        if ldr:
            sd.line([(x, y), (float(np.clip(x, tx, tx + pw)), float(np.clip(y, ty, ty + ph)))], fill=st["bd"], width=2)
        sd.rounded_rectangle([tx, ty, tx + pw, ty + ph], radius=5, fill=st["bg"], outline=st["bd"], width=1)
        sd.text((tx + 6 - bb[0], ty + 3 - bb[1]), ind["tag"], font=f, fill=(255, 255, 255, 255))

    active_west = {lr["to"] for lr in reg.get("land_routes", []) if lr["to"] in ("WestN", "WestS")}
    for wk in active_west:
        wx, wy = places[wk]["x"] * sc + 16, places[wk]["y"] * sc - 26
        f = font_sans(15, True)
        lbl = places[wk]["name"]
        bb = sd.textbbox((0, 0), lbl, font=f)
        pw, ph = (bb[2] - bb[0]) + 12, (bb[3] - bb[1]) + 6
        if not placer._overlaps((wx, wy, wx + pw, wy + ph)):
            placer.reserve(wx, wy, wx + pw, wy + ph, pad=4)
            sd.rounded_rectangle([wx, wy, wx + pw, wy + ph], radius=5, fill=(30, 41, 59, 228), outline=(250, 204, 21, 235), width=1)
            sd.text((wx + 6 - bb[0], wy + 3 - bb[1]), lbl, font=f, fill=(254, 240, 138, 255))

    for gl in plan["geo_labels"]:
        f = font_serif(max(14, int(gl["size"] * sc * 1.05)), bold=True)
        k = gl["kind"]
        if k in ("water", "ocean", "river"):
            fill, halo, sw = (186, 230, 253, 228), (12, 45, 72, 215), 3
        elif k == "mountain":
            fill, halo, sw = (254, 243, 199, 232), (50, 35, 22, 215), 3
        else:
            fill, halo, sw = (241, 245, 249, 220), (28, 38, 32, 205), 2
        bb = sd.textbbox((0, 0), gl["text"], font=f, stroke_width=sw)
        pos = placer.place_centered_if_free(gl["x"] * sc, gl["y"] * sc, bb[2] - bb[0], bb[3] - bb[1], pad=5)
        if pos is not None:
            draw_text_halo(sd, (pos[0] - bb[0], pos[1] - bb[1]), gl["text"], f, fill, halo, sw=sw)

    canvas.alpha_composite(sym)
    return compose_plate(canvas, period, period["regional_plate"], mode="regional")


# ---------------------------------------------------------------------------
# Local Kovik Estuary Map Renderer (Even Plates 02, 04, ..., 28)
# ---------------------------------------------------------------------------

def build_local_base(relief_full, base_elev, water_elev, river_pts, bbox):
    x0, y0, x1, y1 = bbox
    span = x1 - x0
    sc = VIEW_PX / span

    crop = relief_full.crop((x0, y0, x1, y1)).resize((VIEW_PX, VIEW_PX), Image.Resampling.LANCZOS)
    sub_e = base_elev[y0:y1, x0:x1]
    sub_w = water_elev[y0:y1, x0:x1]
    is_land_crop = ~(sub_e < sub_w)

    land_local = np.array(Image.fromarray((is_land_crop.astype(np.uint8) * 255)).resize(
        (VIEW_PX, VIEW_PX), Image.Resampling.BILINEAR)) > 128

    # Subtle elevation contour lines (25m, 60m, 140m, 280m) so softened R1 NE slope & cliffs pop
    e_up = np.array(Image.fromarray(sub_e).resize((VIEW_PX, VIEW_PX), Image.Resampling.BILINEAR))
    contour_arr = np.zeros((VIEW_PX, VIEW_PX, 4), dtype=np.uint8)
    for lv in [26.0, 65.0, 140.0, 260.0]:
        above = e_up >= lv
        line = above & (~mask_erode(above, iters=1)) & land_local
        contour_arr[line] = (238, 244, 236, 68)
    crop.alpha_composite(Image.fromarray(contour_arr))

    # Crisp true curved Kova River (river.csv)
    rd = ImageDraw.Draw(crop)
    r_loc = [((p[0] - x0) * sc, (p[1] - y0) * sc) for p in river_pts]
    rd.line(r_loc, fill=(24, 72, 102, 238), width=20, joint="curve")
    rd.line(r_loc, fill=(56, 152, 196, 245), width=14, joint="curve")
    rd.line(r_loc, fill=(135, 212, 242, 235), width=5, joint="curve")

    rmask_img = Image.new("L", (VIEW_PX, VIEW_PX), 0)
    ImageDraw.Draw(rmask_img).line(r_loc, fill=255, width=30, joint="curve")
    river_buf = np.array(rmask_img) > 128

    return crop, land_local, e_up, river_buf


def paint_central_lake(canvas, loc, to_l):
    """Excavate & paint the gentle-sloped R08 Central Lake (Periods 13-14) with realistic shoreline & channel."""
    poly_px = [to_l(p[0], p[1]) for p in loc["central_lake_poly"]]
    ch_px = [to_l(p[0], p[1]) for p in loc["central_lake_channel"]]

    # Smooth polygon via low-res rasterization + blur + threshold for gentle organic shoreline
    lm = Image.new("L", (VIEW_PX // 4, VIEW_PX // 4), 0)
    ImageDraw.Draw(lm).polygon([(x / 4, y / 4) for x, y in poly_px], fill=255)
    lm = lm.filter(ImageFilter.GaussianBlur(radius=6.0))
    lake_mask = np.array(lm.resize((VIEW_PX, VIEW_PX), Image.Resampling.BILINEAR)) > 120

    # Gentle green landscaped slope ring around lake
    slope_outer = mask_dilate(lake_mask, iters=12) & (~lake_mask)
    shore_ring = mask_dilate(lake_mask, iters=3) & (~lake_mask)

    # Radial bathymetry inside lake
    edt_in = compute_edt_approx(lake_mask[::4, ::4].astype(np.uint8))
    edt_up = np.array(Image.fromarray((np.clip(edt_in * 4.0, 0, 255)).astype(np.uint8)).resize(
        (VIEW_PX, VIEW_PX), Image.Resampling.BILINEAR), dtype=np.float32)

    layer = np.zeros((VIEW_PX, VIEW_PX, 4), dtype=np.uint8)
    layer[slope_outer] = (52, 168, 122, 140)
    layer[shore_ring] = (186, 224, 198, 220)

    # Shallow turquoise to deep sapphire-teal lake water
    d = np.clip(edt_up / 75.0, 0.0, 1.0)
    layer[lake_mask, 0] = (92 * (1 - d[lake_mask]) + 28 * d[lake_mask]).astype(np.uint8)
    layer[lake_mask, 1] = (196 * (1 - d[lake_mask]) + 118 * d[lake_mask]).astype(np.uint8)
    layer[lake_mask, 2] = (218 * (1 - d[lake_mask]) + 168 * d[lake_mask]).astype(np.uint8)
    layer[lake_mask, 3] = 248

    lake_img = Image.fromarray(layer)
    # Connect narrow scenic canal channel from lake south rim to Kova River
    ld = ImageDraw.Draw(lake_img)
    ld.line(ch_px, fill=(32, 112, 152, 245), width=16, joint="curve")
    ld.line(ch_px, fill=(104, 198, 228, 245), width=8, joint="curve")
    canvas.alpha_composite(lake_img)
    return lake_mask


def render_local(local_base, land_local, e_up, river_buf, plan, period):
    x0, y0, x1, y1 = plan["meta"]["local_bbox"]
    span = x1 - x0
    sc = VIEW_PX / span
    to_l = lambda x, y: ((x - x0) * sc, (y - y0) * sc)

    canvas = local_base.copy()
    loc = period["local"]

    # 1. Urban zones/blocks (clipped cleanly to land & river banks; allow softened R1 slope up to 145m!)
    z_layer = Image.new("RGBA", (VIEW_PX, VIEW_PX), (0, 0, 0, 0))
    zone_labels = []
    for z in loc.get("zones", []):
        st = LOCAL_ZONE_STYLES[z["kind"]]
        poly_px = [to_l(p[0], p[1]) for p in z["poly"]]
        m_img = Image.new("L", (VIEW_PX, VIEW_PX), 0)
        ImageDraw.Draw(m_img).polygon(poly_px, fill=255)
        max_e = 215.0 if z["kind"] in ("newtown", "propane", "resort") else 48.0
        bm = (np.array(m_img) > 128) & land_local & (~river_buf) & (e_up <= max_e)
        if not bm.any():
            bm = (np.array(m_img) > 128) & land_local & (~river_buf)
        if not bm.any():
            continue
        bm_ds = mask_close(mask_open(bm[::4, ::4], iters=2), iters=2)
        bm = (np.array(Image.fromarray((bm_ds.astype(np.uint8) * 255)).resize(
            (VIEW_PX, VIEW_PX), Image.Resampling.BILINEAR)) > 128) & land_local & (~river_buf) & (e_up <= max_e + 15.0)
        if not bm.any():
            continue
        edge = bm & (~mask_erode(bm, iters=3))
        arr = np.zeros((VIEW_PX, VIEW_PX, 4), dtype=np.uint8)
        arr[bm] = st["fill"]
        # Subtle neat grid hatching inside 'newtown' to visually emphasize 整齐舒适新区
        if z["kind"] == "newtown":
            gy_idx, gx_idx = np.indices((VIEW_PX, VIEW_PX))
            grid_lines = ((gx_idx % 26 < 2) | (gy_idx % 26 < 2)) & bm
            arr[grid_lines] = (204, 251, 241, 145)
        arr[edge] = st["edge"]
        z_layer.alpha_composite(Image.fromarray(arr))
        ys, xs = np.where(bm)
        if z.get("label"):
            zone_labels.append((z["label"], float(xs.mean()), float(ys.mean()), st["edge"]))
    canvas.alpha_composite(z_layer)

    # 1b. If Periods 13-14: Excavate R08 Central Lake right on top of the park slope!
    if loc.get("has_central_lake"):
        paint_central_lake(canvas, loc, to_l)
        # Also paint golden sandy public beach crescent in Oktok's horseshoe bay (R12)!
        b_layer = Image.new("RGBA", (VIEW_PX, VIEW_PX), (0, 0, 0, 0))
        bd = ImageDraw.Draw(b_layer)
        beach_pts = [to_l(1522, 1446), to_l(1532, 1438), to_l(1546, 1437), to_l(1555, 1444)]
        bd.line(beach_pts, fill=(253, 224, 71, 235), width=16, joint="curve")
        canvas.alpha_composite(b_layer)

    # 2. Vector infrastructure (Ferries, Streets, Trams, Heat, Rail, Express, Ring, Demolished, Bridges/Dam)
    vec = Image.new("RGBA", (VIEW_PX, VIEW_PX), (0, 0, 0, 0))
    vd = ImageDraw.Draw(vec)

    for fr in loc.get("ferries", []):
        pts = [to_l(p[0], p[1]) for p in fr["pts"]]
        draw_dashed(vd, pts, (125, 211, 252, 235), width=5, dash=18, gap=12, halo=(12, 74, 110, 175), halo_extra=3)
        draw_chevrons(vd, pts, (224, 242, 254, 235), spacing=150, size=8)

    p_order = {"demolished": 0, "dirt": 1, "stone": 2, "road": 3, "heat": 4, "ring": 5, "tram": 6, "rail": 7, "express": 8, "airport": 9}
    for pa in sorted(loc.get("paths", []), key=lambda p: p_order.get(p["type"], 0)):
        pts = [to_l(p[0], p[1]) for p in pa["pts"]]
        pt = pa["type"]
        if pt == "demolished":
            draw_demolished_road(vd, pts, width=6)
        elif pt == "dirt":
            draw_dashed(vd, pts, (217, 150, 90, 240), width=5, dash=14, gap=10, halo=(45, 28, 12, 160), halo_extra=3)
        elif pt == "stone":
            draw_solid(vd, pts, (235, 240, 245, 245), width=7, halo=(30, 41, 59, 215), halo_extra=4)
        elif pt == "road":
            draw_solid(vd, pts, (248, 250, 252, 250), width=7, halo=(30, 41, 59, 225), halo_extra=4)
        elif pt == "ring":
            draw_solid(vd, pts, (244, 114, 182, 255), width=8, halo=(80, 7, 36, 230), halo_extra=5)
            draw_dashed(vd, pts, (255, 241, 242, 245), width=2, dash=10, gap=10)
        elif pt == "tram":
            draw_solid(vd, pts, (56, 189, 248, 255), width=9, halo=(15, 23, 42, 235), halo_extra=5)
            draw_dashed(vd, pts, (240, 249, 255, 245), width=3, dash=14, gap=12)
        elif pt == "heat":
            draw_dashed(vd, pts, (251, 146, 60, 255), width=6, dash=18, gap=9, halo=(124, 45, 18, 230), halo_extra=4)
        elif pt == "rail":
            draw_rail(vd, pts, width=8)
        elif pt == "express":
            draw_express(vd, pts, width=9)
        elif pt == "airport":
            draw_bridge_line(vd, pts, width=11)

    bridge_anchors = []
    for br in loc.get("bridges", []):
        pts = [to_l(p[0], p[1]) for p in br["pts"]]
        st = br["style"]
        if st == "dam":
            draw_dam_bar(vd, pts)
        elif st == "wood":
            draw_solid(vd, pts, (217, 145, 72, 255), width=12, halo=(68, 35, 12, 245), halo_extra=5)
        elif st == "stone":
            draw_solid(vd, pts, (226, 232, 240, 255), width=13, halo=(30, 41, 59, 250), halo_extra=6)
        elif st == "tram":
            draw_solid(vd, pts, (56, 189, 248, 255), width=14, halo=(15, 23, 42, 250), halo_extra=6)
        elif st == "rail":
            draw_rail(vd, pts, width=12)
        elif st == "express":
            draw_express(vd, pts, width=14)
        elif st == "ped":
            draw_solid(vd, pts, (52, 211, 153, 255), width=13, halo=(6, 78, 59, 250), halo_extra=6)
        mx = (pts[0][0] + pts[-1][0]) * 0.5
        my = (pts[0][1] + pts[-1][1]) * 0.5
        bridge_anchors.append((br["label"], mx, my, st == "dam"))

    canvas.alpha_composite(vec)

    # 3. Symbols, Ferris Wheel & Collision-Free Labels
    sym = Image.new("RGBA", (VIEW_PX, VIEW_PX), (0, 0, 0, 0))
    sd = ImageDraw.Draw(sym)
    placer = LabelPlacer(VIEW_PX, VIEW_PX, margin=18)

    scale_box = draw_scale_card(canvas, mode="local", local_span_px=span)
    placer.reserve(*scale_box, pad=8)

    # Landmark Ferris Wheel on lakeside land (Periods 13-14!)
    fw_anchor = None
    if loc.get("ferris_wheel"):
        fw = loc["ferris_wheel"]
        fx, fy = to_l(fw["x"], fw["y"])
        draw_ferris_wheel(sd, fx, fy, r=24)
        placer.reserve(fx - 26, fy - 26, fx + 26, fy + 30, pad=6)
        fw_anchor = (fw["label"], fx, fy)

    m_anchors = []
    for mk in loc.get("markers", []):
        mx, my = to_l(mk["x"], mk["y"])
        col = LOCAL_MARKER_COLORS.get(mk["kind"], (250, 204, 21, 245))
        r = 12
        sd.ellipse([mx - r - 2, my - r - 2, mx + r + 2, my + r + 2], fill=(15, 23, 42, 230))
        sd.ellipse([mx - r, my - r, mx + r, my + r], fill=col, outline=(255, 255, 255, 255), width=3)
        placer.reserve(mx - r, my - r, mx + r, my + r, pad=5)
        m_anchors.append((mk["label"], mx, my, r, col))

    for lbl, mx, my, _ in bridge_anchors:
        placer.reserve(mx - 12, my - 12, mx + 12, my + 12, pad=4)

    # Priority 0: Ferris Wheel label (gold highlight pill)
    if fw_anchor is not None:
        lbl, fx, fy = fw_anchor
        f = font_sans(18, True)
        bb = sd.textbbox((0, 0), lbl, font=f)
        pw, ph = (bb[2] - bb[0]) + 16, (bb[3] - bb[1]) + 8
        tx, ty, ldr = placer.place_around(fx, fy, pw, ph, anchor_r=28, pad=6, prefer_dirs=[(-1, 0.4), (-1, -0.5), (0, 1), (-1, 0)])
        lx, ly = float(np.clip(fx, tx, tx + pw)), float(np.clip(fy, ty, ty + ph))
        sd.line([(fx, fy), (lx, ly)], fill=(250, 204, 21, 245), width=3)
        sd.rounded_rectangle([tx, ty, tx + pw, ty + ph], radius=7, fill=(120, 53, 15, 242), outline=(254, 240, 138, 255), width=2)
        sd.text((tx + 8 - bb[0], ty + 4 - bb[1]), lbl, font=f, fill=(254, 249, 195, 255))

    # Priority 1: Bridge / Dam labels
    for lbl, mx, my, is_dam in bridge_anchors:
        f = font_sans(17, True)
        bb = sd.textbbox((0, 0), lbl, font=f)
        pw, ph = (bb[2] - bb[0]) + 14, (bb[3] - bb[1]) + 8
        tx, ty, ldr = placer.place_around(mx, my, pw, ph, anchor_r=14, pad=6, prefer_dirs=[(0, -1), (0, 1), (1, -0.7), (-1, 0.7)])
        lx, ly = float(np.clip(mx, tx, tx + pw)), float(np.clip(my, ty, ty + ph))
        edge_c = (248, 113, 113, 255) if is_dam else (250, 204, 21, 255)
        bg_c = (69, 10, 10, 238) if is_dam else (15, 23, 42, 235)
        txt_c = (254, 202, 202, 255) if is_dam else (254, 240, 138, 255)
        sd.line([(mx, my), (lx, ly)], fill=edge_c, width=2)
        sd.rounded_rectangle([tx, ty, tx + pw, ty + ph], radius=6, fill=bg_c, outline=edge_c, width=2)
        sd.text((tx + 7 - bb[0], ty + 4 - bb[1]), lbl, font=f, fill=txt_c)

    # Priority 2: Facility marker labels
    for lbl, mx, my, r, col in m_anchors:
        f = font_sans(17, True)
        bb = sd.textbbox((0, 0), lbl, font=f)
        pw, ph = (bb[2] - bb[0]) + 14, (bb[3] - bb[1]) + 8
        tx, ty, ldr = placer.place_around(mx, my, pw, ph, anchor_r=r, pad=6)
        if ldr:
            sd.line([(mx, my), (float(np.clip(mx, tx, tx + pw)), float(np.clip(my, ty, ty + ph)))], fill=(255, 255, 255, 220), width=2)
        sd.rounded_rectangle([tx, ty, tx + pw, ty + ph], radius=6, fill=(20, 30, 48, 235), outline=col, width=2)
        sd.text((tx + 7 - bb[0], ty + 4 - bb[1]), lbl, font=f, fill=(248, 250, 252, 255))

    # Priority 3: Zone / District labels
    for lbl, zx, zy, edge_col in zone_labels:
        f = font_sans(19, True)
        bb = sd.textbbox((0, 0), lbl, font=f, stroke_width=4)
        tw, th = bb[2] - bb[0], bb[3] - bb[1]
        pos = placer.place_centered_if_free(zx, zy, tw, th, pad=5)
        if pos is None:
            tx, ty, ldr = placer.place_around(zx, zy, tw, th, anchor_r=14, pad=5)
            if ldr:
                sd.line([(zx, zy), (tx + tw / 2, ty + th / 2)], fill=edge_col, width=2)
            pos = (tx, ty)
        draw_text_halo(sd, (pos[0] - bb[0], pos[1] - bb[1]), lbl, f, (255, 255, 255, 255), (15, 23, 42, 245), sw=4)

    # Local micro-geography annotations
    local_geo = [
        ("Kova 科瓦河（S弯）",   1718, 1384, "river", 19),
        ("Velnar 韦尔纳内海",    1515, 1235, "water", 23),
        ("Oktok 奥克托克屿(R12)",1536, 1478, "land",  17),
        ("R1 东坡柔化带",        1818, 1235, "land",  18),
        ("南深水航槽",           1535, 1555, "water", 19),
    ]
    for txt, gx, gy, kind, sz in local_geo:
        f = font_serif(sz, bold=True)
        fill = (186, 230, 253, 235) if kind in ("water", "river") else (226, 232, 240, 215)
        halo = (12, 45, 72, 225) if kind in ("water", "river") else (25, 35, 28, 215)
        bb = sd.textbbox((0, 0), txt, font=f, stroke_width=3)
        lx, ly = to_l(gx, gy)
        pos = placer.place_centered_if_free(lx, ly, bb[2] - bb[0], bb[3] - bb[1], pad=5)
        if pos is not None:
            draw_text_halo(sd, (pos[0] - bb[0], pos[1] - bb[1]), txt, f, fill, halo, sw=3)

    canvas.alpha_composite(sym)
    return compose_plate(canvas, period, period["local_plate"], mode="local")


# ---------------------------------------------------------------------------
# Main Entry
# ---------------------------------------------------------------------------

def main():
    PLATES_DIR.mkdir(parents=True, exist_ok=True)
    with open(PLAN_PATH, "r", encoding="utf-8") as f:
        plan = json.load(f)

    print("Loading world143/base/{base, modern, water, river.csv}...")
    base = np.fromfile(BASE_PATH, dtype="<f4").reshape((MAP_N, MAP_N))
    modern = np.fromfile(MODERN_PATH, dtype="<f4").reshape((MAP_N, MAP_N))
    water = np.fromfile(WATER_PATH, dtype="<f4").reshape((MAP_N, MAP_N))
    river_pts = []
    with open(RIVER_CSV, "r", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            river_pts.append((1536.0 + float(row["x"]) / 16.0, 1536.0 + float(row["z"]) / 16.0))
    river_pts = np.array(river_pts)

    print("Rendering subarctic base relief (P01-P13, no airport) & modern relief (P14 airport)...")
    relief_base_full = render_subarctic_relief(base, water, river_pts, plan["studio_hydro"])
    relief_base_small = relief_base_full.resize((VIEW_PX, VIEW_PX), Image.Resampling.LANCZOS)

    relief_mod_full = render_subarctic_relief(modern, water, river_pts, plan["studio_hydro"])
    relief_mod_small = relief_mod_full.resize((VIEW_PX, VIEW_PX), Image.Resampling.LANCZOS)

    print("Building local Kovik estuary high-res base...")
    local_base, land_local, e_up_local, river_buf_local = build_local_base(
        relief_base_full, base, water, river_pts, plan["meta"]["local_bbox"]
    )

    print("Building numba terrain-aware routers...")
    router_base = TerrainRouter(base, water)
    router_modern = TerrainRouter(modern, water)
    organic_noise = make_organic_noise(router_base.h, router_base.w)
    land_v_base = np.array(Image.fromarray((router_base.is_land.astype(np.uint8) * 255)).resize(
        (VIEW_PX, VIEW_PX), Image.Resampling.NEAREST)) > 128
    land_v_mod = np.array(Image.fromarray((router_modern.is_land.astype(np.uint8) * 255)).resize(
        (VIEW_PX, VIEW_PX), Image.Resampling.NEAREST)) > 128

    for p in plan["periods"]:
        use_mod = p["use_modern"]
        rel_sm = relief_mod_small if use_mod else relief_base_small
        rtr = router_modern if use_mod else router_base
        land_v = land_v_mod if use_mod else land_v_base

        reg_out = PLATES_DIR / f"{p['regional_plate']}.png"
        loc_out = PLATES_DIR / f"{p['local_plate']}.png"
        print(f"Period {p['id']} ({p['years']}): rendering {reg_out.name} & {loc_out.name}...")

        reg_plate = render_regional(rel_sm, rtr, organic_noise, land_v, plan, p)
        reg_plate.save(reg_out, format="PNG", optimize=True)

        loc_plate = render_local(local_base, land_local, e_up_local, river_buf_local, plan, p)
        loc_plate.save(loc_out, format="PNG", optimize=True)

    print("All 28 plates rendered successfully!")


if __name__ == "__main__":
    main()
