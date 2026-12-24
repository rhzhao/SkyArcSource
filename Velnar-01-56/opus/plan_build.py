#!/usr/bin/env python3
"""Build plan.json for World 143 (Velnar / Kovik) — 14 periods, regional + estuary features.

All coordinates are grid pixels of the 3073x3073 map (px = 1536 + metres/16; x→east, y=z→south).
Routes are traced once here (Dijkstra on an 8x downsampled cost grid, numpy+heapq only) and
cached into plan.json, so draw.py only renders.
Usage: python3 plan_build.py   (reads ../base/{base,water,river.csv,Studio.json})
"""
import csv, heapq, json, math
from pathlib import Path
import numpy as np

HERE = Path(__file__).resolve().parent
BASE = HERE.parent / "base"
N = 3073
elev = np.fromfile(BASE / "base", "<f4").reshape(N, N)
water = np.fromfile(BASE / "water", "<f4").reshape(N, N)
studio = json.loads((BASE / "Studio.json").read_text())

def region_poly(num):
    for r in studio["regions"]:
        if r["name"].split("·")[0].strip() == f"区域 {num}":
            p = r["polygonXZ"]
            return [[round(1536 + p[i] / 16, 1), round(1536 + p[i + 1] / 16, 1)] for i in range(0, len(p), 2)]
    raise KeyError(num)

river = [[1536 + float(r["x"]) / 16, 1536 + float(r["z"]) / 16] for r in csv.DictReader(open(BASE / "river.csv"))]
def river_y(x):
    xs = [p[0] for p in river]; ys = [p[1] for p in river]
    return float(np.interp(x, xs, ys))

# ---------------------------------------------------------------- settlements
def snap(x, y, maxe=260, r=60):
    if elev[y, x] >= water[y, x] and elev[y, x] <= maxe and water[y, x] < 0.5:
        return x, y
    best = None
    for dy in range(-r, r + 1, 2):
        for dx in range(-r, r + 1, 2):
            xx, yy = x + dx, y + dy
            if elev[yy, xx] >= water[yy, xx] and water[yy, xx] < 0.5 and 2 < elev[yy, xx] <= maxe:
                d = dx * dx + dy * dy
                if best is None or d < best[0]:
                    best = (d, xx, yy)
    return (best[1], best[2]) if best else (x, y)

# id: (name, x, y, {period: tier})  tier: capital/city/town/village/hamlet/none
S = {
 "Kovik":  ("Kovik 科维克",        1690, 1372, {1: "village", 2: "town", 4: "city", 5: "capital"}),
 "Luma":   ("Luma 卢马岛",         1530, 1425, {2: "hamlet", 7: "village", 14: "town"}),
 "KelE":   ("Kel-E 东凯尔渡",      1610, 700,  {1: "hamlet", 2: "village", 4: "town"}),
 "KelW":   ("Kel-W 西凯尔渡",      1462, 700,  {2: "hamlet", 4: "village", 6: "town"}),
 "Naren":  ("Naren 纳伦港",        1745, 600,  {2: "village", 3: "none", 4: "village", 6: "town", 9: "city"}),
 "Torsik": ("Torsik 托尔西克",     2450, 620,  {2: "hamlet", 4: "village", 6: "town"}),
 "Astra":  ("Astra 阿斯特拉",      2760, 520,  {6: "hamlet", 11: "town"}),
 "Sovik":  ("Sovik 索维克",        2800, 1050, {2: "village", 3: "hamlet", 4: "village", 6: "town", 9: "city"}),
 "Tavo":   ("Tavo 塔沃",           2240, 1240, {2: "hamlet", 3: "none", 4: "hamlet", 7: "village"}),
 "Casa":   ("Casa 卡萨木屋",       1930, 1450, {4: "hamlet", 7: "village"}),
 "Lomik":  ("Lomik 洛米克",        2720, 1300, {4: "hamlet", 6: "village", 9: "town"}),
 "Serik":  ("Serik 塞里克",        2600, 1690, {5: "hamlet", 6: "village"}),
 "Austra": ("Austra 奥斯特拉",     1560, 2268, {2: "hamlet", 4: "village", 6: "town", 10: "city"}),
 "Sudik":  ("Sudik 苏迪克港",      1760, 2640, {2: "village", 3: "hamlet", 4: "village", 6: "town", 9: "city"}),
 "Ostia":  ("Ostia 奥斯蒂亚",      1990, 2650, {5: "hamlet", 7: "village"}),
 "Bassa":  ("Bassa 巴萨",          1320, 2420, {4: "hamlet", 5: "village", 6: "town"}),
 "Skalik": ("Skalik 斯卡利克",     1335, 2040, {2: "hamlet", 4: "village", 6: "town"}),
 "VelW":   ("Vel-W 韦西",          1440, 1460, {1: "hamlet", 4: "village", 9: "town"}),
 "Norik":  ("Norik 诺里克",        820,  520,  {2: "hamlet", 4: "village", 6: "town"}),
 "Tenik":  ("Tenik 泰尼克",        360,  430,  {3: "hamlet", 4: "village", 6: "town"}),
 "Lacum":  ("Lacum 拉库姆",        610,  1790, {4: "hamlet", 5: "village", 7: "town"}),
 "Valken": ("Valken 瓦尔肯",       620,  2060, {2: "hamlet", 4: "village", 5: "town", 7: "city"}),
 "Mille":  ("Mille 米勒",          520,  2470, {4: "hamlet", 6: "village", 11: "town"}),
 "Rovik":  ("Rovik 罗维克",        660,  2700, {4: "hamlet", 6: "village"}),
 "WestN":  ("西陆北道 → 大陆",     8,    640,  {}),
 "WestS":  ("西陆南道 → 大陆",     8,    2240, {}),
 "Aero":   ("Aernova 艾诺瓦机场",  1600, 1925, {14: "airport"}),
}
places = {}
for k, (nm, x, y, tiers) in S.items():
    if k in ("WestN", "WestS", "Aero", "Luma"):
        sx, sy = x, y
    else:
        sx, sy = snap(x, y)
        if (sx, sy) != (x, y):
            print(f"snap {k}: {x},{y} -> {sx},{sy} (elev {elev[sy, sx]:.0f})")
    places[k] = {"name": nm, "x": int(sx), "y": int(sy), "tiers": {str(p): t for p, t in tiers.items()}}

# ---------------------------------------------------------------- router
DS = 8
small_e = elev[::DS, ::DS]
small_w = water[::DS, ::DS]
H, W = small_e.shape
sea = (small_e < small_w) & (small_w < 0.5)
inland = (small_e < small_w) & (small_w >= 0.5)
gy, gx = np.gradient(small_e, DS * 16.0)
slope = np.hypot(gx, gy)
land_cost = 1 + 60 * slope ** 1.3 + np.where(small_e > 950, 6.0, 0) + np.where(small_e > 1400, 20, 0)
land_cost = np.where(sea, np.inf, np.where(inland, 25.0, land_cost))
# water lanes: prefer some distance offshore
shore = sea.copy()
for _ in range(2):
    s2 = shore.copy()
    s2[1:, :] &= shore[:-1, :]; s2[:-1, :] &= shore[1:, :]; s2[:, 1:] &= shore[:, :-1]; s2[:, :-1] &= shore[:, 1:]
    shore = s2
sea_cost = np.where(sea, np.where(shore, 1.0, 2.5), np.inf)

def dijkstra(cost, a, b):
    ax, ay = int(round(a[0] / DS)), int(round(a[1] / DS))
    bx, by = int(round(b[0] / DS)), int(round(b[1] / DS))
    def nearest(x, y):
        if np.isfinite(cost[y, x]):
            return x, y
        for r in range(1, 30):
            ys, xs = np.mgrid[max(0, y - r):min(H, y + r + 1), max(0, x - r):min(W, x + r + 1)]
            ok = np.isfinite(cost[ys, xs])
            if ok.any():
                d = (xs - x) ** 2 + (ys - y) ** 2
                d = np.where(ok, d, 1e9)
                i = np.argmin(d)
                return int(xs.flat[i]), int(ys.flat[i])
        return x, y
    ax, ay = nearest(ax, ay); bx, by = nearest(bx, by)
    x0, x1 = max(0, min(ax, bx) - 150), min(W, max(ax, bx) + 151)
    y0, y1 = max(0, min(ay, by) - 150), min(H, max(ay, by) + 151)
    dist = {(ax, ay): 0.0}; prev = {}
    pq = [(0.0, ax, ay)]
    nb = [(1, 0, 1), (-1, 0, 1), (0, 1, 1), (0, -1, 1), (1, 1, 1.414), (1, -1, 1.414), (-1, 1, 1.414), (-1, -1, 1.414)]
    while pq:
        d, x, y = heapq.heappop(pq)
        if (x, y) == (bx, by):
            break
        if d > dist.get((x, y), 1e18):
            continue
        for dx, dy, l in nb:
            nx, ny = x + dx, y + dy
            if not (x0 <= nx < x1 and y0 <= ny < y1):
                continue
            c = cost[ny, nx]
            if not np.isfinite(c):
                continue
            nd = d + l * 0.5 * (c + cost[y, x] if np.isfinite(cost[y, x]) else c * 2)
            if nd < dist.get((nx, ny), 1e18):
                dist[(nx, ny)] = nd; prev[(nx, ny)] = (x, y)
                heapq.heappush(pq, (nd, nx, ny))
    path = [(bx, by)]
    while path[-1] in prev:
        path.append(prev[path[-1]])
    path.reverse()
    pts = [[x * DS, y * DS] for x, y in path]
    # smooth (chaikin x2) & simplify
    for _ in range(2):
        q = [pts[0]]
        for i in range(len(pts) - 1):
            p0, p1 = pts[i], pts[i + 1]
            q.append([0.75 * p0[0] + 0.25 * p1[0], 0.75 * p0[1] + 0.25 * p1[1]])
            q.append([0.25 * p0[0] + 0.75 * p1[0], 0.25 * p0[1] + 0.75 * p1[1]])
        q.append(pts[-1]); pts = q
    pts = pts[::2] + [pts[-1]]
    return [[round(a[0], 1), round(a[1], 1)] for a in pts]

def P(k):
    return [places[k]["x"], places[k]["y"]]
HARB = {"Kovik": [1621, 1381], "Sovik": [2809, 1046], "Sudik": [1784, 2619], "VelW": [1470, 1458], "Skalik": [1344, 2037],
        "Austra": [1560, 2253], "Naren": [1742, 598], "KelE": [1602, 692], "KelW": [1473, 698], "Luma": [1585, 1400]}

def route(kind, seq, p, label=None, water_lane=False):
    """seq: list of place ids or [x,y] waypoints."""
    pts = []
    for a, b in zip(seq[:-1], seq[1:]):
        if water_lane:
            pa = HARB[a] if isinstance(a, str) else a
            pb = HARB[b] if isinstance(b, str) else b
        else:
            pa = P(a) if isinstance(a, str) else a
            pb = P(b) if isinstance(b, str) else b
        seg = dijkstra(sea_cost if water_lane else land_cost, pa, pb)
        seg[0] = pa; seg[-1] = pb
        pts += seg if not pts else seg[1:]
    f = {"kind": kind, "pts": pts, "p": p}
    if label:
        f["label"] = label
    return f

def line(kind, pts, p, label=None):
    f = {"kind": kind, "pts": pts, "p": p}
    if label:
        f["label"] = label
    return f

R_lines = []
# --- period 1-2 trails & canoe lanes
R_lines += [
 route("trail", ["Kovik", [1700, 1180], "KelE"], [1, 3], "北岸兽径"),
 route("trail", ["Kovik", [1800, 1420], "Casa", "Tavo"], [1, 3], "科瓦河谷夏径"),
 route("canoe", ["Kovik", "VelW"], [1, 4], water_lane=True),
 line("canoe", [[1621, 1381], [1595, 1392], [1580, 1400]], [1, 14]),
 route("canoe", ["Kovik", "Skalik"], [2, 5], water_lane=True),
 route("trail", ["KelW", "Norik", "WestN"], [2, 3], "西陆毛皮雪橇道"),
 route("trail", ["Tavo", "Sovik"], [2, 2], "塔沃翻山道（后封）"),
 route("trail", ["Kovik", [1790, 1700], [1790, 2150], "Austra"], [2, 3], "东岸南行径"),
 route("trail", ["Austra", "Sudik"], [2, 3]),
 route("trail", ["Skalik", "Bassa"], [2, 3]),
 route("trail", ["Skalik", [1000, 2020], "Valken"], [2, 3], "斯卡河谷径"),
 route("canoe", ["KelE", "Naren"], [2, 2], water_lane=True),
 route("trail", ["Naren", "Torsik"], [2, 2]),
]
# --- period 4 cart roads (most become later trunk alignments)
R_lines += [
 route("road", ["Kovik", [1700, 1180], "KelE", "Naren", "Torsik"], [4, 14], "北道（沿用至今）"),
 route("road", ["Kovik", [1800, 1420], "Casa", "Tavo", "Sovik"], [4, 14], "东山道"),
 route("road", ["Kovik", [1790, 1700], [1790, 2150], "Austra", "Sudik"], [4, 14], "东岸南道"),
 route("road", ["KelW", "Norik", "Tenik"], [4, 14]),
 route("road", ["Norik", "WestN"], [4, 14], "西陆北道"),
 route("road", ["Skalik", [1000, 2020], "Valken", "WestS"], [4, 14], "西陆南道"),
 route("road", ["Valken", "Lacum"], [4, 14]),
 route("road", ["Valken", "Mille", "Rovik"], [4, 14]),
 route("road", ["Skalik", "Bassa", "Austra"], [4, 14]),
 route("road", ["Sovik", "Lomik", "Serik"], [4, 14]),
 route("road", ["Sudik", "Ostia"], [5, 14]),
 route("road", ["Torsik", "Astra"], [6, 14]),
 route("road", ["VelW", [1380, 1200], "KelW"], [6, 14], "西岸路"),
 route("road", ["VelW", [1420, 1700], "Skalik"], [6, 14]),
]
# --- ferries and sea lanes
R_lines += [
 line("ferry", [P("KelW"), P("KelE")], [2, 8], "凯尔渡"),
 route("sea", ["Kovik", [1540, 900], [1540, 500], [1640, 200]], [2, 14], "北洋航线", water_lane=True),
 route("sea", ["Kovik", [1490, 1800], [1480, 2000], "Austra"], [4, 14], "内海南航线", water_lane=True),
 route("sea", ["Sudik", [1900, 2860], [2900, 2760]], [4, 14], "南海航线", water_lane=True),
 route("sea", ["Sovik", [2950, 1000]], [4, 14], "东海航线", water_lane=True),
 line("ferry", [P("Kovik"), [1600, 1395], [1520, 1430], P("VelW")], [5, 8], "西岸汽渡"),
]
# --- rail (period 6-7), war, rebuild
R_lines += [
 route("rail", ["Kovik", [1700, 1180], "KelE", "Naren", "Torsik"], [6, 14], "北线铁路"),
 route("rail", ["Kovik", [1790, 1700], [1790, 2150], "Austra", "Sudik"], [6, 14], "南线铁路"),
 route("rail", ["Austra", "Bassa"], [6, 14], "巴萨煤气支线"),
 line("trainferry", [P("KelW"), P("KelE")], [7, 8], "凯尔列车轮渡"),
 route("rail", ["KelW", "Norik", "WestN"], [7, 14], "西陆北干线"),
 route("rail", ["Skalik", [1000, 2020], "Valken", "WestS"], [7, 14], "西陆南干线"),
 route("rail", ["Kovik", [1800, 1420], "Casa", "Tavo", "Sovik"], [7, 11], "塔沃齿轨线"),
 route("rail", ["Bassa", "Skalik"], [7, 14]),
 route("rail", ["Torsik", "Astra"], [11, 14], "航天港专线"),
 route("rail", ["Kovik", [1850, 1500], [2300, 1350], "Sovik"], [13, 14], "东山隧道线"),
]
# --- motor highways / bridges (period 9+)
R_lines += [
 line("bridge", [P("KelW"), [1536, 702], P("KelE")], [9, 14], "凯尔海峡大桥"),
 route("highway", ["Kovik", [1720, 1180], "KelE"], [9, 14], "北高速"),
 route("highway", ["KelW", "Norik", "WestN"], [9, 14], "西陆高速"),
 route("highway", ["Kovik", [1790, 1700], [1790, 2150], "Austra"], [9, 14], "南高速"),
 line("bridge", [[1606, 1418], [1575, 1400], [1548, 1378]], [9, 14], "西渡大桥"),
 route("highway", [[1548, 1378], [1500, 1360], "VelW", [1420, 1700], "Skalik"], [9, 14], "西岸高速"),
 route("highway", ["Skalik", [1000, 2020], "Valken", "WestS"], [10, 14], "西南高速"),
 route("highway", ["Austra", "Sudik"], [10, 14]),
 line("bridge", [[1604, 1470], [1602, 1600], [1600, 1790]], [14, 14], "机场大桥"),
 line("power", [[1640, 2300], [1700, 1900], [1760, 1500], P("Kovik")], [10, 14], "核电输电走廊"),
 line("pipe", [P("Bassa"), P("Austra"), [1780, 1900], [1780, 1500], P("Kovik")], [5, 9], "丙烷输气管"),
 line("pipe", [[1640, 2300], [1780, 1900], [1780, 1500], P("Kovik")], [10, 14], "合成甲烷管网"),
]

# ---------------------------------------------------------------- regional zones & icons
def ell(cx, cy, rx, ry, n=36, rot=0.0):
    out = []
    for i in range(n):
        t = 2 * math.pi * i / n
        x, y = rx * math.cos(t), ry * math.sin(t)
        out.append([round(cx + x * math.cos(rot) - y * math.sin(rot), 1), round(cy + x * math.sin(rot) + y * math.cos(rot), 1)])
    return out

R_zones = [
 {"kind": "farm", "label": "科维克台地田", "poly": [[1625, 1240], [1760, 1240], [1765, 1470], [1630, 1470]], "p": [1, 4]},
 {"kind": "farm", "label": "托尔西克乳畜原", "poly": [[2250, 380], [2700, 360], [2760, 820], [2320, 880]], "p": [2, 14]},
 {"kind": "farm", "label": "瓦尔肯麦原", "poly": [[180, 1860], [880, 1900], [930, 2260], [700, 2620], [190, 2620]], "p": [3, 14]},
 {"kind": "farm", "label": "诺里克林间田", "poly": [[320, 340], [1150, 340], [1200, 640], [700, 700], [320, 640]], "p": [4, 14]},
 {"kind": "farm", "label": "苏迪克低地田", "poly": [[1660, 2440], [1920, 2450], [1910, 2790], [1700, 2820]], "p": [2, 14]},
 {"kind": "farm", "label": "东岸牧场", "poly": [[2560, 1120], [2800, 1110], [2790, 1650], [2600, 1660]], "p": [4, 14]},
 {"kind": "forest", "label": "西坡云杉伐区", "poly": [[1350, 1500], [1450, 1500], [1450, 1900], [1360, 1900]], "p": [4, 9]},
 {"kind": "forest", "label": "诺里克林场", "poly": [[880, 380], [1250, 380], [1300, 620], [920, 640]], "p": [2, 9]},
 {"kind": "fallow", "label": "冷期撂荒", "poly": [[2250, 380], [2700, 360], [2760, 820], [2320, 880]], "p": [3, 3]},
 {"kind": "solar", "label": "瓦尔肯夏季光伏", "poly": [[520, 2120], [820, 2120], [820, 2300], [520, 2300]], "p": [11, 14]},
 {"kind": "solar", "label": "托尔西克光伏", "poly": [[2470, 420], [2700, 420], [2700, 560], [2470, 560]], "p": [11, 14]},
 {"kind": "reserve", "label": "莫伦山峰保护区", "poly": region_poly(5), "p": [13, 14]},
 {"kind": "reserve", "label": "东湖群峰保护区", "poly": region_poly(3), "p": [13, 14]},
 {"kind": "reserve", "label": "多尔萨山脊公园", "poly": region_poly(9), "p": [13, 14]},
 {"kind": "reserve", "label": "巴萨丘陵林", "poly": region_poly(10), "p": [13, 14]},
 {"kind": "industry", "label": "巴萨煤气田", "poly": ell(1330, 2440, 90, 60), "p": [5, 11]},
 {"kind": "industry", "label": "奥斯特拉能源岸", "poly": ell(1600, 2290, 70, 30), "p": [10, 14]},
 {"kind": "space", "label": "阿斯特拉航天港", "poly": ell(2770, 500, 60, 45), "p": [11, 14]},
 {"kind": "urban", "label": "", "poly": ell(1690, 1350, 75, 110), "p": [6, 14]},
 {"kind": "urban", "label": "", "poly": ell(1690, 1490, 60, 40), "p": [9, 14]},
 {"kind": "resort", "label": "卢马度假岛", "poly": ell(1540, 1425, 40, 32), "p": [14, 14]},
 {"kind": "airport", "label": "艾诺瓦机场岛", "poly": [[1540, 1788], [1658, 1788], [1658, 2059], [1540, 2059]], "p": [14, 14]},
]
# industry badges: (cat, tag, x, y, p)
R_icons = []
def icon(cat, tag, x, y, p):
    R_icons.append({"cat": cat, "tag": tag, "x": x, "y": y, "p": p})
icon("fish", "冬渔·海豹", 1560, 1150, [1, 4])
icon("fish", "暗滩鳕场", 1560, 1700, [2, 14])
icon("peat", "泥炭沼", 1690, 1336, [1, 4])
icon("fur", "毛皮集散", 820, 600, [2, 5])
icon("mine", "莫伦铜矿", 2150, 2250, [2, 14])
icon("mine", "冷期铜矿关闭", 2150, 2250, [3, 3])
icon("mill", "峡口水磨", 1790, 1365, [2, 6])
icon("coal", "巴萨煤矿", 1290, 2380, [4, 9])
icon("gas", "丙烷气井", 1360, 2470, [5, 11])
icon("gas", "丙烷罐站", 1725, 1470, [5, 14])
icon("hydro", "塔沃水电", 2205, 1215, [7, 14])
icon("rail", "铁路机车厂", 1760, 1300, [6, 9])
icon("war", "北境战事", 1530, 700, [8, 8])
icon("nuclear", "奥斯特拉核电", 1640, 2300, [10, 14])
icon("methane", "合成甲烷厂", 1560, 2250, [10, 14])
icon("lithium", "米勒锂盐湖", 470, 2420, [11, 14])
icon("space", "甲烷火箭发射", 2800, 470, [11, 14])
icon("battery", "电池工厂", 650, 2080, [11, 14])
icon("uranium", "西陆铀矿", 120, 1200, [10, 14])
icon("tour", "北岸木屋度假", 1985, 1340, [12, 14])
icon("tour", "卢马海滩酒店", 1500, 1460, [14, 14])

# natural hydro additions from Studio regions 13–16 (drawn every period)
rng = np.random.default_rng(143)
small_lakes = []
for i in range(60):
    for _ in range(50):
        x, y = rng.uniform(360, 720), rng.uniform(2230, 2580)
        # inside region-15 rough ellipse
        if ((x - 535) / 185) ** 2 + ((y - 2410) / 175) ** 2 < 1 and all((x - a) ** 2 + (y - b) ** 2 > 18 ** 2 for a, b, *_ in small_lakes):
            small_lakes.append((round(x, 1), round(y, 1), round(rng.uniform(4, 10), 1), round(rng.uniform(3, 7), 1), round(rng.uniform(0, 3.1), 2)))
            break
nature = {
 "lakes": [
   {"label": "Magna 马格纳湖", "poly": [[560, 1450], [628, 1470], [664, 1560], [650, 1680], [600, 1760], [548, 1745], [520, 1660], [512, 1560], [530, 1480]]},
   {"label": "Duo-A 北双湖", "poly": ell(318, 1880, 62, 92, rot=0.25)},
   {"label": "Duo-B 南双湖", "poly": ell(400, 2175, 78, 52, rot=-0.3)},
 ] + [{"label": "", "poly": ell(x, y, a, b, n=14, rot=r)} for x, y, a, b, r in small_lakes],
 "rivers": [
   {"label": "Teno 泰诺河", "pts": [[540, 1470], [512, 1400], [488, 1300], [482, 1180], [478, 1040], [470, 920], [455, 800], [425, 690], [390, 575], [360, 470], [345, 380], [342, 340]]},
   {"label": "Ska 斯卡河", "pts": [[990, 1708], [955, 1640], [905, 1595], [850, 1612], [822, 1680], [822, 1770], [848, 1840], [880, 1905], [905, 1975], [955, 2018], [1015, 2040], [1100, 2042], [1180, 2046], [1260, 2050], [1340, 2046]]},
 ],
}

geo_labels = [
 {"text": "Mare Velnar 韦尔纳内海", "x": 1610, "y": 1620, "kind": "water", "size": 26},
 {"text": "Nordmar 北洋", "x": 1100, "y": 120, "kind": "water", "size": 30},
 {"text": "Austmar 南海", "x": 1200, "y": 2960, "kind": "water", "size": 30},
 {"text": "Estmar 东海", "x": 2960, "y": 1500, "kind": "water", "size": 28},
 {"text": "Alba 阿尔巴雪岭", "x": 1180, "y": 1250, "kind": "mountain", "size": 28},
 {"text": "Morun 莫伦山", "x": 2300, "y": 2300, "kind": "mountain", "size": 28},
 {"text": "Dorsa 多尔萨岭", "x": 2000, "y": 1680, "kind": "mountain", "size": 22},
 {"text": "Tavo 塔沃湖", "x": 2080, "y": 1010, "kind": "water", "size": 22},
 {"text": "Vira 维拉湖", "x": 1880, "y": 1180, "kind": "water", "size": 18},
 {"text": "Skalen 斯卡伦湖", "x": 1100, "y": 1850, "kind": "water", "size": 20},
 {"text": "Sova 索瓦河", "x": 2520, "y": 1060, "kind": "river", "size": 18},
 {"text": "Mille 千湖原", "x": 540, "y": 2560, "kind": "land", "size": 20},
 {"text": "西部大陆（向西延伸）", "x": 150, "y": 1380, "kind": "land", "size": 24},
 {"text": "Bassa 巴萨丘陵", "x": 1300, "y": 2520, "kind": "mountain", "size": 20},
 {"text": "北湾", "x": 1600, "y": 420, "kind": "water", "size": 22},
]

# ---------------------------------------------------------------- local (estuary) features
LB = [1490, 1215, 1810, 1535]   # local frame, 320 px = 5.12 km
ry = river_y
lake_poly = ell(1690, 1334, 43, 29, n=48, rot=0.08)
marsh_poly = ell(1690, 1336, 40, 27, n=40, rot=0.08)
wall = ell(1645, 1377, 27, 36, n=40)
L_zones, L_lines, L_bridges, L_marks = [], [], [], []
def Z(kind, label, poly, p): L_zones.append({"kind": kind, "label": label, "poly": poly, "p": p})
def LN(kind, pts, p, label=None):
    f = {"kind": kind, "pts": pts, "p": p}
    if label: f["label"] = label
    L_lines.append(f)
def BR(style, x, p, label, half=9, pts=None):
    if pts is None:
        y = ry(x); pts = [[x, y - half], [x, y + half]]
    L_bridges.append({"style": style, "pts": pts, "p": p, "label": label})
def M(kind, label, x, y, p): L_marks.append({"kind": kind, "label": label, "x": x, "y": y, "p": p})

# natural wetland → meadow → parade/yards → park → lake
Z("marsh", "帕卢斯沼（天然回水沼）", marsh_poly, [1, 3])
Z("meadow", "半排干草场", marsh_poly, [4, 4])
Z("parade", "练兵·赛马场", marsh_poly, [5, 5])
Z("yard", "铁路货场", ell(1700, 1322, 36, 15, rot=0.08), [6, 8])
Z("parade", "练兵场（战时营房）", ell(1680, 1350, 30, 12), [6, 8])
Z("park", "中央公园（1期规划）", lake_poly, [9, 12])
shore = [[1651,1331],[1656,1315],[1663,1307],[1674,1316],[1688,1319],[1703,1307],[1714,1307],[1726,1319],[1726,1342],[1719,1354],[1703,1361],[1682,1363],[1674,1360],[1667,1349],[1656,1339],[1651,1337]]
for _ in range(2):
    shore = [[(1-t)*a+t*b for a,b in zip(u,v)] for u,v in zip(shore,shore[1:]+shore[:1]) for t in (.25,.75)]
Z("lake", "中央湖（挖湖·缓坡岸）", shore, [13, 14])
# old cores
Z("hut", "诺拉草皮屋", [[1626, 1356], [1650, 1356], [1650, 1376], [1626, 1376]], [1, 1])
Z("hut", "索拉熏鱼滩", [[1632, 1384], [1660, 1386], [1658, 1398], [1632, 1396]], [1, 1])
Z("farm", "大麦芜菁小田", [[1622, 1326], [1652, 1326], [1652, 1354], [1622, 1354]], [1, 1])
Z("oldtown", "诺拉集镇（木栅）", [[1622, 1350], [1654, 1350], [1656, 1377], [1622, 1376]], [2, 2])
Z("oldtown", "索拉船滩鱼仓", [[1628, 1384], [1664, 1387], [1662, 1408], [1630, 1406]], [2, 2])
Z("farm", "北台麦田", [[1620, 1240], [1720, 1240], [1720, 1300], [1650, 1308], [1620, 1300]], [2, 2])
Z("farm", "南台牧田", [[1636, 1414], [1720, 1412], [1722, 1466], [1640, 1466]], [2, 5])
Z("oldtown", "诺拉石寨（收缩）", [[1624, 1352], [1652, 1352], [1652, 1377], [1624, 1376]], [3, 3])
Z("ruin", "索拉半废", [[1628, 1384], [1664, 1387], [1662, 1408], [1630, 1406]], [3, 3])
Z("fallow", "北台撂荒", [[1620, 1240], [1720, 1240], [1720, 1300], [1650, 1308], [1620, 1300]], [3, 3])
Z("oldtown", "科维克老城（城墙内）", wall, [4, 12])
Z("heritage", "诺拉—索拉历史街区（保留）", wall, [13, 14])
Z("farm", "北台麦田", [[1620, 1240], [1730, 1240], [1730, 1300], [1650, 1306], [1620, 1300]], [4, 4])
Z("dock", "索拉船坞", [[1626, 1386], [1640, 1386], [1640, 1402], [1626, 1402]], [4, 7])
# 300–50: expansion
Z("res", "北台方格新城", [[1620, 1240], [1735, 1240], [1735, 1302], [1660, 1306], [1620, 1338]], [5, 9])
Z("res", "索拉南扩", [[1640, 1412], [1700, 1408], [1702, 1452], [1640, 1455]], [5, 14])
Z("industry", "南岸煤气·丙烷厂", [[1690, 1394], [1762, 1385], [1765, 1440], [1700, 1440]], [5, 12])
Z("dock", "河口码头", [[1622, 1384], [1640, 1384], [1640, 1404], [1620, 1404]], [8, 12])
Z("res", "东岸工人住宅", [[1736, 1300], [1768, 1300], [1772, 1366], [1738, 1366]], [6, 12])
Z("res", "台南新区", [[1640, 1455], [1760, 1445], [1765, 1480], [1645, 1485]], [7, 14])
Z("industry", "半岛丙烷储罐区", [[1598, 1410], [1618, 1410], [1618, 1468], [1600, 1468]], [7, 12])
Z("ruin", "战火焚毁的索拉码头", [[1626, 1386], [1664, 1386], [1664, 1404], [1626, 1404]], [8, 8])
Z("res", "南郊住宅", [[1630, 1488], [1720, 1488], [1720, 1530], [1640, 1530]], [9, 14])
Z("port", "南湾新港", [[1560, 1486], [1622, 1486], [1624, 1520], [1565, 1520]], [9, 14])
Z("res", "西岸新村", [[1500, 1290], [1548, 1290], [1550, 1370], [1505, 1370]], [9, 14])
Z("res", "北台街区（沿用方格）", [[1620, 1240], [1735, 1240], [1735, 1302], [1660, 1306], [1620, 1338]], [10, 14])
Z("cbd", "黄金地段·北岸中心", [[1648, 1278], [1732, 1278], [1734, 1300], [1650, 1302]], [10, 14])
Z("cbd", "Aurea 金区（旧货场改）", [[1722, 1276], [1768, 1276], [1770, 1328], [1736, 1330]], [10, 14])
Z("cbd", "站房上盖与夹巷市场", [[1734,1286],[1751,1286],[1753,1304],[1735,1302]], [12,14])
Z("res", "东岸住宅", [[1736, 1332], [1770, 1330], [1772, 1366], [1738, 1366]], [13, 14])
Z("newd", "Nova 新南岸（整齐街坊）", [[1690, 1394], [1762, 1385], [1765, 1440], [1700, 1440]], [13, 14])
Z("park", "河口潮汐公园", [[1598, 1410], [1618, 1410], [1618, 1468], [1600, 1468]], [13, 14])
Z("newd", "Clivo 缓坡台地住宅", [[1768, 1240], [1795, 1240], [1795, 1330], [1772, 1330]], [13, 14])
Z("park", "滨河步道绿带", [[1622, 1384], [1640, 1384], [1640, 1404], [1620, 1404]], [13, 14])
Z("resort", "度假屋", [[1518, 1390], [1544, 1392], [1546, 1412], [1500, 1428], [1500, 1416]], [14, 14])
Z("resort", "海滩酒店", [[1548, 1406], [1584, 1404], [1584, 1424], [1550, 1422]], [14, 14])

# streets: early paths
LN("path", [[1640, 1376], [1641, 1340], [1646, 1290], [1650, 1218]], [1, 3], "北行小径")
LN("path", [[1645, 1396], [1648, 1440], [1652, 1530]], [1, 3])
LN("path", [[1650, 1370], [1700, 1374], [1740, 1362], [1775, 1352]], [1, 3], "河岸径")
# period-4 roads = later trunk alignments
LN("road", [[1641, 1341], [1644, 1290], [1650, 1218]], [4, 14], "北道→大道 Via Magna")
LN("road", [[1645, 1413], [1648, 1460], [1652, 1535]], [4, 14], "南道")
LN("road", [[1671, 1374], [1700, 1376], [1730, 1366], [1774, 1352]], [4, 7], "东河街")
LN("ring", wall + [wall[0]], [5, 14], "拆墙环路")
LN("road", [[1620, 1300], [1700, 1300], [1768, 1296]], [5, 14], "横街 Via Transversa")
LN("road", [[1720, 1240], [1722, 1300], [1740, 1332], [1745, 1390], [1745, 1480]], [5, 14], "东大道")
LN("road", [[1625, 1440], [1700, 1436], [1765, 1440]], [7, 14], "南台大街")
LN("rail", [[1745, 1215], [1748, 1300], [1735, 1314]], [6, 9], "北线入城")
LN("rail", [[1735, 1314], [1725, 1340], [1726, 1400], [1735, 1470], [1740, 1535]], [7, 9], "南线过河")
LN("rail", [[1748, 1300], [1770, 1335], [1790, 1352], [1810, 1360]], [7, 9], "齿轨入峡")
LN("tram", [[1650, 1220], [1644, 1300], [1642, 1340], [1645, 1413], [1650, 1490]], [7, 9], "有轨电车1线")
LN("tram", [[1620, 1300], [1768, 1296]], [7, 9], "有轨电车2线")
LN("metro", [[1650, 1218], [1644, 1300], [1642, 1340], [1645, 1413], [1652, 1535]], [10, 14], "地铁1线（大道下）")
LN("metro", [[1620, 1300], [1768, 1296], [1790, 1352]], [10, 14], "地铁2线（横街下）")
LN("rail", [[1745, 1215], [1748, 1290]], [10, 14], "北线（入地）")
LN("rail", [[1740, 1535], [1735, 1470]], [10, 14], "南线（入地）")
LN("heat", [[1600, 1450], [1645, 1413], [1645, 1377], [1644, 1300], [1700, 1300], [1748, 1300]], [10, 14], "核能供热干管")
LN("road", [[1645, 1413], [1625, 1430], [1606, 1440]], [9, 14], "港口斜街")
LN("road", [[1625, 1370], [1645, 1375], [1671, 1374]], [4, 14], "河口街")
LN("expressway", [[1606, 1418], [1640, 1402], [1700, 1394], [1745, 1385], [1790, 1360]], [9, 12], "滨河高架快速路")
LN("road", [[1640, 1392], [1700, 1392], [1745, 1385]], [13, 14], "滨河林荫步道")
LN("road", [[1700, 1376], [1745, 1366]], [9, 14], "北滨河街")
LN("dam", [[1620, 1372], [1622, 1392]], [9, 12], "河口潮闸坝")
LN("expressway", [[1606, 1418], [1575, 1400], [1548, 1378]], [9, 14], "西渡大桥")
LN("expressway", [[1548, 1378], [1520, 1372], [1495, 1365]], [9, 14])
LN("expressway", [[1604, 1470], [1602, 1500], [1601, 1535]], [14, 14], "机场大桥")
LN("ramp", [[1580, 1403], [1576, 1408], [1572, 1414]], [14, 14], "卢马岛出口")
RING = [[1577, 1416], [1560, 1414], [1546, 1411], [1540, 1400], [1531, 1396], [1524, 1404], [1516, 1414], [1506, 1421],
        [1500, 1431], [1503, 1441], [1510, 1449], [1516, 1457], [1527, 1463], [1541, 1467], [1556, 1467], [1563, 1458],
        [1569, 1441], [1576, 1430], [1577, 1416]]
LN("ringroad", RING, [14, 14], "卢马环岛路（含跨湾小桥）")
LN("road", [[1647,1334],[1650,1314],[1662,1303],[1674,1312],[1688,1315],[1703,1303],[1715,1304],[1730,1318],[1731,1344],[1720,1359],[1703,1365],[1680,1367],[1670,1363],[1663,1350],[1653,1343],[1647,1334]], [13,14], "环湖缓坡步道")
LN("ferry", [[1621, 1381], [1595, 1392], [1580, 1402]], [2, 13], "卢马渡")
LN("ferry", [[1625, 1378], [1560, 1350], [1520, 1340]], [5, 8], "西岸汽渡")
LN("ferry", [[1600, 1500], [1580, 1470], [1562, 1446]], [14, 14], "电池渡轮")
# bridges over Kova
BR("wood", 1645, [2, 3], "老木桥")
BR("stone", 1645, [4, 14], "老石桥（沿用）")
BR("stone", 1700, [5, 14], "新桥")
BR("rail", 1726, [7, 9], "铁路桥")
BR("tram", 1672, [7, 9], "电车桥")
BR("ped", 1672, [10, 14], "旧电车桥步道")
BR("lift", 1745, [9, 14], "东大道桥")
BR("ped", 1659, [13, 14], "摩天轮步行桥", half=7)
LN("path", [[1670,1363],[1656.5853,1368.0182],[1659,ry(1659)-7]], [13,14], "摩天轮广场")
LN("path", [[1659,ry(1659)+7],[1659,1392]], [13,14], "南岸桥头")
BR("ped", 1622, [13, 14], "潮汐桥（拆坝改桥）", half=11)
# markers
M("fire", "冬火营地", 1638, 1365, [1, 1])
M("weir", "鱼梁", 1624, 1380, [1, 3])
M("seal", "海豹营", 1506, 1432, [1, 3])
M("market", "诺拉集市", 1636, 1362, [2, 14])
M("mill", "峡口水磨", 1772, 1356, [2, 6])
M("granary", "冬仓修院", 1630, 1352, [3, 14])
M("light", "卢马灯塔", 1520, 1410, [4, 14])
M("hall", "议事厅", 1648, 1368, [4, 14])
M("gas", "煤气厂", 1728, 1415, [5, 9])
M("station", "中央车站", 1742, 1300, [6, 9])
M("station", "中央车站（地下）", 1700, 1300, [10, 14])
M("power", "峡口水电站", 1785, 1356, [7, 14])
M("war", "战时防空站", 1690, 1340, [8, 8])
M("plan", "百年规划纪念碑", 1644, 1292, [9, 14])
M("dam", "潮闸坝（含公路）", 1621, 1382, [9, 12])
M("heat", "供热站", 1606, 1455, [10, 12])
M("tower", "金区塔楼", 1748, 1300, [10, 14])
M("tower", "烂尾塔（停工）", 1700, 1288, [12, 12])
M("museum", "航天与能源馆", 1725, 1420, [11, 14])
M("wheel", "摩天轮（湖岸陆地）", 1656.5853, 1368.0182, [13, 14])
M("pier", "卢马码头", 1564, 1438, [14, 14])
M("beach", "公共海滩（湾内）", 1536, 1447, [14, 14])

# ---------------------------------------------------------------- periods
PER = [
 ("1500–1200年前", "双岸初火"), ("1200–900年前", "木桥成镇"), ("900–600年前", "寒期退缩"),
 ("600–300年前", "石桥城墙"), ("300–250年前", "气井与拆墙"), ("250–200年前", "铁路入城"),
 ("200–150年前", "电车与齿轨"), ("150–100年前", "北境战事"), ("100–50年前", "百年规划"),
 ("50–40年前", "合成甲烷"), ("40–30年前", "航天与金区"), ("30–20年前", "停滞十年"),
 ("20–10年前", "拆坝挖湖"), ("10年前至今", "机场岛与卢马"),
]
NOTES = json.loads((HERE / "notes.json").read_text())
periods = []
for i, (t, title) in enumerate(PER, start=1):
    periods.append({"n": i, "time": t, "title": title, "use_modern": i == 14,
                    "plate_regional": 27 + 2 * i, "plate_local": 28 + 2 * i,
                    "regional_notes": NOTES[str(i)]["R"], "local_notes": NOTES[str(i)]["L"],
                    "kept": NOTES[str(i)]["kept"], "removed": NOTES[str(i)]["removed"]})

plan = {
 "meta": {"world": "Velnar 韦尔纳", "city": "Kovik 科维克", "river": "Kova 科瓦河", "map_px": N, "m_per_px": 16,
          "local_bbox": LB, "snowline_m": 900,
          "data": "../base/{base,modern,water,river.csv}; 01–13 base, 14 modern (Aernova airport island)",
          "studio_constraints": {"7": "河口潮闸坝 9–12 期存在，13 期拆坝改潮汐桥", "8": "沼泽→草场→练兵场/货场→中央公园→13 期挖为中央湖，摩天轮在西南岸陆地，缓坡岸",
                                  "12": "14 期西渡大桥增设卢马岛出口，环岛路、公共海滩、码头、度假屋、酒店",
                                  "1": "13 期 Clivo 缓坡台地柔化城市与北岸悬崖之间的坡", "3/5": "13 期起山峰划入保护区",
                                  "9": "多尔萨山脊", "10": "巴萨丘陵（<1000 m）", "11": "北湾为海",
                                  "13": "泰诺河：马格纳湖北流入北洋", "14": "斯卡河：出斯卡伦湖西北角绕山脊入内海",
                                  "15": "千湖原小湖群", "16": "瓦尔肯双湖"}},
 "places": places, "geo_labels": geo_labels, "nature": nature, "river": river,
 "regional": {"lines": R_lines, "zones": R_zones, "icons": R_icons},
 "local": {"zones": L_zones, "lines": L_lines, "bridges": L_bridges, "markers": L_marks},
 "periods": periods,
}
(HERE / "plan.json").write_text(json.dumps(plan, ensure_ascii=False, indent=1))
print("plan.json written:", len(R_lines), "regional lines,", len(L_zones), "local zones")
