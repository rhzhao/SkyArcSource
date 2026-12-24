#!/usr/bin/env python3
"""
Reproducible 14-Period Dual-Scale Historical Atlas Renderer for Velnar (World 138 North).
Reads SkyArcEngine/.local/north138/{base, water, modern, river.csv} and plan.json
to render 28 unified HD plates (plates/01.png - plates/28.png):
  - Odd plates  (01, 03, ..., 27): Full-region map (same frame, same scale; base for 01-13, modern ONLY for 14)
  - Even plates (02, 04, ..., 28): Local Kova Estuary & City-Center map (same frame, same scale)
"""

from streets import detail
import csv
import json
import math
import os
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy import ndimage
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import dijkstra

# Paths
SCRIPT_DIR = Path(__file__).resolve().parent
PLAN_PATH = SCRIPT_DIR / "plan.json"
PLATES_DIR = SCRIPT_DIR / "plates"
NORTH_DIR = SCRIPT_DIR / "terrain" if (SCRIPT_DIR / "terrain").exists() else SCRIPT_DIR.parents[2] / ".local/north138"
BASE_PATH = NORTH_DIR / "base"
MODERN_PATH = NORTH_DIR / "modern"
WATER_PATH = NORTH_DIR / "water"
RIVER_CSV = NORTH_DIR / "river.csv"

MAP_N = 3073
DS = 4  # 769x769 routing grid

# Unified HD Plate dimensions (identical across all 28 plates!)
VIEW_PX = 1860   # Square map viewport (both regional and local!)
PAD_L, PAD_T, PAD_B, GAP = 36, 36, 36, 28
PANEL_W = 500
PLATE_W = PAD_L + VIEW_PX + GAP + PANEL_W + 32  # 2492
PLATE_H = PAD_T + VIEW_PX + PAD_B               # 1932

NO_LINE_START = set("。，、；：！？》）】”’·")


# ---------------------------------------------------------------------------
# Fonts
# ---------------------------------------------------------------------------

def font_sans(size, bold=False):
    p = "/System/Library/Fonts/Hiragino Sans GB.ttc"
    if os.path.exists(p):
        try:
            return ImageFont.truetype(p, size=size, index=(2 if bold else 0))
        except Exception:
            pass
    p2 = "/System/Library/Fonts/STHeiti Medium.ttc"
    if os.path.exists(p2):
        return ImageFont.truetype(p2, size=size, index=0)
    return ImageFont.load_default()


def font_serif(size, bold=False):
    p = "/System/Library/Fonts/Supplemental/Songti.ttc"
    if os.path.exists(p):
        for idx in ([1, 0] if bold else [0]):
            try:
                return ImageFont.truetype(p, size=size, index=idx)
            except Exception:
                pass
    return font_sans(size, bold=bold)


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
# High-Latitude Subarctic Relief Generator
# ---------------------------------------------------------------------------

def render_subarctic_relief(elev, wat, river_pts):
    """Render high-latitude low-snowline boreal shaded relief RGBA (3073x3073)."""
    is_w = elev < wat
    gy, gx = np.gradient(elev, 16.0)
    az = math.radians(315.0)
    alt = math.radians(38.0)
    hs = (math.sin(alt) + math.cos(alt) * (-gx * math.cos(az) - gy * math.sin(az)) /
          np.sqrt(1.0 + gx * gx + gy * gy))
    hs = np.clip(hs, 0.18, 1.24)

    e = np.clip(elev, 0.0, 3300.0)
    stops = [0, 30, 160, 420, 760, 960, 1180, 1650, 3300]
    cols = np.array([
        [164, 170, 144],  # flat coastal terrace / subarctic meadow
        [104, 130, 94],   # boreal spruce lowland
        [84,  110, 78],   # deep dark taiga
        [114, 118, 94],   # subalpine tundra/lichen
        [136, 132, 124],  # alpine slate & scree
        [188, 198, 206],  # low snowline (~960-1050m!)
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
    w_g = np.interp(depth, [0, 12, 35, 110, 260], [118, 96, 78, 56, 42])
    w_b = np.interp(depth, [0, 12, 35, 110, 260], [144, 124, 108, 86, 70])
    rgb[is_w, 0] = w_r[is_w]
    rgb[is_w, 1] = w_g[is_w]
    rgb[is_w, 2] = w_b[is_w]

    # Elevated glacial lakes (Tavo 1264m, Skalen 738m)
    gl_lake = is_w & (wat > 4.0)
    rgb[gl_lake, 0] = 68
    rgb[gl_lake, 1] = 136
    rgb[gl_lake, 2] = 166

    # Crisp subtle coastline highlight
    coast = is_w & ndimage.binary_dilation(~is_w, iterations=1)
    rgb[coast] = rgb[coast] * 0.65 + np.array([150, 185, 200], dtype=np.float32) * 0.35

    img = Image.fromarray(np.clip(rgb, 0, 255).astype(np.uint8)).convert("RGBA")
    # Paint true curved Kova River onto full base
    dr = ImageDraw.Draw(img)
    r_list = [(float(p[0]), float(p[1])) for p in river_pts]
    dr.line(r_list, fill=(46, 118, 152, 235), width=5, joint="curve")
    dr.line(r_list, fill=(92, 184, 218, 235), width=3, joint="curve")
    return img


# ---------------------------------------------------------------------------
# Terrain-Aware Router (Land & Water)
# ---------------------------------------------------------------------------

class TerrainRouter:
    def __init__(self, base, water):
        self.base = base
        self.water = water
        self.is_water = base < water
        self.is_land = ~self.is_water
        gy, gx = np.gradient(base, 16.0)
        self.slope_deg = np.degrees(np.arctan(np.hypot(gx, gy)))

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
        self._route_land_memo = {}
        self._route_water_memo = {}

    def _build_grid_graph(self, cost_grid):
        H, W = cost_grid.shape
        rows, cols, vals = [], [], []
        idx = np.arange(H * W, dtype=np.int32).reshape(H, W)
        nbrs = [
            (0, 1, 1.0), (1, 0, 1.0), (0, -1, 1.0), (-1, 0, 1.0),
            (1, 1, 1.4142), (1, -1, 1.4142), (-1, 1, 1.4142), (-1, -1, 1.4142),
        ]
        for dy, dx, dist in nbrs:
            y0a, y1a = max(0, -dy), H - max(0, dy)
            x0a, x1a = max(0, -dx), W - max(0, dx)
            src = idx[y0a:y1a, x0a:x1a].ravel()
            dst = idx[y0a + dy:y1a + dy, x0a + dx:x1a + dx].ravel()
            w = 0.5 * (cost_grid[y0a:y1a, x0a:x1a].ravel() +
                       cost_grid[y0a + dy:y1a + dy, x0a + dx:x1a + dx].ravel()) * dist
            rows.append(src)
            cols.append(dst)
            vals.append(w.astype(np.float32))
        return coo_matrix((np.concatenate(vals), (np.concatenate(rows), np.concatenate(cols))),
                          shape=(H * W, H * W)).tocsr()

    def _build_land_graph(self):
        slope = np.clip(self.slope_ds, 0, 60)
        elev = np.clip(self.base_ds, 0, 3500)
        cost = 1.0 + 0.048 * (slope ** 1.85) + 0.0020 * elev
        cost = np.where(self.is_water_ds, 28000.0, cost)
        return self._build_grid_graph(cost.astype(np.float32))

    def _build_water_graph(self):
        edt = ndimage.distance_transform_edt(self.is_water_ds)
        cost = 1.0 + 4.5 / (edt + 0.7)
        cost = np.where(self.is_land_ds, 28000.0, cost)
        return self._build_grid_graph(cost.astype(np.float32))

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

    def _trace(self, graph, cache, p1, p2, mask_ds):
        sx, sy = self._snap(p1[0], p1[1], mask_ds)
        ex, ey = self._snap(p2[0], p2[1], mask_ds)
        sn, en = sy * self.w + sx, ey * self.w + ex
        if sn not in cache:
            _, preds = dijkstra(graph, directed=False, indices=sn, return_predecessors=True)
            cache[sn] = preds
        preds = cache[sn]
        pts, cur, guard = [], en, 0
        while cur != -9999 and cur != sn and guard < 6000:
            py, px = divmod(int(cur), self.w)
            pts.append((px * DS + DS * 0.5, py * DS + DS * 0.5))
            cur = preds[cur]
            guard += 1
        pts.append((sx * DS + DS * 0.5, sy * DS + DS * 0.5))
        pts.reverse()
        pts[0], pts[-1] = (float(p1[0]), float(p1[1])), (float(p2[0]), float(p2[1]))
        return self._smooth(pts, 2.8)

    @staticmethod
    def _smooth(pts, sigma=2.5):
        if len(pts) < 6:
            return pts
        arr = np.array(pts, dtype=np.float64)
        xs = ndimage.gaussian_filter1d(arr[:, 0], sigma=sigma, mode="nearest")
        ys = ndimage.gaussian_filter1d(arr[:, 1], sigma=sigma, mode="nearest")
        xs[0], ys[0] = arr[0, 0], arr[0, 1]
        xs[-1], ys[-1] = arr[-1, 0], arr[-1, 1]
        step = max(1, len(xs) // 120)
        out = [(float(xs[i]), float(ys[i])) for i in range(0, len(xs), step)]
        if out[-1] != (float(xs[-1]), float(ys[-1])):
            out.append((float(xs[-1]), float(ys[-1])))
        return out

    def route_land(self, p1, p2):
        key = (p1, p2)
        if key not in self._route_land_memo:
            self._route_land_memo[key] = self._trace(self.land_graph, self._land_cache, p1, p2, self.is_land_ds)
        return self._route_land_memo[key]

    def route_water(self, p1, p2, waypoints=None):
        wp_t = tuple(tuple(w) for w in waypoints) if waypoints else ()
        key = (p1, p2, wp_t)
        if key not in self._route_water_memo:
            seq = [p1] + list(wp_t) + [p2]
            full = []
            for i in range(len(seq) - 1):
                seg = self._trace(self.water_graph, self._water_cache, seq[i], seq[i + 1], self.is_water_ds)
                full.extend(seg[1:] if full else seg)
            self._route_water_memo[key] = self._smooth(full, 3.2)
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
    draw.line(pts, fill=(248, 250, 252, 230), width=width + 4, joint="curve")
    draw.line(pts, fill=(30, 41, 59, 255), width=width + 1, joint="curve")
    draw_dashed(draw, pts, color=(248, 250, 252, 255), width=max(2, width - 2), dash=10, gap=10)


def draw_express(draw, pts, width=6):
    if len(pts) < 2:
        return
    draw.line(pts, fill=(68, 20, 10, 225), width=width + 4, joint="curve")
    draw.line(pts, fill=(255, 112, 52, 255), width=width, joint="curve")
    draw.line(pts, fill=(255, 236, 179, 220), width=2, joint="curve")


def draw_bridge_line(draw, pts, width=11):
    if len(pts) < 2:
        return
    draw.line(pts, fill=(15, 23, 42, 255), width=width + 5, joint="curve")
    draw.line(pts, fill=(250, 204, 21, 255), width=width, joint="curve")
    draw.line(pts, fill=(255, 255, 255, 235), width=max(2, width - 6), joint="curve")


def draw_canal_line(draw, pts, width=9):
    if len(pts) < 2:
        return
    draw.line(pts, fill=(12, 74, 110, 255), width=width + 6, joint="curve")
    draw.line(pts, fill=(0, 245, 212, 255), width=width, joint="curve")
    draw_dashed(draw, pts, color=(255, 255, 255, 245), width=3, dash=12, gap=10)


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
        # Fallback minimal overlap
        best_box = (np.clip(ax + anchor_r + 8, self.margin, self.w - self.margin - w),
                    np.clip(ay - h / 2, self.margin, self.h - self.margin - h), 0, 0)
        best_box = (best_box[0], best_box[1], best_box[0] + w, best_box[1] + h)
        best_ov = 1e18
        for deg in range(0, 360, 24):
            ang = math.radians(deg)
            for dist in [anchor_r + 32, anchor_r + 70, anchor_r + 110]:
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
    "solar": {"fill": (56, 189, 248, 96),  "edge": (14, 165, 233, 220), "name": "夏季光伏—合成甲烷阵"},
    "eco":   {"fill": (45, 212, 168, 84),  "edge": (16, 168, 128, 210), "name": "高寒水源生态保护区"},
}

IND_STYLES = {
    "fish":    {"bg": (2, 132, 199, 238),  "bd": (224, 242, 254, 255), "g": "渔", "name": "高纬渔猎与破冰港"},
    "timber":  {"bg": (120, 80, 40, 238),  "bd": (254, 243, 199, 255), "g": "林", "name": "林木泥炭与大陆商道"},
    "farm":    {"bg": (180, 120, 12, 238), "bd": (254, 243, 199, 255), "g": "农", "name": "寒原粮牧与温室"},
    "mining":  {"bg": (190, 24, 93, 238),  "bd": (252, 231, 243, 255), "g": "矿", "name": "煤/铜/锂/铀矿采冶"},
    "hydro":   {"bg": (13, 148, 136, 238), "bd": (204, 251, 241, 255), "g": "水", "name": "高山水电与抽蓄"},
    "propane": {"bg": (217, 70, 239, 238), "bd": (250, 232, 255, 255), "g": "丙", "name": "丙烷与合成甲烷化工"},
    "energy":  {"bg": (234, 88, 12, 238),  "bd": (255, 237, 213, 255), "g": "热", "name": "煤气/区域热电"},
    "solar":   {"bg": (2, 132, 199, 238),  "bd": (254, 240, 138, 255), "g": "光", "name": "夏阳光伏合成甲烷"},
    "nuclear": {"bg": (220, 38, 38, 238),  "bd": (254, 240, 138, 255), "g": "核", "name": "核能热电联产"},
    "battery": {"bg": (37, 99, 235, 238),  "bd": (219, 234, 254, 255), "g": "电", "name": "高寒电池制造与渡轮"},
    "space":   {"bg": (99, 102, 241, 238), "bd": (224, 231, 255, 255), "g": "航", "name": "极轨甲烷航天港/测控"},
    "airport": {"bg": (245, 158, 11, 242), "bd": (255, 251, 235, 255), "g": "空", "name": "填海融雪机场岛"},
    "transit": {"bg": (15, 118, 110, 238), "bd": (204, 251, 241, 255), "g": "运", "name": "地峡联运/暗滩勘测"},
    "eco":     {"bg": (5, 150, 105, 238),  "bd": (209, 250, 229, 255), "g": "保", "name": "雪山冰川水源保护"},
}

LOCAL_ZONE_STYLES = {
    "clan":    {"fill": (217, 119, 6, 110),  "edge": (254, 215, 170, 230), "name": "早期氏族冬屋/渔聚"},
    "oldtown": {"fill": (220, 68, 55, 110),  "edge": (254, 202, 202, 235), "name": "老城核心/密集砖石街区"},
    "grid":    {"fill": (245, 158, 11, 100), "edge": (254, 240, 138, 230), "name": "北城规划格网/光伏暖区"},
    "arcade":  {"fill": (251, 191, 36, 125), "edge": (255, 251, 235, 245), "name": "玻璃顶恒温步行暖廊核"},
    "farm":    {"fill": (163, 210, 72, 95),  "edge": (110, 168, 36, 210),  "name": "北台耐寒大麦与芜菁田"},
    "yard":    {"fill": (148, 116, 86, 115), "edge": (226, 204, 180, 220), "name": "木船坞/料场/窑厂"},
    "ind":     {"fill": (159, 18, 57, 125),  "edge": (253, 164, 175, 235), "name": "煤焦与早期煤气工坊"},
    "propane": {"fill": (192, 38, 211, 118), "edge": (245, 208, 254, 240), "name": "丙烷/合成甲烷厂或能源岛"},
    "port":    {"fill": (37, 99, 235, 118),  "edge": (191, 219, 254, 240), "name": "深水货运/空铁联运港"},
    "energy":  {"fill": (234, 88, 12, 125),  "edge": (254, 215, 170, 240), "name": "集中热电联产站"},
    "nuclear": {"fill": (220, 38, 38, 145),  "edge": (254, 240, 138, 250), "name": "科拉模块化核热电厂"},
    "park":    {"fill": (16, 185, 129, 118), "edge": (167, 243, 208, 245), "name": "退厂还绿滨河公园/遗产"},
}

LOCAL_MARKER_COLORS = {
    "wharf":   (14, 165, 233, 240),
    "camp":    (180, 83, 9, 240),
    "wood":    (120, 80, 40, 240),
    "civic":   (234, 179, 8, 245),
    "mill":    (13, 148, 136, 240),
    "beacon":  (249, 115, 22, 245),
    "port":    (37, 99, 235, 240),
    "ind":     (190, 24, 93, 240),
    "energy":  (234, 88, 12, 240),
    "rail":    (30, 41, 59, 245),
    "propane": (192, 38, 211, 245),
    "nuclear": (220, 38, 38, 250),
    "battery": (37, 99, 235, 245),
    "park":    (5, 150, 105, 245),
    "airport": (245, 158, 11, 250),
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
# Terrain-Clipped Regional Masks (cached organic noise)
# ---------------------------------------------------------------------------

def make_organic_noise(h, w):
    rng = np.random.default_rng(13802)
    n = ndimage.gaussian_filter(rng.standard_normal((h, w)).astype(np.float32), sigma=16.0)
    return n / (np.std(n) + 1e-6) * 0.22


def build_regional_zones(router, zones_list, organic_noise):
    H, W = router.h, router.w
    yy, xx = np.mgrid[0:H, 0:W]
    arr_out = np.zeros((VIEW_PX, VIEW_PX, 4), dtype=np.uint8)
    land_v = np.array(Image.fromarray((router.is_land.astype(np.uint8) * 255)).resize(
        (VIEW_PX, VIEW_PX), Image.Resampling.NEAREST)) > 128

    for z in zones_list:
        st = REG_ZONE_STYLES[z["kind"]]
        max_e = z.get("max_elev", 420)
        min_e = z.get("min_elev", 1.5)
        max_s = z.get("max_slope", 15)
        mask = np.zeros((H, W), dtype=np.float32)
        for cx, cy, rx, ry in z["centers"]:
            d2 = ((xx - cx / DS) / (rx / DS)) ** 2 + ((yy - cy / DS) / (ry / DS)) ** 2
            mask = np.maximum(mask, np.clip(1.22 - d2 + organic_noise, 0.0, 1.0))
        suit = (router.is_land_ds & (router.base_ds >= min_e) &
                (router.base_ds <= max_e) & (router.slope_ds <= max_s))
        bm = ndimage.binary_opening(ndimage.binary_closing((mask > 0.25) & suit, iterations=2) & router.is_land_ds, iterations=1)
        if not bm.any():
            continue
        v_bm = (np.array(Image.fromarray((bm.astype(np.uint8) * 255)).resize(
            (VIEW_PX, VIEW_PX), Image.Resampling.BILINEAR)) > 128) & land_v
        edge = v_bm & (~ndimage.binary_erosion(v_bm, iterations=2))
        arr_out[v_bm] = st["fill"]
        arr_out[edge] = st["edge"]
    return Image.fromarray(arr_out)


def build_regional_urban(router, urban_list):
    if not urban_list:
        return Image.new("RGBA", (VIEW_PX, VIEW_PX), (0, 0, 0, 0))
    H, W = router.h, router.w
    yy, xx = np.mgrid[0:H, 0:W]
    mask = np.zeros((H, W), dtype=np.float32)
    for z in urban_list:
        d2 = ((xx - z["x"] / DS) / (z["rx"] / DS)) ** 2 + ((yy - z["y"] / DS) / (z["ry"] / DS)) ** 2
        mask = np.maximum(mask, np.clip(1.15 - d2, 0.0, 1.0))
    bm = ndimage.binary_closing((mask > 0.2) & router.is_land_ds & (router.slope_ds < 20) & (router.base_ds < 320), iterations=1) & router.is_land_ds
    land_v = np.array(Image.fromarray((router.is_land.astype(np.uint8) * 255)).resize(
        (VIEW_PX, VIEW_PX), Image.Resampling.NEAREST)) > 128
    v_bm = (np.array(Image.fromarray((bm.astype(np.uint8) * 255)).resize(
        (VIEW_PX, VIEW_PX), Image.Resampling.BILINEAR)) > 128) & land_v
    edge = v_bm & (~ndimage.binary_erosion(v_bm, iterations=2))
    arr = np.zeros((VIEW_PX, VIEW_PX, 4), dtype=np.uint8)
    arr[v_bm] = (239, 68, 68, 95)
    arr[edge] = (185, 28, 28, 215)
    return Image.fromarray(arr)


# ---------------------------------------------------------------------------
# Scale Bar & Unified Atlas Plate Composer
# ---------------------------------------------------------------------------

def draw_scale_card(img_rgba, mode="regional", local_span_px=370):
    """Draw exact graphic scale bar + North Arrow at bottom-left."""
    draw = ImageDraw.Draw(img_rgba)
    if mode == "regional":
        # 1860 px = 3073 * 16 m = 49,168 m -> 10 km = 378.3 px
        px_per_km = VIEW_PX / (MAP_N * 0.016)
        bar_km = 10.0
        ticks = [(0, "0"), (2, "2"), (5, "5"), (10, "10 公里")]
        sub = "全境比例尺  ·  图幅 49.2 × 49.2 公里（北上）"
    else:
        # 1860 px = local_span_px * 16 m = 5,920 m -> 2 km = 628.4 px? Use 1.5 km or 1 km!
        px_per_km = VIEW_PX / (local_span_px * 0.016)
        bar_km = 1.5
        ticks = [(0, "0"), (0.5, "0.5"), (1.0, "1"), (1.5, "1.5 公里")]
        sub = f"河口局部比例尺  ·  图幅 {local_span_px*0.016:.2f} × {local_span_px*0.016:.2f} 公里（北上）"

    bar_w = int(round(bar_km * px_per_km))
    px0, py0 = 26, VIEW_PX - 102
    pw, ph = max(490, bar_w + 150), 82
    draw.rounded_rectangle([px0, py0, px0 + pw, py0 + ph], radius=10,
                           fill=(15, 23, 42, 222), outline=(197, 160, 89, 235), width=2)

    # North Arrow
    nx, ny = px0 + 40, py0 + 44
    draw.text((nx - 7, py0 + 6), "N", font=font_sans(18, bold=True), fill=(250, 204, 21, 255))
    draw.polygon([(nx, ny - 12), (nx - 9, ny + 22), (nx, ny + 15)], fill=(250, 204, 21, 255))
    draw.polygon([(nx, ny - 12), (nx + 9, ny + 22), (nx, ny + 15)], fill=(226, 232, 240, 255))

    # Scale bar segments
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

    # Double neatline
    mx0, my0, mx1, my1 = PAD_L, PAD_T, PAD_L + VIEW_PX, PAD_T + VIEW_PX
    draw.rectangle([mx0 - 3, my0 - 3, mx1 + 3, my1 + 3], outline=(197, 160, 89, 255), width=2)
    draw.rectangle([mx0 - 9, my0 - 9, mx1 + 9, my1 + 9], outline=(100, 116, 139, 180), width=1)

    # Sidebar Panel
    px0, py0, px1, py1 = mx1 + GAP, my0, mx1 + GAP + PANEL_W, my1
    draw.rounded_rectangle([px0, py0, px1, py1], radius=14,
                           fill=(21, 30, 48, 255), outline=(197, 160, 89, 220), width=2)

    cx, cw = px0 + 24, PANEL_W - 48
    y = py0 + 24

    tag = f"VELNAR 北境一千五百年  ·  图 {plate_num}/28  ·  第{period['id']}期"
    draw.text((cx, y), tag, font=font_sans(17, bold=True), fill=(197, 160, 89, 255))
    y += 30
    scope_pill = "全境图 · 49.15 公里" if mode == "regional" else "科瓦河口与市中心 · 5.92 公里"
    pill_col = (14, 116, 144, 230) if mode == "regional" else (180, 83, 9, 230)
    draw.rounded_rectangle([cx, y, cx + cw, y + 32], radius=6, fill=pill_col)
    draw.text((cx + 12, y + 6), scope_pill, font=font_sans(16, bold=True), fill=(248, 250, 252, 255))
    y += 42

    # Period Title (auto-fit cleanly onto 1 horizontal line)
    full_title = f"{period['id']} · {period['title']}"
    t_sz = 28 if len(full_title) <= 15 else (24 if len(full_title) <= 18 else 22)
    f_title = font_serif(t_sz, bold=True)
    for ln in wrap_cn(draw, full_title, f_title, cw):
        draw.text((cx, y), ln, font=f_title, fill=(248, 250, 252, 255))
        y += t_sz + 8
    y += 6

    # Years Banner
    draw.rounded_rectangle([cx, y, cx + cw, y + 46], radius=8,
                           fill=(185, 28, 28, 230), outline=(250, 204, 21, 225), width=2)
    f_yr = font_sans(25, bold=True)
    yb = draw.textbbox((0, 0), period["years"], font=f_yr)
    draw.text((cx + (cw - (yb[2] - yb[0])) / 2, y + 8), period["years"], font=f_yr, fill=(254, 249, 195, 255))
    y += 60

    # Summary bullets
    f_sec = font_sans(18, bold=True)
    f_body = font_sans(16)
    sec_lbl = "■ 聚落、交通和生产" if mode == "regional" else "■ 河口城区街道与设施变迁"
    draw.text((cx, y), sec_lbl, font=font_sans(18, bold=True), fill=(250, 204, 21, 255))
    y += 28
    bullets = period["regional_summary"] if mode == "regional" else period["local_summary"]
    for b in bullets:
        lns = wrap_cn(draw, "• " + b, f_body, cw-16)
        for i_l, ln in enumerate(lns):
            draw.text((cx + (0 if i_l == 0 else 15), y), ln, font=f_body, fill=(226, 232, 240, 242))
            y += 23
        y += 6

    y += 6
    draw.line([(cx, y), (cx + cw, y)], fill=(71, 85, 105, 200), width=2)
    y += 16
    draw.text((cx, y), "■ 图 例", font=f_sec, fill=(250, 204, 21, 255))
    y += 30

    f_lc = font_sans(16, bold=True)
    f_li = font_sans(15)

    if mode == "regional":
        # 1. Settlements
        draw.text((cx, y), "聚落与城市等级", font=f_lc, fill=(148, 163, 184, 255))
        y += 24
        for idx_s, (tier, lbl) in enumerate([("capital", "都城/核心枢纽"), ("city", "区域城市/大港"),
                                             ("town", "市镇/矿站/关口"), ("village", "早期聚落/营地")]):
            col = idx_s % 2
            row = idx_s // 2
            sx = cx + col * 225
            sy = y + row * 34
            draw_settlement(draw, sx + 16, sy + 10, tier)
            draw.text((sx + 40, sy + 1), lbl, font=f_li, fill=(241, 245, 249, 255))
        y += 72

        # 2. Land & Water Transport
        draw.text((cx, y), "陆路与海运航线", font=f_lc, fill=(148, 163, 184, 255))
        y += 24
        r_items = [
            ("sled",    "雪橇道/季节古道"),
            ("road",    "硬化干道/矿道"),
            ("rail",    "电气化干线铁路"),
            ("express", "现代快速干线"),
            ("bridge",  "跨海大桥/机场隧桥"),
            ("canal",   "门塔防冻船闸运河"),
            ("inland",  "韦尔纳内海渡轮/航道"),
            ("ocean",   "外洋与主干海运航线"),
        ]
        for rt, lbl in r_items:
            ly = y + 9
            seg = [(cx + 2, ly), (cx + 68, ly)]
            if rt == "sled":
                draw_dashed(draw, seg, (200, 120, 62, 255), 3, 10, 8, (255, 248, 231, 180), 2)
            elif rt == "road":
                draw_solid(draw, seg, (225, 55, 65, 255), 4, (255, 248, 231, 190), 2)
            elif rt == "rail":
                draw_rail(draw, seg, 5)
            elif rt == "express":
                draw_express(draw, seg, 5)
            elif rt == "bridge":
                draw_bridge_line(draw, seg, 7)
            elif rt == "canal":
                draw_canal_line(draw, seg, 7)
            elif rt == "inland":
                draw_dashed(draw, seg, (92, 225, 230, 255), 3, 10, 7)
            elif rt == "ocean":
                draw_dashed(draw, seg, (155, 246, 255, 255), 4, 14, 9, (12, 74, 110, 210), 3)
            draw.text((cx + 80, y), lbl, font=f_li, fill=(241, 245, 249, 255))
            y += 27
        y += 8

        # 3. Land Use Zones
        draw.text((cx, y), "土地利用与能源/生态分区", font=f_lc, fill=(148, 163, 184, 255))
        y += 24
        for k in ["farm", "solar", "eco"]:
            st = REG_ZONE_STYLES[k]
            draw.rounded_rectangle([cx + 4, y + 2, cx + 38, y + 18], radius=4, fill=st["fill"], outline=st["edge"], width=2)
            draw.text((cx + 48, y), st["name"], font=f_li, fill=(241, 245, 249, 255))
            y += 27
        draw.rounded_rectangle([cx + 4, y + 2, cx + 38, y + 18], radius=4, fill=(239, 68, 68, 120), outline=(220, 38, 38, 255), width=2)
        draw.text((cx + 48, y), "城市建成扩张范围", font=f_li, fill=(241, 245, 249, 255))
        y += 32

        # 4. Industries (compact 2-col)
        draw.text((cx, y), "关键产业与无油能源节点", font=f_lc, fill=(148, 163, 184, 255))
        y += 26
        ind_show = ["fish", "timber", "mining", "hydro", "propane", "solar", "nuclear", "battery", "space", "airport", "transit", "eco"]
        for i_k, k in enumerate(ind_show):
            col, row = i_k % 2, i_k // 2
            ix, iy = cx + col * 226, y + row * 32
            draw_ind_hex(draw, ix + 12, iy + 9, k, r=9)
            draw.text((ix + 30, iy + 1), IND_STYLES[k]["name"], font=font_sans(14), fill=(241, 245, 249, 255))

    else:
        # LOCAL LEGEND
        draw.text((cx, y), "城区功能区块与历史演替", font=f_lc, fill=(148, 163, 184, 255))
        y += 24
        loc_show = ["clan", "oldtown", "grid", "arcade", "farm", "yard", "ind", "propane", "port", "energy", "nuclear", "park"]
        for i_k, k in enumerate(loc_show):
            col, row = i_k % 2, i_k // 2
            ix, iy = cx + col * 226, y + row * 30
            st = LOCAL_ZONE_STYLES[k]
            draw.rounded_rectangle([ix + 2, iy + 2, ix + 28, iy + 18], radius=4, fill=st["fill"], outline=st["edge"], width=2)
            draw.text((ix + 35, iy + 1), st["name"], font=font_sans(14), fill=(241, 245, 249, 255))
        y += 6 * 30 + 12

        draw.text((cx, y), "街道、热网、轨道与桥梁", font=f_lc, fill=(148, 163, 184, 255))
        y += 24
        l_routes = [
            ("dirt",    "早期土径/伐木道"),
            ("stone",   "石砌主街/防风大道"),
            ("tram",    "城市有轨电车干线"),
            ("heat",    "区域集中供热管网(Hot-Main)"),
            ("pipe",    "离岸丙烷/合成甲烷海底管线"),
            ("rail",    "东峡电气化铁路/港铁支线"),
            ("express", "港湾快速高架干道"),
            ("airport", "艾诺瓦机场海底快线隧桥"),
            ("ferry",   "河口/内海客运与电池渡轮"),
        ]
        for rt, lbl in l_routes:
            ly = y + 9
            seg = [(cx + 2, ly), (cx + 68, ly)]
            if rt == "dirt":
                draw_dashed(draw, seg, (217, 150, 90, 255), 3, 9, 7)
            elif rt == "stone":
                draw_solid(draw, seg, (226, 232, 240, 255), 4, (30, 41, 59, 220), 2)
            elif rt == "tram":
                draw_solid(draw, seg, (56, 189, 248, 255), 5, (15, 23, 42, 230), 3)
            elif rt == "heat":
                draw_dashed(draw, seg, (251, 146, 60, 255), 5, 12, 6, (154, 52, 18, 230), 3)
            elif rt == "pipe":
                draw_dashed(draw, seg, (232, 121, 249, 255), 4, 10, 7, (88, 28, 135, 220), 2)
            elif rt == "rail":
                draw_rail(draw, seg, 5)
            elif rt == "express":
                draw_express(draw, seg, 5)
            elif rt == "airport":
                draw_bridge_line(draw, seg, 7)
            elif rt == "ferry":
                draw_dashed(draw, seg, (125, 211, 252, 255), 3, 10, 8)
            draw.text((cx + 80, y), lbl, font=f_li, fill=(241, 245, 249, 255))
            y += 27

    # Footer
    draw.line([(cx, py1 - 108), (cx + cw, py1 - 108)], fill=(71, 85, 105, 180), width=1)
    f_ft = font_sans(13)
    foot = [
        "高纬度 · 低雪线 · 西部大陆延伸至图外 · 从未开发石油",
        "第 1491–1500 年，内海中央首次填海建成机场。",
        "科瓦河两岸是最早的定居点。河道依照游戏地形绘制。",
        "SkyArc  138    /    16 米网格    /    架空历史推演",
    ]
    fy = py1 - 96
    for ln in foot:
        draw.text((cx, fy), ln, font=f_ft, fill=(148, 163, 184, 235))
        fy += 21

    return plate.convert("RGB")


# ---------------------------------------------------------------------------
# Full-Region Map Renderer (Plates 01, 03, ..., 27)
# ---------------------------------------------------------------------------

def render_regional(relief_small, router, organic_noise, plan, period):
    canvas = relief_small.copy()
    sc = VIEW_PX / MAP_N
    places = plan["places"]
    reg = period["regional"]

    # 1. Land Use & Urban Footprints
    canvas.alpha_composite(build_regional_zones(router, reg.get("land_zones", []), organic_noise))
    canvas.alpha_composite(build_regional_urban(router, reg.get("urban_zones", [])))

    # 2. Vector Layer (Water lanes, Canals, Land roads, Bridges, Period-14 Airport Runways)
    vec = Image.new("RGBA", (VIEW_PX, VIEW_PX), (0, 0, 0, 0))
    vd = ImageDraw.Draw(vec)

    # Period 14: crisp dual snow-melted runways on Aernova Island!
    if period["use_modern"]:
        for rx_world in [1586, 1612]:
            vd.line([(rx_world * sc, 1830 * sc), (rx_world * sc, 2016 * sc)],
                    fill=(30, 41, 59, 235), width=6)
            draw_dashed(vd, [(rx_world * sc, 1834 * sc), (rx_world * sc, 2012 * sc)],
                        (254, 240, 138, 255), width=2, dash=8, gap=6)

    # Water routes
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

    # Canals
    for cn in reg.get("canals", []):
        pts = [(p[0] * sc, p[1] * sc) for p in cn["points"]]
        draw_canal_line(vd, pts, width=8)

    # Land routes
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

        # If exiting off-map west (WestN / WestS), draw bold westward arrow!
        if lr["to"] in ("WestN", "WestS"):
            ex, ey = p2[0] * sc, p2[1] * sc
            vd.polygon([(ex - 10, ey), (ex + 8, ey - 8), (ex + 8, ey + 8)], fill=(250, 204, 21, 255), outline=(15, 23, 42, 255))

    # Bridges
    for br in reg.get("bridges", []):
        p1 = (places[br["from"]]["x"] * sc, places[br["from"]]["y"] * sc)
        p2 = (places[br["to"]]["x"] * sc, places[br["to"]]["y"] * sc)
        pts = [p1] + [(w[0] * sc, w[1] * sc) for w in br.get("waypoints", [])] + [p2]
        if len(pts) == 3:
            t = np.linspace(0, 1, 24)
            pts = list(zip(((1 - t) ** 2 * pts[0][0] + 2 * (1 - t) * t * pts[1][0] + t ** 2 * pts[2][0]).tolist(),
                           ((1 - t) ** 2 * pts[0][1] + 2 * (1 - t) * t * pts[1][1] + t ** 2 * pts[2][1]).tolist()))
        draw_bridge_line(vd, pts, width=8)

    canvas.alpha_composite(vec)

    # 3. Markers & Labels
    sym = Image.new("RGBA", (VIEW_PX, VIEW_PX), (0, 0, 0, 0))
    sd = ImageDraw.Draw(sym)
    placer = LabelPlacer(VIEW_PX, VIEW_PX, margin=16)

    # Draw scale card first & reserve its box
    scale_box = draw_scale_card(canvas, mode="regional")
    placer.reserve(*scale_box, pad=8)

    # Settlement markers
    prio = {"capital": 0, "city": 1, "town": 2, "village": 3}
    s_anchors = []
    for st in sorted(reg.get("settlements", []), key=lambda s: prio.get(s["tier"], 3)):
        x, y = places[st["id"]]["x"] * sc, places[st["id"]]["y"] * sc
        r = draw_settlement(sd, x, y, st["tier"])
        placer.reserve(x - r, y - r, x + r, y + r, pad=4)
        s_anchors.append((st, x, y, r))

    # Industry hex badges
    i_anchors = []
    for ind in reg.get("industries", []):
        x, y = ind["x"] * sc, ind["y"] * sc
        r = draw_ind_hex(sd, x, y, ind["cat"], r=10)
        placer.reserve(x - r, y - r, x + r, y + r, pad=4)
        i_anchors.append((ind, x, y, r))

    # Settlement labels
    for st, x, y, r in s_anchors:
        tier = st["tier"]
        if tier == "capital":
            f, fill, halo, sw = font_sans(25, True), (254, 240, 138, 255), (127, 29, 29, 255), 4
        elif tier == "city":
            f, fill, halo, sw = font_sans(21, True), (255, 255, 255, 255), (20, 30, 48, 255), 4
        elif tier == "town":
            f, fill, halo, sw = font_sans(18, True), (254, 249, 195, 255), (15, 23, 42, 245), 3
        else:
            f, fill, halo, sw = font_sans(16, False), (248, 250, 252, 255), (15, 23, 42, 235), 3
        bb = sd.textbbox((0, 0), st["name"], font=f, stroke_width=sw)
        tw, th = bb[2] - bb[0], bb[3] - bb[1]
        pdirs = [(-1, 0), (-1, -0.7), (-1, 0.7), (0, -1), (0, 1)] if x > VIEW_PX * 0.86 else None
        tx, ty, ldr = placer.place_around(x, y, tw, th, anchor_r=r, pad=6, prefer_dirs=pdirs)
        if ldr:
            lx, ly = float(np.clip(x, tx, tx + tw)), float(np.clip(y, ty, ty + th))
            sd.line([(x, y), (lx, ly)], fill=(255, 255, 255, 195), width=2)
        draw_text_halo(sd, (tx - bb[0], ty - bb[1]), st["name"], f, fill, halo, sw=sw)

    # Bridge & Canal callouts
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

    for cn in reg.get("canals", []):
        mid = cn["points"][len(cn["points"]) // 2]
        mx, my = mid[0] * sc, mid[1] * sc
        f = font_sans(15, True)
        bb = sd.textbbox((0, 0), cn["label"], font=f)
        pw, ph = (bb[2] - bb[0]) + 12, (bb[3] - bb[1]) + 8
        tx, ty, ldr = placer.place_around(mx, my, pw, ph, anchor_r=12, pad=5, prefer_dirs=[(1, 0), (-1, 0)])
        if ldr:
            sd.line([(mx, my), (tx + pw / 2, ty + ph / 2)], fill=(0, 245, 212, 220), width=2)
        sd.rounded_rectangle([tx, ty, tx + pw, ty + ph], radius=6, fill=(12, 74, 110, 232), outline=(0, 245, 212, 255), width=2)
        sd.text((tx + 6 - bb[0], ty + 4 - bb[1]), cn["label"], font=f, fill=(204, 251, 241, 255))

    # Industry pill tags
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

    # West continental corridor labels (if active)
    active_west = {lr["to"] for lr in reg.get("land_routes", []) if lr["to"] in ("WestN", "WestS")}
    for wk in active_west:
        wx, wy = places[wk]["x"] * sc + 16, places[wk]["y"] * sc - 26
        f = font_sans(15, True)
        lbl = places[wk]["name"]
        bb = sd.textbbox((0, 0), lbl, font=f)
        pw, ph = (bb[2] - bb[0]) + 12, (bb[3] - bb[1]) + 6
        if not placer._overlaps((wx, wy, wx + pw, wy + ph)):
            placer.reserve(wx, wy, wx + pw, wy + ph, pad=4)
            sd.rounded_rectangle([wx, wy, wx + pw, wy + ph], radius=5, fill=(30, 41, 59, 225), outline=(250, 204, 21, 235), width=1)
            sd.text((wx + 6 - bb[0], wy + 3 - bb[1]), lbl, font=f, fill=(254, 240, 138, 255))

    # Macro geographic labels (zero overlap!)
    for gl in plan["geo_labels"]:
        f = font_serif(max(14, int(gl["size"] * sc * 1.05)), bold=True)
        k = gl["kind"]
        if k in ("water", "ocean", "river"):
            fill, halo, sw = (186, 230, 253, 225), (12, 45, 72, 210), 3
        elif k == "mountain":
            fill, halo, sw = (254, 243, 199, 230), (50, 35, 22, 215), 3
        else:
            fill, halo, sw = (241, 245, 249, 218), (28, 38, 32, 200), 2
        bb = sd.textbbox((0, 0), gl["text"], font=f, stroke_width=sw)
        pos = placer.place_centered_if_free(gl["x"] * sc, gl["y"] * sc, bb[2] - bb[0], bb[3] - bb[1], pad=5)
        if pos is not None:
            draw_text_halo(sd, (pos[0] - bb[0], pos[1] - bb[1]), gl["text"], f, fill, halo, sw=sw)

    canvas.alpha_composite(sym)
    return compose_plate(canvas, period, period["regional_plate"], mode="regional")


# ---------------------------------------------------------------------------
# Local Estuary & City-Center Map Renderer (Plates 02, 04, ..., 28)
# ---------------------------------------------------------------------------

def build_local_base(relief_full, base_elev, water_elev, river_pts, bbox):
    """Build ultra-crisp 1860x1860 zoomed estuary base with subtle elevation contours & true river."""
    x0, y0, x1, y1 = bbox
    span = x1 - x0
    sc = VIEW_PX / span

    crop = relief_full.crop((x0, y0, x1, y1)).resize((VIEW_PX, VIEW_PX), Image.Resampling.LANCZOS)
    sub_e = base_elev[y0:y1, x0:x1]
    sub_w = water_elev[y0:y1, x0:x1]
    is_land_crop = ~(sub_e < sub_w)

    # Upsample land mask cleanly for clipping district polygons
    land_local = np.array(Image.fromarray((is_land_crop.astype(np.uint8) * 255)).resize(
        (VIEW_PX, VIEW_PX), Image.Resampling.BILINEAR)) > 128

    # Subtle elevation contour lines (25m, 60m, 140m, 280m) so terrace edge & cliffs pop!
    e_up = np.array(Image.fromarray(sub_e).resize((VIEW_PX, VIEW_PX), Image.Resampling.BILINEAR))
    contour_arr = np.zeros((VIEW_PX, VIEW_PX, 4), dtype=np.uint8)
    for lv in [28.0, 75.0, 160.0, 300.0]:
        above = e_up >= lv
        line = above & (~ndimage.binary_erosion(above, iterations=1)) & land_local
        contour_arr[line] = (235, 240, 232, 62)
    crop.alpha_composite(Image.fromarray(contour_arr))

    # Crisp true curved Kova River (river.csv) with bank shading
    rd = ImageDraw.Draw(crop)
    r_loc = [((p[0] - x0) * sc, (p[1] - y0) * sc) for p in river_pts]
    rd.line(r_loc, fill=(24, 72, 102, 235), width=20, joint="curve")
    rd.line(r_loc, fill=(56, 152, 196, 245), width=14, joint="curve")
    rd.line(r_loc, fill=(135, 212, 242, 235), width=5, joint="curve")

    # The river is its own mesh above the terrain. Exclude its banks from the land-use overlays.
    bank_mask = Image.new("L", crop.size, 0)
    ImageDraw.Draw(bank_mask).line(r_loc, fill=255, width=34, joint="curve")
    land_local &= np.asarray(bank_mask) == 0
    return crop, land_local, e_up


def render_local(local_base, land_local, e_up, river_pts, plan, period):
    x0, y0, x1, y1 = plan["meta"]["local_bbox"]
    span = x1 - x0
    sc = VIEW_PX / span
    to_l = lambda x, y: ((x - x0) * sc, (y - y0) * sc)

    canvas = local_base.copy()
    loc = period["local"]

    # 1. Land-clipped urban zones/blocks
    z_layer = Image.new("RGBA", (VIEW_PX, VIEW_PX), (0, 0, 0, 0))
    zone_labels = []
    for z in loc.get("zones", []):
        st = LOCAL_ZONE_STYLES[z["kind"]]
        poly_px = [to_l(p[0], p[1]) for p in z["poly"]]
        m_img = Image.new("L", (VIEW_PX, VIEW_PX), 0)
        ImageDraw.Draw(m_img).polygon(poly_px, fill=255)
        max_e = 95.0 if z["kind"] == "propane" else 42.0
        bm = (np.array(m_img) > 128) & land_local & (e_up <= max_e)
        if not bm.any():
            bm = (np.array(m_img) > 128) & land_local
        if not bm.any():
            continue
        # Gently round sharp rectangle corners while preserving real coast & river curves
        bm_ds = bm[::4, ::4]
        bm_ds = ndimage.binary_opening(bm_ds, iterations=2)
        bm_ds = ndimage.binary_closing(bm_ds, iterations=2)
        bm = (np.array(Image.fromarray((bm_ds.astype(np.uint8) * 255)).resize(
            (VIEW_PX, VIEW_PX), Image.Resampling.BILINEAR)) > 128) & land_local & (e_up <= max_e + 12.0)
        if not bm.any():
            continue
        edge = bm & (~ndimage.binary_erosion(bm, iterations=3))
        arr = np.zeros((VIEW_PX, VIEW_PX, 4), dtype=np.uint8)
        arr[bm] = st["fill"]
        arr[edge] = st["edge"]
        z_layer.alpha_composite(Image.fromarray(arr))
        detail(z_layer,bm,z,int(period["id"]),to_l)
        ys, xs = np.where(bm)
        zone_labels.append((z["label"], float(xs.mean()), float(ys.mean()), st["edge"]))
    canvas.alpha_composite(z_layer)

    # 2. Vector infrastructure layer (Ferries, Streets, Trams, Heat-Mains, Pipelines, Rail, Bridges)
    vec = Image.new("RGBA", (VIEW_PX, VIEW_PX), (0, 0, 0, 0))
    vd = ImageDraw.Draw(vec)

    for fr in loc.get("ferries", []):
        pts = [to_l(p[0], p[1]) for p in fr["pts"]]
        draw_dashed(vd, pts, (125, 211, 252, 235), width=5, dash=18, gap=12, halo=(12, 74, 110, 170), halo_extra=3)
        draw_chevrons(vd, pts, (224, 242, 254, 235), spacing=150, size=8)

    p_order = {"dirt": 0, "stone": 1, "road": 2, "pipe": 3, "heat": 4, "tram": 5, "rail": 6, "express": 7, "airport": 8}
    for pa in sorted(loc.get("paths", []), key=lambda p: p_order.get(p["type"], 0)):
        pts = [to_l(p[0], p[1]) for p in pa["pts"]]
        pt = pa["type"]
        if pt == "dirt":
            draw_dashed(vd, pts, (217, 150, 90, 240), width=5, dash=14, gap=10, halo=(45, 28, 12, 160), halo_extra=3)
        elif pt == "stone":
            draw_solid(vd, pts, (235, 240, 245, 245), width=7, halo=(30, 41, 59, 210), halo_extra=4)
        elif pt == "road":
            draw_solid(vd, pts, (248, 250, 252, 250), width=8, halo=(30, 41, 59, 225), halo_extra=4)
        elif pt == "tram":
            draw_solid(vd, pts, (56, 189, 248, 255), width=9, halo=(15, 23, 42, 235), halo_extra=5)
            draw_dashed(vd, pts, (240, 249, 255, 245), width=3, dash=14, gap=12)
        elif pt == "heat":
            draw_dashed(vd, pts, (251, 146, 60, 255), width=7, dash=18, gap=9, halo=(124, 45, 18, 230), halo_extra=4)
        elif pt == "pipe":
            draw_dashed(vd, pts, (232, 121, 249, 255), width=6, dash=14, gap=9, halo=(74, 4, 78, 220), halo_extra=4)
        elif pt == "rail":
            draw_rail(vd, pts, width=8)
            if pa.get('tunnel'):
                draw_dashed(vd, pts[:4], (242, 224, 182, 255), width=4, dash=9, gap=8)
        elif pt == "express":
            draw_express(vd, pts, width=9)
        elif pt == "airport":
            draw_bridge_line(vd, pts, width=11)

    # Bridges across Kova River / Oktok Channel
    bridge_anchors = []
    for br in loc.get("bridges", []):
        pts = [to_l(p[0], p[1]) for p in br["pts"]]
        st = br["style"]
        if st == "wood":
            draw_solid(vd, pts, (217, 145, 72, 255), width=12, halo=(68, 35, 12, 245), halo_extra=5)
        elif st == "stone":
            draw_solid(vd, pts, (226, 232, 240, 255), width=13, halo=(30, 41, 59, 250), halo_extra=6)
        elif st == "tram":
            draw_solid(vd, pts, (56, 189, 248, 255), width=14, halo=(15, 23, 42, 250), halo_extra=6)
        elif st == "rail":
            draw_rail(vd, pts, width=12)
        elif st == "lift":
            draw_solid(vd, pts, (250, 204, 21, 255), width=13, halo=(15, 23, 42, 250), halo_extra=6)
        elif st == "express":
            draw_express(vd, pts, width=14)
        elif st == "ped":
            draw_solid(vd, pts, (52, 211, 153, 255), width=13, halo=(6, 78, 59, 250), halo_extra=6)
        mx = (pts[0][0] + pts[-1][0]) * 0.5
        my = (pts[0][1] + pts[-1][1]) * 0.5
        bridge_anchors.append((br["label"], mx, my))

    canvas.alpha_composite(vec)

    # 3. Markers & Collision-Free Local Labels
    sym = Image.new("RGBA", (VIEW_PX, VIEW_PX), (0, 0, 0, 0))
    sd = ImageDraw.Draw(sym)
    placer = LabelPlacer(VIEW_PX, VIEW_PX, margin=18)

    scale_box = draw_scale_card(canvas, mode="local", local_span_px=span)
    placer.reserve(*scale_box, pad=8)

    # Reserve bridge locations & draw facility markers
    m_anchors = []
    for mk in loc.get("markers", []):
        mx, my = to_l(mk["x"], mk["y"])
        col = LOCAL_MARKER_COLORS.get(mk["kind"], (250, 204, 21, 245))
        r = 12
        sd.ellipse([mx - r - 2, my - r - 2, mx + r + 2, my + r + 2], fill=(15, 23, 42, 230))
        sd.ellipse([mx - r, my - r, mx + r, my + r], fill=col, outline=(255, 255, 255, 255), width=3)
        placer.reserve(mx - r, my - r, mx + r, my + r, pad=5)
        m_anchors.append((mk["label"], mx, my, r, col))

    for lbl, mx, my in bridge_anchors:
        placer.reserve(mx - 12, my - 12, mx + 12, my + 12, pad=4)

    # Priority 1: Bridge labels (amber pills)
    for lbl, mx, my in bridge_anchors:
        f = font_sans(17, True)
        bb = sd.textbbox((0, 0), lbl, font=f)
        pw, ph = (bb[2] - bb[0]) + 14, (bb[3] - bb[1]) + 8
        tx, ty, ldr = placer.place_around(mx, my, pw, ph, anchor_r=14, pad=6, prefer_dirs=[(0, -1), (0, 1), (1, -0.7), (-1, 0.7)])
        lx, ly = float(np.clip(mx, tx, tx + pw)), float(np.clip(my, ty, ty + ph))
        sd.line([(mx, my), (lx, ly)], fill=(250, 204, 21, 230), width=2)
        sd.rounded_rectangle([tx, ty, tx + pw, ty + ph], radius=6, fill=(15, 23, 42, 235), outline=(250, 204, 21, 255), width=2)
        sd.text((tx + 7 - bb[0], ty + 4 - bb[1]), lbl, font=f, fill=(254, 240, 138, 255))

    # Priority 2: Facility marker labels
    for lbl, mx, my, r, col in m_anchors:
        f = font_sans(18, True)
        bb = sd.textbbox((0, 0), lbl, font=f)
        pw, ph = (bb[2] - bb[0]) + 14, (bb[3] - bb[1]) + 8
        tx, ty, ldr = placer.place_around(mx, my, pw, ph, anchor_r=r, pad=6)
        if ldr:
            sd.line([(mx, my), (float(np.clip(mx, tx, tx + pw)), float(np.clip(my, ty, ty + ph)))], fill=(255, 255, 255, 220), width=2)
        sd.rounded_rectangle([tx, ty, tx + pw, ty + ph], radius=6, fill=(20, 30, 48, 232), outline=col, width=2)
        sd.text((tx + 7 - bb[0], ty + 4 - bb[1]), lbl, font=f, fill=(248, 250, 252, 255))

    # Priority 3: Zone / District labels
    for lbl, zx, zy, edge_col in zone_labels:
        f = font_sans(21, True)
        bb = sd.textbbox((0, 0), lbl, font=f, stroke_width=4)
        tw, th = bb[2] - bb[0], bb[3] - bb[1]
        pos = placer.place_centered_if_free(zx, zy, tw, th, pad=6)
        if pos is None:
            tx, ty, ldr = placer.place_around(zx, zy, tw, th, anchor_r=14, pad=6)
            if ldr:
                sd.line([(zx, zy), (tx + tw / 2, ty + th / 2)], fill=edge_col, width=2)
            pos = (tx, ty)
        draw_text_halo(sd, (pos[0] - bb[0], pos[1] - bb[1]), lbl, f, (255, 255, 255, 255), (15, 23, 42, 245), sw=4)

    # Local fixed micro-geography water/landform annotations
    local_geo = [
        ("Kova 科瓦河", 1712, 1380, "river", 20),
        ("Velnar 韦尔纳内海",      1512, 1255, "water", 24),
        ("Oktok 奥克托克屿",       1538, 1472, "land",  18),
        ("东峡山坡",               1818, 1300, "land",  20),
        ("南深水航槽",             1542, 1545, "water", 20),
    ]
    era = int(period['id'])
    if era >= 2:
        local_geo.extend([("Nora 集市街",1660,1342,"land",17),("Sora 船坞路" if era<=3 else "Sora 工厂路" if era<=10 else "Sora 滨河步道",1660,1426,"land",17)])
    if era >= 5:
        local_geo.extend([("Nord 电车大道",1688,1261,"land",17),("Vesta 港路",1636,1471,"land",17)])
    if era >= 6:
        local_geo.append(("东峡铁路隧道",1802,1340,"land",18))
        local_geo.append(("南站街",1660,1450,"land",17))
    for txt, gx, gy, kind, sz in local_geo:
        f = font_serif(sz, bold=True)
        fill = (186, 230, 253, 235) if kind in ("water", "river") else (226, 232, 240, 210)
        halo = (12, 45, 72, 225) if kind in ("water", "river") else (25, 35, 28, 210)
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

    print("Loading north138/{base, modern, water, river.csv}...")
    base = np.fromfile(BASE_PATH, dtype="<f4").reshape((MAP_N, MAP_N))
    modern = np.fromfile(MODERN_PATH, dtype="<f4").reshape((MAP_N, MAP_N))
    water = np.fromfile(WATER_PATH, dtype="<f4").reshape((MAP_N, MAP_N))
    river_pts = []
    with open(RIVER_CSV, "r", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            river_pts.append((1536.0 + float(row["x"]) / 16.0, 1536.0 + float(row["z"]) / 16.0))
    river_pts = np.array(river_pts)

    print("Rendering subarctic base relief (no airport) and modern relief (Period 14 airport)...")
    relief_base_full = render_subarctic_relief(base, water, river_pts)
    relief_base_small = relief_base_full.resize((VIEW_PX, VIEW_PX), Image.Resampling.LANCZOS)

    relief_mod_full = render_subarctic_relief(modern, water, river_pts)
    relief_mod_small = relief_mod_full.resize((VIEW_PX, VIEW_PX), Image.Resampling.LANCZOS)

    print("Building local Kova estuary high-res base...")
    local_base, land_local, e_up = build_local_base(
        relief_base_full, base, water, river_pts, plan["meta"]["local_bbox"]
    )

    print("Building terrain-aware land/water routers...")
    router_base = TerrainRouter(base, water)
    router_modern = TerrainRouter(modern, water)
    organic_noise = make_organic_noise(router_base.h, router_base.w)

    for p in plan["periods"]:
        use_mod = p["use_modern"]
        rel_sm = relief_mod_small if use_mod else relief_base_small
        rtr = router_modern if use_mod else router_base

        reg_out = PLATES_DIR / f"{p['regional_plate']}.png"
        loc_out = PLATES_DIR / f"{p['local_plate']}.png"
        print(f"Period {p['id']} ({p['years']}): rendering plates {p['regional_plate']}.png (regional) & {p['local_plate']}.png (local)...")

        if not os.environ.get("LOCAL_PLATES_ONLY"):
            reg_plate = render_regional(rel_sm, rtr, organic_noise, plan, p)
            reg_plate.save(reg_out, format="PNG", compress_level=4)

        loc_plate = render_local(local_base, land_local, e_up, river_pts, plan, p)
        loc_plate.save(loc_out, format="PNG", compress_level=4)

    print("All 28 plates rendered successfully!")


if __name__ == "__main__":
    main()
