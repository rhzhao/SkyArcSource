"""Kovik 150 sports park: note 13 sand, the indoor arena, the football stadium and
the eight 148 tennis courts with their walks, sculptures and planting.

sports(m, revision) replaces revision147.sports and revision148.tennis. Plans keep
the 146/147 survey footprints (indoor ellipse, outdoor rounded rectangle, pitch),
the 148 court cells and the 147/148 walks, sculptures and flower beds.

Arena prototype: Hartwall Arena, Helsinki 1997 (oval bowl, raked upper tier carried
over a glazed concourse) with the vertical timber fins of Jordal Amfi, Oslo 2020.
Stadium prototype: Aspmyra, Bodø and Brann Stadion, Bergen (four separate stands,
open corners with floodlight masts, cantilever roofs on rear masts).
"""
import random
from math import acos, copysign

from shapely.affinity import affine_transform
from shapely.ops import nearest_points, substring, unary_union

from mesh import *
import revision148 as r

p = r.prev
tr = r.tr
docks = r.docks
# The 150 registration replaces this with the new street builder.
road = p.road

SPORTS = r.P["sports"]
INDOOR = G(SPORTS["indoor"])
OUTDOOR = G(SPORTS["outdoor"])
PITCH = G(SPORTS["pitch"])
SAND = "dbbe8d"
SNOW = "f2ede2"
WHITE = "e9ecea"
CONCRETE = "cfc8bb"
DARK = "1c2226"
GLASS = "3d5a66"
ZINC = "3e4b52"
STEEL = "5d6a70"
IRON = "36434a"
LAMP = "ffe1a1"
LARCH = ["b67547", "c58a5d", "a8693f"]
PAVE = "c9c1b2"
UP = (0.0, 1.0, 0.0)
DOWN = (0.0, -1.0, 0.0)

# 147 leisure walks between the venues and the surrounding streets.
WALKS = [
    [(1821, -3743), (1814, -3770)],
    [(1864, -3582), (1819, -3530)],
    [(1941, -3690), (1981, -3722)],
    [(1789, -3501), (1793, -3531)],
    [(1771, -3358), (1762, -3282), (1756, -3238)],
]


# ---------------------------------------------------------------- primitives


def _normal(q):
    if len(q) == 4:
        b = [q[2][k] - q[0][k] for k in range(3)]
        c = [q[3][k] - q[1][k] for k in range(3)]
    else:
        b = [q[1][k] - q[0][k] for k in range(3)]
        c = [q[2][k] - q[0][k] for k in range(3)]
    return (b[1] * c[2] - b[2] * c[1], b[2] * c[0] - b[0] * c[2], b[0] * c[1] - b[1] * c[0])


def F(m, q, col, mat=0, lod=0, want=None, both=False):
    """One face, wound so that it faces `want`. `both` adds the back face for thin parts."""
    q = [(float(a), float(b), float(c)) for a, b, c in q]
    if want is not None:
        n = _normal(q)
        if n[0] * want[0] + n[1] * want[1] + n[2] * want[2] < 0:
            q = q[::-1]
    m.face(q, col, mat, lod)
    if both:
        m.face(q[::-1], col, mat, lod)


def sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def neg(a):
    return (-a[0], -a[1], -a[2])


def rod(m, a, b, w, col, mat=33, lod=1, cap=False):
    """Square member of side w between two points, at any inclination."""
    d = np.subtract(b, a, dtype=float)
    n = np.linalg.norm(d)
    if n < 1e-3:
        return
    d /= n
    ref = np.array([0.0, 1.0, 0.0]) if abs(d[1]) < 0.9 else np.array([1.0, 0.0, 0.0])
    e1 = np.cross(d, ref)
    e1 /= np.linalg.norm(e1)
    e2 = np.cross(d, e1)
    h = w / 2
    ring = [(e1 + e2) * h, (e2 - e1) * h, (-e1 - e2) * h, (e1 - e2) * h]
    A = [tuple(np.add(a, o)) for o in ring]
    B = [tuple(np.add(b, o)) for o in ring]
    for i in range(4):
        j = (i + 1) % 4
        F(m, [A[i], B[i], B[j], A[j]], col, mat, lod, tuple(ring[i] + ring[j]))
    if cap:
        F(m, A, col, mat, lod, tuple(-d))
        F(m, B, col, mat, lod, tuple(d))


class Rig:
    """Local plan frame: u along yaw, v across, heights relative to y."""

    def __init__(self, x, z, yaw, y=0.0):
        self.x, self.z, self.yaw, self.y = x, z, yaw, y
        self.c, self.s = cos(yaw), sin(yaw)

    def p(self, u, v, h=0.0):
        return (self.x + self.c * u - self.s * v, self.y + h, self.z + self.s * u + self.c * v)

    def d(self, u, v, h=0.0):
        return (self.c * u - self.s * v, h, self.s * u + self.c * v)

    def xz(self, u, v):
        q = self.p(u, v)
        return q[0], q[2]

    def uv(self, x, z):
        dx, dz = x - self.x, z - self.z
        return self.c * dx + self.s * dz, -self.s * dx + self.c * dz

    def world(self, g):
        return affine_transform(g, [self.c, -self.s, self.s, self.c, self.x, self.z])


class Side:
    """A stand's frame: a along the touchline, b outward from the pitch centre."""

    def __init__(self, rig, ou, ov):
        self.r, self.ou, self.ov = rig, ou, ov
        self.lu, self.lv = -ov, ou

    def p(self, a, b, h=0.0):
        return self.r.p(a * self.lu + b * self.ou, a * self.lv + b * self.ov, h)

    def d(self, a, b, h=0.0):
        return self.r.d(a * self.lu + b * self.ou, a * self.lv + b * self.ov, h)

    def xz(self, a, b):
        q = self.p(a, b)
        return q[0], q[2]

    def poly(self, a0, a1, b0, b1):
        return Polygon([self.xz(a0, b0), self.xz(a1, b0), self.xz(a1, b1), self.xz(a0, b1)])


def cuboid(m, P, a0, a1, b0, b1, h0, h1, col, mat=0, lod=0, top=None, bottom=False, sides=(1, 1, 1, 1)):
    """Axis-aligned box in any frame with p(a, b, h) and d(a, b, h)."""
    c = [P.p(a0, b0, h0), P.p(a1, b0, h0), P.p(a1, b1, h0), P.p(a0, b1, h0)]
    t = [P.p(a0, b0, h1), P.p(a1, b0, h1), P.p(a1, b1, h1), P.p(a0, b1, h1)]
    walls = [(0, 1, P.d(0, -1)), (1, 2, P.d(1, 0)), (2, 3, P.d(0, 1)), (3, 0, P.d(-1, 0))]
    for (i, j, want), keep in zip(walls, sides):
        if keep:
            F(m, [c[i], c[j], t[j], t[i]], col, mat, lod, want)
    F(m, t, top or col, mat if top is None else 0, lod, UP)
    if bottom:
        F(m, c, col, mat, lod, DOWN)


def quad(m, P, pts, col, mat=0, lod=0, want=None, both=False):
    F(m, [P.p(*q) for q in pts], col, mat, lod, want, both)


def peak(m, g, step=4.0):
    """Highest sampled terrain under a plan, including its outline."""
    x0, z0, x1, z1 = g.bounds
    xs, zs = np.meshgrid(np.arange(x0, x1 + step, step), np.arange(z0, z1 + step, step))
    inside = sh.contains_xy(g, xs, zs)
    levels = [m.ground(a, b) for a, b in zip(xs[inside], zs[inside])]
    levels += [m.ground(*q) for q in contour(g)]
    return max(levels)


def drape(m, g, yfun, col, mat=46, lod=0, cell=4.0):
    """Paving cut along the terrain's own 16 m triangles, so it never dips below the ground."""
    x0, z0, x1, z1 = g.bounds
    n = int(16 / cell)
    for px in range(int(x0 // 16) * 16, int(x1) + 1, 16):
        for pz in range(int(z0 // 16) * 16, int(z1) + 1, 16):
            if not g.intersects(sh.box(px, pz, px + 16, pz + 16)):
                continue
            for half in (
                Polygon([(px, pz), (px, pz + 16), (px + 16, pz)]),
                Polygon([(px + 16, pz + 16), (px, pz + 16), (px + 16, pz)]),
            ):
                part = g.intersection(half)
                if part.area < 1e-3:
                    continue
                for i in range(n):
                    for j in range(n):
                        piece = part.intersection(
                            sh.box(px + i * cell, pz + j * cell, px + (i + 1) * cell, pz + (j + 1) * cell)
                        )
                        for q in parts(piece):
                            if q.geom_type == "Polygon" and q.area > 1e-3:
                                m.plane(q, yfun, col, mat, lod)


def ramp(m, foot, level, run=14.0, lift=0.14):
    """Plaza height: level at the building line, easing down to the terrain over `run` metres."""
    sh.prepare(foot)

    def y(x, z):
        g = m.ground(x, z) + lift
        d = foot.distance(Point(x, z))
        return g + max(0.0, level - g) * max(0.0, 1 - d / run)

    return y


def tree(m, rng, x, z, y, h):
    # Same record as Mesh.tree, from the site's own generator.
    m.trees.append(
        (x, y - 0.07 * h, z, h, h * rng.uniform(0.23, 0.4), rng.uniform(0.44, 0.91),
         rng.choice([3, 7, 10, 11, 12, 14, 15, 17, 19, 22, 23]), rng.random() * tau, rng.uniform(0.65, 1.0))
    )


def planter(m, x, z, y, yaw, rng, trees=True):
    # Granite planter on the plaza: kerb, soil, bulbs, and a birch or rowan.
    m.box(x, z, y - 0.3, 9.6, 3.2, 0.88, "a09485", 48, yaw)
    m.box(x, z, y + 0.58, 9.0, 2.6, 0.06, "496339", 0, yaw, 1)
    q = at(x, z, yaw)
    for k in range(-3, 4):
        a, _, b = q(k * 1.15, 0.6 * (-1) ** k, 0)
        m.cyl(a, b, y + 0.6, 0.55, 0.36, ["e1b850", "bd5145", "aa788f"][k % 3], lod=2, n=6)
    for s in (-1, 1):
        a, _, b = q(0, s * 2.3, 0)
        m.box(a, b, y, 7.2, 0.62, 0.45, "8a6a4d", 0, yaw, 2)
    if trees:
        for k in (-3, 3):
            a, _, b = q(k, 0, 0)
            tree(m, rng, a, b, y + 0.58, rng.uniform(7.5, 10.5))


# ---------------------------------------------------------------- arena


def arena(m, choose, record):
    g = INDOOR
    x0, z0, _, _, yaw = basis(g)
    R = Rig(x0, z0, yaw)
    plan = [R.uv(*q) for q in contour(g)]
    B = max(abs(u) for u, v in plan)
    A = max(abs(v) for u, v in plan)
    # The survey outline is the ellipse itself; every ring below is an inset of it.
    assert max(abs((u / B) ** 2 + (v / A) ** 2 - 1) for u, v in plan) < 0.03
    y0 = peak(m, g) + 0.15
    R.y = y0
    lo = m.range(g.buffer(20))[0] - y0
    N = 96
    T = [tau * i / N for i in range(N + 1)]

    def E(o, h, t):
        return R.p((B - o) * cos(t), (A - o) * sin(t), h)

    def out(t):
        n = (A * cos(t), B * sin(t))
        k = hypot(*n)
        return R.d(n[0] / k, n[1] / k)

    def tan_(t):
        return R.d(-B * sin(t), A * cos(t))

    def speed(t):
        return hypot(B * sin(t), A * cos(t))

    def angle(x, z):
        u, v = R.uv(x, z)
        return atan2(v / A, u / B) % tau

    def sector(x, z):
        return int(angle(x, z) / tau * N) % N

    ring = Polygon([E(0.3, 0, t)[::2] for t in T[:-1]])
    # The survey ellipse is hand-drawn to about half a metre; the fascia stays on it.
    assert g.buffer(0.6).covers(ring)

    # Entrances face the 147 walks; the west door meets the tennis promenade.
    kind = ["std"] * N
    doors = {
        "south": sector(1864, -3582),
        "north": sector(1821, -3743),
        "east": sector(1941, -3690),
        "west": sector(1700, -3650),
    }
    for c in doors.values():
        for k in range(c - 2, c + 3):
            kind[k % N] = "ent"
    dock = sector(1748, -3742)
    for k in range(dock - 2, dock + 2):
        assert kind[k % N] == "std", "dock overlaps an entrance"
        kind[k % N] = "dock"
    # Stair cores halfway between consecutive openings.
    marks = sorted(list(doors.values()) + [dock])
    for a, b in zip(marks, marks[1:] + [marks[0] + N]):
        c = (a + b) // 2
        for k in (c, c + 1):
            assert kind[k % N] == "std"
            kind[k % N] = "core"

    def os_(h):
        return 2.2 - 1.9 * (h - 10.4) / 13.8

    # Podium: event floor, foyers and colonnade on one level.
    m.prism(g, y0 + lo, y0, "b9b4aa", 48, "c3bdb1")

    def band(o0, h0, o1, h1, t0, t1, col, mat=0, lod=0, want=None):
        F(m, [E(o0, h0, t0), E(o0, h0, t1), E(o1, h1, t1), E(o1, h1, t0)], col, mat, lod, want)

    def return_wall(t, o0, o1, h0, h1, sign, col=CONCRETE):
        # Jamb where the facade line steps in or out; faces away from the opening.
        w = tan_(t)
        F(m, [E(o0, h0, t), E(o1, h0, t), E(o1, h1, t), E(o0, h1, t)], col, 0, 0, (w[0] * sign, 0, w[2] * sign))

    fin_count = 0
    for i in range(N):
        t0, t1 = T[i], T[i + 1]
        tc = (t0 + t1) / 2
        k = kind[i]
        prev_k, next_k = kind[i - 1], kind[(i + 1) % N]
        n = out(tc)
        if k == "std":
            # Two foyer storeys stepping out under the raked upper bowl.
            band(5, 0, 5, 4.8, t0, t1, GLASS, 32, 0, n)
            band(5, 4.8, 3.6, 4.8, t0, t1, "ddd6ca", 0, 0, DOWN)
            band(3.6, 4.8, 3.6, 5.4, t0, t1, CONCRETE, 0, 0, n)
            band(3.6, 5.4, 3.6, 9.6, t0, t1, GLASS, 32, 0, n)
            band(3.6, 9.6, 2.2, 9.6, t0, t1, "ddd6ca", 0, 0, DOWN)
            band(2.2, 9.6, 2.2, 10.4, t0, t1, CONCRETE, 0, 0, n)
            rod(m, E(4.98, 0, t0), E(4.98, 4.8, t0), 0.14, STEEL, 33, 1)
            rod(m, E(3.58, 5.4, t0), E(3.58, 9.6, t0), 0.14, STEEL, 33, 1)
            rod(m, E(4.96, 2.8, t0), E(4.96, 2.8, t1), 0.1, STEEL, 33, 2)
            rod(m, E(3.56, 7.5, t0), E(3.56, 7.5, t1), 0.1, STEEL, 33, 2)
            if i % 2 == 0:
                rod(m, E(4.3, 0, t0), E(2.6, 9.6, t0), 0.72, "d6cfc2", 0, 0)
            if i % 4 == 2:
                # Exit door pair with its own frame and transom.
                d = 1.25 / speed(tc)
                band(4.93, 0.02, 4.93, 2.5, tc - d, tc + d, "2e3a40", 0, 1, n)
                rod(m, E(4.9, 2.55, tc - d), E(4.9, 2.55, tc + d), 0.12, STEEL, 33, 2)
                rod(m, E(4.9, 0.0, tc), E(4.9, 2.5, tc), 0.08, STEEL, 33, 2)
            for side, other, t in ((-1, prev_k, t0), (1, next_k, t1)):
                if other == "dock":
                    return_wall(t, 1.0, 5, 0, 4.8, -side)
                    return_wall(t, 1.0, 3.6, 4.8, 9.6, -side)
                    return_wall(t, 1.0, 2.2, 9.6, 10.4, -side)
        elif k == "ent":
            # Double-height glazed vestibule pulled out into the colonnade.
            band(1.4, 0, 1.4, 4.8, t0, t1, GLASS, 32, 0, n)
            band(1.4, 4.8, 1.4, 5.3, t0, t1, CONCRETE, 0, 0, n)
            band(1.4, 5.3, 1.4, 9.6, t0, t1, GLASS, 32, 0, n)
            band(1.4, 9.6, 1.4, 10.4, t0, t1, CONCRETE, 0, 0, n)
            band(1.4, 10.4, os_(10.4) + 1.0, 10.4, t0, t1, "ddd6ca", 0, 0, UP)
            for f in (0.0, 0.5):
                t = t0 + f * (t1 - t0)
                rod(m, E(1.36, 0, t), E(1.36, 9.6, t), 0.16, STEEL, 33, 1)
            for h in (2.7, 7.4):
                rod(m, E(1.34, h, t0), E(1.34, h, t1), 0.1, STEEL, 33, 2)
            d = 0.9 / speed(tc)
            for c in (t0 + 0.27 * (t1 - t0), t0 + 0.73 * (t1 - t0)):
                band(1.32, 0.02, 1.32, 2.45, c - d, c + d, "27333a", 0, 1, n)
                rod(m, E(1.3, 2.5, c - d), E(1.3, 2.5, c + d), 0.1, STEEL, 33, 2)
            # Portal: recessed upper-foyer curtain wall in a projecting concrete frame.
            band(os_(10.4) + 1.0, 10.4, os_(20.4) + 1.0, 20.4, t0, t1, "46646f", 32, 0, n)
            for f in (0.0, 0.5):
                t = t0 + f * (t1 - t0)
                rod(m, E(os_(10.4) + 0.95, 10.4, t), E(os_(20.4) + 0.95, 20.4, t), 0.14, STEEL, 33, 1)
            for h in (12.8, 15.2, 17.6):
                rod(m, E(os_(h) + 0.93, h, t0), E(os_(h) + 0.93, h, t1), 0.1, STEEL, 33, 2)
            band(os_(20.4) + 1.0, 20.4, os_(20.4) - 0.9, 20.4, t0, t1, "ddd6ca", 0, 0, DOWN)
            band(os_(20.4) - 0.9, 20.4, os_(21.6) - 0.9, 21.6, t0, t1, CONCRETE, 0, 0, n)
            band(os_(21.6) - 0.9, 21.6, os_(21.6), 21.6, t0, t1, CONCRETE, 0, 0, UP)
            for side, other, t in ((-1, prev_k, t0), (1, next_k, t1)):
                if other != "ent":
                    # Jambs of the ground vestibule and of the portal frame.
                    return_wall(t, 1.4, 5, 0, 4.8, side)
                    return_wall(t, 1.4, 3.6, 4.8, 9.6, side)
                    return_wall(t, 1.4, 2.2, 9.6, 10.4, side)
                    j = 0.7 / speed(t) * -side
                    w = tan_(t)
                    for h0, h1 in ((10.4, 20.4),):
                        F(m, [E(os_(h0) + 1.0, h0, t), E(os_(h0) - 0.9, h0, t), E(os_(h1) - 0.9, h1, t),
                              E(os_(h1) + 1.0, h1, t)], CONCRETE, 0, 0, (w[0] * side, 0, w[2] * side))
                        band(os_(h0) - 0.9, h0, os_(h1) - 0.9, h1, t, t + j, CONCRETE, 0, 0, n)
                        F(m, [E(os_(h0), h0, t + j), E(os_(h0) - 0.9, h0, t + j), E(os_(h1) - 0.9, h1, t + j),
                              E(os_(h1), h1, t + j)], CONCRETE, 0, 0, (-w[0] * side, 0, -w[2] * side))
        elif k == "dock":
            # Four level-access loading doors to the event floor.
            d = 2.1 / speed(tc)
            band(1.0, 0, 1.0, 10.4, t0, tc - d, "b9b3a8", 0, 0, n)
            band(1.0, 0, 1.0, 10.4, tc + d, t1, "b9b3a8", 0, 0, n)
            band(1.0, 4.6, 1.0, 10.4, tc - d, tc + d, "b9b3a8", 0, 0, n)
            band(1.35, 0, 1.35, 4.6, tc - d, tc + d, "9aa3a6", 0, 0, n)
            band(1.0, 4.6, 1.35, 4.6, tc - d, tc + d, "8d877d", 0, 1, DOWN)
            w = tan_(tc)
            for s in (-1, 1):
                t = tc + s * d
                F(m, [E(1.0, 0, t), E(1.35, 0, t), E(1.35, 4.6, t), E(1.0, 4.6, t)], "8d877d", 0, 1,
                  (-w[0] * s, 0, -w[2] * s))
                c = tc + s * 1.5 / speed(tc)
                F(m, [E(0.95, 0.9, c - 0.2 / speed(tc)), E(0.95, 0.9, c + 0.2 / speed(tc)),
                      E(0.95, 1.4, c + 0.2 / speed(tc)), E(0.95, 1.4, c - 0.2 / speed(tc))], DARK, 0, 2, n)
            for h in np.arange(0.5, 4.6, 0.55):
                rod(m, E(1.32, h, tc - d), E(1.32, h, tc + d), 0.06, "b7bfc2", 33, 3)
            # Plant intake louvres above the doors.
            band(0.95, 6.2, 0.95, 9.2, t0 + 0.1 * (t1 - t0), t1 - 0.1 * (t1 - t0), "59666b", 33, 0, n)
            for h in np.arange(6.4, 9.2, 0.4):
                rod(m, E(0.9, h, t0 + 0.1 * (t1 - t0)), E(0.9, h, t1 - 0.1 * (t1 - t0)), 0.07, "8b979b", 33, 3)
            band(1.0, 10.4, 2.2, 10.4, t0, t1, "ddd6ca", 0, 0, UP)
            # Steel dock canopy on raking hangers.
            band(1.0, 5.3, -4.5, 5.3, t0, t1, "7a868b", 33, 0, UP)
            band(1.0, 5.0, -4.5, 5.0, t0, t1, "c9cfcf", 33, 0, DOWN)
            band(-4.5, 5.0, -4.5, 5.3, t0, t1, "7a868b", 33, 0, n)
            rod(m, E(-4.2, 5.3, tc), E(1.0, 8.6, tc), 0.14, STEEL, 33, 1)
            band(-4.4, 4.98, -4.4, 4.98, t0, t1, LAMP, 47, 2, DOWN)
            for side, other, t in ((-1, prev_k, t0), (1, next_k, t1)):
                if other != "dock":
                    w = tan_(t)
                    F(m, [E(1.0, 5.0, t), E(-4.5, 5.0, t), E(-4.5, 5.3, t), E(1.0, 5.3, t)], "7a868b", 33, 1,
                      (w[0] * side, 0, w[2] * side))
        elif k == "core":
            # Board-marked stair tower with staggered landing slots; rises above the eaves.
            d = 0.45 / speed(tc)
            band(0.5, 0, 0.5, 27.6, t0, tc - d, "c9c2b5", 0, 0, n)
            band(0.5, 0, 0.5, 27.6, tc + d, t1, "c9c2b5", 0, 0, n)
            off = 0 if i % 2 else 2.4
            hs = [0] + [h for k2 in range(5) for h in (1.2 + off + 4.8 * k2, 3.6 + off + 4.8 * k2)] + [27.6]
            for a, b in zip(hs[::2], hs[1::2]):
                band(0.5, a, 0.5, b, tc - d, tc + d, "c9c2b5", 0, 0, n)
            for a, b in zip(hs[1::2], hs[2::2]):
                if b - a > 0.1:
                    band(0.85, a, 0.85, b, tc - d, tc + d, GLASS, 32, 1, n)
                    band(0.5, a, 0.85, a, tc - d, tc + d, "b3ac9f", 0, 2, UP)
                    band(0.5, b, 0.85, b, tc - d, tc + d, "b3ac9f", 0, 2, DOWN)
                    w = tan_(tc)
                    for s in (-1, 1):
                        F(m, [E(0.5, a, tc + s * d), E(0.85, a, tc + s * d), E(0.85, b, tc + s * d),
                              E(0.5, b, tc + s * d)], "b3ac9f", 0, 2, (-w[0] * s, 0, -w[2] * s))
            band(0.5, 27.6, 7.0, 27.6, t0, t1, "aaa398", 0, 0, UP)
            band(7.0, 25.0, 7.0, 27.6, t0, t1, "c9c2b5", 0, 0, neg(n))
            rod(m, E(0.7, 28.6, t0), E(0.7, 28.6, t1), 0.06, STEEL, 33, 3)
            for side, other, t in ((-1, prev_k, t0), (1, next_k, t1)):
                if other != "core":
                    return_wall(t, 0.5, 7.0, 0, 27.6, side, "c9c2b5")
            if prev_k != "core":
                c = (t0 + t1) / 2
                hx = E(3.6, 27.6, c)
                oc = out(c)
                m.box(hx[0], hx[2], hx[1], 2.4, 2.0, 1.1, "8c949a", 33, atan2(oc[2], oc[0]), 2)
        # Upper bowl shell: zinc backing, recessed concourse glazing, larch fins.
        if k in ("std", "dock", "ent"):
            spans = [(21.6, 24.2)] if k == "ent" else [(10.4, 14.4), (16.4, 24.2)]
            for a, b in spans:
                band(os_(a), a, os_(b), b, t0, t1, ZINC, 33, 0, n)
            if k != "ent":
                band(os_(14.4) + 0.4, 14.4, os_(16.4) + 0.4, 16.4, t0, t1, GLASS, 32, 0, n)
                band(os_(14.4), 14.4, os_(14.4) + 0.4, 14.4, t0, t1, "c4c9c7", 33, 1, UP)
                band(os_(16.4), 16.4, os_(16.4) + 0.4, 16.4, t0, t1, "c4c9c7", 33, 1, DOWN)
                rod(m, E(os_(14.4) + 0.35, 14.4, t0), E(os_(16.4) + 0.35, 16.4, t0), 0.1, STEEL, 33, 2)
            h0 = 21.6 if k == "ent" else 10.4
            for f in range(3):
                tf = t0 + (f + 0.5) / 3 * (t1 - t0)
                dt = 0.11 / speed(tf)
                col = LARCH[(i * 3 + f) % 3]
                a0, a1 = os_(h0), os_(24.2)
                w = tan_(tf)
                F(m, [E(a0 - 0.55, h0, tf - dt), E(a0 - 0.55, h0, tf + dt), E(a1 - 0.55, 24.2, tf + dt),
                      E(a1 - 0.55, 24.2, tf - dt)], col, 0, 0, out(tf))
                for s in (-1, 1):
                    F(m, [E(a0, h0, tf + s * dt), E(a0 - 0.55, h0, tf + s * dt), E(a1 - 0.55, 24.2, tf + s * dt),
                          E(a1, 24.2, tf + s * dt)], "8f5a37", 0, 1, (w[0] * s, 0, w[2] * s))
                if k == "std":
                    F(m, [E(a0, h0, tf - dt), E(a0, h0, tf + dt), E(a0 - 0.55, h0, tf + dt), E(a0 - 0.55, h0, tf - dt)],
                      "7d4f31", 0, 2, DOWN)
                fin_count += 1
        # Eaves: aluminium fascia, coping and inner gutter wall; the cores rise through.
        if k == "core":
            continue
        band(0.3, 24.2, 0.3, 25.8, t0, t1, "c6cccb", 33, 0, n)
        band(0.3, 25.8, 1.4, 25.8, t0, t1, "dfe3e1", 33, 0, UP)
        band(1.4, 25.8, 1.4, 25.4, t0, t1, "9aa4a6", 33, 1, neg(n))

    # Roof: double-curved standing seam over radial trusses, oval glass lantern.
    radii = [0.95, 0.88, 0.8, 0.7, 0.6, 0.5, 0.42, 0.36]

    def ry(rr):
        return 25.4 + 11.0 * (0.97 - rr * rr) / (0.97 - 0.1296)

    def D(rr, t, lift=0.0):
        return R.p(B * rr * cos(t), A * rr * sin(t), ry(rr) + lift)

    rings = [[E(1.4, 25.4, t) for t in T]] + [[D(rr, t) for t in T] for rr in radii]
    for a, b in zip(rings, rings[1:]):
        for i in range(N):
            F(m, [a[i], a[i + 1], b[i + 1], b[i]], ["a9b4b6", "a3afb2"][(i // 2) % 2], 33, 0, UP)
    for i in range(0, N, 2):
        for a, b in zip(rings, rings[1:]):
            rod(m, sub(a[i], (0, -0.06, 0)), sub(b[i], (0, -0.06, 0)), 0.07, "cfd6d6", 33, 3)
    for i in range(0, N, 6):
        for a, b in zip(rings, rings[1:]):
            rod(m, sub(a[i], (0, -0.24, 0)), sub(b[i], (0, -0.24, 0)), 0.42, "d8dedc", 33, 1)
    for i in range(N):
        rod(m, D(0.95, T[i], 0.3), D(0.95, T[i + 1], 0.3), 0.08, STEEL, 33, 2)
    # Lantern: glazed upstand and a ribbed glass cap over the event floor.
    up = [D(0.36, t, 1.6) for t in T]
    caps = [up, [D(0.26, t, 1.6 + 1.4 - ry(0.26) + ry(0.36)) for t in T],
            [D(0.14, t, 1.6 + 2.2 - ry(0.14) + ry(0.36)) for t in T]]
    top = R.p(0, 0, ry(0.36) + 4.1)
    for i in range(N):
        t0, t1 = T[i], T[i + 1]
        F(m, [rings[-1][i], rings[-1][i + 1], up[i + 1], up[i]], "6f9aa6", 32, 0, out((t0 + t1) / 2))
        for a, b in zip(caps, caps[1:]):
            F(m, [a[i], a[i + 1], b[i + 1], b[i]], "7ba3ad", 32, 0, UP)
        F(m, [caps[-1][i], caps[-1][i + 1], top], "86acb5", 32, 0, UP)
        if i % 4 == 0:
            rod(m, rings[-1][i], up[i], 0.16, WHITE, 33, 1)
            for a, b in zip(caps, caps[1:]):
                rod(m, a[i], b[i], 0.18, WHITE, 33, 1)
            rod(m, caps[-1][i], top, 0.16, WHITE, 33, 1)
    for i in range(N):
        rod(m, up[i], up[i + 1], 0.18, WHITE, 33, 1)
    # Roof walkways from the core hatches to the lantern, with stanchions.
    for t in (0.0, pi):
        steps = np.linspace(0.97, 0.38, 26)
        for a, b in zip(steps, steps[1:]):
            for s in (-0.45, 0.45):
                rod(m, D(a, t + s / (B * a), 0.25), D(b, t + s / (B * b), 0.25), 0.08, "8c949a", 33, 2)
            rod(m, D(a, t + 0.45 / (B * a), 1.25), D(b, t + 0.45 / (B * b), 1.25), 0.05, "e0c341", 33, 3)
        for a in steps[::2]:
            rod(m, D(a, t + 0.45 / (B * a), 0.1), D(a, t + 0.45 / (B * a), 1.25), 0.05, "e0c341", 33, 3)
    # Smoke vents ring, clear of the plant decks and walkways.
    for j in range(16):
        t = tau * (j + 0.5) / 16
        if abs(sin(t)) > 0.9 or abs(cos(t)) > 0.97:
            continue
        c = D(0.8, t)
        yawv = R.yaw + atan2(A * cos(t), -B * sin(t))
        m.box(c[0], c[2], c[1] - 0.3, 2.8, 1.8, 0.85, "c2c8c8", 33, yawv, 1, roof="6f9aa6")
    # Two acoustic-screened plant decks over the arena's long ends.
    for s in (-1, 1):
        P = Rig(*R.xz(0, s * A * 0.66), yaw)
        P.y = y0 + ry(0.58) + 1.4
        cuboid(m, P, -13, 13, -7.5, 7.5, -0.35, 0, "6e777b", 33, 0, "7d878a", bottom=True)
        for a in (-12, -4, 4, 12):
            for b in (-6.5, 6.5):
                wx, wz = P.xz(a, b)
                foot = R.uv(wx, wz)
                rr = hypot(foot[0] / B, foot[1] / A)
                rod(m, P.p(a, b, -0.35), (wx, y0 + ry(rr) - 0.1, wz), 0.32, "6e777b", 33, 1)
        for a, w, col in ((-8, 7, "b9bfc0"), (0.5, 6, "c7cccc"), (8.5, 6, "b0b7b8")):
            cuboid(m, P, a - w / 2, a + w / 2, -3.4, 1.4, 0, 2.8, col, 33, 1, "9aa3a5")
        for a in (-8, 0.5, 8.5):
            x, yy, z = P.p(a, 3.4, 0)
            m.cyl(x, z, yy, 1.05, 1.6, "8d979a", 33, 1, 12)
            m.cyl(x, z, yy + 1.6, 0.9, 0.12, DARK, 0, 2, 12)
            rod(m, P.p(a, -3.4, 1.4), P.p(a, -6.0, -0.8), 0.9, "a5adb0", 33, 1)
        for a0, b0, a1, b1 in ((-13, -7.5, 13, -7.5), (13, -7.5, 13, 7.5), (13, 7.5, -13, 7.5), (-13, 7.5, -13, -7.5)):
            dirn = P.d(b1 - b0, a0 - a1)
            quad(m, P, [(a0, b0, 0), (a1, b1, 0), (a1, b1, 2.4), (a0, b0, 2.4)], "7f8a8e", 33, 1, dirn)
            quad(m, P, [(a0, b0, 0), (a1, b1, 0), (a1, b1, 2.4), (a0, b0, 2.4)], "6c777b", 33, 1, neg(dirn))
            L = hypot(a1 - a0, b1 - b0)
            for h in np.arange(0.3, 2.4, 0.3):
                q0, q1 = P.p(a0, b0, h), P.p(a1, b1, h)
                rod(m, sub(q0, neg(tuple(0.08 * c for c in dirn))), sub(q1, neg(tuple(0.08 * c for c in dirn))),
                    0.05, "a2adb0", 33, 3)

    # Interior bowl, seen through the lantern: rink, two tiers, vomitories, scoreboard.
    fa, fb = 38.0, 22.0

    def W(e, h, t):
        return R.p((fb + e) * cos(t), (fa + e) * sin(t), h)

    rink = sh.box(-15, -30, 15, 30).buffer(-8.5).buffer(8.5)
    Rw = R.world
    ice = Rw(rink)
    m.plane(ice, y0 + 0.06, "eef4f6", 0, 1)
    for v, col, w in ((0, "c33c3c", 0.3), (-10.7, "2f5fa6", 0.3), (10.7, "2f5fa6", 0.3), (-26, "c33c3c", 0.05),
                      (26, "c33c3c", 0.05)):
        m.plane(Rw(sh.box(-14.6, v - w / 2, 14.6, v + w / 2)), y0 + 0.08, col, 0, 2)
    boards = list(rink.exterior.coords)
    for (a, b), (c, d) in zip(boards, boards[1:]):
        qa, qb = R.p(a, b, 0.06), R.p(c, d, 0.06)
        F(m, [qa, qb, sub(qb, (0, -1.1, 0)), sub(qa, (0, -1.1, 0))], WHITE, 0, 1, None, True)
        F(m, [sub(qa, (0, -1.1, 0)), sub(qb, (0, -1.1, 0)), sub(qb, (0, -2.9, 0)), sub(qa, (0, -2.9, 0))],
          "9fb7bd", 32, 2, None, True)
    for s in (-1, 1):
        cuboid(m, R, 15.6, 17.2, s * 3 - 3, s * 3 + 3, 0, 1.0, "2c3a4a", 0, 2)
    rows1 = [(1.5 + 0.9 * j, 1.2 + 0.42 * j) for j in range(21)]
    rows2 = [(21.4 + 0.85 * j, 11.2 + 0.52 * j) for j in range(25)]
    for i in range(N):
        t0, t1 = T[i], T[i + 1]
        aisle = i % 6 == 0
        vom = i % 12 == 6
        inward = neg(out((t0 + t1) / 2))
        F(m, [W(1.5, 0, t0), W(1.5, 0, t1), W(1.5, 1.2, t1), W(1.5, 1.2, t0)], "3a4652", 0, 1, inward)
        for rows, palette in ((rows1, ["2f5f86", "2a5478"]), (rows2, ["3a6f8f", "2f5f86"])):
            for j, ((e, h), (e2, h2)) in enumerate(zip(rows, rows[1:])):
                col = "a8a296" if aisle else palette[(i // 3 + j // 4) % 2]
                if vom and rows is rows1 and 6 <= j <= 11:
                    col = DARK
                F(m, [W(e, h, t0), W(e, h, t1), W(e2, h, t1), W(e2, h, t0)], col, 0, 1, UP)
                F(m, [W(e2, h, t0), W(e2, h, t1), W(e2, h2, t1), W(e2, h2, t0)],
                  "7f7a70" if aisle else "1e3346", 0, 1, inward)
        F(m, [W(19.5, 9.6, t0), W(19.5, 9.6, t1), W(21.4, 9.6, t1), W(21.4, 9.6, t0)], "8f8a80", 0, 1, UP)
        F(m, [W(21.4, 9.6, t0), W(21.4, 9.6, t1), W(21.4, 11.2, t1), W(21.4, 11.2, t0)], "4e6a78", 32, 1, inward)
        F(m, [W(41.8, 23.7, t0), W(41.8, 23.7, t1), W(41.8, 27.0, t1), W(41.8, 27.0, t0)], "5b646a", 0, 1, inward)
        rod(m, W(1.45, 2.2, t0), W(1.45, 2.2, t1), 0.06, "c9d3d6", 33, 3)
        rod(m, W(12.0, 27.6, t0), W(12.0, 27.6, t1), 0.3, "4c565b", 33, 2)
    # Centre-hung video cube on four cables.
    cuboid(m, R, -5, 5, -6.5, 6.5, 15.5, 20.5, "1b2329", 0, 1, "39444a", bottom=True)
    cuboid(m, R, -5.05, 5.05, -6.55, 6.55, 15.2, 15.48, LAMP, 47, 2)
    for a, b in ((-4, -5.5), (4, -5.5), (4, 5.5), (-4, 5.5)):
        rod(m, R.p(a, b, 20.5), R.p(a * 1.3, b * 1.3, ry(0.2) - 0.5), 0.06, STEEL, 33, 3)

    # Plaza: level with the colonnade at the building line, easing out to the sand.
    walk_lines = [LineString(w) for w in (WALKS[:3] if getattr(m,'revision152',False) else WALKS)]
    apron = Polygon([E(1.0, 0, t)[::2] for t in np.linspace(T[dock - 2], T[dock + 2], 9)]
                    + [E(-26.0, 0, t)[::2] for t in np.linspace(T[dock + 3], T[dock - 3], 9)]).buffer(0).difference(g)
    plaza = g.buffer(17).difference(g).difference(apron)
    yp = ramp(m, g, y0)
    drape(m, plaza, yp, PAVE, 46, 0)
    drape(m, apron, yp, "55595b", 46, 0)
    # Loading apron: a trailer backed onto a door, screened yard plant.
    tq = T[dock - 1] + 0.5 * (T[1] - T[0])
    to = out(tq)
    tx, _, tz = E(-6.3, 0, tq)
    truck = at(tx, tz, atan2(to[2], to[0]) - pi / 2)
    yawt = atan2(to[2], to[0]) - pi / 2
    ty = yp(tx, tz)
    m.box(tx, tz, ty + 1.0, 2.5, 13.6, 3.0, "e5e3dc", 0, yawt, 1, "d6d4cc")
    a, _, b = truck(0, 9.4, 0)
    m.box(a, b, yp(a, b) + 0.9, 2.5, 2.3, 2.9, "2f5f86", 0, yawt, 1)
    for v in (-5.3, -4.0, 7.6, 9.9):
        for u in (-1.05, 1.05):
            a, _, b = truck(u, v, 0)
            m.box(a, b, yp(a, b), 0.34, 1.0, 1.0, DARK, 0, yawt, 2)
    for f, (w, d, h, col) in enumerate(((3.4, 2.4, 2.6, "7d8a7e"), (6.0, 2.5, 2.6, "566b5d"))):
        tf = T[dock + 2] + (f + 0.4) * 0.9 * (T[1] - T[0])
        of = out(tf)
        cx, _, cz = E(-5.0, 0, tf)
        m.box(cx, cz, yp(cx, cz) - 0.2, w, d, h + 0.2, col, 33, atan2(of[2], of[0]) + pi / 2, 1)
    # Kerbed service drive to the 148 west edge road.
    gate = E(-25.0, 0, T[dock])[::2]
    join = nearest_points(r.edge_road, Point(gate))[0]
    drive = LineString([gate, (join.x, join.y)])
    drive = substring(drive, 0, drive.length - 3.5)
    road(m, drive, 7)

    # Entrance canopies with columns, warm soffits and the club name board.
    def Tf(i):
        return tau * i / N

    for name, c in doors.items():
        ta, tb = Tf(c - 2), Tf(c + 3)
        for i in range(c - 2, c + 3):
            t0, t1 = Tf(i), Tf(i + 1)
            nn = out((t0 + t1) / 2)
            band(1.4, 5.3, -8.0, 5.3, t0, t1, "c2c8c8", 33, 0, UP)
            band(1.4, 4.85, -8.0, 4.85, t0, t1, "efe2c4", 0, 0, DOWN)
            band(-8.0, 4.85, -8.0, 5.3, t0, t1, WHITE, 33, 0, nn)
            band(-7.9, 4.82, -7.9, 4.82, t0, t1, LAMP, 47, 2, DOWN)
        for t, s in ((ta, -1), (tb, 1)):
            w = tan_(t)
            F(m, [E(1.4, 4.85, t), E(-8.0, 4.85, t), E(-8.0, 5.3, t), E(1.4, 5.3, t)], WHITE, 33, 0,
              (w[0] * s, 0, w[2] * s))
        for f in (0.22, 0.78):
            t = ta + f * (tb - ta)
            q = E(-7.2, 0, t)
            base = yp(q[0], q[2]) - 0.1
            m.cyl(q[0], q[2], base, 0.28, y0 + 4.83 - base, WHITE, 33, 0, 10)
        tm = (ta + tb) / 2
        q = E(-7.6, 5.3, tm)
        nq = out(tm)
        yawn = atan2(nq[2], nq[0]) + pi / 2
        m.box(q[0], q[2], q[1], 13, 0.35, 1.3, "b53a30", 0, yawn, 1)
        for k in range(-5, 6):
            a, _, b = at(q[0], q[2], yawn)(k * 1.05, 0.0, 0)
            m.box(a + nq[0] * 0.2, b + nq[2] * 0.2, q[1] + 0.3, 0.7, 0.08, 0.7, WHITE, 0, yawn, 2)
        # Bicycle hoops along the forecourt edge.
        for k in range(-3, 4):
            t = tm + k * 2.2 / speed(tm)
            a, _, b = E(-10.0, 0, t)
            m.box(a, b, yp(a, b), 0.12, 1.8, 0.85, STEEL, 33, yawn + pi / 2, 3)
    # North vestibule leaf, gap between adjacent bicycle hoops, then the
    # first point of the north walk after clipping to the plaza.
    c = doors["north"]
    tm = (T[c] + T[c + 1]) / 2
    leaf = T[c] + 0.73 * (T[c + 1] - T[c])
    north = walk_lines[0].difference(g.buffer(17).buffer(-0.5))
    access = [E(1.32, 0, leaf)[::2], E(-10, 0, tm + 1.1 / speed(tm))[::2], north.coords[0]]
    top_y = ry(0.36) + 4.1
    m.shell(g.buffer(-7), y0, y0 + 26, "c6b7a3", 4)
    m.shell(ring.buffer(-B * 0.4), y0 + 26, y0 + ry(0.36), "a9b4b6", 4)
    record(
        m, g,
        use="室内多功能体育馆：冰球、手球与演出，约 11,500 座",
        family=choose(m, g, ("arena-oval-flared-bowl",)),
        era="1997 年建成，2016 年改造",
        ref="Hartwall Arena（赫尔辛基 1997）椭圆碗形、上层看台悬挑于环廊；Jordal Amfi（奥斯陆 2020）木竖鳍；148 版地块原测椭圆",
        levels="场地与首层门厅 0 m、二层门厅 4.8 m、主环廊 9.6 m、上环廊窗带 14.4–16.4 m、檐口 25.8 m、采光顶 %.1f m" % top_y,
        bays="96 个约 6.1 m 径向结构跨，每两跨一根预制斜撑柱；下层 20 排、上层 24 排看台",
        materials="预制混凝土斜柱与楼板边、落叶松竖鳍、深灰锌板背板、立缝铝屋面、实体玻璃 32",
        entry="南北东西四个双层玻璃门厅对 147 步道与网球步道；西北四樘落地卸货门，服务车道接西侧边路",
        roof="双曲立缝屋面加 16 道主肋，椭圆玻璃采光顶，两端隔声设备平台，十二个排烟天窗，检修步道与雪挡",
        change="2016 年加入口门廊、上环廊玻璃带与卸货雨棚",
        exception="地标特许：椭圆平面严格沿用 146/147 测绘",
        door=access[0], curb=access[-1], access=access,
        height=top_y,
    )
    print("arena fins", fin_count, "entrances", doors, "dock", dock)
    clear = unary_union([Polygon([E(1.4, 0, t)[::2] for t in np.linspace(Tf(c - 3), Tf(c + 4), 8)]
                                 + [E(-13.0, 0, t)[::2] for t in np.linspace(Tf(c + 4), Tf(c - 3), 8)])
                         for c in doors.values()] + [apron.buffer(3)])
    return g.buffer(17).union(apron), walk_lines, drive, clear


# ---------------------------------------------------------------- stadium


def stand_rows(m, S, L, b0, rows, depth, rise, h0, base, palette, aisles=12.5, voms=(), vom_row=None, seats=True):
    """Seating deck stepping outward from b0; returns (b_end, h_top)."""
    blocks = max(2, round(2 * L / aisles))
    edges = np.linspace(-L, L, blocks + 1)
    out_ = S.d(0, 1)
    pitchward = neg(out_)
    quad(m, S, [(-L, b0, base), (L, b0, base), (L, b0, h0), (-L, b0, h0)], "4a5257", 0, 0, pitchward)
    rod(m, S.p(-L, b0 - 0.05, h0 + 1.0), S.p(L, b0 - 0.05, h0 + 1.0), 0.06, "c9d3d6", 33, 3)
    for i in range(rows):
        b, h = b0 + i * depth, h0 + i * rise
        for k in range(blocks):
            a0 = edges[k] + (0.6 if k else 0)
            a1 = edges[k + 1] - (0.6 if k < blocks - 1 else 0)
            col = palette[(k + i // 4) % len(palette)]
            vom = vom_row is not None and vom_row <= i < vom_row + 4 and any(a0 < v < a1 for v in voms)
            pieces = [(a0, a1)]
            if vom:
                v = next(v for v in voms if a0 < v < a1)
                pieces = [(a0, v - 1.4), (v + 1.4, a1)]
                hh = h0 + vom_row * rise
                quad(m, S, [(v - 1.4, b, hh), (v + 1.4, b, hh), (v + 1.4, b + depth, hh), (v - 1.4, b + depth, hh)],
                     DARK, 0, 1, UP)
            for c0, c1 in pieces:
                quad(m, S, [(c0, b, h), (c1, b, h), (c1, b + depth, h), (c0, b + depth, h)], "9a958a", 0, 0, UP)
                quad(m, S, [(c0, b + depth, h), (c1, b + depth, h), (c1, b + depth, h + rise), (c0, b + depth, h + rise)],
                     "8a857b", 0, 0, pitchward)
                if seats:
                    cuboid(m, S, c0 + 0.05, c1 - 0.05, b + 0.3, b + 0.72, h, h + 0.44, col, 0, 2)
        for k in range(1, blocks):
            # Aisle stairs: two goings per seat row.
            a0, a1 = edges[k] - 0.6, edges[k] + 0.6
            quad(m, S, [(a0, b, h), (a1, b, h), (a1, b + depth / 2, h), (a0, b + depth / 2, h)], "b4aea2", 0, 1, UP)
            quad(m, S, [(a0, b + depth / 2, h), (a1, b + depth / 2, h), (a1, b + depth / 2, h + rise / 2),
                        (a0, b + depth / 2, h + rise / 2)], "a19b8f", 0, 1, pitchward)
            quad(m, S, [(a0, b + depth / 2, h + rise / 2), (a1, b + depth / 2, h + rise / 2),
                        (a1, b + depth, h + rise / 2), (a0, b + depth, h + rise / 2)], "b4aea2", 0, 1, UP)
            quad(m, S, [(a0, b + depth, h + rise / 2), (a1, b + depth, h + rise / 2), (a1, b + depth, h + rise),
                        (a0, b + depth, h + rise)], "a19b8f", 0, 1, pitchward)
            if i % 3 == 0:
                rod(m, S.p(edges[k], b + 0.1, h + 0.1), S.p(edges[k], b + depth, h + 1.0), 0.05, "c9d3d6", 33, 3)
        # End walls follow the rake down to the ground.
        for s in (-1, 1):
            quad(m, S, [(s * L, b, base), (s * L, b + depth, base), (s * L, b + depth, h + rise), (s * L, b, h)],
                 "b8b1a4", 0, 0, S.d(s, 0))
    for v in voms:
        # Vomitory side walls and rails.
        if vom_row is None:
            continue
        bb, hh = b0 + vom_row * depth, h0 + vom_row * rise
        for s in (-1, 1):
            quad(m, S, [(v + s * 1.4, bb, hh), (v + s * 1.4, bb + 4 * depth, hh), (v + s * 1.4, bb + 4 * depth, hh + 4 * rise)],
                 "b8b1a4", 0, 1, S.d(-s, 0), True)
            quad(m, S, [(v - 1.4, bb + 4 * depth, hh), (v + 1.4, bb + 4 * depth, hh), (v + 1.4, bb + 4 * depth, hh + 4 * rise),
                        (v - 1.4, bb + 4 * depth, hh + 4 * rise)], "12171a", 0, 1, S.d(0, -1)) if s < 0 else None
            rod(m, S.p(v + s * 1.45, bb, hh + 1.1), S.p(v + s * 1.45, bb + 4 * depth, hh + 4 * rise + 1.1), 0.05,
                "c9d3d6", 33, 3)
    return b0 + rows * depth, h0 + rows * rise


def stand_roof(m, S, L, b_front, b_back, y_front, y_back, b_col, masts, col_top, base, tie=None, glass=3.5):
    """Cantilever roof on rear columns: sheeting, translucent leading edge, trusses, fascia."""
    def yy(b):
        return y_back + (y_front - y_back) * (b_back - b) / (b_back - b_front)

    bg = b_front + glass
    for a0, a1 in zip(np.linspace(-L, L, 9), np.linspace(-L, L, 9)[1:]):
        quad(m, S, [(a0, bg, yy(bg)), (a1, bg, yy(bg)), (a1, b_back, yy(b_back)), (a0, b_back, yy(b_back))],
             "c5ccce", 33, 0, UP)
        quad(m, S, [(a0, b_front, yy(b_front)), (a1, b_front, yy(b_front)), (a1, bg, yy(bg)), (a0, bg, yy(bg))],
             "9fc0c8", 32, 0, UP)
        quad(m, S, [(a0, b_front, yy(b_front) - 0.35), (a1, b_front, yy(b_front) - 0.35), (a1, b_back, yy(b_back) - 0.35),
                    (a0, b_back, yy(b_back) - 0.35)], "dfe2df", 33, 0, DOWN)
    quad(m, S, [(-L, b_front, yy(b_front) - 1.1), (L, b_front, yy(b_front) - 1.1), (L, b_front, yy(b_front) + 0.15),
                (-L, b_front, yy(b_front) + 0.15)], WHITE, 33, 0, S.d(0, -1))
    quad(m, S, [(-L, b_front, yy(b_front) - 1.1), (L, b_front, yy(b_front) - 1.1), (L, b_front + 0.4, yy(b_front) - 1.1),
                (-L, b_front + 0.4, yy(b_front) - 1.1)], WHITE, 33, 1, DOWN)
    quad(m, S, [(-L, b_back, yy(b_back) - 0.35), (L, b_back, yy(b_back) - 0.35), (L, b_back, yy(b_back) + 0.15),
                (-L, b_back, yy(b_back) + 0.15)], "aab2b3", 33, 0, S.d(0, 1))
    for s in (-1, 1):
        quad(m, S, [(s * L, b_front, yy(b_front) - 1.1), (s * L, b_back, yy(b_back) - 0.35),
                    (s * L, b_back, yy(b_back) + 0.15), (s * L, b_front, yy(b_front) + 0.15)], WHITE, 33, 0, S.d(s, 0))
    for a in np.linspace(-L + 1.2, L - 1.2, 5 * (len(masts) - 1) + 1):
        rod(m, S.p(a, b_front + 0.4, yy(b_front + 0.4) - 0.4), S.p(a, b_back, yy(b_back) - 0.4), 0.18, "c2c8c8", 33, 2)
    for a in masts:
        top = S.p(a, b_col, col_top)
        rod(m, S.p(a, b_col, base), top, 0.62, WHITE, 33, 0, True)
        bot_back = S.p(a, b_col, yy(b_col) - 2.8)
        bot_front = S.p(a, b_front + 0.6, yy(b_front) - 1.0)
        rod(m, bot_back, bot_front, 0.34, WHITE, 33, 1)
        rod(m, S.p(a, b_back, yy(b_back) - 0.4), S.p(a, b_front + 0.4, yy(b_front) - 0.4), 0.38, WHITE, 33, 1)
        n = 6
        for j in range(n):
            f0, f1 = j / n, (j + 1) / n
            bt = b_col + (b_front + 0.4 - b_col) * f1
            bb_ = b_col + (b_front + 0.6 - b_col) * f0
            rod(m, S.p(a, bb_, yy(bb_) - 2.8 + (1.8 * f0)), S.p(a, bt, yy(bt) - 0.4), 0.16, WHITE, 33, 2)
        if tie:
            for bt in tie:
                rod(m, top, S.p(a, bt, yy(bt) + 0.1), 0.12, "d5d9d6", 33, 1)


def punched(m, S, a0, a1, b, h0, h1, floors, bay, win, sill, head, wall, skip=(), glass=GLASS, out=1, lod=0):
    """A wall at b with real openings: piers, spandrels, reveals and recessed glass.
    skip holds (a0, a1, top) gaps left for an entrance or an abutting block."""
    want = S.d(0, out)
    inset = b - out * 0.3
    n = max(1, int((a1 - a0) / bay))
    step = (a1 - a0) / n
    openings = {}
    for f0, f1 in floors:
        w0, w1 = f0 + sill, f0 + head
        for k in range(n):
            c = a0 + (k + 0.5) * step
            if any(s0 - win / 2 <= c <= s1 + win / 2 and w0 < top for s0, s1, top in skip):
                continue
            openings.setdefault((w0, w1), []).append((c - win / 2, c + win / 2))
    levels = sorted({h0, h1, *[x for w in openings for x in w], *[t for _, _, t in skip if h0 < t < h1]})
    for lo_, hi_ in zip(levels, levels[1:]):
        mid = (lo_ + hi_) / 2
        holes = [(s0, s1) for s0, s1, top in skip if mid < top]
        for (w0, w1), ops in openings.items():
            if w0 <= mid <= w1:
                holes += ops
        prev = a0
        for l, rr in sorted(holes):
            if l > prev:
                quad(m, S, [(prev, b, lo_), (l, b, lo_), (l, b, hi_), (prev, b, hi_)], wall, 0, lod, want)
            prev = max(prev, rr)
        if prev < a1:
            quad(m, S, [(prev, b, lo_), (a1, b, lo_), (a1, b, hi_), (prev, b, hi_)], wall, 0, lod, want)
    for (w0, w1), ops in openings.items():
        for l, rr in ops:
            c = (l + rr) / 2
            quad(m, S, [(l, inset, w0), (rr, inset, w0), (rr, inset, w1), (l, inset, w1)], glass, 32, lod, want)
            quad(m, S, [(l, b, w0), (rr, b, w0), (rr, inset, w0), (l, inset, w0)], "bdb6a9", 0, 1, UP)
            quad(m, S, [(l, b, w1), (rr, b, w1), (rr, inset, w1), (l, inset, w1)], "a59e92", 0, 1, DOWN)
            quad(m, S, [(l, b, w0), (l, inset, w0), (l, inset, w1), (l, b, w1)], "b0a99c", 0, 1, S.d(1, 0))
            quad(m, S, [(rr, b, w0), (rr, inset, w0), (rr, inset, w1), (rr, b, w1)], "b0a99c", 0, 1, S.d(-1, 0))
            cuboid(m, S, l - 0.08, rr + 0.08, min(b, b + out * 0.12), max(b, b + out * 0.12), w0 - 0.12, w0, "d9d3c6", 0, 2)
            rod(m, S.p(c, inset + out * 0.04, w0), S.p(c, inset + out * 0.04, w1), 0.07, STEEL, 33, 2)


def stadium(m, choose, record):
    x0, z0, _, _, yaw = basis(PITCH)
    R = Rig(x0, z0, yaw)
    yS = peak(m, OUTDOOR) + 0.15
    R.y = yS
    lo = m.range(OUTDOOR.buffer(18))[0] - 0.55 - yS
    west = 1 if R.xz(40, 0)[0] < R.xz(-40, 0)[0] else -1
    north = 1 if R.xz(0, 60)[1] < R.xz(0, -60)[1] else -1
    main = Side(R, west, 0)
    east = Side(R, -west, 0)
    nend = Side(R, 0, north)
    send = Side(R, 0, -north)

    # Field: base, surround, mown stripes cut around the line marking.
    m.prism(OUTDOOR, yS + lo, yS, "8f8d84", 48, None, 0, False)
    lines = []
    W, Lh = 34.0, 52.5

    def seg(a, b):
        lines.append(LineString([a, b]).buffer(0.06, cap_style=2))

    for (a, b), (c, d) in pairs([(-W, -Lh), (W, -Lh), (W, Lh), (-W, Lh)]):
        seg((a, b), (c, d))
    seg((-W, 0), (W, 0))
    lines.append(Point(0, 0).buffer(9.21).difference(Point(0, 0).buffer(9.09)))
    lines.append(Point(0, 0).buffer(0.2))
    for s in (-1, 1):
        v = s * Lh
        for span, depth in ((20.16, 16.5), (9.16, 5.5)):
            seg((-span, v), (-span, v - s * depth))
            seg((span, v), (span, v - s * depth))
            seg((-span, v - s * depth), (span, v - s * depth))
        lines.append(Point(0, v - s * 11).buffer(0.2))
        arc = Point(0, v - s * 11).buffer(9.21).difference(Point(0, v - s * 11).buffer(9.09))
        lines.append(arc.intersection(sh.box(-10, min(v - s * 16.5, v - s * 21), 10, max(v - s * 16.5, v - s * 21))))
        for u in (-W, W):
            lines.append(Point(u, v).buffer(1.06).difference(Point(u, v).buffer(0.94)).intersection(
                sh.box(-W, -Lh, W, Lh)))
    marking = unary_union(lines).intersection(sh.box(-W - 0.1, -Lh - 0.1, W + 0.1, Lh + 0.1))
    field = sh.box(-W - 0.06, -Lh - 0.06, W + 0.06, Lh + 0.06)
    # Turf run-off up to the stand fronts; paved concourse in the open corners behind.
    runoff = R.world(sh.box(-39, -57.5, 39, 57.5))
    m.plane(OUTDOOR.intersection(runoff).difference(R.world(field)), yS, "3f6f45", 46, 0)
    m.plane(OUTDOOR.difference(runoff), yS, PAVE, 46, 0)
    for i in range(18):
        band_ = sh.box(-W - 0.06, -Lh - 0.06 + i * (2 * Lh + 0.12) / 18, W + 0.06, -Lh - 0.06 + (i + 1) * (2 * Lh + 0.12) / 18)
        m.plane(R.world(band_.difference(marking)), yS, ["588f4c", "6aa451"][i % 2], 0, 0)
    m.plane(R.world(marking.intersection(field)), yS, SNOW, 0, 1)
    # Goals with nets, corner flags.
    for s in (-1, 1):
        v = s * Lh
        for u in (-3.66, 3.66):
            rod(m, R.p(u, v, 0), R.p(u, v, 2.44), 0.12, SNOW, 33, 1)
            rod(m, R.p(u, v + s * 2, 0), R.p(u, v + s * 2, 1.5), 0.06, SNOW, 33, 2)
            rod(m, R.p(u, v, 2.44), R.p(u, v + s * 2, 1.5), 0.06, SNOW, 33, 2)
        rod(m, R.p(-3.72, v, 2.44), R.p(3.72, v, 2.44), 0.12, SNOW, 33, 1)
        F(m, [R.p(-3.66, v + s * 2, 0), R.p(3.66, v + s * 2, 0), R.p(3.66, v + s * 2, 1.5), R.p(-3.66, v + s * 2, 1.5)],
          "d9dcd4", 0, 2, None, True)
        F(m, [R.p(-3.66, v, 2.44), R.p(3.66, v, 2.44), R.p(3.66, v + s * 2, 1.5), R.p(-3.66, v + s * 2, 1.5)],
          "d9dcd4", 0, 2, None, True)
        for u in (-W, W):
            rod(m, R.p(u, v, 0), R.p(u, v, 1.6), 0.05, SNOW, 33, 2)
            F(m, [R.p(u, v, 1.6), R.p(u, v, 1.2), R.p(u + 0.0, v - s * 0.6, 1.4)], "c54a38", 0, 2, None, True)
    # Pitch-side advertising boards and dugouts on the main stand side.
    for s in (-1, 1):
        for k in range(10):
            a0, a1 = -50 + k * 10, -50 + k * 10 + 9.6
            if s == west and a0 < 2.6 and a1 > -2.6:
                continue
            cuboid(m, Side(R, s, 0), a0, a1, 37.0, 37.3, 0, 0.95, ["1d2a33", "b53a30", "e9ecea", "2f5f86"][(k + s) % 4], 0, 1)
        for k in range(6):
            a0, a1 = -30 + k * 10, -30 + k * 10 + 9.6
            cuboid(m, Side(R, 0, s), a0, a1, 56.0, 56.3, 0, 0.95, ["e9ecea", "2f5f86", "1d2a33", "b53a30"][(k + s) % 4], 0, 1)
    for a in (-8.5, 8.5):
        cuboid(m, main, a - 3.2, a + 3.2, 35.2, 36.8, 0, 0.5, "9aa3a6", 0, 1)
        cuboid(m, main, a - 3.2, a + 3.2, 36.4, 36.8, 0.5, 2.1, "2a3a46", 0, 1)
        quad(m, main, [(a - 3.2, 34.9, 2.2), (a + 3.2, 34.9, 2.2), (a + 3.2, 36.8, 2.3), (a - 3.2, 36.8, 2.3)],
             "8fb2bd", 32, 1, UP)
        for s in (-1, 1):
            quad(m, main, [(a + s * 3.2, 35.2, 0.5), (a + s * 3.2, 36.4, 0.5), (a + s * 3.2, 36.4, 2.2),
                           (a + s * 3.2, 35.2, 2.2)], "8fb2bd", 32, 2, main.d(s, 0), True)

    # Main stand: two tiers, glazed club level, stand building beneath the upper tier.
    L = 50.0
    b1, h1 = stand_rows(m, main, L, 39.0, 12, 0.8, 0.45, 1.2, lo, ["2f5f86", "2a5478", "b53a30"], voms=(-25, 25),
                        vom_row=4)
    quad(m, main, [(-L, b1, h1), (L, b1, h1), (L, 49.4, h1), (-L, 49.4, h1)], "9a958a", 0, 0, UP)
    rod(m, main.p(-L, b1 + 0.05, h1 + 1.0), main.p(L, b1 + 0.05, h1 + 1.0), 0.06, "c9d3d6", 33, 2)
    quad(m, main, [(-L, 49.4, h1), (L, 49.4, h1), (L, 49.4, 10.4), (-L, 49.4, 10.4)], "4f7380", 32, 0, main.d(0, -1))
    for a in np.arange(-L, L + 0.1, 2.5):
        rod(m, main.p(a, 49.35, h1), main.p(a, 49.35, 10.4), 0.1, STEEL, 33, 1)
    quad(m, main, [(-L, 49.4, 10.4), (L, 49.4, 10.4), (L, 52.0, 10.4), (-L, 52.0, 10.4)], "e3ddd0", 0, 0, DOWN)
    for s in (-1, 1):
        quad(m, main, [(s * L, b1, lo), (s * L, 52, lo), (s * L, 52, 11.4), (s * L, b1, h1)], "b8b1a4", 0, 0, main.d(s, 0))
    b2, h2 = stand_rows(m, main, L, 52.0, 10, 0.85, 0.55, 11.4, lo, ["2f5f86", "e9ecea", "2a5478"], aisles=14.3)
    for s in (-1, 1):
        quad(m, main, [(s * L, b2, lo), (s * L, 61.0, lo), (s * L, 61.0, h2 + 1.0), (s * L, b2, h2 + 1.0)], "b8b1a4", 0, 0,
             main.d(s, 0))
    quad(m, main, [(-L, b2, h2), (L, b2, h2), (L, b2, h2 + 1.0), (-L, b2, h2 + 1.0)], "b8b1a4", 0, 1, main.d(0, -1))
    quad(m, main, [(-L, b2, h2 + 1.0), (L, b2, h2 + 1.0), (L, 61.0, h2 + 1.0), (-L, 61.0, h2 + 1.0)], "aaa398", 0, 1, UP)
    # Players' tunnel under the lower tier, with its telescopic canopy.
    cuboid(m, main, -2.2, 2.2, 38.95, 39.0, 0, 2.6, DARK, 0, 1)
    quad(m, main, [(-2.4, 33.5, 2.8), (2.4, 33.5, 2.8), (2.4, 39, 2.8), (-2.4, 39, 2.8)], "2f5f86", 0, 1, UP)
    for s in (-1, 1):
        quad(m, main, [(s * 2.4, 33.5, 0), (s * 2.4, 39, 0), (s * 2.4, 39, 2.8), (s * 2.4, 33.5, 2.8)], "2a5478", 0, 1,
             main.d(s, 0), True)
    # Rear facade of the stand building: offices, dressing rooms, club shop and the main entrance.
    punched(m, main, -L, L, 61.0, lo, h2 + 1.0, [(0, 4.5), (4.5, 8.1), (8.1, 11.7), (11.7, 15.3)], 3.6, 1.9, 1.0, 3.3,
            "a46b4f", skip=((-9.5, 9.5, 8.1),))
    quad(m, main, [(-9.5, 59.5, 0), (9.5, 59.5, 0), (9.5, 59.5, 8.1), (-9.5, 59.5, 8.1)], "4f7380", 32, 0, main.d(0, 1))
    for a in np.arange(-9.5, 9.6, 1.9):
        rod(m, main.p(a, 59.55, 0), main.p(a, 59.55, 8.1), 0.12, STEEL, 33, 1)
    rod(m, main.p(-9.5, 59.55, 4.5), main.p(9.5, 59.55, 4.5), 0.25, STEEL, 33, 1)
    quad(m, main, [(-9.5, 59.5, 8.1), (9.5, 59.5, 8.1), (9.5, 61.0, 8.1), (-9.5, 61.0, 8.1)], "d9d3c6", 0, 1, DOWN)
    for s in (-1, 1):
        quad(m, main, [(s * 9.5, 59.5, 0), (s * 9.5, 61.0, 0), (s * 9.5, 61.0, 8.1), (s * 9.5, 59.5, 8.1)], "b0a99c", 0, 1,
             main.d(-s, 0))
    cuboid(m, main, -11, 11, 61.0, 65.4, 4.6, 5.1, "e3e5e2", 33, 0, "c7cbc8", bottom=True)
    quad(m, main, [(-10.8, 65.3, 4.58), (10.8, 65.3, 4.58), (10.8, 61.2, 4.58), (-10.8, 61.2, 4.58)], LAMP, 47, 2, DOWN)
    for a in (-10.2, 10.2):
        x, yy, z = main.p(a, 64.7, 0)
        m.cyl(x, z, yS + lo, 0.2, 4.55 - lo, WHITE, 33, 1, 10)
    cuboid(m, main, -4.5, 4.5, 61.0, 61.25, 9.0, 11.2, "b53a30", 0, 1)
    # Stair towers at both ends of the main stand.
    for s in (-1, 1):
        a0, a1 = sorted((s * (L + 0.0), s * (L + 6.0)))
        cuboid(m, main, a0, a1, 52.5, 61.0, lo, h2 + 2.6, "cfc8bb", 0, 0, "aaa398",
               sides=(1, 0, 1, 1) if s < 0 else (1, 1, 1, 0))
        for h in np.arange(1.2, h2, 3.0):
            cuboid(m, main, (a0 + a1) / 2 - 0.45, (a0 + a1) / 2 + 0.45, 61.0, 61.12, h, h + 1.8, GLASS, 32, 1)
    # Eight rear masts, opened out at the centre over the main entrance canopy.
    stand_roof(m, main, L + 2, 39.6, 63.4, 21.2, 24.0, 62.6, (-48, -36, -24, -12, 12, 24, 36, 48), 28.5, lo, tie=(52, 44))

    # East stand toward the lake: one tier over a rear concourse deck.
    L2 = 46.0
    b3, h3 = stand_rows(m, east, L2, 39.0, 14, 0.8, 0.5, 1.1, lo, ["2a5478", "2f5f86"], voms=(-23, 0, 23), vom_row=7)
    quad(m, east, [(-L2, b3, h3), (L2, b3, h3), (L2, 50.6, h3), (-L2, 50.6, h3)], "9a958a", 0, 0, UP)
    quad(m, east, [(-L2, b3, h3), (L2, b3, h3), (L2, b3, h3 + 1.1), (-L2, b3, h3 + 1.1)], "b8b1a4", 0, 1, east.d(0, -1))
    quad(m, east, [(-L2, b3, h3 + 1.1), (L2, b3, h3 + 1.1), (L2, 50.6, h3 + 1.1), (-L2, 50.6, h3 + 1.1)], "aaa398", 0, 1, UP)
    for s in (-1, 1):
        quad(m, east, [(s * L2, b3, lo), (s * L2, 50.6, lo), (s * L2, 50.6, h3 + 1.1), (s * L2, b3, h3 + 1.1)], "b8b1a4", 0, 0,
             east.d(s, 0))
    rear = east.d(0, 1)
    quad(m, east, [(-L2, 50.6, lo), (L2, 50.6, lo), (L2, 50.6, h3 + 1.1), (-L2, 50.6, h3 + 1.1)], "a9a294", 0, 0, rear)
    for k in range(8):
        a = -38 + k * 10.8
        quad(m, east, [(a - 2.6, 50.68, 0.1), (a + 2.6, 50.68, 0.1), (a + 2.6, 50.68, 3.0), (a - 2.6, 50.68, 3.0)],
             ["b53a30", "6f7a80", "2f5f86"][k % 3], 33, 1, rear)
        for h in np.arange(0.4, 3.0, 0.3):
            rod(m, east.p(a - 2.6, 50.74, h), east.p(a + 2.6, 50.74, h), 0.04, "c9cfd1", 33, 3)
    for v in (-23, 0, 23):
        quad(m, east, [(v - 1.4, 50.66, 4.6), (v + 1.4, 50.66, 4.6), (v + 1.4, 50.66, 7.0), (v - 1.4, 50.66, 7.0)], DARK, 0, 1, rear)
    cuboid(m, east, -L2 + 4, L2 - 4, 50.6, 54.4, 4.2, 4.6, "b9b3a8", 0, 0, "aaa398", bottom=True)
    rod(m, east.p(-L2 + 4, 54.35, 5.7), east.p(L2 - 4, 54.35, 5.7), 0.06, "c9d3d6", 33, 2)
    for a in np.arange(-L2 + 4, L2 - 3.9, 3.0):
        rod(m, east.p(a, 54.35, 4.6), east.p(a, 54.35, 5.7), 0.05, "c9d3d6", 33, 3)
    for a in np.arange(-L2 + 6, L2 - 5.9, 7.6):
        x, yy, z = east.p(a, 53.8, 0)
        m.cyl(x, z, yS + lo, 0.25, 4.18 - lo, CONCRETE, 0, 1, 8)
    for s in (-1, 1):
        # Straight flights from the deck down to the plaza at both ends.
        a_top, a_bot = s * (L2 - 4), s * (L2 + 4.5)
        for j in range(14):
            f = j / 14
            a = a_top + (a_bot - a_top) * f
            h = 4.6 * (1 - f)
            cuboid(m, east, min(a, a + s * 0.61), max(a, a + s * 0.61), 50.9, 54.1, max(lo, h - 0.33 - 0.5), h - 0.33 + 0.01,
                   "b9b3a8", 0, 1)
        rod(m, east.p(a_top, 54.1, 5.6), east.p(a_bot, 54.1, 1.0), 0.06, "c9d3d6", 33, 2)
    stand_roof(m, east, L2 + 1.5, 40.0, 53.5, 14.0, 15.6, 51.6, np.linspace(-42, 42, 7), 15.2, lo, glass=2.5)
    for a in np.linspace(-42, 42, 7):
        rod(m, east.p(a, 51.6, 15.2), east.p(a, 57.2, lo), 0.18, "d5d9d6", 33, 1)
        cuboid(m, east, a - 0.6, a + 0.6, 56.6, 57.8, lo, 0.4, CONCRETE, 0, 1)

    # North end facing the arena; its turnstile block sits under the rear roof edge.
    L3 = 30.0
    b4, h4 = stand_rows(m, nend, L3, 57.5, 12, 0.8, 0.5, 1.1, lo, ["2f5f86", "b53a30"], voms=(0,), vom_row=5)
    quad(m, nend, [(-L3, b4, h4), (L3, b4, h4), (L3, 67.5, h4), (-L3, 67.5, h4)], "9a958a", 0, 0, UP)
    quad(m, nend, [(-L3, b4, h4), (L3, b4, h4), (L3, b4, h4 + 1.2), (-L3, b4, h4 + 1.2)], "b8b1a4", 0, 1, nend.d(0, -1))
    quad(m, nend, [(-L3, b4, h4 + 1.2), (L3, b4, h4 + 1.2), (L3, 67.5, h4 + 1.2), (-L3, 67.5, h4 + 1.2)], "aaa398", 0, 1, UP)
    for s in (-1, 1):
        quad(m, nend, [(s * L3, b4, lo), (s * L3, 67.5, lo), (s * L3, 67.5, h4 + 1.2), (s * L3, b4, h4 + 1.2)], "b8b1a4", 0, 0,
             nend.d(s, 0))
    punched(m, nend, -L3, L3, 67.5, lo, h4 + 1.2, [(4.2, 7.6)], 6.0, 2.4, 0.9, 2.6, "a9a294", skip=((-7.5, 7.5, 3.4),))
    cuboid(m, nend, -7.5, 7.5, 67.5, 71.0, lo, 3.4, "a46b4f", 0, 0, "8a8377", sides=(0, 1, 1, 1))
    for k in range(6):
        a = -6.25 + k * 2.5
        cuboid(m, nend, a - 0.6, a + 0.6, 70.9, 71.06, 0, 2.3, DARK, 0, 1)
        rod(m, nend.p(a - 0.4, 71.4, 0.9), nend.p(a + 0.4, 71.4, 0.9), 0.08, "c9cfd1", 33, 3)
    stand_roof(m, nend, L3 + 1, 58.0, 69.0, 12.6, 13.4, 68.4, (-27, -9, 9, 27), 13.0, lo, glass=2.0)

    # South end: open family terrace with crush barriers and the video board behind.
    b5, h5 = stand_rows(m, send, L3, 57.5, 10, 0.8, 0.45, 1.1, lo, ["2a5478", "e9ecea"], seats=False)
    quad(m, send, [(-L3, b5, h5), (L3, b5, h5), (L3, 65.9, h5), (-L3, 65.9, h5)], "9a958a", 0, 0, UP)
    quad(m, send, [(-L3, 65.9, lo), (L3, 65.9, lo), (L3, 65.9, h5 + 1.2), (-L3, 65.9, h5 + 1.2)], "a9a294", 0, 0, send.d(0, 1))
    quad(m, send, [(-L3, b5, h5), (L3, b5, h5), (L3, b5, h5 + 1.2), (-L3, b5, h5 + 1.2)], "b8b1a4", 0, 1, send.d(0, -1))
    quad(m, send, [(-L3, b5, h5 + 1.2), (L3, b5, h5 + 1.2), (L3, 65.9, h5 + 1.2), (-L3, 65.9, h5 + 1.2)], "aaa398", 0, 1, UP)
    for s in (-1, 1):
        quad(m, send, [(s * L3, b5, lo), (s * L3, 65.9, lo), (s * L3, 65.9, h5 + 1.2), (s * L3, b5, h5 + 1.2)], "b8b1a4", 0, 0,
             send.d(s, 0))
    for j in (3, 6, 9):
        b, h = 57.5 + j * 0.8, 1.1 + j * 0.45
        for k in range(-5, 5):
            rod(m, send.p(k * 6 + 0.4, b + 0.1, h + 1.05), send.p(k * 6 + 5.4, b + 0.1, h + 1.05), 0.07, "c9d3d6", 33, 2)
    for a in (-10, 10):
        cuboid(m, send, a - 0.5, a + 0.5, 68.0, 69.0, lo, 16.2, STEEL, 33, 0)
    cuboid(m, send, -9.5, 9.5, 68.2, 69.2, 8.6, 16.6, "15202a", 0, 0, "2b343a", bottom=True)
    quad(m, send, [(-9.0, 68.15, 9.0), (9.0, 68.15, 9.0), (9.0, 68.15, 16.2), (-9.0, 68.15, 16.2)], "2b6f8a", 47, 1, send.d(0, -1))
    cuboid(m, send, -7.5, 7.5, 66.4, 70.0, lo, 3.2, "a46b4f", 0, 0, "8a8377")

    # Floodlight masts in the four open corners, heads aimed at the centre spot.
    for su in (-1, 1):
        for sv in (-1, 1):
            u, v = su * 45.5, sv * 65.0
            x, _, z = R.p(u, v)
            m.box(x, z, yS + lo, 2.2, 2.2, 0.6 - lo, "9d998c", 0, yaw)
            m.cyl(x, z, yS + 0.6, 0.75, 33.4, IRON, 33, 0, 10, 0.34)
            aim = atan2(-v, -u)
            head = Rig(x, z, yaw + aim - pi / 2, yS + 34)
            cuboid(m, head, -4.2, 4.2, -0.6, 0.6, -1.2, 2.4, IRON, 33, 0, bottom=True)
            for i in range(-3, 4):
                for h in (-0.6, 0.6, 1.8):
                    quad(m, head, [(i * 1.1 - 0.45, 0.62, h - 0.45), (i * 1.1 + 0.45, 0.62, h - 0.45),
                                   (i * 1.1 + 0.45, 0.62, h + 0.45), (i * 1.1 - 0.45, 0.62, h + 0.45)], "ffeacf", 47, 2,
                         head.d(0, 1))
            for h in np.arange(2, 33, 2.0):
                rod(m, R.p(u, v, h), R.p(u + 0.0, v, h + 1.2), 0.05, "8b979b", 33, 3)
            m.beacons.append((x, yS + 36.9, z, 0.48))
    # Recessed glass lobby to the west walk, including the full plaza ramp.
    access = [main.xz(0, b) for b in (59.5, 75.0)]
    m.plane(main.poly(-9.5, 9.5, 59.5, 61), yS, PAVE, 46, 0)
    record(
        m, OUTDOOR,
        use="足球场：主客场比赛与训练，约 8,200 座，其中南端家庭看台为站席区",
        family=choose(m, OUTDOOR, ("stadium-four-stand-open-corner",)),
        era="1958 年建成场地，2008 年重建四座看台",
        ref="Aspmyra Stadion（博德）四座独立看台与角部灯塔；Brann Stadion（卑尔根）双层主看台与看台楼",
        levels="主看台下层 12 排、俱乐部层 6.6–10.4 m、上层 10 排、看台楼四层；东看台 14 排加 4.6 m 后平台",
        bays="主看台 7 根后桅 16 m 跨，东看台 7 根后柱 14 m 跨，北看台 4 柱 18 m 跨，看台楼 3.6 m 窗跨",
        materials="现浇混凝土看台、红砖看台楼、白色钢桅与桁架、浅灰金属屋面、实体玻璃 32 采光前缘",
        entry="主入口在西侧看台楼背面朝网球步道与边路；北端和南端检票亭对 147 步道；东看台后平台楼梯",
        roof="四片悬挑屋面，主看台桅杆拉索，前缘半透明带；南端开放看台后置视频板",
        change="2008 年拆除跑道，改为四座贴近场地的独立看台",
        exception="地标特许：主看台楼与屋面超出原圆角矩形 11–14 m，位于 147 广场范围内",
        door=access[0], curb=access[-1], access=access,
        height=28.5,
    )
    stand_polys = [main.poly(-L - 6, L + 6, 39, 61.0), east.poly(-L2, L2, 39, 50.6),
                   nend.poly(-L3, L3, 57.5, 67.5), send.poly(-L3, L3, 57.5, 65.9)]
    m.shell(main.poly(-L, L, 39, 60.5), yS + lo, yS + 18, "a46b4f", 4)
    m.shell(east.poly(-L2, L2, 39, 50.6), yS + lo, yS + 9, "a9a294", 4)
    return R, main, yS, unary_union(stand_polys), access[-1]


# ---------------------------------------------------------------- tennis


def tennis(m):
    # 148 positions: two banks of four courts in 20 x 37 m fenced cells.
    cells = []
    for row in range(4):
        for col in range(2):
            x, z = 1625 + col * 29 - row * 7, -3720 + row * 46 + col * 4.4
            cells.append((row, col, x, z, r.cell(x, z, 20, 37, 0.155)))
    for row, col, x, z, g in cells:
        assert r.sportsland.covers(g) and g.distance(INDOOR) > 4
        K = Rig(x, z, 0.155, m.base(g) + 0.15)
        y = K.y
        m.prism(g, y - 1.0, y, "b8b2a6", 48, None, 0, False)
        court = sh.box(-5.485 - 0.05, -11.885 - 0.05, 5.485 + 0.05, 11.885 + 0.05)
        m.plane(K.world(sh.box(-10, -18.5, 10, 18.5).difference(court)), y, "388e8e", 62, 0)
        lines = []
        for u in (-5.485, -4.115, 4.115, 5.485):
            lines.append(sh.box(u - 0.025, -11.885, u + 0.025, 11.885))
        for v in (-11.885, 11.885):
            lines.append(sh.box(-5.485 - 0.025, v - 0.05, 5.485 + 0.025, v + 0.05))
            lines.append(sh.box(-0.025, min(v, v - copysign(0.1, v)), 0.025, max(v, v - copysign(0.1, v))))
        for v in (-6.4, 6.4):
            lines.append(sh.box(-4.115, v - 0.025, 4.115, v + 0.025))
        lines.append(sh.box(-0.025, -6.4, 0.025, 6.4))
        mark = unary_union(lines).intersection(court)
        m.plane(K.world(court.difference(mark)), y, "386c98", 62, 0)
        m.plane(K.world(mark), y, SNOW, 62, 1)
        # Net between posts 0.914 m outside the doubles lines, sagging to 0.914 m.
        for u in (-6.4, 6.4):
            q = K.p(u, 0, 0)
            m.cyl(q[0], q[2], y, 0.05, 1.07, "2f4a3f", 33, 1, 6)
        F(m, [K.p(-6.4, 0, 0.1), K.p(0, 0, 0.1), K.p(0, 0, 0.914), K.p(-6.4, 0, 1.07)], "2b2f31", 0, 1, None, True)
        F(m, [K.p(0, 0, 0.1), K.p(6.4, 0, 0.1), K.p(6.4, 0, 1.07), K.p(0, 0, 0.914)], "2b2f31", 0, 1, None, True)
        rod(m, K.p(-6.4, 0, 1.04), K.p(0, 0, 0.89), 0.06, SNOW, 0, 2)
        rod(m, K.p(0, 0, 0.89), K.p(6.4, 0, 1.04), 0.06, SNOW, 0, 2)
        rod(m, K.p(0, 0, 0.1), K.p(0, 0, 0.914), 0.05, SNOW, 0, 2)
        # Umpire chair and players' benches beside the net.
        side = 1 if col == 0 else -1
        for b in (-1.4, 1.4):
            cuboid(m, K, side * 7.6 - 0.25, side * 7.6 + 0.25, b - 0.9, b + 0.9, 0, 0.45, "8a6a4d", 0, 2)
        cuboid(m, K, -side * 7.3 - 0.4, -side * 7.3 + 0.4, -0.4, 0.4, 1.6, 1.75, "2f4a3f", 0, 2)
        for du in (-0.35, 0.35):
            for dv in (-0.35, 0.35):
                rod(m, K.p(-side * 7.3 + du, dv, 0), K.p(-side * 7.3 + du, dv, 1.6), 0.05, "2f4a3f", 33, 3)
        # 3.6 m chain-link enclosure; windscreens on the ends; gate toward the shared walk.
        gate_u = 10 if col == 0 else -10
        posts = []
        for (u0, v0), (u1, v1) in pairs([(-10, -18.5), (10, -18.5), (10, 18.5), (-10, 18.5)]):
            n = max(1, round(hypot(u1 - u0, v1 - v0) / 3.1))
            for k in range(n):
                f0, f1 = k / n, (k + 1) / n
                a = (u0 + (u1 - u0) * f0, v0 + (v1 - v0) * f0)
                b = (u0 + (u1 - u0) * f1, v0 + (v1 - v0) * f1)
                posts.append(a)
                if abs(a[0] - gate_u) < 0.01 and abs(b[0] - gate_u) < 0.01 and min(a[1], b[1]) < 3 < max(a[1], b[1]):
                    # Gate leaf standing ajar.
                    rod(m, K.p(*a, 2.4), K.p(*b, 2.4), 0.08, "2f4a3f", 33, 1)
                    hinge = a if a[1] < b[1] else b
                    leaf = (hinge[0] + (1.0 if col == 0 else -1.0) * 0.8, hinge[1] + 0.8)
                    F(m, [K.p(*hinge, 0.05), K.p(*leaf, 0.05), K.p(*leaf, 2.2), K.p(*hinge, 2.2)], "2f4a3f", 0, 2, None, True)
                    continue
                for h in (0.06, 1.2, 3.6):
                    rod(m, K.p(*a, h), K.p(*b, h), 0.07, "2f4a3f", 33, 1)
                for h in np.arange(0.35, 3.6, 0.32):
                    rod(m, K.p(*a, h), K.p(*b, h), 0.025, "4f6b5e", 33, 3)
                if abs(v0 - v1) < 0.01:
                    F(m, [K.p(*a, 0.1), K.p(*b, 0.1), K.p(*b, 2.6), K.p(*a, 2.6)], "24453a", 0, 1, None, True)
        for a in posts:
            rod(m, K.p(*a, 0), K.p(*a, 3.7), 0.09, "2f4a3f", 33, 1, True)
        # Floodlights on four 8 m poles outside the long sides.
        for u in (-10.7, 10.7):
            for v in (-10.5, 10.5):
                q = K.p(u, v, 0)
                m.cyl(q[0], q[2], y, 0.11, 8.0, "6e787b", 33, 1, 6)
                head = Rig(q[0], q[2], 0.155 + (0 if u < 0 else pi), y + 8.0)
                cuboid(m, head, -0.5, 0.5, -0.1, 0.9, -0.15, 0.1, "6e787b", 33, 2)
                quad(m, head, [(-0.45, -0.05, -0.16), (0.45, -0.05, -0.16), (0.45, 0.85, -0.16), (-0.45, 0.85, -0.16)],
                     "ffeacf", 47, 0, DOWN)
                m.box(q[0],q[2],y+7.88,.94,.82,.15,"fff0cc",47,0.155,0)
        # 148 bed beside each court, moved to the outer side clear of the promenade.
        r.flower(m, x - 12 if col == 0 else x + 12, z, y - 0.3, 1.8)
    return [g for _, _, _, _, g in cells]


# ---------------------------------------------------------------- grounds


def sports(m, revision=None):
    """Replaces revision147.sports and revision148.tennis."""
    from register150 import choose, record

    rng = random.Random(150013)
    arena_site, walk_lines, drive, forecourts = arena(m, choose, record)
    R, main, yS, stands, entry = stadium(m, choose, record)
    courts = tennis(m)

    revised = getattr(m, 'revision152', False)
    if revised:
        import revision152 as plan
    # Stadium plaza ramps from the field level down to the sand.
    st_site = OUTDOOR.buffer(15).union(stands.buffer(2))
    st_site = st_site.union(main.poly(-3, 3, 61, 75))
    yst = ramp(m, OUTDOOR.union(stands), yS)
    drape(m, st_site.difference(OUTDOOR).difference(stands), yst, PAVE, 46, 0)

    hard = unary_union([arena_site, INDOOR, st_site, OUTDOOR])
    blocked = [hard.buffer(-0.5), drive.buffer(5.5), *[c.buffer(0.5) for c in courts]]
    if revised:
        lawn = unary_union([LineString([plan.marks[i][0],plan.marks[i][-1]]).buffer(13,cap_style=2)
                            for i in (43,44)])
        blocked.append(lawn.buffer(4))
    paths = []
    margin = []

    def walk(line, width, col="d4cabb", lamps=0.0):
        # Each walk stops at the kerb of the plaza or walk it joins; nothing is laid twice.
        line = line.difference(unary_union(blocked + margin))
        for q in parts(line):
            if q.length < 2:
                continue
            tr.path(m, q, width, col, 0.2, lod=0)
            paths.append(q.buffer(width / 2 + 0.3, cap_style=2))
            margin.append(q.buffer(width / 2 + 1.2))
            if lamps:
                for t in np.arange(lamps / 2, q.length, lamps):
                    a = q.interpolate(t)
                    b = q.interpolate(min(q.length, t + 1))
                    yaw = atan2(b.y - a.y, b.x - a.x)
                    x, z = a.x - sin(yaw) * (width / 2 + 0.8), a.y + cos(yaw) * (width / 2 + 0.8)
                    m.lamp(x, z, m.ground(x, z))

    # Tennis promenade between the two banks, onto which every court gate opens.
    promenade = LineString([(1639.5 - 7 * k, -3717.8 + 46 * k) for k in (-0.75, 3.75)])
    walk(promenade, 7.0)
    # 147 links to the streets, then the 147 paths 11-13.
    for w in walk_lines:
        walk(w, 7.5, lamps=22)
    for i in (() if revised else (11, 12, 13)):
        walk(G(r.P["paths"][i]), 3.4, "c1b79e")
    a0 = promenade.coords[0]
    westdoor = nearest_points(INDOOR, Point(1700, -3650))[0]
    walk(LineString([a0, (a0[0] + 40, a0[1] + 2), (westdoor.x, westdoor.y)]), 5.0, lamps=22)
    if revised:
        walk(LineString([entry,(1324,-3640)]),6,lamps=16)
        walk(LineString([R.xz(48,0),(1515,-3590),nearest_points(r.edge_road,Point(1515,-3590))[0]]),6)
    # West walk passes between the second and third 147 sculptures to the edge road.
    gap = (1576, -3431.5)
    join = nearest_points(r.edge_road, Point(gap))[0]
    if revised:
        walk(LineString([(1644,-3414),gap,(join.x,join.y)]),6,lamps=22)
        walk(LineString([(1710,-3526),(1798,-3526),(1770,-3250),(1621,-3250)]),5,lamps=25)
        walk(LineString([(1710,-3526),(1683,-3250)]),5,lamps=25)
    else:
        walk(LineString([entry, (1640, -3414), gap, (join.x, join.y)]), 6.0, lamps=22)
    a1 = promenade.coords[-1]
    walk(LineString([a1,(1613,-3528),(1604,-3450),(1596,-3414)] if revised else [a1,(1672,-3440)]), 4.2, lamps=20)

    # 147 sculpture walk and 148 flower beds.
    discs = []
    for i in range(-2, 3):
        x, z = 1580 - i * 8, -3459 + i * 55
        if revised:
            if i == -2:
                x,z = 1585,-3542
            assert min(c.distance(Point(x,z)) for c in courts)>14
        y = m.ground(x, z)
        m.cyl(x, z, y - 0.18, 13, 0.35, "e3ca9a", n=36)
        p.sculpture(m, x, z, y + 0.17, i)
        discs.append(Point(x, z).buffer(13.3))
    for i in range(6):
        x, z = 1640 - i * 6, -3528 + i * 46
        r.flower(m, x, z, m.ground(x, z) - 0.3, 5)
        discs.append(Point(x, z).buffer(5.3))
    clash = unary_union(discs).intersection(unary_union(paths + [drive.buffer(5.5)]))
    for q in parts(clash):
        print("clash", q.area, q.centroid)
    assert clash.area < 1, clash.area

    # Plaza planters: birch and rowan in granite boxes, clear of doors and walks.
    keep = unary_union(paths + [w.buffer(9) for w in walk_lines] + [forecourts, stands.buffer(4)])
    count = 0
    for g, site in ((INDOOR, arena_site), (OUTDOOR, st_site)):
        ring = g.buffer(12.5 if g is INDOOR else 9.5).exterior
        for s in np.arange(10, ring.length, 26):
            a, b = ring.interpolate(s), ring.interpolate(s + 1)
            yaw = atan2(b.y - a.y, b.x - a.x)
            spot = Polygon(rect(a.x, a.y, 10.4, 4.0, yaw))
            if keep.intersects(spot) or not site.buffer(-0.5).covers(spot):
                continue
            planter(m, a.x, a.y, peak(m, spot, 2.0) + 0.1, yaw, rng, trees=count % 2 == 0)
            count += 1
    print("planters", count, "walks", len(paths), round(sum(q.area for q in paths)))

    # Accessible, open-sided team shelters with a timber rake. Place
    # on the outer edge of the two banks, clear of each court door.
    shelters=0
    for row in (0,2,3):
        for sign in (-1,1):
            x,z=1639.5-7*row+sign*31,-3717.8+46*row+sign*4.75
            angle=.151
            lot=Polygon(rect(x,z,6.6,15.6,angle))
            if not r.sportsland.contains(lot) or unary_union(blocked+paths+discs).intersects(lot):
                continue
            q=at(x,z,angle)
            y=peak(m,lot,2)+.17
            m.prism(lot,m.range(lot)[0],y,'a7937b',38,'ad9c88')
            for j in range(3):
                m.box(*q(sign*(j*1.1-1.3),0,y)[::2],y,1.09,12,.33*(j+1),CONCRETE,38,angle)
                m.box(*q(sign*(j*1.1-1.3),0,y)[::2],y+.33*(j+1),.58,12,.11,LARCH[j],43,angle)
            for v in (-6,0,6):
                m.box(*q(sign*2.6,v,y)[::2],y,.15,.18,3.9,STEEL,33,angle)
                m.beam(q(sign*2.6,v,y+3.81),q(-sign*2.3,v,y+3.2),.19,.2,STEEL,33)
            m.face([q(u,v,y+3.65+sign*u*.12) for u,v in ((-2.6,-6.6),(2.8,-6.6),(2.8,6.6),(-2.6,6.6))],ZINC,45)
            discs.append(lot)
            shelters += 1
    print("tennis shelters", shelters)
    # Note 13 sand over the rest of the park, cut around everything built on it.
    cut = unary_union([hard, *[c.buffer(0.2) for c in courts], *paths, *discs, drive.buffer(5.5),
                       r.edge_road.buffer(5)])
    sand = r.sportsland.difference(cut)
    # Receiver for the spill footprint on sand outside the playing lines.
    from landscape150 import drape as sand_drape
    if revised:
        surface = plan.park.union(st_site.buffer(4)).difference(cut)
        assert surface.buffer(.01).covers(lawn), lawn.difference(surface).area
        lawn = surface.intersection(lawn)
        sand_drape(m,lawn,'72964c',50,.14)
        sand_drape(m,surface.difference(lawn),'c0bfb9',65,.12)
        sand = surface
    else:
        sand_drape(m,sand,SAND,65,.12)
    m.trees = [t for t in m.trees if not sand.buffer(-1).intersects(Point(t[0], t[2]))]
    return sand
