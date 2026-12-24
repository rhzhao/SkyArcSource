#!/usr/bin/env python3
"""Render 28 plates (plates/29.png … 56.png) for World 143 from plan.json + ../base data.

Period n → plate 27+2n (regional, odd) and 28+2n (Kova estuary, even).
Periods 01–13 use ../base/base (no airport island); period 14 uses ../base/modern.
Dependencies: numpy + Pillow only.   Usage: python3 draw.py [period ...]
"""
import json, math, sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = Path(__file__).resolve().parent
BASE = HERE.parent / "base"
OUT = HERE / "plates"
N = 3073
VIEW = 1860
PAD_L, PAD_T, GAP, PANEL_W, PAD_R, PAD_B = 36, 112, 30, 580, 30, 36
PLATE_W = PAD_L + VIEW + GAP + PANEL_W + PAD_R
PLATE_H = PAD_T + VIEW + PAD_B

# ------------------------------------------------------------------ fonts / text
def font(size, bold=False):
    for p, idx in (("/System/Library/Fonts/Hiragino Sans GB.ttc", 2 if bold else 0),
                   ("/System/Library/Fonts/STHeiti Medium.ttc", 0)):
        try:
            return ImageFont.truetype(p, size=size, index=idx)
        except Exception:
            pass
    return ImageFont.load_default()

def serif(size):
    try:
        return ImageFont.truetype("/System/Library/Fonts/Supplemental/Songti.ttc", size=size, index=1)
    except Exception:
        return font(size, True)

NO_START = set("。，、；：！？）】”’·）")
def wrap(d, text, f, maxw):
    lines, cur = [], ""
    for ch in text:
        if d.textlength(cur + ch, font=f) <= maxw or (ch in NO_START and cur):
            cur += ch
        else:
            lines.append(cur); cur = ch
    if cur:
        lines.append(cur)
    return lines

def halo_text(d, xy, t, f, fill, halo, sw=3):
    d.text(xy, t, font=f, fill=fill, stroke_width=sw, stroke_fill=halo)

# ------------------------------------------------------------------ relief
def relief_rgb(e, w, cell_m, light_boost=1.0):
    land = e >= w
    lake = (~land) & (w >= 0.5)
    sea = (~land) & (w < 0.5)
    gy, gx = np.gradient(e, cell_m)
    # NW light
    shade = 0.78 + (-gx * 0.62 - gy * 0.62) * 1.25 * light_boost
    shade = np.clip(shade, 0.5, 1.22)
    stops = [(-1, (176, 200, 150)), (40, (176, 200, 150)), (150, (148, 178, 126)), (400, (118, 146, 104)),
             (700, (132, 140, 112)), (880, (176, 172, 152)), (1000, (236, 240, 244)), (4000, (250, 252, 255))]
    xs = np.array([s[0] for s in stops], float)
    rgb = np.zeros(e.shape + (3,), np.float32)
    for c in range(3):
        rgb[..., c] = np.interp(e, xs, np.array([s[1][c] for s in stops], float))
    rgb *= shade[..., None]
    depth = np.clip(-e / 260.0, 0, 1)[..., None]
    sea_col = np.array([128, 188, 222]) * (1 - depth) + np.array([28, 70, 128]) * depth
    rgb = np.where(sea[..., None], sea_col, rgb)
    rgb = np.where(lake[..., None], np.array([92, 160, 214]), rgb)
    return np.clip(rgb, 0, 255).astype(np.uint8), land

def coast_line(land):
    edge = land & ~(np.roll(land, 1, 0) & np.roll(land, -1, 0) & np.roll(land, 1, 1) & np.roll(land, -1, 1))
    return edge

# ------------------------------------------------------------------ drawing helpers
def polyline_len(pts):
    return sum(math.dist(pts[i], pts[i + 1]) for i in range(len(pts) - 1))

def dashed(d, pts, fill, width, dash=14, gap=9):
    if len(pts) < 2:
        return
    on, rem = True, dash
    for i in range(len(pts) - 1):
        (x0, y0), (x1, y1) = pts[i], pts[i + 1]
        seg = math.dist((x0, y0), (x1, y1)); t = 0.0
        while seg > 0 and t < seg:
            step = min(rem, seg - t)
            if on:
                a = t / seg; b = (t + step) / seg
                d.line([(x0 + (x1 - x0) * a, y0 + (y1 - y0) * a), (x0 + (x1 - x0) * b, y0 + (y1 - y0) * b)], fill=fill, width=width)
            t += step; rem -= step
            if rem <= 1e-6:
                on = not on; rem = dash if on else gap

def solid(d, pts, fill, width):
    if len(pts) >= 2:
        d.line(pts, fill=fill, width=width, joint="curve")
        r = width / 2
        for x, y in (pts[0], pts[-1]):
            d.ellipse([x - r, y - r, x + r, y + r], fill=fill)

def rail(d, pts, width):
    solid(d, pts, (25, 25, 30, 255), width + 4)
    solid(d, pts, (250, 250, 250, 255), width)
    dashed(d, pts, (25, 25, 30, 255), width, dash=12, gap=12)

class Placer:
    def __init__(self, w, h, margin=14):
        self.w, self.h, self.m, self.boxes = w, h, margin, []
    def reserve(self, b, pad=3):
        self.boxes.append((b[0] - pad, b[1] - pad, b[2] + pad, b[3] + pad))
    def free(self, b):
        if b[0] < self.m or b[1] < self.m or b[2] > self.w - self.m or b[3] > self.h - self.m:
            return False
        return all(b[2] <= q[0] or b[0] >= q[2] or b[3] <= q[1] or b[1] >= q[3] for q in self.boxes)
    def around(self, ax, ay, w, h, r=10):
        dirs = [(1, 0), (-1, 0), (0, -1), (0, 1), (1, -1), (-1, -1), (1, 1), (-1, 1)]
        for mult in (1, 1.8, 2.8, 4.0, 5.5, 7.5):
            dist = r + 6 * mult + (14 * mult if mult > 1 else 0)
            for dx, dy in dirs:
                n = math.hypot(dx, dy); ux, uy = dx / n, dy / n
                cx, cy = ax + ux * dist, ay + uy * dist
                x0 = cx if ux > 0.3 else (cx - w if ux < -0.3 else cx - w / 2)
                y0 = cy if uy > 0.3 else (cy - h if uy < -0.3 else cy - h / 2)
                b = (x0, y0, x0 + w, y0 + h)
                if self.free(b):
                    self.reserve(b); return x0, y0, mult > 1
        return None
    def centered(self, cx, cy, w, h):
        for dx, dy in [(0, 0), (0, -26), (0, 26), (40, 0), (-40, 0), (0, -52), (0, 52), (60, -30), (-60, 30)]:
            b = (cx + dx - w / 2, cy + dy - h / 2, cx + dx + w / 2, cy + dy + h / 2)
            if self.free(b):
                self.reserve(b); return b[0], b[1]
        return None

def pill(d, placer, ax, ay, text, f, bg, bd, fg=(255, 255, 255, 255), r=10, leader_col=None):
    bb = d.textbbox((0, 0), text, font=f)
    w, h = bb[2] - bb[0] + 12, bb[3] - bb[1] + 8
    pos = placer.around(ax, ay, w, h, r)
    if pos is None:
        return
    x0, y0, lead = pos
    if lead:
        d.line([(ax, ay), (min(max(ax, x0), x0 + w), min(max(ay, y0), y0 + h))], fill=leader_col or bd, width=2)
    d.rounded_rectangle([x0, y0, x0 + w, y0 + h], radius=6, fill=bg, outline=bd, width=2)
    d.text((x0 + 6 - bb[0], y0 + 4 - bb[1]), text, font=f, fill=fg)

def active(f, n):
    return f["p"][0] <= n <= f["p"][1]
def is_new(f, n):
    return f["p"][0] == n and n > 1
def just_removed(f, n):
    return f["p"][1] == n - 1

def tier_at(pl, n):
    t = None
    for k in sorted(pl["tiers"], key=int):
        if int(k) <= n:
            t = pl["tiers"][k]
    return t

# ------------------------------------------------------------------ styles
R_LINE = {
 "trail":  ("夏径 / 雪橇道", (150, 92, 44, 255), 3),
 "canoe":  ("舟筏水路", (40, 150, 190, 255), 3),
 "road":   ("车道 / 公路", (196, 52, 44, 255), 4),
 "rail":   ("铁路", None, 5),
 "highway": ("高速公路", (240, 160, 20, 255), 6),
 "sea":    ("海上航线", (30, 90, 190, 255), 3),
 "ferry":  ("渡轮", (0, 130, 130, 255), 4),
 "trainferry": ("列车轮渡", (0, 100, 100, 255), 5),
 "bridge": ("大桥", (255, 214, 0, 255), 9),
 "power":  ("输电走廊", (130, 60, 200, 255), 3),
 "pipe":   ("输气管", (210, 40, 160, 255), 3),
}
R_ZONE = {
 "farm": ((222, 184, 70, 70), (170, 120, 20, 200), "农田 / 牧场"),
 "forest": ((40, 110, 50, 70), (20, 80, 30, 200), "伐木林场"),
 "fallow": ((160, 150, 140, 90), (110, 100, 90, 220), "撂荒地"),
 "solar": ((60, 170, 240, 95), (10, 120, 200, 230), "夏季光伏"),
 "reserve": ((40, 200, 150, 45), (10, 150, 110, 230), "保护区"),
 "industry": ((120, 90, 160, 90), (90, 50, 140, 230), "能源工业区"),
 "space": ((230, 80, 60, 90), (190, 40, 30, 230), "航天港"),
 "urban": ((210, 70, 60, 120), (160, 40, 30, 220), "建成区"),
 "resort": ((255, 120, 180, 110), (200, 50, 120, 230), "度假区"),
 "airport": ((70, 70, 80, 170), (250, 250, 250, 255), "机场岛"),
}
ICON_COL = {
 "fish": (14, 116, 144), "peat": (120, 80, 40), "fur": (140, 90, 50), "mine": (120, 70, 30), "mill": (60, 120, 160),
 "coal": (40, 40, 40), "gas": (200, 60, 150), "hydro": (30, 120, 220), "rail": (60, 60, 60), "war": (180, 20, 20),
 "nuclear": (230, 170, 0), "methane": (120, 60, 200), "lithium": (0, 160, 140), "space": (220, 60, 40),
 "battery": (20, 150, 70), "uranium": (160, 140, 0), "tour": (230, 80, 140),
}
L_ZONE = {
 "marsh": ((90, 150, 120, 150), (40, 100, 80, 230), "沼泽 / 泥炭地"),
 "meadow": ((170, 200, 110, 140), (110, 150, 50, 230), "草场"),
 "parade": ((200, 180, 120, 150), (150, 120, 60, 230), "练兵 / 赛马场"),
 "yard": ((110, 110, 120, 170), (50, 50, 60, 240), "铁路货场"),
 "park": ((90, 190, 90, 150), (30, 130, 40, 240), "公园绿地"),
 "lake": ((70, 150, 215, 245), (230, 240, 210, 255), "中央湖"),
 "hut": ((170, 120, 70, 190), (110, 70, 30, 250), "早期屋舍"),
 "farm": ((225, 190, 80, 120), (170, 130, 20, 220), "农田"),
 "fallow": ((150, 140, 130, 120), (100, 90, 80, 220), "撂荒地"),
 "ruin": ((120, 100, 90, 150), (60, 40, 30, 240), "废墟 / 焚毁"),
 "oldtown": ((190, 90, 60, 170), (130, 50, 30, 250), "老城"),
 "heritage": ((200, 120, 60, 170), (140, 70, 20, 250), "历史街区（保留）"),
 "dock": ((60, 110, 160, 160), (20, 60, 110, 240), "船坞 / 码头"),
 "port": ((60, 110, 160, 160), (20, 60, 110, 240), "港区"),
 "res": ((230, 150, 110, 140), (170, 90, 60, 230), "住宅街区"),
 "industry": ((140, 100, 170, 150), (90, 50, 130, 240), "工厂 / 储罐"),
 "cbd": ((220, 60, 80, 170), (150, 20, 40, 250), "中心商务 / 黄金地段"),
 "newd": ((250, 200, 120, 170), (190, 120, 30, 250), "整齐新区"),
 "resort": ((255, 130, 190, 160), (200, 50, 120, 250), "度假屋 / 酒店"),
}
L_LINE = {
 "path": ("土径", (160, 105, 50, 255), 4),
 "road": ("街道 / 主干道", (255, 255, 255, 255), 7),
 "ring": ("环路（原城墙）", (255, 236, 170, 255), 8),
 "rail": ("铁路", None, 6),
 "tram": ("有轨电车", (40, 140, 230, 255), 6),
 "metro": ("地铁（地下）", (190, 40, 120, 255), 5),
 "heat": ("核能供热干管", (240, 120, 30, 255), 4),
 "expressway": ("快速路 / 大桥", (240, 150, 30, 255), 11),
 "dam": ("潮闸坝", (70, 70, 80, 255), 16),
 "ramp": ("出口匝道", (240, 150, 30, 255), 8),
 "ringroad": ("环岛路", (240, 150, 30, 255), 7),
 "ferry": ("渡船", (30, 110, 200, 255), 4),
}
BR_COL = {"wood": (160, 100, 40), "stone": (225, 225, 230), "rail": (40, 40, 40), "tram": (40, 140, 230),
          "lift": (250, 200, 20), "ped": (40, 200, 140)}
MK_COL = {"fire": (240, 90, 20), "weir": (40, 120, 160), "seal": (90, 90, 120), "market": (240, 180, 0), "mill": (60, 130, 180),
          "granary": (150, 100, 50), "light": (255, 230, 60), "hall": (200, 40, 40), "gas": (200, 60, 150),
          "station": (40, 40, 40), "power": (30, 120, 220), "war": (180, 20, 20), "plan": (90, 90, 200),
          "dam": (70, 70, 80), "heat": (240, 120, 30), "tower": (220, 60, 80), "museum": (120, 60, 200),
          "wheel": (255, 80, 160), "pier": (30, 110, 200), "beach": (250, 210, 120)}

def draw_line_style(d, kind, pts, styles, new=False, ghost=False):
    name, col, w = styles[kind]
    if ghost:
        dashed(d, pts, (200, 30, 30, 230), 3, dash=10, gap=8)
        return
    if new:
        solid(d, pts, (255, 238, 60, 120), w + 14)
    if kind == "rail":
        rail(d, pts, w)
    elif kind in ("trail", "path", "canoe", "sea", "ferry", "trainferry", "power", "pipe", "metro", "heat"):
        if kind in ("ferry", "trainferry", "sea"):
            dashed(d, pts, (255, 255, 255, 170), w + 3, dash=16, gap=10)
        dashed(d, pts, col, w, dash=16 if kind != "canoe" else 6, gap=9 if kind != "canoe" else 7)
    else:
        solid(d, pts, (30, 30, 40, 230), w + 5)
        solid(d, pts, col, w)

# ------------------------------------------------------------------ plate composition
def compose(map_img, plan, per, mode, legend):
    n = per["n"]
    num = per["plate_regional"] if mode == "R" else per["plate_local"]
    plate = Image.new("RGB", (PLATE_W, PLATE_H), (244, 240, 230))
    d = ImageDraw.Draw(plate)
    scope = "全境" if mode == "R" else "Kova 河口城区（科维克）"
    title = f"图 {num}　第 {n:02d} 期　{per['time']}　{per['title']}　·　{scope}"
    d.rectangle([0, 0, PLATE_W, 92], fill=(32, 44, 60))
    d.text((PAD_L, 22), title, font=font(46, True), fill=(255, 244, 200))
    sub = "Velnar 韦尔纳 · 以「XXX年前」计 · " + ("01–13 期底图无机场岛" if n < 14 else "本期使用现代地形（含艾诺瓦机场岛）")
    d.text((PLATE_W - PAD_R - d.textlength(sub, font=font(20)), 60), sub, font=font(20), fill=(200, 210, 220))
    plate.paste(map_img.convert("RGB"), (PAD_L, PAD_T))
    d.rectangle([PAD_L - 2, PAD_T - 2, PAD_L + VIEW + 1, PAD_T + VIEW + 1], outline=(40, 40, 40), width=3)
    # plate number badge inside the map
    md = ImageDraw.Draw(plate)
    md.rounded_rectangle([PAD_L + 14, PAD_T + 14, PAD_L + 150, PAD_T + 84], radius=10, fill=(32, 44, 60), outline=(255, 214, 0), width=3)
    md.text((PAD_L + 30, PAD_T + 20), f"{num}", font=font(48, True), fill=(255, 230, 120))
    md.text((PAD_L + 98, PAD_T + 26), f"{n:02d}期", font=font(20, True), fill=(220, 230, 240))
    # panel
    x0 = PAD_L + VIEW + GAP; y = PAD_T; pw = PANEL_W
    def head(t):
        nonlocal y
        d.rectangle([x0, y, x0 + pw, y + 40], fill=(32, 44, 60))
        d.text((x0 + 12, y + 6), t, font=font(24, True), fill=(255, 240, 190)); y += 50
    def bullets(items, col=(30, 30, 30), mark="•"):
        nonlocal y
        f = font(21)
        for it in items:
            lines = wrap(d, it, f, pw - 40)
            d.text((x0 + 8, y), mark, font=f, fill=col)
            for ln in lines:
                d.text((x0 + 30, y), ln, font=f, fill=col); y += 29
            y += 5
        y += 6
    head("本期要点")
    bullets(per["regional_notes"] if mode == "R" else per["local_notes"])
    if mode == "L":
        head("道路：沿用")
        bullets(per["kept"], (20, 90, 40), "○")
        head("道路 / 设施：拆除或废弃")
        bullets(per["removed"], (170, 30, 30), "×")
    head("图例")
    f = font(19)
    for kind, label, sample in legend:
        if y > PAD_T + VIEW - 30:
            break
        sx, sy = x0 + 10, y + 12
        if kind == "line":
            dd = ImageDraw.Draw(plate, "RGBA")
            draw_line_style(dd, sample[0], [(sx, sy), (sx + 60, sy)], sample[1], new=sample[2] if len(sample) > 2 else False,
                            ghost=sample[3] if len(sample) > 3 else False)
        elif kind == "zone":
            dd = ImageDraw.Draw(plate, "RGBA")
            dd.rectangle([sx, sy - 9, sx + 60, sy + 9], fill=sample[0], outline=sample[1], width=3)
        elif kind == "dot":
            dd = ImageDraw.Draw(plate, "RGBA")
            dd.ellipse([sx + 22, sy - 9, sx + 40, sy + 9], fill=sample, outline=(255, 255, 255), width=2)
        elif kind == "settle":
            dd = ImageDraw.Draw(plate, "RGBA")
            settlement(dd, sx + 30, sy, sample)
        d.text((x0 + 84, y), label, font=f, fill=(30, 30, 30)); y += 30
    return plate, num

def settlement(d, x, y, tier):
    if tier == "capital":
        d.ellipse([x - 15, y - 15, x + 15, y + 15], fill=(180, 20, 30), outline=(255, 255, 255), width=3)
        d.ellipse([x - 6, y - 6, x + 6, y + 6], fill=(255, 220, 0)); return 15
    if tier == "city":
        d.rectangle([x - 11, y - 11, x + 11, y + 11], fill=(200, 40, 40), outline=(255, 255, 255), width=3); return 11
    if tier == "town":
        d.ellipse([x - 9, y - 9, x + 9, y + 9], fill=(230, 90, 40), outline=(255, 255, 255), width=3); return 9
    if tier == "village":
        d.ellipse([x - 7, y - 7, x + 7, y + 7], fill=(250, 170, 40), outline=(40, 40, 40), width=2); return 7
    if tier == "hamlet":
        d.ellipse([x - 5, y - 5, x + 5, y + 5], fill=(255, 240, 180), outline=(40, 40, 40), width=2); return 5
    if tier == "airport":
        d.rectangle([x - 12, y - 12, x + 12, y + 12], fill=(40, 40, 50), outline=(255, 255, 255), width=3)
        d.line([(x - 8, y), (x + 8, y)], fill=(255, 255, 255), width=3); d.line([(x, y - 8), (x, y + 8)], fill=(255, 255, 255), width=3)
        return 12
    if tier == "none":
        d.line([(x - 7, y - 7), (x + 7, y + 7)], fill=(90, 90, 90), width=4); d.line([(x - 7, y + 7), (x + 7, y - 7)], fill=(90, 90, 90), width=4)
        return 7
    return 0

def scale_bar(d, x, y, px_per_m, km, label_extra=""):
    L = km * 1000 * px_per_m
    d.rectangle([x - 10, y - 34, x + L + 70, y + 26], fill=(255, 255, 255, 215), outline=(40, 40, 40, 255))
    for i in range(4):
        d.rectangle([x + L * i / 4, y, x + L * (i + 1) / 4, y + 10], fill=(30, 30, 30) if i % 2 == 0 else (255, 255, 255), outline=(30, 30, 30))
    d.text((x, y - 28), f"0", font=font(17), fill=(20, 20, 20))
    d.text((x + L - 10, y - 28), f"{km} km", font=font(17, True), fill=(20, 20, 20))
    # north arrow
    ax = x + L + 45
    d.polygon([(ax, y - 30), (ax - 10, y + 6), (ax, y), (ax + 10, y + 6)], fill=(20, 20, 20))
    d.text((ax - 6, y + 6), "北", font=font(15, True), fill=(20, 20, 20))

# ------------------------------------------------------------------ regional
def render_regional(plan, per, relief_small):
    n = per["n"]; sc = VIEW / N
    T = lambda p: (p[0] * sc, p[1] * sc)
    img = relief_small.copy().convert("RGBA")
    ov = Image.new("RGBA", img.size, (0, 0, 0, 0)); d = ImageDraw.Draw(ov)
    nat = plan["nature"]
    for lk in nat["lakes"]:
        d.polygon([T(p) for p in lk["poly"]], fill=(92, 160, 214, 255), outline=(40, 100, 160, 255))
    for rv in nat["rivers"]:
        solid(d, [T(p) for p in rv["pts"]], (60, 130, 200, 255), 4)
    solid(d, [T(p) for p in plan["river"]], (60, 130, 200, 255), 4)
    used_zone, used_line = set(), set()
    for z in plan["regional"]["zones"]:
        if active(z, n):
            fill, edge, _ = R_ZONE[z["kind"]]
            d.polygon([T(p) for p in z["poly"]], fill=fill, outline=edge, width=3)
            used_zone.add(z["kind"])
    img.alpha_composite(ov)
    vec = Image.new("RGBA", img.size, (0, 0, 0, 0)); vd = ImageDraw.Draw(vec)
    order = ["power", "pipe", "sea", "canoe", "ferry", "trainferry", "trail", "road", "rail", "highway", "bridge"]
    lines = plan["regional"]["lines"]
    ghosts = 0
    for k in order:
        for ln in lines:
            if ln["kind"] != k:
                continue
            pts = [T(p) for p in ln["pts"]]
            if active(ln, n):
                draw_line_style(vd, k, pts, R_LINE, new=is_new(ln, n)); used_line.add(k)
            elif just_removed(ln, n):
                # suppress ghost if an active line of higher class replaces same corridor endpoints
                draw_line_style(vd, k, pts, R_LINE, ghost=True); ghosts += 1
    img.alpha_composite(vec)
    sym = Image.new("RGBA", img.size, (0, 0, 0, 0)); sd = ImageDraw.Draw(sym)
    pl = Placer(VIEW, VIEW)
    pl.reserve((0, 0, 170, 100))
    pl.reserve((20, VIEW - 90, 330, VIEW - 10))
    scale_bar(sd, 40, VIEW - 50, VIEW / (N * 16), 5)
    anchors = []
    prio = {"capital": 0, "airport": 1, "city": 2, "town": 3, "village": 4, "hamlet": 5, "none": 6}
    places = plan["places"]
    entries = []
    for k, p in places.items():
        t = tier_at(p, n)
        if k in ("WestN", "WestS"):
            continue
        if t is None:
            continue
        if t == "none":
            # only show as abandoned in the period it fell (and while still none)
            pass
        entries.append((prio.get(t, 9), k, p, t))
    entries.sort()
    for _, k, p, t in entries:
        x, y = T((p["x"], p["y"]))
        r = settlement(sd, x, y, t)
        pl.reserve((x - r, y - r, x + r, y + r), 3)
        anchors.append((k, p, t, x, y, r))
    # west exits
    for k in ("WestN", "WestS"):
        if any(active(ln, n) and (ln["pts"][-1] == [places[k]["x"], places[k]["y"]] or ln["pts"][0] == [places[k]["x"], places[k]["y"]]) for ln in lines):
            x, y = T((places[k]["x"], places[k]["y"]))
            sd.polygon([(x + 2, y), (x + 22, y - 12), (x + 22, y + 12)], fill=(255, 214, 0), outline=(20, 20, 20))
            pill(sd, pl, x + 26, y, places[k]["name"], font(17, True), (32, 44, 60, 230), (255, 214, 0), (255, 240, 190), r=4)
    for k, p, t, x, y, r in anchors:
        name = p["name"] + ("（废弃）" if t == "none" else "")
        f = font({"capital": 28, "city": 23, "town": 20, "village": 18, "hamlet": 16, "airport": 22}.get(t, 16), t in ("capital", "city", "town", "airport"))
        bb = sd.textbbox((0, 0), name, font=f, stroke_width=4)
        w, h = bb[2] - bb[0], bb[3] - bb[1]
        pos = pl.around(x, y, w, h, r + 2)
        if pos:
            tx, ty, lead = pos
            if lead:
                sd.line([(x, y), (min(max(x, tx), tx + w), min(max(y, ty), ty + h))], fill=(255, 255, 255, 220), width=2)
            fill = (255, 236, 120) if t == "capital" else ((150, 150, 150) if t == "none" else (255, 255, 255))
            halo_text(sd, (tx - bb[0], ty - bb[1]), name, f, fill, (25, 30, 40), 4)
    # icons
    icons = [ic for ic in plan["regional"]["icons"] if active(ic, n)]
    for ic in icons:
        x, y = T((ic["x"], ic["y"])); c = ICON_COL[ic["cat"]]
        hexp = [(x + 11 * math.cos(math.pi / 3 * i), y + 11 * math.sin(math.pi / 3 * i)) for i in range(6)]
        sd.polygon(hexp, fill=c + (255,), outline=(255, 255, 255))
        pl.reserve((x - 12, y - 12, x + 12, y + 12), 2)
    for ic in icons:
        x, y = T((ic["x"], ic["y"])); c = ICON_COL[ic["cat"]]
        pill(sd, pl, x, y, ic["tag"], font(16, True), c + (235,), (255, 255, 255, 255), r=12, leader_col=c + (255,))
    # line labels (new ones first)
    labeled = sorted([ln for ln in lines if active(ln, n) and ln.get("label")], key=lambda l: (not is_new(l, n), l["kind"] != "bridge"))
    for ln in labeled:
        pts = [T(p) for p in ln["pts"]]
        mid = pts[len(pts) // 2] if len(pts) > 2 else ((pts[0][0] + pts[-1][0]) / 2, (pts[0][1] + pts[-1][1]) / 2)
        col = R_LINE[ln["kind"]][1] or (40, 40, 40, 255)
        txt = ln["label"] + ("（新）" if is_new(ln, n) else "")
        pill(sd, pl, mid[0], mid[1], txt, font(15, True), (255, 255, 255, 225), col, (25, 25, 25, 255), r=6)
    for ln in lines:
        if just_removed(ln, n) and ln.get("label"):
            pts = [T(p) for p in ln["pts"]]
            mid = pts[len(pts) // 2]
            pill(sd, pl, mid[0], mid[1], "废：" + ln["label"], font(15, True), (255, 235, 235, 230), (200, 30, 30, 255), (150, 20, 20, 255), r=6)
    for z in plan["regional"]["zones"]:
        if active(z, n) and z["label"]:
            xs = [p[0] for p in z["poly"]]; ys = [p[1] for p in z["poly"]]
            cx, cy = T((sum(xs) / len(xs), sum(ys) / len(ys)))
            f = font(17, True); bb = sd.textbbox((0, 0), z["label"], font=f, stroke_width=3)
            pos = pl.centered(cx, cy, bb[2] - bb[0], bb[3] - bb[1])
            if pos:
                halo_text(sd, (pos[0] - bb[0], pos[1] - bb[1]), z["label"], f, (255, 250, 220), (70, 50, 20), 3)
    for g in plan["geo_labels"]:
        f = serif(g["size"]); bb = sd.textbbox((0, 0), g["text"], font=f, stroke_width=3)
        pos = pl.centered(g["x"] * sc, g["y"] * sc, bb[2] - bb[0], bb[3] - bb[1])
        if pos:
            col, h = ((210, 235, 255), (20, 60, 110)) if g["kind"] in ("water", "river") else (((255, 245, 215), (70, 50, 30)) if g["kind"] == "mountain" else ((245, 245, 235), (40, 50, 40)))
            halo_text(sd, (pos[0] - bb[0], pos[1] - bb[1]), g["text"], f, col, h, 3)
    for lk in plan["nature"]["lakes"] + plan["nature"]["rivers"]:
        if lk["label"]:
            pp = lk.get("poly") or lk["pts"]
            cx, cy = T(pp[len(pp) // 2]) if "pts" in lk else T((sum(p[0] for p in pp) / len(pp), sum(p[1] for p in pp) / len(pp)))
            f = serif(17); bb = sd.textbbox((0, 0), lk["label"], font=f, stroke_width=3)
            pos = pl.around(cx, cy, bb[2] - bb[0], bb[3] - bb[1], 4)
            if pos:
                halo_text(sd, (pos[0] - bb[0], pos[1] - bb[1]), lk["label"], f, (210, 235, 255), (20, 60, 110), 3)
    img.alpha_composite(sym)
    # legend
    leg = []
    tiers_present = {t for _, _, _, t in entries}
    for t, lbl in [("capital", "都城"), ("city", "城市"), ("town", "镇"), ("village", "村"), ("hamlet", "小聚落 / 季节营地"), ("airport", "机场"), ("none", "废弃聚落")]:
        if t in tiers_present:
            leg.append(("settle", lbl, t))
    for k in order:
        if k in used_line:
            leg.append(("line", R_LINE[k][0], (k, R_LINE)))
    leg.append(("line", "黄光 = 本期新建", ("road", R_LINE, True)))
    if ghosts:
        leg.append(("line", "红虚线 = 本期废弃 / 拆除", ("road", R_LINE, False, True)))
    for k in R_ZONE:
        if k in used_zone:
            leg.append(("zone", R_ZONE[k][2], R_ZONE[k][:2]))
    leg.append(("dot", "产业 / 资源（六边形）", (200, 60, 150, 255)))
    return compose(img, plan, per, "R", leg)

# ------------------------------------------------------------------ local
def render_local(plan, per, elev_full, water_full):
    n = per["n"]
    x0, y0, x1, y1 = plan["meta"]["local_bbox"]; span = x1 - x0; sc = VIEW / span
    T = lambda p: ((p[0] - x0) * sc, (p[1] - y0) * sc)
    e = Image.fromarray(elev_full[y0:y1, x0:x1].astype(np.float32)).resize((VIEW, VIEW), Image.BICUBIC)
    w = Image.fromarray(water_full[y0:y1, x0:x1].astype(np.float32)).resize((VIEW, VIEW), Image.BILINEAR)
    e = np.array(e); w = np.array(w)
    rgb, land = relief_rgb(e, w, 16.0 / sc, light_boost=0.8)
    # contours
    for lv in (40, 80, 160, 300, 600):
        a = e >= lv
        edge = a & ~(np.roll(a, 1, 0) & np.roll(a, -1, 0) & np.roll(a, 1, 1) & np.roll(a, -1, 1)) & land
        rgb[edge] = (rgb[edge] * 0.6).astype(np.uint8)
    cl = coast_line(land)
    rgb[cl] = (40, 70, 100)
    img = Image.fromarray(rgb).convert("RGBA")
    # river
    rpts = [T(p) for p in plan["river"]]
    rd = ImageDraw.Draw(img)
    rd.line(rpts, fill=(40, 80, 120), width=int(3.6 * sc) + 6, joint="curve")
    rd.line(rpts, fill=(92, 160, 214), width=int(3.6 * sc), joint="curve")
    rmask = Image.new("L", (VIEW, VIEW), 0)
    ImageDraw.Draw(rmask).line(rpts, fill=255, width=int(3.6 * sc) + 10, joint="curve")
    river_buf = np.array(rmask) > 0
    okland = land & ~river_buf
    zl = Image.new("RGBA", img.size, (0, 0, 0, 0))
    zlabels = []; used_z = set()
    for z in plan["local"]["zones"]:
        if not active(z, n):
            continue
        fill, edge, _ = L_ZONE[z["kind"]]
        m = Image.new("L", (VIEW, VIEW), 0)
        ImageDraw.Draw(m).polygon([T(p) for p in z["poly"]], fill=255)
        if z["kind"] not in ("lake", "marsh", "meadow", "parade", "park"):
            m = m.filter(ImageFilter.GaussianBlur(9))
        mm = np.array(m) > 127
        if z["kind"] != "lake":
            maxe = {"newd": 220, "resort": 90, "farm": 90, "fallow": 90}.get(z["kind"], 75)
            mm &= okland & (e <= maxe)
        if not mm.any():
            continue
        er = mm & np.roll(mm, 3, 0) & np.roll(mm, -3, 0) & np.roll(mm, 3, 1) & np.roll(mm, -3, 1)
        arr = np.zeros((VIEW, VIEW, 4), np.uint8)
        arr[mm] = fill
        arr[mm & ~er] = edge
        if is_new(z, n):
            er2 = mm & np.roll(mm, 9, 0) & np.roll(mm, -9, 0) & np.roll(mm, 9, 1) & np.roll(mm, -9, 1)
            arr[mm & ~er & False] = 0
            arr[(mm & ~er2) & er] = (255, 238, 60, 170)
        layer = Image.fromarray(arr)
        zl.alpha_composite(layer)
        ys, xs = np.nonzero(mm)
        zlabels.append((z["label"] + ("（新）" if is_new(z, n) else ""), xs.mean(), ys.mean(), edge))
        used_z.add(z["kind"])
    img.alpha_composite(zl)
    vec = Image.new("RGBA", img.size, (0, 0, 0, 0)); vd = ImageDraw.Draw(vec)
    order = ["ferry", "heat", "metro", "path", "road", "ring", "tram", "rail", "ringroad", "ramp", "expressway", "dam"]
    used_l = set(); ghosts = []
    for k in order:
        for ln in plan["local"]["lines"]:
            if ln["kind"] != k:
                continue
            pts = [T(p) for p in ln["pts"]]
            if active(ln, n):
                draw_line_style(vd, k, pts, L_LINE, new=is_new(ln, n)); used_l.add(k)
            elif just_removed(ln, n):
                draw_line_style(vd, k, pts, L_LINE, ghost=True); ghosts.append(ln)
    banch = []
    for br in plan["local"]["bridges"]:
        pts = [T(p) for p in br["pts"]]
        c = BR_COL[br["style"]]
        if active(br, n):
            if is_new(br, n):
                solid(vd, pts, (255, 238, 60, 140), 34)
            if br["style"] == "rail":
                rail(vd, pts, 12)
            else:
                solid(vd, pts, (25, 25, 30, 255), 20); solid(vd, pts, c + (255,), 13)
            banch.append((br, pts, False))
        elif just_removed(br, n):
            dashed(vd, pts, (200, 30, 30, 255), 6, 8, 6); banch.append((br, pts, True))
    img.alpha_composite(vec)
    sym = Image.new("RGBA", img.size, (0, 0, 0, 0)); sd = ImageDraw.Draw(sym)
    pl = Placer(VIEW, VIEW)
    pl.reserve((0, 0, 170, 100))
    pl.reserve((20, VIEW - 90, 360, VIEW - 10))
    scale_bar(sd, 40, VIEW - 50, sc / 16.0, 1)
    mks = [m for m in plan["local"]["markers"] if active(m, n)]
    for m in mks:
        x, y = T((m["x"], m["y"])); c = MK_COL.get(m["kind"], (240, 180, 0))
        if is_new(m, n):
            sd.ellipse([x - 20, y - 20, x + 20, y + 20], fill=(255, 238, 60, 150))
        sd.ellipse([x - 13, y - 13, x + 13, y + 13], fill=(25, 25, 30, 240))
        sd.ellipse([x - 10, y - 10, x + 10, y + 10], fill=c + (255,), outline=(255, 255, 255), width=3)
        if m["kind"] == "wheel":
            for a in range(0, 360, 45):
                sd.line([(x, y), (x + 18 * math.cos(math.radians(a)), y + 18 * math.sin(math.radians(a)))], fill=(255, 80, 160), width=2)
        pl.reserve((x - 14, y - 14, x + 14, y + 14), 3)
    for br, pts, gone in banch:
        mx = (pts[0][0] + pts[-1][0]) / 2; my = (pts[0][1] + pts[-1][1]) / 2
        pl.reserve((mx - 10, my - 16, mx + 10, my + 16), 1)
    for br, pts, gone in banch:
        mx = (pts[0][0] + pts[-1][0]) / 2; my = (pts[0][1] + pts[-1][1]) / 2
        if gone:
            pill(sd, pl, mx, my, "拆：" + br["label"], font(17, True), (255, 235, 235, 235), (200, 30, 30, 255), (150, 20, 20, 255), r=16)
        else:
            pill(sd, pl, mx, my, br["label"] + ("（新）" if is_new(br, n) else ""), font(17, True), (32, 44, 60, 235), (255, 214, 0, 255), (255, 240, 190, 255), r=16)
    for m in mks:
        x, y = T((m["x"], m["y"])); c = MK_COL.get(m["kind"], (240, 180, 0))
        pill(sd, pl, x, y, m["label"] + ("（新）" if is_new(m, n) else ""), font(18, True), (25, 32, 45, 232), c + (255,), r=14)
    for ln in sorted([l for l in plan["local"]["lines"] if active(l, n) and l.get("label")], key=lambda l: not is_new(l, n)):
        pts = [T(p) for p in ln["pts"]]
        # label at the in-frame midpoint
        inside = [p for p in pts if 30 < p[0] < VIEW - 30 and 30 < p[1] < VIEW - 30] or pts
        mid = inside[len(inside) // 2] if len(inside) > 2 else ((inside[0][0] + inside[-1][0]) / 2, (inside[0][1] + inside[-1][1]) / 2)
        col = L_LINE[ln["kind"]][1] or (40, 40, 40, 255)
        if col[:3] == (255, 255, 255):
            col = (90, 90, 100, 255)
        pill(sd, pl, mid[0], mid[1], ln["label"] + ("（新）" if is_new(ln, n) else ""), font(16, True), (255, 255, 255, 230), col, (25, 25, 25, 255), r=8)
    for ln in ghosts:
        if ln.get("label"):
            pts = [T(p) for p in ln["pts"]]
            mid = pts[len(pts) // 2]
            pill(sd, pl, mid[0], mid[1], "拆：" + ln["label"], font(16, True), (255, 235, 235, 235), (200, 30, 30, 255), (150, 20, 20, 255), r=8)
    for lbl, zx, zy, edge in zlabels:
        f = font(21, True); bb = sd.textbbox((0, 0), lbl, font=f, stroke_width=4)
        w_, h_ = bb[2] - bb[0], bb[3] - bb[1]
        pos = pl.centered(zx, zy, w_, h_)
        if pos is None:
            r = pl.around(zx, zy, w_, h_, 8)
            if r is None:
                continue
            if r[2]:
                sd.line([(zx, zy), (r[0] + w_ / 2, r[1] + h_ / 2)], fill=edge, width=2)
            pos = r[:2]
        halo_text(sd, (pos[0] - bb[0], pos[1] - bb[1]), lbl, f, (255, 255, 255), (30, 30, 40), 4)
    geo = [("Kova 科瓦河", 1730, 1352, 24), ("Mare Velnar 韦尔纳内海", 1560, 1300, 26), ("Luma 卢马岛", 1525, 1478, 22),
           ("东峡山坡", 1795, 1420, 20), ("北岸悬崖", 1790, 1228, 20), ("河口半岛", 1612, 1480, 18), ("南湾", 1590, 1528, 20)]
    for t, gx, gy, s in geo:
        f = serif(s); bb = sd.textbbox((0, 0), t, font=f, stroke_width=3)
        x, y = T((gx, gy)); pos = pl.centered(x, y, bb[2] - bb[0], bb[3] - bb[1])
        if pos:
            halo_text(sd, (pos[0] - bb[0], pos[1] - bb[1]), t, f, (220, 238, 255), (20, 50, 90), 3)
    img.alpha_composite(sym)
    leg = []
    for k in order:
        if k in used_l:
            leg.append(("line", L_LINE[k][0], (k, L_LINE)))
    leg.append(("line", "黄光 = 本期新建", ("road", L_LINE, True)))
    if ghosts or any(g for _, _, g in banch):
        leg.append(("line", "红虚线 = 本期拆除", ("road", L_LINE, False, True)))
    for k in L_ZONE:
        if k in used_z:
            leg.append(("zone", L_ZONE[k][2], L_ZONE[k][:2]))
    leg.append(("dot", "设施 / 地标", (240, 180, 0, 255)))
    return compose(img, plan, per, "L", leg)

# ------------------------------------------------------------------ main
def main():
    plan = json.loads((HERE / "plan.json").read_text())
    want = [int(a) for a in sys.argv[1:]] or list(range(1, 15))
    OUT.mkdir(exist_ok=True)
    water = np.fromfile(BASE / "water", "<f4").reshape(N, N)
    cache = {}
    for per in plan["periods"]:
        if per["n"] not in want:
            continue
        key = "modern" if per["use_modern"] else "base"
        if key not in cache:
            el = np.fromfile(BASE / key, "<f4").reshape(N, N)
            rgb, _ = relief_rgb(el, water, 16.0)
            cache[key] = (el, Image.fromarray(rgb).resize((VIEW, VIEW), Image.LANCZOS))
        el, small = cache[key]
        plate, num = render_regional(plan, per, small)
        plate.save(OUT / f"{num}.png", optimize=True)
        plate, num = render_local(plan, per, el, water)
        plate.save(OUT / f"{num}.png", optimize=True)
        print("period", per["n"], "→ plates", per["plate_regional"], per["plate_local"])

if __name__ == "__main__":
    main()
