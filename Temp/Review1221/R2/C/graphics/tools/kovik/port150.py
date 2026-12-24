"""West harbour 150: container terminal, rail yard, West Harbour station
(西港站), goods sheds and their links to the street. Replaces revision147.harbour.

Applies R01 (public forecourt first), R16 (window parts as separate trades),
R19 (shed spans follow the structure), R22, R23 (each door is linked to a real
curb) and R26. Not applicable: R02-R05 housing, R06 skyline, R14/R21 rooftop
overlays. Approved positions are kept: the 147 berth frame, the six 5.76 m
sidings, the station at the south end of the yard, the three surveyed
warehouse footprints on 老站路, the v5 gate polygon and the 147 main-line
alignment and grade. The liner, customs hall and cruise terminal stay deleted.
The former cruise apron is a quay garden. The central station is not
reinstated.

The at-grade main line ends at HANDOFF (chainage on revision147.rail) on a
bank-seat abutment. Beyond it, branch road 66 (s ~ 555) and the ring road
(s ~ 603) pass underneath. The main thread's viaduct starts there and reaches
revision148.viaduct at (1760, -4520), 30.38 m. Track level is always
revision147.track_level.

References, all inferred, none surveyed. Station: Bergen stasjon (1913,
brick and stone booking range, single glazed trainshed) and Trondheim S
(1882, terminus forecourt). Goods sheds: Brattøra goods sheds, Trondheim
(brick, timber canopies, rail and road docks). Transit shed: Oslo
Vippetangen sheds (1930s concrete frame). Market conversion: Vippa food hall
and Bergen Fisketorget (corrugated shed, new glazed entrance in an old bay).
Terminal: Port of Oslo Sydhavna (RTG blocks and gate canopy).
"""
from mesh import *
import revision148 as r
from register150 import choose, record
from shapely.ops import substring, nearest_points
import docks
from docks import Frame, YARD, APRON, container, trailer, hull, mast, quay, BOXES

p = r.prev
a, P, tr = r.a, r.P, r.tr

# The 147 deck began at lift_at - 19. 148 lowered the ground there and branch
# road 66 now crosses at ~555, so the bank seat moves back to firm grade.
HANDOFF = 522.0
PLATFORM = 7.23
RAIL = 6.38

BRICK, BRICK2, BUFF = '94503b', 'a86a4c', 'b9a27f'
STONE, GRANITE, SLATE = 'd2c5aa', '8f8a80', '3d474d'
IRON, ZINC, COPPER = '33403f', '6c7774', '4f8071'
GLASS, DARKGLASS, FRAME = '2f4955', '263840', '2e3434'
TIMBER, TAR, CREAM, WHITE = '6a4a33', '3b3430', 'e2d7b9', 'e8e8dd'
CONC, PAVE, ASPHALT = 'a7a296', 'b3a48e', '5f6061'
AMBER, RUST = 'e6b340', '8d4632'


def harbour(m):
    q = Frame(m, p.F.x, p.F.z, p.F.a)
    _platforms(m)
    _terminal(m, q)
    _berths(m)
    _yard(m, q)
    _mainline(m)
    _station(m, q)
    _sheds(m, q)
    _garden(m, q)


def handoff():
    """Chainage, world point, track level and bearing of the viaduct seam."""
    s = HANDOFF
    a0, b0 = p.rail.interpolate(s), p.rail.interpolate(s + 1)
    return s, (a0.x, float(p.track_level(s)), a0.y), atan2(b0.y - a0.y, b0.x - a0.x)


# ---------------------------------------------------------------- helpers

def seeded(g, tag):
    x, z = g.centroid.coords[0]
    return random.Random(f'port150:{tag}:{x:.1f}:{z:.1f}')


def wall_frame(m, a0, b0):
    """Frame on segment a0->b0: v runs along the wall, +u is the outward
    normal of a counter-clockwise footprint."""
    dx, dz = b0[0] - a0[0], b0[1] - a0[1]
    return Frame(m, a0[0], a0[1], atan2(-dx, dz)), hypot(dx, dz)


def quad(f, pts, color, mat=0, lod=0):
    f.m.face([f.p(*t) for t in pts], color, mat, lod)


def bays(L, target):
    n = max(1, round(L / target))
    return [L * i / n for i in range(n + 1)]


def skin(f, L, floors, edges, wall, mat, depth=.34, frac=.55, blank=None,
         doors=(), trim=None, glass=GLASS, door=TIMBER, mullion=True, lod=0):
    """Punched wall. floors: (y0, y1, sill, head). edges: bay boundaries
    along v. The skin occupies u in [0, depth]; glass sits in the reveal."""
    for k, (y0, y1, sill, head) in enumerate(floors):
        for i in range(len(edges) - 1):
            v0, v1 = edges[i], edges[i + 1]
            bw, vc = v1 - v0, (v0 + v1) / 2
            if bw < .05:
                continue
            if blank and blank(i, k):
                f.box(depth / 2, vc, y0, depth, bw, y1 - y0, wall, mat, lod)
                continue
            isdoor = (k, i) in doors
            s = 0 if isdoor else sill
            ow = bw * frac
            pw = (bw - ow) / 2
            if s > 0:
                f.box(depth / 2, vc, y0, depth, bw, s, wall, mat, lod)
            for c in (v0 + pw / 2, v1 - pw / 2):
                f.box(depth / 2, c, y0 + s, depth, pw, head - s, wall, mat, lod)
            f.box(depth / 2, vc, y0 + head, depth, bw, y1 - y0 - head, wall, mat, lod)
            l, rr = vc - ow / 2, vc + ow / 2
            quad(f, [(.03, l, y0 + s), (.03, rr, y0 + s), (.03, rr, y0 + head), (.03, l, y0 + head)],
                 door if isdoor else glass, 0 if isdoor else 32, lod)
            quad(f, [(0, l, y0 + head), (depth, l, y0 + head), (depth, rr, y0 + head), (0, rr, y0 + head)],
                 wall, mat, lod)
            if isdoor:
                f.box(.06, vc, y0, .08, .1, head, FRAME, 33, 2)
                continue
            if trim:
                f.box(depth + .05, vc, y0 + s - .11, .2, ow + .34, .11, trim, 0, 2)
            if mullion and ow > 1.5:
                f.box(.08, vc, y0 + s, .1, .1, head - s, FRAME, 33, 2)
                if head - s > 2.2:
                    f.box(.08, vc, y0 + s + (head - s) * .72, .1, ow, .09, FRAME, 33, 2)


def footprint(f, u0, u1, v0, v1):
    return [f.xy(u0, v0), f.xy(u1, v0), f.xy(u1, v1), f.xy(u0, v1)]


def walls(m, f, u0, u1, v0, v1, spec, depth=.34, ybot=None, ytop=None, wall=BRICK, mat=40, lod=0):
    """Four counter-clockwise walls of a frame-aligned block. spec(e, L)
    returns skin keyword arguments; e = 0 (-v end), 1 (+u), 2 (+v), 3 (-u)."""
    pts = footprint(f, u0, u1, v0, v1)
    for e in range(4):
        g, L = wall_frame(m, pts[e], pts[(e + 1) % 4])
        kw = spec(e, L)
        if kw is None:
            continue
        c, k = kw.pop('wall', wall), kw.pop('mat', mat)
        skin(g, L, depth=depth, wall=c, mat=k, lod=lod, **kw)
        if ybot is not None:
            g.box(depth / 2, L + depth / 2, ybot, depth, depth, ytop - ybot, c, k, lod)


def pitched(m, f, uc, vc, w, d, y, rise, over, roofc, wallc, mat=0, wmat=40, hip=0., lod=0, gutter=True):
    """Ridge along v. Eaves drop so the roof plane meets the wall head at y."""
    k = rise / (w / 2)
    ye = y - k * over
    hu, hv = w / 2 + over, d / 2 + over
    rv = hv - hip if hip else hv
    E = [f.p(uc - hu, vc - hv, ye), f.p(uc + hu, vc - hv, ye), f.p(uc + hu, vc + hv, ye), f.p(uc - hu, vc + hv, ye)]
    R0, R1 = f.p(uc, vc - rv, y + rise), f.p(uc, vc + rv, y + rise)
    m.face([E[1], E[2], R1, R0], roofc, mat, lod)
    m.face([E[3], E[0], R0, R1], roofc, mat, lod)
    if hip:
        m.face([E[0], E[1], R0], roofc, mat, lod)
        m.face([E[2], E[3], R1], roofc, mat, lod)
    else:
        for t in (-1, 1):
            m.face([f.p(uc - w / 2, vc + t * d / 2, y), f.p(uc + w / 2, vc + t * d / 2, y),
                    f.p(uc, vc + t * d / 2, y + rise)], wallc, wmat, lod)
            for side in (-1, 1):
                m.beam(f.p(uc + side * hu, vc + t * hv, ye), f.p(uc, vc + t * hv, y + rise), .24, .3, CREAM, 0, 1)
    m.beam(R0, R1, .34, .26, '2b3133', 33, 1)
    if gutter:
        for side in (-1, 1):
            f.box(uc + side * (hu + .08), vc, ye - .2, .2, 2 * hv, .2, IRON, 33, 2)


def slab(m, g, top, color, mat=48, lod=0):
    """Solid paving or plinth down into the ground. Never a floating sheet."""
    for part in parts(g):
        if part.area < .5:
            continue
        lo, _ = m.range(part)
        m.prism(part, min(lo, top - .3), top, '7c776c', 48, color, lod)


def walk(m, a0, b0, width, top=None, color=PAVE):
    line = LineString([a0, b0])
    if line.length < .2:
        return
    g = line.buffer(width / 2, cap_style=2)
    lo, hi = m.range(g)
    slab(m, g, top if top is not None else max(YARD + .05, hi - .16), color, 46, 1)


def curb_on(line, half, pt):
    """Footway edge of a surveyed road nearest to pt."""
    c = nearest_points(line, Point(pt))[0]
    dx, dz = pt[0] - c.x, pt[1] - c.y
    n = hypot(dx, dz) or 1
    return c.x + dx / n * half, c.y + dz / n * half


ROADS = {i: G(o) for i, o in enumerate(P['roads'])}
HALF = {i: (4.3, 7.3, 10.75)[o['roadClass']] for i, o in enumerate(P['roads'])}


# ---------------------------------------------------------------- ground

def _platforms(m):
    port = a.port
    for obj, color in ((port, '87867d'), (port['railYard'], '82796c'), (port['cruise'], 'b1ac9e')):
        m.prism(G(obj), -2.5, YARD, '79766b', 48, roof=color)
    apron = G(port['aprons'][0])
    m.plane(apron, APRON, 'a6a497')
    quay(docks.berth_frame(m, G(P['berths'][0])), basis(apron)[3], True)
    # The old cruise apron is a public quay edge. No ship, no terminal.
    promenade = G(port['aprons'][1])
    m.plane(promenade, APRON, 'b8ae9c', 48)
    quay(docks.berth_frame(m, G(P['berths'][2])), basis(promenade)[3], False)


# ---------------------------------------------------------------- terminal

def _rtg(f, rng):
    """Rubber-tyred gantry over six rows and the truck lane (+u)."""
    paint = 'd69337'
    for s in (-9.7, 14.1):
        for dv in (-5.2, 5.2):
            f.box(s, dv, YARD, 1.7, 3.4, 1.5, '2b2f30', 33, 2)
            f.beam((s, dv, YARD + 1.5), (s, dv * .55, 22.6), 1.2, paint, 0, 2.6)
        f.box(s, 0, YARD + 1.5, 1.5, 12.4, 1.5, 'be792e', 33)
    for dv in (-2.9, 2.9):
        f.box(2.2, dv, 22.6, 26.2, 1.5, 2.06, paint, 33)
    t = rng.uniform(-6, 8)
    f.box(t, 0, 24.66, 7.6, 7.2, 1.9, CREAM, 33, top=ZINC)
    f.box(t, 0, 20.3, 2.55, 12.2, .86, AMBER, 33)
    for dv in (-2, 2):
        f.beam((t, dv, 21.1), (t, dv, 24.7), .16, '2b2f30')
    # Operator cab with glazed floor panel and access ladder on the leg.
    f.box(t + 4.6, 3.2, 21.1, 2.6, 2.4, 2.6, WHITE, 33)
    f.box(t + 5.92, 3.2, 21.35, .06, 2.1, 1.9, GLASS, 32, 1)
    f.box(t + 4.6, 4.42, 21.35, 2.1, .06, 1.9, GLASS, 32, 1)
    f.box(14.9, 5.2, YARD + 1.5, .9, .08, 20.8, IRON, 33, 2)
    f.m.beacons.append((*f.p(2.2, 0, 24.9), .35))


def _block(m, q, g, uc, vc, rng, crane):
    f = q.offset(uc, vc)
    m.plane(g, YARD + .06, '686963')
    for side in (-1, 1):
        f.stripe(side * 8.6, 0, YARD + .105, .22, 94, AMBER)
        f.stripe(0, side * 47.4, YARD + .105, 16.8, .3, AMBER)
    f.stripe(10.6, 0, YARD + .1, 3.6, 94, '4f5150', 2)
    top = 0
    for j in range(7):
        company = rng.choice(BOXES)
        for i in range(6):
            count = rng.choice([0, 1, 2, 2, 3, 3, 3, 4, 4, 5])
            top = max(top, count)
            for k in range(count):
                color = company if rng.random() < .35 else rng.choice(BOXES)
                container(f, (i - 2.5) * 2.72, (j - 3) * 13.1, YARD + .06 + 2.59 * k, color,
                          -1 if j == 0 else 1 if j == 6 else 0)
        if rng.random() < .28:
            trailer(f.offset(10.6, (j - 3) * 13.1), YARD, rng.choice(BOXES), rng.choice((WHITE, 'bd4828', AMBER)))
    if top:
        m.shell(Polygon(footprint(f, -8.2, 8.2, -46, 46)), YARD, YARD + 2.59 * top, '785743')
    if crane:
        _rtg(f.offset(0, rng.choice((-2, -1, 0, 1, 2)) * 13.1), rng)


def _gate(m):
    g = G(a.port['gate'])
    x, z, w, d, yaw = basis(g)
    f = Frame(m, x, z, yaw)
    rng = seeded(g, 'gate')
    y = YARD + .068
    m.plane(g, y, '73787a', 48)
    for i in range(9):
        u = (i - 4) * 8.32
        f.stripe(u, -10, y + .055, .24, 88, CREAM, 2)
        f.box(u, 38, y, 1.4, 16, .3, 'bdb9ae', 48, 1)
        f.box(u, 31, y + .3, 1.1, 1.1, .9, AMBER, 33, 2)
        if i < 8:
            lane = u + 4.16
            f.stripe(lane, 18, y + .05, 3.4, 18, '5d5f5c', 2)
            for k in range(rng.choice((0, 1, 1, 2, 3))):
                trailer(f.offset(lane, -42 + k * 19.8), y, rng.choice(BOXES), rng.choice((WHITE, 'bd4828', AMBER)))
            f.box(lane - 1.9, 46.2, y + .95, .14, .14, .14, '20262a', 33, 2)
            f.beam((lane - 1.9, 46.2, y + 1.02), (lane + 1.9, 46.2, y + 1.02), .07, 'c43c2c', 2)
        if 0 < i < 9:
            # Check-in booth: glazed on the lane sides, steel roof, door to the island.
            f.box(u, 40, y + .3, 1.2, 3.6, .9, '8c9090', 33, 1)
            f.box(u, 40, y + 1.2, 1.2, 3.6, 1.9, GLASS, 32, 1, top=WHITE)
            f.box(u, 40, y + 3.1, 1.6, 4.2, .25, WHITE, 33, 1)
        f.box(u, 36, y + .3, .5, .5, 6.8, '9aa1a0', 33)
    f.box(0, 38, y + 7.1, 69.4, 19.7, .9, '3b6469', 33, top='759296', shell=True)
    f.box(0, 28.1, y + 6.4, 69.4, .4, .7, CREAM, 33, 1)
    for i in range(8):
        u = (i - 3.5) * 8.32
        f.box(u, 28, y + 5.1, 3, .6, 1.2, '20282b', 33, 2)
        f.box(u, 27.66, y + 5.4, 1.4, .13, .6, '86d6a5' if i % 3 else 'cb673f', 47, 2)
    # OCR portal across the inbound lanes.
    for u in (-34.5, 34.5):
        f.box(u, 4, y, .7, .7, 7.4, '9aa1a0', 33, 1)
    f.box(0, 4, y + 7.4, 69.8, .8, .8, '9aa1a0', 33, 1)
    for i in range(8):
        f.box((i - 3.5) * 8.32, 4, y + 6.5, .6, .5, .9, '20282b', 33, 2)
    # Gate office (1978, ribbon windows), on the +x side, door to the lanes.
    road = ROADS[2]
    of = f.offset(-50, 20)
    og = Polygon(footprint(of, -7, 7, -15, 15))
    assert not og.intersects(g) and G(a.port).covers(og)
    lo, base = m.range(og)
    base = max(base, YARD + .1)
    slab(m, og.buffer(.6, join_style=2), base, GRANITE, 38)
    floors = [(base, base + 3.5, 1.05, 2.75), (base + 3.5, base + 7, .95, 2.6)]
    def spec(e, L):
        long = e in (1, 3)
        edge = bays(L, 3.75 if long else 3.5)
        stair = (lambda i, k: i == len(edge) - 2) if e == 3 else None
        return dict(floors=floors, edges=edge, frac=.82 if long else .5, blank=stair,
                    doors={(0, 3)} if e == 1 else set(), trim='c8c4b8', wall='b9b5aa', mat=39)
    walls(m, of, -7, 7, -15, 15, spec, ybot=base, ytop=base + 7)
    of.box(0, 0, base + 7, 14.7, 30.7, .55, 'c8c4b8', 39, top='5d6466')
    of.box(-2, 8, base + 7.55, 5, 6, 2.1, '8b9293', 45, 1, top=ZINC)
    for dv in (-6, -2, 2):
        of.drum(3.5, dv, base + 7.55, .7, 1.3, '9aa1a0')
    of.box(8.2, 0, base + 3.05, 3, 6, .25, WHITE, 33, 1)
    # Fourth bay of the eight on the office's east wall.
    door = of.xy(7.03, -1.875)
    curb = f.xy(-34, 20)
    walk(m, door, curb, 2.4, y + .02, '9c9a92')
    record(m, og, 'terminal gate office', 'Ribbon', '1978', 'Oslo Sydhavna gate',
           '2 floors 3.5 m', '8 x 3.75 m long sides', 'precast panel, ribbon glazing, zinc plant room',
           'door to gate island; trucks reach 横街 through the gate apron', 'flat, plant room and vents',
           exception='inside terminal fence, curb via gate apron', door=door, curb=curb, access=[door, curb], height=7.6)
    # Paved link from the gate throat to the 横街 curb.
    end = [f.xy(-34, 56), f.xy(34, 56)]
    reach = [nearest_points(road.buffer(HALF[2] - .2).exterior, Point(e))[0].coords[0] for e in end]
    link = Polygon(end + reach[::-1]).convex_hull.difference(road.buffer(HALF[2] - .3)).difference(g)
    slab(m, link.difference(G(a.port)), YARD + .06, '73787a')
    m.plane(link.intersection(G(a.port)), YARD + .066, '73787a', 48)
    return g


def _terminal(m, q):
    gate = _gate(m)
    port = G(a.port)
    rng = random.Random('port150:stacks')
    blocks = []
    for uc in (62, 89, 116, 143):
        for vc in (-20, 85, 190, 295, 400, 505):
            g = Polygon(footprint(q, uc - 9.7, uc + 14.1, vc - 48, vc + 48))
            if port.covers(g) and not g.intersects(gate.buffer(10)):
                blocks.append((uc, vc))
    for n, (uc, vc) in enumerate(blocks):
        g = Polygon(footprint(q, uc - 8.4, uc + 8.4, vc - 47, vc + 47))
        _block(m, q, g, uc, vc, random.Random(f'port150:block:{uc}:{vc}'), n % 3 == 1)
    # Interchange road between stacks and rail yard, lamps on the stack side.
    for v in range(-120, 520, 11):
        q.stripe(172, v, YARD + .08, .28, 5.7, CREAM, 2)
    for v in range(-110, 520, 64):
        m.lamp(*q.xy(163.5, v), YARD)
    for i, (u, v) in enumerate(((176, 40), (168, 150), (176, 318), (168, 420), (30, 74), (22, 218),
                                (14, 381), (30, 515))):
        trailer(q.offset(u, v), APRON if u < 48 else YARD, BOXES[i], WHITE)


# ---------------------------------------------------------------- quay

def _quay_crane(f, trolley, paint):
    for x, top in ((5.4, 9.5), (43.3, 35.5)):
        f.box(x, 0, 10.2, 1.8, 20.3, 1.9, paint, 33)
        for s in (-1, 1):
            v = s * 8.4
            f.box(x, v, 6.3, 2.3, 6.9, 1.8, '323e44', 33, 2)
            f.box(x, v, 8, 2.7, 7.6, 2.4, AMBER, 33)
            f.beam((x, v, 11), (top, 4.96 * s, 42), 2.05, paint, 0, 3.7)
            f.beam((x, v, 12), (top, -4.96 * s, 38), .67, paint, 2, 1.5)
        f.box(top, 0, 39.5, 3.5, 13, 2.4, paint, 33)
    for s in (-1, 1):
        v = s * 4.96
        f.box(2, v, 41.6, 88, 1.45, 2.05, paint, 33)
        f.box(2, v, 43.65, 88, 1.68, .34, CREAM, 33, 2)
        f.beam((9.5, v, 42), (13.4, v, 69), 1.68, paint, 0, 3)
        f.beam((34, v, 42), (13.4, v, 69), 1.48, paint, 0, 2.4)
        for tip in (-41, -19, 45):
            f.beam((13.4, v, 69), (tip, v, 43.8), .29, '323e44', 2, .43)
        f.beam((5.4, s * 8, 12), (35.5, v, 39.7), .8, paint, 2, 1.5)
        for u in (trolley - 1.8, trolley + 1.8):
            f.beam((u, s * 3.5, 27.2), (u, s * 3.5, 41), .13, '323e44', 1)
    f.box(13.4, 0, 68, 2.94, 12.2, 2.3, CREAM, 33)
    # Machinery house: ribbed cladding, louvre band, door to the boom walkway.
    f.box(38, 0, 44, 13, 10.2, 5.3, CREAM, 45, top='86796b', shell=True)
    f.box(38, 5.12, 47.2, 10, .08, .9, '5d6a6d', 42, 2)
    f.box(31.45, 2.8, 44, .08, 1.1, 2.2, '5d6a6d', 33, 2)
    f.box(38, 0, 45, 13.2, 10.5, 1, paint, 33, 2)
    f.box(trolley, 0, 40.7, 6.5, 11.5, 2, '637379', 33)
    # Hanging cab: steel frame with real glass on three sides and the floor.
    f.box(trolley + 3, 4.8, 37.4, 2.8, 3.3, .25, WHITE, 33, 1)
    f.box(trolley + 3, 4.8, 37.65, 2.6, 3.1, 2.4, GLASS, 32, 1, top=WHITE)
    f.box(trolley + 3, 4.8, 40.05, 2.8, 3.3, .3, WHITE, 33, 1)
    f.box(trolley, 0, 26.5, 3.7, 12.1, .95, AMBER, 33)
    f.box(-41.5, 0, 41.6, 1.45, 11.7, 2.1, CREAM, 33)
    for x, y in ((13.4, 70.45), (-41.5, 43.9)):
        f.m.beacons.append((*f.p(x, 0, y), .65))


def _house(f, v, w, length, y, decks, paint):
    """Accommodation block: decks with punched portholes and a glazed bridge."""
    m = f.m
    h = 2.9
    for k in range(decks):
        y0 = y + k * h
        g = f.offset(0, v)
        floors = [(y0, y0 + h, .95, 2.05)]
        def spec(e, L):
            return dict(floors=floors, edges=bays(L, 2.6), frac=.46, wall=WHITE, mat=0, mullion=False, trim=None)
        walls(m, g, -w / 2, w / 2, -length / 2, length / 2, spec, depth=.22)
        g.box(0, 0, y0 + h - .02, w + .5, length + .5, .18, CREAM, 0, 1)
    yb = y + decks * h
    g = f.offset(0, v - 2)
    g.box(0, 0, yb, w + 3.8, 9, .9, WHITE, 0)
    g.box(0, 0, yb + .9, w + 3.4, 8.6, 1.7, GLASS, 32, 0, top=WHITE)
    for k in range(-5, 6):
        g.box(k * (w + 3.4) / 11, -4.3, yb + .9, .14, .14, 1.7, WHITE, 33, 2)
    g.box(0, 0, yb + 2.6, w + 4.2, 9.6, .45, WHITE, 33)
    for s in (-1, 1):
        g.box(s * (w / 2 + 1.9), -4.4, yb - .9, .1, .1, 1, WHITE, 33, 2)
    mast(f, v - 2, yb + 3.05, 9.5)
    return yb


def _freighter(f, ship, index, rng):
    paint = ('253e51', '2a5052')[index]
    length, w, y = hull(f, ship, paint, False)
    n = 11 - index
    for j in range(12):
        v = -83.5 + j * 13.75
        f.box(0, v, y, w - 3, 13.1, .76, '637379', 33)
        height = rng.choice([2, 3, 3, 4, 4, 5])
        for k in range(height):
            owner = rng.choice(BOXES)
            for i in range(n):
                if k == height - 1 and rng.random() < .19:
                    continue
                container(f, (i - (n - 1) / 2) * 2.63, v, y + .76 + 2.59 * k,
                          owner if rng.random() < .43 else rng.choice(BOXES),
                          -1 if j == 0 else 1 if j == 11 else 0)
    f.m.shell(Polygon(rect(*f.xy(0, -8), w - 4, 164, f.a)), y, y + 6.8, '77463a')
    _house(f, 96, w - 7, 16, y, 5, paint)
    f.box(-4, 107, y + 5, 7.8, 8.6, 17, paint, 33, shell=True)
    f.box(-4, 107, y + 22, 7.9, 8.8, 2.85, 'be5730', 33)
    for u in (-6, -3):
        f.drum(u, 107, y + 24.85, 1.02, 1.5, '323e44')
    for s in (-1, 1):
        f.box(s * (w / 2 - 2), 99, y + 5.62, 2.76, 8.4, 2.22, 'df6c2e', 33, 2, CREAM)
        f.drum(s * 3, -length / 2 + 22, y, 1.65, 1.93, '637379')
    mast(f, -length / 2 + 14, y, 11.5)


def _berths(m):
    rng = random.Random('port150:ships')
    for i in (0, 1):
        line = G(P['berths'][i])
        f = docks.berth_frame(m, line)
        g = G(P['berths'][i]['ship'])
        x, z, _, _, _ = basis(g)
        _freighter(Frame(m, x, z, f.a), g, i, rng)
        for j, off in enumerate((-67.2, 0, 67.2)):
            crane = f.offset(0, line.length / 2 + off)
            _quay_crane(crane, (-22.8, -8.3, -16.7, 13.5)[i + j], ('bf4d32', 'ad462d')[i])
            if i + j == 3:
                container(crane, 13.5, 0, 23.96, '9c5037', 1)


# ---------------------------------------------------------------- yard

SIDINGS = [230 + j * 5.76 for j in range(6)]


def _siding(q, u):
    return LineString([q.xy(u, 526), q.xy(u, -80), q.xy(230, -190)])


def _rmg(f, rng):
    """Rail-mounted gantry over all six sidings, legs on their own rails."""
    paint = 'a8563d'
    for u in (221.2, 267.6):
        f.box(u, 0, YARD, 2.6, 16, 1.9, '934334', 33)
        for s in (-1, 1):
            f.box(u, 6.6 * s, YARD, 2.2, 2.8, .9, '2b2f30', 33, 2)
            f.beam((u, 7.2 * s, YARD + 1.9), (u, 2.5 * s, 21.4), 1.3, paint, 0, 2.2)
    for s in (-1, 1):
        f.box(244.4, 2.5 * s, 21.1, 52, 1.4, 2.2, CREAM, 33)
    t = rng.choice(SIDINGS)
    f.box(t, 0, 23.3, 6.5, 6.4, 1.5, paint, 33)
    f.box(t, 0, 19.3, 4.6, 5.4, 1.8, IRON, 33, 1)
    f.box(t + 3.2, 2.1, 18.9, 2.2, 2.3, 2.3, GLASS, 32, 1, top=WHITE)
    for dv in (-1.7, 1.7):
        f.beam((t, dv, 14.2), (t, dv, 19.3), .16, '2b2f30')
    f.box(t, 0, 13.7, 2.5, 12, .6, AMBER, 33)
    f.m.beacons.append((*f.p(244.4, 0, 23.5), .35))


def _wagons(q, u, first, last, kind, rng):
    f = q.offset(u, 0)
    pitch = 20.96
    for k in range(int((last - first) / pitch)):
        v = first + pitch / 2 + k * pitch
        f.box(0, v, 7.36, 2.88, 19.74, .68, '323e44', 33, 2)
        for dv in (-6.7, 6.7):
            f.box(0, v + dv, 6.53, 2.31, 2.93, .85, '393832', 33, 1)
        f.box(0, v + 9.95, 7.5, .5, .18, .4, '1d1f20', 33, 2)
        if kind == 'flat':
            container(f, 0, v - 3.27, 8.04, rng.choice(BOXES), 1)
            if rng.random() < .8:
                f.box(0, v + 6.03, 8.04, 2.44, 6.06, 2.54, rng.choice(BOXES), 33)
        elif kind == 'van':
            f.box(0, v, 8.04, 2.88, 18.83, 2.72, '425e65', 45, top='756c5c')
            for dv in (-3, 3):
                f.box(1.47, v + dv, 8.2, .06, 4.2, 2.3, '33494f', 33, 2)
        else:
            m = f.m
            ring = lambda vv, r_: [f.p(r_ * cos(t), vv, 9.49 + r_ * sin(t)) for t in [i * tau / 12 for i in range(12)]]
            for i in range(12):
                a0, b0 = ring(v - 8.6, 1.45), ring(v + 8.6, 1.45)
                j = (i + 1) % 12
                m.face([a0[i], b0[i], b0[j], a0[j]], 'a67646', 33, 0)
            for s in (-1, 1):
                for i in range(1, 11):
                    m.face([ring(v + s * 8.6, 1.45)[0], ring(v + s * 8.6, 1.45)[i], ring(v + s * 8.6, 1.45)[i + 1]],
                           '8f6239', 33, 1)
            f.box(0, v, 10.94, .8, .8, .35, '5b4a37', 33, 2)


def _signal_box(m, q):
    f = q.offset(284, -150)
    g = Polygon(footprint(f, -3.2, 3.2, -6.5, 6.5))
    base = max(m.range(g)[1], YARD + .05)
    slab(m, g.buffer(.5, join_style=2), base, GRANITE, 38)
    floors = [(base, base + 3.6, 1.0, 2.6)]
    spec = lambda e, L: dict(floors=floors, edges=bays(L, 2.2), frac=.4, wall=BRICK, mat=40, trim=STONE,
                             blank=(lambda i, k: e in (0, 2)), doors=set())
    walls(m, f, -3.2, 3.2, -6.5, 6.5, spec, ybot=base, ytop=base + 3.6)
    # Timber operating floor, glazed on three sides toward the throat.
    up = base + 3.6
    floors2 = [(up, up + 3.1, .9, 2.85)]
    def spec2(e, L):
        if e == 1:
            return dict(floors=floors2, edges=bays(L, 1.4), frac=0, blank=lambda i, k: True, wall='7d5a3d', mat=43)
        return dict(floors=floors2, edges=bays(L, 1.3), frac=.82, wall='7d5a3d', mat=43, trim=CREAM)
    walls(m, f, -3.3, 3.3, -6.6, 6.6, spec2, depth=.2, ybot=up, ytop=up + 3.1)
    pitched(m, f, 0, 0, 6.8, 13.4, up + 3.1, 1.9, .6, SLATE, '7d5a3d', 0, 43, hip=1.8)
    # External stair on the road side and the door at its head.
    for i in range(12):
        f.box(4.2, -5 + i * .78, base + i * .3, 1.1, .8, .3, CONC, 39, 1)
    f.box(4.2, 4.4, up - .3, 1.1, 1.6, .3, CONC, 39, 1)
    f.box(3.36, 4.4, up, .08, 1.1, 2.2, TAR, 0, 1)
    f.box(4.75, 0, up, .06, 9.4, 1.0, IRON, 33, 2)
    door = f.xy(3.4, 4.4)
    road = ROADS[237]
    foot = f.xy(4.2, -5.4)
    curb = curb_on(road, HALF[237], foot)
    walk(m, foot, curb, 1.8)
    record(m, g, 'signal box', 'SignalBox', '1911', 'NSB type 2 signal box, Bergen Nygårdstangen',
           '2: brick locking room 3.6 m, timber operating floor 3.1 m', '6 x 2.2 m track side',
           'brick, stone sills, lapped boards, slate', 'stair and door to 老站路 side',
           'hipped slate, overhanging eaves', 'lever frame replaced by panel 1987',
           door=door, curb=curb, access=[door, f.xy(4.2, 4.4), foot, curb], height=8.6)


def _yard(m, q):
    rng = random.Random('port150:yard')
    m.prism(p.yard, -2.1, 6.18, '968e80', 48, '756f68')
    for u in SIDINGS:
        tr.tracks(m, tr.frame(m, _siding(q, u), 10, RAIL), 4.4)
    for u in SIDINGS[2:]:
        f = q.offset(u, 527.5)
        f.box(0, 0, RAIL, 3.2, .8, .9, 'b83b2e', 33, 1)
        for s in (-1, 1):
            f.box(s * .9, -.2, RAIL + .9, .5, .3, .5, '2a2a2a', 33, 2)
    # Throat: point levers and ground signals where the ladder fans out.
    for j, u in enumerate(SIDINGS):
        v = -80 - j * 18
        if v > -190:
            q.box(u - 2.8, v, 6.18, .6, 1.2, .5, AMBER, 33, 2)
            q.box(u + 2.9, v + 6, 6.18, .25, .25, 2.8, IRON, 33, 2)
            q.box(u + 2.9, v + 6, 8.98, .5, .2, .5, 'e7e1cf', 33, 2)
    for u in (221.2, 267.6):
        q.stripe(u, 220, 6.2, .3, 560, 'b0aa9a', 1)
    for v, t in ((-30, 0), (160, 1), (340, 2)):
        _rmg(q.offset(0, v), random.Random(f'port150:rmg:{t}'))
    _wagons(q, SIDINGS[2], -60, 480, 'flat', rng)
    _wagons(q, SIDINGS[3], 40, 300, 'van', rng)
    _wagons(q, SIDINGS[4], 120, 420, 'tank', rng)
    _signal_box(m, q)


# ---------------------------------------------------------------- main line

def rowframe(m, row):
    """Frame at a transport row: v along the line, u to its left normal."""
    return Frame(m, row[1], row[2], atan2(-row[4], -row[3]))


def _crossings():
    out = []
    # 横街 is surveyed class 2; eastgate is the 147 road with 10 m carriageway.
    for line, half in ((ROADS[2], HALF[2]), (p.eastgate, 6.6)):
        x = p.rail.intersection(line)
        if x.is_empty:
            continue
        c = x if x.geom_type == 'Point' else x.geoms[0]
        s = p.rail.project(c)
        t = p.rail.interpolate(s + 1)
        rd = line.interpolate(line.project(c) + 1)
        ang = abs(sin(atan2(t.y - c.y, t.x - c.x) - atan2(rd.y - c.y, rd.x - c.x))) or 1
        out.append((s, half / max(ang, .35) + 1.2))
    return out


def skirt(m, rows, lateral, dy, color, mat=48):
    for r0, r1 in zip(rows, rows[1:]):
        e0, e1 = tr.pt(r0, lateral, dy), tr.pt(r1, lateral, dy)
        g0, g1 = m.ground(e0[0], e0[2]), m.ground(e1[0], e1[2])
        if max(e0[1] - g0, e1[1] - g1) > .02:
            m.face([e0, e1, (e1[0], g1 - .3, e1[2]), (e0[0], g0 - .3, e0[2])], color, mat, 1)


def _mainline(m):
    line = substring(p.rail, 0, HANDOFF)
    rows = tr.frame(m, line, 5, lambda x, z, s, L: float(p.track_level(s)))
    cross = _crossings()
    def crossing(s):
        return any(abs(s - c) < w for c, w in cross)
    runs, cur = [], []
    for row in rows:
        if crossing(row[0]):
            if len(cur) > 1:
                runs.append(cur)
            cur = [row]
        else:
            cur.append(row)
    if len(cur) > 1:
        runs.append(cur)
    for run in runs:
        tr.strip(m, run, -3.4, 3.4, '756d5c', 48, dy=-.08)
        for side in (-1, 1):
            for r0, r1 in zip(run, run[1:]):
                e0, e1 = tr.pt(r0, side * 3.4, -.08), tr.pt(r1, side * 3.4, -.08)
                g0, g1 = m.ground(e0[0], e0[2]), m.ground(e1[0], e1[2])
                drop = max(e0[1] - g0, e1[1] - g1)
                if drop > 1.4:
                    # Retaining wall with coping where a bank would be too wide.
                    w0, w1 = tr.pt(r0, side * 3.6), tr.pt(r1, side * 3.6)
                    m.face([w0, w1, (w1[0], g1 - .4, w1[2]), (w0[0], g0 - .4, w0[2])], '9a978e', 39)
                    m.beam(tr.pt(r0, side * 3.6, .12), tr.pt(r1, side * 3.6, .12), .5, .3, 'b4b0a6', 0, 1)
                else:
                    reach = side * (3.4 + 1.6 * max(.35, drop))
                    o0, o1 = tr.pt(r0, reach), tr.pt(r1, reach)
                    m.face([e0, e1, (o1[0], m.ground(o1[0], o1[2]) - .1, o1[2]),
                            (o0[0], m.ground(o0[0], o0[2]) - .1, o0[2])], '7b7265', 48)
        tr.tracks(m, run, 4.4)
        # Cess walkway on the yard side.
        tr.strip(m, run, 2.55, 3.35, '8b8780', 48, 1, dy=.02)
    for s, w in cross:
        seg = [r_ for r_ in rows if abs(r_[0] - s) <= w + 5]
        # Rubber crossing panels flush with the railhead, skirted to the road.
        tr.strip(m, seg, -3.4, 3.4, '4c4b49', 48, dy=.1)
        for side in (-1, 1):
            skirt(m, seg, side * 3.4, .1, '4c4b49')
        for off in (-.82, .82):
            tr.strip(m, seg, off - .135, off + .135, 'c8bca8', 33, 2, dy=.16)
            tr.strip(m, seg, off - .5, off - .32, '2e2f30', 33, 2, dy=.12)
        # Half barriers and warning lights on the approach side of each lane.
        for k in (-1, 1):
            row = min(rows, key=lambda r_: abs(r_[0] - (s + k * (w - .5))))
            base = tr.pt(row, k * 4.8)
            yb = m.ground(base[0], base[2])
            f = rowframe(m, row)
            f = Frame(m, base[0], base[2], f.a)
            f.box(0, 0, yb - .2, .5, .5, 1.3, 'd8d2c2', 33, 1)
            f.box(0, 0, yb + 1.1, .14, .14, 2.6, IRON, 33, 1)
            for dv in (-.35, .35):
                f.box(-k * .1, dv, yb + 3.1, .1, .42, .42, '20262a', 33, 2)
                f.box(-k * .16, dv, yb + 3.2, .05, .26, .26, 'e0443a', 47, 2)
            f.beam((0, 0, yb + 1.0), (0, 0, yb + 6.6), .16, 'f0ece2', 1, .16)
            f.beam((0, 0, yb + 3.6), (0, 0, yb + 4.6), .17, 'c9342b', 2, .17)
            f.box(-k * .4, 1.2, yb - .2, .8, .6, 1.4, '7d8380', 33, 2)
    # Bank-seat abutment for the main thread's viaduct. Its front face is the
    # cross-section at HANDOFF; nothing here extends past it.
    end = rows[-1]
    assert abs(end[0] - HANDOFF) < .01
    f = rowframe(m, end)
    y = float(p.track_level(HANDOFF))
    g = m.ground(end[1], end[2])
    f.box(0, -1.6, g - 1.2, 9.2, 3.2, y - .08 - (g - 1.2), 'a29f95', 39)
    f.box(0, -3.6, y - .9, 9.2, .8, .82, 'b4b0a6', 39, 1)
    for side in (-1, 1):
        f.box(side * 4.85, -5.5, g - 1.2, .5, 11, y + .5 - (g - 1.2), '9a978e', 39)
        f.box(side * 4.85, -5.5, y + .5, .7, 11.2, .25, 'b4b0a6', 0, 1)


# ---------------------------------------------------------------- station

def _trainshed(m, q, v0, v1, sp, rise):
    n = 18
    ribs = 16
    def arch(j):
        t = pi * j / n
        return 232 - 18 * cos(t), sp + rise * sin(t)
    for i in range(ribs + 1):
        v = v0 + (v1 - v0) * i / ribs
        for j in range(n):
            (u0, y0), (u1, y1) = arch(j), arch(j + 1)
            q.beam((u0, v, y0), (u1, v, y1), .42, IRON, 0, .78)
            if j % 3 == 1:
                um, ym = (u0 + u1) / 2, (y0 + y1) / 2
                q.beam((um, v, ym), (um, v, sp - .4) if abs(um - 232) > 15 else (um, v, ym - 1.1), .12, IRON, 2)
        q.drum(214, v, 6.18, .34, sp - 6.18, '3a4646', lod=0, n=10)
        q.box(214, v, sp - 1.3, .9, .9, .5, '4a5656', 33, 2)
        if i < ribs:
            w0, w1 = v, v0 + (v1 - v0) * (i + 1) / ribs
            for j in range(n):
                (u0, y0), (u1, y1) = arch(j), arch(j + 1)
                glazed = 5 <= j < 13
                quad(q, [(u0, w0, y0 + .4), (u1, w0, y1 + .4), (u1, w1, y1 + .4), (u0, w1, y0 + .4)],
                     '9fb3b5' if glazed else ZINC, 32 if glazed else 45, 0)
            for u in (223, 232, 241):
                y = sp + rise * sin(acos_clip((232 - u) / 18))
                q.beam((u, w0, y - .2), (u, w1, y - .2), .18, IRON, 2, .32)
    q.box(214, (v0 + v1) / 2, sp - .9, .55, v1 - v0, .95, IRON, 33)
    # Lantern ridge vent along the crown.
    q.box(232, (v0 + v1) / 2, sp + rise + .4, 3.2, v1 - v0 - 4, 1.1, '8d9a99', 42, 1, top=ZINC)
    # Glazed end screen toward the throat, above the loading gauge.
    for j in range(n):
        (u0, y0), (u1, y1) = arch(j), arch(j + 1)
        quad(q, [(u0, v0, y0), (u1, v0, y1), (232, v0, sp)], '8fa6aa', 32, 0)
        if j % 2 == 0:
            q.beam((232, v0 - .1, sp), (u0, v0 - .1, y0), .14, IRON, 1)
    q.beam((214, v0 - .2, sp), (250, v0 - .2, sp), .6, IRON, 0, 1.1)
    for j in range(n):
        (u0, y0), (u1, y1) = arch(j), arch(j + 1)
        quad(q, [(u0, v1, y0), (u1, v1, y1), (232, v1, sp)], '8fa6aa', 32, 0)


def acos_clip(x):
    from math import acos
    return acos(max(-1., min(1., x)))


def _mansard(m, f, u0, u1, v0, v1, y, h1, inset, h2, roofc, lod=0):
    lo = [(u0, v0), (u1, v0), (u1, v1), (u0, v1)]
    hi = [(u0 + inset, v0 + inset), (u1 - inset, v0 + inset), (u1 - inset, v1 - inset), (u0 + inset, v1 - inset)]
    for i in range(4):
        j = (i + 1) % 4
        quad(f, [(*lo[i], y), (*lo[j], y), (*hi[j], y + h1), (*hi[i], y + h1)], roofc, 0, lod)
    uc, w = (u0 + u1) / 2, u1 - u0 - 2 * inset
    pitched(m, f, uc, (v0 + v1) / 2, w, v1 - v0 - 2 * inset, y + h1, h2, 0, '5a6468', roofc, 0, 0,
            hip=w / 2, lod=lod, gutter=False)
    f.box(uc, (v0 + v1) / 2, y + h1 - .05, w + .3, v1 - v0 - 2 * inset + .3, .25, COPPER, 33, 1)


def _clock(f, uc, vc, y):
    """Four dials on the belfry; hands set to 10:10."""
    for k, (du, dv) in enumerate(((1, 0), (0, 1), (-1, 0), (0, -1))):
        n = 20
        for i in range(n):
            t0, t1 = tau * i / n, tau * (i + 1) / n
            def pt(t, r_):
                lat = r_ * cos(t)
                return (uc + du * 5.08 - dv * lat, vc + dv * 5.08 + du * lat, y + r_ * sin(t))
            quad(f, [pt(t0, 2.0), pt(t1, 2.0), pt(t1, 2.25), pt(t0, 2.25)], '2f3a36', 33, 1)
            f.m.face([f.p(*pt(t0, 2.0)), f.p(*pt(t1, 2.0)), f.p(uc + du * 5.08, vc + dv * 5.08, y)], 'efe8d4', 0, 0)
        for ang, length in ((pi * .5 + pi / 3, 1.25), (pi * .5 - pi / 3 - .1, 1.8)):
            ex = (uc + du * 5.14 - dv * length * cos(ang), vc + dv * 5.14 + du * length * cos(ang), y + length * sin(ang))
            f.beam((uc + du * 5.14, vc + dv * 5.14, y), ex, .12, '1d2121', 2, .05)


def _station(m, q):
    # Two terminating platform tracks continue sidings 0 and 1 to the buffers.
    for u in SIDINGS[:2]:
        tr.tracks(m, tr.frame(m, LineString([q.xy(u, 526), q.xy(u, 738)]), 7, RAIL), 4.4)
        q.box(u, 736.5, RAIL, 3.4, 1.2, 1.1, 'b83b2e', 33, 1)
        for s in (-1, 1):
            q.drum(u + s * .9, 735.8, RAIL + .9, .22, .5, '2a2a2a', lod=2)
    # Side platforms 0.25 m off the car body; the east one runs into the
    # booking range so the doors open straight onto it.
    for u0, u1 in ((219.0, 228.3), (237.5, 250.0)):
        uc, w = (u0 + u1) / 2, u1 - u0
        q.box(uc, 658.75, 6.18, w, 163.5, PLATFORM - 6.18, 'b9ad98', 38, top='9e978b')
        s = 1 if u0 < 230 else -1
        edge = u1 if s > 0 else u0
        q.box(edge - s * .45, 658.75, PLATFORM, .9, 163.5, .04, 'd9d2c2', 38, 1)
        q.stripe(edge - s * 1.1, 658.75, PLATFORM + .045, .12, 163.5, 'e8d36a', 2)
        for v in range(600, 736, 24):
            q.box(edge - s * 3.4, v, PLATFORM, .6, 2.2, .45, TIMBER, 43, 2)
            m.lamp(*q.xy(edge - s * 2.2, v + 12), PLATFORM)
    # Trainshed: 36 m iron arch over both platforms, 16 bays of 9.4 m.
    _trainshed(m, q, 590, 740, 14.5, 10.5)
    for v in (590, 740):
        q.drum(250, v, PLATFORM, .34, 14.5 - PLATFORM, '3a4646', lod=0, n=10)
    # Regional train standing at platform 2.
    for k in range(3):
        f = q.offset(SIDINGS[1], 612 + k * 25)
        f.box(0, 0, RAIL + .6, 2.4, 22, .7, '2a2d2f', 33, 1)
        f.box(0, 0, RAIL + 1.3, 2.95, 24, 2.6, 'b8312f', 0, top='9aa0a0')
        f.box(0, 0, RAIL + 3.9, 2.8, 23.6, .5, 'd7d4cc', 33)
        for s in (-1, 1):
            f.box(s * 1.48, 0, RAIL + 2.15, .04, 20.5, 1.15, DARKGLASS, 32, 1)
            for dv in (-7, 7):
                f.box(s * 1.49, dv, RAIL + 1.35, .05, 1.3, 2.2, '3a3d3f', 33, 2)
        for dv in (-8, 8):
            f.box(0, dv, RAIL + .02, 2.2, 2.6, .6, '1f2122', 33, 2)
        f.box(0, 4, RAIL + 4.4, 1.6, 4, .45, '7c8384', 33, 2)

    f = q
    base = PLATFORM
    u0, u1, v0, v1 = 250.0, 280.0, 596.0, 736.0
    pav = (648.0, 684.0)
    cu1 = 284.0
    whole = Polygon(footprint(f, u0 - .4, cu1 + .4, v0 - .4, v1 + .4))
    lo, _ = m.range(whole)
    m.prism(Polygon(footprint(f, u0 + .3, u1 + .3, v0 + .3, v1 - .3)), lo, base, 'b5a58b', 38, '9e978b')
    m.prism(Polygon(footprint(f, u1 + .3, cu1, pav[0], pav[1])), lo, base, 'b5a58b', 38, '9e978b')
    gf, ff = 6.2, 4.9
    eave = base + gf + ff
    floors = [(base, base + gf, 1.1, 5.0), (base + gf, eave, 1.0, 3.6)]
    # Booking range, two wings (1913): ticket office and waiting rooms. The
    # inner end of each wing is the central block's wall, so it is skipped.
    for w0, w1, inner, door_v in ((v0, pav[0], 2, 618.0), (pav[1], v1, 0, 714.0)):
        def spec(e, L, w0=w0, w1=w1, inner=inner, door_v=door_v):
            if e == inner:
                return None
            edge = bays(L, 4.4)
            if e == 1:
                vs = [w0 + t for t in edge]
                doors = {(0, i) for i in range(len(edge) - 1) if abs((vs[i] + vs[i + 1]) / 2 - door_v) < 2.3}
                return dict(floors=floors, edges=edge, frac=.5, doors=doors, trim=STONE)
            if e == 3:
                return dict(floors=floors, edges=edge, frac=.56, trim=STONE,
                            doors={(0, i) for i in range(len(edge) - 1) if i % 3 == 1})
            edge = bays(L, 4.2)
            return dict(floors=floors, edges=edge, frac=.46, trim=STONE,
                        blank=lambda i, k, n=len(edge): i in (0, n - 2))
        walls(m, f, u0, u1, w0, w1, spec, ybot=base, ytop=eave)
        for y, h, o in ((base, .55, .45), (base + gf - .1, .35, .44), (eave - .1, .55, .7)):
            lo_v = w0 - o if inner == 2 else w0
            hi_v = w1 if inner == 2 else w1 + o
            f.box((u0 + u1) / 2, (lo_v + hi_v) / 2, y, u1 - u0 + 2 * o, hi_v - lo_v, h, STONE, 38, 0 if o > .6 else 1)
        mv0 = w0 - .7 if inner == 2 else w0
        mv1 = w1 if inner == 2 else w1 + .7
        _mansard(m, f, u0 - .7, u1 + .7, mv0, mv1, eave + .45, 4.2, 2.2, 2.4, SLATE)
        for v in range(int(w0) + 8, int(w1) - 4, 9):
            for side, uu in ((1, u1 + .2), (-1, u0 - .2)):
                f.box(uu, v, eave + 1.2, 1.4, 1.9, 2.0, SLATE, 0, 1, top=COPPER)
                f.box(uu + side * .72, v, eave + 1.5, .06, 1.2, 1.3, GLASS, 32, 2)
        f.box(265, (w0 + w1) / 2, eave + 4.4, 1.2, 2.6, 3.4, BRICK, 40, 1, top=STONE)
    # Central block: booking hall, three floors, attic, clock tower above.
    cf = [(base, base + 7.6, 0, 6.2), (base + 7.6, base + 12.6, 1.0, 3.9), (base + 12.6, base + 17.0, 1.0, 3.4)]
    ctop = base + 17.0
    def cspec(e, L):
        edge = bays(L, 7.2 if e in (1, 3) else 4.25)
        if e == 1:
            return dict(floors=cf, edges=edge, frac=.62, trim=STONE, wall=BRICK2,
                        doors={(0, 1), (0, 2), (0, 3)}, door=TIMBER,
                        blank=lambda i, k: k == 0 and i in (0, 4))
        if e == 3:
            return dict(floors=cf, edges=edge, frac=.66, trim=STONE, wall=BRICK2,
                        doors={(0, 1), (0, 2), (0, 3)}, door=TIMBER,
                        blank=lambda i, k: k == 0 and i in (0, 4))
        return dict(floors=cf, edges=edge, frac=.5, trim=STONE, wall=BRICK2,
                    blank=lambda i, k, n=len(edge): k < 2 or i < n - 2)
    walls(m, f, u0, cu1, pav[0], pav[1], cspec, ybot=base, ytop=ctop, wall=BRICK2)
    cc = ((u0 + cu1) / 2, sum(pav) / 2)
    f.box(*cc, base, cu1 - u0 + .9, pav[1] - pav[0] + .9, .6, STONE, 38)
    f.box(*cc, base + 7.5, cu1 - u0 + .8, pav[1] - pav[0] + .8, .35, STONE, 38, 1)
    f.box(*cc, ctop, cu1 - u0 + 1.4, pav[1] - pav[0] + 1.4, .7, STONE, 38)
    f.box(*cc, ctop + .7, cu1 - u0 + .5, pav[1] - pav[0] + .5, 1.6, BRICK2, 40, top='7d8a86')
    for v in (pav[0] + .4, pav[1] - .4):
        for u in (u0 - .1, cu1 + .1):
            f.box(u, v, base, 1.2, 1.2, ctop - base, STONE, 38, 1)
    # Iron and glass marquise on cast columns over the forecourt steps.
    vc = sum(pav) / 2
    f.box(289, vc, base + 4.6, 9, 30, .35, IRON, 33, top='a9bcbf')
    f.box(289, vc, base + 4.95, 8.6, 29.4, .05, '9fb3b5', 32, 1)
    for v in (vc - 14, vc - 4.8, vc + 4.8, vc + 14):
        f.drum(293, v, YARD + .03, .2, base + 4.6 - YARD, IRON, lod=1, n=8)
        f.beam((284.3, v, base + 3.4), (284.3 + 3, v, base + 4.6), .14, IRON, 2)
    for i in range(4):
        f.box(cu1 + .35 + .35 * (4 - i), vc, YARD + .03, .7 * (4 - i), 30, (base - YARD) * (i + 1) / 4, STONE, 38)
    # Clock tower rising from the central block roof.
    tu, tv = 266.0, vc
    ty0 = ctop + .7
    tf = [(ty0 + k * 4.4, ty0 + (k + 1) * 4.4, 1.4, 3.6) for k in range(3)]
    tspec = lambda e, L: dict(floors=tf, edges=[0, L * .38, L * .62, L], frac=.9,
                              blank=lambda i, k: i != 1, wall=BRICK, trim=STONE)
    walls(m, f, tu - 4.6, tu + 4.6, tv - 4.6, tv + 4.6, tspec, ybot=ty0, ytop=ty0 + 13.2)
    by = ty0 + 13.2
    f.box(tu, tv, by, 10.6, 10.6, .6, STONE, 38)
    f.box(tu, tv, by + .6, 10, 10, 5.4, 'cfc2a6', 38)
    _clock(f, tu, tv, by + 3.3)
    f.box(tu, tv, by + 6, 11, 11, .7, STONE, 38)
    top = by + 6.7
    for i in range(8):
        t0, t1 = tau * i / 8 + pi / 8, tau * (i + 1) / 8 + pi / 8
        quad(f, [(tu + 5.2 * cos(t0), tv + 5.2 * sin(t0), top), (tu + 5.2 * cos(t1), tv + 5.2 * sin(t1), top),
                 (tu, tv, top + 9.5)], COPPER, 33, 0)
    f.box(tu, tv, top + 9.4, .3, .3, 2.6, '2b3133', 33, 1)
    # Central door, lower tread edge, then the open forecourt under the marquise.
    access = [q.xy(u, vc) for u in (cu1 + .03, cu1 + 3.15, 293)]
    record(m, whole, 'West Harbour station (西港站) booking range, central hall and clock tower', 'Terminus',
           '1913', 'Bergen stasjon; Trondheim S forecourt',
           'wings: platform floor 6.2 m + 4.9 m + mansard; hall block 7.6 + 5.0 + 4.4 m', 'wings 4.4 m, hall 7.2 m',
           'red brick, granite base, sandstone dressings, slate, copper',
           'three doors under the marquise to forecourt and 海关街; wing doors; platform doors every third bay',
           'slate mansard with dormers; hall attic; copper spire', 'ticket hall glazed screen 1998',
           'trainshed glazing and copper spire are listed parts',
           door=access[0], curb=access[-1], access=access,
           height=top + 12 - base)

    # Head house: parcels and buffet across the buffers, door to the garden.
    hu0, hu1, hv0, hv1 = 206.0, 262.0, 741.0, 758.0
    hg = Polygon(footprint(f, hu0, hu1, hv0, hv1))
    lo, _ = m.range(hg)
    m.prism(Polygon(footprint(f, hu0 + .3, hu1 - .3, hv0 + .3, hv1 - .3)), lo, base, 'b5a58b', 38, '9e978b')
    hf = [(base, base + 5.4, .9, 4.2), (base + 5.4, base + 9.4, 1.0, 3.2)]
    def hspec(e, L):
        if e == 2:
            return dict(floors=hf, edges=bays(L, 5.6), frac=.55, trim=STONE, doors={(0, 4), (0, 5)})
        if e == 0:
            return dict(floors=hf, edges=bays(L, 5.6), frac=.7, trim=STONE, doors={(0, i) for i in range(2, 6)})
        return dict(floors=hf, edges=bays(L, 4.2), frac=.45, trim=STONE)
    walls(m, f, hu0, hu1, hv0, hv1, hspec, ybot=base, ytop=base + 9.4)
    f.box((hu0 + hu1) / 2, (hv0 + hv1) / 2, base + 9.3, hu1 - hu0 + 1.2, hv1 - hv0 + 1.2, .5, STONE, 38)
    _rot_roof(m, f, hu0, hu1, hv0, hv1, base + 9.8, 4.4)
    for u in (214, 254):
        f.box(u, (hv0 + hv1) / 2, base + 11, 1.4, 2.6, 4.6, BRICK, 40, 1, top=STONE)
    for i in range(5):
        f.box(234, hv1 + .35 * (5 - i), YARD + .03, 12, .7 * (5 - i), (base - YARD) * (i + 1) / 5,
              STONE, 38, 1)
    # Meet the garden walk after the last stair, rather than projecting
    # straight across the passenger station towards the taxi rank.
    walk = [q.xy(231.2, hv1 + .03), q.xy(231.2, hv1 + 3.5), q.xy(234 - 8*34/45, 768)]
    m.plane(LineString(walk[1:]).buffer(1.45),YARD+.115,'b4a184',46)
    record(m, hg, 'West Harbour station head house (parcels, buffet)', 'Terminus', '1913',
           'Bergen stasjon concourse wing', '2: 5.4 m concourse, 4.0 m offices', '10 x 5.6 m',
           'red brick, granite, slate', 'concourse doors to the buffers; garden doors and steps to the quay garden',
           'hipped slate', 'buffet opened in old parcels office 2004', 'grouped with booking range',
           door=walk[0], curb=walk[-1],access=walk, height=14.2)

    # Forecourt from the marquise to the 海关街 curb, taxi rank and trees.
    road = ROADS[239]
    court = Polygon(footprint(q, 280.0, 420.0, 590.0, 745.0)).intersection(
        G(a.port['cruise']).union(Polygon(footprint(q, 280.0, 400.0, 600.0, 745.0))))
    court = court.difference(road.buffer(HALF[239] - .1)).difference(whole)
    court = max(parts(court), key=lambda t: t.area)
    slab(m, court, YARD + .05, 'b7a28b')
    for v in range(606, 736, 16):
        if pav[0] - 4 < v < pav[1] + 4:
            continue
        pt = q.xy(302, v)
        if court.buffer(-3).contains(Point(pt)):
            q.box(302, v, YARD + .03, 3.2, 3.2, .5, '8c8377', 38, 1, top='5c6a40')
            m.tree(*pt, 9.5)
    for v in range(600, 740, 20):
        pt = q.xy(291, v)
        if court.buffer(-1).contains(Point(pt)) and not (pav[0] - 2 < v < pav[1] + 2):
            m.lamp(*pt, YARD + .03)
    for k in range(6):
        pt = q.xy(314, 640 + k * 9)
        if court.buffer(-2).contains(Point(pt)):
            q.stripe(314, 640 + k * 9, YARD + .06, 2.6, 6, 'e1d6a8', 2)
    q.box(306, 700, YARD + .03, 2.2, 6, .25, IRON, 33, 2)
    for k in range(8):
        q.box(305.5 + (k % 2) * 1.2, 698 + k * .8, YARD + .28, .06, .06, .8, ZINC, 33, 2)


def _rot_roof(m, f, u0, u1, v0, v1, y, rise):
    """Hipped roof with the ridge along u (the long side of the head house)."""
    hu, hv = (u1 - u0) / 2 + .7, (v1 - v0) / 2 + .7
    uc, vc = (u0 + u1) / 2, (v0 + v1) / 2
    ye = y - .3
    E = [(uc - hu, vc - hv), (uc + hu, vc - hv), (uc + hu, vc + hv), (uc - hu, vc + hv)]
    R0, R1 = (uc - hu + hv, vc), (uc + hu - hv, vc)
    m.face([f.p(*E[0], ye), f.p(*E[1], ye), f.p(*R1, y + rise), f.p(*R0, y + rise)], SLATE)
    m.face([f.p(*E[2], ye), f.p(*E[3], ye), f.p(*R0, y + rise), f.p(*R1, y + rise)], SLATE)
    m.face([f.p(*E[3], ye), f.p(*E[0], ye), f.p(*R0, y + rise)], SLATE)
    m.face([f.p(*E[1], ye), f.p(*E[2], ye), f.p(*R1, y + rise)], SLATE)
    m.beam(f.p(*R0, y + rise), f.p(*R1, y + rise), .3, .24, '2b3133', 33, 1)
    for t in (-1, 1):
        f.box(uc, vc + t * (hv + .08), ye - .2, 2 * hu, .2, .2, IRON, 33, 2)


# ---------------------------------------------------------------- sheds

SHEDS = ('GoodsShed', 'TransitShed', 'MarketHall')


def _shed_frame(m, g):
    x, z, w, d, yaw = basis(g)
    f = Frame(m, x, z, yaw)
    road = ROADS[237]
    c = nearest_points(road, Point(x, z))[0]
    side = 1 if f.uv(c.x, c.y)[0] > 0 else -1
    return f, w, d, side


def _goods_shed(m, f, w, d, side, base, g, q):
    """1898 railway goods shed: brick, slate, timber canopies both sides,
    raised docks at wagon-floor and lorry-bed height."""
    eave = base + 7.6
    dock = 1.15
    floors = [(base, eave, 1.6, 5.4)]
    def spec(e, L):
        if e in (1, 3):
            edge = bays(L, 12)
            return dict(floors=floors, edges=edge, frac=.42, door=TIMBER,
                        doors={(0, i) for i in range(len(edge) - 1)}, trim=STONE)
        return dict(floors=[(base, eave, 2.4, 6.4)], edges=bays(L, 3.2), frac=.4, trim=STONE,
                    blank=lambda i, k: i not in (3, 4))
    walls(m, f, -w / 2, w / 2, -d / 2, d / 2, spec, ybot=base, ytop=eave)
    # Gable oculus band and brick pilasters every bay.
    for s in (-1, 1):
        for i in range(13):
            f.box(s * (w / 2 + .5), -d / 2 + i * d / 12, base, .32, .9, 7.6, BRICK2, 40, 1)
    pitched(m, f, 0, 0, w, d, eave, 5.4, .5, SLATE, BRICK, 0, 40)
    # Ridge ventilator in three lengths.
    for v in (-46, 0, 46):
        f.box(0, v, eave + 5.3, 3.2, 34, 1.4, '6a7672', 42, 1, top=ZINC)
        f.box(0, v, eave + 6.7, 4.1, 35, .3, ZINC, 33, 1)
    for s in (-1, 1):
        # Loading dock, steps at the ends, timber canopy on iron brackets.
        f.box(s * (w / 2 + 2.45), 0, base - dock, 4, d - .5, dock, '9b9586', 38, top='aaa392')
        for t in (-1, 1):
            for i in range(4):
                f.box(s * (w / 2 + 2.45), t * (d / 2 - .25 + .4 * (i + .5)), base - dock, 4, .4,
                      dock * (4 - i) / 4, CONC, 39, 1)
        f.box(s * (w / 2 + 3.17), 0, eave - 1.2, 5.6, d + 1, .22, TIMBER, 44, top='4f5759')
        f.box(s * (w / 2 + 5.9), 0, eave - 1.5, .2, d + 1, .32, IRON, 33, 1)
        for i in range(13):
            v = -d / 2 + i * d / 12
            f.beam((s * (w / 2 + .3), v, eave - 3.4), (s * (w / 2 + 5.3), v, eave - 1.2), .16, IRON, 1, .24)
        for i in range(12):
            v = -d / 2 + (i + .5) * d / 12
            f.box(s * (w / 2 + .42), v, base + 4.4, .12, 5.4, .2, IRON, 33, 2)
            f.box(s * (w / 2 + .44), v - 1.4 + (i % 3) * .9, base, .1, 2.6, 4.3, '5a3f2c', 43, 2)
    # Office lean-to at the south gable with its own chimney.
    f.box(0, -d / 2 - 3.6, base, 11, 7, 4.2, BRICK, 40)
    pitched(m, f, 0, -d / 2 - 3.6, 11, 7, base + 4.2, 1.8, .4, SLATE, BRICK, 0, 40)
    for v in (-d / 2 - 1.6, -d / 2 - 5.6):
        f.box(5.55, v, base + 1, .12, 1.4, 1.6, GLASS, 32, 1)
    f.box(-3, -d / 2 - 3.6, base + 4.2, .9, .9, 4.4, BRICK2, 40, 1, top=STONE)


def _transit_shed(m, f, w, d, side, base, g, q):
    """1936 concrete transit shed: exposed frame at 6 m, buff brick infill,
    clerestory, roller shutters, cantilever canopy and north-light roof."""
    eave = base + 8.4
    floors = [(base, base + 5.2, 1.2, 4.8), (base + 5.2, eave, .5, 2.6)]
    def spec(e, L):
        edge = bays(L, 6)
        if e in (1, 3):
            road = (e == 1) == (side > 0)
            doors = {(0, i) for i in range(len(edge) - 1) if i % 2 == (0 if road else 1)}
            return dict(floors=floors, edges=edge, frac=.86, wall=BUFF, mat=40, doors=doors,
                        door='7f8a8c', glass=DARKGLASS, mullion=True,
                        blank=lambda i, k: k == 0 and (0, i) not in doors)
        return dict(floors=[(base, eave, 1.2, 7.4)], edges=edge, frac=.5, wall=BUFF, mat=40,
                    blank=lambda i, k: i in (0, len(edge) - 2), trim=CONC)
    walls(m, f, -w / 2, w / 2, -d / 2, d / 2, spec, ybot=base, ytop=eave, wall=BUFF)
    # Frame: columns proud of the infill, ring beam, shutter boxes.
    for s in (-1, 1):
        for i in range(25):
            v = -d / 2 + i * d / 24
            f.box(s * (w / 2 + .5), v, base, .45, .6, 8.4, CONC, 39)
        f.box(s * (w / 2 + .5), 0, eave - .6, .5, d + .6, .9, CONC, 39)
        for i in range(24):
            v = -d / 2 + (i + .5) * d / 24
            f.box(s * (w / 2 + .58), v, base + 4.8, .5, 5.0, .4, ZINC, 45, 2)
    for t in (-1, 1):
        for i in range(5):
            f.box(-w / 2 + i * w / 4, t * (d / 2 + .5), base, .6, .45, 8.4, CONC, 39)
    f.box(0, 0, eave, w + 1.4, d + 1.4, .55, CONC, 39, top='7e7c74')
    # North-light roof: 12 teeth along the shed, glazing on the steep face.
    y = eave + .55
    for i in range(12):
        v0 = -d / 2 + i * d / 12
        v1 = v0 + d / 12
        quad(f, [(-w / 2, v0, y), (w / 2, v0, y), (w / 2, v1 - 1.2, y + 3.4), (-w / 2, v1 - 1.2, y + 3.4)],
             '6d7370', 45, 0)
        quad(f, [(-w / 2, v1 - 1.2, y + 3.4), (w / 2, v1 - 1.2, y + 3.4), (w / 2, v1, y), (-w / 2, v1, y)],
             '8fa6aa', 32, 0)
        for s in (-1, 1):
            quad(f, [(s * w / 2, v0, y), (s * w / 2, v1, y), (s * w / 2, v1 - 1.2, y + 3.4)], CONC, 39, 0)
        f.box(0, v1 - .6, y, w, .25, .4, CONC, 39, 2)
    # Cantilever canopy over the road dock.
    f.box(side * (w / 2 + 3.2), 0, base + 5.25, 5.4, d - 6, .4, CONC, 39, top='5f6566')
    f.box(side * (w / 2 + 2.4), 0, base - 1.1, 3.8, d - 1, 1.1, '9b9586', 38, top='aaa392')
    for i in range(10):
        f.box(side * (w / 2 + 4.2), -d / 2 + 8 + i * 14.2, base, .12, 2.4, .9, AMBER, 33, 2)
    # Stair core and office at the north end.
    f.box(-side * 4, d / 2 + 3, base, 8, 6, 11.6, BUFF, 40, top=CONC)
    for k in range(3):
        f.box(-side * 4 + side * 4.02, d / 2 + 3, base + 1.3 + k * 3.6, .06, 3.4, 1.4, GLASS, 32, 1)
    f.box(-side * 4, d / 2 + 6.02, base + 2.2, 1.2, .06, 8, GLASS, 32, 1)


def _market_hall(m, f, w, d, side, base, g, q):
    """1912 corrugated shed, converted 2016: portal frame, barrel roof,
    old doors kept with glass infill, new glazed entrance in two bays."""
    eave = base + 6.8
    floors = [(base, eave, .9, 5.2)]
    def spec(e, L):
        edge = bays(L, 8)
        if e in (1, 3):
            road = (e == 1) == (side > 0)
            mid = len(edge) // 2
            doors = {(0, i) for i in range(len(edge) - 1) if (i % 3 == 1 and not road)}
            return dict(floors=floors, edges=edge, frac=.66, wall='8a4a34', mat=45, doors=doors,
                        door='5a6b69', glass=GLASS, blank=(lambda i, k: road and i in (mid - 1, mid)))
        return dict(floors=[(base, eave, 1.0, 6.0)], edges=bays(L, 4.2), frac=.7, wall='8a4a34', mat=45,
                    glass=GLASS)
    walls(m, f, -w / 2, w / 2, -d / 2, d / 2, spec, ybot=base, ytop=eave, wall='8a4a34', mat=45)
    # Segmental barrel roof on steel portals with a ridge rooflight.
    n = 10
    def arc(j):
        t = j / n
        return -w / 2 - .4 + t * (w + .8), eave + 4.6 * sin(pi * t)
    for j in range(n):
        (u0, y0), (u1, y1) = arc(j), arc(j + 1)
        lit = j in (4, 5)
        quad(f, [(u0, -d / 2 - .5, y0), (u1, -d / 2 - .5, y1), (u1, d / 2 + .5, y1), (u0, d / 2 + .5, y0)],
             '9fb3b5' if lit else '596266', 32 if lit else 45, 0)
        for t in (-1, 1):
            quad(f, [(u0, t * d / 2, y0), (u1, t * d / 2, y1), (u1, t * d / 2, eave), (u0, t * d / 2, eave)],
                 '8a4a34', 45, 0)
    for i in range(19):
        v = -d / 2 + i * d / 18
        for j in range(n):
            (u0, y0), (u1, y1) = arc(j), arc(j + 1)
            f.beam((u0, v, y0 + .25), (u1, v, y1 + .25), .22, IRON, 2, .3)
    # Photovoltaic strip on the sunny slope, retained timber platform.
    for i in range(8):
        v = -d / 2 + 9 + i * 16
        f.box(-side * 7, v, eave + 3.2, 6, 12, .16, '263446', 0, 1)
    f.box(-side * (w / 2 + 2.6), 0, base - 1.0, 4.4, d - 2, 1.0, '7a5a40', 44, top='8a6a4e')
    for i in range(14):
        v = -d / 2 + 6 + i * 10
        f.box(-side * (w / 2 + 3.4), v, base, .8, 2.2, .45, TIMBER, 43, 2)
        f.drum(-side * (w / 2 + 3.9), v + 4, base, .5, .75, WHITE, lod=2)
    # Inserted entrance: glass box with timber fins in two old bays.
    mid = side * (w / 2 + 2.2)
    f.box(mid + side * .2, 0, YARD, 4.8, 15.4, base - YARD, '8f887a', 38, top='9e978b')
    for i in range(4):
        f.box(mid + side * (2.9 + .35 * (3 - i)), 0, YARD, .7 * (4 - i) / 1, 8, (base - YARD) * (i + 1) / 4, STONE, 38, 1)
    f.box(mid, 0, base, 4.4, 15, 5.8, GLASS, 32, top=ZINC)
    for i in range(13):
        f.box(mid + side * 2.25, -7 + i * 14 / 12, base, .14, .12, 5.8, '9a6a44', 44, 1)
    f.box(mid, 0, base + 5.8, 5.2, 16.4, .35, ZINC, 33)
    f.box(mid + side * 2.6, 0, base + 4.2, .3, 8, .9, '2a2f30', 33, 1)


def _sheds(m, q):
    used = []
    road = ROADS[237]
    for j, obj in enumerate(a.port['warehouses']):
        g = G(obj)
        f, w, d, side = _shed_frame(m, g)
        lo, hi = m.range(g)
        base = max(hi, YARD) + 1.15
        family = choose(m, g, [s for s in SHEDS if s not in used] or SHEDS)
        used.append(family)
        m.prism(Polygon(footprint(f, -w / 2 - .4, w / 2 + .4, -d / 2 - .4, d / 2 + .4)), lo, base, '8f887a', 38,
                '7f796c')
        if family == 'GoodsShed':
            _goods_shed(m, f, w, d, side, base, g, q)
            spur = _goods_spur(m, q, f, w, d, side)
            ref, era, lv, by, mats, rf, ch = ('Brattøra goods sheds, Trondheim', '1898', '1 hall 6.45 m to eave',
                '12 x 12 m', 'red brick, slate, tarred timber canopies, iron brackets',
                'slate pitch with three ridge ventilators', 'rail spur relaid 2009')
        elif family == 'TransitShed':
            _transit_shed(m, f, w, d, side, base, g, q)
            ref, era, lv, by, mats, rf, ch = ('Oslo Vippetangen transit sheds', '1936', '1 hall 7.3 m clear',
                '24 x 6 m', 'board-formed concrete frame, buff brick, steel shutters, north-light glass',
                'twelve north-light teeth', 'stair core added 1961')
        else:
            _market_hall(m, f, w, d, side, base, g, q)
            ref, era, lv, by, mats, rf, ch = ('Vippa Oslo; Bergen Fisketorget', '1912', '1 hall, mezzanine stalls',
                '18 x 8 m', 'corrugated steel on portal frame, glass infill, timber fins',
                'segmental barrel with ridge rooflight and PV', 'market conversion 2016')
        # Road dock forecourt to the 老站路 footway and a dropped kerb.
        def dock(offset, v):
            return f.xy(side * (w / 2 + offset), v)

        if family == 'MarketHall':
            # Glass vestibule and the outer edge of its lowest tread.
            access = [dock(4.4, 0), dock(7.55, 0)]
        elif family == 'GoodsShed':
            # Last loading door, along the platform to its existing end stair.
            v = d / 2 - d / (2 * (len(bays(d, 12)) - 1))
            access = [dock(.03, v), dock(2.45, v), dock(2.45, d / 2 + 1.35)]
            # Bridge the apron setback around the rounded dock corner.
            walk(m, access[-1], dock(5, d / 2 + 1.35), 1.6, YARD + .055)
        else:
            # First even-numbered shutter. Add steps clear of the dock rails.
            v = side * (-d / 2 + d / (2 * (len(bays(d, 6)) - 1)))
            for step in range(7):
                u = side * (w / 2 + 4.3 + .34 * (step + .5))
                f.box(u, v, YARD, .34, 2, (base - YARD) * (7 - step) / 7, CONC, 39)
            access = [dock(.03, v), dock(4.3, v), dock(4.3 + 7 * .34, v)]
        access.append(curb_on(road, HALF[237], access[-1]))
        apron = Polygon(footprint(f, side * (w / 2 + .2), side * (w / 2 + 40), -d / 2 - 6, d / 2 + 6)) \
            if side > 0 else Polygon(footprint(f, side * (w / 2 + 40), side * (w / 2 + .2), -d / 2 - 6, d / 2 + 6))
        apron = apron.difference(road.buffer(HALF[237] - .1)).difference(g.buffer(4.2))
        apron = min(parts(apron), key=lambda t: t.distance(g)) if not apron.is_empty else apron
        if not apron.is_empty:
            slab(m, apron, YARD + .04, '8f8c84')
            for i in range(9):
                v = -d / 2 + 8 + i * 16
                f.stripe(side * (w / 2 + 9), v, YARD + .07, .14, 12, CREAM, 2)
            for v in (-d / 2 + 10, d / 2 - 10):
                pt = f.xy(side * (w / 2 + 12), v)
                if apron.contains(Point(pt)):
                    m.lamp(*pt, YARD + .04)
        record(m, g, f'harbour shed {j + 1}', family, era, ref, lv, by, mats,
               f'road dock to 老站路 on the {"east" if side > 0 else "west"} side; rail side faces the yard',
               rf, ch, door=access[0], curb=access[-1], access=access, height=11.5)


def _goods_spur(m, q, f, w, d, side):
    """Trailing spur from siding 6 along the shed's yard-side dock. It leaves
    the siding beyond the shed's far end, clear of the throat and gantries."""
    lane = -side * (w / 2 + 6.3)
    ends = sorted((f.xy(lane, -d / 2 + 4), f.xy(lane, d / 2 - 4)), key=lambda t: q.uv(*t)[1])
    near, far = ends
    uf, vf = q.uv(*far)
    S = SIDINGS[5]
    pts = [q.xy(S, vf + 78), q.xy(S + 1.2, vf + 60), q.xy((S + uf) / 2, vf + 32), q.xy(uf - .6, vf + 10), far, near]
    line = p.curve(pts)
    bed = line.buffer(2.6, cap_style=2)
    lo, _ = m.range(bed)
    m.prism(bed.difference(p.yard), lo, 6.2, '968e80', 48, '756f68')
    tr.tracks(m, tr.frame(m, line, 6, RAIL), 4.4)
    a0, b0 = line.coords[-1], line.coords[-2]
    end = Frame(m, *a0, atan2(-(b0[0] - a0[0]), b0[1] - a0[1]))
    end.box(0, -1, RAIL, 3.2, 1, .9, 'b83b2e', 33, 1)
    return line


# ---------------------------------------------------------------- garden

def _garden(m, q):
    """Quay garden on the former cruise apron. No terminal, no ship."""
    cruise = G(a.port['cruise'])
    station = Polygon(footprint(q, 204, 300, 570, 762))
    field = cruise.difference(station).difference(G(a.port['aprons'][1]).buffer(3))
    field = field.difference(Polygon(footprint(q, 280, 420, 580, 760)))
    field = max(parts(field), key=lambda t: t.area)
    lawn = field.buffer(-2.5)
    m.plane(lawn, YARD + .07, '6f7f4a', 0)
    border = field.difference(lawn)
    m.plane(border, YARD + .06, 'b8ae9c', 46, 1)
    hall = G(a.port['hall'])
    # Two paths: station garden doors to the quay, and along the quay.
    for a0, b0 in ((q.xy(234, 760), q.xy(150, 760)), (q.xy(234, 760), q.xy(200, 805)),
                   (q.xy(150, 640), q.xy(110, 735)), (q.xy(150, 760), q.xy(110, 735))):
        line = LineString([a0, b0]).intersection(field)
        for part in parts(line) if not line.is_empty else []:
            if part.length > 1:
                m.plane(part.buffer(1.8, cap_style=2).intersection(lawn), YARD + .1, 'c8bca6', 46, 1)
    rng = random.Random('port150:garden')
    for u in range(70, 210, 15):
        for v in range(600, 800, 15):
            pt = q.xy(u + rng.uniform(-3, 3), v + rng.uniform(-3, 3))
            if lawn.buffer(-3).contains(Point(pt)) and not hall.buffer(-6).contains(Point(pt)) \
                    and rng.random() < .55:
                m.tree(*pt, rng.uniform(7, 12))
    # The old customs hall footprint is kept open as a sunken lawn with benches.
    for i, (u, v) in enumerate(((120, 680), (160, 700), (200, 720), (240, 740))):
        pt = q.xy(u, v)
        if field.contains(Point(pt)):
            q.box(u, v, YARD + .05, .55, 2, .45, TIMBER, 43, 2)
    pf = docks.berth_frame(m, G(P['berths'][2]))
    L = basis(G(a.port['aprons'][1]))[3]
    for v in range(14, int(L) - 6, 24):
        m.lamp(*pf.xy(9, v), APRON)
        pf.box(12, v + 12, APRON, .6, 2.2, .45, TIMBER, 43, 2)
    # A row of wind-tolerant trees screens the lawn from the quay edge.
    for v in range(10, int(L) - 4, 14):
        pt = pf.xy(40, v)
        if lawn.buffer(-1.5).contains(Point(pt)):
            m.tree(*pt, 8.5)
