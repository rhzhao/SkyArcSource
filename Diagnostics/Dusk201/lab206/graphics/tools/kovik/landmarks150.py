"""Notes146 south mall, Notes147 03 (opera) and 06 (works). R01, R11–R13, R16,
R19–R20, R22–R26. Not applicable: R02–R05, R07, R14–R15, R18, R21.

mall(m, roads=None) replaces only the plaza, shopfronts, parking and trees in
revision147.south. The surveyed 西渡大桥, the bypass deck and its approach stay
with the main thread. The plan polygon p.mall and its 22.05 m platform are
kept. Prototypes: Emporia, Malmö (two-level skylit galleria between anchors)
https://en.wikipedia.org/wiki/Emporia_(shopping_mall) and the Nordic
"storsenter" pattern (hypermarket + department store anchors, surface lot,
deck on the narrow end, docks hidden behind). 127 has no mall; the nearest old
assets are groups venue-Parking deck and venue-Exchange (stone grid anchor).

theatre(m, roads) keeps the 148 programme (three folded roofs on the arena
site, paved square, flower beds, twin fountains) and rebuilds it on the Oslo
Opera House section https://en.wikipedia.org/wiki/Oslo_Opera_House: walkable
marble ramp, glazed foyer around an oak-clad auditorium, aluminium fly tower,
backstage workshops with a scenery dock towards the east road. Old analogues:
anchor-stadium (former site) and venue-Tide hall (civic glass hall).

works(m, roads) keeps note 06: yellow soil, 13- and 18-storey frames and two
tower cranes. The two blocks are shown in different phases of a concrete
frame build (core-first with climbing screens; topped-out with cladding
rising and a scaffold crown). Cranes follow the hammerhead type with A-frame,
pendants, trolley and counterweights (e.g. Liebherr EC-H series). 127 has no
construction site: inferred.

Gaps: no in-engine comparison shots or night review; trees and fountain jets
are engine proxies; vehicles are block models; interior floors behind glass
are only modelled in the opera foyer and the mall court.
"""
from math import ceil
from shapely.ops import nearest_points
from mesh import *
import revision148 as r
from register150 import choose, record

p = r.prev
IRON, STEEL, ZINC = '3b4448', '59646a', '8e999b'
GLASS, PALE = '33494f', 'a7bdc0'
SNOW, STONE, GRANITE = 'eeeae2', 'd4c7af', '8a8580'
ASPHALT, CONCRETE, PAVE = '3d4042', '9a958c', 'cdc4b4'
YELLOW = 'e4a432'
_KINDS = [3, 7, 10, 11, 12, 14, 15, 17, 19, 22, 23]


def _lod(*d):
    s = max(abs(x) for x in d)
    return 1 if s < 5 else 2 if s < 15 else 3 if s < 38 else 0


def _tree(m, rng, x, z, h, y=None):
    # Private RNG: the shared m.rng would reshuffle every later district.
    y = m.ground(x, z) if y is None else y
    m.trees.append((x, y - .07*h, z, h, h*rng.uniform(.23, .4), rng.uniform(.44, .91),
                    rng.choice(_KINDS), rng.random()*tau, rng.uniform(.65, 1.)))


def _roads():
    from register150 import STREETS
    return r.unite(*[Polygon(q) for q in np.load(STREETS)],
                   r.curve([r.oldbridge.coords[-1], r.pin(11), (1802, -2394), (1812, -2350)]).buffer(6))


def _curb(roads, x, z):
    q = nearest_points(Point(x, z), roads)[1]
    return round(q.x, 2), round(q.y, 2)


class _K:
    """Local frame: u along yaw, v to its left in plan (x,z), y up."""
    def __init__(s, m, x, z, a):
        s.m, s.x, s.z, s.a, s.c, s.s = m, x, z, a, cos(a), sin(a)

    def p(s, u, v, y):
        return (s.x + s.c*u - s.s*v, y, s.z + s.c*v + s.s*u)

    def xy(s, u, v):
        return (s.x + s.c*u - s.s*v, s.z + s.c*v + s.s*u)

    def uv(s, x, z):
        a, b = x - s.x, z - s.z
        return a*s.c + b*s.s, b*s.c - a*s.s

    def to(s, u, v, turn=0.):
        return _K(s.m, *s.xy(u, v), s.a + turn)

    def g(s, pts):
        return Polygon([s.xy(*q) for q in pts])

    def rect(s, u0, u1, v0, v1):
        return s.g([(u0, v0), (u1, v0), (u1, v1), (u0, v1)])

    def face(s, pts, col, mat=0, lod=None):
        if lod is None:
            lod = _lod(*[max(q[i] for q in pts) - min(q[i] for q in pts) for i in range(3)])
        s.m.face([s.p(*q) for q in pts], col, mat, lod)

    def box(s, u0, u1, v0, v1, y0, y1, col, mat=0, top=None, tmat=None, under=None, lod=None, shell=False):
        u0, u1 = sorted((u0, u1)); v0, v1 = sorted((v0, v1)); y0, y1 = sorted((y0, y1))
        if u1 - u0 < 1e-3 or v1 - v0 < 1e-3 or y1 - y0 < 1e-3:
            return
        L = _lod(u1 - u0, v1 - v0, y1 - y0) if lod is None else lod
        q = [(u0, v0), (u1, v0), (u1, v1), (u0, v1)]
        for (a, b), (c, d) in pairs(q):
            s.m.face([s.p(a, b, y0), s.p(c, d, y0), s.p(c, d, y1), s.p(a, b, y1)], col, mat, L)
        s.m.face([s.p(a, b, y1) for a, b in q[::-1]], top or col, mat if tmat is None else tmat, L)
        if under:
            s.m.face([s.p(a, b, y0) for a, b in q], under, mat, L)
        if shell:
            s.m.shell(s.rect(u0, u1, v0, v1), y0, y1, col)

    def post(s, u, v, y0, y1, w, col, mat=33, d=None, lod=None):
        d = d or w
        s.box(u - w/2, u + w/2, v - d/2, v + d/2, y0, y1, col, mat, lod=lod)

    def beam(s, a, b, w, col, mat=33, h=None, lod=1):
        s.m.beam(s.p(*a), s.p(*b), w, h or w, col, mat, lod)

    def cyl(s, u, v, y0, rad, h, col, mat=0, n=12, r2=None, lod=None):
        s.m.cyl(*s.xy(u, v), y0, rad, h, col, mat, _lod(2*rad, h) if lod is None else lod, n, r2)

    def tilt(s, u0, u1, v0, v1, ya, yb, t, col, mat=0, under=None, along='u', lod=None):
        """Sloped slab of thickness t, top rising from ya to yb along u (or v)."""
        def top(u, v):
            k = (u - u0)/(u1 - u0) if along == 'u' else (v - v0)/(v1 - v0)
            return ya + (yb - ya)*k
        q = [(u0, v0), (u1, v0), (u1, v1), (u0, v1)]
        L = _lod(u1 - u0, v1 - v0, abs(yb - ya) + t) if lod is None else lod
        s.face([(a, b, top(a, b)) for a, b in q[::-1]], col, mat, L)
        s.face([(a, b, top(a, b) - t) for a, b in q], under or col, mat, L)
        for (a, b), (c, d) in pairs(q):
            s.face([(a, b, top(a, b) - t), (c, d, top(c, d) - t), (c, d, top(c, d)), (a, b, top(a, b))], col, mat, L)


def _sides(k, u0, u1, v0, v1):
    """Face frames N, E, S, W: x runs along the wall, outward is -v."""
    return dict(N=(k.to(u0, v0, 0), u1 - u0), E=(k.to(u1, v0, pi/2), v1 - v0),
                S=(k.to(u1, v1, pi), u1 - u0), W=(k.to(u0, v1, 1.5*pi), v1 - v0))


# Opening proportions per row type: (sill, head) in metres.
_OPEN = dict(shop=(.42, 1.05), win=(.95, .62), band=(1.0, .38), tall=(.15, .5),
             louvre=(.6, .5), clere=(.3, .3), dock=(0, .1))


def _merge(spans):
    out = []
    for a, b in sorted(spans):
        if b - a < 1e-4:
            continue
        if out and a <= out[-1][1] + 1e-4:
            out[-1] = (out[-1][0], max(out[-1][1], b))
        else:
            out.append((a, b))
    return out


def _front(k, W, y0, rows, bay, pier, depth, wall, wmat, glass=GLASS, gmat=37, trim=IRON,
           pick=None, cornice=None, slab=None, sill=STONE, x0=0.):
    """Facade between x0 and W. Glass sits at v=depth; piers, spandrels and
    lintels stand in front of it, so every opening has real reveals. pick(i,j,kind)
    lets a bay become a service shaft or blank wall (R12)."""
    span = W - x0
    n = max(1, round(span/bay)); bw = span/n
    xs = [x0 + i*bw for i in range(n + 1)]
    spans, y = [], y0
    for h, kind in rows:
        spans.append((y, y + h, kind)); y += h
    top = y
    for ya, yb, kind in spans:
        if kind != 'solid':
            col, mt = (('5c6062', 14) if kind == 'louvre' else ('2c3133', 35) if kind == 'dock' else (glass, gmat))
            k.face([(x0, depth, ya), (W, depth, ya), (W, depth, yb), (x0, depth, yb)], col, mt)
    for x in xs:
        k.box(max(x0, x - pier/2), min(W, x + pier/2), 0, depth, y0, top, wall, wmat)
    for i in range(n):
        a, b = xs[i] + pier/2, xs[i + 1] - pier/2
        if b - a < .05:
            continue
        solid, holes = [], []
        for j, (ya, yb, kind) in enumerate(spans):
            kind = pick(i, j, kind) if pick else kind
            if kind == 'solid':
                solid.append((ya, yb)); continue
            lo, hi = _OPEN[kind]
            solid += [(ya, ya + lo), (yb - hi, yb)]
            holes.append((ya + lo, yb - hi, kind))
        for ya, yb in _merge(solid):
            k.box(a, b, 0, depth, ya, yb, wall, wmat)
        for oa, ob, kind in holes:
            if kind in ('louvre', 'dock'):
                if kind == 'louvre':
                    for yy in np.arange(oa + .25, ob, .5):
                        k.box(a, b, depth - .3, depth - .22, yy - .04, yy + .04, '6b7173', 33, lod=1)
                continue
            if kind != 'tall' and oa > y0 + .05:
                k.box(a - .05, b + .05, -.09, depth*.6, oa - .07, oa + .02, sill, 0, lod=1)
            w = b - a
            for jj in range(1, int(w/1.7) + 1):
                xm = a + w*jj/(int(w/1.7) + 1)
                k.box(xm - .04, xm + .04, depth - .1, depth - .02, oa, ob, trim, 33, lod=1)
            if kind in ('shop', 'tall') and ob - oa > 3:
                k.box(a, b, depth - .1, depth - .02, oa + 2.55, oa + 2.65, trim, 33, lod=1)
    if slab:
        for ya, yb, kind in spans[1:]:
            k.box(x0, W, -slab, 0, ya - .18, ya + .12, wall, wmat, lod=_lod(span))
    if cornice:
        k.box(x0 - cornice, W + cornice, -cornice, depth, top, top + .55, sill, 0)
    return top


def _block(k, u0, u1, v0, v1, y0, fronts, roof='9d9a94', rmat=6, parapet=1.1, coping=STONE,
           wall=None, wmat=0, shell=True):
    """Box building; fronts maps N/E/S/W to _front kwargs or None (party wall)."""
    sides = _sides(k, u0, u1, v0, v1)
    top = y0
    for key, spec in fronts.items():
        f, W = sides[key]
        if spec:
            top = max(top, _front(f, W, y0, **spec))
    for key, (f, W) in sides.items():
        if not fronts.get(key):
            f.box(0, W, 0, .4, y0, top, wall or '9a948a', wmat)
    k.box(u0 + .3, u1 - .3, v0 + .3, v1 - .3, top - .4, top - .02, roof, 0, tmat=rmat, lod=0)
    if parapet:
        for f, W in sides.values():
            f.box(0, W, -.05, .35, top - .02, top + parapet, coping, 0)
    if shell:
        k.m.shell(k.rect(u0, u1, v0, v1), y0, top, wall or '9a948a')
    return top


def _plant(k, rng, u0, u1, v0, v1, y, n, col='aab0ae'):
    # Packaged air handlers: louvred intake side, twin fans, duct into roof.
    for _ in range(n):
        w, d = rng.uniform(3, 6), rng.uniform(2.2, 3.4)
        u, v = rng.uniform(u0 + w, u1 - w), rng.uniform(v0 + d, v1 - d)
        k.box(u - w/2, u + w/2, v - d/2, v + d/2, y, y + .25, IRON, 33, lod=1)
        k.box(u - w/2, u + w/2, v - d/2, v + d/2, y + .25, y + 2.1, col, 33)
        k.box(u - w/2 - .02, u - w/2 + .3, v - d/2 + .2, v + d/2 - .2, y + .45, y + 1.8, '6f7577', 14, lod=1)
        for s in (-.25, .25):
            k.cyl(u + s*w, v, y + 2.1, min(.9, d*.32), .45, '4a5154', 33, n=10, lod=1)
        k.box(u + w/2, u + w/2 + 1.6, v - .4, v + .4, y, y + .8, ZINC, 33, lod=1)


def _door(k, x, w, h, y0, depth, frame=IRON, leaf='2e3a3f', canopy=None):
    k.box(x - w/2 - .15, x + w/2 + .15, -.05, depth, y0 + h, y0 + h + .25, frame, 33, lod=1)
    for s in (-1, 1):
        k.box(x + s*(w/2 + .08) - .08, x + s*(w/2 + .08) + .08, -.05, depth, y0, y0 + h, frame, 33, lod=1)
    k.face([(x - w/2, depth - .05, y0), (x + w/2, depth - .05, y0), (x + w/2, depth - .05, y0 + h),
            (x - w/2, depth - .05, y0 + h)], leaf, 37, 1)
    if canopy:
        k.box(x - w/2 - .8, x + w/2 + .8, -canopy, 0, y0 + h + .4, y0 + h + .62, frame, 33, lod=2)


def _car(k, rng, u, v, y, turn=0.):
    f = k.to(u, v, turn)
    col = rng.choice(['b8bcbf', '2b2f33', '8c1f22', 'e6e4dd', '3a4f6a', '6e7377', '50624f'])
    f.box(-2.15, 2.15, -.88, .88, y + .25, y + .95, col, 33, lod=1)
    f.box(-1.2, .9, -.8, .8, y + .95, y + 1.45, '2a3438', 32, lod=1)
    for a in (-1.4, 1.4):
        for b in (-.82, .82):
            f.box(a - .32, a + .32, b - .1, b + .1, y, y + .4, '1c1c1c', 35, lod=1)


def _truck(k, rng, u, v, y, turn=0.):
    f = k.to(u, v, turn)
    f.box(-6.6, 6.0, -1.25, 1.25, y + 1.2, y + 4.0, rng.choice(['e9e7e1', 'cfd4d6', '9fb3bf']), 33, lod=2)
    f.box(-6.0, 6.0, -.5, .5, y + .55, y + 1.2, IRON, 33, lod=2)
    f.box(6.4, 8.7, -1.2, 1.2, y + .6, y + 3.4, rng.choice(['b2312c', '2d5c8a', 'f1efe9']), 33, lod=1)
    f.box(8.7, 8.75, -1.05, 1.05, y + 2.0, y + 3.1, '27343a', 32, lod=1)
    for a in (-5.2, -3.9, 7.6):
        for b in (-1.05, 1.05):
            f.box(a - .5, a + .5, b - .2, b + .2, y, y + 1.0, '1c1c1c', 35, lod=1)


def _lamp(m, k, u, v, y):
    m.lamp(*k.xy(u, v), y)


def _bench(k, u, v, y, L=2.2, turn=0.):
    f = k.to(u, v, turn)
    f.box(-L/2, L/2, -.25, .25, y + .42, y + .48, '8a5a33', 43, lod=1)
    for a in (-L/2 + .2, L/2 - .2):
        f.box(a - .05, a + .05, -.22, .22, y, y + .42, IRON, 33, lod=1)


def _planter(m, k, rng, u, v, y, rad=1.6, h=.55, tree=8):
    k.cyl(u, v, y, rad, h, 'a79d8f', 41, n=12, lod=1)
    k.cyl(u, v, y + h, rad*.9, .05, '4f6a3a', 30, n=12, lod=1)
    if tree:
        _tree(m, rng, *k.xy(u, v), tree, y + h)


# --------------------------------------------------------------------- mall
def mall(m, roads=None):
    """Regional mall on the 147 plan polygon: west parking deck, hypermarket,
    two-level skylit galleria, three-storey department store, east plaza to
    the road, south surface lot, north service yard."""
    roads = _roads() if roads is None else roads
    rng = random.Random(150_7_1)
    site = p.mall
    k = _K(m, 1400, -1950, .25)
    lo = m.range(site)[0]
    y0 = 22.22
    # Retaining edge of the 147 platform; its top is partitioned, not overlaid.
    m.prism(site, lo - .25, y0, 'b3aca0', 41, cap=False)
    inner = site.buffer(-.6)
    m.prism(site.difference(inner), y0, y0 + .12, 'bdb8ae', 41, 'c4bfb4')
    used = []

    def paint(g, col, mat, dy=0):
        g = g.intersection(inner).difference(r.unite(*used)) if used else g.intersection(inner)
        if not g.is_empty:
            m.plane(g, y0 + dy, col, mat, 0)
            used.append(g)

    H = (-150, -80, -56, 20)
    G = (-80, 62, -48, 18)
    D = (62, 118, -56, 20)
    P = (-203, -157, -26, 26)
    built = r.unite(*[k.rect(*b) for b in (H, G, D, P)])
    yard = k.rect(-150, 170, -110, -56).difference(built)
    lot = k.rect(-150, 230, 27, 140)
    plaza = k.rect(118, 230, -44, 27)
    west = k.rect(-240, -150, -110, 140).difference(k.rect(*P))
    # Sidewalk with a real kerb in front of the shopfronts.
    walk = k.rect(-150, 118, 20, 27).intersection(inner)
    m.prism(walk, y0, y0 + .14, 'c4bcae', 46, PAVE)
    k.box(-150, 118, 26.85, 27.05, y0, y0 + .15, 'bdb8ae', 41, lod=0)
    used.append(walk)
    paint(k.rect(*P), ASPHALT, 48)
    paint(plaza, 'ae9e8b', 38)
    paint(yard, '76736e', 39)
    paint(lot.union(west).union(k.rect(160, 230, -110, -44)), ASPHALT, 48)
    paint(inner, 'b9b3a6', 46)
    # Driveways tie the lot and the service lane to the east road (R24/R25).
    curbs = {}
    for name, (u, v) in dict(cars=(212, 12), trucks=(166, -64), bus=(186, -22)).items():
        x, z = k.xy(u, v)
        cx, cz = _curb(roads, x, z)
        curbs[name] = (cx, cz)
        cu, cv = k.uv(cx, cz)
        if name != 'bus':
            ang = atan2(cv - v, cu - u)
            apron = LineString([k.xy(u - 14*cos(ang), v - 14*sin(ang)), (cx, cz)]).buffer(7, cap_style=2)
            apron = apron.difference(roads)
            if not apron.is_empty:
                m.plane(apron, lambda x, z: max(m.ground(x, z) + .2, y0 + .02 - .015*hypot(x - cx, z - cz)),
                        ASPHALT, 48, 0)
    # Local kerbs of the internal fire lane, distinct from the outbound
    # street gate along the east road. Continue the west bay into the lane.
    k.box(-157, -150, -9, 27, y0+.016, y0+.034, ASPHALT, 48)
    k.box(-157, -156.72, 4, 26.9, y0+.034, y0+.15, GRANITE, 41)
    for v in (-5,-1,3,7,11,15,19,23):
        k.box(-153.6,-153.45,v,v+1.9,y0+.035,y0+.047,'ded3b2',lod=1)
    for a in np.arange(-115,-109,.95):
        k.box(a,a+.46,27.3,33.3,y0+.02,y0+.04,'ece8de',lod=1)
    _mall_deck(m, k, rng, P, y0, curbs)
    _hyper(m, k, rng, H, y0, curbs)
    _galleria(m, k, rng, G, y0, curbs)
    _store(m, k, rng, D, y0, curbs)
    _lot(m, k, rng, y0, inner, curbs)
    _yard(m, k, rng, y0, inner)
    _plaza(m, k, rng, y0, inner, curbs)


def _mall_deck(m, k, rng, P, y0, curbs):
    u0, u1, v0, v1 = P
    g = k.rect(u0, u1, v0, v1)
    family = choose(m, g, ('deck-precast-spandrel', 'deck-mesh-screen', 'deck-timber-slat'))
    levels = [y0, y0 + 3.2, y0 + 6.4, y0 + 9.6]
    cores = [(u0, u0 + 6, v0, v0 + 6.5), (u1 - 6, u1, v1 - 6.5, v1)]
    holes = r.unite(*[k.rect(*c) for c in cores])
    rampA, rampB = (v0 + 18.4, v0 + 25.6), (v0 + 26.4, v0 + 33.6)
    deck = k.rect(u0, u1, v0, v1).difference(holes)
    ramps = k.rect(u0 + 6, u1 - 6, rampA[0], rampB[1])
    for j, y in enumerate(levels[1:], 1):
        slab = deck.difference(ramps)
        m.prism(slab, y - .34, y, 'a7a399', 48, 'aaa69d')
        # Downstand beams on the column lines read from below.
        for v in (v0 + 9, v0 + 43):
            k.box(u0 + .3, u1 - .3, v - .25, v + .25, y - .95, y - .34, 'a29e95', 48, lod=0)
    for j in range(3):
        a, b = rampA if j % 2 == 0 else rampB
        ya, yb = (levels[j], levels[j + 1]) if j % 2 else (levels[j + 1], levels[j])
        k.tilt(u0 + 6, u1 - 6, a, b, ya + .02, yb + .02, .34, '8f8c86', 48, under='a29e95')
    for y in levels[1:]:
        k.box(u0 + 6, u1 - 6, rampA[1] + .05, rampB[0] - .05, y - 1.1, y, '9f9b92', 48, lod=0)
    # Columns 7.6 m x 16 m, the stall-aisle-stall module.
    for u in np.linspace(u0 + .4, u1 - .4, 7):
        for v in (v0 + .4, v0 + 9, v0 + 43, v1 - .4):
            if any(c[0] - .5 <= u <= c[1] + .5 and c[2] - .5 <= v <= c[3] + .5 for c in cores):
                continue
            k.post(u, v, y0, levels[-1] - .34, .5, 'a9a59c', 48)
    # Perimeter guard per family; ground floor stays open for the entry lane.
    sides = _sides(k, u0, u1, v0, v1)
    for y in levels[1:]:
        for key, (f, W) in sides.items():
            if family == 'deck-precast-spandrel':
                f.box(0, W, -.05, .22, y, y + 1.15, 'c8c2b6', 39)
                f.box(0, W, -.12, .22, y - .34, y + .02, 'bab4a8', 39, lod=0)
            elif family == 'deck-mesh-screen':
                f.box(0, W, -.1, 0, y - .34, y + 2.4, '4a5054', 35)
                f.box(0, W, 0, .2, y, y + 1.0, '9c988f', 48, lod=0)
            else:
                f.box(0, W, 0, .2, y - .34, y + .9, 'a39f96', 48, lod=0)
                for x in np.arange(.3, W, .42):
                    f.box(x - .06, x + .06, -.28, -.08, y - .2, y + 2.6, 'a8794d', 44, lod=1)
                f.box(0, W, -.32, -.02, y + 2.6, y + 2.75, IRON, 33, lod=0)
    # Stair and lift cores: concrete stair, glass lift shaft, overrun.
    for c, (a, b, c0, c1) in enumerate(cores):
        k.box(a, b, c0, c1, y0, levels[-1] + 3.3, 'b8b2a6', 39, top='8d8a83', shell=True)
        mid = (a + b)/2
        face = c0 - .05 if c == 0 else c1 + .05
        for y in np.arange(y0 + 1.8, levels[-1] + 3, 1.6):
            k.box(mid - 1, mid + 1, min(face, face + (.3 if c else -.3)), max(face, face + (.3 if c else -.3)),
                  y, y + .9, GLASS, 32, lod=1)
        k.box(a - .1, b + .1, c0 - .1, c1 + .1, levels[-1] + 3.3, levels[-1] + 3.6, STONE, lod=1)
    for y in levels:
        for v in np.arange(v0 + 1.8, v0 + 17, 2.6):
            if y == levels[-1] or y == y0:
                k.box(u0 + 6.5, u0 + 6.62, v, v + .1, y + .01, y + .02, 'e8e2d4', lod=1)
        for j in range(5):
            if rng.random() < .62:
                _car(k, rng, u0 + 9 + j*6.5, v0 + 3.5 if y > y0 or j else v0 + 45, y + .01, pi/2)
                _car(k, rng, u0 + 9 + j*6.5, v1 - 3.6, y + .01, pi/2)
    for u in (u0 + 10, u1 - 12):
        _lamp(m, k, u, (v0 + v1)/2 - 9, levels[-1] + .02)
        _lamp(m, k, u, (v0 + v1)/2 + 9, levels[-1] + .02)
    # Entry barrier and pay booth on the east lane.
    k.box(u1 + 1.2, u1 + 3.2, rampA[0] - 3.2, rampA[0] - 1.2, y0, y0 + 2.6, 'd9d4c8', 39, top=IRON)
    k.box(u1 + .2, u1 + .3, rampA[0], rampB[1], y0 + .95, y0 + 1.05, 'd23a2f', 33, lod=1)
    # The open ground-floor bay beyond the barrier leads to the shop sidewalk.
    access = [k.xy(u1, rampB[1] + 2), k.xy(-153.5, rampB[1] + 2),
              k.xy(-153.5, 23.5), k.xy(-150, 23.5)]
    m.prism(LineString(access).buffer(1, cap_style=2), y0, y0 + .14, PAVE, 46)
    record(m, g, '购物中心停车楼', family, '2009', 'venue-Parking deck; 斜坡分层车库',
           '3 层 + 屋面停车，层高 3.2', '6×7.6 m 柱跨，16 m 车位模块',
           '清水混凝土楼板、' + {'deck-precast-spandrel': '预制混凝土窗下板', 'deck-mesh-screen': '深灰穿孔金属网',
                          'deck-timber-slat': '落叶松竖条'}[family],
           '东侧车道进出，两座楼梯电梯核在西北、东南角',
           '屋面停车，路灯，电梯机房',
           change='', exception='两条交错单向坡道外露于南北之间',
           door=access[0], curb=access[-1], access=access, height=levels[-1] + 3.6 - y0)


def _hyper(m, k, rng, H, y0, curbs):
    u0, u1, v0, v1 = H
    g = k.rect(*H)
    family = choose(m, g, ('hyper-precast-band', 'hyper-ribbed-metal'))
    clad, cmat = ('d0cabd', 39) if family == 'hyper-precast-band' else ('8f9a9f', 45)
    blank = dict(rows=[(10.8, 'solid')], bay=10, pier=.6, depth=.35, wall=clad, wmat=cmat)
    top = _block(k, u0, u1, v0, v1, y0, dict(
        S=dict(rows=[(4.4, 'shop'), (4.6, 'solid'), (1.8, 'clere')], bay=70/12, pier=.7, depth=.45,
               wall=clad, wmat=cmat, pick=lambda i, j, kd: kd if j == 2 or abs(i - 5) <= 1 else 'solid',
               cornice=.25),
        N=blank, W=dict(rows=[(10.8, 'solid')], bay=7, pier=.45, depth=.3, wall=clad, wmat=cmat), E=None),
        roof='8f8d88', coping='c9c4b8')
    # Glazed vestibule and canopy on the main entrance axis.
    k.box(-121, -103, v1, v1 + 6, y0, y0 + 4.8, PALE, 37, top=IRON, tmat=33)
    for x in np.arange(-121, -102.9, 2.25):
        k.box(x - .05, x + .05, v1 + 5.95, v1 + 6.05, y0, y0 + 4.8, IRON, 33, lod=1)
    k.box(-125, -99, v1, v1 + 9, y0 + 5.0, y0 + 5.45, 'e3e0d8', 33, under='cfcac0')
    for x in (-124, -100):
        k.post(x, v1 + 8.5, y0 + .14, y0 + 5.0, .25, IRON)
    for j, col in enumerate(['d23a2f', 'f2efe8', 'd23a2f']):
        k.box(-126 + j*8.6, -119 + j*8.6, v1 - .1, v1 + .25, y0 + 7.1, y0 + 9.3, col, 47 if j != 1 else 33, lod=2)
    # Centre of the glazed bay beside the central mullion.
    access = [k.xy(-112 + 2.25/2, v) for v in (v1 + 6, 27.05)]
    # Four dock doors with shelters, levellers and bumpers on the back.
    f, W = _sides(k, u0, u1, v0, v1)['N']
    for i, x in enumerate([9, 21, 33, 45]):
        f.box(x - 1.9, x + 1.9, -.55, 0, y0 + .9, y0 + 4.6, '22262a', 35, lod=1)
        f.box(x - 1.5, x + 1.5, -.58, -.5, y0 + 1.2, y0 + 4.3, '8b9093', 42, lod=1)
        f.box(x - 1.3, x + 1.3, -2.4, -.55, y0 + .85, y0 + .95, '6b7072', 33, lod=1)
        for s in (-1.2, 1.2):
            f.box(x + s - .15, x + s + .15, -.7, -.55, y0 + .5, y0 + 1.0, '151515', 35, lod=1)
        f.box(x + 2.1, x + 2.4, -.3, 0, y0 + 4.9, y0 + 5.1, 'f1e5b0', 47, lod=1)
        if i in (1, 2):
            _truck(f, rng, x, -9.7, y0 + .02, -pi/2)
    f.box(3, 51, -6, 0, y0 + 5.6, y0 + 6.0, '9da3a6', 33, under='8a9093')
    for x in (3, 15, 27, 39, 51):
        f.box(x - .07, x + .07, -22, -1, y0, y0 + .015, 'e6d36a', lod=1)
    for x in (3.3, 27, 50.7):
        f.post(x, -5.7, y0, y0 + 5.6, .3, IRON)
    _door(f, 60, 1.2, 2.3, y0, .35, canopy=1.2)
    # Roof: membrane, two rows of smoke-vent domes, chillers on the yard side.
    for u in np.arange(u0 + 8, u1 - 6, 8):
        for v in (-30, -6):
            k.box(u - 1, u + 1, v - 1.5, v + 1.5, top - .02, top + .55, PALE, 37, lod=1)
    _plant(k, rng, u0 + 6, u1 - 6, v0 + 4, v0 + 16, top, 4)
    record(m, g, '大卖场（超市）', family, '2009', 'Coop Extra / Obs 类北欧大卖场',
           '单层 10.8 m 净高 + 夹层', '南立面 12 跨 5.8 m，主入口居中 3 跨',
           '预制夹心墙板或竖肋金属板、钢玻璃门厅',
           '南向停车场，玻璃门厅与雨棚；北侧四个卸货口',
           '卷材屋面、排烟采光罩、冷机组', exception='西墙仅防火门，面对停车楼',
           door=access[0], curb=access[-1], access=access, height=top - y0)


def _galleria(m, k, rng, G, y0, curbs):
    u0, u1, v0, v1 = G
    g = k.rect(*G)
    family = choose(m, g, ('galleria-sandstone-arcade', 'galleria-brick-arcade'))
    wall, wmat = ('bda98d', 38) if family == 'galleria-sandstone-arcade' else ('9a5a43', 40)
    portal = (-22, 6)
    pick = lambda i, j, kd: 'solid' if (j == 0 and i in (9, 10, 11)) else kd
    top = _block(k, u0, u1, v0, v1, y0, dict(
        S=dict(rows=[(5.4, 'shop'), (1.0, 'solid'), (4.4, 'band')], bay=142/19, pier=.95, depth=.6,
               wall=wall, wmat=wmat, cornice=.35, slab=.2, pick=pick),
        # Back of house: centre-management offices over the service corridor,
        # louvred plant rooms every fourth bay (R12).
        N=dict(rows=[(5.4, 'solid'), (5.4, 'win')], bay=142/20, pier=.8, depth=.4, wall='a8a397', wmat=38,
               pick=lambda i, j, kd: 'louvre' if (j == 1 and i % 4 == 1) else ('solid' if i in (8, 9) else kd),
               cornice=.2),
        E=None, W=None), roof='96938d', coping=STONE)
    # Main portal: double-height glass hall projecting into the sidewalk.
    a, b = portal
    k.box(a, b, v1, v1 + 6, y0 + .14, y0 + 15.6, PALE, 37, top='5a6468', tmat=33, shell=True)
    for u in np.arange(a, b + .1, 2.8):
        k.box(u - .07, u + .07, v1 + 5.92, v1 + 6.08, y0 + .14, y0 + 15.6, IRON, 33, lod=1)
    for y in np.arange(y0 + 3.2, y0 + 15.5, 3.1):
        k.box(a, b, v1 + 5.92, v1 + 6.1, y - .06, y + .06, IRON, 33, lod=1)
    for u in (a + 7, b - 7):
        k.cyl(u, v1 + 6.4, y0 + .14, 1.9, 2.9, '8ea9ae', 32, n=14, lod=1)
        k.cyl(u, v1 + 6.4, y0 + 3.04, 2.05, .3, IRON, 33, n=14, lod=1)
    k.box(a - 9, b + 9, v1 + 6, v1 + 15, y0 + 6.2, y0 + 6.75, 'e8e4dc', 33, under='f6e6c4')
    for u in (a - 8, a + 4, b - 4, b + 8):
        k.post(u, v1 + 14.5, y0 + .14, y0 + 6.2, .35, IRON)
    k.box(a + 1.5, b - 1.5, v1 + 6.05, v1 + 6.35, y0 + 11.9, y0 + 14.7, '2b3134', 33, lod=2)
    for j in range(9):
        k.box(a + 3 + j*2.5, a + 4.6 + j*2.5, v1 + 6.35, v1 + 6.5, y0 + 12.4, y0 + 14.2, 'f6efe0', 47, lod=1)
    access = [k.xy(a + 7, v) for v in (v1 + 6.4 + 1.9, 27.05)]
    # Restaurant terraces with parasols at the sunny west end of the frontage.
    for u in np.arange(u0 + 6, u0 + 52, 7.4):
        k.box(u - 3, u + 3, v1 + .2, v1 + 6, y0 + .14, y0 + .3, '8a6847', 43, lod=1)
        k.post(u, v1 + 3, y0 + .3, y0 + 2.6, .08, IRON, lod=1)
        k.cyl(u, v1 + 3, y0 + 2.4, 2.1, .5, rng.choice(['efe6d2', '3d5a4c', 'b9483b']), 0, n=8, r2=.05, lod=1)
    # Service side: two stair towers with louvres, dock pair, staff door.
    for u in (u0 + 36, u1 - 30):
        k.box(u - 3.2, u + 3.2, v0 - 4, v0 + .2, y0, top + 2.6, 'b2ada1', 39, top='8d8a83')
        for y in np.arange(y0 + 2, top + 2, 3.6):
            k.box(u - .8, u + .8, v0 - 4.08, v0 - 3.9, y, y + 1.6, '6f7577', 14, lod=1)
    f, W = _sides(k, u0, u1, v0, v1)['N']
    for x in (60, 70):
        f.box(x - 1.9, x + 1.9, -.5, 0, y0 + .9, y0 + 4.6, '22262a', 35, lod=1)
        f.box(x - 1.5, x + 1.5, -.55, -.45, y0 + 1.2, y0 + 4.3, '8b9093', 42, lod=1)
    _truck(f, rng, 70, -9.5, y0 + .02, -pi/2)
    for x in (24, 98, 120):
        _door(f, x, 1.4, 2.4, y0, .3, canopy=1.0)
    # Skylit spine: segmental glass vault with steel ribs over the mall street.
    vm, hw, rise = -15, 7.0, 4.6
    arc = [(vm + hw*cos(pi - pi*t), rise*sin(pi*t)) for t in np.linspace(0, 1, 9)]
    ua, ub = u0 + 4, u1 - 4
    k.box(ua - .5, ub + .5, vm - hw - .6, vm + hw + .6, top - .02, top + .55, STONE, lod=0)
    for (va, ya), (vb, yb) in zip(arc, arc[1:]):
        k.face([(ua, va, top + .55 + ya), (ub, va, top + .55 + ya), (ub, vb, top + .55 + yb),
                (ua, vb, top + .55 + yb)], PALE, 37, 0)
        for u in (ua, ub):
            k.face([(u, va, top + .55), (u, vb, top + .55), (u, vb, top + .55 + yb), (u, va, top + .55 + ya)],
                   PALE, 37, 2)
    for u in np.arange(ua, ub + .1, (ub - ua)/34):
        for (va, ya), (vb, yb) in zip(arc, arc[1:]):
            k.beam((u, va, top + .58 + ya), (u, vb, top + .58 + yb), .16, 'e3e5e2')
    # Central court: glass drum lantern with zinc cone over the two-level void.
    cu, cr = -8, 12.5
    k.cyl(cu, vm, top - .02, cr + .6, 1.0, STONE, 0, n=24)
    k.cyl(cu, vm, top + .98, cr, 6.0, PALE, 37, n=24)
    for (a2, b2) in polar(cu, vm, cr + .02, 24):
        k.post(a2, b2, top + .98, top + 6.98, .14, 'e3e5e2', lod=1)
    k.cyl(cu, vm, top + 6.98, cr + .8, .45, 'e3e5e2', 33, n=24)
    k.cyl(cu, vm, top + 7.43, cr + .5, 3.8, ZINC, 45, n=24, r2=2.2)
    k.cyl(cu, vm, top + 11.23, 2.2, 1.6, PALE, 37, n=12)
    k.cyl(cu, vm, top + 12.83, 2.5, .25, ZINC, 33, n=12, r2=.1)
    # Visible through the portal: court floor slab edge and escalator pair.
    k.box(-20, 4, v1 - 6, v1 - .7, y0 + 5.2, y0 + 5.6, 'e8e4dc', 39, lod=2)
    for s in (-1, 1):
        k.beam((-8 + 2*s, v1 - 2, y0 + .2), (-8 + 2*s, v1 - 10, y0 + 5.4), 1.1, '8d969a', h=.9, lod=2)
    # Roof: PV rows on the south half, plant to the north.
    for u in np.arange(u0 + 6, u1 - 6, 6.5):
        if abs(u - cu) < cr + 3:
            continue
        for v in (v1 - 10, v1 - 4.5):
            k.face([(u, v - 1.9, top + .4), (u + 5.6, v - 1.9, top + .4), (u + 5.6, v + 1.9, top + 1.4),
                    (u, v + 1.9, top + 1.4)], '1f3346', 23, 2)
            k.post(u + .3, v + 1.7, top - .02, top + 1.35, .08, IRON, lod=1)
            k.post(u + 5.3, v + 1.7, top - .02, top + 1.35, .08, IRON, lod=1)
    _plant(k, rng, u0 + 8, u1 - 8, v0 + 2, vm - hw - 2, top, 7)
    record(m, g, '购物中心主廊（两层商街与中庭）', family, '2009', 'Emporia 马尔默；Strømmen Storsenter',
           '2 层，5.4 m 层高', '南立面 19 跨 7.5 m 店铺开间',
           ('砂岩' if 'sandstone' in family else '砖') + '柱、店面钢窗、玻璃拱顶、锌板穹顶',
           '南向停车场玻璃门厅，旋转门×2；北侧两座疏散楼梯与卸货',
           '玻璃筒拱、中央鼓形采光亭、光伏、空调机组',
           exception='主门厅及中庭为特许全玻璃部位', door=access[0], curb=access[-1], access=access, height=top + 12.8 - y0)


def _store(m, k, rng, D, y0, curbs):
    u0, u1, v0, v1 = D
    g = k.rect(*D)
    family = choose(m, g, ('store-stone-grid', 'store-brick-pier', 'store-terracotta-fin'))
    spec = {
        'store-stone-grid': dict(bay=4.2, pier=1.2, depth=.75, wall='d6ccb8', wmat=39, rows=[(5.2, 'shop'), (4.6, 'win'), (4.6, 'win')], cornice=.6, slab=.15),
        'store-brick-pier': dict(bay=3.6, pier=1.0, depth=.55, wall='8c4a36', wmat=40, rows=[(5.2, 'shop'), (4.6, 'tall'), (4.6, 'win')], cornice=.35, slab=.12),
        'store-terracotta-fin': dict(bay=1.5, pier=.34, depth=.95, wall='c27a50', wmat=42, rows=[(5.2, 'shop'), (4.6, 'band'), (4.6, 'band')], cornice=.2, slab=.0),
    }[family]
    back = dict(rows=[(5.2, 'solid'), (4.6, 'solid'), (4.6, 'louvre')], bay=8, pier=.6, depth=.3,
                wall=spec['wall'], wmat=spec['wmat'])
    top = _block(k, u0, u1, v0, v1, y0, dict(S=spec, E=spec, N=back, W=None),
                 roof='9b9893', coping=STONE)
    # Corner entrance to the east plaza: two-storey glass recess and canopy.
    f, W = _sides(k, u0, u1, v0, v1)['E']
    mid = W*.5
    f.box(mid - 8, mid + 8, -.4, .9, y0, y0 + 9.6, PALE, 37)
    for x in np.arange(mid - 8, mid + 8.1, 2):
        f.box(x - .06, x + .06, -.5, -.38, y0, y0 + 9.6, IRON, 33, lod=1)
    f.box(mid - 11, mid + 11, -6, -.4, y0 + 5.0, y0 + 5.5, 'dad6cc', 33, under='f3e7c9')
    for x in (mid - 10, mid + 10):
        f.post(x, -5.6, y0 + .03, y0 + 5.0, .3, IRON)
    f.box(mid - 6, mid + 6, -.55, -.42, y0 + 10.6, y0 + 12.4, 'f2efe8', 47, lod=2)
    # Start between mullions and meet the bus footway on the east plaza.
    access = [f.xy(mid - 1, -.4), k.xy(160, -14)]
    # Back: dock pair, staff entrance, roof penthouse screened by louvres.
    f, W = _sides(k, u0, u1, v0, v1)['N']
    for x in (14, 24):
        f.box(x - 1.9, x + 1.9, -.5, 0, y0 + .9, y0 + 4.6, '22262a', 35, lod=1)
        f.box(x - 1.5, x + 1.5, -.55, -.45, y0 + 1.2, y0 + 4.3, '8b9093', 42, lod=1)
    _door(f, 40, 1.5, 2.4, y0, .3, canopy=1.2)
    k.box(u0 + 14, u1 - 12, v0 + 10, v0 + 30, top - .02, top + 4.2, '7a8285', 14, top='6c7476', tmat=33)
    k.box(u0 + 20, u0 + 26, v0 + 34, v0 + 40, top - .02, top + 3.0, 'b7b0a4', 39)
    _plant(k, rng, u0 + 6, u1 - 6, v0 + 40, v1 - 6, top, 3)
    record(m, g, '百货公司（主力店）', family, '2010', 'Steen & Strøm / NK 类百货',
           '3 层：5.2 + 4.6 + 4.6 m', f"立面开间 {spec['bay']} m",
           {'store-stone-grid': '浅石灰石格构、铜色窗框', 'store-brick-pier': '红褐砖柱、石材楼层线',
            'store-terracotta-fin': '陶板竖鳍、连续带窗'}[family],
           '东广场两层玻璃门厅与雨棚，南侧橱窗；北侧卸货与员工门',
           '百叶围合设备间、电梯机房、空调机组', exception='', door=access[0], curb=access[-1], access=access,
           height=top + 4.2 - y0)


def _lot(m, k, rng, y0, inner, curbs):
    # Fire and drop-off lane, then stall-aisle-stall modules (R24).
    for u in np.arange(-11, -4.9, 1.0):
        k.box(u, u + .5, 27.3, 33.3, y0 + .02, y0 + .04, 'ece8de', lod=1)
    stall = inner.buffer(-3.5)
    sh.prepare(stall)
    rows = [37.2, 49.2, 54.4, 66.4, 71.6, 83.6, 88.8, 100.8, 106.0]
    count = 0
    for j, v in enumerate(rows):
        for i, u in enumerate(np.arange(-146, 150, 2.6)):
            if -16 < u < 0 or (i % 14 == 13):
                if i % 14 == 13 and stall.contains(Point(k.xy(u + 1.3, v))):
                    # Planted island with kerb, a tree and a lamp every other.
                    k.box(u + .1, u + 2.5, v - 2.4, v + 2.4, y0 + .02, y0 + .17, 'bdb8ae', 41, top='5b7541', tmat=30, lod=1)
                    _tree(m, rng, *k.xy(u + 1.3, v), rng.uniform(7, 10), y0 + .17)
                    if j % 2 == 0:
                        _lamp(m, k, u + 1.3, v + 1.6, y0 + .17)
                continue
            if not (stall.contains(Point(k.xy(u, v - 2.5))) and stall.contains(Point(k.xy(u + 2.6, v + 2.5)))):
                continue
            k.box(u - .06, u + .06, v - 2.5, v + 2.5, y0 + .02, y0 + .04, 'e9e5da', lod=1)
            count += 1
            if rng.random() < .58:
                _car(k, rng, u + 1.3, v, y0 + .02, pi/2 + (pi if rng.random() < .5 else 0))
    # Pedestrian spine with planting from the lot to the galleria portal.
    for v in np.arange(36, 108, 6):
        if stall.contains(Point(k.xy(-8, v))):
            k.box(-15, -12.6, v, v + 4.6, y0 + .02, y0 + .5, 'a79d8f', 41, top='4f6a3a', tmat=30, lod=1)
            k.box(-12.4, -3.6, v, v + 6, y0 + .02, y0 + .16, PAVE, 46, lod=1)
            if int(v) % 12 == 0:
                _lamp(m, k, -2.8, v + 3, y0 + .02)
                _tree(m, rng, *k.xy(-13.8, v + 2.3), 9, y0 + .5)
    for u in (-90, -40, 40, 90):
        if stall.contains(Point(k.xy(u, 60))):
            f = k.to(u, 60.8)
            f.box(-3, 3, -.9, .9, y0 + .02, y0 + .06, 'e9e5da', lod=1)
            for s in (-1, 1):
                f.box(-3, 3, s*.9 - .04, s*.9 + .04, y0 + .9, y0 + 1.0, ZINC, 33, lod=1)
                f.post(-3, s*.9, y0, y0 + 1.0, .06, ZINC, lod=1)
    print('mall stalls', count)
    assert count > 300


def _yard(m, k, rng, y0, inner):
    # Sprinkler tank, pump room, substation, compactor and a screened bin store.
    k.cyl(-130, -78, y0, 6.5, 11, 'b9c0bd', 33, n=20)
    k.cyl(-130, -78, y0 + 11, 6.7, 1.2, 'a9b0ad', 33, n=20, r2=1.0)
    for a2 in range(0, 11, 2):
        k.box(-136.7, -136.5, -78.2, -77.8, y0 + a2, y0 + a2 + 1.8, IRON, 33, lod=1)
    k.box(-122, -114, -84, -76, y0, y0 + 3.6, 'b8b2a6', 39, top='8a8780')
    _door(k.to(-118, -76, pi), 0, 1.0, 2.2, y0, .1)
    k.box(-60, -52, -72, -66, y0, y0 + 3.0, '7d8b7f', 33, top='6a756c')
    for x in np.arange(-59.6, -52.2, .5):
        k.box(x, x + .2, -72.08, -71.98, y0 + .4, y0 + 2.6, '5f6c61', 33, lod=1)
    k.box(30, 40, -68, -61, y0, y0 + 2.6, '3f6f5a', 33, top=IRON)
    k.box(30.5, 39.5, -66.8, -61.5, y0 + 2.6, y0 + 3.6, '2f5d4a', 33, lod=1)
    for i, u in enumerate((46, 49.4, 52.8)):
        k.box(u, u + 2.8, -66, -63.8, y0, y0 + 1.3, ('5c7f4e', '3d5f86', '777d80')[i], 33, lod=1)
    f = k.to(44, -69)
    for x in np.arange(0, 12.1, .14*2):
        f.box(x, x + .1, 0, .06, y0, y0 + 2.2, '9a7a52', 44, lod=1)
    # Staging stripes and loading manoeuvres beside the back-of-house doors.
    for u in (53,59,65,71,77,83,89,95):
        if inner.covers(k.rect(u-.1,u+.1,-81,-57)):
            k.box(u-.09,u+.09,-81,-57,y0+.024,y0+.038,'e8c17b',lod=1)
    for u in (56,74,86):
        if inner.covers(k.rect(u-2,u+2,-80,-57)):
            _truck(k,rng,u,-66,y0+.024,-pi/2)
    # Staff bike shelter and a smoking shelter by the staff doors.
    f = k.to(98, -66)
    f.box(-5, 5, -1.5, 1.5, y0 + 2.4, y0 + 2.55, ZINC, 33, under='7d8789', lod=2)
    for x in (-4.8, 4.8):
        f.post(x, 1.3, y0, y0 + 2.4, .1, IRON, lod=1)
    for x in np.arange(-4, 4.1, .8):
        f.beam((x, -1, y0 + .1), (x, -1, y0 + .9), .05, ZINC)
    for u in (-140, -60, 20, 100, 150):
        _lamp(m, k, u, -86 if u < 120 else -70, y0 + .02)


def _plaza(m, k, rng, y0, inner, curbs):
    # Pylon on the plaza axis: concrete blade, lit tenant panels, granite base.
    k.box(146, 152, -12.5, -7.5, y0, y0 + .5, GRANITE, 41)
    k.box(147.6, 150.4, -11.7, -8.3, y0 + .5, y0 + 23, 'c7c1b4', 39, top=IRON)
    for j, col in enumerate(['d23a2f', 'f2efe8', '2d5c8a', 'f2efe8', 'e4a432']):
        y = y0 + 6 + j*3.1
        for s in (-1, 1):
            k.box(147.8, 150.2, -10 + s*1.75 - .05, -10 + s*1.75 + .05, y, y + 2.6, col, 47, lod=1)
    k.box(147.2, 150.8, -12.1, -7.9, y0 + 23, y0 + 23.4, STONE, lod=1)
    # Bus stop by the curb, bike racks, benches, trees in planters.
    cu, cv = k.uv(*curbs['bus'])
    f = k.to(min(cu - 3.5, 176), max(-36, min(cv, 10)), pi/2)
    f.box(-6, 6, -1.6, 1.0, y0 + 2.6, y0 + 2.8, ZINC, 33, under='7c8588', lod=2)
    f.face([(-6, .95, y0 + .1), (6, .95, y0 + .1), (6, .95, y0 + 2.6), (-6, .95, y0 + 2.6)], PALE, 32, 2)
    for x in (-5.8, 5.8):
        f.post(x, .9, y0, y0 + 2.6, .1, IRON, lod=1)
    f.box(-2.5, 2.5, .1, .7, y0 + .45, y0 + .52, '8a5a33', 43, lod=1)
    f.box(6.2, 7.6, .3, .5, y0, y0 + 2.3, 'f2efe8', 47, lod=1)
    for i, (u, v) in enumerate([(128, -36), (128, 16), (162, -32), (162, 12), (140, 22), (176, -2)]):
        _planter(m, k, rng, u, v, y0 + .03, 1.8, .5, 9)
        _bench(k, u + 3, v, y0 + .03, 2.2, pi/2)
        if i % 2 == 0:
            _lamp(m, k, u, v + 4, y0 + .03)
    for j in range(8):
        k.beam((130 + j*.9, 4, y0), (130 + j*.9, 4, y0 + .9), .05, ZINC)
    for u in (124, 128, 132):
        k.post(u, 24.5, y0, y0 + 9, .1, 'd8dadb', lod=1)
        k.box(u + .05, u + 1.6, 24.48, 24.52, y0 + 7.6, y0 + 8.8, rng.choice(['d23a2f', '2d5c8a', 'f2efe8']), lod=1)
    # Footway to the road curb, flush with the plaza paving.
    x, z = k.xy(160, -14)
    path = LineString([(x, z), curbs['bus']]).buffer(2.5, cap_style=2).intersection(inner)
    if not path.is_empty:
        m.prism(path, y0, y0 + .06, 'bdb4a4', 46)


# ------------------------------------------------------------------- opera
OPERA = (1950, -2120, 0.)


def theatre(m, roads):
    """Notes147 03: opera on the former arena. Three folded roofs: a walkable
    marble ramp (P1), the foyer plateau (P2) and the backstage fold (P3)."""
    rng = random.Random(150_3)
    k = _K(m, *OPERA)
    site = r.opera
    plaza = site.difference(roads)
    r.ground_plane(m, plaza, '746f69', .18)
    y0 = 22.25

    def Y2(v):  # plateau rises 1.7 m towards the north edge for drainage
        return 38.0 + .02*(38 - v)
    stone, marble, oak = 'd9d4ca', 'eeeae2', '9b6a3b'
    alu, alu2 = 'd3d6d4', 'a7aeb0'
    fam = choose(m, r.unite(k.rect(-58, 50, -45, 38), k.rect(50, 96, -70, 30)), ('opera-folded-marble',))
    # Foyer floor plate and the oak-clad horseshoe auditorium inside.
    k.box(-54, 50, -45, 31, y0 - .3, y0 + .05, 'cfc8bb', 46, lod=0)
    hall = Polygon(polar(*k.xy(-12, -6), 22, 40, k.a, 19))
    m.extrusion(contour(hall), y0, 36.6, oak, 44)
    m.plane(hall, 36.6, '8e8a83', 6, 0)
    for j in range(5):
        a2 = pi*(.55 + .22*j)
        u, v = -12 + 22.05*cos(a2), -6 + 19.05*sin(a2)
        k.to(u, v, a2 + pi/2).box(-1.1, 1.1, -.08, 0, y0 + .05, y0 + 3.1, '2a2420', 35, lod=1)
    # Two foyer galleries cling to the drum, with glass balustrades.
    for y in (28.4, 33.2):
        ring = hall.buffer(6.5).difference(hall).intersection(k.rect(-52, 16, -40, 29))
        m.prism(ring, y - .4, y, 'f1eee8', 39, 'd8cdbb')
        edge = ring.exterior.intersection(hall.buffer(6.45).exterior.buffer(.1))
        for part in parts(ring):
            q = contour(part.buffer(-.02))
            m.band(q, q, y, y + 1.05, 'b9cfd2', 32, 2)
    k.beam((-30, 22, y0 + .05), (-30, 12, 28.0), 2.2, 'f1eee8', 39, h=.5, lod=2)
    k.beam((-36, 18, 28.4), (-36, 8, 32.8), 2.0, 'f1eee8', 39, h=.5, lod=2)
    # Glazed foyer: storey-high panes held by glass fins, steel transoms.
    walls = [(k.to(50, 31, pi), 58, 'S'), (k.to(-54, 31, 1.5*pi), 76, 'W'), (k.to(-54, -45, 0), 24, 'N')]
    for f, W, side in walls:
        under = {'S': lambda x: Y2(31) - 1.4, 'W': lambda x: Y2(31 - x) - 1.4, 'N': lambda x: Y2(-45) - 1.4}[side]
        f.face([(0, .3, y0), (W, .3, y0), (W, .3, under(W)), (0, .3, under(0))], GLASS, 37, 0)
        for x in np.arange(0, W + .01, 4.5):
            f.box(x - .04, x + .04, -.9, .3, y0, under(x), PALE, 32, lod=2)
        for y in np.arange(y0 + 3.3, Y2(31) - 1.5, 3.3):
            f.box(0, W, .2, .3, y - .05, y + .05, IRON, 33, lod=_lod(W))
    # Raking columns under the 7 m cantilever of the plateau.
    for u in (-2, 10, 22, 34, 46):
        k.beam((u, 33.5, y0), (u + 1.5, 36.6, Y2(37) - 1.4), .32, 'e8e8e4', 33, lod=2)
    # Revolving doors and the main entry mat under the cantilever.
    for u in (6, 14, 22):
        k.cyl(u, 31.6, y0, 1.6, 2.8, 'a6c0c4', 32, n=14, lod=1)
        k.cyl(u, 31.6, y0 + 2.8, 1.75, .25, IRON, 33, n=14, lod=1)
    door = k.xy(14, 31.6 + 1.6)
    # P2 plateau and P1 ramp in white stone, edged by a granite fascia.
    k.tilt(-58, 50, -45, 38, Y2(-45), Y2(38), 1.4, marble, 64, under='e5e1d8', along='v')
    top = lambda v: Y2(38) + (y0 - Y2(38))*(v - 38)/58
    k.face([(-58, 38, Y2(38)), (-8, 38, Y2(38)), (-8, 96, y0 + .02), (-58, 96, y0 + .02)], marble, 64, 0)
    # Granite cheek caps and contrasting transverse breaks at landings.
    for u in (-57.8,-8.2):
        m.beam((k.xy(u,38)[0],top(38)+.19,k.xy(u,38)[1]),
               (k.xy(u,96)[0],top(96)+.19,k.xy(u,96)[1]),.42,.36,'88857d',41,0)
    for v in (43,56,69,82,94):
        k.face([(a,b,top(b)+.046) for a,b in
                ((-57.6,v),(-8.4,v),(-8.4,v+.31),(-57.6,v+.31))],'857f76',41,0)
    for u in (-58, -8):
        k.face([(u, 38, y0), (u, 96, y0), (u, 38, Y2(38))], stone, 39, 0)
    # The wedge's east face is glazed where the cloakroom hall runs beneath.
    f = k.to(-8, 38, pi/2)
    f.face([(2, -.25, y0 + .1), (28, -.25, y0 + .1), (28, -.25, top(66) - 1.6), (2, -.25, top(40) - 1.6)],
           GLASS, 37, 2)
    for x in np.arange(2, 28.1, 2.6):
        f.box(x - .05, x + .05, -.35, -.2, y0 + .1, top(38 + x) - 1.6, IRON, 33, lod=1)
    k.face([(-58, 96, y0), (-8, 96, y0), (-8, 96, y0 + .3), (-58, 96, y0 + .3)], GRANITE, 41, 2)
    for u in np.arange(-56, -9, 4.5):
        k.box(u, u + 2.8, 92, 95.6, y0, y0 + .45, 'c9c1b2', 41, lod=1)
    # Fly tower: aluminium cassettes with vertical relief, grid-deck vents.
    ft = (18, 50, -22, 18)
    k.box(*ft, y0, 62.0, alu, 42, top='8f9597', tmat=33, shell=True)
    for f, W in _sides(k, *ft).values():
        for x in np.arange(.8, W, 1.6):
            f.box(x - .1, x + .1, -.35, 0, 39.8, 61.6, 'e6e8e6', 33, lod=2)
        f.box(-.4, W + .4, -.45, 0, 61.6, 62.3, 'eef0ee', 33, lod=0)
    for u in (24, 34, 44):
        k.box(u - 2, u + 2, -8, -2, 62.0, 63.6, alu2, 14, top=IRON)
    # P3 backstage fold over workshops; the fold drops east to the dock.
    p3 = lambda u: 40.2 - 6.2*(u - 50)/48
    k.tilt(50, 98, -70, 30, p3(50), p3(98), 1.2, 'dedad3', 64, under='c9c4bb')
    bs = (50, 96, -70, 30)
    fs = _sides(k, *bs)
    fr = dict(rows=[(4.8, 'win'), (4.8, 'win')], bay=4.0, pier=1.4, depth=.5, wall=alu2, wmat=45)
    yb = _block(k, 50, 96, -70, 30, y0, dict(
        N=fr, E=dict(rows=[(4.8, 'solid'), (4.8, 'win')], bay=4.0, pier=1.4, depth=.5, wall=alu2, wmat=45),
        S=dict(rows=[(4.8, 'win'), (4.8, 'win')], bay=4.0, pier=1.4, depth=.5, wall=alu2, wmat=45), W=None),
        roof='8a8781', parapet=0, shell=True)
    # Infill between the box and the sloping fold above it.
    # Slatted infill closes the wedge between the box and the fold above.
    for key, at_u in dict(N=lambda x: 50 + x, S=lambda x: 96 - x, E=lambda x: 96).items():
        f, W = fs[key]
        f.face([(0, .02, yb), (W, .02, yb), (W, .02, p3(at_u(W)) - 1.2), (0, .02, p3(at_u(0)) - 1.2)], alu2, 45, 3)
        f.box(0, W, -.12, .02, yb - .1, yb + .15, 'eef0ee', 33, lod=_lod(W))
    f, W = fs['E']
    for i, x in enumerate((26, 34, 42)):
        f.box(x - 2.6, x + 2.6, -.2, .3, y0, y0 + 7.4, '2a2f33', 35, lod=2)
        f.box(x - 2.3, x + 2.3, -.25, -.15, y0, y0 + 7.1, '7d8487', 42, lod=2)
        f.box(x - 3.0, x + 3.0, -4.5, 0, y0 + 7.8, y0 + 8.2, IRON, 33, under='5d6468', lod=2)
    _truck(f, rng, 34, -9.5, y0 - .05, -pi/2)
    dock = f.xy(34, -1)
    _door(f, 60, 1.4, 2.5, y0, .5, canopy=1.4)
    # North block: rehearsal halls and offices behind oak fins, artists' door.
    nb = (-30, 50, -70, -45)
    yn = _block(k, *nb, y0, dict(
        N=dict(rows=[(4.6, 'band'), (4.6, 'band'), (5.0, 'tall')], bay=1.2, pier=.22, depth=.7,
               wall='a77446', wmat=44, slab=.25),
        W=dict(rows=[(4.6, 'tall'), (4.6, 'band'), (5.0, 'tall')], bay=1.2, pier=.22, depth=.7,
               wall='a77446', wmat=44), E=None, S=None), roof='8e8a83', coping='cfd2d0')
    f, W = _sides(k, *nb)['W']
    k.box(-36, -30, -62, -52, y0 + 3.4, y0 + 3.7, IRON, 33, under='f0d6a8', lod=2)
    artists = k.xy(-30.5, -57)
    _plant(k, rng, -26, 46, -68, -48, yn, 4, 'c4c9c8')
    # P2 bevel: snow fence and stone benches on the walkable roof.
    for u in np.arange(-50, 45, 9):
        k.box(u, u + 3.2, -40, -39.2, Y2(-40) + .01, Y2(-40) + .45, 'cfc8bb', 39, lod=1)
    # Small summer performance court at the west ramp, inlaid radial
    # paving and stepped granite seating open towards the foyer.
    for ring in range(5):
        radius=9.4+ring*1.18
        for seg in range(16):
            a=pi*.51+pi*.98*seg/16
            b=a+.18
            poly=Polygon([k.xy(-80+u*cos(t),38+u*sin(t))
                          for u,t in ((radius,a),(radius,b),(radius+1.11,b),(radius+1.11,a))])
            if plaza.buffer(-.4).contains(poly):
                m.prism(poly,y0-.04,y0+.37*(ring+1),'878077',38,'baada0')
                if seg%4:
                    m.prism(poly.buffer(-.19),y0+.37*(ring+1),y0+.37*(ring+1)+.085,'935932',43)
    k.cyl(-80,38,y0,7.65,.32,'745842',43,n=48)
    for u in (-112,-96,-79,-68):
        for v in (-26,-9,8,64,82):
            if plaza.buffer(-4).contains(Point(k.xy(u,v))):
                _planter(m,k,rng,u,v,y0,2.35,.61,8+(u+v)%4)
                _bench(k,u+3.65,v,y0,turn=pi/2)
    # Triangulated zinc monitor above the fly loft and a raised glass
    # ribbon on the opposite roof edge. Keep the public ramp unobstructed.
    for u in (-48,-38,-28,-18,-8,2):
        k.tilt(u,u+8,-32,-13,Y2(-32)+.2,Y2(-13)+3.75,.39,'517480',37,under=IRON,along='v')
        k.box(u,u+8,-13,-12.6,Y2(-13),Y2(-13)+3.75,ZINC,42)
        for x in (u,u+8):
            k.face([(x,-32,Y2(-32)),(x,-13,Y2(-13)),(x,-13,Y2(-13)+3.75)],IRON,33,1)
    for u in range(18,50,4):
        k.tilt(u,u+3.92,-22,18,68.6,62.42,.42,'649395',33,under=IRON,along='v')
        k.box(u,u+3.92,-22.1,-21.6,62,68.6,IRON,42)
    for u in (18,50):
        k.face([(u,-22,62),(u,-22,68.6),(u,18,62.42)],ZINC,33,0)
    # Square: twin fountains, flower beds, tree row along the southern road.
    for u in (64, 104):
        x, z = k.xy(u, 68)
        if not plaza.buffer(-1).covers(Point(x, z).buffer(9.5)):
            continue
        k.cyl(u, 68, y0 - .1, 9.6, .62, 'b9b2a6', 41, n=24)
        k.cyl(u, 68, y0 + .4, 9.0, .05, '2e5a63', 31, n=24)
        k.cyl(u, 68, y0 + .3, 2.0, 1.1, stone, 41, n=12)
        for a2, b2 in polar(u, 68, 6.5, 12):
            jet = lambda t, a2=a2, b2=b2: (a2 + (u - a2)*t, b2 + (68 - b2)*t, y0 + .45 + 3.6*sin(pi*t))
            for j in range(5):
                k.beam(jet(j/5), jet((j + 1)/5), .18, 'cbe9f2', 52, h=.22)
        for a2, b2 in polar(u, 68, 14, 8):
            if plaza.buffer(-1).covers(Point(*k.xy(a2, b2)).buffer(3.4)):
                k.cyl(a2, b2, y0 - .05, 3.0, .55, 'af9280', 41, n=10, lod=1)
                k.cyl(a2, b2, y0 + .5, 2.75, .22, '526e3d', 30, n=10, lod=1)
                for i, (c2, d2) in enumerate(polar(a2, b2, 1.7, 6)):
                    k.cyl(c2, d2, y0 + .72, .7, .36, ['d5524c', 'fac356', 'f0e5bc', 'a06797'][i % 4], 16, n=6, lod=1)
    for u in np.arange(-48, 130, 13):
        x, z = k.xy(u, 92)
        if plaza.buffer(-1.5).covers(Point(x, z).buffer(2.5)) and not (-60 < u < -6):
            _planter(m, k, rng, u, 92, y0 - .05, 1.6, .5, rng.uniform(7, 10))
            if int(u) % 2 == 0:
                _bench(k, u + 3.6, 92, y0 - .05)
    for u in np.arange(-100, 130, 26):
        for v in (-20, 48):
            x, z = k.xy(u, v)
            if plaza.buffer(-1).covers(Point(x, z)) and not k.rect(-60, 100, -72, 40).contains(Point(x, z)):
                _lamp(m, k, u, v, y0 - .05)
    # From the revolving door under the overhang onto the paved square.
    access = [door, k.xy(14, 38), k.xy(14, 48)]
    foot = r.unite(k.rect(-58, 50, -45, 38), k.rect(-58, -8, 38, 96), k.rect(*nb), k.rect(*bs))
    record(m, foot, '国家歌剧院', fam, '2014', 'Oslo Opera House (Snøhetta 2008)',
           '前厅 3 层廊台；舞台塔 39.7 m；后台 2 层、排练楼 3 层',
           '前厅玻璃鳍 4.5 m；后台 4.0 m 开间；排练楼 1.2 m 橡木鳍',
           '白色石材坡屋面、钢玻璃前厅、橡木观众厅、铝板舞台塔、立肋铝板后台',
           '南广场主门 3 樘旋转门；坡道东侧存衣厅；西北艺术家入口；东侧布景卸货 3 樘',
           '三片折面：可步行坡道、平台、后台斜折面；舞台塔排烟',
           change='替代 148 三片折壳的造型，保留其计划', exception='前厅为特许全玻璃面',
           door=door, curb=access[-1], access=access, height=62.3 - y0)
    k.m.beacons.append((*k.p(18.3, -21.7, 62.9), .5))


# ------------------------------------------------------------------- works
WORKS = (2590, -2170, .08)


def works(m, roads):
    """Notes147 06: yellow soil, 13- and 18-storey frames, two tower cranes."""
    rng = random.Random(150_6)
    k = _K(m, *WORKS)
    yard = max(parts(r.site.difference(roads)), key=lambda g: g.area)
    haul = LineString([k.xy(56, 20), k.xy(30, 20), k.xy(10, 6), k.xy(-10, 6)]).buffer(3.6).intersection(yard.buffer(-1.5))
    r.ground_plane(m, yard.difference(haul), 'c99e58', .15)
    r.ground_plane(m, haul, '8f8a80', .15)
    y0 = round(m.ground(*k.xy(0, 0)) + .16, 2)
    fam_a = choose(m, k.rect(-2.5, 34.5, -38, -4), ('frame-core-first', 'frame-topped-out'))
    fam_b = 'frame-topped-out' if fam_a == 'frame-core-first' else 'frame-core-first'
    gate_x, gate_z = k.xy(56, 20)
    # Connect each hoist and the cabin to the compacted haul road.
    def approach(entry, *points):
        access = [entry, *(k.xy(u, v) for u, v in points)]
        apron = LineString(access).buffer(.8, cap_style=2)
        r.ground_plane(m, apron, 'bea787', .18)
        return access

    _frame(m, k.to(16, -21), rng, 18, y0, fam_a,
           lambda entry: approach(entry, (8.6, 6)))
    _frame(m, k.to(-20, 44), rng, 13, y0, fam_b,
           lambda entry: approach(entry, (-27.4, 70), (4, 70), (4, 6)))
    inside = yard.buffer(-3)
    for cu, cv, n, home in [(16, -.5, 18, (16, -21)), (-20, 64.5, 13, (-20, 44))]:
        # Slew the parked jib over its own block with both ends inside the fence.
        def score(t):
            f = k.to(cu, cv, t)
            out = sum(not inside.contains(Point(f.xy(u, 0))) for u in (50, 25, -16))
            return out*1000 + Point(f.xy(28, 0)).distance(Point(k.xy(*home)))
        slew = min(np.radians(np.arange(0, 360, 5)), key=score)
        _crane(m, k.to(cu, cv, slew), rng, y0 + n*3.44 + 14)
    # Hoarding with a vehicle gate and turnstile facing the ring road.
    fence = yard.buffer(-1.2)
    gap = Point(gate_x, gate_z).buffer(5.5)
    for part in parts(fence.exterior.difference(gap)):
        pts = list(part.coords)
        for (x1, z1), (x2, z2) in zip(pts, pts[1:]):
            L = hypot(x2 - x1, z2 - z1)
            if L < .2:
                continue
            for s in np.arange(0, L, 2.44):
                t0, t1 = s/L, min(1, (s + 2.44)/L)
                q0, q1 = (x1 + (x2 - x1)*t0, z1 + (z2 - z1)*t0), (x1 + (x2 - x1)*t1, z1 + (z2 - z1)*t1)
                y = m.ground(*q0) + .1
                col = ('2c5a7a', 'f2efe8')[int(s/2.44) % 6 == 0]
                m.face([(*q0[:1], y, q0[1]), (*q1[:1], y, q1[1]), (*q1[:1], y + 2.4, q1[1]), (*q0[:1], y + 2.4, q0[1])],
                       col, 0, 2)
                m.box(*q0, y - .1, .12, .12, 2.6, IRON, 33, lod=1)
    g = k.to(56, 20, pi/2)
    for s in (-5.5, 5.5):
        g.post(s, 0, y0, y0 + 2.8, .25, YELLOW, 33)
    g.box(-5.2, -.2, -.05, .05, y0 + .1, y0 + 2.3, '8c9295', 33, lod=1)
    g.box(.2, 5.2, 2.8, 2.9, y0 + .1, y0 + 2.3, '8c9295', 33, lod=1)
    # Wheel wash and haul road of compacted gravel from the gate.
    k.box(38, 46, 17, 23, y0 - .1, y0 + .12, '4e5a5f', 33, lod=1)
    # Site cabins: two storeys of units with stair and walkway (R16 joinery).
    c = k.to(30, 40, pi/2)
    for j in range(2):
        for i in range(4):
            y = y0 + j*2.75
            c.box(i*3.05, i*3.05 + 3, 0, 6.05, y, y + 2.7, 'e9e6dc' if j else 'dfe2e3', 33, top='a9aeb0')
            c.box(i*3.05 + .6, i*3.05 + 1.6, -.02, .02, y + 1.0, y + 2.0, GLASS, 32, lod=1)
            if i == 1:
                c.box(i*3.05 + 2, i*3.05 + 2.9, -.02, .02, y, y + 2.1, '4b5c66', 33, lod=1)
    c.box(0, 12.2, -1.2, 0, y0 + 2.7, y0 + 2.8, '8c9295', 33, lod=1)
    c.beam((12.6, -.6, y0), (17.0, -.6, y0 + 2.75), 1.0, '8c9295', h=.15)
    c.box(0, 12.2, -1.18, -1.12, y0 + 2.8, y0 + 3.85, YELLOW, 33, lod=1)
    # Laydown: rebar bundles on bearers, formwork stacks, pallets, skips, silo.
    for i in range(6):
        f = k.to(6 + i*1.8, -72 + rng.uniform(-.5, .5), rng.uniform(-.04, .04))
        f.box(-.6, .6, -6.5, -6.1, y0, y0 + .18, '7a5a3c', 43, lod=1)
        f.box(-.6, .6, 6.1, 6.5, y0, y0 + .18, '7a5a3c', 43, lod=1)
        f.box(-.45, .45, -6, 6, y0 + .18, y0 + .55, '7b4f3b', 33, lod=2)
    for i in range(4):
        f = k.to(26 + i*3.2, -60)
        f.box(-1.2, 1.2, -1.5, 1.5, y0, y0 + rng.uniform(.9, 1.6), 'c9a24a', 43, lod=1)
    for i in range(5):
        k.box(30 + i*1.4, 31.2 + i*1.4, -48, -46.8, y0, y0 + .9, '9b9a95', 41, lod=1)
    for i, col in enumerate(['2c6e8f', 'b2312c', '405868', 'd4c7af']):
        f = k.to(-38 + i*2.7, 14, 0)
        f.box(-1.2, 1.2, -3.0, 3.0, y0, y0 + 2.6, col, 42, top='7d7f80', lod=2)
    for i in range(2):
        f = k.to(-2 + i*4.6, 88)
        f.box(-1.6, 1.6, -.9, .9, y0, y0 + 1.6, YELLOW, 33, lod=1)
    k.cyl(14, 82, y0 + 3.2, 1.6, 9, 'c8ccca', 33, n=12)
    k.cyl(14, 82, y0 + 12.2, 1.6, 1.4, 'c8ccca', 33, n=12, r2=.4)
    k.cyl(14, 82, y0 + .2, .4, 3.0, 'c8ccca', 33, n=8, r2=.2)
    for s in (-1, 1):
        for t in (-1, 1):
            k.beam((14 + s*1.3, 82 + t*1.3, y0), (14 + s*1.1, 82 + t*1.1, y0 + 3.3), .14, YELLOW)
    # Mixer truck at the pump position next to block A.
    t = k.to(-8, -12, pi/2)
    _truck(t, rng, 0, 0, y0 + .03)
    for (a0, s0), (a1, s1) in [((-6.2, 1.2), (-4.2, 2.3)), ((-4.2, 2.3), (1.6, 2.1)), ((1.6, 2.1), (3.6, 1.0))]:
        t.beam((a0, 0, y0 + 2.2 + .55*(a0 + 6.2)/10), (a1, 0, y0 + 2.2 + .55*(a1 + 6.2)/10), max(s0, s1), 'e6e2d6', 33,
               h=max(s0, s1), lod=2)
    for u, v in [(-30, -60), (40, 70), (-56, 30), (50, -90)]:
        x, z = k.xy(u, v)
        if yard.buffer(-2).contains(Point(x, z)):
            k.post(u, v, y0, y0 + 14, .22, '9aa0a3', 33)
            k.box(u - 1, u + 1, v - .3, v + .3, y0 + 14, y0 + 14.8, 'f6f0d8', 47, lod=1)
    access = approach(c.xy(3.05 + 2.45, 0), (34, 45.5), (34, 20))
    record(m, c.rect(0, 12.2, 0, 6.05), '工地办公及宿舍', 'site-cabin-stack', '2026',
           '模块化工地集装箱房', '2 层 × 4 单元，层高 2.75', '3.05 m 单元',
           '钢框彩板、窗、外挂楼梯走道', '朝向场内主道，楼梯在北端', '平屋面',
           exception='临时建筑', door=access[0], curb=access[-1], access=access, height=5.5)


def _frame(m, f, rng, n, y0, fam, approach):
    """Concrete flat-slab block, 37 x 34 m, storey 3.44. Two core shafts lead
    the slabs. 'core-first': cores two storeys ahead, climbing screens on the
    top three slabs, props under the newest. 'topped-out': all slabs cast,
    cladding up to two thirds, scaffold and nets around the crown."""
    h = 3.44
    top = y0 + n*h
    W, D = 37, 34
    cores = [(-9.5, -2.5, -4, 4), (3, 10, -4, 4)]
    lead = 2 if fam == 'frame-core-first' else 1
    for a, b, c, d in cores:
        f.box(a, b, c, d, y0 - 1, top + lead*h, 'b9b3a8', 48, top='8f8a82', shell=True)
        for y in np.arange(y0 + 1.2, top, h):
            f.box(a + 1.5, a + 2.6, c - .02, c, y, y + 2.2, '2a2f31', 35, lod=1)
    cols = [(u, v) for u in np.linspace(-W/2 + .6, W/2 - .6, 6) for v in (-D/2 + .6, -8.5, 8.5, D/2 - .6)]
    for j in range(n + 1):
        y = y0 + j*h
        if j:
            f.box(-W/2, W/2, -D/2, D/2, y - .26, y, 'bdb7ab', 48, under='a9a397', lod=0)
        if j == n:
            break
        for u, v in cols:
            f.post(u, v, y, y + h - .26, .55, 'b3ada1', 48, lod=1)
    clad = int(n*.62) if fam == 'frame-topped-out' else int(n*.3)
    # Facade: precast brick-faced panels with deep windows, bottom-up.
    hung = _sides(f, -W/2 - .35, W/2 + .35, -D/2 - .35, D/2 + .35)
    for key, (g, L) in _sides(f, -W/2, W/2, -D/2, D/2).items():
        if clad:
            _front(hung[key][0], hung[key][1], y0, [(h, 'win')]*clad, 3.1, .9, .3, '9b5a44', 40, sill=STONE)
        for j in range(clad, n):
            y = y0 + (j + 1)*h
            rail = j >= n - (3 if fam == 'frame-core-first' else 0)
            if rail:
                g.box(0, L, -.9, -.8, y - h + .1, y + 1.4, '2d6a86', 0, lod=2)
                g.box(0, L, -.92, -.88, y - 1.5, y - .9, 'f2efe8', 0, lod=2)
            else:
                g.box(0, L, -.06, 0, y + .45, y + .55, 'd23a2f', 0, lod=2)
                g.box(0, L, -.06, 0, y + .95, y + 1.05, 'f2efe8', 0, lod=2)
                for x in np.arange(0, L, 2.4):
                    g.box(x - .03, x + .03, -.08, 0, y, y + 1.1, IRON, 33, lod=1)
    if fam == 'frame-core-first':
        # Props under the newest slab and table forms stacked on it.
        for u in np.arange(-W/2 + 2, W/2 - 1, 2.4):
            for v in np.arange(-D/2 + 2, D/2 - 1, 2.4):
                if not (-10 < u < 11 and -5 < v < 5):
                    f.box(u - .04, u + .04, v - .04, v + .04, top - h, top - .26, 'c8c4bc', 33, lod=1)
        for i in range(4):
            f.box(-15 + i*2.5, -13 + i*2.5, 9, 14, top, top + .6 + .1*i, '8a6a3e', 43, lod=1)
        # Climbing formwork platforms around both cores.
        for a, b, c, d in cores:
            f.box(a - 1.2, b + 1.2, c - 1.2, d + 1.2, top + lead*h - 2, top + lead*h + .4, YELLOW, 33)
            f.box(a - 1.25, b + 1.25, c - 1.25, d + 1.25, top + lead*h + .4, top + lead*h + 1.6, '2d6a86', 0, lod=2)
    else:
        # Scaffold crown: standards, ledgers, mesh, and roof plant frame.
        for key, (g, L) in _sides(f, -W/2, W/2, -D/2, D/2).items():
            y1 = y0 + clad*h
            g.face([(0, -1.6, y1), (L, -1.6, y1), (L, -1.6, top + 1.6), (0, -1.6, top + 1.6)], 'cfd3cf', 35, 0)
            for x in np.arange(0, L + .1, 2.5):
                g.box(x - .03, x + .03, -1.65, -1.55, y1, top + 1.6, '8c9295', 33, lod=1)
            for y in np.arange(y1, top + 1.7, 2.0):
                g.box(0, L, -1.65, -1.55, y - .03, y + .03, '8c9295', 33, lod=1)
        f.box(-12, 12, -8, 8, top, top + .2, IRON, 33)
        for u in (-11, -4, 4, 11):
            f.post(u, -7.6, top, top + 3, .2, IRON)
            f.post(u, 7.6, top, top + 3, .2, IRON)
    # Rack-and-pinion hoist on the south face.
    g, L = _sides(f, -W/2, W/2, -D/2, D/2)['S']
    g.box(L*.7 - .3, L*.7 + .3, -2.2, -1.6, y0, top + 3, 'a7acaf', 33)
    g.box(L*.7 - 1.6, L*.7 + 1.6, -4.4, -2.2, y0 + (n*.4)*h, y0 + (n*.4)*h + 2.4, YELLOW, 33, lod=1)
    for j in range(1, n):
        if j % 3 == 0:
            g.box(L*.7 - 1.8, L*.7 + 1.8, -2.2, 0, y0 + j*h - .1, y0 + j*h, IRON, 33, lod=1)
    peak = top + lead*h + (1.6 if fam=='frame-core-first' else 0)
    if peak >= 78:
        for u in (-6,6.5):
            f.cyl(u,0,peak,.14,.24,'e64633',33,n=8,lod=0)
            m.beacons.append((*f.p(u,0,peak+.24),.75))
        peak += .24
    access = approach(g.xy(L*.7, -4.4))
    record(f.m, f.rect(-W/2, W/2, -D/2, D/2), f'在建住宅楼 {n} 层', fam, '2026（施工中）',
           '现浇平板结构；预制砖饰面墙板', f'{n} 层，层高 3.44', '6×4 柱网，跨 7.1 m',
           '混凝土、预制砖板、临边网与爬模',
           '施工电梯在南面，泵车停东北，出入经大门', '核心筒领先' if fam == 'frame-core-first' else '屋面设备钢架与脚手架',
           change='', exception='在建：立面自下而上安装', door=access[0], curb=access[-1], access=access, height=peak-y0)
    return f


def _crane(m, k, rng, y):
    """Hammerhead tower crane, mast 2 m lattice, jib along +u, counter-jib -u."""
    base = k.p(0, 0, 0)
    g = m.ground(base[0], base[2])
    k.box(-3.5, 3.5, -3.5, 3.5, g - .4, g + .9, 'a49f95', 48)
    for a in (-1, 1):
        for b in (-1, 1):
            k.box(a - .12, a + .12, b - .12, b + .12, g + .9, y, YELLOW, 33)
    for j in np.arange(g + .9, y - 2, 2):
        for s in (-1, 1):
            k.beam((-1, s, j), (1, s, j + 2), .1, YELLOW)
            k.beam((s, -1, j + 2), (s, 1, j), .1, YELLOW)
        k.box(-1.1, 1.1, -1.1, 1.1, j, j + .1, YELLOW, 33, lod=1)
    # Slewing unit, cab, A-frame head with pendants.
    k.cyl(0, 0, y, 1.5, .9, '3b4448', 33, n=12, lod=1)
    k.box(1.2, 3.6, -2.4, -.6, y - .1, y + 2.3, 'f2efe8', 33, lod=1)
    k.box(3.55, 3.6, -2.3, -.7, y + .8, y + 2.1, '27343a', 32, lod=1)
    for s in (-1, 1):
        k.beam((-1, s*.9, y + .9), (0, 0, y + 8), .2, YELLOW)
        k.beam((1, s*.9, y + .9), (0, 0, y + 8), .2, YELLOW)
    # Triangular lattice jib, 50 m; counter-jib 16 m with walkway.
    L, C = 50, 16
    for u0 in np.arange(1, L, 2.5):
        u1 = u0 + 2.5
        for s in (-1, 1):
            k.beam((u0, s*.8, y + .9), (u1, s*.8, y + .9), .14, YELLOW)
            k.beam((u0, s*.8, y + .9), (u1, 0, y + 2.6), .08, YELLOW)
        k.beam((u0, 0, y + 2.6), (u1, 0, y + 2.6), .14, YELLOW)
    k.box(L, L + .6, -.8, .8, y + .8, y + 2.7, YELLOW, 33, lod=1)
    k.box(-C, -1, -1.3, 1.3, y + .8, y + 1.1, YELLOW, 33)
    for s in (-1, 1):
        k.box(-C, -1, s*1.25 - .06, s*1.25 + .06, y + 1.1, y + 2.1, YELLOW, 33, lod=1)
    for i in range(4):
        k.box(-C + .3 + i*1.1, -C + 1.3 + i*1.1, -1.2, 1.2, y + 1.1, y + 3.4, 'a9a59c', 48, lod=1)
    k.box(-C + 6, -C + 10, -1, 1, y + 1.1, y + 2.6, '3b4448', 33, lod=1)
    k.beam((0, 0, y + 8), (L*.62, 0, y + 2.7), .06, IRON)
    k.beam((0, 0, y + 8), (-C + 1, 0, y + 3.4), .06, IRON)
    # Trolley and hook block over a load of formwork.
    tu = rng.uniform(18, 40)
    k.box(tu - .8, tu + .8, -.9, .9, y + .55, y + .9, '3b4448', 33, lod=1)
    hook = y - rng.uniform(12, 30)
    k.beam((tu, -.1, y + .55), (tu, -.1, hook + .8), .03, IRON)
    k.beam((tu, .1, y + .55), (tu, .1, hook + .8), .03, IRON)
    k.box(tu - .35, tu + .35, -.25, .25, hook, hook + .8, YELLOW, 33, lod=1)
    k.m.beacons.append((*k.p(L + .3, 0, y + 2.9), .5))
    k.m.beacons.append((*k.p(0, 0, y + 8.3), .5))
