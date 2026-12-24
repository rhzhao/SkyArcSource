"""Apply the 29 numbered Notes147 edits to the fused city; see README148.md."""

import json
import os
import sys
from shapely.ops import substring
import revision147 as prev
from revision147 import (
    a,
    P,
    ROOT,
    tr,
    architecture,
    leisure,
    docks,
    curve,
    road,
    clear,
    blend,
    stage,
    h,
    grid,
    X,
    Z,
    fall,
    east,
    arm,
    westarm,
    channels,
)
from mesh import *
from mill148 import build as mills

dest = ROOT / "graphics/assets/atlas148"
dest.mkdir(exist_ok=True)
prev.dest = dest
notes = json.loads((ROOT / "fixtures/world/Notes147.json").read_text())
marks = {n["id"]: [(p["x"], p["z"]) for p in n["points"]] for n in notes["annotations"]}
assert set(marks) == set(range(1, 30))


def area(i):
    return Polygon(marks[i]).buffer(0).simplify(2)


def pin(i):
    return marks[i][0]


def poly(points):
    return Polygon(points)


def cell(x, z, w, d, yaw=0):
    return Polygon(rect(x, z, w, d, yaw))


def disc(x, z, r):
    return Point(x, z).buffer(r)


def unite(*gs):
    return sh.union_all(gs)


stone = "d4c7af"
iron = "36434a"
brass = "c99243"
slate = "405868"
red = "ac553c"
snow = "f0ebe0"
teal = "388e8e"
temple = area(9).convex_hull
hall = poly([(1291, -2840), (1363, -2833), (1336, -2723)])
civic = unite(temple, hall).buffer(1)
fronts = area(12)
edge_road = curve(
    [
        (1690, -3830),
        (1629, -3815),
        (1571, -3750),
        (1556, -3647),
        (1524, -3446),
        (1485, -3233),
        (1506, -3199),
    ]
)
sportsland = unite(area(13).buffer(2), G(P["sports"])).difference(a.lake.buffer(21))
opera = poly(
    [
        (1818, -2089),
        (1870, -2157),
        (1920, -2195),
        (2002, -2231),
        (2084, -2201),
        (2055, -2135),
        (2086, -2021),
        (1895, -2015),
    ]
)
shops = area(4).buffer(3).difference(opera)
flats = poly(
    [
        (1813, -2414),
        (1917, -2417),
        (2010, -2395),
        (2092, -2320),
        (2085, -2222),
        (2007, -2240),
        (1958, -2250),
        (1867, -2302),
    ]
)
site = area(6).convex_hull
wood = cell(*pin(7), 123, 121, 0.29)
small = area(29).convex_hull.buffer(-5).buffer(5)
island_road = curve(
    [
        (2356.56, -2455.24),
        (2443, -2489),
        (2522, -2555),
        (2670, -2627),
        (2780, -2650),
        (2910, -2707),
        (3010, -2771),
        (3140, -2818),
        (3272, -2796),
        (3367, -2766),
    ]
)
rail = curve(
    [
        (1760, -4520),
        (1903, -4582),
        pin(27),
        (2250, -4715),
        (2460, -4735),
        (2635, -4788),
        (2782, -4880),
        (2870, -4957),
        pin(25),
    ]
)
north = poly(
    [
        (2775, -4108),
        (2979, -4041),
        (3080, -3952),
        (3157, -3860),
        (3383, -3856),
        (3395, -3700),
        (3344, -3665),
        (3344, -3480),
        (3183, -3440),
        (2781, -3736),
    ]
)
cbd = poly(
    [
        (2882, -3637),
        (3130, -3602),
        (3210, -3455),
        (3210, -3098),
        (3090, -2950),
        (2946, -2878),
        (2911, -3100),
    ]
)
artery = curve(
    [
        (2853, -3797),
        (2873, -3759),
        (2921, -3650),
        (3000, -3540),
        (3040, -3380),
        (3051, -3200),
        (3018, -3046),
        (2971, -2883),
        (2986, -2806),
        (2994, -2760),
    ]
)
spine = curve(
    [
        (3114, -3797),
        (3120, -3654),
        (3150, -3510),
        (3155, -3388),
        (3167, -3231),
        (3137, -3080),
        (3061, -2930),
        (3054, -2794),
    ]
)
bridge = curve(
    [
        (2784, -3770),
        (2838, -3788),
        (2896, -3820),
        (2936, -3777),
        (2980, -3793),
        (3052, -3810),
        (3114, -3797),
        (3184, -3757),
        (3260, -3729),
        (3345, -3721),
        (3404, -3721),
    ]
)
streetnet = [
    artery,
    spine,
    bridge,
    curve([(3052, -3810), (2985, -3930), (2925, -4055), (2877, -4121)]),
    curve([(3114, -3797), (3074, -3882), (3030, -3946), (3016, -4000)]),
    curve([(2812, -4111), (2820, -3916), (2820, -3780)]),
    curve([(2794, -3930), (2840, -3938), (2985, -3930), (3044, -3924)]),
    curve([(2919, -3653), (3045, -3658), (3120, -3654), (3250, -3650), (3349, -3648), (3366, -3721)]),
    curve([(3220, -3740), (3220, -3570), pin(21), (3239, -3465)]),
    curve([(2954, -3481), (3055, -3480), (3154, -3473), pin(21), (3213, -3429)]),
    curve([(2984, -3364), (3100, -3360), (3193, -3356), (3283, -3394)]),
    curve([(2986, -3235), (3103, -3234), (3212, -3232), (3270, -3226)]),
    curve([(2975, -3110), (3078, -3107), (3180, -3087), (3242, -3018)]),
    curve([(2940, -2983), (3040, -2973), (3108, -2965), (3141, -2924)]),
]
oldbridge = G(P["bridges"][1])


# Raise the drowned cleft in the north, feathering the saddle into the existing rock.
def ground():
    s = sh.line_locate_point(rail, grid)
    peak = 182 * np.exp(-(((X - 3050) / 220) ** 2) - ((Z + 5185) / 199) ** 2) + 104 * np.exp(
        -(((X - 2940) / 238) ** 2) - ((Z + 5060) / 184) ** 2
    )
    weight = (
        np.clip((X - 2650) / 190, 0, 1)
        * np.clip((3240 - X) / 120, 0, 1)
        * np.clip((-4770 - Z) / 158, 0, 1)
        * np.clip((Z + 5450) / 155, 0, 1)
    )
    patch = (X > 2700) & (X < 3230) & (Z < -4840) & (Z > -5400)
    hill = np.maximum(h, peak + 10 * np.sin(X / 57) * np.cos(Z / 61))
    patchweight = np.maximum(
        weight,
        np.clip((peak - 10) / 26, 0, 1) * np.clip((3230 - X) / 54, 0, 1) * np.clip((-4840 - Z) / 85, 0, 1),
    )
    h[patch] += (hill[patch] - h[patch]) * patchweight[patch]
    stage[patch & (X < 3170)] = np.nan
    # An open cut to the tunnel mouth, followed by a solid hillside.
    approach = substring(rail, rail.length - 398, rail.length)
    d = sh.distance(grid, approach)
    target = track_y(s) - 2
    t = np.clip((42 - d) / 24, 0, 1) * np.clip((rail.length - s - 6) / 15, 0, 1)
    h[:] = h + (np.minimum(h, target) - h) * t
    # Retire the perched strip of old river which used to meet the curtain.
    stage[(X >= 3840) & (X < 3952) & (Z > -2855) & (Z < -2708)] = np.nan
    # Three posts across the chute. Water is 3 m above the middle post and
    # 7 m below both banks. Linear interpolation yields 2 * 16 * 3/10 = 9.6 m.
    d = np.abs(X - 3264)
    core = (d <= 32) & (Z >= -4992) & (Z <= -4960) & np.isfinite(stage)
    bank = np.minimum(12, d * 0.625 - 3)
    h[core] = stage[core] + bank[core]
    edge = (d <= 32) & ((Z == -4944) | (Z == -5008)) & np.isfinite(stage)
    h[edge] += 0.48 * (stage[edge] + bank[edge] - h[edge])
    shoulder = (Z == -5008) & (X >= 3264) & (X <= 3312)
    h[shoulder] = stage[shoulder] - 3
    for zz in (-4992, -4976, -4960):
        j = (zz + 5536) // 16
        assert np.allclose((stage - h)[j, 199:202], [-7, 3, -7], atol=0.001)

    for region, bit in [
        (shops, 64),
        (area(18), 8),
        (opera.buffer(5), 64),
        (flats.buffer(2), 64),
        (site.buffer(4), 64),
        (wood, 64),
        (edge_road.buffer(8), 4),
        (sportsland, 4),
        (north, 8),
        (cbd, 8),
        (island_road.buffer(13), 8),
        (unite(*streetnet).buffer(10), 8),
        (rail.buffer(15), 2),
        (disc(*pin(27), 28), 2),
        (small.buffer(27), 64),
        (oldbridge.buffer(14), 32),
        (disc(*pin(16), 67), 8),
        (sh.box(3799, -2855, 3935, -2708), 8),
        (disc(2327, -2661, 52), 8),
    ]:
        clear(region, bit)
    blend(opera.buffer(2), 22.05, 7)
    blend(wood, 22.05, 10)
    blend(small.buffer(9), 22.3, 13)
    assert a.height[round(-5032 / 16) + 1536, round(2960 / 16) + 1536] > 40
    prev.ground_files(
        survey,
        unite(
            wood,
            small.buffer(39),
            north,
            cbd,
            island_road.buffer(15),
            sportsland,
            shops,
            flats,
            site,
            area(18),
            rail.buffer(18),
        ),
    )


def track_y(s):
    return 30.38 + np.asarray(s) * 0.018


def survey(v, t, bits, keep, arrays):
    # Keep surveyed streets where the blocks change use. Trim whole owned sites
    # through a.zones, then spare road triangles at crossings and below the viaduct.
    q = v[t[:, 0]]
    x, y, z = q[:, :3].T
    subset = np.flatnonzero(
        ((x > 1400) & (x < 2750) & (z > -2420) & (z < -1990)) | ((x > 1700) & (x < 2730) & (z < -4400))
    )
    subset = subset[np.isin(q[subset, 9], [24, 25, 26, 27])]
    bits[subset] = 0
    # Continue existing lanes up to the new avenues. Retain the original
    # triangles on the far side of every join, with a short overlap at the seam.
    endpoints = [line.coords[-1] for line in streetnet[2:7] + streetnet[8:]] + [
        island_road.coords[-1],
        streetnet[6].coords[0],
        streetnet[5].coords[0],
    ]
    joins = unite(*[disc(x0, z0, 24) for x0, z0 in endpoints])
    near = np.flatnonzero(
        (x > 2750) & (x < 3490) & (z < -2690) & (z > -4200) & np.isin(q[:, 9], [24, 25, 26, 27])
    )
    bits[near[sh.contains_xy(joins, x[near], z[near])]] = 0
    i = np.flatnonzero((x > 1490) & (x < 1935) & (z > -2410) & (z < -2020))
    mask = sh.contains_xy(shops, x[i], z[i]) & ~np.isin(q[i, 9], [24, 25, 26, 27])
    bits[i[mask]] = 64
    for arr, tags in arrays:
        tags[sh.contains_xy(shops, arr[:, 0], arr[:, 2])] = 64
    # Transfer the original ribbon, preserving its braided triangle topology.
    idx = np.flatnonzero(
        (x > 3798) & (x < 3910) & (z > -2820) & (z < -2755) & (q[:, 10] == 7) & (q[:, 9] == 10)
    )
    ids = np.unique(t[idx])
    old = v[ids]
    assert len(idx) > 3500
    u = (old[:, 1] - 34.69) / 129.59
    s = 314 - 80 * u
    centre = np.interp(
        old[:, 0],
        np.arange(3805, 3900, 10),
        [-2779, -2774, -2780, -2786, -2797, -2797, -2778, -2778, -2779, -2782],
    )
    lateral = np.clip((old[:, 2] - centre) * 0.38, -4.8, 4.8)
    pts = sh.line_interpolate_point(fall, s)
    shift = sh.line_interpolate_point(fall, s + 1)
    xx = sh.get_x(pts) - (sh.get_y(shift) - sh.get_y(pts)) * lateral
    zz = sh.get_y(pts) + (sh.get_x(shift) - sh.get_x(pts)) * lateral
    # Align the relocated ribbon with the throat, then sample the same
    # triangles as sky_world::kovik::stage (not a bilinear approximation).
    weight = np.clip(np.minimum(zz + 5011, -4938 - zz) / 18, 0, 1)
    xx += (3264 + lateral - xx) * weight
    u, dv = (xx - 64) / 16, (zz + 5536) / 16
    i, j = u.astype(int), dv.astype(int)
    u, dv = u - i, dv - j
    yy = (
        np.where(
            u + dv <= 1,
            stage[j, i] * (1 - u - dv) + stage[j, i + 1] * u + stage[j + 1, i] * dv,
            stage[j + 1, i + 1] * (u + dv - 1) + stage[j, i + 1] * (1 - dv) + stage[j + 1, i] * (1 - u),
        )
        + 0.22
    )
    assert np.isfinite(yy).all()
    v[ids, :3] = np.c_[xx, yy, zz]
    v[ids, 6:10] = [1, 3, 2.03, 1.68]
    bits[idx] = 0
    np.save(
        os.environ["ATLAS_SURVEY"] + ".roads",
        v[t[np.isin(q[:, 9], [24, 25, 26]) & (z < -1600) & (z > -2500) & (x > 1400) & (x < 2740)]][
            :, :, [0, 2]
        ],
    )
    print("waterfall triangles", len(idx))


def streets(lines):
    return [q for l in lines for q in parts(l.difference(civic)) if q.length > 1]


def double(g):
    return g.distance(prev.square) < 3 and g.intersects(area(10))


def drum(m, x, z, y, r, h, c, r2=None, n=24):
    m.cyl(x, z, y, r, h, c, 0, 0, n, r2)


def oldtown(m, houses, route):
    # 12. Extend every exposed wall up to the paving edge. Clip the swept
    # trapezoids against the angled street, neighbouring plots and previous bays.
    paved = fronts.buffer(1).difference(civic).difference(G(a.history["castle"]))
    ground_plane(m, paved, "aa9988", 0.10)
    inside = fronts.buffer(7).difference(
        unite(route.buffer(1.63), civic, G(a.history["castle"]), G(a.history["wall"]["reserve"]))
    )
    occupied = unite(*houses)
    vacant = inside.difference(occupied)
    roads = sh.STRtree([LineString([u, v]) for l in parts(route) for u, v in zip(l.coords, l.coords[1:])])
    bays = []
    # Respect the actual storeys and brick palette of each original house.
    for g, e, h0, wall, roof, _ in m.nora_roofs:
        if not fronts.intersects(g):
            continue
        for u, v in pairs(contour(g)):
            line = LineString([u, v])
            if line.length < 3:
                continue
            dx, dz = (v[1] - u[1]) / line.length, (u[0] - v[0]) / line.length
            mid = line.centroid
            ray = LineString([(mid.x, mid.y), (mid.x + dx * 15, mid.y + dz * 15)])
            targets = roads.query(ray, predicate="intersects")
            if not len(targets):
                continue
            dist = min(mid.distance(roads.geometries[k].intersection(ray)) for k in targets)
            if dist < 1.9:
                continue
            edge = [(pt[0] + dx * (dist + 3), pt[1] + dz * (dist + 3)) for pt in [v, u]]
            clip = Polygon([u, v, *edge]).intersection(vacant)
            for j in range(len(bays) - 1, -1, -1):
                if bays[j].intersects(clip):
                    clip = clip.difference(bays[j])
            for ext in parts(clip):
                if ext.area < 1 or ext.distance(line) > 0.005 or ext.area > line.length * 15:
                    continue
                if ext.intersection(line.buffer(0.02)).area < 0.025:
                    continue
                ext = ext.simplify(0.025)
                m.prism(ext, m.range(ext)[0], e - 0.15, wall, 54, roof)
                m.prism(ext, e - 0.28, e, stone, 0, roof, lod=1)
                bays.append(ext)
    print("frontage extensions", len(bays), round(sum(p.area for p in bays)))
    assert len(bays) > 60
    # 09. Bronzed ribbed dome, oculus, limestone drum and a deep columned portico.
    ground_plane(m, temple, "cfbda5", 0.27)
    x, z = 1484, -2975
    for r, y, hh, c in [
        (31, 21, 2, stone),
        (28, 23, 31, "b48c67"),
        (29, 31, 1, stone),
        (29, 50, 2, stone),
        (28.7, 54, 2, "665745"),
    ]:
        drum(m, x, z, y, r, hh, c, n=48)
    for i in range(24):
        th = i * tau / 24
        m.box(x + 28 * cos(th), z + 28 * sin(th), 24, 1.8, 2.4, 26, stone, 0, th)
    for j in range(12):
        t, u = j * 0.119, (j + 1) * 0.119
        drum(
            m,
            x,
            z,
            56 + 26 * sin(t),
            28 * cos(t),
            26 * (sin(u) - sin(t)),
            "488076" if j % 3 else "38685e",
            28 * cos(u),
            48,
        )
        for i in range(24):

            def rib(k):
                return (
                    x + 28.1 * cos(k) * cos(i * tau / 24),
                    56 + 26 * sin(k),
                    z + 28.1 * cos(k) * sin(i * tau / 24),
                )

            m.beam(rib(t), rib(u), 0.35, 0.4, brass)
    drum(m, x, z, 81.3, 4.15, 0.75, brass)
    drum(m, x, z, 82.05, 3.45, 0.12, iron)
    f = docks.Frame(m, x, z, 0.14)
    for j in range(5):
        f.box(0, 32, 22 + j * 0.29, 39 - j, 23 - j * 2, 0.42, stone)
    for u in range(-15, 16, 5):
        for d in [27, 35]:
            f.drum(u, d, 23.4, 1.18, 18, "ebd9b8", 0.93, 0, 14)
            f.box(u, d, 40.9, 2.8, 2.8, 1, stone)
    f.box(0, 31, 41.8, 38, 13, 3, stone)
    for d in [24, 38]:
        m.face([f.p(-19, d, 44.8), f.p(19, d, 44.8), f.p(0, d, 51)], "decbab")
    for u in [-19, 19]:
        m.face([f.p(u, 24, 44.8), f.p(u, 38, 44.8), f.p(0, 38, 51), f.p(0, 24, 51)], "5c716c")
    m.shell(disc(x, z, 26), 22, 60, stone)
    # 28. Civic courtyard follows the triangle. The clock hall faces the narrow end.
    ground_plane(m, hall, "daba84", 0.25)
    for i, (u, v) in enumerate(pairs(contour(hall.buffer(-9, join_style=2)))):
        line = LineString([u, v])
        p = line.centroid
        angle = atan2(v[1] - u[1], v[0] - u[0])
        g = cell(p.x, p.y, line.length - 7, 10, angle)
        m.prism(g, 21, 40, "b86b4a", 54)
        m.shell(g, 22, 40, "a36142", 3)
        architecture.roof(m, g, 40, 6, "b36642", "42665d", 3)
        for k in range(6, int(line.length) - 5, 7):
            t = line.interpolate(k)
            m.box(t.x, t.y, 22, 1, 10.9, 17, stone, 0, angle, 1)
    f = docks.Frame(m, 1327, -2827, 0.10)
    f.box(0, 0, 21, 15, 14, 40, "a65439", 54, shell=True)
    f.box(0, 0, 59, 17, 16, 2, stone)
    for side in [-1, 1]:
        f.box(0, side * 7.1, 50, 6, 0.3, 6, "fbedd2")
        f.beam((0, side * 7.4, 53), (2, side * 7.4, 54), 0.36, iron)
        f.box(0, side * 7.4, 50.8, 0.33, 0.3, 2.45, iron)
    f.drum(0, 0, 61, 11, 16, "365950", 3, 0, 8)
    f.drum(0, 0, 77, 3, 8, brass, 0, 0, 8)
    roman(m)


def roman(m):
    # 01,02,11. The sole western crossing is a multi-span masonry bridge.
    u, v = oldbridge.coords[0], oldbridge.coords[-1]
    L = oldbridge.length
    f = docks.Frame(m, *u, atan2(v[1] - u[1], v[0] - u[0]))

    def top(s):
        return 22.73 + 9.3 * sin(pi * s / L)

    rows = tr.frame(m, oldbridge, 2, lambda x, z, s, total: top(s))
    tr.strip(m, rows, -5.2, 5.2, "b5a18e", 46)
    tr.deck(m, rows, 10.4, posts=0, deep=1.1)
    for i in range(8):
        s = L * i / 7
        f.box(s, 0, 14, 4, 10.4, top(s) - 15, stone)
        for d in [-5, 5]:
            f.drum(s, d, 15, 2, top(s) - 16, "c1ac8a", 1.16, 0, 6)
        if i == 7:
            break

        def arc(t):
            p = s + t * L / 7
            return p, top(p) - 1.2 - min(8, top(p) - 16) * (1 - sqrt(max(0, 1 - (2 * t - 1) ** 2)))

        for k in range(16):
            l, b = arc(k / 16)
            r, c = arc((k + 1) / 16)
            for d in [-5.17, 5.17]:
                m.face(
                    [f.p(l, d, b), f.p(l, d, top(l) - 0.7), f.p(r, d, top(r) - 0.7), f.p(r, d, c)], "b8a17e"
                )
                f.beam((l, d, b), (r, d, c), 0.42, ("ecdec0", "cfb790", "af9171")[k % 3], 0, 1.34)
            m.face([f.p(l, -5, b), f.p(r, -5, c), f.p(r, 5, c), f.p(l, 5, b)], "78664f")
    approach = curve([v, pin(11), (1802, -2394), (1812, -2350)])
    rows = tr.frame(m, approach, 3, lambda x, z, s, L: max(m.ground(x, z) + 0.29, 22.73 - 0.4 * s / L))
    tr.strip(m, rows, -5.2, 5.2, "000000", 25, road=True)
    for d in (-5.08, 5.08):
        for j in range(1, len(rows)):
            m.beam(tr.pt(rows[j - 1], d), tr.pt(rows[j], d), 0.42, 0.28, stone)


def ground_plane(m, g, col, dy=0.15):
    # Small coplanar patches drape over the same diagonal as relief::surface.
    x, z, r, b = g.bounds
    for px in range(int(x // 16) * 16, int(r) + 1, 16):
        for pz in range(int(z // 16) * 16, int(b) + 1, 16):
            box = sh.box(px, pz, px + 16, pz + 16)
            if not g.intersects(box):
                continue
            for half in [
                Polygon([(px, pz), (px, pz + 16), (px + 16, pz)]),
                Polygon([(px + 16, pz + 16), (px, pz + 16), (px + 16, pz)]),
            ]:
                m.plane(g.intersection(half), lambda x, z: m.ground(x, z) + dy, col, 46)


def flower(m, x, z, y, r=3):
    drum(m, x, z, y, r, 0.51, "af9280", n=10)
    drum(m, x, z, y + 0.51, r * 0.92, 0.23, "526e3d", n=10)
    for i, (u, v) in enumerate(polar(x, z, 0.57 * r, 8)):
        drum(m, u, v, y + 0.73, r * 0.245, 0.36, ["d5524c", "fac356", "f0e5bc", "a06797"][i % 4], n=6)


def viaduct(m):
    rows = tr.frame(m, rail, 4, lambda x, z, s, L: track_y(s))
    span = rail.project(Point(pin(27)))
    # Single continuous truss over both roads. Piers sit outside their carriageways.
    crossing = substring(rail, span - 91, span + 91)
    tr.deck(m, rows, 6.8, posts=40, deep=1.6, channel=crossing.buffer(2))
    tr.tracks(m, rows, 6.8)
    for k in [-3.42, 3.42]:
        previous = None
        for i in range(25):
            row = rows[min(range(len(rows)), key=lambda j: abs(rows[j][0] - span + 92 - i * 7.67))]
            base = tr.pt(row, k)
            top = tr.pt(row, k, 3 + 10 * sin(pi * i / 24))
            m.beam(base, top, 0.5, 0.52, "934d39", 33, 0)
            if previous:
                m.beam(previous[1], top, 0.66, 0.75, red, 33, 0)
                m.beam(previous[i % 2], (base, top)[i % 2], 0.51, 0.51, red, 33, 0)
                m.beam(top, tr.pt(row, -k, 3 + 10 * sin(pi * i / 24)), 0.37, 0.52, red, 33, 1)
            previous = base, top
    # Cut stone portal framing a dark inset bore.
    s = rail.length - 40
    p, q = rail.interpolate(s), rail.interpolate(s + 2)
    f = docks.Frame(m, p.x, p.y, atan2(q.y - p.y, q.x - p.x))
    y = track_y(s)
    f.box(10, 0, y - 4, 22, 23, 20, "887e6a")
    for k in [-1, 1]:
        f.box(-6, 10 * k, y - 4, 14, 2.5, 13, "a59884")
        f.box(-1.3, 6.7 * k, y - 0.3, 2.5, 2.2, 6.6, stone)
    f.box(-1.2, 0, y - 0.4, 0.5, 11.8, 7, "131618")
    for j in range(18):
        l, r = j * pi / 18, (j + 1) * pi / 18

        def arch(t, r, u):
            return f.p(u, r * cos(t), y + 6 + r * sin(t))

        m.face(
            [arch(l, 6, -2), arch(l, 8, -2), arch(r, 8, -2), arch(r, 6, -2)], stone if j % 2 else "b29c83"
        )
        m.face([arch(l, 6, -1.3), arch(r, 6, -1.3), f.p(-1.3, 0, y + 6)], "171b1a")
    print("rail", round(rail.length), round(s), round(y, 1))


def tennis(m):
    # 13,14. Two banks of four fenced courts, clear of the stadium entrances.
    sand = sportsland.difference(edge_road.buffer(5))
    ground_plane(m, sand, "dbbe8d", 0.12)
    courts = []
    for row in range(4):
        for col in range(2):
            x, z = 1625 + col * 29 - row * 7, -3720 + row * 46 + col * 4.4
            f = docks.Frame(m, x, z, 0.155)
            g = cell(x, z, 20, 37, 0.155)
            courts.append(g)
            assert sand.covers(g) and g.distance(G(P["sports"]["indoor"])) > 4
            y = m.base(g) + 0.15
            m.prism(g, y - 1, y, teal)
            f.stripe(0, 0, y + 0.02, 11, 23.78, "386c98")
            for u in [-5.48, -4.1, 4.1, 5.48, 0]:
                f.stripe(u, 0, y + 0.06, 0.16, 23.78 if u else 12.8, snow)
            for v in [-11.89, -6.4, 6.4, 11.89]:
                f.stripe(0, v, y + 0.06, 10.98 if abs(v) > 7 else 8.2, 0.16, snow)
            f.box(0, 0, y, 12.86, 0.12, 0.95, iron)
            f.box(0, 0, y + 0.95, 13, 0.18, 0.12, snow)
            for v in [-18, 18]:
                f.box(0, v, y + 2.7, 20, 0.12, 0.14, iron)
                for u in range(-10, 11, 2):
                    f.box(u, v, y, 0.11, 0.14, 2.8, iron)
            flower(m, x - 12, z, y - 0.3, 1.8)
    assert len(courts) == 8
    m.trees = [t for t in m.trees if not sand.intersects(Point(t[0], t[2]))]
    for i in range(6):
        flower(m, 1640 - i * 6, -3528 + i * 46, 22.21, 5)


def fair(m):
    # Steel pendulum, tilting orbital arms and a riverside flume.
    for x, z, r in [(1996, -2690, 34), (2264, -2730, 26), (1956, -2637, 17)]:
        y = m.ground(x, z) + 0.26
        drum(m, x, z, y - 0.4, r, 0.52, "d3ae7e", n=32)
        if r == 34:
            for side in [-1, 1]:
                for dx in [-22, 22]:
                    m.beam((x + dx, y, z + side * 14), (x, y + 39, z + side * 6), 1.6, 1.6, teal, 33, 0)
                m.beam((x, y + 39, z + side * 6), (x + 23, y + 14, z + side * 4), 1.3, 1.4, red, 33, 0)
            m.beam((x, y + 39, z - 8), (x, y + 39, z + 8), 2, 2, brass, 33, 0)
            drum(m, x + 23, z, y + 12, 10, 2, "c14930", n=24)
            for u, v in polar(x + 23, z, 9, 20):
                drum(m, u, v, y + 14, 1, 1.5, "ffcf4f", n=6)
        elif r == 26:
            drum(m, x, z, y, 3, 20, teal, 2)
            for i, (u, v) in enumerate(polar(x, z, 21, 10)):
                tip = y + 13 + 7 * sin(i * tau / 10)
                m.beam((x, y + 17, z), (u, tip, v), 1, 1, snow, 33, 0)
                drum(m, u, v, tip - 1, 3, 2.3, ("cf5548", "e69b36")[i % 2], n=10)
                drum(m, u, v, tip + 1.3, 3.3, 1.6, "ece7c7", 0)
        else:
            leisure._cups(m, x, z, y + 0.1)
        tr.path(m, LineString([(x, z), (x, -2614)]).difference(disc(x, z, r)), 4, lod=0)
        m.trees = [t for t in m.trees if hypot(t[0] - x, t[2] - z) > r + 2]


def golf(m, g, holes, seed):
    ground_plane(m, g, "719653", 0.20)
    rng = random.Random(seed)
    for first, last in holes:
        l = LineString([first, last])
        turf = l.buffer(16).intersection(g)
        ground_plane(m, turf, "96b95c", 0.24)
        for k in np.arange(0, l.length, 16):
            strip = substring(l, k, min(k + 8, l.length)).buffer(15, cap_style=2)
            ground_plane(m, strip.intersection(g), "8aae53", 0.28)
        x, z = last
        ground_plane(m, disc(x, z, 13).intersection(g), "b6ce6b", 0.31)
        y = m.ground(x, z)
        m.box(x, z, y, 0.19, 0.21, 4.1, snow)
        m.face([(x, y + 4, z), (x + 2.4, y + 3.3, z), (x, y + 2.8, z)], red)
        for frac, off in [(0.23, 19), (0.82, -15)]:
            u, v = l.interpolate(frac, normalized=True).coords[0]
            bunker = unite(disc(u, v + off, 6), disc(u + 5, v + off + 2, 5)).intersection(g)
            ground_plane(m, bunker, "ebd19a", 0.35)
    limits = unite(*[LineString(pair).buffer(21) for pair in holes])
    for j in range(240):
        x, z, r, d = g.bounds
        u, v = rng.uniform(x, r), rng.uniform(z, d)
        if g.contains(Point(u, v)) and not limits.contains(Point(u, v)):
            m.tree(u, v, rng.uniform(6, 13))


def island(m):
    # Through avenue and a separate bridge across the eastern lake outlet.

    crossing = arm.intersection(island_road)
    assert crossing.geom_type == "Point"
    s = island_road.project(crossing)
    for section in [substring(island_road, 0, s - 56), substring(island_road, s + 56, island_road.length)]:
        road(m, section, 15.6)
    rows = tr.frame(
        m, substring(island_road, s - 56, s + 56), 4, lambda x, z, d, L: 22.6 + 2.1 * sin(pi * d / L)
    )
    tr.deck(m, rows, 15.6, posts=0)
    tr.strip(m, rows, -7.8, 7.8, "000000", 24, road=True)
    ground = area(18).difference(unite(a.lake.buffer(28), island_road.buffer(18), channels))
    m.trees = [
        t
        for t in m.trees
        if not ground.intersects(Point(t[0], t[2])) and island_road.distance(Point(t[0], t[2])) > 15
    ]
    golf(
        m,
        ground,
        [
            ((2322, -2642), (2454, -2723)),
            ((2460, -2681), (2604, -2750)),
            ((2617, -2756), (2780, -2805)),
            ((2582, -2796), (2334, -2762)),
        ],
        18,
    )
    # Keep the footbridge over the western arm.
    p = westarm.interpolate(0.41, normalized=True)
    rows = tr.frame(
        m,
        LineString([(p.x - 41, p.y), (p.x + 41, p.y)]),
        4,
        lambda x, z, t, L: 22.54 + 1.65 * sin(pi * t / L),
    )
    tr.deck(m, rows, 5, posts=0)
    tr.strip(m, rows, -2.5, 2.5, "b9ae9b", 46)


def eastside(m):
    # 16,19–21. Follow the arterial tangents. Reserve both banks and the road
    # easements before placing podiums. Adjacent junctions share a common grade.
    paths = unite(*streetnet)
    mask = unite(north, cbd)
    setback = unite(
        paths.buffer(11), a.lake.buffer(31), east.buffer(32), arm.buffer(25), island_road.buffer(12)
    )
    lots = mask.difference(setback)
    outer = mask.buffer(8)
    m.trees = [t for t in m.trees if not outer.contains(Point(t[0], t[2]))]
    for i, line in enumerate(streetnet):
        w = 19.2 if i == 2 else (14 if i < 2 else 8.2)
        if line.distance(east) < 36 or line.distance(arm) < 29:

            def grade(x, z, s, L):
                d = min(east.distance(Point(x, z)), arm.distance(Point(x, z)))
                return max(m.ground(x, z) + 0.28, 22.33 + 2.4 * max(0, 1 - d / 65))

            rows = tr.frame(m, line, 4, grade)
            tr.deck(m, rows, w, posts=43, channel=unite(east, arm).buffer(27))
            tr.strip(m, rows, -w / 2, w / 2, "000000", 24 if w > 12 else 25, road=True)
        else:
            road(m, line, w)
    rng = random.Random(19)
    occupied = []
    high = 0
    sh.prepare(lots)
    for scale in (40, 29, 20):
        for line in streetnet:
            for s in np.arange(12, line.length - 4, scale * 0.64):
                p, q = line.interpolate(s), line.interpolate(s + 2)
                yaw = atan2(q.y - p.y, q.x - p.x)
                for offset in (-1, 1, -2, 2):
                    w, d = scale * rng.uniform(0.81, 1.18), scale * rng.uniform(0.7, 1)
                    x, z = at(p.x, p.y, yaw)(
                        0, np.sign(offset) * (12 + d / 2 + (abs(offset) - 1) * (scale + 5)), 0
                    )[::2]
                    g = cell(x, z, w, d, yaw)
                    if not lots.covers(g) or any(h.distance(g) < 4 for h in occupied):
                        continue
                    lo, y = m.range(g)
                    if lo < 20 or y - lo > 4:
                        continue
                    occupied.append(g)
                    f = docks.Frame(m, x, z, yaw)
                    if cbd.contains(Point(x, z)) and scale > 22:
                        high += 1
                        floors = rng.randint(21, 40)
                        top = y + floors * 3.88
                        c = rng.choice(["346475", "446378", "557786", "467477", "677988"])
                        trim = rng.choice(["dedad2", "b08c61", "96b2bc"])
                        f.box(0, 0, lo, w, d, y + 14 - lo, "b5a89a", 57, shell=True)
                        f.box(0, 0, y + 13, w + 1, d + 1, 1, trim)
                        w, d = w * 0.78, d * 0.78
                        tier = top - rng.randint(3, 7) * 3.88
                        f.box(0, 0, y + 14, w, d, tier - y - 14, c, 59, shell=True)
                        f.box(0, 0, tier, w * 0.85, d * 0.87, top - tier, c, 59, shell=True)
                        for k in [-1, 1]:
                            for j in np.linspace(-0.48, 0.48, 5):
                                f.box(w * j, d * k * 0.5, y + 14, 0.57, 0.69, tier - y - 14, trim, lod=1)
                            f.box(w * k * 0.5, 0, y + 14, 0.52, 2.2, tier - y - 14, trim)
                        for base in np.arange(y + 29, tier, 15.52):
                            f.box(0, 0, base, w + 0.7, d + 0.7, 0.62, trim, lod=1)
                        f.box(0, 0, top, w * 0.87, d * 0.89, 1.1, trim)
                        f.box(0, 0, top + 1, w * 0.4, d * 0.47, 3.5, slate)
                    else:
                        c = rng.choice(["957264", "c7b7a4", "9b9792", "bad0cb", "ac8d6a"])
                        top = y + 3.34 * rng.randint(6, 15)
                        f.box(0, 0, lo, w, d, top - lo, c, 56, shell=True)
                        f.box(0, 0, top, w + 1, d + 1, 0.68, stone)
                        f.box(0, 0, top + 0.6, 0.45 * w, 0.33 * d, 2.3, slate)
                        for level in np.arange(y + 4, top, 6.68):
                            f.box(0, 0, level, w + 0.83, d + 0.83, 0.4, stone, lod=1)
    print("east", len(occupied), "towers", high)
    assert (
        artery.distance(bridge) < 2 and spine.distance(island_road) < 2 and artery.distance(island_road) < 2
    )
    assert all(l.distance(artery) < 2 and l.distance(spine) < 2 for l in streetnet[9:])
    assert high >= 8 and len(occupied) >= 45


def theatre(m, roads):
    # 03. The three overlapping shells share the former arena's footprint.
    plaza = opera.difference(roads)
    ground_plane(m, plaza, "c9c4b9", 0.18)
    f = docks.Frame(m, 1934, -2108, -0.13)
    f.box(0, 0, 21, 124, 100, 2, stone)
    f.box(0, 0, 23, 114, 85, 10, "436071", 59, shell=True)
    for side in [-1, 1]:
        for j in range(-54, 55, 6):
            f.box(j, side * 42.7, 23, 0.68, 0.81, 10, snow)
    for i, (u, width, rise) in enumerate([(-41, 39, 24), (0, 46, 38), (41, 39, 29)]):

        def facet(k, t):
            v = t * 96 - 49
            phase = t ** (0.86 + i * 0.21)
            y = 33 + rise * sin(phase * pi * 0.92) ** 1.35 * (1 - 0.56 * k * k)
            return f.p(u + k * width / 2, v, y)

        for k in range(-6, 6):
            a0, b = k / 6, (k + 1) / 6
            for j in range(20):
                l, r = j / 20, (j + 1) / 20
                m.face(
                    [facet(a0, l), facet(a0, r), facet(b, r), facet(b, l)],
                    ("f7f1dd", "dfe4e0", "c3cfd1")[k % 3],
                )
                if k in (-6, 5):
                    edge = a0 if k == -6 else b
                    p, q = facet(edge, l), facet(edge, r)
                    m.face([p, q, (q[0], 32.8, q[2]), (p[0], 32.8, p[2])], "507787", 59)
                if k % 2 == 0:
                    f.m.beam(facet(a0, l), facet(a0, r), 0.35, 0.37, snow)
            p, q = facet(a0, 1), facet(b, 1)
            m.face([p, q, (q[0], 32.8, q[2]), (p[0], 32.8, p[2])], "507787", 59)
    f.box(0, 45, 29, 76, 14, 0.6, "e4ded4")
    for x, z in [(2025, -2148), (2025, -2065)]:
        for r, y, h, c in [(10, 22.1, 1, "958d82"), (9, 23, 0.23, "518aa1"), (2.1, 23, 1.2, stone)]:
            drum(m, x, z, y, r, h, c)
        for u, v in polar(x, z, 7, 12):

            def jet(t):
                return (x + (u - x) * t, 23.14 + sin(pi * t) * 3.5, z + (v - z) * t)

            for j in range(5):
                m.beam(jet(j / 5), jet((j + 1) / 5), 0.19, 0.22, "b4e8f5")
        for u, v in polar(x, z, 18, 8):
            if plaza.covers(disc(u, v, 4)):
                flower(m, u, v, 22.2)
    for x in range(1880, 2070, 13):
        for z in [-2177, -2037]:
            if plaza.covers(disc(x, z, 5)):
                flower(m, x, z, 22.2, 4)
                m.tree(x, z, 8)


def works(m, roads):
    ground_plane(m, site.difference(roads), "c99e58", 0.15)
    for x, z, n in [(2608, -2190, 18), (2567, -2128, 13)]:
        f = docks.Frame(m, x, z, 0.08)
        assert roads.distance(cell(x, z, 38, 36, 0.08)) > 1
        base = 22.32
        f.box(0, 0, base - 1, 10, 11, n * 3.44 + 4, "827870")
        for j in range(n):
            y = base + j * 3.44
            f.box(0, 0, y, 37, 34, 0.44, "b9ae9e")
            for u in [-17, -9, 0, 9, 17]:
                for v in [-15, 15]:
                    f.box(u, v, y, 0.85, 0.85, 3.44, "95867a")
            for u in [-17, 17]:
                f.box(u, 0, y, 0.85, 0.85, 3.44, "998d82")
            if j > n - 4:
                for v in [-16, 16]:
                    f.box(0, v, y + 1.12, 36, 0.3, 1.6, teal)
        crane = "e4a432"
        y = base + n * 3.44 + 14
        for u in [-1.4, 1.4]:
            for v in [19, 22]:
                f.box(u, v, base, 0.38, 0.38, y - base + 7, crane)
        for j in np.arange(base, y - 3, 3):
            f.beam((-1.4, 19, j), (1.4, 19, j + 3), 0.27, crane)
            f.beam((-1.4, 22, j + 3), (1.4, 22, j), 0.27, crane)
            f.box(0, 20.5, j, 3.15, 3.15, 0.27, crane)
        f.box(0, -2, y, 2.3, 76, 1.5, crane)
        f.box(0, 32, y - 2, 4, 6, 3, slate)
        f.box(0, 16, y + 1, 3, 4, 3, snow)
        for v in [-37, 32, -17]:
            f.beam((0, v, y + 1), (0, 20, y + 7), 0.17, iron)
        f.box(0, -27, y - 17, 0.18, 0.18, 17, iron)
        f.box(0, -27, y - 18, 3, 1.5, 1, red)
    for j in range(4):
        m.box(2600 + 6 * j, -2104, 22, 4, 15, 3.6, (teal, red, slate, stone)[j])


def south(m):
    # Surveyed carriageways, including the short new southern bridge approach.
    roads = unite(
        *[Polygon(q) for q in np.load(os.environ["ATLAS_SURVEY"] + ".roads.npy")],
        curve([oldbridge.coords[-1], pin(11), (1802, -2394), (1812, -2350)]).buffer(6),
    )
    theatre(m, roads)
    works(m, roads)
    rng = random.Random(147)
    occupied = []
    for residential in [True, False]:
        zone = (flats if residential else shops.difference(flats)).difference(roads.buffer(2.4)).buffer(0)
        sh.prepare(zone)
        start = len(occupied)
        left, top, right, bottom = zone.bounds
        for spacing in ([30, 23, 18] if residential else [21, 15]):
            for z in np.arange(top, bottom, 7):
                for x in np.arange(left, right, 6):
                    p = Point(x, z)
                    if not zone.contains(p):
                        continue
                    if residential:
                        yaw = 0.08
                    else:
                        q = prev.nearest_points(p, roads)[1]
                        if q.distance(p) > 21:
                            continue
                        yaw = atan2(q.y - z, q.x - x) - pi / 2
                    w, d = spacing * rng.uniform(0.92, 1.21), spacing * 0.68
                    g = cell(x, z, w, d, yaw)
                    if not zone.covers(g) or any(
                        g.distance(t) < (6 if residential else 2) for t in occupied
                    ):
                        continue
                    low, y = m.range(g)
                    if low < 20:
                        continue
                    occupied.append(g)
                    f = docks.Frame(m, x, z, yaw)
                    levels = rng.randint(5, 12) if residential else rng.randint(1, 3)
                    e = y + 3.39 * levels
                    c = rng.choice(["886958", "c8bca4", "b99a7a", "976950", "879191", "baad9f"])
                    f.box(0, 0, low, w, d, e - low, c, 56 if residential else 54, shell=True)
                    f.box(0, 0, e, w + 0.76, d + 0.76, 0.56, stone)
                    if residential:
                        f.box(0, 0, e + 0.56, w * 0.48, d * 0.56, 2.5, slate)
                        f.box(0, -d * 0.5, y, w * 0.23, 0.6, e - y, slate, 59)
                        for j in range(1, levels):
                            for u in [-0.32, 0.32]:
                                f.box(
                                    w * u, -d * 0.5 - 0.68, y + j * 3.39, w * 0.29, 1.65, 0.26, snow, lod=1
                                )
                                f.box(
                                    w * u, -d * 0.5 - 1.46, y + j * 3.39, 0.29 * w, 0.14, 1.08, teal, 59, 1
                                )
                    else:
                        f.box(0, d * 0.5, y, w * 0.9, 0.35, 2.8, slate, 59)
                        for j in range(4):
                            f.box(
                                (j - 1.5) * w * 0.24,
                                d * 0.5 + 0.72,
                                y + 2.85,
                                0.24 * w,
                                1.8,
                                0.39,
                                (red, stone, teal, stone)[j],
                                lod=1,
                            )
                        x1, z1 = f.xy(w * 0.3, d * 0.5 + 2)
                        if roads.distance(Point(x1, z1)) > 1:
                            m.tree(x1, z1, rng.uniform(5, 8))
        print("apartments" if residential else "shops", len(occupied) - start)
        assert len(occupied) - start >= 10
    greens = shops.difference(flats).difference(roads.buffer(2.1)).difference(unite(*occupied).buffer(2.1))
    sh.prepare(greens)
    for j in range(420):
        x, z = rng.uniform(1550, 1910), rng.uniform(-2374, -2044)
        if greens.contains(Point(x, z)):
            m.tree(x, z, rng.uniform(6, 12))
    for j in range(360):
        x, z = pin(7)
        u, v = x + rng.uniform(-72, 72), z + rng.uniform(-72, 72)
        if wood.contains(Point(u, v)) and roads.distance(Point(u, v)) > 2:
            m.tree(u, v, rng.uniform(7, 18))
    ring = small.buffer(6).exterior
    road(m, ring, 5.8)
    golf(m, small, [((1020, -1837), (1141, -1749)), ((1109, -1699), (1232, -1674))], 29)
    count = 0
    links = []
    for s in [ring.project(Point(1120, -1800)), ring.project(Point(1240, -1730))]:
        anchor = ring.interpolate(s)
        destination = prev.nearest_points(anchor, prev.bypass)[1]
        link = LineString([anchor, destination])
        links.append(link)
        road(m, link, 5.6)
    for s in np.arange(0, ring.length - 20, 38):
        p, q = ring.interpolate(s), ring.interpolate(s + 2)
        yaw = atan2(q.y - p.y, q.x - p.x)
        x, z = at(p.x, p.y, yaw)(0, 16, 0)[::2]
        g = cell(x, z, 14, 12, yaw)
        if (
            g.distance(small) < 11
            or g.distance(prev.bypass) < 15
            or g.intersects(prev.mall)
            or any(g.distance(l) < 4 for l in links)
        ):
            continue
        low, y = m.range(g)
        if low < 14 or y - low > 4:
            continue
        m.prism(g, low, y + 6.7, rng.choice([stone, red, "af9779"]), 54)
        architecture.roof(m, g, y + 6.7, 3.4, stone, slate, 3)
        count += 1

    print("golf houses", count)
    assert count >= 5


def compile_city():
    r = sys.modules[__name__]
    ground()
    for i in range(1, 8):
        m = Mesh(a.height)
        if i == 1:
            prev.harbour(m)
            viaduct(m)
        if i == 2:
            prev.industrial(m, r)
        if i == 3:
            prev.sports(m, r)
            tennis(m)
        if i == 4:
            prev.lakeside(m, r)
        if i == 5:
            prev.rides(m)
            fair(m)
        if i == 6:
            prev.heritage(m, r)
        if i == 7:
            prev.south(m)
            south(m)
        print(i, m.faces)
        (dest / f"{i:02}.z").write_bytes(m.packed())
        (dest / f"{i:02}.lights").write_bytes(np.array(m.beacons, "<f4").tobytes())


if __name__ == "__main__":
    compile_city()
