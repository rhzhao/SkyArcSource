"""Rebuild the fused city from the 146 field notes. Set ATLAS_SURVEY as in atlas145.py."""

import json, sys
from scipy.interpolate import CubicSpline
from scipy.ndimage import label
from shapely.ops import substring, nearest_points
import atlas145 as a
from atlas145 import P, ROOT, west, transport as tr, architecture, leisure, docks, parks, nora
from mesh import *

dest = ROOT / "graphics/assets/atlas147"
dest.mkdir(exist_ok=True)
notes = json.loads((ROOT / "fixtures/world/Notes146.json").read_text())
marks = {n["id"]: [(p["x"], p["z"]) for p in n["points"]] for n in notes["annotations"]}
assert set(marks) == set(range(1, 29)) - {8, 11}


def area(i):
    return Polygon(marks[i]).buffer(0).simplify(3)


def pin(i):
    return marks[i][0]


def curve(coords):
    pts = np.array(coords)
    s = np.r_[0, np.linalg.norm(np.diff(pts, axis=0), axis=1).cumsum()]
    return LineString(CubicSpline(s, pts, bc_type="natural")(np.unique(np.r_[s, np.arange(0, s[-1], 4)])))


def obj(g):
    return dict(geometry=sh.geometry.mapping(g))


# Keep raster and water mesh on the same diagonal as the collision sampler.
h = a.height[1190:1512, 1540:1832]
stage = a.grade[:, :, 1]
Z, X = np.mgrid[-5536:-384:16, 64:4736:16]
grid = sh.points(X, Z)


def blend(g, target, shoulder):
    t = np.clip(1 - sh.distance(grid, g) / shoulder, 0, 1)
    h[:] += (target - h) * t * t * (3 - 2 * t)


def clear(g, bit):
    x, z, r, b = g.bounds
    i, j = max(0, int((x + 510) / 4)), max(0, int((z + 5630) / 4))
    k, l = min(1280, int((r + 510) / 4) + 2), min(1280, int((b + 5630) / 4) + 2)
    sh.prepare(g)
    window = a.zones[j:l, i:k]
    mask = sh.contains_xy(g, np.arange(i, k)[None, :] * 4 - 510, np.arange(j, l)[:, None] * 4 - 5630)
    window[mask & (window == 0)] = bit


# 27. Close the marine inlet with a curved rock saddle. The former inner
# arm becomes a lake with a southern outlet, not a second mouth to the north.
ridge = curve([(2630, -4900), (2850, -4880), (3060, -4870), (3220, -4895)])
dist = sh.distance(grid, ridge)
pool = (Z >= -4880) & (Z <= -4352) & (X >= 2752) & (X <= 3472)
h[pool] = np.maximum(h[pool], 8 + np.cos(X[pool] / 36) * 2)
# Smooth the seaward foot as well, without trapping a second strip of sea.
h[:] = np.maximum(h, np.where(dist < 162, 35 - 0.0039 * dist**2, -400))
rim = (Z >= -4900) & (Z <= -4352) & (X >= 2736) & (X <= 3488)
stage[rim] = 20.5
# Round the southern shore and daylight the stream into the basin.
pool_axis = curve([(3090, -4760), (3170, -4728), (3250, -4615), (3319, -4555), (3343, -4460)])
pool_d = sh.distance(grid, pool_axis)
pool_s = sh.line_locate_point(pool_axis, grid, normalized=True)
shore_d = pool_d - np.interp(pool_s, [0, 0.25, 0.51, 0.84, 1], [45, 97, 84, 80, 36])
h[pool] = np.maximum(h[pool], np.minimum(22.05, 20.5 + 0.17 * shore_d[pool]))
h[pool] = np.minimum(
    h[pool], np.maximum(8.5, 20.5 + 0.24 * shore_d[pool]) + np.maximum(0, shore_d[pool] - 24) * 3
)
h[rim & (X > 3400)] = np.maximum(h[rim & (X > 3400)], 22.5)
# Feather the west bank into the plateau. Avoid exposed edges on the water mesh.
h[rim & (X < 2950)] = np.maximum(h[rim & (X < 2950)], (22.05 + (2950 - X) * 0.01)[rim & (X < 2950)])
h[rim & (Z >= -4400)] = np.maximum(h[rim & (Z >= -4400)], 22.05)
fall = curve(
    [
        (3318, -5192),
        (3357, -5132),
        (3360, -5050),
        (3296, -5011),
        (3250, -4912),
        (3195, -4817),
        (3127, -4811),
    ]
)
east = curve(
    [
        (3343, -4460),
        (3330, -4340),
        (3180, -4300),
        (3130, -4200),
        (3190, -4140),
        (3250, -4030),
        (3280, -3890),
        (3240, -3810),
        (3040, -3780),
        (2900, -3720),
        (2775, -3580),
    ]
)
arm = curve([(2936, -2594), (2959, -2680), pin(26), (2950, -2880), (2860, -2990)])
westarm = curve([(1840, -2526), (1864, -2600), pin(28), (1860, -2780), (1925, -2872)])


def carve(line, radius, levels, rock=False):
    d = sh.distance(grid, line)
    near = d < radius + (69 if rock else 19)
    t = sh.line_locate_point(line, grid[near], normalized=True)
    y = np.interp(t, *zip(*levels))
    u = d[near]
    bank = y + np.clip((u - radius) * (0.52 if rock else 0.21), -6, 17 if rock else 2.45)
    if rock:
        edge = np.clip((u - radius - 19) / 50, 0, 1)
        h[near] = bank + (h[near] - bank) * edge * edge * (3 - 2 * edge)
    else:
        h[near] = np.minimum(h[near], bank)
    water = stage[near]
    water[u < radius + 19] = y[u < radius + 19]
    stage[near] = water
    clear(line.buffer(radius + 12), 8)


carve(
    fall,
    24,
    [(0, 293), (0.27, 222), (0.40, 209), (0.48, 191), (0.55, 58), (0.68, 35), (0.87, 20.5), (1, 20.5)],
    True,
)
inlet = curve([(3175, -4814), (3127, -4811), (3100, -4768), (3140, -4744)])
carve(inlet, 21, [(0, 20.5), (1, 20.5)])
clear(pool_axis.buffer(115), 8)
carve(east, 23, [(0, 20.5), (0.08, 20.5), (0.91, 19.6), (1, 19.6)])
for line in (arm, westarm):
    carve(line, 16, [(0, 20.85), (0.13, 20.85), (0.73, 19.6), (1, 19.6)])
channels = sh.union_all([arm, westarm]).buffer(22)

# The new station approach, the north flyover and the arterial to the offices.
F = docks.berth_frame(a.survey, G(P["berths"][0]))


def portbox(u, v, w, d):
    return Polygon(rect(*F.xy(u, v), w, d, F.a))


rail = curve(
    [F.xy(230, -190), F.xy(230, -265), (1240, -3905), (1293, -4090), pin(20), (1535, -4420), (1760, -4520)]
)
yard = portbox(233, 271, 82, 958)
blend(yard, 5.8, 19)
rail_s = sh.line_locate_point(rail, grid)
lift_at = rail.project(Point(pin(20)))


def track_level(s):
    return 6.38 + np.interp(s, [0, 330, lift_at, lift_at + 250, rail.length], [0, 0, 8.6, 21.5, 24])


rail_base = track_level(rail_s)
cut = rail.buffer(9)
blend(cut, np.minimum(h, rail_base - 0.55), 21)
offices = area(19).convex_hull.difference(rail.buffer(19))
blend(offices, 22.05, 20)
blend(cut, np.minimum(h, rail_base - 0.55), 18)
# Carry the old ring road beneath the rail ramp, reconnect at the east bend.
ring = curve(
    [
        (1235, -4117),
        (1300, -4196),
        (1359, -4244),
        (1470, -4294),
        (1580, -4293),
        (1645, -4270),
        (1706, -4225),
    ]
)
ring_s = sh.line_locate_point(ring, grid)
ring_grade = np.interp(
    ring_s, [0, ring.project(Point(pin(20))), ring.length - 160, ring.length], [6.5, 7.1, 22.05, 22.05]
)
blend(ring.buffer(13), ring_grade, 25)
# Cut the rail approach into the hillside. Beyond the marked lift keep a
# minimum clearance of 5.6 metres under the girder, including at the bend.
bed = np.where(rail_s < lift_at - 20, rail_base - 0.58, np.minimum(h, rail_base - 7.1))
blend(cut, bed, 17)
blend(ring.buffer(13), ring_grade, 20)
eastgate = curve(
    [
        (1104, -3774),
        (1160, -3790),
        pin(18),
        (1385, -3810),
        (1500, -3822),
        (1620, -3830),
        (1790, -3830),
        (1955, -3830),
        (2100, -3820),
    ]
)
gate_s = sh.line_locate_point(eastgate, grid)
gate_cross = eastgate.project(eastgate.intersection(rail))
gate_level = np.interp(gate_s, [0, gate_cross, gate_cross + 201], [6.5, 5.8, 22.05])
blend(eastgate.buffer(14), gate_level, 21)
green = area(16).union(G(P["sports"])).buffer(4).difference(a.lake.buffer(18))
square = sh.box(1566, -2825, 1646, -2761)
blend(square.buffer(15), 22.05, 17)
mall = Polygon([(1184, -2007), (1264, -2080), (1555, -2010), (1612, -1875), (1430, -1819), (1223, -1874)])
blend(mall, 22.05, 22)
bypass = curve([(1136, -1888), (1210, -1833), (1290, -1742), (1365, -1712), (1455, -1738), (1565, -1789)])
obsolete = LineString(
    [
        (1000, -1860),
        (1048, -1800),
        (1100, -1740),
        (1180, -1700),
        (1340, -1666),
        (1430, -1704),
        (1550, -1783),
    ]
)
for g, bit in [
    (yard, 1),
    (rail.buffer(16), 1),
    (offices, 2),
    (eastgate.buffer(10), 2),
    (green, 4),
    (sh.box(1150, -2650, 1475, -2355), 32),
    (G(P["bridges"][2]).buffer(14), 8),
    (sh.box(1868, -2718, 1990, -2650), 16),
    (mall.buffer(8), 64),
    (area(14).convex_hull.buffer(12), 8),
    (obsolete.buffer(32), 64),
    (bypass.buffer(22), 64),
    (area(13), 64),
    (sh.union_all([area(i).convex_hull for i in [22, 23, 24]]).buffer(11), 8),
]:
    clear(g, bit)

clear(curve([(1150, -4096), (1295, -4230), (1410, -4275), (1530, -4295), (1650, -4270)]).buffer(45), 2)
clear(ring.buffer(17), 2)
clear(LineString([(2950, -3775), (3052, -3810), (3110, -3798), (3200, -3751), (3308, -3722)]).buffer(23), 8)
clear(LineString([(2948, -3770), (2920, -3790), (2900, -3820)]).buffer(15), 8)
clear(LineString([(3032, -3930), (3098, -3837), (3125, -3760)]).buffer(16), 8)
# Only erase paving on the east bank, preserving unrelated survey sites.
east_meadow = Polygon(
    [(2920, -3705), (3100, -3752), (3255, -3700), (3380, -3696), (3380, -3370), (3000, -3390)]
)
clear(LineString([(2790, -3770), (2838, -3788), (2896, -3820)]).buffer(18), 8)
clear(LineString([(2670, -3780), (2780, -3774)]).buffer(14), 8)
clear(Polygon([(2436, -3620), (2495, -3775), (2630, -3778), (2560, -3599)]), 8)
clear(LineString([(1230, -3830), (1214, -3770), (1170, -3590)]).buffer(15), 2)
clear(LineString([(1515, -3250), (1550, -3560), (1600, -3800)]).buffer(17), 4)
clear(LineString([(2100, -3820), (2180, -3743), (2280, -3664), (2440, -3608)]).buffer(20), 8)
clear(LineString([(1120, -3790), (1272, -3809)]).buffer(18), 2)
clear(LineString([(1300, -3850), (1380, -4130), (1430, -4210)]).buffer(30), 2)
clear(area(7), 32)


def ground_files(edit=None,extra_soil=None):
    changed = h != a.orig[1190:1512, 1540:1832]
    a.grade[:, :, 0][changed] = h[changed]
    a.grade.tofile(dest / "grade.f32")
    a.zones.tofile(dest / "zones.bin")
    # Terrain material overrides must not remove buildings, lights or trees.
    soil = sh.union_all(
        [
            east_meadow, extra_soil,
            obsolete.buffer(83),
            rail.buffer(40),
            offices,
            green,
            G(P["oldTown"]).intersection(a.north).buffer(10),
            a.fair.buffer(15),
            sh.box(2300, -2610, 2840, -2360),
            G(P["southPark"]["pond"]).buffer(44),
        ]
    )
    sh.prepare(soil)
    np.packbits(
        sh.contains_xy(soil, np.arange(-510, 4608, 4)[None, :], np.arange(-5630, -512, 4)[:, None]),
        bitorder="little",
    ).tofile(dest / "soil.bin")
    # Check direct connectivity locally. The main river eventually reaches
    # the sea, so a world-wide connected component would yield a false pass.
    wet = h < np.nan_to_num(stage)
    c, _ = label(wet[:92, 160:225])
    assert c[35, 27] != c[45, 32] and c[45, 32] == c[67, 45] != 0
    water, _ = label(wet)
    ids = {
        water[(z + 5536) // 16, (x - 64) // 16]
        for x, z in [
            (3296, -5024),
            (3136, -4816),
            (3344, -4464),
            (2448, -3232),
            (1840, -2704),
            (2928, -2816),
        ]
    }
    assert len(ids) == 1 and 0 not in ids
    a.base(dest / "fused.z",edit)


def road(m, g, width=7):
    for line in parts(g):
        if line.length < 1:
            continue
        rows = tr.frame(m, line, 4)
        tr.strip(m, rows, -width / 2, width / 2, "000000", 25 if width >= 9 else 26, 0, True, 0.28, True)
        for side in (-1, 1):
            u = side * (width / 2 + 0.78)
            tr.strip(m, rows, u - 0.78, u + 0.78, "bdb4a4", 46, 1, True, 0.25)


def sculpture(m, x, z, y, pose):
    # Stepped granite drum and a patinated figure with a raised arm.
    for i, r in enumerate([4.2, 3.6, 2.9, 2.35]):
        m.cyl(x, z, y + i * 0.39, r, 0.42, "b9aea0", 48, n=12)
    m.cyl(x, z, y + 1.55, 1.8, 2.55, "807974", 48, n=8)
    f = docks.Frame(m, x, z, 0.42 * pose)
    c = "437061"
    for s in [-1, 1]:
        f.beam((s * 0.69, 0.25 * s, 4.1 + y), (s * 0.35, 0, 6.5 + y), 0.59, c, 0)
        f.beam(
            (s * 0.64, 0, 8.55 + y),
            (s * 1.94, 0.45, 8.55 + y + s * (1.6 if pose % 2 else 0.52)),
            0.41,
            c,
            0,
        )
    f.drum(0, 0, y + 6, 1.02, 2.88, c, 0.73, 0)
    f.drum(0, 0, y + 8.84, 0.51, 1.23, c, 0.57, 0)
    f.drum(0, 0, y + 10.06, 0.57, 0.29, c, 0.17, 0)


def heritage(m, revision=None):
    from shapely.affinity import translate

    town = G(P["oldTown"]).intersection(a.north).difference(a.fair)
    castle = G(a.history["castle"])
    wall = G(a.history["wall"]["reserve"])
    streets = [G(o).intersection(town) for o in P["roads"] if o["name"] != "西渡大桥"]
    # 04: three crooked lanes connecting the two sides of the merchant block.
    block = Polygon([(1248, -3056), (1402, -3065), (1392, -2880), (1370, -2840), (1295, -2840)])
    lanes = [
        LineString(p)
        for p in [
            [(1260, -3000), (1307, -2988), (1344, -3004), (1399, -2990)],
            [(1274, -2935), (1314, -2945), (1360, -2918), (1394, -2904)],
            [
                (1250, -3047),
                (1297, -3043),
                (1322, -3027),
                (1307, -2988),
                (1314, -2945),
                (1344, -2905),
                (1357, -2878),
                (1388, -2872),
            ],
        ]
    ]
    network = sh.union_all(streets)

    def snap(p):
        on_street = nearest_points(Point(p), network)[1]
        assert on_street.distance(Point(p)) < 2
        return on_street.coords[0]

    lanes = [LineString([snap(l.coords[0]), *l.coords[1:-1], snap(l.coords[-1])]) for l in lanes]
    streets.extend(lanes)
    streets = [g for s in streets for g in parts(s.difference(square.union(channels))) if g.length > 2]
    if revision:
        streets=revision.streets(streets)
    width = 3.2
    for line in streets:
        tr.path(m, line, width, "b3a58f", 0.22, step=4, lod=0)
    # 03: alternate paving courses; gable ends on all four edges face the square.
    m.prism(square, 21.7, 22.29, "9d8d7c", 48)
    for i in range(20):
        for j in range(16):
            m.box(
                1568 + i * 4,
                -2823 + j * 4,
                22.285,
                3.92,
                3.92,
                0.04,
                ["d6c9b3", "c8b9a5", "cebfa8"][(i + j) % 3],
                lod=1,
            )
    sculpture(m, 1606, -2793, 22.33, 1)
    m.nora_roofs = []
    perimeter = [LineString([u, v]) for u, v in pairs(contour(square))]
    route = sh.union_all(streets)
    reserved = sh.union_all(
        [
            castle.buffer(4),
            wall,
            channels,
            G(P["river"]).buffer(6),
            a.lake.buffer(15),
            square,
            route.buffer(width / 2 + 0.45),
        ]
    )
    low, high = area(5), area(7)
    # Keep the original 146 parcels and party walls, including irregular corner lots.
    # Only the square, block 04 and changes to the water network supersede them.
    divide = nora.lots(P)
    replace = sh.union_all([block, square.buffer(16, join_style=2), reserved])
    if revision:
        replace=replace.union(revision.civic)
    sh.prepare(replace)
    original = [(i, j, g) for i, hull in a.houses for j, g in enumerate(divide(hull))]
    saved = [(i, j, g) for i, j, g in original if not replace.intersects(g)]
    tree = sh.STRtree([g for i, j, g in saved])
    protected = replace
    built = []
    fronts = []
    counts = [0, 0]

    def house(g, key, original=None, style=None):
        control = random.Random(key)
        centre = (original if original is not None else g).centroid
        style = style or random.Random(key)
        levels = None
        if low.contains(centre):
            levels = control.randint(1, 4)
            counts[0] += 1
        if high.contains(centre):
            previous = random.Random()
            previous.setstate(style.getstate())
            previous.choice(architecture.BRICK)
            levels = previous.choice([3, 3, 4, 4, 4, 5]) + control.randint(2, 4)
            counts[1] += 1
        if revision and revision.double(g):
            if levels is None:
                previous=random.Random(0)
                previous.setstate(style.getstate())
                previous.choice(architecture.BRICK)
                levels=previous.choice([3,3,4,4,4,5])
            levels*=2
        architecture.town(m, g, style, True, levels)
        built.append(g)

    # Replay the 146 per-block style sequence even when a neighbour is replaced.
    styles = {}
    for i, j, g in original:
        if j == 0:
            r = random.Random(23187 + i)
        styles[i, j] = r.getstate()
        r.choice(architecture.BRICK)
        r.choice([3, 3, 4, 4, 4, 5])
        r.choice(architecture.TILE + architecture.SLATE)
        r.random()
        w, d = basis(g)[2:4]
        if g.area > 0.89 * w * d:
            for _ in range(2):
                r.randrange(3)
                if r.random() < 0.46:
                    r.randrange(3)
    extensions = []
    for index, (i, j, g) in enumerate(saved):
        x, z, w, d, t = basis(g)
        q = at(x, z, t)
        # A curb-facing end moves outward. Its rear wall, frontage and bearings stay fixed.
        dist, sign = min((Point(q(0, side * d / 2, 0)[::2]).distance(route), side) for side in [-1, 1])
        length = 0
        new = g
        if dist < 16 and g.distance(route) >= dist - 2.3:
            reach = min(5.6, dist - width / 2 - 0.85)
            for k in range(int(reach * 4), 0, -1):
                delta = sign * k / 4
                dx, dz = -sin(t) * delta, cos(t) * delta
                candidate = g.union(translate(g, dx, dz)).convex_hull.simplify(0.001)
                if protected.intersects(candidate):
                    continue
                neighbours = tree.query(candidate, predicate="intersects")
                if any(
                    n != index and candidate.intersection(tree.geometries[n]).area > 0.0001
                    for n in neighbours
                ):
                    continue
                if any(
                    candidate.intersection(other).area > 0.0001
                    for other in extensions
                    if candidate.intersects(other)
                ):
                    continue
                if m.range(candidate)[1] - m.range(candidate)[0] > 4.8:
                    continue
                new = candidate
                length = abs(delta)
                extensions.append(new)
                break
        if length:
            fronts.append(length)
        style = random.Random()
        style.setstate(styles[i, j])
        house(new, 23187 + i + 100000 * j, g, style)
    print(
        "146 retained / original, extended, median advance",
        len(saved),
        len(original),
        len(fronts),
        np.median(fronts),
    )
    land = town.union(high).difference(reserved).difference(sh.union_all(built).buffer(0.22))
    if revision:
        land=land.difference(revision.civic)
    sh.prepare(land)
    rng = random.Random(147)
    extra = []

    def frontage(line, setback, zone):
        n = max(1, round(line.length / 7.95))
        for j in range(n):
            s = line.length * (j + 0.5) / n
            b, c = line.interpolate(max(0, s - 1)), line.interpolate(min(line.length, s + 1))
            t = atan2(c.y - b.y, c.x - b.x)
            p = line.interpolate(s)
            for side in [-1, 1]:
                w = min(10, line.length / n - 0.28)
                if w < 6:
                    continue
                for d in (rng.uniform(16, 20), 14, 12):
                    x, z = at(p.x, p.y, t)(0, side * (d / 2 + setback), 0)[::2]
                    g = Polygon(rect(x, z, w, d, t))
                    if not zone.contains(g.centroid) or not land.covers(g):
                        continue
                    if any(g.intersects(v) for v in extra):
                        continue
                    floor, ceil = m.range(g)
                    if ceil - floor > 4.6 or floor < 4:
                        continue
                    extra.append(g.buffer(0.10, join_style=2))
                    house(g, 300000 + len(extra))
                    break

    rim = square.buffer(21)
    for edge in perimeter:
        frontage(edge, 0.9, rim)
    for line in lanes:
        frontage(line, 2.50, block)
    for line in streets:
        if line.distance(block) < 16:
            frontage(line, 2.5, block)
    coverage = sum(g.area for g in built)
    print("05,07 counts, new, total, area", counts, len(extra), len(built), round(coverage), flush=True)
    assert len(saved) > 0.85 * len(original) and len(fronts) > 300
    assert abs(sh.union_all(built).area - coverage) < 0.01
    assert min(counts) > 0
    assert all(g.distance(route) >= width / 2 + 0.44 for g in built)
    nora.build(m, P | dict(roads=list(map(obj, perimeter + streets))))
    if revision:
        revision.oldtown(m,built,route)
    else:
        tr.path(m, LineString([(1344, -2352), (1329, -2350), (1289, -2338)]), 6.4, lod=0)
        tr.path(m, LineString([(1790.76, -2454.24), (1789, -2420), (1798, -2376)]), 5.2, lod=0)
    m.keep_rise = 3.32
    west.city_wall(m, P)
    west.castle(m, a.history["castle"], P)
    west.lookout(m, G(a.history["lookout"]), P)
    if not revision:
        tr.streets(m, P | dict(roads=[], bridges=[b | dict(roadClass=0) for b in P["bridges"][:2]]), local=True)


def harbour(m):
    f = docks.berth_frame(m, G(P["berths"][0]))
    stacks = [
        obj(portbox(u, v, 18, 96))
        for u in (64, 87, 110, 133, 164, 187)
        for v in (-125, -20, 85, 190, 295, 400, 505)
        if G(a.port).covers(portbox(u, v, 18, 96))
    ]
    docks.build(m, P | dict(port=a.port | dict(cargoStacks=stacks)), cargo_only=True)
    m.prism(yard, -2.1, 6.18, "968e80", 48, "756f68")
    lines = []
    for j in range(6):
        u = 230 + j * 5.76
        line = LineString([f.xy(u, 526), f.xy(u, -80), f.xy(230, -190)])
        lines.append(obj(line))
        tr.tracks(m, tr.frame(m, line, 10, 6.38), 4.4)
    docks.intermodal(m, lines)
    # The through track terminates under the old station trainshed.
    for u in (230, 235.76):
        tr.tracks(m, tr.frame(m, LineString([f.xy(u, 526), f.xy(u, 738)]), 7, 6.38), 4.4)
    for u in (222, 244):
        f.box(u, 662, 6.22, 9.2, 173, 1.01, "c5baa6", 48)
        for v in range(590, 737, 12):
            f.box(u, v, 7.21, 0.58, 0.58, 6, "384242", 33)
        f.box(u, 662, 13.17, 11, 156, 0.65, "486e6d", 33)
    for v in (609, 644, 679, 714):
        g = portbox(263, v, 25, 34)
        m.prism(g, 5.6, 20.4, "a45c42", 54)
        architecture.roof(m, g, 20.4, 7.3, "bc6f52", "466361", 0, True)
        m.shell(g, 6, 22, "a45c42", 3)
        for offset in (-13, 13):
            f.box(276, v + offset, 6, 1.3, 2, 14.6, "dfca9e", 48)
    f.box(232, 749, 6, 67, 16, 12, "b57452", 54)
    f.box(277, 665, 6, 14, 14, 32, "97523b", 54)
    f.box(277, 665, 36, 16, 16, 2, "dfc8a4", 48)
    f.drum(277, 665, 38, 11, 16, "3c625c", 0, 0, 4)
    for side in (-1, 1):
        f.box(277 + 7 * side, 665, 29, 0.38, 5, 5, "eee2be")
        f.box(277 + 7.3 * side, 665, 31, 0.2, 3, 0.35, "273d43")
        f.box(277 + 7.3 * side, 665, 31, 0.2, 0.32, 2.44, "273d43")
    tr.path(m, LineString([f.xy(300, 740), f.xy(300, 584), (1000, -3036)]), 9, "c1ae95", 0.24, lod=0)
    rows = tr.frame(m, rail, 5, lambda x, z, s, total: track_level(s))
    tr.deck(m, [r for r in rows if r[0] > lift_at - 19], 6.8, posts=42, channel=ring.buffer(12))
    tr.strip(m, rows, -3.4, 3.4, "756d5c", 48, dy=-0.08)
    # Edge parapets and service walkway make the change to viaduct visible.
    for side in (-1, 1):
        tr.strip(m, rows, side * 2.5 - 0.64, side * 2.5 + 0.64, "8b8780", 48, dy=0.1)
    # Short approach street and heritage station forecourt.
    f.box(304, 667, 6.03, 31, 124, 0.28, "b7a28b", 48)
    for v in range(615, 725, 18):
        f.box(313, v, 6.32, 5, 12, 0.6, "8c8377", 48)
        m.tree(*f.xy(313, v), 9)
        m.lamp(*f.xy(290, v), 6.35)
    for u in [205, 191, 177, 163, 149]:
        for v in [645, 670, 695, 720, 745]:
            if not G(a.port["cruise"]).contains(Point(f.xy(u, v))):
                continue
            f.box(u, v, 6.03, 9, 18, 0.24, "a0937b", 48)
            m.tree(*f.xy(u, v), 11)
    for v in range(617, 738, 10):
        f.box(286, v, 6.05, 5.5, 1.6, 0.25, "c6b8a1", 48)
    tr.tracks(m, rows, 6.8)


def industrial(m, revision=None):
    # Preserve workshops on both sides of the new reserved rights of way.
    street_lines = [
        eastgate,
        ring,
        LineString([(1272, -3809), (1309, -3720), (1324, -3640)]),
        LineString([(1410, -3809), (1482, -4200), (1498, -4297)]),
        LineString([(1530, -3900), (1618, -4265)]),
        LineString([(1600, -3829), (1543, -3540), (1502, -3240)]),
    ]
    if revision:
        street_lines[5]=revision.edge_road
    for i in range(4):
        x = 1363 + 27 * i
        street_lines.append(LineString([(x, -3900 - i * 90), (1700, -3900 - i * 90)]))
    cut = sh.union_all([rail.buffer(12), offices, yard, *[l.buffer(9) for l in street_lines]])
    if revision:
        revision.mills(m,P,west,cut)
    else:
        for j, o in enumerate(a.district["buildings"]):
            if not G(o).intersects(cut):
                west.mill(m, o, j)
    for j, o in enumerate(a.district["chimneys"]):
        if not G(o).intersects(cut):
            west.chimney(m, G(o), j)
    west.promenade(m, G(a.district["walk"]), P)
    for i, line in enumerate(street_lines):
        road(m, line, 10 if i < 2 else 6.4)
    road(m, curve([(1235, -4117), (1229, -4086), (1220, -4056), (1182, -4057)]))
    road(m, curve([(1706, -4225), (1740, -4198), (1755, -4182)]), 10)
    road(m, LineString([(1314, -3884), pin(18)]))
    tr.path(m, LineString([(1241, -3702), pin(18)]), 5, lod=0)
    for o in P["roads"]:
        if o["name"] == "西渡大桥":
            continue
        road(m, G(o).intersection(G(a.district)).difference(cut), 6.4)
    rng = random.Random(19)
    n = 0
    for i in range(5):
        for j in range(7):
            x, z = 1340 + i * 18 + j * 43, -3856 - i * 90
            g = Polygon(rect(x, z, 31, 45, 0.17))
            if (
                not offices.covers(g)
                or g.intersects(rail.buffer(16))
                or any(g.distance(l) < 6 for l in street_lines)
            ):
                continue
            lo, y = m.range(g)
            high = y + 3.52 * rng.randint(4, 8)
            col = rng.choice(["96614b", "bc9374", "894e42", "a68d77"])
            m.prism(g, lo, high, col, 54, "706963")
            m.shell(g, y, high, col, 3)
            for level in [y + 3.8, high - 0.48]:
                m.box(x, z, level, 32, 46, 0.6, "d4bf9c", 48, 0.17)
            m.box(x, z, high, 14, 21, 2.9, "827970", 48, 0.17)
            n += 1
    # Cross streets continue to the existing east arterial.
    road(m, curve([(1695, -3899), (1704, -3930), (1739, -3970), (1748, -4080), (1753, -4190)]), 9)
    print("office blocks", n)
    assert n >= 4


def sports(m, revision=None):
    leisure._sports(m, P)
    for key in ("indoor", "outdoor"):
        g = G(P["sports"][key])
        plaza = g.buffer(19)
        m.prism(plaza, 21.12, 22.15, "bdb7aa", 48, "c7c1b4")
        border = g.buffer(13).exterior
        for s in range(12, int(border.length), 32):
            p, q = border.interpolate(s), border.interpolate(s + 1)
            yaw = atan2(q.y - p.y, q.x - p.x)
            m.box(p.x, p.y, 22.14, 11, 3.6, 0.58, "a09485", 48, yaw)
            m.box(p.x, p.y, 22.72, 10.6, 3.25, 0.3, "496339", 0, yaw)
            for k in range(-4, 5):
                x, _, z = at(p.x, p.y, yaw)(k, 0.35 * (-1) ** k, 0)
                m.cyl(x, z, 23, 0.72, 0.42, ["e1b850", "bd5145", "aa788f"][k % 3], lod=2, n=6)
    if not revision:
        tr.path(m, LineString([(1552, -3254), (1594, -3540), (1635, -3798)]), 5.3, lod=0)
    for i in range(-2, 3):
        x, z = 1580 - i * 8, -3459 + i * 55
        y = m.ground(x, z)
        m.cyl(x, z, y - 0.18, 13, 0.35, "e3ca9a", n=36)
        sculpture(m, x, z, y + 0.17, i)
    for i in [11, 12, 13]:
        tr.path(m, G(P["paths"][i]), 3.4)


def marina(m):
    # 24. The hotel opens south across the water. Two folded wings and
    # continuous balcony slabs keep the fifteen floors legible from the lake.
    f = docks.Frame(m, 2682, -3723, -0.24)
    for i in [-1, 0, 1]:
        wing = docks.Frame(m, *f.xy(i * 44, i * i * 6), f.a + 0.27 * i)
        wing.box(0, 0, 21, 44, 20, 46.05, "478192", 59, top="ddd4bb", shell=True)
        for j in range(15):
            wing.box(0, 1.2, 22.28 + j * 3, 44.8, 23.6, 0.42, "f0e5cf")
            wing.box(0, 12.7, 22.68 + j * 3, 44.6, 0.35, 0.9, "8fbab8", 33, 1)
        wing.box(0, -2, 67.05, 27, 11, 2, "d4c8b4", 48)
    f.box(0, 29, 21.5, 77, 26, 0.84, "e6d7bb")
    f.box(0, 29, 22.34, 62, 16, 0.15, "55b5c0", 33)
    pier = [(2688, -3684), (2695, -3636), (2695, -3558)]
    tr.path(m, LineString(pier), 4.5, "9e7756", level=20.44, lod=0)
    for z in [-3616, -3590, -3564]:
        m.box(2695, z, 20, 72, 2.1, 0.72, "ab865d", 48)
        for dx in [-30, -20, -10, 10, 20, 30]:
            x = 2695 + dx
            m.prism(Polygon(polar(x, z + 9, 2.4, 10, b=7)), 19.18, 20.75, "e1e4dc", 33)
            m.cyl(x, z + 9, 20.7, 0.12, 15, "e8dfd2", 33, n=6)
            if dx in (-20, 30):
                m.face([(x, z0, z + s) for z0, s in [(21.6, 9), (35, 9), (22, 15)]], "f8ebcc")


def lakeside(m, revision=None):
    shore = a.lake.buffer(18).exterior
    tr.path(m, shore.difference(channels), 5.3, "bfb59d", height=0.12, level=21.72, lod=0)
    planting = parks.Planting(m, P)
    parks.shores(m, P, planting, lake_only=True)
    planting.scatter(a.greenway.difference(a.lake.buffer(32)).difference(channels), 2100, (6.5, 15.5))
    tr.path(m, G(P["paths"][7]).difference(channels), 3.4)
    # 22/23. Retain the arc of the boulevard and feed the two streets
    # from the north into it. Stop at the waterfront promenade.
    boulevard = curve(
        [
            (2098, -3821),
            (revision.pin(17) if revision else (2170,-3746)),
            (2280, -3664),
            (2440, -3608),
            (2512, -3625),
            (2594, -3686),
            (2653, -3785),
        ]
    )
    cross = [
        curve([(2406, -3788), (2480, -3711), (2512, -3625)]),
        curve([(2530, -3785), (2566, -3697), (2594, -3686)]),
        curve([(2480, -3711), (2537, -3700), (2566, -3697)]),
    ]
    road(m, boulevard, 17)
    road(
        m,
        curve([(2527, -3787), (2586, -3777), (2648, -3785), (2720, -3781), (2780, -3768), (2806, -3770)]),
        7,
    )
    road(m, LineString([(2440, -3608), (2423, -3650), (2406, -3788)]), 6.4)
    for line in cross:
        road(m, line, 8)
    rng = random.Random(22)
    count = 0
    towers = []
    for s in range(72, 408, 37):
        p, q = boulevard.interpolate(s), boulevard.interpolate(s + 2)
        yaw = atan2(q.y - p.y, q.x - p.x)
        for off in [32, 71, 110]:
            x, z = at(p.x, p.y, yaw)(0, off, 0)[::2]
            w, d = rng.randint(18, 26), rng.randint(20, 27)
            g = Polygon(rect(x, z, w, d, yaw))
            if not area(22).convex_hull.buffer(10).covers(g) or a.lake.distance(g) < 24:
                continue
            lo, y = m.range(g)
            if any(g.distance(other) < 2 for other in towers):
                continue
            towers.append(g)
            height = rng.randint(5, 18) * 3.28
            col = rng.choice(["af846c", "a4a092", "baaa8f", "947160"])
            m.prism(g, lo, y + height, col, 56, "817871")
            m.shell(g, y, y + height, col, 3)
            m.box(x, z, y + height, w * 0.43, d * 0.54, 2.3, "a49c90", 48, yaw)
            for level in range(0, int(height / 3.28), 3):
                m.box(x, z, y + level * 3.28, w + 0.9, d + 0.9, 0.48, "d5c8b7", 48, yaw, 1)
            count += 1
    print("lakeside towers", count)
    assert count >= 6
    marina(m)
    # The eastern bank has a tree-lined path, kept clear of the water.
    for _ in range(540):
        x, z = rng.uniform(2950, 3340), rng.uniform(-3680, -3440)
        if not (a.lake.distance(Point(x, z)) > 39 and east.distance(Point(x, z)) > 60):
            continue
        if m.ground(x, z) > 21.5 and x < 3220 and z > -3645:
            planting.plant(x, z, rng.uniform(6, 12))
    if revision:
        revision.eastside(m)
    for coords, w in [
        ([(3192, -4389), (3246, -4328), (3301, -4265)], 19.2),
        (
            [
                (2784, -3770),
                (2838, -3788),
                (2896, -3820),
                (2936, -3777),
                (2980, -3793),
                (3052, -3810),
                (3110, -3798),
                (3184, -3757),
                (3260, -3729),
                (3345, -3721),
            ],
            19.2,
        ),
        ([(3030, -3946), (3074, -3882), (3114, -3797)], 10.8),
    ]:
        if revision and coords[0][1]>-4000:continue
        crossing = curve(coords)
        rows = tr.frame(m, crossing, 4, lambda x, z, s, L: 22.68 + 1.6 * sin(pi * s / L))
        tr.deck(m, rows, w, posts=39, channel=east.buffer(25))
        tr.strip(m, rows, -w / 2, w / 2, "000000", 24 if w > 11 else 25, road=True)
    for line in [arm, westarm]:
        # Reconnect the promenade where the two tributaries cut the ring.
        crossing = line.intersection(shore)
        if crossing.geom_type == "Point":
            s = shore.project(crossing)
            walk = substring(shore, s - 34, s + 34)
            rows = tr.frame(m, walk, 4, lambda x, z, t, L: 21.86 + 1.25 * sin(pi * t / L))
            tr.deck(m, rows, 5.3, posts=0, deep=0.54)
            tr.strip(m, rows, -2.65, 2.65, "bfb59d", 46)
    if revision:
        revision.island(m)
        return
    tr.path(m, curve([(2356, -2455), (2464, -2588), (2715, -2703), (2894, -2775)]), 4.8, lod=0)
    tr.path(m, curve([(2976, -2775), (3023, -2818), (3058, -2902)]), 4.8, lod=0)
    for line in [arm, westarm]:
        p = line.interpolate(0.41, normalized=True)
        g = LineString([(p.x - 41, p.y), (p.x + 41, p.y)])
        rows = tr.frame(m, g, 5, lambda x, z, t, L: 22.54 + 1.65 * sin(pi * t / L))
        tr.deck(m, rows, 5, posts=0)
        tr.strip(m, rows, -2.5, 2.5, "b9ae9b", 46)
    m.trees = [
        v
        for v in m.trees
        if not channels.intersects(Point(v[0], v[2]))
        and not green.intersects(Point(v[0], v[2]))
        and not (2050 < v[0] < 2800 and v[2] < -3480)
    ]


def rides(m):
    leisure._fair(m, P)
    for j in [2, 3]:
        tr.path(m, G(P["paths"][j]).difference(channels), 3.4)
    for q, w in [
        ([(2327, -2294), (2316, -2250)], 19.2),
        ([(2272, -2320), (2327, -2300), (2375, -2289)], 10.8),
    ]:
        tr.strip(
            m,
            tr.frame(m, LineString(q), 4, 22.71),
            -w / 2,
            w / 2,
            "000000",
            25 if w < 15 else 24,
            road=True,
        )
    tr.path(m, LineString([(2356, -2455), (2337, -2485), (2290, -2505)]), 8, lod=0)
    tr.path(m, LineString([(2337, -2485), (2240, -2546), (2160, -2603)]), 4.8, lod=0)
    # 21: separate piers on dry land, two tied arches over the main channel.
    g = G(P["bridges"][2])
    rows = tr.frame(m, g, 4, lambda x, z, s, L: 22.7 + 3.35 * sin(pi * s / L))
    tr.deck(m, rows, 17, posts=40, channel=G(P["river"]))
    tr.strip(m, rows, -8.5, 8.5, "000000", 24, road=True)
    for side in [-7.75, 7.75]:
        arch = [tr.pt(r, side, 19 * sin(pi * r[0] / g.length)) for r in rows]
        for b, c in zip(arch, arch[1:]):
            m.beam(b, c, 1.15, 1.35, "a65338", 33, 0)
        for r, b in zip(rows[2::2], arch[2::2]):
            m.beam(tr.pt(r, side), b, 0.23, 0.23, "676962", 33, 1)


def south(m):
    tr.streets(
        m, P | dict(roads=[o for o in P["roads"] if o["name"] == "西渡大桥"], bridges=[]), local=True
    )
    # Curve in to the surviving cross section at the measured survey grade.
    g = LineString([*bypass.coords, (1584.6, -1799.15), (1605.6, -1810.9)])
    rows = tr.frame(
        m, g, 4, lambda x, z, s, L: max(m.ground(x, z) + 0.4, 21.055 + 1.64 * s / L + 3.3 * sin(pi * s / L))
    )
    tr.deck(m, rows, 18.7, posts=30, deep=1.16, spacing=5)
    tr.strip(m, rows, -9.35, 9.35, "000000", 24, road=True)
    # Paved plaza and shopfronts parallel to the avenue, entry to the southeast.
    m.prism(mall, 20.9, 22.22, "adaba3", 48, "bbb7ae")
    f = docks.Frame(m, 1445, -1940, -0.48)
    for u, v, w, d, height in [(0, 0, 161, 87, 16), (-111, -39, 59, 78, 13)]:
        f.box(u, v, 22.22, w, d, height, "c6b397", 56, top="827f76", shell=True)
        f.box(u, v, 22.23 + height, w + 2, d + 2, 0.83, "d9d3c3")
        f.box(u, v, 23.1 + height, w * 0.65, d * 0.32, 2.3, "8da7a5", 59)
    for v in [-30, -15, 0, 15, 30]:
        f.box(81, v, 22.24, 2.7, 13, 13.8, "416778", 59)
        f.box(83, v, 22.24, 1, 1.2, 15.8, "eee2ce", 48)
    f.box(87, 0, 29, 16, 54, 0.9, "ac673b", 33)
    f.box(81, 0, 37, 6, 43, 3.6, "a45232")
    # Secondary entrance on the long facade, fluted bays and a glass canopy.
    for u in range(-72, 80, 12):
        f.box(u, 44, 22.3, 10, 1.6, 11.7, "436476", 59)
        f.box(u + 5.6, 44, 22.3, 0.8, 2.1, 15.3, "bc8c65", 48)
    f.box(0, 48, 30, 48, 10, 1.1, "497079", 33)
    f.box(0, 44, 34, 34, 3, 5.5, "ac5f36")
    for u in (-20, -10, 0, 10, 20):
        f.box(u, 51, 22.3, 0.72, 0.72, 7.7, "62635e", 33)
    for u in (-60, -34, 34, 60):
        f.box(u, 61, 22.25, 18, 5, 0.52, "a38c78", 48)
        f.box(u, 61, 22.78, 17, 4, 1.1, "6b8245")
    m.plane(Polygon(rect(1531, -1932, 110, 13, 0.52)), 22.36, "dbc7ac", 46)
    for j in range(3):
        for k in range(9):
            x, z = 1228 + j * 27, -1994 + k * 12
            if not mall.buffer(-9).contains(Point(x, z)):
                continue
            m.box(x, z, 22.23, 12, 0.21, 0.03, "e5ddc9", lod=1)
            if k % 4 == 0:
                m.lamp(x, z, 22.25)
    for x, z in [(1380, -1846), (1470, -1850), (1550, -1872), (1340, -2036)]:
        m.cyl(x, z, 22.23, 7, 0.6, "89806f", 48)
        m.tree(x, z, 8)


if __name__ == "__main__":
    jobs = [ground_files, harbour, industrial, sports, lakeside, rides, heritage, south]
    for i, fn in enumerate(jobs):
        if sys.argv[1:] and str(i) not in sys.argv[1:]:
            continue
        if i == 0:
            ground_files()
            continue
        m = Mesh(a.height)
        fn(m)
        print(i, fn.__name__, m.faces, flush=True)
        (dest / f"{i:02}.lights").write_bytes(np.array(m.beacons, "<f4").tobytes())
        (dest / f"{i:02}.z").write_bytes(m.packed())
