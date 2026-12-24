#!/usr/bin/env python3
"""
Reproducible Historical Atlas Renderer for Canghuan Island (World 138).
Uses only SkyArcEngine/.local/r138/{nature.png, base, water} and atlas_data.json
to render five 300-year era maps (01.png - 05.png) covering 1500 years of history.
"""

import json
import math
import os
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy import ndimage
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import dijkstra

# Paths
SCRIPT_DIR = Path(__file__).resolve().parent
DATA_PATH = SCRIPT_DIR / "atlas_data.json"
R138_DIR = SCRIPT_DIR / "terrain"
if not R138_DIR.exists():
    R138_DIR = SCRIPT_DIR.parents[2] / ".local/r138"
NATURE_PATH = R138_DIR / "nature.png"
BASE_PATH = R138_DIR / "base"
WATER_PATH = R138_DIR / "water"

# Routing grid downsample factor (3073 -> 769)
DS = 4
MAP_N = 3073

# Font selection (macOS built-in CJK fonts)
SANS_BOLD_CANDIDATES = [
    "/System/Library/Fonts/Hiragino Sans GB.ttc",
    "/System/Library/Fonts/STHeiti Medium.ttc",
]
SERIF_CANDIDATES = [
    "/System/Library/Fonts/Supplemental/Songti.ttc",
    "/System/Library/Fonts/Hiragino Sans GB.ttc",
]


def load_font(candidates, size, index=0):
    for p in candidates:
        if os.path.exists(p):
            try:
                return ImageFont.truetype(p, size=size, index=index)
            except Exception:
                try:
                    return ImageFont.truetype(p, size=size)
                except Exception:
                    pass
    return ImageFont.load_default()


def font_sans(size, bold=False):
    # Hiragino Sans GB.ttc: index 0 is W3, index 2 (or 1) is W6 bold
    if os.path.exists("/System/Library/Fonts/Hiragino Sans GB.ttc"):
        idx = 2 if bold else 0
        try:
            return ImageFont.truetype("/System/Library/Fonts/Hiragino Sans GB.ttc", size=size, index=idx)
        except Exception:
            pass
    if bold and os.path.exists("/System/Library/Fonts/STHeiti Medium.ttc"):
        return ImageFont.truetype("/System/Library/Fonts/STHeiti Medium.ttc", size=size, index=0)
    return load_font(SANS_BOLD_CANDIDATES, size, index=0)


def font_serif(size, bold=False):
    if os.path.exists("/System/Library/Fonts/Supplemental/Songti.ttc"):
        # Songti.ttc: index 0 Regular/Light, index 1 Bold (varies; try 6 or 1)
        for idx in ([1, 0] if bold else [0]):
            try:
                return ImageFont.truetype("/System/Library/Fonts/Supplemental/Songti.ttc", size=size, index=idx)
            except Exception:
                pass
    return font_sans(size, bold=bold)


# ---------------------------------------------------------------------------
# Terrain & Routing Engine
# ---------------------------------------------------------------------------

class TerrainRouter:
    def __init__(self, base, water):
        self.base = base
        self.water = water
        self.is_water = base < water
        self.is_land = ~self.is_water
        gy, gx = np.gradient(base, 16.0)
        self.slope_deg = np.degrees(np.arctan(np.hypot(gx, gy)))

        # Downsample to 769x769 for fast Dijkstra routing
        self.h = (MAP_N + DS - 1) // DS
        self.w = (MAP_N + DS - 1) // DS
        self.base_ds = base[::DS, ::DS]
        self.water_ds = water[::DS, ::DS]
        self.is_water_ds = self.base_ds < self.water_ds
        self.is_land_ds = ~self.is_water_ds
        self.slope_ds = self.slope_deg[::DS, ::DS]

        self.land_graph = self._build_land_graph()
        self.water_graph = self._build_water_graph()
        self._land_cache = {}
        self._water_cache = {}

    def _build_grid_graph(self, cost_grid):
        H, W = cost_grid.shape
        rows = []
        cols = []
        vals = []
        idx = np.arange(H * W, dtype=np.int32).reshape(H, W)
        nbrs = [
            (0, 1, 1.0), (1, 0, 1.0), (0, -1, 1.0), (-1, 0, 1.0),
            (1, 1, 1.4142), (1, -1, 1.4142), (-1, 1, 1.4142), (-1, -1, 1.4142),
        ]
        for dy, dx, dist in nbrs:
            y0_a, y1_a = max(0, -dy), H - max(0, dy)
            x0_a, x1_a = max(0, -dx), W - max(0, dx)
            y0_b, y1_b = y0_a + dy, y1_a + dy
            x0_b, x1_b = x0_a + dx, x1_a + dx
            src = idx[y0_a:y1_a, x0_a:x1_a].ravel()
            dst = idx[y0_b:y1_b, x0_b:x1_b].ravel()
            w = 0.5 * (cost_grid[y0_a:y1_a, x0_a:x1_a].ravel() +
                       cost_grid[y0_b:y1_b, x0_b:x1_b].ravel()) * dist
            rows.append(src)
            cols.append(dst)
            vals.append(w.astype(np.float32))
        rows = np.concatenate(rows)
        cols = np.concatenate(cols)
        vals = np.concatenate(vals)
        return coo_matrix((vals, (rows, cols)), shape=(H * W, H * W)).tocsr()

    def _build_land_graph(self):
        # Penalize steep slopes and very high altitudes; forbid water strongly
        slope = np.clip(self.slope_ds, 0, 60)
        elev = np.clip(self.base_ds, 0, 3500)
        cost = 1.0 + 0.045 * (slope ** 1.85) + 0.0018 * elev
        # Slightly prefer gentle coastal/valley corridors
        cost = np.where(self.is_water_ds, 25000.0, cost)
        return self._build_grid_graph(cost.astype(np.float32))

    def _build_water_graph(self):
        # Distance from land in water cells: encourage ships to stay off shore
        edt = ndimage.distance_transform_edt(self.is_water_ds)
        cost = 1.0 + 4.5 / (edt + 0.7)
        cost = np.where(self.is_land_ds, 25000.0, cost)
        return self._build_grid_graph(cost.astype(np.float32))

    def _snap_to_mask(self, x, y, mask_ds, radius=24):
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
        d2 = (xs + x0 - gx) ** 2 + (ys + y0 - gy) ** 2
        k = int(np.argmin(d2))
        return int(xs[k] + x0), int(ys[k] + y0)

    def _trace(self, graph, cache, start_xy, end_xy, mask_ds):
        sx, sy = self._snap_to_mask(start_xy[0], start_xy[1], mask_ds)
        ex, ey = self._snap_to_mask(end_xy[0], end_xy[1], mask_ds)
        s_node = sy * self.w + sx
        e_node = ey * self.w + ex
        if s_node not in cache:
            _, preds = dijkstra(graph, directed=False, indices=s_node, return_predecessors=True)
            cache[s_node] = preds
        preds = cache[s_node]
        pts = []
        cur = e_node
        guard = 0
        while cur != -9999 and cur != s_node and guard < 6000:
            py, px = divmod(int(cur), self.w)
            pts.append((px * DS + DS * 0.5, py * DS + DS * 0.5))
            cur = preds[cur]
            guard += 1
        pts.append((sx * DS + DS * 0.5, sy * DS + DS * 0.5))
        pts.reverse()
        # Anchor exact endpoints
        pts[0] = (float(start_xy[0]), float(start_xy[1]))
        pts[-1] = (float(end_xy[0]), float(end_xy[1]))
        return self._smooth_path(pts, sigma=2.8)

    @staticmethod
    def _smooth_path(pts, sigma=2.5):
        if len(pts) < 6:
            return pts
        arr = np.array(pts, dtype=np.float64)
        xs = ndimage.gaussian_filter1d(arr[:, 0], sigma=sigma, mode="nearest")
        ys = ndimage.gaussian_filter1d(arr[:, 1], sigma=sigma, mode="nearest")
        xs[0], ys[0] = arr[0, 0], arr[0, 1]
        xs[-1], ys[-1] = arr[-1, 0], arr[-1, 1]
        # Subsample cleanly every ~2 steps
        step = max(1, len(xs) // 160)
        out = [(float(xs[i]), float(ys[i])) for i in range(0, len(xs), step)]
        if out[-1] != (float(xs[-1]), float(ys[-1])):
            out.append((float(xs[-1]), float(ys[-1])))
        return out

    def route_land(self, p1, p2):
        return self._trace(self.land_graph, self._land_cache, p1, p2, self.is_land_ds)

    def route_water(self, p1, p2, waypoints=None):
        seq = [p1] + (list(waypoints) if waypoints else []) + [p2]
        full = []
        for i in range(len(seq) - 1):
            seg = self._trace(self.water_graph, self._water_cache, seq[i], seq[i + 1], self.is_water_ds)
            if full:
                full.extend(seg[1:])
            else:
                full.extend(seg)
        return self._smooth_path(full, sigma=3.5)


# ---------------------------------------------------------------------------
# Drawing Utilities
# ---------------------------------------------------------------------------

def draw_dashed_polyline(draw, pts, color, width=5, dash=20, gap=14, halo_color=None, halo_extra=4):
    if len(pts) < 2:
        return
    # Resample polyline at 1px arc-length intervals for crisp dashes
    arr = np.array(pts, dtype=np.float64)
    diffs = np.diff(arr, axis=0)
    seglens = np.hypot(diffs[:, 0], diffs[:, 1])
    cum = np.concatenate([[0.0], np.cumsum(seglens)])
    total = cum[-1]
    if total < 2:
        return
    period = dash + gap
    t = 0.0
    while t < total:
        t_end = min(total, t + dash)
        # Collect sample points between t and t_end
        ts = np.linspace(t, t_end, max(2, int((t_end - t) / 4) + 1))
        xs = np.interp(ts, cum, arr[:, 0])
        ys = np.interp(ts, cum, arr[:, 1])
        seg_pts = list(zip(xs.tolist(), ys.tolist()))
        if halo_color is not None:
            draw.line(seg_pts, fill=halo_color, width=width + halo_extra, joint="curve")
        draw.line(seg_pts, fill=color, width=width, joint="curve")
        t += period


def draw_solid_polyline(draw, pts, color, width=6, halo_color=None, halo_extra=4):
    if len(pts) < 2:
        return
    if halo_color is not None:
        draw.line(pts, fill=halo_color, width=width + halo_extra, joint="curve")
    draw.line(pts, fill=color, width=width, joint="curve")


def draw_railway(draw, pts, width=7):
    if len(pts) < 2:
        return
    draw.line(pts, fill=(248, 250, 252, 235), width=width + 5, joint="curve")
    draw.line(pts, fill=(30, 41, 59, 255), width=width + 1, joint="curve")
    draw_dashed_polyline(draw, pts, color=(248, 250, 252, 255), width=width - 3, dash=14, gap=14)


def draw_expressway(draw, pts, width=8):
    if len(pts) < 2:
        return
    draw.line(pts, fill=(68, 20, 10, 230), width=width + 5, joint="curve")
    draw.line(pts, fill=(255, 112, 52, 255), width=width, joint="curve")
    draw.line(pts, fill=(255, 236, 179, 220), width=2, joint="curve")


def draw_bridge(draw, pts):
    if len(pts) < 2:
        return
    # Bold golden-white bridge deck with dark casing
    draw.line(pts, fill=(15, 23, 42, 255), width=17, joint="curve")
    draw.line(pts, fill=(250, 204, 21, 255), width=11, joint="curve")
    draw.line(pts, fill=(255, 255, 255, 240), width=4, joint="curve")


def draw_canal(draw, pts):
    if len(pts) < 2:
        return
    draw.line(pts, fill=(12, 74, 110, 255), width=18, joint="curve")
    draw.line(pts, fill=(0, 245, 212, 255), width=10, joint="curve")
    draw_dashed_polyline(draw, pts, color=(255, 255, 255, 245), width=4, dash=16, gap=14)


def draw_water_chevrons(draw, pts, color, spacing=210, size=9):
    arr = np.array(pts, dtype=np.float64)
    if len(arr) < 4:
        return
    diffs = np.diff(arr, axis=0)
    seglens = np.hypot(diffs[:, 0], diffs[:, 1])
    cum = np.concatenate([[0.0], np.cumsum(seglens)])
    total = cum[-1]
    if total < spacing * 0.9:
        return
    d = spacing * 0.55
    while d < total - spacing * 0.45:
        x0 = float(np.interp(d - 5, cum, arr[:, 0]))
        y0 = float(np.interp(d - 5, cum, arr[:, 1]))
        x1 = float(np.interp(d + 5, cum, arr[:, 0]))
        y1 = float(np.interp(d + 5, cum, arr[:, 1]))
        ang = math.atan2(y1 - y0, x1 - x0)
        mx, my = (x0 + x1) * 0.5, (y0 + y1) * 0.5
        a1 = ang + math.pi * 0.78
        a2 = ang - math.pi * 0.78
        p_tip = (mx + math.cos(ang) * size * 0.6, my + math.sin(ang) * size * 0.6)
        p_l = (mx + math.cos(a1) * size, my + math.sin(a1) * size)
        p_r = (mx + math.cos(a2) * size, my + math.sin(a2) * size)
        draw.line([p_l, p_tip, p_r], fill=color, width=3)
        d += spacing


# ---------------------------------------------------------------------------
# Terrain-Clipped Polygons (Agriculture & Urban Sprawl)
# ---------------------------------------------------------------------------

AGRI_STYLES = {
    "alluvial": {"fill": (245, 200, 55, 105),  "edge": (217, 145, 0, 210),   "name": "台地与河谷精耕水田"},
    "terrace":  {"fill": (132, 218, 72, 95),   "edge": (82, 168, 36, 205),   "name": "山地梯田与茶桑经济作物"},
    "granary":  {"fill": (252, 168, 58, 95),   "edge": (217, 108, 22, 205),  "name": "外原大粮仓与麦牧垦区"},
    "eco":      {"fill": (45, 212, 170, 88),   "edge": (16, 168, 128, 215),  "name": "高山水源与生态保护区"},
}


def build_agri_overlay(router, agri_list):
    overlay = Image.new("RGBA", (MAP_N, MAP_N), (0, 0, 0, 0))
    arr_out = np.zeros((MAP_N, MAP_N, 4), dtype=np.uint8)
    H, W = router.h, router.w
    yy, xx = np.mgrid[0:H, 0:W]

    # Precompute smooth deterministic organic perturbation field for natural land-use borders
    rng = np.random.default_rng(138)
    raw_noise = rng.standard_normal((H, W)).astype(np.float32)
    organic_noise = ndimage.gaussian_filter(raw_noise, sigma=18.0)
    organic_noise = organic_noise / (np.std(organic_noise) + 1e-6) * 0.22

    for zone in agri_list:
        kind = zone["kind"]
        style = AGRI_STYLES[kind]
        max_elev = zone.get("max_elev", 400)
        min_elev = zone.get("min_elev", 1.5)
        max_slope = zone.get("max_slope", 15)

        mask = np.zeros((H, W), dtype=np.float32)
        for (cx, cy, rx, ry) in zone["centers"]:
            dist2 = ((xx - cx / DS) / (rx / DS)) ** 2 + ((yy - cy / DS) / (ry / DS)) ** 2
            mask = np.maximum(mask, np.clip(1.22 - dist2 + organic_noise, 0.0, 1.0))

        # Clip strictly to terrain suitability
        suit = (
            router.is_land_ds
            & (router.base_ds >= min_elev)
            & (router.base_ds <= max_elev)
            & (router.slope_ds <= max_slope)
        )
        bm = (mask > 0.25) & suit
        # Smooth organic edges
        bm = ndimage.binary_closing(bm, iterations=2) & router.is_land_ds
        bm = ndimage.binary_opening(bm, iterations=2)
        if not bm.any():
            continue

        # Upsample mask cleanly to full 3073x3073 and re-clip strictly to full-res land!
        mask_img = Image.fromarray((bm.astype(np.uint8) * 255)).resize(
            (MAP_N, MAP_N), Image.Resampling.BILINEAR
        )
        full_bm = (np.array(mask_img) > 128) & router.is_land

        # Edge outline (3px)
        eroded = ndimage.binary_erosion(full_bm, iterations=3)
        edge = full_bm & (~eroded)

        # Alpha-blend onto layer
        fill_rgba = style["fill"]
        edge_rgba = style["edge"]
        arr_out[full_bm] = fill_rgba
        arr_out[edge] = edge_rgba

    return Image.fromarray(arr_out)


def build_urban_overlay(router, urban_zones):
    if not urban_zones:
        return Image.new("RGBA", (MAP_N, MAP_N), (0, 0, 0, 0))
    H, W = router.h, router.w
    yy, xx = np.mgrid[0:H, 0:W]
    mask = np.zeros((H, W), dtype=np.float32)
    for z in urban_zones:
        cx, cy, rx, ry = z["x"] / DS, z["y"] / DS, z["rx"] / DS, z["ry"] / DS
        dist2 = ((xx - cx) / rx) ** 2 + ((yy - cy) / ry) ** 2
        mask = np.maximum(mask, np.clip(1.15 - dist2, 0.0, 1.0))

    bm = (mask > 0.2) & router.is_land_ds & (router.slope_ds < 18) & (router.base_ds < 320)
    bm = ndimage.binary_closing(bm, iterations=1) & router.is_land_ds
    mask_img = Image.fromarray((bm.astype(np.uint8) * 255)).resize(
        (MAP_N, MAP_N), Image.Resampling.BILINEAR
    )
    full_bm = (np.array(mask_img) > 128) & router.is_land
    eroded = ndimage.binary_erosion(full_bm, iterations=3)
    edge = full_bm & (~eroded)

    arr = np.zeros((MAP_N, MAP_N, 4), dtype=np.uint8)
    arr[full_bm] = (239, 68, 68, 95)
    arr[edge] = (185, 28, 28, 215)
    return Image.fromarray(arr)


# ---------------------------------------------------------------------------
# Industry & Settlement Markers
# ---------------------------------------------------------------------------

IND_STYLES = {
    "fish_salt": {"bg": (2, 132, 199, 238),  "border": (224, 242, 254, 255), "glyph": "盐", "name": "渔盐与海产"},
    "timber":    {"bg": (124, 58, 237, 238), "border": (237, 233, 254, 255), "glyph": "木", "name": "伐木造船与纺织"},
    "craft":     {"bg": (180, 83, 9, 238),   "border": (254, 243, 199, 255), "glyph": "农", "name": "窑陶茶丝与农工"},
    "mining":    {"bg": (190, 24, 93, 238),  "border": (252, 231, 243, 255), "glyph": "矿", "name": "矿产采冶与重工"},
    "hydro":     {"bg": (13, 148, 136, 238), "border": (204, 251, 241, 255), "glyph": "水", "name": "水力能源与科创"},
    "logistics": {"bg": (37, 99, 235, 238),  "border": (219, 234, 254, 255), "glyph": "港", "name": "商港航运与金融"},
    "eco":       {"bg": (5, 150, 105, 238),  "border": (209, 250, 229, 255), "glyph": "林", "name": "生态保护与遗址"},
}


def draw_settlement_marker(draw, x, y, tier):
    if tier == "capital":
        # Grand golden-crimson double emblem with 5-point star core
        r_out = 26
        draw.ellipse([x - r_out - 3, y - r_out - 3, x + r_out + 3, y + r_out + 3],
                     fill=(15, 23, 42, 230))
        draw.ellipse([x - r_out, y - r_out, x + r_out, y + r_out],
                     fill=(185, 28, 28, 255), outline=(254, 243, 199, 255), width=4)
        # 5-point star
        pts = []
        for i in range(10):
            ang = -math.pi / 2 + i * math.pi / 5
            rr = 14 if i % 2 == 0 else 6
            pts.append((x + rr * math.cos(ang), y + rr * math.sin(ang)))
        draw.polygon(pts, fill=(250, 204, 21, 255))
        return r_out + 5
    elif tier == "city":
        r = 19
        draw.ellipse([x - r - 2, y - r - 2, x + r + 2, y + r + 2], fill=(15, 23, 42, 220))
        draw.ellipse([x - r, y - r, x + r, y + r],
                     fill=(220, 38, 38, 255), outline=(255, 255, 255, 255), width=4)
        draw.ellipse([x - 7, y - 7, x + 7, y + 7], fill=(254, 240, 138, 255))
        return r + 4
    elif tier == "town":
        r = 14
        draw.ellipse([x - r - 2, y - r - 2, x + r + 2, y + r + 2], fill=(15, 23, 42, 210))
        draw.ellipse([x - r, y - r, x + r, y + r],
                     fill=(251, 191, 36, 255), outline=(153, 27, 27, 255), width=3)
        draw.ellipse([x - 4, y - 4, x + 4, y + 4], fill=(153, 27, 27, 255))
        return r + 3
    else:  # village
        r = 10
        draw.ellipse([x - r - 2, y - r - 2, x + r + 2, y + r + 2], fill=(15, 23, 42, 190))
        draw.ellipse([x - r, y - r, x + r, y + r],
                     fill=(255, 251, 235, 255), outline=(146, 64, 14, 255), width=3)
        return r + 3


def draw_industry_badge(draw, x, y, cat):
    st = IND_STYLES[cat]
    r = 15
    # Diamond/hex badge
    pts = [
        (x, y - r - 2),
        (x + r + 1, y - r * 0.45),
        (x + r + 1, y + r * 0.45),
        (x, y + r + 2),
        (x - r - 1, y + r * 0.45),
        (x - r - 1, y - r * 0.45),
    ]
    draw.polygon(pts, fill=st["bg"], outline=st["border"])
    # Outer crisp border
    draw.line(pts + [pts[0]], fill=st["border"], width=2)
    f = font_sans(17, bold=True)
    bbox = draw.textbbox((0, 0), st["glyph"], font=f)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    draw.text((x - tw / 2 - bbox[0], y - th / 2 - bbox[1]), st["glyph"], font=f, fill=(255, 255, 255, 255))
    return r + 4


# ---------------------------------------------------------------------------
# Collision-Free Label Engine
# ---------------------------------------------------------------------------

class LabelPlacer:
    def __init__(self, width=MAP_N, height=MAP_N, margin=28):
        self.width = width
        self.height = height
        self.margin = margin
        self.boxes = []  # list of (x0, y0, x1, y1)

    def reserve(self, x0, y0, x1, y1, pad=6):
        self.boxes.append((x0 - pad, y0 - pad, x1 + pad, y1 + pad))

    def _overlaps(self, box):
        x0, y0, x1, y1 = box
        if x0 < self.margin or y0 < self.margin or x1 > self.width - self.margin or y1 > self.height - self.margin:
            return True
        for (bx0, by0, bx1, by1) in self.boxes:
            if not (x1 <= bx0 or x0 >= bx1 or y1 <= by0 or y0 >= by1):
                return True
        return False

    def place_around(self, ax, ay, w, h, anchor_r=18, pad=8, prefer_dirs=None):
        """Find collision-free box around (ax, ay). Returns (tx, ty, used_leader)."""
        if prefer_dirs is None:
            prefer_dirs = [
                (1, 0), (1, -0.7), (1, 0.7),
                (-1, 0), (-1, -0.7), (-1, 0.7),
                (0, -1), (0, 1),
                (0.7, -1), (-0.7, -1), (0.7, 1), (-0.7, 1),
            ]
        # Tier 1: close offsets (no leader needed)
        for mult in [1.0, 1.55, 2.2, 3.0, 4.0, 5.2]:
            used_leader = mult >= 2.2
            dist = anchor_r + 10 * mult + (26 * (mult - 1.5) if mult > 1.5 else 0)
            for dx, dy in prefer_dirs:
                norm = math.hypot(dx, dy)
                ux, uy = dx / norm, dy / norm
                cx = ax + ux * dist
                cy = ay + uy * dist
                # Align box nicely relative to direction
                if ux > 0.35:
                    x0 = cx
                elif ux < -0.35:
                    x0 = cx - w
                else:
                    x0 = cx - w / 2
                if uy > 0.35:
                    y0 = cy
                elif uy < -0.35:
                    y0 = cy - h
                else:
                    y0 = cy - h / 2
                box = (x0, y0, x0 + w, y0 + h)
                if not self._overlaps(box):
                    self.reserve(x0, y0, x0 + w, y0 + h, pad=pad)
                    return x0, y0, used_leader
        # Fallback: place with minimal overlap area
        best_box = (ax + anchor_r + 12, ay - h / 2, ax + anchor_r + 12 + w, ay + h / 2)
        best_ov = 1e18
        for angle_deg in range(0, 360, 20):
            ang = math.radians(angle_deg)
            for dist in [anchor_r + 45, anchor_r + 95, anchor_r + 145]:
                x0 = np.clip(ax + math.cos(ang) * dist - w / 2, self.margin, self.width - self.margin - w)
                y0 = np.clip(ay + math.sin(ang) * dist - h / 2, self.margin, self.height - self.margin - h)
                box = (x0, y0, x0 + w, y0 + h)
                ov = 0.0
                for (bx0, by0, bx1, by1) in self.boxes:
                    ix = max(0.0, min(box[2], bx1) - max(box[0], bx0))
                    iy = max(0.0, min(box[3], by1) - max(box[1], by0))
                    ov += ix * iy
                if ov < best_ov:
                    best_ov = ov
                    best_box = box
        self.reserve(*best_box, pad=pad)
        return best_box[0], best_box[1], True

    def place_centered_if_free(self, cx, cy, w, h, pad=6):
        """Try placing centered (for geo labels), with slight nudge if needed."""
        offsets = [(0, 0), (0, -34), (0, 34), (48, 0), (-48, 0), (48, -34), (-48, 34), (0, -68), (0, 68)]
        for dx, dy in offsets:
            x0 = cx + dx - w / 2
            y0 = cy + dy - h / 2
            box = (x0, y0, x0 + w, y0 + h)
            if not self._overlaps(box):
                self.reserve(x0, y0, x0 + w, y0 + h, pad=pad)
                return x0, y0
        return None


def draw_text_halo(draw, xy, text, font, fill, halo_fill, stroke_width=4):
    draw.text(xy, text, font=font, fill=fill, stroke_width=stroke_width, stroke_fill=halo_fill)


# ---------------------------------------------------------------------------
# Sidebar & Atlas Plate Composer
# ---------------------------------------------------------------------------

NO_LINE_START = set("。，、；：！？》）】”’·")


def wrap_cn_text(draw, text, font, max_w):
    lines = []
    cur = ""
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


def draw_scale_and_compass_on_map(img_rgba):
    """Draw an accurate graphic scale bar + north arrow in bottom-left open sea corner."""
    draw = ImageDraw.Draw(img_rgba)
    # 16 m/px -> 10 km = 625 px, 5 km = 312.5 px, 2 km = 125 px
    px0, py0 = 62, 2932
    pw, ph = 820, 118
    # Translucent dark archival card
    draw.rounded_rectangle([px0, py0, px0 + pw, py0 + ph], radius=14,
                           fill=(15, 23, 42, 215), outline=(197, 160, 89, 235), width=3)

    # North Arrow (left inside card)
    nx, ny = px0 + 62, py0 + 62
    f_n = font_sans(26, bold=True)
    draw.text((nx - 10, py0 + 10), "N", font=f_n, fill=(250, 204, 21, 255))
    # Crisp compass needle
    draw.polygon([(nx, ny - 16), (nx - 12, ny + 32), (nx, ny + 22)], fill=(250, 204, 21, 255))
    draw.polygon([(nx, ny - 16), (nx + 12, ny + 32), (nx, ny + 22)], fill=(226, 232, 240, 255))
    draw.ellipse([nx - 4, ny + 18, nx + 4, ny + 26], fill=(15, 23, 42, 255))

    # Scale bar (right of north arrow): 625 px = 10 km
    sx = px0 + 135
    sy = py0 + 54
    bar_h = 14
    segs = [
        (0, 125, (250, 204, 21, 255)),      # 0 - 2 km
        (125, 312.5, (248, 250, 252, 255)), # 2 - 5 km
        (312.5, 625, (250, 204, 21, 255)),  # 5 - 10 km
    ]
    for a, b, col in segs:
        draw.rectangle([sx + a, sy, sx + b, sy + bar_h], fill=col, outline=(15, 23, 42, 255), width=2)
    f_lbl = font_sans(22, bold=True)
    f_sub = font_sans(20, bold=False)
    for km, px_off in [(0, 0), (2, 125), (5, 312.5), (10, 625)]:
        lbl = f"{km}" if km < 10 else "10 公里"
        draw.line([(sx + px_off, sy - 6), (sx + px_off, sy + bar_h + 6)], fill=(226, 232, 240, 255), width=2)
        draw.text((sx + px_off - (8 if km < 10 else 28), sy - 34), lbl, font=f_lbl, fill=(248, 250, 252, 255))
    draw.text((sx, sy + 24), "比例尺  1 像素 = 16 米  ·  图幅 49.2 × 49.2 公里（北上）",
              font=f_sub, fill=(203, 213, 225, 255))


def compose_atlas_plate(map_img, era, era_idx, total_eras):
    """Compose final 3840 x 3173 archival atlas plate with unobstructed map + right legend panel."""
    pad_l, pad_t, pad_b, gap = 50, 50, 50, 38
    panel_w = 640
    plate_w = pad_l + MAP_N + gap + panel_w + 48
    plate_h = pad_t + MAP_N + pad_b

    plate = Image.new("RGBA", (plate_w, plate_h), (15, 23, 42, 255))
    draw = ImageDraw.Draw(plate)

    # Paste full 3073x3073 map cleanly
    plate.alpha_composite(map_img, (pad_l, pad_t))

    # Crisp double cartographic neatline around map
    mx0, my0, mx1, my1 = pad_l, pad_t, pad_l + MAP_N, pad_t + MAP_N
    draw.rectangle([mx0 - 4, my0 - 4, mx1 + 4, my1 + 4], outline=(197, 160, 89, 255), width=3)
    draw.rectangle([mx0 - 12, my0 - 12, mx1 + 12, my1 + 12], outline=(100, 116, 139, 190), width=2)

    # 5 km coordinate ticks along top/bottom/left/right neatlines (312.5 px = 5 km)
    f_tick = font_sans(18, bold=False)
    for km in range(5, 50, 5):
        off = int(round(km * 1000 / 16.0))
        if off < MAP_N - 40:
            # Top & bottom
            draw.line([(mx0 + off, my0 - 12), (mx0 + off, my0 - 4)], fill=(197, 160, 89, 220), width=2)
            draw.line([(mx0 + off, my1 + 4), (mx0 + off, my1 + 12)], fill=(197, 160, 89, 220), width=2)
            draw.text((mx0 + off - 18, my0 - 36), f"{km}km", font=f_tick, fill=(148, 163, 184, 220))
            # Left
            draw.line([(mx0 - 12, my0 + off), (mx0 - 4, my0 + off)], fill=(197, 160, 89, 220), width=2)

    # Right Sidebar Panel
    px0 = mx1 + gap
    px1 = px0 + panel_w
    py0 = my0
    py1 = my1
    draw.rounded_rectangle([px0, py0, px1, py1], radius=16,
                           fill=(22, 31, 48, 255), outline=(197, 160, 89, 220), width=3)

    cx = px0 + 34
    cw = panel_w - 68
    y = py0 + 34

    # Series Tag
    f_tag = font_sans(22, bold=True)
    draw.text((cx, y), f"苍环洲千五百年历史舆图志  ·  {era['id']} / 0{total_eras}", font=f_tag, fill=(197, 160, 89, 255))
    y += 42
    draw.line([(cx, y), (cx + cw, y)], fill=(197, 160, 89, 140), width=2)
    y += 26

    # Era Title (auto-fit cleanly onto 1 or balanced lines)
    title_sz = 46 if len(era["title"]) <= 11 else 39
    f_title = font_serif(title_sz, bold=True)
    for line in wrap_cn_text(draw, era["title"], f_title, cw):
        draw.text((cx, y), line, font=f_title, fill=(248, 250, 252, 255))
        y += title_sz + 12
    y += 10

    # Year Banner
    draw.rounded_rectangle([cx, y, cx + cw, y + 66], radius=10,
                           fill=(185, 28, 28, 230), outline=(250, 204, 21, 220), width=2)
    f_year = font_sans(34, bold=True)
    yb = draw.textbbox((0, 0), era["years"], font=f_year)
    draw.text((cx + (cw - (yb[2] - yb[0])) / 2, y + 12), era["years"], font=f_year, fill=(254, 249, 195, 255))
    y += 84

    # Subtitle
    f_sub = font_serif(28, bold=True)
    draw.text((cx, y), era["subtitle"], font=f_sub, fill=(226, 232, 240, 255))
    y += 50

    # Summary Box
    f_sec = font_sans(26, bold=True)
    f_body = font_sans(23, bold=False)
    draw.text((cx, y), "■ 时代地理动因与纪事", font=f_sec, fill=(250, 204, 21, 255))
    y += 40
    for bullet in era["summary"]:
        lines = wrap_cn_text(draw, "• " + bullet, f_body, cw)
        for idx_l, ln in enumerate(lines):
            draw.text((cx + (0 if idx_l == 0 else 22), y), ln, font=f_body, fill=(226, 232, 240, 240))
            y += 34
        y += 10

    y += 12
    draw.line([(cx, y), (cx + cw, y)], fill=(71, 85, 105, 200), width=2)
    y += 28

    # ---------------- LEGEND ----------------
    draw.text((cx, y), "■ 舆图图例", font=f_sec, fill=(250, 204, 21, 255))
    y += 46

    f_lcat = font_sans(23, bold=True)
    f_litem = font_sans(22, bold=False)

    # 1. Settlements
    draw.text((cx, y), "定居点与城市等级", font=f_lcat, fill=(148, 163, 184, 255))
    y += 38
    s_items = [
        ("capital", "都城 / 核心都会"),
        ("city",    "区域重镇 / 大港"),
        ("town",    "市镇 / 关隘 / 港埠"),
        ("village", "早期聚落 / 村社 / 矿营"),
    ]
    for tier, label in s_items:
        draw_settlement_marker(draw, cx + 24, y + 14, tier)
        draw.text((cx + 66, y), label, font=f_litem, fill=(241, 245, 249, 255))
        y += 48
    # Urban sprawl swatch
    draw.rounded_rectangle([cx + 6, y + 4, cx + 44, y + 28], radius=5,
                           fill=(239, 68, 68, 130), outline=(220, 38, 38, 255), width=2)
    draw.text((cx + 66, y + 2), "城市建成扩张范围", font=f_litem, fill=(241, 245, 249, 255))
    y += 50

    # 2. Roads & Water Routes
    draw.text((cx, y), "陆路工程与水上联系", font=f_lcat, fill=(148, 163, 184, 255))
    y += 38
    route_items = [
        ("trail",   "古径 / 山林驿道"),
        ("post",    "官道 / 商旅干道"),
        ("rail",    "重载铁道 / 工矿铁路"),
        ("express", "现代环岛快速干线"),
        ("bridge",  "跨海大桥 / 跨湾桥隧"),
        ("canal",   "南颈多级船闸运河"),
        ("inland",  "镜海内海航线 / 摆渡"),
        ("ocean",   "外洋远航 / 主干海运"),
    ]
    for rtype, label in route_items:
        ly = y + 14
        p_seg = [(cx + 4, ly), (cx + 96, ly)]
        if rtype == "trail":
            draw_dashed_polyline(draw, p_seg, color=(200, 109, 59, 255), width=5, dash=14, gap=10, halo_color=(255, 248, 231, 200), halo_extra=3)
        elif rtype == "post":
            draw_solid_polyline(draw, p_seg, color=(230, 57, 70, 255), width=6, halo_color=(255, 248, 231, 220), halo_extra=4)
        elif rtype == "rail":
            draw_railway(draw, p_seg, width=7)
        elif rtype == "express":
            draw_expressway(draw, p_seg, width=8)
        elif rtype == "bridge":
            draw_bridge(draw, p_seg)
        elif rtype == "canal":
            draw_canal(draw, p_seg)
        elif rtype == "inland":
            draw_dashed_polyline(draw, p_seg, color=(92, 225, 230, 255), width=5, dash=14, gap=10)
        elif rtype == "ocean":
            draw_dashed_polyline(draw, p_seg, color=(155, 246, 255, 255), width=6, dash=18, gap=12, halo_color=(12, 74, 110, 220), halo_extra=4)
        draw.text((cx + 114, y), label, font=f_litem, fill=(241, 245, 249, 255))
        y += 42
    y += 14

    # 3. Agriculture & Land Use
    draw.text((cx, y), "农业垦殖与生态分区", font=f_lcat, fill=(148, 163, 184, 255))
    y += 38
    for kind in ["alluvial", "terrace", "granary", "eco"]:
        st = AGRI_STYLES[kind]
        draw.rounded_rectangle([cx + 6, y + 3, cx + 52, y + 29], radius=5,
                               fill=st["fill"], outline=st["edge"], width=3)
        draw.text((cx + 70, y + 2), st["name"], font=f_litem, fill=(241, 245, 249, 255))
        y += 44
    y += 14

    # 4. Industry Badges (2-column compact grid!)
    draw.text((cx, y), "产业与资源标记", font=f_lcat, fill=(148, 163, 184, 255))
    y += 40
    ind_keys = ["fish_salt", "timber", "craft", "mining", "hydro", "logistics", "eco"]
    for idx_k, k in enumerate(ind_keys):
        col = idx_k % 2
        row = idx_k // 2
        ix = cx + col * 288
        iy = y + row * 48
        draw_industry_badge(draw, ix + 18, iy + 14, k)
        draw.text((ix + 46, iy + 1), IND_STYLES[k]["name"], font=font_sans(21), fill=(241, 245, 249, 255))
    y += ((len(ind_keys) + 1) // 2) * 48 + 24

    # Footer metadata
    draw.line([(cx, py1 - 156), (cx + cw, py1 - 156)], fill=(71, 85, 105, 180), width=2)
    f_foot = font_sans(20, bold=False)
    foot_lines = [
        "发源线索：溯水两岸（1621,1381 — 1775,1362）",
        "基础地形：苍环洲全境（3073×3073 px，16米/像素）",
        "陆域面积约 1,470 平方公里 · 最高峰 3,263 米",
        "本图路网与农田均依据真实高程、坡度与水陆掩膜生成",
    ]
    fy = py1 - 138
    for fl in foot_lines:
        draw.text((cx, fy), fl, font=f_foot, fill=(148, 163, 184, 235))
        fy += 30

    return plate.convert("RGB")


# ---------------------------------------------------------------------------
# Main Era Map Renderer
# ---------------------------------------------------------------------------

def render_era(base_nature_rgba, router, data, era, era_idx, total_eras):
    canvas = base_nature_rgba.copy()
    places = data["places"]

    # 1. Agriculture & Ecological Zones (terrain-clipped!)
    agri_layer = build_agri_overlay(router, era.get("agriculture", []))
    canvas.alpha_composite(agri_layer)

    # 2. Urban Sprawl Footprints (terrain-clipped!)
    urban_layer = build_urban_overlay(router, era.get("urban_zones", []))
    canvas.alpha_composite(urban_layer)

    # 3. Vector Layers: Cradle river highlight, Water lanes, Land roads, Bridges & Canals
    vec_layer = Image.new("RGBA", (MAP_N, MAP_N), (0, 0, 0, 0))
    vdraw = ImageDraw.Draw(vec_layer)

    # Gently emphasize Cradle River (1621,1381 - 1775,1362)
    cradle_pts = [(p[0], p[1]) for p in data["meta"]["cradle_river"]]
    vdraw.line(cradle_pts, fill=(56, 189, 248, 175), width=8 if era["id"] == "01" else 5, joint="curve")
    vdraw.line(cradle_pts, fill=(186, 230, 253, 210), width=3, joint="curve")

    # Water routes
    for wr in era.get("water_routes", []):
        p1 = (places[wr["from"]]["x"], places[wr["from"]]["y"])
        p2 = (places[wr["to"]]["x"], places[wr["to"]]["y"])
        pts = router.route_water(p1, p2, wr.get("waypoints"))
        if wr["type"] == "ocean":
            draw_dashed_polyline(
                vdraw, pts,
                color=(155, 246, 255, 235), width=6, dash=26, gap=16,
                halo_color=(12, 74, 110, 175), halo_extra=5,
            )
            draw_water_chevrons(vdraw, pts, color=(207, 250, 254, 220), spacing=260, size=10)
        else:
            draw_dashed_polyline(
                vdraw, pts,
                color=(92, 225, 230, 230), width=5, dash=18, gap=13,
                halo_color=(15, 23, 42, 140), halo_extra=3,
            )
            draw_water_chevrons(vdraw, pts, color=(165, 243, 252, 210), spacing=200, size=8)

    # Canals (Era 5)
    for cn in era.get("canals", []):
        pts = [(p[0], p[1]) for p in cn["points"]]
        draw_canal(vdraw, pts)

    # Land routes (draw lower tiers first so expressways/rails stay on top)
    tier_order = {"trail": 0, "post": 1, "rail": 2, "express": 3}
    sorted_roads = sorted(era.get("land_routes", []), key=lambda r: tier_order.get(r["type"], 0))
    for lr in sorted_roads:
        p1 = (places[lr["from"]]["x"], places[lr["from"]]["y"])
        p2 = (places[lr["to"]]["x"], places[lr["to"]]["y"])
        pts = router.route_land(p1, p2)
        rt = lr["type"]
        if rt == "trail":
            draw_dashed_polyline(
                vdraw, pts,
                color=(200, 109, 59, 245), width=5, dash=16, gap=12,
                halo_color=(255, 248, 231, 185), halo_extra=4,
            )
        elif rt == "post":
            draw_solid_polyline(
                vdraw, pts,
                color=(225, 45, 57, 250), width=6,
                halo_color=(255, 248, 231, 210), halo_extra=4,
            )
        elif rt == "rail":
            draw_railway(vdraw, pts, width=7)
        elif rt == "express":
            draw_expressway(vdraw, pts, width=8)

    # Bridges (Era 5)
    for br in era.get("bridges", []):
        p1 = (places[br["from"]]["x"], places[br["from"]]["y"])
        p2 = (places[br["to"]]["x"], places[br["to"]]["y"])
        pts = [p1] + [(w[0], w[1]) for w in br.get("waypoints", [])] + [p2]
        # Smooth bridge curve if waypoint exists
        if len(pts) == 3:
            t = np.linspace(0, 1, 30)
            xs = (1 - t) ** 2 * pts[0][0] + 2 * (1 - t) * t * pts[1][0] + t ** 2 * pts[2][0]
            ys = (1 - t) ** 2 * pts[0][1] + 2 * (1 - t) * t * pts[1][1] + t ** 2 * pts[2][1]
            pts = list(zip(xs.tolist(), ys.tolist()))
        draw_bridge(vdraw, pts)

    canvas.alpha_composite(vec_layer)

    # 4. Markers & Collision-Free Labels
    sym_layer = Image.new("RGBA", (MAP_N, MAP_N), (0, 0, 0, 0))
    sdraw = ImageDraw.Draw(sym_layer)
    placer = LabelPlacer(MAP_N, MAP_N, margin=26)

    # Reserve bottom-left scalebar/compass box!
    placer.reserve(52, 2920, 895, 3060, pad=12)

    # Draw settlement markers & reserve their footprints first
    settlement_anchors = []
    # Sort so higher-tier settlements claim labels first
    st_priority = {"capital": 0, "city": 1, "town": 2, "village": 3}
    settlements_sorted = sorted(era.get("settlements", []), key=lambda s: st_priority.get(s["tier"], 3))
    for st in settlements_sorted:
        p = places[st["id"]]
        x, y = p["x"], p["y"]
        r = draw_settlement_marker(sdraw, x, y, st["tier"])
        placer.reserve(x - r, y - r, x + r, y + r, pad=6)
        settlement_anchors.append((st, x, y, r))

    # Draw industry badges & reserve their footprints
    ind_anchors = []
    for ind in era.get("industries", []):
        x, y = ind["x"], ind["y"]
        r = draw_industry_badge(sdraw, x, y, ind["cat"])
        placer.reserve(x - r, y - r, x + r, y + r, pad=5)
        ind_anchors.append((ind, x, y, r))

    # Place settlement labels (highest priority)
    for st, x, y, r in settlement_anchors:
        tier = st["tier"]
        if tier == "capital":
            f = font_sans(40, bold=True)
            fill = (254, 240, 138, 255)
            halo = (127, 29, 29, 255)
            sw = 6
        elif tier == "city":
            f = font_sans(34, bold=True)
            fill = (255, 255, 255, 255)
            halo = (30, 41, 59, 255)
            sw = 5
        elif tier == "town":
            f = font_sans(30, bold=True)
            fill = (254, 249, 195, 255)
            halo = (15, 23, 42, 245)
            sw = 5
        else:
            f = font_sans(27, bold=False)
            fill = (248, 250, 252, 255)
            halo = (15, 23, 42, 235)
            sw = 4
        bb = sdraw.textbbox((0, 0), st["name"], font=f, stroke_width=sw)
        tw, th = bb[2] - bb[0], bb[3] - bb[1]
        # Prefer pushing east-coast edge labels inward (westward) away from outer sea lane
        pdirs = None
        if x > 2680:
            pdirs = [(-1, 0), (-1, -0.7), (-1, 0.7), (0, -1), (0, 1), (1, 0)]
        tx, ty, leader = placer.place_around(x, y, tw, th, anchor_r=r, pad=9, prefer_dirs=pdirs)
        if leader:
            lx = np.clip(x, tx, tx + tw)
            ly = np.clip(y, ty, ty + th)
            sdraw.line([(x, y), (lx, ly)], fill=(255, 255, 255, 200), width=3)
            sdraw.line([(x, y), (lx, ly)], fill=(15, 23, 42, 210), width=1)
        draw_text_halo(sdraw, (tx - bb[0], ty - bb[1]), st["name"], f, fill, halo, stroke_width=sw)

    # Place bridge & canal callout pills (Era 5)
    for br in era.get("bridges", []):
        p1 = (places[br["from"]]["x"], places[br["from"]]["y"])
        p2 = (places[br["to"]]["x"], places[br["to"]]["y"])
        mx = (p1[0] + p2[0]) / 2 if not br.get("waypoints") else br["waypoints"][0][0]
        my = (p1[1] + p2[1]) / 2 if not br.get("waypoints") else br["waypoints"][0][1]
        f = font_sans(24, bold=True)
        lbl = br["label"]
        bb = sdraw.textbbox((0, 0), lbl, font=f)
        pw, ph = (bb[2] - bb[0]) + 18, (bb[3] - bb[1]) + 10
        tx, ty, leader = placer.place_around(mx, my, pw, ph, anchor_r=14, pad=7)
        if leader:
            sdraw.line([(mx, my), (tx + pw / 2, ty + ph / 2)], fill=(250, 204, 21, 220), width=2)
        sdraw.rounded_rectangle([tx, ty, tx + pw, ty + ph], radius=8,
                                fill=(15, 23, 42, 225), outline=(250, 204, 21, 255), width=2)
        sdraw.text((tx + 9 - bb[0], ty + 5 - bb[1]), lbl, font=f, fill=(254, 240, 138, 255))

    for cn in era.get("canals", []):
        mid = cn["points"][len(cn["points"]) // 2]
        mx, my = mid[0], mid[1]
        f = font_sans(24, bold=True)
        lbl = cn["label"]
        bb = sdraw.textbbox((0, 0), lbl, font=f)
        pw, ph = (bb[2] - bb[0]) + 18, (bb[3] - bb[1]) + 10
        tx, ty, leader = placer.place_around(mx, my, pw, ph, anchor_r=16, pad=7, prefer_dirs=[(1, 0), (-1, 0), (1, 0.5), (-1, 0.5)])
        if leader:
            sdraw.line([(mx, my), (tx + pw / 2, ty + ph / 2)], fill=(0, 245, 212, 220), width=2)
        sdraw.rounded_rectangle([tx, ty, tx + pw, ty + ph], radius=8,
                                fill=(12, 74, 110, 230), outline=(0, 245, 212, 255), width=2)
        sdraw.text((tx + 9 - bb[0], ty + 5 - bb[1]), lbl, font=f, fill=(204, 251, 241, 255))

    # Place industry pill labels
    for ind, x, y, r in ind_anchors:
        st = IND_STYLES[ind["cat"]]
        f = font_sans(22, bold=True)
        lbl = ind["tag"]
        bb = sdraw.textbbox((0, 0), lbl, font=f)
        pw, ph = (bb[2] - bb[0]) + 16, (bb[3] - bb[1]) + 8
        tx, ty, leader = placer.place_around(x, y, pw, ph, anchor_r=r, pad=7)
        if leader:
            lx = np.clip(x, tx, tx + pw)
            ly = np.clip(y, ty, ty + ph)
            sdraw.line([(x, y), (lx, ly)], fill=st["border"], width=2)
        sdraw.rounded_rectangle([tx, ty, tx + pw, ty + ph], radius=7,
                                fill=st["bg"], outline=st["border"], width=2)
        sdraw.text((tx + 8 - bb[0], ty + 4 - bb[1]), lbl, font=f, fill=(255, 255, 255, 255))

    # Place macro geographic feature labels (only where free, zero overlap!)
    for gl in data.get("geo_labels", []):
        kind = gl["kind"]
        f = font_serif(gl["size"], bold=True)
        if kind in ("water", "ocean", "river"):
            fill = (186, 230, 253, 225)
            halo = (12, 45, 72, 210)
            sw = 4
        elif kind == "mountain":
            fill = (254, 243, 199, 225)
            halo = (55, 38, 24, 215)
            sw = 4
        else:
            fill = (241, 245, 249, 215)
            halo = (30, 41, 35, 200)
            sw = 3
        bb = sdraw.textbbox((0, 0), gl["text"], font=f, stroke_width=sw)
        tw, th = bb[2] - bb[0], bb[3] - bb[1]
        pos = placer.place_centered_if_free(gl["x"], gl["y"], tw, th, pad=8)
        if pos is not None:
            draw_text_halo(sdraw, (pos[0] - bb[0], pos[1] - bb[1]), gl["text"], f, fill, halo, stroke_width=sw)

    canvas.alpha_composite(sym_layer)

    # 5. In-map accurate scale bar & north arrow
    draw_scale_and_compass_on_map(canvas)

    # 6. Compose final archival plate with sidebar
    plate = compose_atlas_plate(canvas, era, era_idx, total_eras)
    return plate


def main():
    print("Loading terrain data (nature.png, base, water)...")
    base = np.fromfile(BASE_PATH, dtype="<f4").reshape((MAP_N, MAP_N))
    water = np.fromfile(WATER_PATH, dtype="<f4").reshape((MAP_N, MAP_N))
    nature = Image.open(NATURE_PATH).convert("RGBA")

    with open(DATA_PATH, "r", encoding="utf-8") as f:
        data = json.load(f)

    print("Building terrain-aware land and water routing graphs...")
    router = TerrainRouter(base, water)

    eras = data["eras"]
    for idx, era in enumerate(eras):
        out_path = SCRIPT_DIR / f"{era['id']}.png"
        print(f"Rendering {era['id']}.png: {era['title']} ({era['years']})...")
        plate = render_era(nature, router, data, era, idx, len(eras))
        plate.save(out_path, format="PNG", optimize=True)
        print(f"  Saved {out_path} ({plate.size[0]}x{plate.size[1]})")

    print("All 5 era maps rendered successfully.")


if __name__ == "__main__":
    main()
