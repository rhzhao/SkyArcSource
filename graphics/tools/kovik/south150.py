"""Notes147 04/05/07/29. Keep 148's exact lot lottery, including discarded draws.

127 facades.json (3911 ordinary buildings, 163853 panes), ../nordic.py
shell/detail/sash and ../city_fronts.py motivate the paired living rooms,
light casings, separate stair and deeply set shop glazing. Design analogues:
https://www.archdaily.com/927864/bygdoynesveien-15-residential-complex-reiulf-ramstad-arkitekter
(garden privacy screens and roof terraces);
https://www.visitnorway.com/places-to-go/fjord-norway/the-stavanger-region/summer/
(Øvre Holmegate shop colours and sheltered fronts);
https://www.edgeofnorway.com/en/articles/gamle-stavanger
(timber houses, translated to the more generous ring lots).
R01–05,07,09,11–16,18,23,25. Eras, alterations and gardens are design
assumptions. No new parking lots, landmark models or changes to terrain.
No street photography match or in-engine lighting comparison performed here.
"""
import heapq
import os

from mesh import *
from register150 import STREETS
import revision148 as r
from register150 import choose, record

p = r.prev
Frame = r.docks.Frame


def _access(m, lots, roads):
    # A shortest clear approach can turn at an expanded neighbour's corner.
    # Test all four outward landings, including the inner row of flats.
    blocks = [g.buffer(1.62, join_style=2) for g, *_ in lots]
    tree = sh.STRtree(blocks)
    for g, f, w, d, levels, kind in lots:
        queue = []
        for side in range(4):
            width, depth = (d, w) if side % 2 else (w, d)
            face = Frame(m, f.x, f.z, f.a + side*pi/2)
            door = face.xy(0, depth/2)
            start = face.xy(0, depth/2 + 1.85)
            if not tree.query(Point(start), predicate='intersects').size:
                heapq.heappush(queue, (0., side, (door, start)))
        seen = set()
        best = float('inf')
        while queue:
            cost, side, path = heapq.heappop(queue)
            a = path[-1]
            if a in seen or cost >= best:
                continue
            seen.add(a)
            b = p.nearest_points(Point(a), roads)[1].coords[0]
            line = LineString([a, b])
            if cost + line.length >= best:
                continue
            hits = tree.query(line, predicate='intersects')
            if not len(hits):
                best = cost + line.length
                result = side, path + (b,)
                continue
            for i in hits:
                for c in contour(blocks[i].buffer(.09, join_style=2)):
                    if c in seen:
                        continue
                    leg = LineString([a, c])
                    if not tree.query(leg, predicate='intersects').size:
                        heapq.heappush(queue, (cost + leg.length, side, path + (c,)))
        assert best < float('inf'), g
        side, path = result
        if side % 2:
            w, d = d, w
        yield g, Frame(m, f.x, f.z, f.a + side*pi/2), w, d, levels, kind, path


def south(m):
    # Surveyed carriageways, including the short new southern bridge approach.
    roads = r.unite(
        *[Polygon(q) for q in np.load(STREETS)],
        r.curve([r.oldbridge.coords[-1], r.pin(11), (1802, -2394), (1812, -2350)]).buffer(6),
    )
    r.theatre(m, roads)
    r.works(m, roads)
    rng = random.Random(147)
    occupied = []
    lots = []
    for residential in [True, False]:
        zone = (r.flats if residential else r.shops.difference(r.flats)).difference(roads.buffer(2.4)).buffer(0)
        sh.prepare(zone)
        start = len(occupied)
        left, top, right, bottom = zone.bounds
        for spacing in ([30, 23, 18] if residential else [21, 15]):
            for z in np.arange(top, bottom, 7):
                for x in np.arange(left, right, 6):
                    pt = Point(x, z)
                    if not zone.contains(pt):
                        continue
                    if residential:
                        yaw = 0.08
                    else:
                        q = p.nearest_points(pt, roads)[1]
                        if q.distance(pt) > 21:
                            continue
                        yaw = atan2(q.y - z, q.x - x) - pi / 2
                    w, d = spacing * rng.uniform(0.92, 1.21), spacing * 0.68
                    g = r.cell(x, z, w, d, yaw)
                    if not zone.covers(g) or any(
                        g.distance(t) < (6 if residential else 2) for t in occupied
                    ):
                        continue
                    low, y = m.range(g)
                    if low < 20:
                        continue
                    occupied.append(g)
                    f = r.docks.Frame(m, x, z, yaw)
                    levels = rng.randint(5, 12) if residential else rng.randint(1, 3)
                    lots.append((g, f, w, d, levels, "flat" if residential else "shop"))
                    rng.randrange(6)  # 148 wall colour
                    if not residential and roads.distance(Point(*f.xy(w*.3, d*.5+2))) > 1:
                        rng.random()  # 148 tree height
        print("apartments" if residential else "shops", len(occupied) - start)
        assert len(occupied) - start >= 10
    plans = list(_access(m, lots, roads))
    paths = _build(m, plans, roads)
    greens = r.shops.difference(r.flats).difference(roads.buffer(2.1)).difference(r.unite(*occupied).buffer(2.1))
    greens = greens.difference(paths.buffer(1.3))
    sh.prepare(greens)
    for j in range(420):
        x, z = rng.uniform(1550, 1910), rng.uniform(-2374, -2044)
        if greens.contains(Point(x, z)):
            m.tree(x, z, rng.uniform(6, 12))
    for j in range(360):
        x, z = r.pin(7)
        u, v = x + rng.uniform(-72, 72), z + rng.uniform(-72, 72)
        if r.wood.contains(Point(u, v)) and roads.distance(Point(u, v)) > 2:
            m.tree(u, v, rng.uniform(7, 18))
    ring = r.small.buffer(6).exterior
    r.road(m, ring, 5.8)
    r.golf(m, r.small, [((1020, -1837), (1141, -1749)), ((1109, -1699), (1232, -1674))], 29)
    houses = []
    links = []
    for s in [ring.project(Point(1120, -1800)), ring.project(Point(1240, -1730))]:
        anchor = ring.interpolate(s)
        destination = p.nearest_points(anchor, p.bypass)[1]
        link = LineString([anchor, destination])
        links.append(link)
        r.road(m, link, 5.6)
    for s in np.arange(0, ring.length - 20, 38):
        pt, q = ring.interpolate(s), ring.interpolate(s + 2)
        yaw = atan2(q.y - pt.y, q.x - pt.x)
        x, z = at(pt.x, pt.y, yaw)(0, 16, 0)[::2]
        g = r.cell(x, z, 14, 12, yaw)
        if (
            g.distance(r.small) < 11
            or g.distance(p.bypass) < 15
            or g.intersects(p.mall)
            or any(g.distance(l) < 4 for l in links)
        ):
            continue
        low, y = m.range(g)
        if low < 14 or y - low > 4:
            continue
        f = r.docks.Frame(m, x, z, yaw + pi)
        door = f.xy(0, 6)
        curb = p.nearest_points(Point(door), ring.buffer(2.9))[1].coords[0]
        houses.append((g, f, 14, 12, 2, "house", (door, f.xy(0, 7.85), curb)))
    _build(m, houses, ring.buffer(2.9).union(r.unite(*links).buffer(2.8)))
    print("golf houses", len(houses))
    assert len(houses) >= 5


# Heights across a gable end, from left gutter to right gutter. Rotate the
# whole truss system for ridge-parallel variants, including flues and drains.
PROFILES = {
    'gable': ((0, 0), (.5, 3.65), (1, 0)),
    'saltbox': ((0, 0), (.32, 3.3), (1, 0)),
    'gambrel': ((0, 0), (.17, 2.65), (.5, 3.8), (.83, 2.65), (1, 0)),
    'twin': ((0, 0), (.25, 2.5), (.5, .25), (.75, 2.5), (1, 0)),
    'shed': ((0, 2.6), (1, 0)),
    'butterfly': ((0, 2.45), (.55, .35), (1, 2.05)),
    'monitor': ((0, 0), (.32, 1.25), (.32, 2.55), (.68, 2.55), (.68, 1.25), (1, 0)),
    'saw': ((0, 0), (.46, 2.4), (.46, .35), (1, 2.1)),
    'mansard': ((0, 0), (.14, 2.6), (.86, 2.6), (1, 0)),
    'clerestory': ((0, 0), (.57, 3.5), (.57, 1.65), (1, 0)),
    'fold': ((0, 0), (.23, 2.9), (.63, .7), (.82, 1.9), (1, 0)),
    'bonnet': ((0, 0), (.2, .65), (.5, 3.6), (.8, .65), (1, 0)),
}
TERRACES = {
    # Last floors lost on left, right, street and garden, as plan fractions.
    'street terrace': (0, 0, .26, 0),
    'garden setback': (0, 0, 0, .32),
    'end pavilion': (.39, 0, 0, 0),
    'sky villa': (.2, .2, .17, .17),
    'corner duplex': (0, .27, .27, 0),
    'ridge bar': (0, 0, .22, .22),
}
PAINTS = {
    'flat': '985f4e cdbfa7 ae8967 c4a993 869590 b47655',
    'shop': 'b25a42 d3a249 71958b a86b5b d0bb93 667f8b',
    'house': 'a44838 e4dfcd d0a660 66877e 8e4b39 b7c6be',
}
LIGHT, STEEL, WOOD = 'ede4ce', '37474a', '945c37'


def _roof(f, w, d, y, name, wall, finish, kind):
    if name in TERRACES:
        f.box(0, 0, y, w+.22, d+.22, .23, finish)
        for side in range(4):
            face = Frame(f.m, f.x, f.z, f.a + side*pi/2)
            a, b = (d, w) if side % 2 else (w, d)
            face.box(0, b/2, y+.23, a, .17, .45, wall)
            face.box(0, b/2, y+.68, a+.19, .25, .07, STEEL, 33)
        # Lift overrun with a louvred air intake facing the rear.
        core = f.offset(-w*.17, -d*.17)
        core.box(0, 0, y+.23, 3.6, 3, 2.55, '818888', 33)
        core.box(0, 0, y+2.78, 3.94, 3.34, .16, STEEL, 33)
        for j in range(7):
            core.box(0, -1.56, y+.86+j*.18, 2.2, .16, .08, STEEL, 33, 1)
        for j in range(2):
            f.drum(w*.25, j*1.35, y+.23, .42, 1.05, STEEL, lod=0)
            f.drum(w*.25, j*1.35, y+1.28, .54, .13, LIGHT)
        return 2.94

    if name in ('saltbox', 'shed', 'bonnet', 'monitor', 'clerestory'):
        f = Frame(f.m, f.x, f.z, f.a + pi/2)
        w, d = d, w
    profile = [((t-.5)*w, h) for t, h in PROFILES[name]]
    for (a, h), (b, k) in zip(profile, profile[1:]):
        vertical = a == b
        for sign in (-1, 1):
            v = sign*d/2
            if not vertical:
                points = [(a, 0), (b, 0)]
                if k:
                    points.append((b, k))
                if h:
                    points.append((a, h))
                f.m.face([f.p(x, v, y+z) for x, z in points[::sign]], wall)
            f.beam((a, v+sign*.24, y+h), (b, v+sign*.24, y+k), .14, LIGHT)
        f.m.face([f.p(x, v, y+z) for x, v, z in
                  ((a, -d/2-.24, h), (a, d/2+.24, h),
                   (b, d/2+.24, k), (b, -d/2-.24, k))],
                 '547686' if vertical else finish, 37 if vertical else 60)
        if vertical:
            for v in np.linspace(-d/2, d/2, round(d/1.25)+1):
                f.box(a, v, y+min(h,k), .12, .11, abs(k-h), STEEL, 33, 1)
        else:
            for v in np.linspace(-d/2, d/2, round(d/.85)+1):
                f.beam((a, v, y+h+.025), (b, v, y+k+.025), .045, STEEL, 1, .05)
        if h:
            f.beam((a, -d/2-.24, y+h), (a, d/2+.24, y+h), .15, STEEL)
    for sign, (u, h) in zip((-1, 1), (profile[0], profile[-1])):
        if h:
            # Close the raised eave on mono-pitch and inverted roofs.
            f.box(u-sign*.085, 0, y, .17, d, h, wall)
        f.box(u+sign*.085, 0, y+h-.12, .18, d+.5, .17, STEEL, 33, 1)
        base = f.m.ground(*f.xy(u+sign*.085, -d/2+.32))+.12
        f.drum(u+sign*.085, -d/2+.32, base, .076, y+h-base, STEEL)
    if name in ('gable', 'gambrel', 'bonnet', 'saltbox', 'twin', 'mansard'):
        for x, z in profile[1:-1]:
            if z < 2.35 or (name in ('gambrel', 'mansard') and abs(x) > w*.25):
                continue
            for sign in (-1, 1):
                end = f.offset(x, sign*d/2)
                end.box(0, sign*.06, y+.26, 1.05, .14, 1.24, STEEL)
                end.box(0, sign*.14, y+.35, .88, .06, 1.06, '537582', 32)
                end.box(0, sign*.19, y+.35, .07, .05, 1.06, LIGHT, lod=1)
                end.box(0, sign*.12, y+.21, 1.22, .32, .09, LIGHT, lod=1)
    # Flue starts below its local pitch. Do not run it across a roof light.
    (a, h), (b, k) = max(zip(profile, profile[1:]), key=lambda q: q[1][0]-q[0][0])
    x, z = (a+b)/2, -d*.23
    top = (h+k)/2 + 1.32
    f.box(x, z, y, .78, .87, top, '854b37' if kind == 'house' else STEEL)
    f.box(x, z, y+top, 1, 1.09, .16, LIGHT)
    for dx in (-.19, .19):
        f.drum(x+dx, z, y+top+.16, .14, .32, STEEL)
    return max(top+.48, max(h for _, h in profile)+.08)


def _balcony(f, x, y, width, paint):
    f.box(x, .69, y, width, 1.42, .16, LIGHT)
    f.box(x, 1.34, y+.16, width, .09, .91, '688f96', 37, 1)
    f.box(x, 1.34, y+1.07, width+.06, .13, .07, STEEL, 33, 1)
    for s in (-1, 1):
        u = x+s*(width/2-.065)
        f.box(u, .65, y+.16, .11, 1.3, .94, paint, lod=1)
        f.beam((u, .02, y-.68), (u, 1.18, y), .12, STEEL)


def _plate(f, x, y):
    number = int(abs(7*f.x + 13*f.z)) % 99 + 1
    f.box(x, .046, y, .34, .09, .23, STEEL, 33, 1)
    for i, digit in enumerate(f'{number:02d}'):
        u = x+(i-.5)*.142
        segments = ('abcdef', 'bc', 'abdeg', 'abcdg', 'bcfg',
                    'acdfg', 'acdefg', 'abc', 'abcdefg', 'abcdfg')[int(digit)]
        for key, dx, dy in zip('abcdefg', (0,1,1,0,-1,-1,0), (2,1,-1,-2,-1,1,0)):
            if key in segments:
                f.box(u+dx*.044, .1, y+.108+dy*.04,
                      .016 if dx else .094, .02, .082 if dx else .016, LIGHT, lod=1)


def _opening(f, x, y, span, height, wall, trim, glass, role, accent):
    # Each panel has a void. Four solid masonry pieces return to the glazing
    # plane. No outer box or opaque near-LOD proxy across these apertures.
    door = role in ('entry', 'service', 'balcony')
    sill, head, ratio = {
        'entry': (0, 2.67, .57), 'service': (0, 2.38, .48),
        'balcony': (.16, 2.51, .72), 'display': (.32, 2.95, .86),
        'stair': (.53, 2.82, .32), 'side': (1.12, 2.45, .4),
        'room': (.78, 2.52, .61), 'rear': (.94, 2.39, .54),
    }[role]
    width = min(span*ratio, 1.65 if role == 'service' else 2.25 if role == 'entry' else 4.3)
    a, b = x-width/2, x+width/2
    depth = .42 if role in ('entry', 'display') else .27
    def panel(l, t, bottom, top):
        if top > bottom:
            f.box((l+t)/2, -depth/2, y+bottom, t-l, depth, top-bottom, wall)
    panel(x-span/2, a, 0, height)
    panel(b, x+span/2, 0, height)
    panel(a, b, 0, sill)
    panel(a, b, head, height)
    low, high = y+sill, y+head
    f.m.face([f.p(u, -depth, v) for u, v in ((a,low),(b,low),(b,high),(a,high))],
             accent if role == 'service' else glass, 0 if role == 'service' else 32)
    for u in (a+.04, b-.04):
        f.box(u, -.045, low, .08, .17, high-low, trim, lod=1)
    f.box(x, -.045, high-.085, width, .17, .085, trim, lod=1)
    f.box(x, -.02, low, width, .31, .075, trim, lod=1)
    if role != 'service':
        f.box(x, -.105, low+.075, .065, .13, high-low-.16, trim, lod=1)
    if door or role == 'display':
        f.box(x, -.077, high-.46, width, .11, .08, trim, lod=1)
    if door:
        f.box(x+.16, -.018, low+.86, .045, .115, .39, 'c39752', 33, 1)
        if role != 'balcony':
            f.box(x, -.13, low+.08, width-.16, .085, .44, accent, lod=1)
            _plate(f, b+.2, low+1.55)
    if role == 'display':
        f.box(x, .08, y+.16, width+.1, .37, .16, r.stone)
        f.box(x, .32, y+3.03, width+.13, .13, .39, accent)
        for s in (-1, 1):
            f.box(x+s*width*.36, .15, y+3.12, .09, .32, .12, STEEL, 33, 1)
        f.beam((a-.1, .55, y+3.61), (b+.1, .55, y+3.61), 1.12, accent, 0, .14)
        f.box(x, 1.08, y+3.4, width+.2, .09, .21, LIGHT, lod=1)
    if role == 'entry':
        f.box(x, .72, y+2.79, width+.72, 1.53, .17, accent, 33)
        for s in (-1, 1):
            f.box(x+s*(width/2+.17), 1.26, y, .14, .14, 2.79, trim)
            f.box(x+s*(width/2+.17), .6, y, .14, 1.2, .68, wall)


def _bays(span, kind):
    return max(3, 2*round((span/(4.6 if kind == 'shop' else 3.65)-1)/2)+1)


def _storey(f, w, d, y, h, level, kind, style, palette, roads):
    wall, trim, glass, accent = palette
    # 05 specifically requires balconies towards the old town even if
    # the door faces an internal lane on the other side of the slab.
    target = r.oldbridge.coords[0]
    for side in range(4):
        span, depth = (d, w) if side % 2 else (w, d)
        face = Frame(f.m, f.x, f.z, f.a+side*pi/2).offset(0, depth/2)
        bays = _bays(span, kind)
        pitch = span/bays
        view = face.uv(*target)
        towards = view[1]+depth/2 >= abs(view[0])
        corner = kind == 'shop' and side % 2 and roads.distance(Point(face.xy(0,0))) < 12
        for i in range(bays):
            x = (i-bays//2)*pitch
            middle = i == bays//2
            balcony = kind == 'flat' and level and (towards or side == 0) and (
                i in (0, bays-1) if style % 3 == 0 else
                abs(i-bays//2) == 1 if style % 3 == 1 else
                i == (0 if level % 2 else bays-1))
            if not level and middle and side in (0, 2):
                role = 'entry' if side == 0 else 'service'
            elif not level and kind == 'shop' and (side == 0 or corner):
                role = 'display'
            elif balcony:
                role = 'balcony'
                _balcony(face, x, y, pitch*.9, accent)
            elif kind == 'flat' and side == 2 and middle:
                role = 'stair'
            elif side % 2:
                role = 'side'
            else:
                role = 'rear' if side == 2 else 'room'
            paint = accent if role == 'stair' else wall
            _opening(face, x, y, pitch, h, paint, trim, glass, role, accent)
            if kind == 'house':
                # Board laps stop at both casings, including the service door.
                for j in range(1, 12):
                    for s in (-1, 1):
                        face.box(x+s*pitch*.429, .012, y+j*h/12, pitch*.142, .035, .032, trim, lod=1)
            if kind == 'flat' and role == 'stair':
                for j in range(4):
                    face.box(x+pitch*.32, .064, y+.9+j*.32, .14, .15, .21, trim, lod=1)
        face.box(-span/2+.09, .037, y, .18, .09, h, trim, lod=1)
        if kind == 'house' or not level or style % 3 == 1:
            face.box(0, .055, y+h-.17, span, .125, .15, trim, lod=1)


def _steps(f, depth, y, length):
    # A level porch and individual solid treads at downhill thresholds.
    ground = lambda v: f.m.ground(*f.xy(0, depth/2+v))
    drop = max(0, y-ground(length)-.17)
    count = max(1, int(np.ceil(drop/.165)))
    run = min(.32, (length-(1.52 if length >= 1.85 else .9))/count)
    landing = length-count*run
    for j in range(count+1):
        v = landing+(j-.5)*run if j else landing/2
        bottom = ground(v)-.34
        top = y-j*drop/count
        f.box(0, depth/2+v, bottom, 2.82, run if j else landing, top-bottom, r.stone)
    if count > 2:
        for s in (-1, 1):
            for v, h in ((landing, y), (length, y-drop)):
                f.box(s*1.32, depth/2+v, h-.14, .08, .08, 1.05, STEEL, 33, 1)
            f.beam((s*1.32, depth/2+landing, y+.91),
                   (s*1.32, depth/2+length, y-drop+.91), .08, STEEL)


def _garden(f, w, d, y, kind, free):
    face = Frame(f.m, f.x, f.z, f.a+pi)
    depth = {'house': 5.6, 'flat': 2.65, 'shop': 1.55}[kind]
    patch = r.cell(*face.xy(0, d/2+depth/2), w-.6, depth, face.a).intersection(free).buffer(0)
    if patch.area > .05:
        r.ground_plane(f.m, patch, 'b6ad99' if kind == 'shop' else '84905f', .135)
    # Keep a clear central service door. Bin enclosure / raised herb bed.
    for s in (-1, 1):
        u, v = s*w*.32, d/2+depth*.58
        bed = r.cell(*face.xy(u, v), 2.1, .94, face.a)
        if not patch.covers(bed):
            continue
        lo, hi = f.m.range(bed)
        face.box(u, v, lo, 2.1, .94, hi-lo+.32, WOOD)
        face.box(u, v, hi+.32, 1.9, .79, .36 if kind != 'shop' else .12,
                 '496549' if kind != 'shop' else STEEL)
        if kind == 'house':
            for j in range(5):
                x = s*(1.85+j*.89)
                z = d/2+depth-.23
                base = f.m.ground(*face.xy(x,z))
                face.box(x, z, base-.12, .105, .105, 1.36, LIGHT, lod=1)
                if j:
                    prev = f.m.ground(*face.xy(x-s*.89,z))
                    for h in (.52, 1.06):
                        face.beam((x-s*.89,z,prev+h), (x,z,base+h), .09, WOOD)
    _steps(face, d, y, depth-.15 if kind == 'house' else min(depth, 1.8))


def _build(m, plans, roads):
    footprints = r.unite(*(plan[0] for plan in plans))
    paving = []
    for g, f, w, d, levels, kind, path in plans:
        width = {'flat': 3.05, 'house': 3.35, 'shop': 2.55}[kind]
        drive = LineString(path).buffer(width/2, cap_style=2, quad_segs=4)
        if kind == 'shop':
            drive = drive.union(r.cell(*f.xy(0, d/2+.96), w, 1.92, f.a))
        paving.append(drive)
    paths = r.unite(*paving).difference(footprints).difference(roads)
    r.ground_plane(m, paths, 'b8b2a7', .165)
    taken = r.unite(paths, roads, footprints)
    for g, f, w, d, levels, kind, path in plans:
        rng = random.Random(f'{kind}/{f.x:.3f}/{f.z:.3f}')
        profiles = list(PROFILES)
        if kind == 'flat':
            profiles = list(TERRACES) + ['shed', 'twin', 'monitor', 'saw', 'mansard', 'clerestory']
        prefix = {'flat':'南岸公寓', 'shop':'南岸店铺', 'house':'球场木屋'}[kind]
        family = choose(m, g, [prefix+'-'+name for name in profiles])
        name = family.split('-', 1)[1]
        style = profiles.index(name)
        wall = rng.choice(PAINTS[kind].split())
        accent = ('476865', '8e4134', '596673', 'ac773c')[style % 4]
        trim = LIGHT if kind == 'house' or style % 2 else 'c2b9a6'
        glass = rng.choice(['406170', '537381', '456168'])
        finish = '525b60' if rng.random() < .74 else '874837'
        low, base = m.range(g)
        y = base+.16
        f.box(0, 0, low, w, d, y-low, '887f72')
        _steps(f, d, y, 4.9 if kind == 'house' else 1.85)
        length = {'house': 5.6, 'flat': 2.65, 'shop': 1.55}[kind]
        yard = r.cell(*f.xy(0, -(d+length)/2), w, length, f.a).difference(taken)
        _garden(f, w, d, y, kind, yard)
        taken = taken.union(yard)
        step = levels-(2 if style in (2, 4) else 1) if name in TERRACES else levels
        upper, a, b = f, w, d
        floor = y
        for j in range(levels):
            if j == step:
                l, rt, front, back = TERRACES[name]
                upper = f.offset(w*(l-rt)/2, d*(back-front)/2)
                a, b = w*(1-l-rt), d*(1-front-back)
                f.box(0, 0, floor-.15, w+.15, d+.15, .15, '857a69')
                for side, gap in enumerate((front, l, back, rt)):
                    if not gap:
                        continue
                    edge = Frame(m, f.x, f.z, f.a+side*pi/2)
                    span, depth = (d,w) if side % 2 else (w,d)
                    edge.box(0, depth/2-.08, floor, span, .14, 1.04, '61808a', 37)
                    edge.box(0, depth/2-.08, floor+1.04, span, .16, .08, STEEL, 33)
                m.shell(g, low, floor, wall)
                lower_top = floor
            h = 3.95 if not j and kind == 'shop' else 3.22 if kind == 'house' else 3.39
            paint = trim if j >= step else wall
            _storey(upper, a, b, floor, h, j, kind, style, (paint, trim, glass, accent), roads)
            floor += h
        if step < levels:
            m.shell(r.cell(upper.x, upper.z, a, b, f.a), lower_top, floor, trim)
        else:
            m.shell(g, low, floor, wall)
        rise = _roof(upper, a, b, floor, name, wall, finish, kind)
        era, ref, change = {
            'flat': ('1970–2010', 'Bygdøynesveien 15', '更新阳台侧屏，背院梯窗'),
            'shop': ('1920–1980', 'Øvre Holmegate', '加深橱窗，后院收货'),
            'house': ('1940–1990', 'Gamle Stavanger', '更新门廊，后院菜圃'),
        }[kind]
        bays = f'{_bays(w,kind)}×{_bays(d,kind)}'
        if step < levels:
            bays += f' / {step+1}F+ {_bays(a,kind)}×{_bays(b,kind)}'
        record(m, g, prefix, family, era, ref, levels, bays,
               f'{wall} / {trim} / glass32 / {finish} / steel',
               f'门向 xz ({-sin(f.a):.2f},{cos(f.a):.2f})，后勤反向，路长{LineString(path).length:.1f}m',
               name + (' / 梯房排风' if name in TERRACES else ' / 立缝烟道'), change,
               door=path[0], curb=path[-1],access=path, height=round(floor+rise-y, 2))
    return paths
