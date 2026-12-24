"""Golf landscapes, Notes147 18 (island course) and 29 (south bay practice
course). Replaces revision148.golf and revision148.island. Hole count, green and
tee axes (third tee shifted 16 m clear of the previous green), the island avenue, its bridge and the west footbridge keep
their 148 positions. Ring-road housing outside course 29 belongs to south150.
R01/R16/R20/R23/R24/R26 apply. R02-R15 do not (no street rows, no towers).

Functional references, all north of 59 deg. Dimensions are design inferences.
- Golfklubbur Reykjavikur, Grafarholt: 1960s clubhouse with the lounge glazed
  towards the first tee and course, service and parking on the other side.
  Basar (GR) and Hraunkot (Keilir, Hafnarfjordur): covered, heated range bays.
- Oslo Golfklubb, Bogstad: long timber clubhouse, lower annexes stepping down
  for changing rooms and buggy storage, flagpoles at the arrival court.
- Norwegian turf roofs (torvtak) on small park buildings, the DNT/municipal
  gapahuk lean-to shelter with fire ring, Swedish/Finnish car-park engine
  heater posts (motorvarmarstolpar), roof snow guards and draught lobbies.
- Links-style revetted or flashed bunkers and raised push-up greens on thin
  northern soil; fescue rough left long between holes.
No interiors, no night lighting review, no in-engine comparison views here.
"""
from mesh import *
import revision148 as r
from register150 import choose, record
from math import radians, tan
from shapely.ops import substring, nearest_points

p = r.prev
tr, docks = r.tr, r.docks

# Turf and hard landscape. Every surface below is drawn once; the regions are
# disjoint so nothing is stacked over another layer of turf.
ROUGH, FESCUE, SEMI = '517545', '596f3e', '6d9046'
FAIRWAY = ('8db657', '82aa4f')
GREEN, FRINGE, TEE = 'a1c867', '8fb95b', '93bb5c'
SAND, GRAVEL, ASPHALT, CONCRETE = 'ddd2b0', 'b5aa94', '3d4042', 'b4b0a6'
GLASS, MULLION, STEEL, WHITE = '5d7a86', '2f3336', '4b5357', 'ece7dc'
DY = 0.2


# ---------------------------------------------------------------- primitives
def _face(m, pts, out, col, mat=0, lod=0):
    a, b, c = (np.array(q, float) for q in pts[:3])
    if np.dot(np.cross(b - a, c - a), out) < 0:
        pts = pts[::-1]
    m.face(pts, col, mat, lod)


def drape(m, g, col, mat=48, dy=DY, lod=0, contour_height=None):
    """Turf patches on the 16 m terrain diagonal used by relief::surface."""
    if g is None or g.is_empty:
        return
    g = sh.make_valid(g.buffer(0))
    x, z, right, bottom = g.bounds
    step = 4 if contour_height else 16
    for px in range(int(x // step) * step, int(right) + 1, step):
        for pz in range(int(z // step) * step, int(bottom) + 1, step):
            if not g.intersects(sh.box(px, pz, px + step, pz + step)):
                continue
            for half in (Polygon([(px, pz), (px, pz + step), (px + step, pz)]),
                         Polygon([(px + step, pz + step), (px, pz + step), (px + step, pz)])):
                for piece in parts(g.intersection(half)):
                    if piece.geom_type == 'Polygon':
                        piece = sh.set_precision(piece, 0.002).simplify(0.005).buffer(0)
                    if piece.geom_type == 'Polygon' and piece.area > 0.01 and piece.is_valid:
                        m.plane(piece, lambda u, v: m.ground(u, v) + dy
                                + (contour_height(u,v) if contour_height else 0.), col, mat, lod)


def skirt(m, outer, inner, dy_out, dy_in, col, mat=48, lod=0):
    """Sloped turf or sand bank between two rings with matching vertices."""
    n = len(outer)
    for i in range(n):
        j = (i + 1) % n
        hi = [dy_in[i], dy_in[j]] if isinstance(dy_in, list) else [dy_in] * 2
        lo = [dy_out[i], dy_out[j]] if isinstance(dy_out, list) else [dy_out] * 2
        q = [(*outer[i], lo[0]), (*outer[j], lo[1]), (*inner[j], hi[1]), (*inner[i], hi[0])]
        pts = [(x, m.ground(x, z) + h, z) for x, z, h in q]
        _face(m, pts, (0, 1, 0), col, mat, lod)


def blob(x, z, a, b, yaw, phase, grow=0.0, n=28):
    out = []
    for i in range(n):
        t = tau * i / n
        k = 1 + 0.08 * sin(2 * t + phase[0]) + 0.05 * sin(3 * t + phase[1])
        u, v = (a * k + grow) * cos(t), (b * k + grow) * sin(t)
        out.append((x + u * cos(yaw) - v * sin(yaw), z + u * sin(yaw) + v * cos(yaw)))
    return out


def _tree(m, rng, x, z, h):
    # Same record layout as Mesh.tree, drawn from the course seed only.
    m.trees.append((x, m.ground(x, z) - 0.07 * h, z, h, h * rng.uniform(0.23, 0.36),
                    rng.uniform(0.44, 0.86), rng.choice([3, 7, 10, 12, 15, 19, 22]),
                    rng.random() * tau, rng.uniform(0.65, 1.0)))


def lane(m, line, width, col, mat=48, dy=0.22, lod=0, step=4):
    for part in parts(line):
        if part.length < 0.5:
            continue
        rows = tr.frame(m, part, step)
        tr.strip(m, rows, -width / 2, width / 2, col, mat, lod, True, dy)


class Kit:
    """Building frame. u runs along the main ridge, -v faces the arrival side,
    heights are relative to the finished floor."""

    def __init__(self, m, x, z, yaw, y):
        self.m, self.f, self.y, self.yaw = m, docks.Frame(m, x, z, yaw), y, yaw

    def P(self, u, v, h):
        return self.f.p(u, v, self.y + h)

    def D(self, u, v, h):
        c, s = cos(self.yaw), sin(self.yaw)
        return (c * u - s * v, h, c * v + s * u)

    def xy(self, u, v):
        return self.f.xy(u, v)

    def poly(self, pts):
        return Polygon([self.xy(u, v) for u, v in pts])

    def rect(self, u, v, w, d):
        return self.poly([(u - w / 2, v - d / 2), (u + w / 2, v - d / 2), (u + w / 2, v + d / 2), (u - w / 2, v + d / 2)])

    def box(self, u, v, h, w, d, ht, col, mat=0, lod=0, top=None):
        if w > 0.005 and d > 0.005 and ht > 0.005:
            self.f.box(u, v, self.y + h, w, d, ht, col, mat, lod, top)

    def steps(self, u, v, w, dirv, top=0.0, rise=0.17, run=0.32, col=CONCRETE):
        """Solid steps from a floor at top down to the terrain, no floating treads."""
        gnd = self.ground(u, v + dirv * run)
        n = max(1, int(np.ceil((top - gnd) / rise)))
        r_ = (top - gnd) / n
        for j in range(1, n):
            vc = v + dirv * (j - 0.5) * run
            base = self.ground(u, vc) - 0.1
            self.box(u, vc, base, w, run, top - j * r_ - base, col, 46, 0)
        return v + dirv * (n - 1) * run

    def face(self, pts, out, col, mat=0, lod=0):
        _face(self.m, [self.P(*q) for q in pts], self.D(*out), col, mat, lod)

    def beam(self, a, b, w, h, col, mat=33, lod=1):
        self.m.beam(self.P(*a), self.P(*b), w, h, col, mat, lod)

    def ground(self, u, v):
        return self.m.ground(*self.xy(u, v)) - self.y

    # Walls are built as solid piers and spandrels around real openings. Glass
    # sits in the reveal, so oblique views show the wall thickness.
    def wall(self, axis, c, a0, a1, h0, h1, col, mat, openings=(), t=0.3, trim=WHITE, lod=0, out=None):
        s = out or (1 if c > 0 else -1)

        def piece(lo, hi, y0, y1, off=0.0, thick=t, color=col, mt=mat, ld=lod):
            if hi - lo < 0.01 or y1 - y0 < 0.01:
                return
            mid, n = (lo + hi) / 2, c - s * (off + thick / 2)
            if axis == 'v':
                self.box(mid, n, y0, hi - lo, thick, y1 - y0, color, mt, ld)
            else:
                self.box(n, mid, y0, thick, hi - lo, y1 - y0, color, mt, ld)

        cur = a0
        for ac, w, sill, head, kind in sorted(openings):
            lo, hi = ac - w / 2, ac + w / 2
            assert lo >= cur - 1e-6 and hi <= a1 + 1e-6, (ac, w, cur, a1)
            piece(cur, lo, h0, h1)
            piece(lo, hi, h0, sill)
            piece(lo, hi, head, h1)
            if kind == 'glass' or kind == 'door':
                pane = sill if kind == 'glass' else sill + 0.95
                if kind == 'door':
                    piece(lo, hi, sill, pane, t * 0.55, 0.07, '6a5038', 0, lod)
                piece(lo, hi, pane, head, t * 0.62, 0.05, GLASS, 32, lod)
                k = max(1, round(w / 1.25))
                for i in range(1, k):
                    a = lo + i * w / k
                    piece(a - 0.045, a + 0.045, sill, head, t * 0.62 - 0.05, 0.14, MULLION, 33, 1)
                if head - sill > 2.4 and kind == 'glass':
                    y = sill + 0.74 * (head - sill)
                    piece(lo, hi, y - 0.045, y + 0.045, t * 0.62 - 0.05, 0.14, MULLION, 33, 1)
                if kind == 'glass' and sill > h0 + 0.1:
                    piece(lo - 0.06, hi + 0.06, sill - 0.07, sill, -0.06, 0.12, trim, 0, 1)
            elif kind == 'roller':
                piece(lo, hi, sill, head, t * 0.35, 0.08, '8d9497', 45, lod)
                piece(lo - 0.12, hi + 0.12, head, head + 0.42, -0.25, 0.25, '5b6063', 33, 1)
            elif kind == 'louvre':
                piece(lo, hi, sill, head, t * 0.5, 0.06, '3c4246', 42, lod)
            elif kind == 'hatch':
                piece(lo, hi, sill, head, t * 0.6, 0.05, GLASS, 32, lod)
                piece(lo - 0.1, hi + 0.1, sill - 0.05, sill + 0.03, -0.35, 0.45, '8b6a45', 43, 1)
            for edge in (lo - 0.1, hi):
                piece(edge, edge + 0.1, sill, head + 0.1, -0.05, 0.06, trim, 0, 1)
            piece(lo - 0.1, hi + 0.1, head, head + 0.1, -0.05, 0.06, trim, 0, 1)
            cur = hi
        piece(cur, a1, h0, h1)

    def slope(self, u0, u1, va, ya, vb, yb, th, col, mat=45, under='4c4640', skip=(), lod=0):
        """Roof plate whose underside rises from (va, ya) to (vb, yb)."""
        b = [(u0, va, ya), (u1, va, ya), (u1, vb, yb), (u0, vb, yb)]
        t = [(u, v, h + th) for u, v, h in b]
        self.face(t, (0, 0, 1), col, mat, lod)
        self.face(b, (0, 0, -1), under, 43, lod)
        sv = 1 if va > vb else -1
        for name, i, j, out in (('eave', 0, 1, (0, sv, 0)), ('high', 2, 3, (0, -sv, 0)),
                                ('u1', 1, 2, (1, 0, 0)), ('u0', 3, 0, (-1, 0, 0))):
            if name not in skip:
                self.face([b[i], b[j], t[j], t[i]], out, '3a3733', 0, lod)

    def gable(self, u0, u1, D, eave, pitch, oh=0.7, ohg=0.5, th=0.32, col='3f4447', guards=True,
              skip_ends=(), mat=45):
        tp = tan(pitch)
        e, ridge = D / 2 + oh, eave + D / 2 * tp
        a0 = u0 - (0 if 'u0' in skip_ends else ohg)
        a1 = u1 + (0 if 'u1' in skip_ends else ohg)
        skip = ['high'] + [k for k in skip_ends]
        for s in (-1, 1):
            self.slope(a0, a1, s * e, eave - oh * tp, 0, ridge, th, col, mat, skip=skip)
        self.beam((a0, 0, ridge + th), (a1, 0, ridge + th), 0.34, 0.16, '2c2f31', 33, 1)
        for s in (-1, 1):
            # Gutter, downpipes and, on steep slopes, snow guard rails.
            y = eave - oh * tp
            self.beam((a0, s * (e + 0.08), y - 0.05), (a1, s * (e + 0.08), y - 0.05), 0.16, 0.14, '6e7275', 33, 1)
            for a in (u0 + 0.3, u1 - 0.3):
                if (a < u0 + 1 and 'u0' in skip_ends) or (a > u1 - 1 and 'u1' in skip_ends):
                    continue
                self.beam((a, s * (e + 0.08), y - 0.1), (a, s * (D / 2 + 0.12), y - 0.5), 0.1, 0.1, '6e7275', 33, 1)
                self.beam((a, s * (D / 2 + 0.12), y - 0.5), (a, s * (D / 2 + 0.12), self.ground(a, s * D / 2) + 0.05),
                          0.1, 0.1, '6e7275', 33, 1)
            if guards:
                # Two-tube snow guard one metre up from the eave.
                for d in (1.1, 1.3):
                    v = s * (e - d)
                    y2 = eave + (D / 2 - abs(v)) * tp + th + 0.12 + (d - 1.1) * 0.6
                    self.beam((a0 + 0.3, v, y2), (a1 - 0.3, v, y2), 0.05, 0.05, '9aa0a3', 33, 2)
                for a in np.arange(a0 + 0.6, a1 - 0.3, 2.4):
                    v0, v1 = s * (e - 1.0), s * (e - 1.4)
                    y0 = eave + (D / 2 - abs(v0)) * tp + th
                    self.beam((a, v0, y0), (a, v0, y0 + 0.36), 0.04, 0.06, '9aa0a3', 33, 2)
        return ridge

    def gable_wall(self, c, D, eave, pitch, col, mat, t=0.3, glazed=False, out=None):
        s = out or (1 if c > 0 else -1)
        ridge = eave + D / 2 * tan(pitch)
        for off in (0, t):
            u = c - s * off
            pts = [(u, -D / 2, eave), (u, D / 2, eave), (u, 0, ridge)]
            if not glazed:
                self.face(pts, (s if off == 0 else -s, 0, 0), col, mat)
        if glazed:
            u = c - s * t * 0.62
            self.face([(u, -D / 2, eave), (u, D / 2, eave), (u, 0, ridge)], (s, 0, 0), GLASS, 32)
            w_ = u - s * 0.04
            self.face([(w_, -D / 2, eave), (w_, D / 2, eave), (w_, 0, ridge)], (-s, 0, 0), GLASS, 32)
            tp = tan(pitch)
            for v in np.arange(-D / 2 + 1.3, D / 2 - 0.5, 1.3):
                top = eave + (D / 2 - abs(v)) * tp
                self.beam((u + s * 0.05, v, eave), (u + s * 0.05, v, top - 0.05), 0.09, 0.16, MULLION, 33, 1)
            for k in (-1, 1):
                self.beam((c + s * 0.03, k * D / 2, eave), (c + s * 0.03, 0, ridge), 0.22, 0.12, '8a6c4c', 0, 1)
            self.beam((c + s * 0.03, -D / 2, eave), (c + s * 0.03, D / 2, eave), 0.22, 0.18, '8a6c4c', 0, 1)
        return ridge


# ---------------------------------------------------------------- course
def _bank(m, x, z, a, b, yaw, phase, top, width, col, rough_col=FRINGE):
    inner = blob(x, z, a, b, yaw, phase)
    outer = blob(x, z, a, b, yaw, phase, width)
    skirt(m, outer, inner, DY, top, rough_col)
    drape(m, Polygon(inner).buffer(0), col, 48, top)
    return Polygon(outer).buffer(0)


def _sand_ring(x, z, a, b, yaw, phase, grow=0):
    # Bend the centreline of the sand and both revetments together.
    ring = []
    for t in np.arange(40) * tau / 40:
        u = cos(t)
        bend = .58 * cos(phase[0]) + .32 * sin(phase[1])
        v = sin(t) * (1 + .28 * u + .18 * cos(3*t + phase[1]))
        v = (b + grow) * v + b * bend * (2*u*u - 1)
        u *= a + grow
        ring.append((x + u*cos(yaw) - v*sin(yaw), z + u*sin(yaw) + v*cos(yaw)))
    return ring


def _bunker(m, x, z, a, b, yaw, phase, face_dir):
    """Flashed sand face set into a low turf mound that rises on the green side."""
    edge = _sand_ring(x, z, a, b, yaw, phase)
    outer = _sand_ring(x, z, a, b, yaw, phase, 3.2)
    lift = []
    for i in range(len(edge)):
        t = tau * i / len(edge)
        lift.append(DY + 0.22 + .66 * max(0.0, cos(t + yaw - face_dir)) ** 1.5)
    sand = DY + 0.1
    # Roll the grass lip over a broad shoulder, down to the sand floor.
    last, heights = outer, DY
    for radius,weight in ((2.5,.19),(1.7,.70),(1.2,.96),(.9,1.)):
        ring = _sand_ring(x,z,a,b,yaw,phase,radius)
        h = [DY+(t-DY)*weight for t in lift]
        skirt(m,last,ring,heights,h,ROUGH)
        last,heights=ring,h
    for radius,weight in ((.68,.91),(.27,.17),(0,0)):
        ring=_sand_ring(x,z,a,b,yaw,phase,radius)
        h=[sand+(t-sand)*weight for t in lift]
        skirt(m,last,ring,heights,h,SAND)
        last,heights=ring,h
    drape(m, Polygon(edge).buffer(0), SAND, 48, sand)
    return Polygon(outer).buffer(0)


def _flag(m, x, z, y, colour):
    m.cyl(x, z, y - 0.1, 0.06, 0.106, '1d1f1d', 0, 2, 8)
    m.box(x, z, y, 0.025, 0.025, 2.3, WHITE, 0, 0, 1)
    m.face([(x, y + 2.28, z), (x + 0.62, y + 2.08, z + 0.04), (x, y + 1.86, z)], colour, 0, 1)
    m.face([(x, y + 1.86, z + 0.015), (x + 0.62, y + 2.08, z + 0.055), (x, y + 2.28, z + 0.015)], colour, 0, 1)


def _tee_kit(m, rng, x, z, yaw, y, hole):
    """Tee sign with hole plan, ball washer, bench and litter bin beside a tee."""
    f = docks.Frame(m, x, z, yaw)
    f.box(0, 0, y - 0.3, 0.12, 0.12, 1.7, '5a4630', 43, 1)
    f.box(0, 0.08, y + 0.85, 0.62, 0.05, 0.48, '2f4a3a', 0, 1)
    f.box(0, 0.11, y + 0.92, 0.4, 0.02, 0.32, 'e8e2cc', 0, 2)
    f.box(1.4, 0, y - 0.2, 0.09, 0.09, 1.25, STEEL, 33, 2)
    f.box(1.4, 0, y + 1.0, 0.22, 0.16, 0.3, '2c5a3d', 33, 2)
    for k in (-1, 1):
        f.box(3.1 + k * 0.7, 0, y - 0.1, 0.08, 0.38, 0.55, '3b3d3d', 33, 2)
    f.box(3.1, 0, y + 0.42, 1.65, 0.38, 0.05, '9b7652', 43, 2)
    f.box(3.1, 0.2, y + 0.47, 1.65, 0.05, 0.38, '9b7652', 43, 2)
    m.cyl(*f.xy(4.6, 0), y - 0.1, 0.24, 0.95, '35503d', 33, 2, 10)


def _hole(m, land, rng, tee, green, number, colour, avoid=None):
    (x0, z0), (x1, z1) = tee, green
    L = hypot(x1 - x0, z1 - z0)
    yaw = atan2(z1 - z0, x1 - x0)
    ux, uz = cos(yaw), sin(yaw)
    par = 3 if L < 230 else 4
    line = LineString([tee, green])
    shift = 0.0
    # A tee that 148 left on the lake setback moves along its own line onto land.
    avoid = avoid if avoid is not None else Polygon()
    # Also step a tee forward when the previous green's bank occupies it.
    while (not land.covers(Polygon(rect(x0 + ux * shift, z0 + uz * shift, 14.4, 11.4, yaw)))
           or avoid.intersects(Polygon(rect(x0 + ux * shift, z0 + uz * shift, 15, 12, yaw)))):
        shift += 2
        assert shift < 0.3 * L, ('tee off land', number)
    ga, gb = (14.5, 11) if par == 3 else (16.5, 12.5)
    phase = (rng.uniform(0, tau), rng.uniform(0, tau))
    feats = []
    # Back and forward tee boxes on the original axis: push-up pads 0.83 m high.
    tees = []
    for k, s in enumerate((shift, shift + (13 if par == 3 else 24))):
        tx, tz = x0 + ux * s, z0 + uz * s
        pad = rect(tx, tz, 10 - 2 * k, 7, yaw)
        outer = rect(tx, tz, 14.4 - 2 * k, 11.4, yaw)
        skirt(m, outer, pad, DY, DY + 0.83, FRINGE)
        drape(m, Polygon(pad), TEE, 48, DY + 0.83)
        feats.append(Polygon(outer))
        y = m.ground(tx, tz) + DY + 0.83
        f = docks.Frame(m, tx, tz, yaw)
        for v in (-1.6, 1.6):
            m.cyl(*f.xy(-1.5, v), y, 0.12, 0.22, ('f2efe6', 'e6c02c', 'c8463a')[k], 0, 2, 8)
        tees.append((tx, tz, y))
    # Raised green, fringe bank, cup and flag.
    feats.append(_bank(m, x1, z1, ga, gb, yaw, phase, DY + 1.27, 4.0, GREEN))
    gy = m.ground(x1, z1) + DY + 1.27
    px, pz = x1 + rng.uniform(-4, 4), z1 + rng.uniform(-3, 3)
    _flag(m, px, pz, m.ground(px, pz) + DY + 1.27, colour)
    # Greenside bunkers on the approach shoulders, one cross bunker on a par 4.
    sites = []
    for side in rng.sample([-1, 1], 2)[: 1 + (rng.random() < 0.7)]:
        ang = yaw + pi + side * rng.uniform(0.95, 1.45)
        sites.append((x1 + cos(ang) * (ga + 8), z1 + sin(ang) * (gb + 8), 5.5, 3.4, ang + pi / 2))
    if par == 4:
        s, off = 0.6 * L, rng.choice([-1, 1]) * 14
        sites.append((x0 + ux * s - uz * off, z0 + uz * s + ux * off, 7.5, 4, yaw + 0.3))
    else:
        s, off = 0.55 * L, rng.choice([-1, 1]) * 12
        sites.append((x0 + ux * s - uz * off, z0 + uz * s + ux * off, 5, 3, yaw - 0.4))
    for j, (bx, bz, a, b, ang) in enumerate(sites):
        shape = (phase[0] + j*2, phase[1] + number)
        a *= 1.12 + .22 * sin(shape[1])
        b *= .82 + .15 * cos(shape[0])
        if j == len(sites)-1:
            ang += .55 * sin(shape[0])
            offset = (number % 3 - 1) * .085 * L
            bx, bz = bx + ux*offset, bz + uz*offset
        q = Polygon(_sand_ring(bx, bz, a, b, ang, shape, 3.2))
        if not land.buffer(-1).covers(q) or any(q.intersects(f) for f in feats) or q.intersects(avoid):
            continue
        face = atan2(z1 - bz, x1 - bx)
        feats.append(_bunker(m, bx, bz, a, b, ang, shape, face))
    # Fairway: variable width ribbon from the landing zone to the green front.
    s0, s1 = (0.45 * L if par == 3 else 0.27 * L), L - ga * 0.7
    left, right = [], []
    for s in np.linspace(s0, s1, 12):
        hw = (8.5 if par == 3 else 12.5) + 2.2 * sin(s / 23 + phase[0])
        hw *= 0.75 + 0.25 * min(1, (s - s0) / 25)
        cx, cz = x0 + ux * s, z0 + uz * s
        left.append((cx - uz * hw, cz + ux * hw))
        right.append((cx + uz * hw, cz - ux * hw))
    fair = Polygon(left + right[::-1]).buffer(4).buffer(-4).intersection(land)
    return dict(L=L, par=par, yaw=yaw, tees=tees, green=(x1, z1), gy=gy, ga=ga, gb=gb,
                feats=feats, fair=fair, line=line, shift=shift)


def _stripes(m, fair, h, taken):
    fair = fair.difference(taken)
    x0, z0 = h['tees'][0][:2]
    yaw = h['yaw']
    # Continuous rolling swales. Both sides of every mown stripe use the
    # same height field. Ease back to the surveyed plane at hazards and edges.
    edge=fair.boundary
    def roll(x,z):
        t = (x-x0)*cos(yaw)+(z-z0)*sin(yaw)
        u = -(x-x0)*sin(yaw)+(z-z0)*cos(yaw)
        a = min(1.,Point(x,z).distance(edge)/9.)
        return a*a*(3-2*a)*(1.32+.87*sin(.079*t+.083*u)+.34*cos(.163*t-.17*u))
    for k in range(-5, 5):
        band = Polygon(rect(x0 + cos(yaw) * h['L'] / 2 - sin(yaw) * (k + 0.5) * 6,
                            z0 + sin(yaw) * h['L'] / 2 + cos(yaw) * (k + 0.5) * 6, h['L'] * 1.4, 6, yaw))
        drape(m, fair.intersection(band), FAIRWAY[k % 2], contour_height=roll)


def _cart_path(start, end, blocked):
    # Each end stops beside a door, tee or green; only the run between is checked.
    blocked = blocked.difference(unite_all([Point(start).buffer(3.5), Point(end).buffer(3.5)]))
    direct = LineString([start, end])
    if not direct.intersects(blocked):
        if direct.length > 32:
            dx, dz = end[0]-start[0], end[1]-start[1]
            for bend in (.105, -.105, .055, -.055):
                q = r.curve([start, (start[0]+.44*dx-bend*dz, start[1]+.44*dz+bend*dx), end])
                if q.disjoint(blocked):
                    return q
        return direct
    dx, dz = end[0] - start[0], end[1] - start[1]
    n = hypot(dx, dz) or 1
    for off in (14, -14, 26, -26, 40, -40, 55, -55, 70, -70):
        for t in (0.5, 0.25, 0.75, 0.16, 0.84):
            px, pz = start[0] + dx * t, start[1] + dz * t
            q = LineString([start, (px - dz / n * off, pz + dx / n * off), end])
            if not q.intersects(blocked):
                arc = r.curve(list(q.coords))
                return arc if arc.disjoint(blocked) else q
    print('cart path blocked', start, end)
    return direct


def _site(land, reserve, access, block, prefer, reach, step=3, depth=36):
    """Pose a local footprint (front at min v) against an access line."""
    best = None
    sh.prepare(land)
    vmin = min(v for u, v in block)
    for s in np.arange(2, access.length - 2, step):
        a, b = access.interpolate(s - 1), access.interpolate(s + 1)
        tx, tz = (b.x - a.x) / 2, (b.y - a.y) / 2
        c = access.interpolate(s)
        for side in (-1, 1):
            nx, nz = -tz * side, tx * side
            yaw = atan2(-nx, nz)
            for back in np.arange(reach + 0.5, reach + depth, 1.5):
                ox, oz = c.x + nx * (back - vmin), c.y + nz * (back - vmin)
                at_ = at(ox, oz, yaw)
                g = Polygon([at_(u, v, 0)[::2] for u, v in block])
                if not land.covers(g) or g.intersects(reserve):
                    continue
                score = prefer(ox, oz) + 0.4 * back
                if best is None or score < best[0]:
                    best = (score, ox, oz, yaw, (c.x, c.y), back)
                break
    assert best, 'no site'
    return best[1:]


# ---------------------------------------------------------------- buildings
def _parking(m, k, u0, u1, v0, v1, lamps=True):
    """Asphalt court with kerbs, painted bays, wheel stops and engine heater posts."""
    lot = k.poly([(u0, v0), (u1, v0), (u1, v1), (u0, v1)])
    drape(m, lot, ASPHALT, 48, 0.22)
    hy = lambda u, v: k.ground(u, v) + 0.22
    for (a, b) in [((u0, v0), (u1, v0)), ((u1, v0), (u1, v1)), ((u1, v1), (u0, v1)), ((u0, v1), (u0, v0))]:
        if a[1] == v0 and b[1] == v0:
            continue  # open to the drive
        L = hypot(b[0] - a[0], b[1] - a[1])
        for i in range(int(L // 4) + 1):
            t0, t1 = i * 4 / L, min(1, (i + 1) * 4 / L)
            if t1 <= t0:
                continue
            p0 = (a[0] + (b[0] - a[0]) * t0, a[1] + (b[1] - a[1]) * t0)
            p1 = (a[0] + (b[0] - a[0]) * t1, a[1] + (b[1] - a[1]) * t1)
            y = min(hy(*p0), hy(*p1))
            k.beam((*p0, y - 0.1), (*p1, y - 0.1), 0.2, 0.3, 'c9c4b8', 46, 1)
    n = int((u1 - u0 - 1) // 2.6)
    rows = [(v1 - 2.6, 1)] if v1 - v0 < 13 else [(v1 - 2.6, 1), (v0 + 2.6 + 6.5, -1)]
    count = 0
    for vr, s in rows:
        for i in range(n + 1):
            u = u0 + 0.5 + i * 2.6
            k.box(u, vr, hy(u, vr) + 0.005, 0.1, 5, 0.01, WHITE, 0, 1)
            if i < n:
                uc = u + 1.3
                k.box(uc, vr + s * 2.0, hy(uc, vr) - 0.05, 1.6, 0.18, 0.18, 'a8a49a', 46, 2)
                count += 1
                if i % 2 == 0:
                    # One heater post serves two stalls, as in Nordic staff car parks.
                    k.box(u + 2.6, vr + s * 2.75, hy(u + 2.6, vr) - 0.1, 0.16, 0.16, 1.25, '3d4b55', 33, 1)
                    k.box(u + 2.6, vr + s * 2.67, hy(u + 2.6, vr) + 0.9, 0.22, 0.1, 0.2, 'd9b13a', 33, 2)
    if lamps:
        for u in (u0 + 3, u1 - 3):
            x, z = k.xy(u, (v0 + v1) / 2)
            m.lamp(x, z, m.ground(x, z) + 0.22)
    return lot, count


def _flagpoles(k, u, v, colours):
    for i, c in enumerate(colours):
        uu = u + (i - 1) * 2.2
        base = k.ground(uu, v) + 0.2
        k.box(uu, v, base - 0.3, 0.5, 0.5, 0.35, CONCRETE, 46, 1)
        k.beam((uu, v, base), (uu, v, base + 10), 0.11, 0.11, 'd8d8d4', 33, 1)
        for dv, o in ((0, -1), (0.02, 1)):
            k.face([(uu, v + dv, base + 9.8), (uu + 1.8, v + dv, base + 9.8), (uu + 1.8, v + dv, base + 8.6),
                    (uu, v + dv, base + 8.6)], (0, o, 0), c, 0, 1)


CLUB = [(-15, -6.5), (15, -6.5), (15, -5), (27, -5), (27, -4.5), (43, -4.5), (43, 4.5), (27, 4.5),
        (27, 5), (15, 5), (15, 6.5), (4.6, 6.5), (4.6, 13.2), (-15.6, 13.2), (-15.6, -6.5)]


def clubhouse(m, x, z, yaw, curb, arrival):
    """Island club: 1968 timber longhouse, 2009 glazed lounge gable, terrace
    screens and buggy barn. Lounge and terrace face the course (+v); arrival,
    pro shop, kitchen delivery and bins face the car park (-v)."""
    foot = Polygon([at(x, z, yaw)(u, v, 0)[::2] for u, v in CLUB[:-5] + [(15, 6.5), (-15, 6.5)]])
    low, high = m.range(foot)
    k = Kit(m, x, z, yaw, high + 0.45)
    family = choose(m, foot, ['timber-longhouse-annexes'])
    BLACK, LARCH, STONE, ROOF = '3a3531', 'a98258', '8b877f', '3c4144'
    pitch = radians(34)
    # Stone plinth under each volume, stepping with the annex floors.
    for u0, u1, d in ((-15, 15, 13), (15, 27, 10), (27, 43, 9)):
        k.box((u0 + u1) / 2, 0, low - 0.3 - k.y, u1 - u0, d, k.y - low + 0.3, STONE, 39, top='7b5b3f')
    # Main hall: lounge (u<4) and kitchen (u>4), 4.0 m eaves, 34 deg roof.
    D, E = 13, 4.0
    k.wall('v', 6.5, -15, 15, 0, E, BLACK, 44, [(-13.2 + i * 3.1, 2.5, 0.45, 3.35, 'glass') for i in range(5)] +
           [(2.5, 1.6, 0.0, 2.3, 'door'), (7.5, 1.2, 1.35, 2.55, 'glass'), (11, 1.2, 1.35, 2.55, 'glass')],
           trim=LARCH)
    k.wall('v', -6.5, -15, 15, 0, E, BLACK, 44,
           [(-12.5, 2.1, 0.6, 2.8, 'glass'), (-9.2, 2.1, 0.6, 2.8, 'glass'), (-5.9, 2.1, 0.6, 2.8, 'glass'),
            (-1, 2.0, 0.0, 2.5, 'door'), (4.5, 0.9, 1.5, 2.5, 'glass'), (8.3, 1.2, 0.0, 2.2, 'door'),
            (11.2, 1.4, 1.5, 2.5, 'louvre')], trim=LARCH)
    k.wall('u', -15, -6.5 + 0.3, 6.5 - 0.3, 0, E, BLACK, 44,
           [(-3.2, 2.4, 0.45, 3.6, 'glass'), (0, 2.4, 0.45, 3.6, 'glass'), (3.2, 2.4, 0.45, 3.6, 'glass')], trim=LARCH)
    k.wall('u', 15, -6.5 + 0.3, 6.5 - 0.3, 0, E, BLACK, 44, [(0, 1.2, 0, 2.2, 'door')], trim=LARCH)
    k.gable_wall(-15, D, E, pitch, BLACK, 44, glazed=True)
    k.gable_wall(15, D, E, pitch, BLACK, 44)
    ridge = k.gable(-15, 15, D, E, pitch, 0.8, 0.6, col=ROOF)
    # Fireplace stack for the lounge and the kitchen extract cowl.
    k.box(-9, 2.2, 0, 1.0, 1.0, ridge + 1.1, STONE, 39)
    k.box(-9, 2.2, ridge + 1.1, 1.25, 1.25, 0.14, '6d6a64', 0, 1)
    k.box(-9, 2.2, ridge + 1.24, 0.42, 0.42, 0.4, '2a2a2a', 33, 1)
    kv = -3.0
    kh = E + (D / 2 - abs(kv)) * tan(pitch)
    k.box(10.5, kv, kh - 0.4, 0.8, 0.8, 1.9, '7d8386', 33, 1)
    k.box(10.5, kv, kh + 1.5, 1.2, 1.2, 0.12, '7d8386', 33, 1)
    # Draught lobby (vindfang) in front of the main door, glazed on three sides.
    k.wall('v', -9.3, -2.6, 0.6, 0, 2.7, '2f3336', 33, [(-1, 1.8, 0, 2.4, 'door')], t=0.12, trim=MULLION)
    k.wall('u', -2.6, -9.3 + 0.12, -6.5, 0, 2.7, '2f3336', 33, [(-7.9, 2.4, 0.3, 2.5, 'glass')], t=0.12,
           trim=MULLION, out=-1)
    k.wall('u', 0.6, -9.3 + 0.12, -6.5, 0, 2.7, '2f3336', 33, [(-7.9, 2.4, 0.3, 2.5, 'glass')], t=0.12,
           trim=MULLION, out=1)
    # Flat canopy stops at the facade line; the vindfang floor is a solid slab.
    k.box(-1, -8.3, 2.7, 5.2, 3.6, 0.3, '2c2f31', 33)
    slab = k.ground(-1, -8.0) - 0.1
    k.box(-1, -8.05, slab, 3.2, 2.9, -slab, CONCRETE, 46)
    k.steps(-1, -9.5, 3.4, -1)
    # Changing rooms: lower 22 deg annex, privacy clerestories, players' door to the course.
    D2, E2 = 10, 3.1
    p2 = radians(22)
    k.wall('v', -5, 15, 27, 0, E2, BLACK, 44, [(18 + i * 2.8, 1.6, 1.65, 2.45, 'glass') for i in range(3)] +
           [(25.4, 1.4, 1.5, 2.5, 'louvre')], trim=LARCH)
    k.wall('v', 5, 15, 27, 0, E2, BLACK, 44, [(17.4, 1.2, 0, 2.3, 'door')] +
           [(20 + i * 2.6, 1.6, 1.65, 2.45, 'glass') for i in range(3)], trim=LARCH)
    k.wall('u', 27, -5 + 0.3, 5 - 0.3, 0, E2, BLACK, 44)
    k.gable_wall(27, D2, E2, p2, BLACK, 44)
    k.gable(15, 27, D2, E2, p2, 0.6, 0.45, col=ROOF, skip_ends=('u0',), guards=False)
    # Buggy barn: 18 deg roof, four roller doors to the cart path, charging louvres.
    D3, E3 = 9, 2.9
    p3 = radians(18)
    k.wall('v', 4.5, 27, 43, 0, E3, '4a4440', 44, [(29.6 + i * 3.9, 3.0, 0, 2.45, 'roller') for i in range(4)],
           trim=LARCH)
    k.wall('v', -4.5, 27, 43, 0, E3, '4a4440', 44, [(33, 1.0, 0, 2.2, 'door'), (39, 2.4, 1.8, 2.4, 'louvre')],
           trim=LARCH)
    k.wall('u', 43, -4.5 + 0.3, 4.5 - 0.3, 0, E3, '4a4440', 44, [(0, 1.6, 1.6, 2.4, 'glass')], trim=LARCH)
    k.gable_wall(43, D3, E3, p3, '4a4440', 44)
    k.gable(27, 43, D3, E3, p3, 0.5, 0.45, col='4c5357', skip_ends=('u0',), guards=False)
    for i in range(4):
        k.box(29.6 + i * 3.9, 6.7, k.ground(29.6 + i * 3.9, 6.7) + 0.2, 3.4, 4.4, 0.05, CONCRETE, 46, 1)
    # Terrace on the course side, glass wind screens on steel posts, steps to the 1st tee.
    base = min(k.ground(u, v) for u in (-15.6, 4.6) for v in (6.5, 13.2)) - 0.1
    k.box(-5.5, 9.85, base, 20.2, 6.7, -base, '6e5a45', 43, 0, top='9c7a55')
    for a0, a1 in ((-15.4, -7.0), (-4.0, 4.4)):
        for u in np.arange(a0, a1 - 0.5, 1.6):
            k.box(u, 13.1, 0, 0.07, 0.07, 1.45, STEEL, 33, 1)
            k.box(u + 0.8, 13.1, 0.12, 1.5, 0.03, 1.25, GLASS, 32, 1)
        last = a0 + 1.6 * len(np.arange(a0, a1 - 0.5, 1.6))
        k.box(last, 13.1, 0, 0.07, 0.07, 1.45, STEEL, 33, 1)
        k.beam((a0, 13.1, 1.45), (last, 13.1, 1.45), 0.08, 0.06, STEEL, 33, 1)
    for v in np.arange(6.9, 12.0, 1.6):
        k.box(-15.5, v, 0, 0.07, 0.07, 1.45, STEEL, 33, 1)
        k.box(-15.5, v + 0.8, 0.12, 0.03, 1.5, 1.25, GLASS, 32, 1)
    k.steps(-5.5, 13.2 + 0.16, 3.0, 1, col='9c7a55')
    for i, u in enumerate((-13, -10, -2, 1.5)):
        k.box(u, 9.6, 0, 0.8, 0.8, 0.74, '4a4f52', 33, 2)
        for s in (-1, 1):
            k.box(u + s * 0.75, 9.6, 0, 0.45, 0.45, 0.45, '8a6c4c', 0, 2)
    # Arrival court: flagpoles, bag rack, bin store with timber screen.
    _flagpoles(k, -9.5, -10.5, ['c8463a', '2f5d8c', 'e8c13a'])
    k.beam((-5.5, -7.2, k.ground(-5.5, -7.2) + 0.75), (-3.2, -7.2, k.ground(-3.2, -7.2) + 0.75), 0.06, 0.06, STEEL, 33, 2)
    # Bin store beside the kitchen door: slatted screen on three sides, open to the door.
    pad = k.ground(11.6, -8.4) + 0.1
    k.box(11.6, -8.4, pad - 0.2, 3.6, 2.8, 0.2, CONCRETE, 46, 1)
    k.box(13.35, -8.4, pad, 0.1, 2.8, 1.6, '6b5139', 43, 1)
    for v in (-9.75, -7.05):
        k.box(11.65, v, pad, 3.3, 0.1, 1.6, '6b5139', 43, 1)
    for i in range(3):
        k.box(12.6, -9.2 + i * 0.85, pad, 0.9, 0.7, 1.2, '3e5d45', 33, 2)
    record(m, foot, 'golf clubhouse, lounge, pro shop, changing rooms, buggy barn', family,
           '1968; 2009 glazed lounge gable, terrace screens, barn', 'GR Grafarholt; Oslo GK Bogstad',
           '1 + loft / 1 / 1', 'hall 10x3.1 m, annex 3x2.8 m, barn 4x3.9 m',
           'black-stained board, larch trim, granite plinth, standing seam',
           'vindfang to car park (-v), service door and bins east of entrance, players door to course',
           '34/22/18 deg descending gables, snow guards, fireplace stack, kitchen cowl',
           change='2009 lounge gable glazed, terrace screens, barn added',
           door=_pt(k.xy(-1, -9.3)), curb=_pt(curb), access=arrival[0], height=round(ridge + 1.5, 2))
    return k


def practice(m, x, z, yaw, curb, arrival):
    """South bay practice centre: Falun-red pavilion 1994, heated bays 2011."""
    foot = Polygon([at(x, z, yaw)(u, v, 0)[::2] for u, v in [(-8, -4.5), (8, -4.5), (8, 4.5), (-8, 4.5)]])
    bays = Polygon([at(x, z, yaw)(u, v, 0)[::2] for u, v in [(11, -2.5), (36.6, -2.5), (36.6, 2.5), (11, 2.5)]])
    low, high = m.range(foot.union(bays).convex_hull)
    k = Kit(m, x, z, yaw, high + 0.35)
    RED, ROOF = '8b3a2c', '2e3133'
    pitch = radians(27)
    family = choose(m, foot, ['falun-pavilion'])
    k.box(0, 0, low - 0.3 - k.y, 16, 9, k.y - low + 0.3, CONCRETE, 41)
    k.wall('v', -4.5, -8, 8, 0, 3.0, RED, 44, [(-5.2, 1.6, 0.9, 2.3, 'glass'), (-1.8, 1.6, 0.9, 2.3, 'glass'),
                                                (1.6, 1.4, 0, 2.3, 'door'), (5.4, 1.2, 1.2, 2.3, 'glass')])
    k.wall('v', 4.5, -8, 8, 0, 3.0, RED, 44, [(-5, 2.4, 0.6, 2.4, 'glass'), (-1.5, 2.4, 0.6, 2.4, 'glass'),
                                               (2.2, 1.2, 0, 2.3, 'door'), (5.6, 1.6, 0.9, 2.3, 'hatch')])
    k.wall('u', -8, -4.2, 4.2, 0, 3.0, RED, 44, [(0, 1.0, 1.3, 2.3, 'glass')])
    k.wall('u', 8, -4.2, 4.2, 0, 3.0, RED, 44, [(-1.5, 1.0, 0, 2.2, 'door')])
    for c in (-8, 8):
        k.gable_wall(c, 9, 3.0, pitch, RED, 44)
    for s in (-1, 1):
        for c in (-8, 8):
            k.box(c, s * 4.5, 0, 0.2, 0.2, 3.0, WHITE, 0, 1)
    ridge = k.gable(-8, 8, 9, 3.0, pitch, 0.6, 0.5, col=ROOF)
    k.box(4.5, -1.5, 0, 0.6, 0.6, ridge + 1.0, '6d6a64', 40)
    k.box(4.5, -1.5, ridge + 1.0, 0.8, 0.8, 0.1, '4b4b4b', 33, 1)
    # Arrival porch: a small gabled canopy on timber posts, under the main eave.
    for s in (-1, 1):
        k.box(1.6 + s * 1.3, -6.2, 0, 0.16, 0.16, 2.15, WHITE, 0, 1)
        k.beam((1.6 + s * 1.3, -6.3, 2.12), (1.6 + s * 1.3, -4.5, 2.12), 0.14, 0.16, WHITE, 0, 1)
        k.face([(1.6 + s * 1.5, -6.5, 2.2), (1.6, -6.5, 2.6), (1.6, -4.5, 2.6), (1.6 + s * 1.5, -4.5, 2.2)],
               (0, 0, 1), ROOF, 45)
        k.face([(1.6 + s * 1.5, -6.5, 2.14), (1.6, -6.5, 2.54), (1.6, -4.5, 2.54), (1.6 + s * 1.5, -4.5, 2.14)],
               (0, 0, -1), 'dcd6c8', 0, 1)
        k.face([(1.6 + s * 1.5, -6.5, 2.14), (1.6, -6.5, 2.54), (1.6, -6.5, 2.6), (1.6 + s * 1.5, -6.5, 2.2)],
               (0, -1, 0), WHITE, 0, 1)
    slab = k.ground(1.6, -5.6) - 0.1
    k.box(1.6, -5.55, slab, 3.0, 2.1, -slab, CONCRETE, 46)
    k.steps(1.6, -6.6, 3.0, -1)
    record(m, foot, 'practice centre reception, cafe hatch, lockers', family, '1994',
           'Hraunkot (Keilir), Basar (GR)', '1', '4 bays x 3.4 m', 'Falun-red board, white trim, standing seam',
           'porch to car park (-v), cafe hatch and door to putting green (+v)', '27 deg gable, flue',
           door=_pt(k.xy(1.6, -4.5)), curb=_pt(curb), access=arrival[0], height=round(ridge, 2))
    # Heated hitting bays. Back wall closed, open front to the net cage, roof
    # falling to the back so snow slides away from the tee line.
    family = choose(m, bays, ['heated-range-bays'])
    k.box(23.8, 0, low - 0.3 - k.y, 25.6, 5, k.y - low + 0.3, CONCRETE, 41)
    k.wall('v', -2.5, 11, 36.6, 0, 2.9, RED, 44)
    k.wall('u', 11, -2.2, 2.5, 0, 2.9, RED, 44, out=-1)
    k.wall('u', 36.6, -2.2, 2.5, 0, 2.9, RED, 44, [(-0.2, 1.0, 0, 2.2, 'door')], out=1)
    for c in (11, 36.6):
        s = 1 if c > 20 else -1
        for off in (0, 0.3):
            k.face([(c - s * off, -2.5, 2.9), (c - s * off, 2.5, 2.9), (c - s * off, 2.5, 4.1)],
                   (s if off == 0 else -s, 0, 0), RED, 44)
    k.slope(10.6, 37.0, -3.1, 2.9 - 0.6 * 0.24, 3.3, 4.1 + 0.8 * 0.24, 0.26, ROOF)
    for i in range(9):
        u = 11.15 + i * 3.18
        k.box(u, 2.35, 0, 0.18, 0.18, 4.06, '2b2f31', 33)
        if 0 < i < 8:
            k.box(u, 0.6, 0, 0.12, 3.4, 2.3, '6b5139', 43, 1)
    for i in range(8):
        u = 12.74 + i * 3.18
        k.box(u, 1.0, 0.002, 1.5, 1.5, 0.03, '3f7a3f', 0, 1)
        k.box(u, 1.6, 0.03, 0.03, 0.03, 0.05, WHITE, 0, 2)
        k.box(u, 1.2, 3.62, 1.1, 0.25, 0.16, 'ff8a4a', 47, 1)
        k.box(u - 1.0, -2.0, 0, 0.4, 0.35, 0.65, '3c4b55', 33, 2)
    k.box(35.5, -1.7, 0, 0.8, 0.6, 1.7, 'c8463a', 33, 1)
    record(m, bays, 'covered heated practice bays', family, '2011', 'Basar (GR), Hraunkot (Keilir)', '1',
           '8 bays x 3.18 m', 'Falun-red board back wall, steel posts, standing seam',
           'end door from pavilion path, open +v to net cage', 'mono-pitch falling to closed back',
           door=_pt(k.xy(36.6, -0.2)), curb=_pt(curb), access=arrival[1], height=4.4)
    # Net cage: 9 m tube posts from v=4 to v=20.5, cables, and a vertical net
    # suggested by strands every 1.6 m on both sides and the far end.
    for u in (11, 23.8, 36.6):
        for v in (4, 12, 20.5):
            if u == 23.8 and v != 20.5:
                continue
            base = k.ground(u, v)
            k.box(u, v, base - 0.3, 0.6, 0.6, 0.45, CONCRETE, 46, 1)
            k.beam((u, v, base - 0.2), (u, v, 9), 0.22, 0.22, '6f7579', 33, 0)
    for h in (3, 6, 9):
        for a, b in (((11, 4), (11, 20.5)), ((36.6, 4), (36.6, 20.5)), ((11, 20.5), (36.6, 20.5)),
                     ((11, 4), (11.2, 2.4)), ((36.6, 4), (36.4, 2.4))):
            if a[1] == 4 and b[1] == 2.4:
                continue
            k.beam((*a, h), (*b, h), 0.04, 0.04, '303436', 33, 2)
    for u in np.arange(12.6, 36.6, 1.6):
        k.beam((u, 20.5, k.ground(u, 20.5) + 0.2), (u, 20.5, 9), 0.02, 0.02, '303436', 33, 2)
    for v in np.arange(5.6, 20.5, 1.6):
        for u in (11, 36.6):
            k.beam((u, v, k.ground(u, v) + 0.2), (u, v, 9), 0.02, 0.02, '303436', 33, 2)
    for i, (u, v) in enumerate(((17, 12), (24, 16), (31, 10))):
        _flag(m, *k.xy(u, v), m.ground(*k.xy(u, v)) + DY, ('e8c13a', 'c8463a', WHITE)[i])
    return k


def greenkeeper(m, x, z, yaw, curb, arrival):
    foot = Polygon([at(x, z, yaw)(u, v, 0)[::2] for u, v in [(-9, -5.5), (9, -5.5), (9, 5.5), (-9, 5.5)]])
    low, high = m.range(foot)
    k = Kit(m, x, z, yaw, high + 0.15)
    family = choose(m, foot, ['steel-portal-shed'])
    OLIVE = '5c6650'
    k.box(0, 0, low - 0.3 - k.y, 18, 11, k.y - low + 0.3, CONCRETE, 41)
    k.wall('v', -5.5, -9, 9, 0, 4.6, OLIVE, 45, [(-5.5, 3.6, 0, 3.8, 'roller'), (-1.2, 3.6, 0, 3.8, 'roller'),
                                                  (3.1, 3.6, 0, 3.8, 'roller'), (7.0, 1.0, 0, 2.2, 'door')],
           t=0.2, trim='3c4246')
    k.wall('v', 5.5, -9, 9, 0, 4.6, OLIVE, 45, [(-6, 1.8, 1.6, 2.6, 'glass'), (6, 1.8, 1.6, 2.6, 'glass')], t=0.2,
           trim='3c4246')
    for c in (-9, 9):
        k.wall('u', c, -5.3, 5.3, 0, 4.6, OLIVE, 45, [(0, 1.4, 3.0, 3.8, 'louvre')] if c > 0 else [], t=0.2,
               trim='3c4246')
        k.gable_wall(c, 11, 4.6, radians(10), OLIVE, 45, t=0.2)
    ridge = k.gable(-9, 9, 11, 4.6, radians(10), 0.4, 0.3, col='6b6f6d', guards=False)
    tp = tan(radians(10))
    for s in (-1, 1):
        for u in (-4.5, 0, 4.5):
            # Translucent rooflights lie in the roof plane, 1 cm proud.
            top = lambda v: 4.6 + (5.5 - abs(v)) * tp + 0.33
            k.face([(u - 1.2, s * 2.6, top(2.6)), (u + 1.2, s * 2.6, top(2.6)), (u + 1.2, s * 3.5, top(3.5)),
                    (u - 1.2, s * 3.5, top(3.5))], (0, 0, 1), 'c9d6d8', 32, 1)
    # Yard: concrete apron flush with the door sills, wash pad, bunded fuel
    # tank on saddles, three material bays behind the shed.
    base = k.ground(0, -10.5) - 0.1
    k.box(0, -10.5, base, 18, 10, -base, CONCRETE, 46)
    wy = k.ground(-12.5, -2)
    k.box(-12.5, -2, wy - 0.1, 5, 6, 0.28, 'a3a097', 46, 1)
    k.box(-12.5, -2, wy + 0.18, 0.6, 0.6, 0.01, '2a2a2a', 0, 2)
    gy = k.ground(13, -1)
    k.box(13, -1, gy - 0.1, 3.6, 2.4, 0.6, '9a978f', 46)
    for u in (12.3, 13.7):
        k.box(u, -1, gy + 0.5, 0.25, 1.2, 0.25, '3c4246', 33, 1)
    k.beam((11.8, -1, gy + 1.45), (14.2, -1, gy + 1.45), 1.4, 1.4, '3f6b45', 33, 0)
    for i in range(4):
        k.box(-9 + i * 3.4, 7.4, k.ground(-9 + i * 3.4, 7.4) - 0.1, 0.3, 2.6, 1.7, '9a978f', 41)
    for i, c in enumerate(('d9c79b', '4d3b2c', '6a5a46')):
        u = -7.3 + i * 3.4
        k.box(u, 7.4, k.ground(u, 7.4) - 0.1, 2.7, 2.4, 0.8 + 0.2 * i, c, 48, 1)
    record(m, foot, 'greenkeeper workshop and machinery store', family, '1996', 'Nordic club maintenance yards',
           '1', '3 doors x 4.3 m', 'olive standing seam walls, concrete plinth', 'roller doors to apron (-v)',
           '10 deg gable, rooflights', door=_pt(k.xy(7, -5.5)), curb=_pt(curb), access=arrival[0], height=round(ridge, 2))
    return k


def turf_hut(m, x, z, yaw, use, ref, era, link, shelter=False):
    """Sod-roofed halfway hut or an open gapahuk lean-to with a fire ring."""
    w, d = (5.6, 4.0) if not shelter else (4.2, 2.6)
    foot = Polygon([at(x, z, yaw)(u, v, 0)[::2] for u, v in [(-w / 2, -d / 2), (w / 2, -d / 2), (w / 2, d / 2), (-w / 2, d / 2)]])
    low, high = m.range(foot)
    k = Kit(m, x, z, yaw, high + 0.25)
    family = choose(m, foot, ['gapahuk' if shelter else 'turf-hut'])
    WOOD, SOD = ('9a6c43', '5e6f3b')
    k.box(0, 0, low - 0.2 - k.y, w, d, k.y - low + 0.2, '857d70', 39)
    if shelter:
        k.wall('v', d / 2, -w / 2, w / 2, 0, 1.1, WOOD, 43, t=0.2)
        for c in (-w / 2, w / 2):
            s = 1 if c > 0 else -1
            k.wall('u', c, -d / 2, d / 2 - 0.2, 0, 1.1, WOOD, 43, t=0.2)
            for off in (0, 0.2):
                k.face([(c - s * off, -d / 2, 1.1), (c - s * off, d / 2, 1.1), (c - s * off, -d / 2, 2.3)],
                       (s if off == 0 else -s, 0, 0), WOOD, 43)
        k.slope(-w / 2 - 0.3, w / 2 + 0.3, -d / 2 - 0.5, 2.3 + 0.5 * 0.46, d / 2 + 0.4, 1.1 - 0.4 * 0.46, 0.35,
                SOD, 48, under='6b4f35')
        k.box(0, 0.6, 0.4, w - 0.6, 0.9, 0.08, '8a6c4c', 43, 1)
        for u in (-w / 2 + 0.4, w / 2 - 0.4):
            k.box(u, 0.6, 0, 0.12, 0.7, 0.4, '6b4f35', 43, 2)
        fx, fz = k.xy(0, -d / 2 - 2.4)
        fy = m.ground(fx, fz) + 0.15
        for i, (u, v) in enumerate(polar(fx, fz, 0.75, 9)):
            m.cyl(u, v, fy - 0.1, 0.2, 0.32, ('7f7a72', '948e84')[i % 2], 39, 1, 6)
        m.cyl(fx, fz, fy - 0.05, 0.55, 0.06, '2c2724', 0, 1, 10)
        k.box(w / 2 + 0.9, 0, k.ground(w / 2 + 0.9, 0), 0.9, 1.4, 1.0, '6b4f35', 43, 1)
        ridge = 2.3
    else:
        k.wall('v', -d / 2, -w / 2, w / 2, 0, 2.4, WOOD, 43, [(-1.2, 1.6, 0.95, 1.9, 'hatch'), (1.5, 0.9, 0, 2.05, 'door')],
               t=0.18)
        k.wall('v', d / 2, -w / 2, w / 2, 0, 2.4, WOOD, 43, [(0, 1.0, 1.0, 1.8, 'glass')], t=0.18)
        for c in (-w / 2, w / 2):
            k.wall('u', c, -d / 2 + 0.18, d / 2 - 0.18, 0, 2.4, WOOD, 43, t=0.18)
            k.gable_wall(c, d, 2.4, radians(27), WOOD, 43, t=0.18)
        ridge = k.gable(-w / 2, w / 2, d, 2.4, radians(27), 0.5, 0.4, th=0.36, col=SOD, guards=False, mat=48)
        k.box(1.8, 1.0, ridge - 0.6, 0.3, 0.3, 1.2, '4b4b4b', 33, 1)
        for u in (-1.6, 1.0):
            k.box(u, -d / 2 - 1.4, k.ground(u, -d / 2 - 1.4), 1.6, 0.4, 0.45, '8a6c4c', 43, 2)
    # Turn around the fire ring / bench, then join the walking path.
    door = k.xy(-1.6 if shelter else 1.5, -d/2)
    ramp = k.xy(-1.6 if shelter else 2.38,-d/2-1.55)
    curb = nearest_points(Point(ramp),link)[1].coords[0]
    access = [door,ramp,curb]
    lane(m,LineString(access),1.14,GRAVEL,46,DY+.09)
    record(m, foot, use, family, era, ref, '1', '1', 'tarred board, granite pads, turf roof',
           'open to the path (-v)', 'sod roof', door=door, curb=curb, access=access, height=round(ridge + 0.4, 2))
    return k


# ---------------------------------------------------------------- courses
def golf(m, g, holes, seed, access=None, land=None, reach=None):
    """Course on g with len(holes) holes. A 4-hole course gets the clubhouse,
    a shorter one the practice centre. access defaults to the ring road that
    south150 lays along g.buffer(6).exterior (5.8 m carriageway)."""
    rng = random.Random(seed)
    full = len(holes) >= 3
    if access is None:
        access = g.buffer(6).exterior
        reach = 4.4 if reach is None else reach
    reach = 9.3 if reach is None else reach
    land = g if land is None else land
    flags = ['e8c13a', 'c8463a', WHITE, '2f5d8c']
    played = []
    for i, (t, e) in enumerate(holes):
        avoid = unite_all([f.buffer(1) for h in played for f in h['feats']])
        played.append(_hole(m, g, random.Random(seed * 100 + i), t, e, i + 1, flags[i % 4], avoid))
    corridor = unite_all([h['line'].buffer(24) for h in played] + [f.buffer(6) for h in played for f in h['feats']])

    # Building complex. Local footprint includes the car park in front (-v).
    if full:
        block = [(-17, -24), (45, -24), (45, 14), (-17, 14)]
    else:
        block = [(-10, -20), (39, -20), (39, 22), (-10, 22)]
    first, last = played[0]['tees'][0], played[-1]['green']
    prefer = lambda x, z: hypot(x - first[0], z - first[1]) + 0.6 * hypot(x - last[0], z - last[1])
    x, z, yaw, curbpt, back = _site(land, corridor, access, block, prefer, reach, depth=36 if not full else 80)
    pose=at(x,z,yaw)
    local=lambda u,v: pose(u,v,0)[::2]
    drive_u,front=(22.,-23.5) if full else (10.,-19.5)
    a=local(drive_u,front+.4)
    road_pt = nearest_points(Point(a),access)[1]
    b=LineString([road_pt,a]).interpolate(reach).coords[0]
    aisle = front+3.4
    def approach(q):
        return [_pt(local(*p)) for p in q+[(drive_u,aisle)]]+[_pt(a),_pt(b)]
    if full:
        arrival=[approach([(-1,-9.3),(-1,-11.5),(-1,aisle)])]
        k = clubhouse(m, x, z, yaw, b, arrival)
        lot, stalls = _parking(m, k, -15, 26, -23.5, -11.5)
        hard = [k.poly([(u, v) for u, v in CLUB]).buffer(1.2), lot.buffer(0.4),
                k.rect(10.6, -8.4, 3.8, 3.0), k.rect(-1, -10.5, 4, 4), k.rect(-9.5, -10.5, 8, 2)]
        drive_u, front = 22.0, -23.5
        entry = [(-1, -11.5), (-1, -10.1)]
        roofs = [k.poly(CLUB), k.rect(-1, -7.9, 3.2, 2.9)]
        fence = Polygon()
    else:
        arrival=[approach([(1.6,-4.5),(1.6,-7.5),(1.6,aisle)]),
                 approach([(36.6,-.2),(38.6,-.2),(38.6,-4.6),(9.6,-4.6),(9.6,aisle)])]
        k = practice(m, x, z, yaw, b, arrival)
        lot, stalls = _parking(m, k, -8, 14, -19.5, -7.5, lamps=True)
        hard = [k.rect(0, 0, 17, 10).buffer(0.8), k.rect(23.8, 0, 26.6, 6), lot.buffer(0.4),
                k.rect(1.6, -6, 3.4, 3)]
        drive_u, front = 10.0, -19.5
        entry = [(1.6, -7.5), (1.6, -6.7)]
        roofs = [k.rect(0, 0, 16, 9), k.rect(23.8, 0, 25.6, 5), k.rect(1.6, -5.55, 3, 2.1)]
        fence = k.rect(23.8, 12.2, 26.6, 17.4)
    # Drive from the car park to the carriageway edge, footpath to the door.
    for path in arrival:
        # Pedestrian crossing over the parking strip and the access aisle.
        lane(m,LineString(path[1:-2]),1.28,'c5b8a4',46,.266,1)
    drive = LineString([a, b])
    lane(m, drive, 6.0, ASPHALT, 48, 0.21)
    hard.append(drive.buffer(3.2))
    walk = LineString([k.xy(*entry[0]), k.xy(*entry[1])])
    lane(m, walk, 2.4, 'c2b9a6', 46, 0.24, 1)
    hard = unite_all(hard)
    # Gravel drip strip and forecourt fill on the bare ground left between
    # the plinths, the car park and the drive.
    apron = hard.difference(unite_all(roofs + [lot, drive.buffer(3.0), walk.buffer(1.2)]))
    drape(m, apron.intersection(land.buffer(2)), 'aaa392', 48, 0.21)

    # Cart paths: club to 1st tee, green to next tee, last green back.
    blocked = unite_all([f for h in played for f in h['feats']] + [hard, fence]).buffer(1.5)
    # The practice centre leaves by its east gable door and passes behind the
    # closed back wall of the bays, never through the net cage.
    stops = [k.xy(-5.5, 15.5) if full else k.xy(9.4, -1.5)]
    via = [] if full else [k.xy(9.6, -4.6), k.xy(38.6, -4.6)]
    paths = []
    for i, h in enumerate(played):
        tx, tz, _ = h['tees'][0]
        yw = h['yaw']
        side = 1 if i % 2 == 0 else -1
        tee_stop = (tx - cos(yw) * 9 - sin(yw) * side * 7, tz - sin(yw) * 9 + cos(yw) * side * 7)
        if full and i == 3:
            # Turn inland before the third green, clear of the lakeside bank.
            q = r.curve([stops[-1], (2789,-2774), (2755,-2746), (2706,-2741),
                         (2646,-2778), (2618,-2787), tee_stop])
            assert land.buffer(-1.2).covers(q) and q.disjoint(blocked)
            paths.append(q)
        elif i == 0 and via:
            paths.append(LineString([stops[0], *via]))
            paths.append(_cart_path(via[-1], tee_stop, blocked))
        elif hypot(tee_stop[0] - stops[-1][0], tee_stop[1] - stops[-1][1]) > 25:
            paths.append(_cart_path(stops[-1], tee_stop, blocked))
        gx, gz = h['green']
        stops.append((gx + cos(yw) * (h['ga'] + 9) - sin(yw) * side * 8,
                      gz + sin(yw) * (h['ga'] + 9) + cos(yw) * side * 8))
        _tee_kit(m, rng, *tee_stop, yw + pi / 2, m.ground(*tee_stop) + 0.1, i + 1)
    # Players come back to the cafe door on the course side.
    if full:
        paths.append(_cart_path(stops[-1],stops[0],blocked))
    else:
        # Edge return along the south of the second fairway. Split into a
        # shared arrival path and two tapers, instead of an X across the tee.
        paths.pop()
        junction = (1110,-1722)
        paths.append(r.curve([stops[-1],(1244,-1652),(1217,-1630),
                              (1174,-1638),(1139,-1667),(1121,-1701),junction]))
        paths.append(r.curve([stops[1],(1137,-1724),junction]))
        paths.append(LineString([junction,tee_stop]))
        paths.append(r.curve([junction,(1091,-1725),k.xy(2.2,7)]))
        for path in paths[2:]:
            for h in played:
                assert path.disjoint(h['fair']), 'cart path over a fairway'

    paths = [q.intersection(land.buffer(-1.2)).difference(hard) for q in paths]
    ways = unite_all([q.buffer(1.1) for q in paths])
    for q in paths:
        lane(m, q, 2.2, GRAVEL, 48, DY + 0.01)

    # Turf: fairways in mowing stripes, semi rough, rough, fescue between holes.
    taken = unite_all([f for h in played for f in h['feats']] + [hard, ways])
    fairs = []
    for h in played:
        f = h['fair'].difference(unite_all(fairs)) if fairs else h['fair']
        _stripes(m, f, h, taken)
        fairs.append(h['fair'])
    fairs = unite_all(fairs).difference(taken)
    semi = unite_all([h['fair'].buffer(4.5) for h in played] +
                     [f.buffer(3.5) for h in played for f in h['feats']]).difference(fairs).difference(taken)
    semi = semi.intersection(g)
    play = unite_all([h['line'].buffer(30) for h in played]).union(hard.buffer(12))
    rough = g.intersection(play).difference(unite_all([semi, fairs, taken]))
    fescue = g.difference(unite_all([play, semi, fairs, taken]))
    drape(m, semi, SEMI)
    # Shape the out-of-play ground as linked grassy knolls, with a
    # continuous toe on the surveyed grade. Each ring has its own heights.
    clear = rough.union(fescue).difference(hard.buffer(3)).buffer(-.4)
    banks = []
    for j,h in enumerate(played):
        angle = h['yaw']
        for fraction,side in ((.3,1),(.52,-1),(.74,1),(.4,-1),(.67,-1)):
            pt = h['line'].interpolate(fraction,normalized=True)
            for offset in (22,29,35,44):
                x,z = pt.x - sin(angle)*side*offset,pt.y + cos(angle)*side*offset
                length = 10+3*sin(j+fraction*7)
                rings = [blob(x,z,length*t,5.7*t,angle,(fraction,j)) for t in (1,.87,.74,.61,.48,.35,.22,.09)]
                shape = Polygon(rings[0])
                if not clear.covers(shape) or any(shape.distance(b)<2 for b in banks):
                    continue
                peak = 1.78+.63*cos(8*fraction)
                vals = [DY+peak*.5*(1-cos(n*pi/7)) for n in range(8)]
                for n in range(7):
                    skirt(m,rings[n],rings[n+1],vals[n],vals[n+1],('55753f','618343','6b8848')[n//3])
                drape(m,Polygon(rings[-1]),'6b8848',48,vals[-1])
                banks.append(shape)
                break
    undulations = unite_all(banks)
    print('rough mounds', len(banks))
    drape(m, rough.difference(undulations), ROUGH)
    drape(m, fescue.difference(undulations), FESCUE)

    # Birch and pine stands in the fescue, never in play or on the paths.
    keep = unite_all([corridor, hard.buffer(5), ways.buffer(2),undulations.buffer(1)])
    sh.prepare(keep)
    built = unite_all([hard, ways, taken])
    sh.prepare(built)
    m.trees = [t for t in m.trees if not built.intersects(Point(t[0], t[2]))]
    x0, z0, x1, z1 = g.bounds
    planted = 0
    grove = g.buffer(-4).difference(keep.union(fence.buffer(4)))
    sh.prepare(grove)
    trunks = []
    for j in range(175 if full else 95):
        u, v = rng.uniform(x0, x1), rng.uniform(z0, z1)
        if not grove.contains(Point(u, v)):
            continue
        axis = rng.random()*tau
        for i in range(rng.randint(4, 12)):
            d = rng.uniform(-16, 16) if i else 0
            w = rng.uniform(-6, 6) if i else 0
            tx, tz = u+d*cos(axis)-w*sin(axis), v+d*sin(axis)+w*cos(axis)
            if grove.contains(Point(tx, tz)) and all(hypot(tx-a, tz-b)>4.4 for a,b in trunks):
                _tree(m, rng, tx, tz, rng.uniform(9, 16)-abs(d)*.32)
                trunks.append((tx, tz))
                planted += 1
    print('golf', len(holes), 'holes', [round(h['L']) for h in played], 'pars', [h['par'] for h in played],
          'tee shifts', [h['shift'] for h in played], 'stalls', stalls, 'trees', planted)
    return dict(holes=played, kit=k, hard=hard, paths=paths, corridor=corridor)


def _pt(q):
    return round(float(q[0]), 2), round(float(q[1]), 2)


def unite_all(gs):
    gs = [g for g in gs if g is not None and not g.is_empty]
    return sh.union_all(gs) if gs else Polygon()


def island(m):
    """Through avenue, lake-outlet bridge, the 148 island course with its
    clubhouse, greenkeeper yard, halfway hut, lakeshore walk with two gapahuk
    shelters and the west-arm footbridge."""
    crossing = r.arm.intersection(r.island_road)
    assert crossing.geom_type == 'Point'
    s = r.island_road.project(crossing)
    for section in [substring(r.island_road, 0, s - 56), substring(r.island_road, s + 56, r.island_road.length)]:
        r.road(m, section, 15.6)
    rows = tr.frame(m, substring(r.island_road, s - 56, s + 56), 4,
                    lambda x, z, d, L: 22.6 + 2.1 * sin(pi * d / L))
    tr.deck(m, rows, 15.6, posts=0)
    tr.strip(m, rows, -7.8, 7.8, '000000', 24, road=True)
    # 148 stopped the turf 28 m from the water and clipped hole 4. Its tee sits
    # on a dry bank 1.5-2 m above the lake, so the course now runs to 13 m and
    # the public shore walk takes the 6 m line below it.
    ground = r.area(18).difference(r.unite(r.a.lake.buffer(13), r.island_road.buffer(18), r.channels))
    m.trees = [t for t in m.trees
               if not ground.intersects(Point(t[0], t[2])) and r.island_road.distance(Point(t[0], t[2])) > 15]
    land = r.area(18).difference(r.unite(r.a.lake.buffer(13), r.island_road.buffer(9.8), r.channels))
    if getattr(m,'revision152',False):
        from revision152 import course as boundary
        ground = boundary.difference(r.a.lake.buffer(5))
    course = golf(m, ground, [((2322, -2642), (2454, -2723)), ((2460, -2681), (2604, -2750)),
                              ((2617, -2756), (2780, -2805)), ((2582, -2796), (2334, -2762))],
                  18, access=r.island_road, land=land, reach=9.3)
    rng = random.Random(1818)
    busy = unite_all([course['corridor'], course['hard'].buffer(6)])
    # Greenkeeper yard on the avenue side, east of the club, own gravel track.
    block = [(-15.5, -16), (16, -16), (16, 9.5), (-15.5, 9.5)]
    far = course['kit'].xy(14, 0)
    x, z, yaw, curb, back = _site(land, busy, r.island_road, block,
                                  lambda x, z: abs(hypot(x - far[0], z - far[1]) - 120), 9.3)
    local=at(x,z,yaw)
    start=local(0,-15.6,0)[::2]
    track=LineString([start,nearest_points(Point(start),r.island_road.buffer(9.3).exterior)[1]])
    walk=[_pt(local(*pt,0)[::2]) for pt in [(7,-5.5),(7,-10),(0,-10)]]
    walk.extend(_pt(q) for q in track.coords)
    k = greenkeeper(m,x,z,yaw,walk[-1],[walk])
    lane(m, track, 4.5, GRAVEL, 48, 0.22)
    busy = busy.union(k.rect(0, -4, 34, 26))
    # Halfway hut between the 2nd green and the 3rd tee.
    hx, hz = (2604 + 2617) / 2, (-2750 - 2756) / 2
    best = None
    clear_of = unite_all([f.buffer(3) for h in course['holes'] for f in h['feats']] +
                         [h['line'].buffer(12) for h in course['holes']] +
                         [q.buffer(2) for q in course['paths']])
    for rad in (24, 30, 36, 42):
        for i in range(16):
            a = tau * i / 16
            q = Point(hx + rad * cos(a), hz + rad * sin(a))
            fp = q.buffer(5)
            if ground.buffer(-2).covers(fp) and not clear_of.intersects(fp):
                best = best or (q.x, q.y, a)
        if best:
            break
    if best:
        # Hatch (-v) faces the walk-off between green 2 and tee 3.
        turf_hut(m, best[0], best[1], best[2] - pi / 2, 'halfway hut, coffee hatch and WC', 'Nordic turf roof huts',
                 '2003', unite_all(course['paths']))
    # Lakeshore walk on the outer 28 m setback, with benches and two shelters.
    shore = r.a.lake.buffer(6).exterior.intersection(r.area(18).buffer(-3)).difference(r.channels.buffer(4))
    shore = [q for q in parts(shore) if q.length > 40]
    walked, shelters, last = 0, 0, -1e9
    for q in shore:
        lane(m, q, 2.4, GRAVEL, 48, 0.2)
        walked += q.length
        for t in np.arange(30, q.length - 10, 70):
            a, b = q.interpolate(t - 1), q.interpolate(t + 1)
            yaw = atan2(b.y - a.y, b.x - a.x)
            f = docks.Frame(m, *at(q.interpolate(t).x, q.interpolate(t).y, yaw)(0, 2.6, 0)[::2], yaw)
            y = m.ground(*f.xy(0, 0)) + 0.2
            for u in (-0.8, 0.8):
                f.box(u, 0, y - 0.1, 0.1, 0.42, 0.55, '3b3d3d', 33, 2)
            f.box(0, 0, y + 0.42, 1.9, 0.42, 0.05, '9b7652', 43, 2)
            f.box(0, -0.2, y + 0.47, 1.9, 0.05, 0.4, '9b7652', 43, 2)
        walkway = q.buffer(2.2)
        for t in np.arange(20, q.length - 20, 9):
            if shelters >= 2 or (shelters and t < last + 160):
                continue
            a, b = q.interpolate(t - 1), q.interpolate(t + 1)
            yaw = atan2(b.y - a.y, b.x - a.x)
            c = q.interpolate(t)
            for off in (5.5, 7, 9, -5.5):
                hx, hz = at(c.x, c.y, yaw)(0, off, 0)[::2]
                fp = Point(hx, hz).buffer(3.6)
                if (r.a.lake.buffer(2).intersects(fp) or busy.intersects(fp) or walkway.intersects(fp)
                        or not r.area(18).buffer(-2).covers(fp) or m.range(fp)[0] < 20):
                    continue
                # Open side and fire ring face the water.
                w = nearest_points(Point(hx, hz), r.a.lake)[1]
                turf_hut(m, hx, hz, atan2(w.x - hx, -(w.y - hz)), 'gapahuk lean-to shelter with fire ring',
                         'DNT / municipal gapahuk', '2015', q, shelter=True)
                busy = busy.union(fp.buffer(3))
                shelters += 1
                last = t
                break
    print('island shore walk', round(walked), 'm, halfway hut', bool(best), 'shelters', shelters)
    # Keep the footbridge over the western arm.
    pt = r.westarm.interpolate(0.41, normalized=True)
    rows = tr.frame(m, LineString([(pt.x - 41, pt.y), (pt.x + 41, pt.y)]), 4,
                    lambda x, z, t, L: 22.54 + 1.65 * sin(pi * t / L))
    tr.deck(m, rows, 5, posts=0)
    tr.strip(m, rows, -2.5, 2.5, 'b9ae9b', 46)
    # Follow the public 18 m greenway around the neighbouring parcel.
    belt = r.a.lake.buffer(18).exterior
    west = nearest_points(Point(1930, -2770), belt)[1]
    east = nearest_points(Point(2305, -2790), belt)[1]
    club = course['kit']
    branch = r.curve([club.xy(-5.5, 13.3), club.xy(-5.5, 15.5), (2333,-2599),
                      (2306,-2614), (2302,-2656), (2306,-2712), (2303,-2760), east.coords[0]])
    approach = r.curve([(pt.x+41, pt.y), (1895,-2675), (1903,-2716), west.coords[0]])
    link = r.curve([east.coords[0], (2325,-2792), shore[0].coords[0]])
    for path, reverse in ((approach, False), (branch, False), (link, True)):
        def level(x, z, t, length):
            d = t if reverse else length-t
            y = m.ground(x,z)+.26
            return 21.84 + (y-21.84)*min(1, max(0, (d-2.7)/12))
        walk = tr.frame(m, path, 1.5, level)
        tr.strip(m, walk, -1.4, 1.4, GRAVEL, 46)
    for path in (branch, approach):
        a, b = path.interpolate(10), path.interpolate(12)
        f = docks.Frame(m, a.x, a.y, atan2(b.y-a.y, b.x-a.x))
        y = m.ground(*f.xy(0, 2.1))
        f.box(0, 2.1, y, .14, .14, 2.1, '795334', 43, 1)
        for u, h in ((.28, 1.8), (-.28, 1.52)):
            f.box(u, 2.1, y+h, .85, .18, .21, '325445', 33, 1)
            f.box(u*2, 2.1, y+h+.05, .18, .19, .11, WHITE, 33, 1)
    clear = unite_all([q.buffer(3) for q in [approach, branch, link, *shore, track]] +
                      [k.rect(0,-4,36,30)])
    m.trees = [t for t in m.trees if not clear.contains(Point(t[0],t[2]))]
    return course
