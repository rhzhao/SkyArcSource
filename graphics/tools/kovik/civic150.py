"""Old-town civic landmarks, Notes147 09/28 and the 146 fortifications.
R01/R16/R19/R22/R26. Replaces the landmark half of revision148.oldtown
(dome, triangular hall; not the frontage bays, not the seven-arch bridge)
and the wall, castle and south lookout at the end of revision147.heritage.
Positions, heights and keep_rise follow the approved 147/148 placements.

Function first, then detail:
* Temple - Pantheon, Rome (rotunda Di 43.3 m = interior height, 8x3 portico,
  intermediate block, open oculus, coffered dome, exedrae). Here Di 44 m,
  interior 53 m ("higher" per Note 09). Open bronze doors; rear sacristy
  with service door to the north lane.
* Hall - Nordic brick Raadhus on a triangular block (e.g. Bergen/Stavanger
  rebuilds). Council range with clock tower faces the narrow end; two office
  wings; old cross street kept as two vaulted passages; arcaded screen and
  apex gate close a sand court (Note 28).
* Castle - Kronborg / Frederiksborg type fortress palace inside the 146
  curtain. Battered curtain with wall walk and crenels, six towers,
  gatehouse with real passage, palace range, river gallery with loggia,
  raised-entry keep.
* Town wall - Visby ring wall: battered curtain, crenellated walk, open-
  backed half towers, stairs beside each gate, segmental gate arches over
  the surveyed road widths.
* South lookout - arcaded undercroft carrying a terrace; the surveyed path
  runs under it to a stair core; glazed watch room inside an open gallery.
Dates are design assumptions. No interiors except the temple and the open
loggias, passages and half towers that must read as voids.
"""
from math import asin, acos
from mesh import *
import revision148 as r

p = r.prev
west = p.west

STONE, LIME, ASH = 'd4c7af', 'e2d5b8', '786e62'
GRANITE, BRONZE, LEAD = '8f8a85', 'a07a43', '7f8a8c'
COPPER, GOLD, IRON = '45746a', 'd5a254', '36434a'
GLASS, DOOR, DARK = '2f3d44', '4a3426', '27292b'


# ---------------------------------------------------------------- helpers
def face_to(m, pts, hint, col, mat=0, lod=0):
    """Emit a face whose geometric normal agrees with hint (world vector)."""
    a, b, c = pts[0], pts[1], pts[2]
    e1 = (b[0]-a[0], b[1]-a[1], b[2]-a[2])
    e2 = (c[0]-a[0], c[1]-a[1], c[2]-a[2])
    n = (e1[1]*e2[2]-e1[2]*e2[1], e1[2]*e2[0]-e1[0]*e2[2], e1[0]*e2[1]-e1[1]*e2[0])
    if abs(n[0])+abs(n[1])+abs(n[2]) < 1e-9:
        if len(pts) == 4:
            face_to(m, [pts[0], pts[2], pts[3]], hint, col, mat, lod)
        return
    if n[0]*hint[0]+n[1]*hint[1]+n[2]*hint[2] < 0:
        pts = pts[::-1]
    m.face(list(pts), col, mat, lod)


class F:
    """Local frame: u along yaw, v to its left (inside for CCW outlines)."""
    def __init__(self, m, x, z, yaw):
        self.m, self.x, self.z, self.yaw = m, x, z, yaw
        self.q = at(x, z, yaw)
        c, s = cos(yaw), sin(yaw)
        self.U, self.V = (c, 0, s), (-s, 0, c)

    def p(self, u, v, y):
        return self.q(u, v, y)

    def xz(self, u, v):
        return self.q(u, v, 0)[::2]

    def vec(self, du, dv, dy=0):
        return (self.U[0]*du+self.V[0]*dv, dy, self.U[2]*du+self.V[2]*dv)

    def box(self, u, v, y, w, d, h, col, mat=0, lod=0, bottom=False, roof=None):
        if w <= .005 or d <= .005 or h <= .005:
            return
        x, z = self.xz(u, v)
        self.m.box(x, z, y, w, d, h, col, mat, self.yaw, lod, roof)
        if bottom:
            self.quad([(u-w/2, v-d/2, y), (u+w/2, v-d/2, y), (u+w/2, v+d/2, y), (u-w/2, v+d/2, y)],
                      (0, 0, -1), col, mat, lod)

    def quad(self, pts, hint, col, mat=0, lod=0):
        face_to(self.m, [self.p(*t) for t in pts], self.vec(*hint), col, mat, lod)


def drape(m, g, col, mat=46, dy=.2):
    # Same 16 m diagonal split as relief::surface and revision148.ground_plane.
    for poly in parts(g):
        if poly.area < .05:
            continue
        x, z, e, b = poly.bounds
        for px in range(int(x//16)*16, int(e)+1, 16):
            for pz in range(int(z//16)*16, int(b)+1, 16):
                if not poly.intersects(sh.box(px, pz, px+16, pz+16)):
                    continue
                for tri in (((px, pz), (px, pz+16), (px+16, pz)),
                            ((px+16, pz+16), (px, pz+16), (px+16, pz))):
                    for piece in parts(poly.intersection(Polygon(tri))):
                        if piece.geom_type == 'Polygon' and piece.area > .001:
                            m.plane(piece, lambda X, Z: m.ground(X, Z)+dy, col, mat)


def soffit(m, g, y, col, mat=0, lod=0):
    for t in tiles(g):
        face_to(m, [lift(q, y) for q in t], (0, -1, 0), col, mat, lod)


def arch_faces(f, uc, half, spring, rise, v0, v1, top, col, ring=None, n=12):
    """Through arch between v0 (outer) and v1: soffit plus both spandrels up
    to top. Semicircular when rise == half, otherwise segmental."""
    if rise >= half - 1e-6:
        pts = [(uc - half*cos(pi*i/n), spring + half*sin(pi*i/n)) for i in range(n+1)]
    else:
        R = (half*half + rise*rise)/(2*rise)
        cy = spring + rise - R
        a0 = atan2(spring-cy, -half)
        a1 = atan2(spring-cy, half)
        pts = [(uc + R*cos(a0+(a1-a0)*i/n), cy + R*sin(a0+(a1-a0)*i/n)) for i in range(n+1)]
    cy_mid = spring
    for (ua, ya), (ub, yb) in zip(pts, pts[1:]):
        mu, my = (ua+ub)/2, (ya+yb)/2
        f.quad([(ua, v0, ya), (ub, v0, yb), (ub, v1, yb), (ua, v1, ya)], (uc-mu, 0, cy_mid-my), ASH, 0, 0)
        for v, s in ((v0, -1), (v1, 1)):
            f.quad([(ua, v, ya), (ua, v, top), (ub, v, top), (ub, v, yb)], (0, s, 0), col, 48, 0)
    if ring:
        # Voussoir ring on the outer face, alternating dressed stones.
        for i, ((ua, ya), (ub, yb)) in enumerate(zip(pts, pts[1:])):
            ka = (ua-uc, ya-spring)
            kb = (ub-uc, yb-spring)
            la, lb = hypot(*ka) or 1, hypot(*kb) or 1
            oa = (ua+ka[0]/la*.55, ya+ka[1]/la*.55)
            ob = (ub+kb[0]/lb*.55, yb+kb[1]/lb*.55)
            f.quad([(ua, v0-.08, ya), (oa[0], v0-.08, oa[1]), (ob[0], v0-.08, ob[1]), (ub, v0-.08, yb)],
                   (0, -1, 0), ring if i % 2 else LIME, 0, 2)


def skin(f, u0, u1, y0, y1, R, ops, col, trim, mat=48, lod=0):
    """Outer leaf of depth R in front of a core, pierced by real openings.
    ops: (uc, w, lo, hi, kind, arch) with kind in win/door/open/slit/blind."""
    cursor = u0
    for uc, w, lo, hi, kind, arch in sorted(ops):
        a, b = max(u0, uc-w/2), min(u1, uc+w/2)
        if b - a < .1:
            continue
        lo, hi = max(lo, y0 if kind != 'open' else lo), min(hi, y1-.3)
        f.box((cursor+a)/2, R/2, y0, a-cursor, R, y1-y0, col, mat, lod)
        if kind != 'open' and lo > y0:
            f.box((a+b)/2, R/2, y0, b-a, R, lo-y0, col, mat, lod)
        rise = min((b-a)/2, max(0, y1-.3-hi)) if arch else 0
        crown = hi + rise
        if rise > .05:
            arch_faces(f, (a+b)/2, (b-a)/2, hi, rise, 0, R, crown, col, None, 8)
        f.box((a+b)/2, R/2, crown, b-a, R, y1-crown, col, mat, lod, bottom=True)
        if kind != 'open':
            shade = {'win': GLASS, 'door': DOOR, 'slit': DARK, 'blind': ASH}[kind]
            gm = 32 if kind == 'win' else 0
            vb = R - .01
            f.quad([(a, vb, lo), (a, vb, hi), (b, vb, hi), (b, vb, lo)], (0, -1, 0), shade, gm, 0)
            if rise > .05:
                c = (a+b)/2
                for i in range(8):
                    t0, t1 = pi*i/8, pi*(i+1)/8
                    f.quad([(c, vb, hi), (c-(b-a)/2*cos(t0), vb, hi+rise*sin(t0)),
                            (c-(b-a)/2*cos(t1), vb, hi+rise*sin(t1))], (0, -1, 0), shade, gm, 0)
            if kind in ('win', 'door') and b-a > .9:
                # Sill on brackets, glazing bars set in the glass plane.
                f.box((a+b)/2, .05, lo-.14, b-a+.3, R*.7, .14, trim, 0, 1)
                f.box((a+b)/2, vb-.06, lo, .09, .1, hi-lo, IRON if kind == 'win' else trim, 0, 2)
                if kind == 'win' and hi-lo > 1.6:
                    f.box((a+b)/2, vb-.06, lo+.62*(hi-lo), b-a, .1, .09, IRON, 0, 2)
            if kind == 'door':
                f.box((a+b)/2, -.04, hi+rise, .5, .25, .55, trim, 0, 2)
        cursor = b
    f.box((cursor+u1)/2, R/2, y0, u1-cursor, R, y1-y0, col, mat, lod)


def bays(u0, u1, pitch, w, lo, hi, kind='win', arch=False, skip=()):
    n = max(1, int((u1-u0)//pitch))
    step = (u1-u0)/n
    return [(u0+step*(i+.5), w, lo, hi, kind, arch) for i in range(n) if i not in skip]


def roof(m, g, eave, rise, col, wall, stepped=None, lod=0):
    """Gable roof over a convex plan with the ridge on the long axis.
    Gable walls follow the plan edges exactly, including slanted ends."""
    x, z, w, d, ang = basis(g)
    ux, uz = cos(ang), sin(ang)

    def y(X, Z):
        return eave + rise*max(0, 1-abs(ux*(X-x)+uz*(Z-z))*2/w)
    for s in (1, -1):
        half = Polygon([(x+s*ux*.01-uz*1e4+ux*0, z+s*uz*.01+ux*1e4),
                        (x+s*ux*.01+uz*1e4, z+s*uz*.01-ux*1e4),
                        (x+s*ux*w*2+uz*1e4, z+s*uz*w*2-ux*1e4),
                        (x+s*ux*w*2-uz*1e4, z+s*uz*w*2+ux*1e4)])
        piece = g.intersection(half.buffer(.0105))
        for t in tiles(piece):
            face_to(m, [lift(q, y(*q)) for q in t], (0, 1, 0), col, 0, lod)
    ring = contour(g)
    cx, cz = g.centroid.coords[0]
    for a, b in pairs(ring):
        sa, sb = ux*(a[0]-x)+uz*(a[1]-z), ux*(b[0]-x)+uz*(b[1]-z)
        nrm = (b[1]-a[1], 0, a[0]-b[0])
        if nrm[0]*(a[0]-cx)+nrm[2]*(a[1]-cz) < 0:
            nrm = (-nrm[0], 0, -nrm[2])
        pts = [a]
        if sa*sb < 0:
            t = sa/(sa-sb)
            pts.append((a[0]+(b[0]-a[0])*t, a[1]+(b[1]-a[1])*t))
        pts.append(b)
        for c, e in zip(pts, pts[1:]):
            if y(*c)-eave < .02 and y(*e)-eave < .02:
                continue
            face_to(m, [lift(c, eave), lift(c, y(*c)), lift(e, y(*e)), lift(e, eave)], nrm, wall, 48, lod)
            if stepped:
                # Crow steps on gable ends facing the court or square.
                L = hypot(e[0]-c[0], e[1]-c[1])
                k = max(2, int(L/1.6))
                for i in range(k):
                    t0 = (i+.5)/k
                    X, Z = c[0]+(e[0]-c[0])*t0, c[1]+(e[1]-c[1])*t0
                    top = y(X, Z)
                    m.box(X, Z, top-.4, L/k*.92, .62, .95, stepped, 48, atan2(e[1]-c[1], e[0]-c[0]), 1)
    # Eaves cornice and gutter.
    band = g.buffer(.5, join_style=2).difference(g)
    m.prism(band, eave-.55, eave-.05, LIME, 0, lod=1)


class Block:
    """Mass with a pierced skin on every exposed edge, separate storeys,
    real passages/loggias cut through the core, plinth, roof."""
    def __init__(self, m, g, storeys, wall, trim, lo=None, base=None, R=.42):
        self.m, self.g = m, orient(g, 1)
        self.wall, self.trim, self.R = wall, trim, R
        rl, rh = m.range(g)
        self.lo = rl if lo is None else lo
        self.base = rh + .3 if base is None else base
        self.levels = [self.base]
        for h in storeys:
            self.levels.append(self.levels[-1]+h)
        self.eave = self.levels[-1]
        self.cuts = []

    def cut(self, poly, top, floor=None):
        self.cuts.append((poly.intersection(self.g), top, floor))

    def edges(self):
        out = []
        for a, b in pairs(contour(self.g)):
            L = hypot(b[0]-a[0], b[1]-a[1])
            if L > .3:
                out.append((a, b, L, atan2(b[1]-a[1], b[0]-a[0])))
        return out

    def build(self, rule, quoin=1.1, lod=0):
        m, R = self.m, self.R
        holes = sh.union_all([c for c, _, _ in self.cuts]) if self.cuts else Polygon()
        core = self.g.buffer(-R, join_style=2)
        plinth = self.g.difference(holes) if self.cuts else self.g
        m.prism(plinth, self.lo, self.base, 'a39784', 48, lod=lod)
        m.prism(core.difference(holes), self.base-.01, self.eave, self.wall, 48, lod=lod)
        for c, top, floor in self.cuts:
            body = c.intersection(core)
            m.prism(body, top, self.eave, self.wall, 48, lod=lod)
            soffit(m, body, top, LIME)
            if floor is not None:
                drape(m, c, 'b9ad98', 46, .2) if floor == 'ground' else m.plane(c, floor, 'b7aa95', 46)
        for i, (a, b, L, yaw) in enumerate(self.edges()):
            f = F(m, a[0], a[1], yaw)
            role = rule('role', i, f, L, None)
            if role == 'party':
                continue
            for k in range(len(self.levels)-1):
                y0, y1 = self.levels[k], self.levels[k+1]
                ops = rule('ops', i, f, L, (k, y0, y1, role))
                skin(f, quoin, L-quoin, y0, y1, R, ops, self.wall, self.trim, 48, lod)
                f.box(L/2, -.06, y1-.22, L-2*quoin+.1, .32, .22, self.trim, 0, 1)
            # Dressed quoins carry the corners: no skin box crosses an acute edge.
            for u in (0, L):
                corner = Point(f.xz(u, 0)).buffer(quoin*1.5).intersection(self.g).difference(core.buffer(-.01))
                m.prism(corner, self.base, self.eave, self.trim, 48, lod=lod)
        return self


def steps_to(m, f, u, v_face, width, top, out=-1, col=STONE, tread=.34):
    """Flight from a threshold at top down to the terrain, outward along v."""
    x, z = f.xz(u, v_face)
    ground = m.ground(x, z)
    rise = top - ground
    if rise < .12:
        return v_face
    n = int(np.ceil(rise/.17))
    for k in range(n):
        v = v_face + out*(k+.5)*tread
        X, Z = f.xz(u, v)
        floor = m.ground(X, Z) - .3
        y = top - k*rise/n
        f.box(u, v, floor, width, tread+.01, y-floor, col, 48, 0)
    return v_face + out*n*tread


def strip(a, b, d0, d1, ext=1e3):
    """Band between d0 and d1 to the left of a->b (inside of a CCW outline)."""
    L = hypot(b[0]-a[0], b[1]-a[1])
    tx, tz = (b[0]-a[0])/L, (b[1]-a[1])/L
    nx, nz = -tz, tx
    pa = (a[0]-tx*ext, a[1]-tz*ext)
    pb = (b[0]+tx*ext, b[1]+tz*ext)
    return Polygon([(pa[0]+nx*d0, pa[1]+nz*d0), (pb[0]+nx*d0, pb[1]+nz*d0),
                    (pb[0]+nx*d1, pb[1]+nz*d1), (pa[0]+nx*d1, pa[1]+nz*d1)])


def halfplane(o, d, s0):
    """Points whose projection on unit d from o is at least s0."""
    nx, nz = -d[1], d[0]
    c = (o[0]+d[0]*s0, o[1]+d[1]*s0)
    E = 1e3
    return Polygon([(c[0]-nx*E, c[1]-nz*E), (c[0]+nx*E, c[1]+nz*E),
                    (c[0]+nx*E+d[0]*E, c[1]+nz*E+d[1]*E), (c[0]-nx*E+d[0]*E, c[1]-nz*E+d[1]*E)])


def ring_pts(x, z, r, n, a0=0):
    return [(x+r*cos(a0+tau*i/n), z+r*sin(a0+tau*i/n)) for i in range(n)]


def shell_band(m, x, z, prof, n, col, inward=False, mat=0, lod=0, a0=0):
    """Surface of revolution through (r, y) profile points."""
    for (r0, y0), (r1, y1) in zip(prof, prof[1:]):
        A, B = ring_pts(x, z, r0, n, a0), ring_pts(x, z, r1, n, a0)
        for i in range(n):
            j = (i+1) % n
            mx = (A[i][0]+A[j][0])/2-x
            mz = (A[i][1]+A[j][1])/2-z
            dr, dy = r1-r0, y1-y0
            # Normal in the meridian plane: (dy, -dr) radial/vertical.
            L = hypot(mx, mz) or 1
            h = (mx/L*dy, -dr, mz/L*dy)
            if inward:
                h = (-h[0], -h[1], -h[2])
            face_to(m, [lift(A[i], y0), lift(B[i], y1), lift(B[j], y1), lift(A[j], y0)], h, col, mat, lod)


def annulus(m, x, z, r0, r1, y, n, col, down=False, mat=0, lod=0):
    A, B = ring_pts(x, z, r0, n), ring_pts(x, z, r1, n)
    for i in range(n):
        j = (i+1) % n
        face_to(m, [lift(A[i], y), lift(A[j], y), lift(B[j], y), lift(B[i], y)],
                (0, -1 if down else 1, 0), col, mat, lod)


def column(m, x, z, y, h, r, shaft, cap=LIME, n=16, lod=0):
    m.box(x, z, y, r*2.5, r*2.5, .35, cap, 48, 0, lod)
    m.cyl(x, z, y+.35, r*1.2, .45, cap, 0, lod, n, r*1.05)
    m.cyl(x, z, y+.8, r, h-2.4, shaft, 48, lod, n, r*.86)
    m.cyl(x, z, y+h-1.6, r*.86, 1.25, cap, 0, lod, n, r*1.28)
    m.box(x, z, y+h-.35, r*2.7, r*2.7, .35, cap, 0, 0, lod)


# ---------------------------------------------------------------- temple
def temple(m, houses):
    x, z, yaw = 1484, -2975, .14
    f = F(m, x, z, yaw)
    Ro, Ri, n = 28, 22, 64
    porch = Polygon([f.xz(-18.5, 21), f.xz(18.5, 21), f.xz(18.5, 47.2), f.xz(-18.5, 47.2)])
    sacristy = Polygon([f.xz(-7, -21), f.xz(7, -21), f.xz(7, -34), f.xz(-7, -34)])
    plan = sh.union_all([Point(x, z).buffer(Ro+2.2, 64), porch])
    lo, top = m.range(plan)
    Y = top + 1.6
    # Podium: moulded base, die and cornice; the portico floor is its top.
    m.prism(plan, lo-.4, Y-.45, 'bfb29c', 48)
    m.prism(plan.buffer(.35, join_style=2), Y-.45, Y, LIME, 48)
    m.prism(plan.buffer(.25, join_style=2), lo-.4, lo+.6, 'a39784', 48, lod=1)
    m.plane(Point(x, z).buffer(Ri, 64), Y+.02, 'c9b9a0', 46)
    annulus(m, x, z, 7, 7.9, Y+.04, 48, '8b4a42', lod=1)
    annulus(m, x, z, 14, 14.6, Y+.04, 48, '6d7570', lod=1)
    # Rotunda drum: outer brick face with three cornices, pilaster strips.
    A = ring_pts(x, z, Ro, n)
    I = ring_pts(x, z, Ri, n)
    for i in range(n):
        j = (i+1) % n
        mid = tau*(i+.5)/n
        lu = cos(yaw)*cos(mid)+sin(yaw)*sin(mid)
        lv = -sin(yaw)*cos(mid)+cos(yaw)*sin(mid)
        # The entrance passage runs through the drum below Y+13.
        y0 = Y+13 if lv > 0 and abs(lu)*Ro < 5.2 else Y
        face_to(m, [lift(A[i], y0), lift(A[i], Y+34), lift(A[j], Y+34), lift(A[j], y0)],
                (A[i][0]+A[j][0]-2*x, 0, A[i][1]+A[j][1]-2*z), 'b48c67', 48)
    for yy, hh in ((Y+11, .9), (Y+22, .9), (Y+33.2, 1.0)):
        m.cyl(x, z, yy, Ro+.55, hh, STONE, 0, 0, n)
    for k in range(16):
        a = tau*k/16
        if abs((a-yaw-pi/2+pi)%tau-pi)>.64:
            column(m,x+(Ro+.47)*cos(a),z+(Ro+.47)*sin(a),Y,10.9,.72,'bca485')
    # Exposed limestone order around the stepped drum. The internal
    # coffers and oculus remain open and lit solely from above.
    for i in range(32):
        a=tau*(i+.5)/32
        if abs((a-yaw-pi/2+pi)%tau-pi)<.56:
            continue
        column(m,x+(Ro+.73)*cos(a),z+(Ro+.73)*sin(a), Y+11.9,21.2,.61,'d0bfa1')
        for h in (12,23):
            m.box(x+(Ro+.06)*cos(a-pi/32),z+(Ro+.06)*sin(a-pi/32),Y+h+.9,
                  2.85,.36,7.2,'965c40',40,a+pi/2,1)
    # Interior: eight bays (entrance, apse, six exedrae with column pairs).
    bays8 = [pi/2+yaw + k*pi/4 for k in range(8)]
    half = asin(4.6/Ri)

    def in_bay(a):
        for k, b in enumerate(bays8):
            d = (a-b+pi) % tau - pi
            if abs(d) < half:
                return k
        return None
    for i in range(n):
        j = (i+1) % n
        a = tau*(i+.5)/n
        k = in_bay(a)
        y0 = Y+13 if k is not None else Y
        face_to(m, [lift(I[i], y0), lift(I[i], Y+31), lift(I[j], Y+31), lift(I[j], y0)],
                (x-(I[i][0]+I[j][0])/2, 0, z-(I[i][1]+I[j][1])/2), 'd9cdb6', 0)
    for yy in (Y+12.6, Y+21.6, Y+30.6):
        annulus(m, x, z, Ri-.7, Ri, yy+.4, n, LIME)
        shell_band(m, x, z, [(Ri-.7, yy), (Ri-.7, yy+.4)], n, LIME, inward=True)
        annulus(m, x, z, Ri-.7, Ri, yy, n, LIME, down=True)
    for k, b in enumerate(bays8):
        g = F(m, x, z, b-pi/2)
        v0 = Ri*cos(half)
        if k == 0:
            # Entrance: through the drum and the intermediate block.
            g.quad([(-4.6, v0, Y+13), (4.6, v0, Y+13), (4.6, 31.6, Y+13), (-4.6, 31.6, Y+13)], (0, 0, -1), LIME)
            continue
        depth = 5.0 if k == 4 else 3.6
        g.quad([(-4.6, v0+depth, Y), (-4.6, v0+depth, Y+13), (4.6, v0+depth, Y+13), (4.6, v0+depth, Y)],
               (0, -1, 0), 'cbb79a' if k != 4 else '9c6d55')
        for s in (-1, 1):
            g.quad([(s*4.6, v0-.3, Y), (s*4.6, v0-.3, Y+13), (s*4.6, v0+depth, Y+13), (s*4.6, v0+depth, Y)],
                   (-s, 0, 0), 'd9cdb6')
        g.quad([(-4.6, v0-.3, Y+13), (4.6, v0-.3, Y+13), (4.6, v0+depth, Y+13), (-4.6, v0+depth, Y+13)],
               (0, 0, -1), LIME)
        if k != 4:
            for s in (-1, 1):
                cx, cz = g.xz(s*2.4, v0+.4)
                column(m, cx, cz, Y, 12.6, .55, 'c9b38a' if k % 2 else '8d6b5e', lod=1)
        else:
            g.box(0, v0+depth-1.2, Y, 5.4, 2, 1.1, 'a39784', 48, 1)
    # Coffered dome: five rows of 28 coffers, plain band to the oculus.
    C = Y+31
    rows = [.08+.19*k for k in range(6)]
    cols = 32
    for r_ in range(5):
        p0, p1 = rows[r_], rows[r_+1]
        for c_ in range(cols):
            t0, t1 = tau*c_/cols, tau*(c_+1)/cols

            def S(ph, th, rr=Ri):
                return (x+rr*cos(ph)*cos(th), C+rr*sin(ph), z+rr*cos(ph)*sin(th))
            dp, dt = (p1-p0)*.16, (t1-t0)*.16
            outer = [S(p0, t0), S(p0, t1), S(p1, t1), S(p1, t0)]
            inner = [S(p0+dp, t0+dt), S(p0+dp, t1-dt), S(p1-dp, t1-dt), S(p1-dp, t0+dt)]
            deep = [S(p0+dp*1.6, t0+dt*1.6, Ri+.75), S(p0+dp*1.6, t1-dt*1.6, Ri+.75),
                    S(p1-dp*1.6, t1-dt*1.6, Ri+.75), S(p1-dp*1.6, t0+dt*1.6, Ri+.75)]
            ctr = (x, C, z)
            for q in range(4):
                w_ = (q+1) % 4
                mid = [(outer[q][e]+inner[w_][e])/2 for e in range(3)]
                hint = (ctr[0]-mid[0], ctr[1]-mid[1], ctr[2]-mid[2])
                face_to(m, [outer[q], outer[w_], inner[w_], inner[q]], hint, 'd2c4ab', 0, 0)
                face_to(m, [inner[q], inner[w_], deep[w_], deep[q]], hint, 'c3b39a', 0, 1)
            mid = [(deep[0][e]+deep[2][e])/2 for e in range(3)]
            face_to(m, deep, (ctr[0]-mid[0], ctr[1]-mid[1], ctr[2]-mid[2]), 'bcae96', 0, 1)
    oc = 4.6
    ph_oc = acos(oc/Ri)
    prof = [(Ri*cos(ph), C+Ri*sin(ph)) for ph in np.linspace(0, rows[0], 2)]
    shell_band(m, x, z, prof, cols*2, 'd2c4ab', inward=True)
    prof = [(Ri*cos(ph), C+Ri*sin(ph)) for ph in np.linspace(rows[-1], ph_oc, 5)]
    shell_band(m, x, z, prof, cols*2, 'd2c4ab', inward=True)
    # Outer dome: six step rings, then a copper-covered ellipsoid to the oculus.
    outer = [(Ro, Y+34)]
    for k in range(6):
        outer += [(Ro-.6*k, Y+35+k), (Ro-.6*(k+1), Y+35+k)]
    A_, B_ = 26.08, 25.5
    for r_ in np.linspace(24.4, oc, 14)[1:]:
        outer.append((r_, C+B_*sqrt(max(0, 1-(r_/A_)**2))))
    shell_band(m, x, z, outer[:13], n, 'd8cdb6', mat=61)
    shell_band(m, x, z, outer[12:], n, '478f80', mat=61)
    yo_in = C+sqrt(Ri*Ri-oc*oc)
    yo_out = outer[-1][1]
    shell_band(m, x, z, [(oc, yo_in), (oc, yo_out)], 32, BRONZE, inward=True)
    annulus(m, x, z, oc, oc+.7, yo_out+.02, 32, BRONZE)
    for a in np.linspace(0, tau, 24, endpoint=False):
        # Copper batten rolls on the dome, visible at grazing light.
        pts = [(x+r_*cos(a), yy+.08, z+r_*sin(a)) for r_, yy in outer[12::3]]
        for s, e in zip(pts, pts[1:]):
            m.beam(s, e, .26, .22, '83b5a3', 33, 0)
    m.beacons.append((x+oc+.4, yo_out+.6, z, .7))
    m.beacons.append((x-oc-.4, yo_out+.6, z, .7))
    # Reflection proxies for the drum only; the oculus and interior stay open.
    for a in (0, pi/4):
        m.shells.append((x, Y+17, z, Ro*.83, 17, Ro*.83, cos(a), sin(a),
                         *[(c_/255)**2 for c_ in rgb('b48c67')], 1))
    # Intermediate block with a through passage (u |4.6|) and open bronze doors.
    for s in (-1, 1):
        f.box(s*10.8, 26.6, Y, 12.4, 10, 30, 'c8b391', 61)
    f.box(0, 26.6, Y+13, 9.2, 10, 17, 'c8b391', 61, bottom=True)
    for s in (-1, 1):
        f.box(s*4.4, 30.3, Y, .25, 4.4, 12.6, BRONZE, 33, 1)
        f.box(s*4.4, 31.45, Y, .5, .3, 13, STONE, 0, 1)
    f.box(0, 31.5, Y+13, 10, .4, .7, STONE, 0, 1)
    for yy in (Y+14.9, Y+29.2):
        f.box(0, 26.6, yy, 35.2, 10.6, .8, STONE, 0, 1)
    def pediment(front, back, base, half, rise, tympanum):
        # The generic roof runs its ridge along the longest dimension. A
        # temple portico must instead present the triangle along the approach.
        for sign in (-1,1):
            tip = sign*half
            f.quad([(0,back,base+rise),(tip,back,base),(tip,front,base),
                    (0,front,base+rise)], (sign,0,1),'456e67',33)
            for offset,drop,depth,col in ((.05,-.04,.57,LIME),(.22,-.58,.21,'a59577')):
                m.beam(f.p(tip,front+offset,base+drop),
                       f.p(0,front+offset,base+rise+drop),.68,depth,col,61,0)
            for u in np.arange(1,half-.65,.84):
                yy = base+rise*(1-u/half)
                f.box(sign*u,front+.16,yy-1.06,.42,.43,.39,LIME,0,1)
            for v in np.arange(back+.85,front-.4,1.4):
                m.beam(f.p(tip,v,base+.06),f.p(0,v,base+rise+.06),.085,.12,'6f9183',33,1)
        for v,normal in ((front,1),(back,-1)):
            f.quad([(-half,v,base),(0,v,base+rise),(half,v,base)],
                   (0,normal,0),tympanum,61)
        m.beam(f.p(0,back,base+rise+.12),f.p(0,front,base+rise+.12),.48,.35,COPPER,33,0)
        f.box(0,front+.22,base-.17,2*half+.74,.74,.35,LIME,0)
    pediment(32,20.8,Y+30,17.8,5.2,'b9a282')
    # Portico: 8 grey granite fronts, inner rows of rose granite form 3 aisles.
    for u in np.arange(-15.75, 15.8, 4.5):
        cx, cz = f.xz(u, 44.6)
        column(m, cx, cz, Y, 14.9, .78, GRANITE)
    for v in (40.1, 35.6):
        for u in (-15.75, -6.75, 6.75, 15.75):
            cx, cz = f.xz(u, v)
            column(m, cx, cz, Y, 14.9, .78, '998f83')
    f.box(0, 39.1, Y+14.9, 35, 15.6, 2.0, STONE, 61, 0, bottom=True)
    f.box(0, 39.1, Y+16.9, 35, 15.6, 1.2, 'e8dcc3', 61, 0)
    f.box(0, 39.2, Y+18.1, 36.4, 16.4, .8, LIME, 61, 0, bottom=True)
    for u in (-11.25, 0, 11.25):
        f.box(u, 39.1, Y+14.5, .9, 15.6, .4, 'c9b28c', 0, 1)
    pediment(47.4,31.8,Y+18.9,18.2,7.4,'b9a88d')
    for u in (-14,-6,6,14):
        f.box(u,47.81,Y+18.95,.65,.27,.17,BRONZE,33,1)
        f.box(u,47.81,Y+19.12,.49,.20,.045,'ffcf96',47,1)
    # Recessed bronze sun disc and raised radial spokes on the limestone field.
    for j in range(32):
        a,b = j*tau/32,(j+1)*tau/32
        def ray(t,r,v):
            return f.p(r*cos(t),v,Y+21.94+r*sin(t))
        m.face([ray(a,0,47.48),ray(a,1.25,47.48),ray(b,1.25,47.48)],GOLD,61)
        m.beam(ray(a,1.25,47.5),ray(a,1.56+.44*(j%2),47.5),.075,.12,GOLD,33)
    for u in np.arange(-16.5,16.6, .8):
        f.box(u,46.98,Y+17.73,.44,.48,.36,LIME,0,1)
    # Steps across the full portico front, down to the paving.
    vend = steps_to(m, f, 0, 47.2, 35, Y, out=1, col='cdbfa6', tread=.4)
    # Rear sacristy: two storeys, service door and steps to the north lane.
    sac = Block(m, sacristy, [4.2, 3.6], 'b48c67', LIME, base=Y)

    def sac_rule(what, i, g, L, ctx):
        if what == 'role':
            mid = Point(g.xz(L/2, -1))
            return 'party' if mid.distance(Point(x, z)) < Ro+.5 else 'wall'
        k, y0, y1, role = ctx
        ops = bays(1.2, L-1.2, 3.2, .9, y0+1.1, y1-.7, 'win')
        if k == 0 and L < 15 and L > 13 and Point(g.xz(L/2, 0)).distance(Point(x, z)) > 30:
            ops = [(L/2, 1.5, y0, y0+2.6, 'door', True)] + [o for o in ops if abs(o[0]-L/2) > 1.8]
        return ops
    sac.build(sac_rule, quoin=.7)
    m.prism(sacristy.buffer(.4, join_style=2), sac.eave, sac.eave+.9, LIME, 0)
    steps_to(m, F(m, *f.xz(0, -34), yaw), 0, 0, 2.2, Y, out=-1)
    # Paving inside the cleared civic patch; podium and houses excluded.
    paved = r.civic.intersection(r.temple.buffer(1)).difference(plan).difference(sacristy)
    paved = paved.difference(sh.union_all(houses).buffer(.2))
    drape(m, paved, 'cfbda5', 46, .21)
    for a in (-.9, -.3, .3, .9):
        X, Z = f.xz(26*sin(a)+0, 50+abs(a)*4)
        if r.temple.contains(Point(X, Z)):
            m.lamp(X, Z, m.ground(X, Z))
    from register150 import choose, record
    fam = choose(m, plan, ['rotunda-temple'])
    access = [f.xz(0, v) for v in (31.6, 47.2, vend)]
    record(m, plan, '万神殿式圆厅神殿', fam, '1820年代新古典推定；19世纪末加后部圣器室',
           'Pantheon Rome：内径=内高43.3m，8×3门廊，过渡体，敞开眼窗；Note09要求更高',
           '1（圆厅内高53m）', '门廊前排8柱、内两排各4柱成三廊；内环8跨（入口、后殿、6个壁龛）',
           '砖面鼓座、石灰石檐口、灰色与暖灰花岗岩柱、铜皮穹顶、青铜门和眼窗环',
           '正门朝南（门廊对南侧巷口），后勤门在北侧圣器室通北巷',
           '六道阶梯环后铜皮椭球穹顶，敞开眼窗；门廊和过渡体为两重山花',
           '148位置与朝向保留；路面改砖铺', '单体地标，无同族',
           door=access[0], curb=access[-1], access=access, height=yo_out-lo)


# ---------------------------------------------------------------- hall
def city_hall(m, houses):
    A, B, C = (1291., -2840.), (1363., -2833.), (1336., -2723.)
    tri = orient(Polygon([A, B, C]), 1)
    setback = 2.2
    outer = tri.buffer(-setback, join_style=2)

    def unit(p, q):
        L = hypot(q[0]-p[0], q[1]-p[1])
        return (q[0]-p[0])/L, (q[1]-p[1])/L
    ring = contour(tri)

    def edge(p, q):
        # The CCW edge that joins p and q, so strip() measures inward.
        for a, b in pairs(ring):
            if {a, b} == {p, q}:
                return a, b
    dCA, dCB = unit(C, A), unit(C, B)
    N = outer.intersection(strip(*edge(A, B), 0, setback+14))
    W = outer.intersection(strip(*edge(C, A), 0, setback+11)).difference(N).intersection(halfplane(C, dCA, 47))
    E = outer.intersection(strip(*edge(B, C), 0, setback+11)).difference(N).difference(W).intersection(
        halfplane(C, dCB, 57.5))
    # Drop collinear spikes left by the subtraction before walls are traced.
    W, E, N = [orient(max(parts(g.buffer(-.02, join_style=2).buffer(.02, join_style=2)),
                          key=lambda q: q.area).simplify(.05), 1) for g in (W, E, N)]
    # Cross street kept as two vaulted passages (Note 28 block, 148 streets).
    passW = (C[0]+dCA[0]*53.8, C[1]+dCA[1]*53.8)
    passE = (C[0]+dCB[0]*65.0, C[1]+dCB[1]*65.0)

    def through(pt, d, w=5.0):
        n = (-d[1], d[0])
        return Polygon([(pt[0]+d[0]*w/2+n[0]*40, pt[1]+d[1]*w/2+n[1]*40),
                        (pt[0]-d[0]*w/2+n[0]*40, pt[1]-d[1]*w/2+n[1]*40),
                        (pt[0]-d[0]*w/2-n[0]*40, pt[1]-d[1]*w/2-n[1]*40),
                        (pt[0]+d[0]*w/2-n[0]*40, pt[1]+d[1]*w/2-n[1]*40)])
    pW, pE = through(passW, dCA), through(passE, dCB)
    built = []
    from register150 import choose, record

    def roles(g):
        def rule(what, i, f, L, ctx):
            mid = Point(f.xz(L/2, .3))
            if what == 'role':
                for other in built:
                    if other is not g and other.buffer(.3).contains(Point(f.xz(L/2, -.15))):
                        return 'party'
                if mid.distance(tri.exterior) < setback+.8:
                    return 'street'
                return 'court'
            return None
        return rule

    def wing(g, storeys, wall, trim, kind):
        b = Block(m, g, storeys, wall, trim)
        cut = pW if kind == 'W' else pE if kind == 'E' else None
        if cut is not None:
            b.cut(cut, b.base+5.4, 'ground')
        base_rule = roles(g)
        court_cut = []
        if kind == 'W':
            # Ground-floor loggia behind an open arcade along the court.
            for a, c, L, yaw in b.edges():
                f = F(m, a[0], a[1], yaw)
                if base_rule('role', 0, f, L, None) == 'court':
                    band = strip(a, c, b.R-.05, b.R+3.4, 0).difference(pW.buffer(.6))
                    court_cut.append(band)
            for band in court_cut:
                b.cut(band, b.levels[1], b.base)

        def rule(what, i, f, L, ctx):
            role = base_rule('role', i, f, L, None)
            if what == 'role':
                return role
            k, y0, y1, _ = ctx
            h = y1-y0
            special = []
            if cut is not None and k == 0:
                c0 = Point(f.xz(0, 0))
                line = LineString([f.xz(0, .1), f.xz(L, .1)])
                hit = line.intersection(cut)
                if not hit.is_empty:
                    uc = LineString([f.xz(0, .1), f.xz(L, .1)]).project(hit.centroid)
                    special.append((uc, 4.6, b.lo-1, b.base+3.2, 'open', True))
            ops = []
            if kind == 'N':
                pitch = 4.3
                spec = [(1.5, 1.2, 2.4, False), (2.0, 1.0, 5.0, True), (1.5, .9, 2.6, False), (1.1, .7, 1.4, False)][k]
                w, sill, hh, arch = spec
                ops = bays(1.2, L-1.2, pitch, w, y0+sill, y0+sill+hh, 'win', arch)
            elif kind == 'W':
                if role == 'court' and k == 0 and L > 30:
                    ops = bays(1.2, L-1.2, 4.0, 3.0, y0, y0+2.6, 'open', True)
                else:
                    ops = bays(1.2, L-1.2, 3.4, 1.3, y0+.95, y0+h-.95, 'win', k == 1)
            else:
                if k == 0:
                    ops = bays(1.2, L-1.2, 5.2, 2.6, y0+.6, y0+3.4, 'win', True)
                elif k == 1 and role == 'court':
                    ops = bays(1.2, L-1.2, 3.6, 1.3, y0, y0+2.7, 'door', False)
                else:
                    ops = bays(1.2, L-1.2, 3.6, 1.2, y0+.9, y0+h-.9, 'win')
            if role == 'street' and k == 0 and L > 25 and kind in 'WE':
                mid = L*(.32 if kind == 'W' else .5)
                ops = [o for o in ops if abs(o[0]-mid) > 2.6]
                special.append((mid, 1.8, y0, y0+3.2, 'door', True))
            if role == 'court' and kind == 'N' and k == 0:
                ops = [o for o in ops if abs(o[0]-L/2) > 9.5]
            for s in special:
                ops = [o for o in ops if abs(o[0]-s[0]) > (o[1]+s[1])/2+.6]
            return ops+special
        b.build(rule)
        built.append(g)
        return b
    n_ = wing(N, [5.2, 6.4, 4.4, 3.6], 'b86b4a', 'e0cfae', 'N')
    w_ = wing(W, [4.6, 4.0, 4.0, 3.4], 'a8603f', 'dccaa8', 'W')
    e_ = wing(E, [4.6, 4.0, 4.0, 3.4], 'b5735a', 'd7c2a0', 'E')
    roof(m, N, n_.eave, 7.5, '42665d', 'b86b4a')
    roof(m, W, w_.eave, 6.0, '4d5f63', 'a8603f', stepped='dccaa8')
    roof(m, E, e_.eave, 6.0, '6c4d40', 'b5735a', stepped='d7c2a0')
    for b, col in ((n_, 'b86b4a'), (w_, 'a8603f'), (e_, 'b5735a')):
        m.shell(b.g, b.base, b.eave+2, col, 3)
    # Street doors: steps down from the raised ground floor.
    doors = {}
    for b, frac in ((w_, .32), (e_, .5)):
        for a, c, L, yaw in b.edges():
            f = F(m, a[0], a[1], yaw)
            if Point(f.xz(L/2, .3)).distance(tri.exterior) < setback+.8 and L > 25:
                vend = steps_to(m, f, L*frac, 0, 2.4, b.base, out=-1)
                doors[id(b)] = [f.xz(L*frac, v) for v in (0, vend, vend-.4)]
    # Chimneys on the party walls and ridges; E wing gallery on brackets.
    for b in (n_, w_, e_):
        x, z, w, d, ang = basis(b.g)
        for s in (-.3, .3):
            X, Z = x+cos(ang+pi/2)*d*s, z+sin(ang+pi/2)*d*s
            m.box(X, Z, b.eave+2, 1.1, 2.2, 7.4 if b is n_ else 6.0, '8e4a35', 48, ang, 1)
            m.box(X, Z, b.eave+(9.4 if b is n_ else 8), 1.4, 2.5, .3, LIME, 0, ang, 1)
    for a, c, L, yaw in e_.edges():
        f = F(m, a[0], a[1], yaw)
        if roles(E)('role', 0, f, L, None) == 'court':
            y = e_.levels[1]
            f.box(L/2, -.8, y-.25, L-3, 1.6, .25, '6f5a47', 0, 0, bottom=True)
            for u in np.arange(2.4, L-2, 2.4):
                f.box(u, -1.55, y, .07, .07, 1.05, IRON, 0, 2)
                m.beam(f.p(u, -.05, y-1.3), f.p(u, -1.5, y-.3), .14, .14, IRON, 0, 1)
            f.box(L/2, -1.55, y+1.0, L-3, .08, .07, IRON, 0, 2)
    # Clock tower: frontispiece on the council range, facing the narrow end.
    x0, z0 = ((A[0]+B[0])/2, (A[1]+B[1])/2)
    ab = unit(A, B)
    nrm = (-ab[1], ab[0]) if tri.contains(Point(x0-ab[1], z0+ab[0])) else (ab[1], -ab[0])
    inner_off = setback+14
    tc = (x0+nrm[0]*(inner_off-3.5), z0+nrm[1]*(inner_off-3.5))
    tyaw = atan2(ab[1], ab[0])
    tg = orient(Polygon(rect(tc[0], tc[1], 13, 13, tyaw)), 1)
    tw = Block(m, tg, [6.2, 5.8, 5.8, 5.8, 5.8, 5.8], 'a65439', 'e0cfae', base=n_.base)

    def trule(what, i, f, L, ctx):
        fwd = Point(f.xz(L/2, -2))
        if what == 'role':
            return 'party' if N.buffer(-.4).contains(fwd) else 'tower'
        k, y0, y1, _ = ctx
        facing = fwd.distance(Point(C)) < Point(f.xz(L/2, 2)).distance(Point(C))
        if k == 0 and facing:
            return [(L/2, 3.6, y0, y0+4.2, 'door', True)]
        if k in (2, 4):
            return [(L/2, 1.2, y0+1.2, y0+3.8, 'win', True)]
        if k == 1:
            return [(L/2-2.6, .9, y0+1.2, y0+3.6, 'win', True), (L/2+2.6, .9, y0+1.2, y0+3.6, 'win', True)]
        return [(L/2, .5, y0+1.5, y0+3.6, 'slit', False)]
    tw.build(trule, quoin=1.3)
    for a, c, L, yaw in tw.edges():
        f = F(m, a[0], a[1], yaw)
        if trule('role', 0, f, L, None) == 'tower':
            fwd = Point(f.xz(L/2, -2))
            if fwd.distance(Point(C)) < Point(f.xz(L/2, 2)).distance(Point(C)):
                vend = steps_to(m, f, L/2, 0, 4.6, tw.base, out=-1)
                doors[id(n_)] = [f.xz(L/2, v) for v in (0, vend, vend-.4)]
                f.box(L/2, -.9, tw.base+4.9, 5.8, 1.8, .4, LIME, 0, 1, bottom=True)
    top = tw.eave
    tf = F(m, tc[0], tc[1], tyaw)
    # Clock stage: four dials with hands set at different minutes per face.
    for k_, ang in enumerate((0, pi/2, pi, 3*pi/2)):
        g = F(m, tc[0], tc[1], tyaw+ang)
        X, Z = g.xz(0, -6.7)
        cy = top-4.2
        for i in range(24):
            t0, t1 = tau*i/24, tau*(i+1)/24
            g.quad([(0, -6.66, cy), (2.3*cos(t0), -6.66, cy+2.3*sin(t0)), (2.3*cos(t1), -6.66, cy+2.3*sin(t1))],
                   (0, -1, 0), 'f2ead6', 0, 0)
        g.box(0, -6.6, cy-2.55, 5.4, .2, 5.1, GOLD, 0, 1)
        m.beam(g.p(0, -6.8, cy), g.p(.0, -6.8, cy+1.7), .12, .06, IRON, 0, 2)
        m.beam(g.p(0, -6.82, cy), g.p(1.1*cos(k_), -6.82, cy+1.1*sin(k_)), .16, .06, IRON, 0, 2)
    # Open belfry: four corner piers, an arch on each face, bell inside.
    yb = top+.6
    tf.box(0, 0, top, 14, 14, .6, LIME, 0, 0)
    for su in (-1, 1):
        for sv in (-1, 1):
            tf.box(su*5.4, sv*5.4, yb, 2.6, 2.6, 8.4, 'a65439', 48)
    for ang in (0, pi/2, pi, 3*pi/2):
        g = F(m, tc[0], tc[1], tyaw+ang)
        arch_faces(g, 0, 4.1, yb+4.2, 4.1, -6.7, -4.1, yb+8.4, 'a65439', LIME, 10)
        g.box(0, -5.4, yb, 8.2, .3, 1.1, LIME, 0, 1)
    tf.box(0, 0, yb+8.4, 14.2, 14.2, 1.0, LIME, 0, 0, bottom=True)
    m.cyl(tc[0], tc[1], yb+4.0, 1.5, 1.6, BRONZE, 33, 1, 12, .8)
    m.cyl(tc[0], tc[1], yb+2.2, 1.9, 1.8, BRONZE, 33, 1, 12, 1.5)
    tf.box(0, 0, yb+5.6, 7.6, .5, .5, '5b4632', 0, 1)
    ys = yb+9.4
    m.cyl(tc[0], tc[1], ys, 5.2, 3.2, COPPER, 33, 0, 8)
    m.cyl(tc[0], tc[1], ys+3.2, 5.6, .5, LIME, 0, 1, 8)
    m.cyl(tc[0], tc[1], ys+3.7, 5.2, 4.0, COPPER, 33, 0, 8, 2.2)
    m.cyl(tc[0], tc[1], ys+7.7, 2.2, 3.0, COPPER, 33, 0, 8)
    for i in range(8):
        a = tau*(i+.5)/8
        m.box(tc[0]+2.25*cos(a), tc[1]+2.25*sin(a), ys+8.1, .9, .2, 1.8, DARK, 0, a+pi/2, 1)
    m.cyl(tc[0], tc[1], ys+10.7, 2.4, .4, LIME, 0, 1, 8)
    m.cyl(tc[0], tc[1], ys+11.1, 2.2, 7.6, COPPER, 33, 0, 8, 0)
    m.cyl(tc[0], tc[1], ys+18.6, .28, 1.6, GOLD, 33, 2, 6, .05)
    m.beacons.append((tc[0], ys+20.4, tc[1], .75))
    m.shell(tg, tw.base, ys+18, 'a65439', 3)
    # Court and forecourt: sand (Note 28). Apron to the dead-ended streets.
    gate_s = 18.0
    court = outer.intersection(halfplane(C, ((dCA[0]+dCB[0])/2/cos(.3046), (dCA[1]+dCB[1])/2/cos(.3046)), gate_s))
    court = court.difference(sh.union_all([N, W, E, tg]))
    hall_patch = r.civic.intersection(r.hall.buffer(1))
    drape(m, court.intersection(hall_patch), 'd8c294', 48, .21)
    apron = hall_patch.difference(sh.union_all([N, W, E, tg])).difference(court)
    apron = apron.difference(sh.union_all(houses).buffer(.2))
    drape(m, apron, 'b9ad98', 46, .21)
    # Arcaded screens along both edges, apex gate on the bisector.
    bis = ((dCA[0]+dCB[0]), (dCA[1]+dCB[1]))
    bl = hypot(*bis)
    bis = (bis[0]/bl, bis[1]/bl)
    for (P0, P1), stop in (((C, A), 47.0), ((B, C), 57.5)):
        a, b2 = edge(P0, P1)
        L0 = hypot(b2[0]-a[0], b2[1]-a[1])
        yaw = atan2(b2[1]-a[1], b2[0]-a[0])
        f = F(m, a[0], a[1], yaw)
        # Map distances measured from C onto this edge's u axis.
        fromC = (lambda s: s) if a == C else (lambda s: L0-s)
        s0, s1 = gate_s/cos(.3046), stop
        u0, u1 = sorted((fromC(s0), fromC(s1)))
        lo_, hi_ = m.range(Polygon([f.xz(u0, setback), f.xz(u1, setback), f.xz(u1, setback+.9), f.xz(u0, setback+.9)]))
        y0 = hi_+.1
        n = max(1, int((u1-u0)//3.6))
        step = (u1-u0)/n
        for i in range(n+1):
            u = u0+step*i
            f.box(u, setback+.45, lo_-.3, .9, .9, y0+3.4-lo_+.3, 'a8603f', 48)
            f.box(u, setback+.45, y0, 1.1, 1.1, .4, LIME, 0, 1)
        for i in range(n):
            uc = u0+step*(i+.5)
            arch_faces(f, uc, step/2-.45, y0+2.0, min(1.4, step/2-.45), setback, setback+.9, y0+3.4, 'a8603f', LIME, 8)
        f.box((u0+u1)/2, setback+.45, y0+3.4, u1-u0+.9, .9, 1.2, 'a8603f', 48)
        f.box((u0+u1)/2, setback+.45, y0+4.6, u1-u0+1.3, 1.3, .3, LIME, 0, 0)
    gp = (C[0]+bis[0]*gate_s, C[1]+bis[1]*gate_s)
    gyaw = atan2(bis[1], bis[0])+pi/2
    g = F(m, gp[0], gp[1], gyaw)
    lo_, hi_ = m.range(Polygon(rect(gp[0], gp[1], 9, 1.4, gyaw)))
    half = 2*gate_s*.3145/2 - setback
    for s in (-1, 1):
        g.box(s*(half+1.9)/2, 0, lo_-.3, half-1.9, 1.4, hi_+8.4-lo_, 'a8603f', 48)
    arch_faces(g, 0, 1.9, hi_+3.6, 1.9, -.7, .7, hi_+6.2, 'a8603f', LIME, 10)
    g.box(0, 0, hi_+6.2, 3.8, 1.4, 2.2, 'a8603f', 48)
    g.box(0, 0, hi_+8.4, 2*half+.6, 1.8, .45, LIME, 0, 0)
    g.box(0, 0, hi_+8.85, 3, .8, 1.6, 'a8603f', 48, 1)
    for s in (-1, 1):
        cx, cz = g.xz(s*(half-.6), -1.4)
        m.lamp(cx, cz, m.ground(cx, cz))
    for b, use, lv, fam_pool, entry, chg in (
            (n_, '市政厅议事翼（钟楼）', '4+阁楼，钟楼塔身6段', ['raadhus-council'],
             '主门在钟楼底朝三角院和南端窄口；后勤门在北街面西端',
             '原建；20世纪钟面电气化'),
            (w_, '市政厅西翼办公', '4', ['raadhus-wing'],
             '街门朝西街（台阶）；院侧底层开敞拱廊；跨街拱道接旧横街',
             '拱廊原为市场廊，后封二层'),
            (e_, '市政厅东翼法庭与登记处', '4', ['raadhus-wing'],
             '街门朝东街；二层院侧外廊；拱道接旧横街东段',
             '外廊为19世纪加建')):
        fam = choose(m, b.g, fam_pool)
        access = doors[id(b)]
        record(m, b.g, use, fam, '1650年代重建推定', 'Nordic brick rådhus：Bergen Rådhus旧楼、Stavanger三角街区；148定位',
               lv, f'{max(int(b.g.exterior.length//8), 4)}跨/面', '红砖墙、砂岩线脚与转角石、石板/铜瓦屋面',
               entry, '人字坡，南端阶梯山墙；北翼屋面开老虎窗位与烟囱', chg,
               '特许成组：三翼围合同一三角院，彼此色阶与窗型不同',
               door=access[0], curb=access[-1], access=access,
               height=b.eave-b.lo)


# ---------------------------------------------------------------- castle
def castle(m, houses, route):
    H = p.a.history
    obj = H['castle']
    g = orient(G(obj), 1)
    lo, y = m.range(g)
    turrets = [G(t) for t in obj['turrets']]
    entrance = next(G(q) for q in p.P['paths'] if G(q).crosses(g))
    rise = 3.32
    thick = 5.6
    wall_top = y+11.5
    gate = None
    for a, b in pairs(contour(g)):
        line = LineString([a, b])
        L, yaw = west.edge(a, b)
        f = F(m, a[0], a[1], yaw)
        spans = [(8, L-8)]
        if line.intersects(entrance):
            t = line.project(line.intersection(entrance))
            spans = [(8, t-7.2), (t+7.2, L-8)]
            gate = (f, t)
        for t0, t1 in spans:
            if t1-t0 < 1:
                continue
            for k in range(int(np.ceil((t1-t0)/14))):
                u0 = t0+(t1-t0)*k/np.ceil((t1-t0)/14)
                u1 = t0+(t1-t0)*(k+1)/np.ceil((t1-t0)/14)
                seg = Polygon([f.xz(u0, 0), f.xz(u1, 0), f.xz(u1, thick), f.xz(u0, thick)])
                slo = m.range(seg)[0]-1.5
                um = (u0+u1)/2
                # Battered talus, outer leaf with embrasures, core, wall walk.
                f.quad([(u0, -1.6, slo), (u1, -1.6, slo), (u1, 0, y+1.6), (u0, 0, y+1.6)], (0, -1, .5), 'a39784', 48)
                f.box(um, thick/2+.3, slo, u1-u0, thick-.6, wall_top-slo, west.STONE, 48)
                skin(f, u0, u1, y+1.6, wall_top, .6,
                     [(um, .32, y+5.2, y+7.0, 'slit', False)], west.STONE, LIME, 48)
                f.box(um, .3, slo, u1-u0, .6, y+1.6-slo, west.STONE, 48)
                f.box(um, thick/2, wall_top-.02, u1-u0, thick-1.4, .08, 'a89a86', 46, 1)
                f.box(um, .1, wall_top, u1-u0, 1.0, 1.1, 'b7a58a', 48, 0)
                for i in range(int((u1-u0)//2.8)):
                    uc = u0+1.4+2.8*i
                    f.box(uc, .1, wall_top+1.1, 1.5, 1.0, 1.35, 'b7a58a', 48, 1)
                    f.box(uc+.05, -.35, wall_top-.75, .5, .7, .75, 'a39784', 48, 2)
                f.box(um, thick-.35, wall_top, u1-u0, .5, .9, 'b7a58a', 48, 1)
        m.shell(Polygon([f.xz(8, 0), f.xz(L-8, 0), f.xz(L-8, thick), f.xz(8, thick)]), lo, wall_top, west.STONE)
    from register150 import choose, record
    # Gatehouse straddling the east curtain; passage open front to back.
    f, t = gate
    gy = m.ground(*f.xz(t, 2))
    for s in (-1, 1):
        f.box(t+s*4.9, 2.3, lo-1.5, 4.6, 12.6, y+19-lo+1.5, 'b3a189', 48)
    spring = gy+4.4
    arch_faces(f, t, 2.6, spring, 2.6, -4, 8.6, spring+3.0, 'b3a189', LIME, 12)
    f.box(t, 2.3, spring+3.0, 5.2, 12.6, y+19-spring-3, 'b3a189', 48, bottom=True)
    for i in range(6):
        f.box(t-2.2+i*.88, -2.6, spring+1.2, .12, .16, 4.0, IRON, 33, 1)
    for j in range(3):
        f.box(t, -2.6, spring+1.4+j*1.3, 5.2, .16, .12, IRON, 33, 1)
    skin(F(m, *f.xz(t-7.2, -4.5), f.yaw), 0, 14.4, y+8, y+17, .5,
         [(4.4, 1.2, y+10, y+12.6, 'win', True), (10.0, 1.2, y+10, y+12.6, 'win', True),
          (7.2, .5, y+14, y+16, 'slit', False)], 'b3a189', LIME)
    f.box(t, 2.3, y+19, 15, 13.4, .5, LIME, 0, 0)
    for i in range(6):
        f.box(t-6.2+i*2.48, -3.9, y+19.5, 1.4, .9, 1.4, 'b3a189', 48, 1)
    for s in (-1, 1):
        cx, cz = f.xz(t+s*7, -4)
        m.cyl(cx, cz, y+12.5, 1.2, 1.2, 'a39784', 48, 1, 8, 1.9)
        m.cyl(cx, cz, y+13.7, 1.9, 5.3, 'b3a189', 48, 0, 8)
        m.cyl(cx, cz, y+19, 2.2, 4.2, COPPER, 33, 0, 8, 0)
    drape(m, entrance.buffer(1.7, cap_style=2).intersection(g.buffer(6)), 'a89a86', 46, .23)
    gfoot = Polygon([f.xz(t-7.2, -4), f.xz(t+7.2, -4), f.xz(t+7.2, 8.6), f.xz(t-7.2, 8.6)])
    # Follow the surveyed approach from the arch to the outer paving seam.
    mouth = LineString([f.xz(t+s, -4) for s in (-2.6, 2.6)])
    access = [entrance.intersection(edge).coords[0] for edge in (mouth, g.buffer(6).boundary)]
    record(m, gfoot, '城堡门楼', choose(m, gfoot, ['castle-gatehouse']), '1580年代推定',
           'Kronborg 门楼与吊闸；146入口路径', '3', '1通道+2层窗', '砂岩、铸铁吊闸、铜帽角楼',
           '东侧引道穿过拱道入内院', '雉堞平台，两角悬挑角楼', '原建', '',
           door=access[0], curb=access[-1], access=access, height=y+19-lo)
    # Six towers per the approved heights (+4-6 storeys, keep_rise 3.32).
    cx0, cz0 = g.centroid.coords[0]
    for index, tg in enumerate(turrets):
        tg = orient(tg, 1)
        x, z = tg.centroid.coords[0]
        rr = max(hypot(u-x, v-z) for u, v in contour(tg))
        tlo = m.range(tg)[0]-1
        top = y+[23, 20, 26, 21, 19, 25][index]+rise*[4, 5, 6, 4, 5, 6][index]
        tb = Block(m, tg, [], 'ae9376', 'cdba9e', lo=tlo, base=tlo)
        tb.levels = [tlo] + [y+1.6+6*k for k in range(1, int((top-y-1.6)//6))] + [top]
        tb.levels = sorted(set(tb.levels))
        tb.levels = [tlo, y+1.6] + [l for l in tb.levels if l > y+4]
        tb.eave = top

        def trule(what, i, f, L, ctx, x=x, z=z):
            mid = Point(f.xz(L/2, -1))
            if what == 'role':
                return 'party' if g.buffer(-thick).contains(mid) and False else 'wall'
            k, y0, y1, _ = ctx
            inward = mid.distance(Point(cx0, cz0)) < hypot(x-cx0, z-cz0)
            if k == 0:
                return [(L/2, 1.6, y0, y0+2.8, 'door', True)] if inward and i % 4 == 0 else []
            if y1-y0 < 2.5:
                return []
            if k >= 3 and inward:
                return [(L/2, 1.1, y0+1.1, y1-1.1, 'win', True)]
            return [(L/2, .34, y0+1.4, y0+3.0, 'slit', False)]
        tb.build(trule, quoin=.7)
        m.shell(tg, tlo, top, 'ae9376')
        m.prism(tg.buffer(1.2).difference(tg.buffer(-.9)), tlo, y+1.6, '9c8d78', 48)
        m.cyl(x, z, y+2, rr+.68, .67, LIME, 0, 2, 8)
        # Machicolated parapet ring on corbels.
        for a, b in pairs(contour(tg)):
            L, yaw = west.edge(a, b)
            fq = F(m, a[0], a[1], yaw)
            for u in np.arange(.8, L-.4, 1.5):
                fq.box(u, -.35, top-1.8, .5, .7, 1.2, 'a39784', 48, 2)
        ring = tg.buffer(.9, join_style=2).difference(tg.buffer(-.5, join_style=2))
        m.prism(ring, top-.6, top+1.2, 'c9ac86', 48)
        if index in (1, 4):
            # Open fighting platform with crenels and a stair-head cap.
            for a, b in pairs(contour(tg.buffer(.9, join_style=2))):
                L, yaw = west.edge(a, b)
                west.merlons(m, at(*a, yaw), yaw, 0, L, top+1.2, .4, 2.6)
            m.plane(tg.buffer(-.5, join_style=2), top+.2, 'a89a86', 46)
            m.cyl(x, z, top+.2, 2.6, 3.4, 'ae9376', 48, 0, 8)
            west.spire(m, x, z, top+3.6, 3.2, 5.5, 8, COPPER)
        else:
            sp = [18, 0, 22, 16, 0, 21][index]
            west.spire(m, x, z, top+1.2, rr+1.2, sp, 8, COPPER)
            for i in range(4):
                a = tau*i/4+pi/8
                m.box(x+(rr*.75)*cos(a), z+(rr*.75)*sin(a), top+3.4, 1.2, .9, 1.6, COPPER, 33, a+pi/2, 2)
            if index in (2, 5):
                west.pennant(m, x, z, top+sp+2.05, 1.26)
        peak = top+10 if index in (1,4) else top+sp+2.05
        if index in (2,5):
            peak += 2.78*1.26-.34
        if peak>=78:
            m.beacons.append((x,peak,z,.75))
        record(m, tg, '城堡塔楼', choose(m, tg, ['castle-tower']), '1550–1590推定',
               'Kronborg / Visby 角塔；146塔位', f'{len(tb.levels)-1}段', '8面',
               '灰岩、砂岩带、铜尖顶', '内院侧底层门，城墙走道层两侧门', '铜锥尖顶或雉堞平台',
               '147加4–6层', '特许成组：六角城堡角塔，同一防御体系', height=peak-tlo)
    # Inner ranges at the 147 positions, raised as approved.
    x, z, _, _, yaw = basis(g)
    yaw -= pi/2
    q = at(x, z, yaw)
    bailey = g.buffer(-thick, join_style=2).difference(sh.union_all(turrets))
    specs = [
        ('palace', 0, -11, 74, 18, 21+5*rise, 12, 'c49364', '53616a'),
        ('gallery', 3, 15, 48, 11, 14+4*rise, 6, 'c79f79', '934d39'),
        ('keep', -32, 8.25, 22, 20.5, 32+6*rise, 13, 'ac7858', '3d6a63'),
    ]
    blocks = {}
    for name, u, v, w, d, h, rs, wall, slate in specs:
        a, _, b = q(u, v, 0)
        fp = orient(Polygon(rect(a, b, w, d, yaw)), 1)
        if name != 'keep':
            fp = fp.difference(blocks['keep'].g.buffer(.01)) if 'keep' in blocks else fp
        blocks[name] = fp
    # Build keep first so the others butt against it.
    order = ['keep', 'palace', 'gallery']
    made = {}
    for name in order:
        _, u, v, w, d, h, rs, wall, slate = next(s for s in specs if s[0] == name)
        a, _, b = q(u, v, 0)
        fp = orient(Polygon(rect(a, b, w, d, yaw)), 1)
        for other in made.values():
            fp = fp.difference(other.g.buffer(.02))
        fp = orient(max(parts(fp), key=lambda s: s.area), 1)
        blo = m.range(fp)[0]
        if name == 'palace':
            storeys = [5.0, 7.0] + [4.2]*5 + [h-33]
        elif name == 'gallery':
            storeys = [5.2, 6.0, 4.2, 4.2, h-19.6]
        else:
            storeys = [6.0] + [5.0]*int((h-6)//5) + [h-6-5*int((h-6)//5)]
        storeys = [s for s in storeys if s > .8]
        b = Block(m, fp, storeys, wall, LIME, lo=blo, base=y)
        if name == 'gallery':
            for a1, c1, L, yw in b.edges():
                ff = F(m, a1[0], a1[1], yw)
                if Point(ff.xz(L/2, -2)).distance(Point(cx0, cz0)) < Point(ff.xz(L/2, 2)).distance(Point(cx0, cz0)) and L > 30:
                    b.cut(strip(a1, c1, b.R-.05, b.R+3.6, 0).intersection(fp.buffer(-.8)), b.levels[1], y)

        def rule(what, i, f, L, ctx, name=name, b=b):
            mid = Point(f.xz(L/2, -.4))
            if what == 'role':
                for o in made.values():
                    if o.g.buffer(.3).contains(mid):
                        return 'party'
                return 'court' if mid.distance(Point(cx0, cz0)) < Point(f.xz(L/2, 2)).distance(Point(cx0, cz0)) else 'out'
            k, y0, y1, role = ctx
            hh = y1-y0
            if name == 'gallery':
                if k == 0 and role == 'court' and L > 30:
                    return bays(1.2, L-1.2, 4.2, 3.2, y0, y0+3.3, 'open', True)
                if k == 1:
                    return bays(1.2, L-1.2, 3.0, 1.6, y0+.8, y1-.8, 'win', True)
                return bays(1.2, L-1.2, 3.0, 1.2, y0+.9, y1-.9, 'win') if hh > 2.5 else []
            if name == 'keep':
                if k == 0:
                    return [(L/2, .4, y0+2, y0+4, 'slit', False)]
                if k == 1 and role == 'court':
                    return [(L/2, 1.8, y0, y0+3.0, 'door', True)]
                w_ = 1.0 if k < 4 else 1.5
                return bays(1.5, L-1.5, 5.0, w_, y0+1.0, y1-1.0, 'win', k >= 4) if hh > 2.5 else []
            if k == 0:
                ops = bays(1.2, L-1.2, 4.6, 1.0, y0+2.2, y1-.8, 'win')
                if role == 'court':
                    ops = [o for o in ops if abs(o[0]-L*.62) > 2.4] + [(L*.62, 2.0, y0, y0+3.4, 'door', True)]
                return ops
            if k == 1:
                return bays(1.2, L-1.2, 4.6, 2.0, y0+1.0, y1-.8, 'win', True)
            return bays(1.2, L-1.2, 4.6, 1.5, y0+.9, y1-.9, 'win') if hh > 2.5 else []
        b.build(rule)
        roof(m, b.g, b.eave, rs, slate, wall, stepped=LIME if name == 'palace' else None)
        m.shell(b.g, b.base, b.eave+rs*.3, wall, 3)
        made[name] = b
    pal, gal, kp = made['palace'], made['gallery'], made['keep']
    # Keep: four corner tourelles and a pennant; external stair to the
    # raised door on the court face.
    xk, zk, wk, dk, ak = basis(kp.g)
    for a_, b_ in pairs(contour(kp.g)):
        m.cyl(a_[0], a_[1], kp.eave-8, 2.65, 11.2, 'b09071', 48, 0, 8)
        m.cyl(a_[0], a_[1], kp.eave+2.8, 2.97, .45, LIME, 0, 2, 8)
        west.spire(m, a_[0], a_[1], kp.eave+3.2, 3.2, 8.46, 8, COPPER)
        m.cyl(a_[0], a_[1], kp.eave-9.2, 2.65, 1.2, 'a39784', 48, 1, 8, 1.2)
    west.pennant(m, xk, zk, kp.eave+13, 2.08)
    flag_top = kp.eave+13+2.78*2.08-.34
    if flag_top >= 78:
        m.beacons.append((xk,flag_top,zk,.75))
    for a1, c1, L, yw in kp.edges():
        ff = F(m, a1[0], a1[1], yw)
        if rule is not None and Point(ff.xz(L/2, -2)).distance(Point(cx0, cz0)) < Point(ff.xz(L/2, 2)).distance(Point(cx0, cz0)):
            if not any(o.g.buffer(.3).contains(Point(ff.xz(L/2, -.4))) for o in (pal, gal)):
                top_ = kp.levels[1]
                n = int(np.ceil((top_-y)/.18))
                for i in range(n):
                    ff.box(L/2, -1.6-(n-1-i)*.3, y-.4, 2.4, .31, (i+1)*(top_-y)/n+.4, west.STONE, 48)
                ff.box(L/2, -1.3, top_-.3, 3.4, 2.6, .3, west.STONE, 48, 0, bottom=True)
    # Palace stair turret on the court face (Kronborg type) with copper cap.
    for a1, c1, L, yw in pal.edges():
        ff = F(m, a1[0], a1[1], yw)
        if L > 40 and Point(ff.xz(L/2, -2)).distance(Point(cx0, cz0)) < Point(ff.xz(L/2, 2)).distance(Point(cx0, cz0)):
            sx, sz = ff.xz(L*.3, -2.6)
            sg = Polygon(polar(sx, sz, 3.4, 8))
            m.prism(sg, m.range(sg)[0], pal.eave+6, 'b58658', 48)
            for k in range(int((pal.eave+4-y)//3.2)):
                a = tau*k/8*3
                m.box(sx+3.38*cos(a), sz+3.38*sin(a), y+2+k*3.2, .5, .08, 1.4, GLASS, 32, a+pi/2, 1)
            m.cyl(sx, sz, pal.eave+6, 3.8, .5, LIME, 0, 1, 8)
            west.spire(m, sx, sz, pal.eave+6.5, 3.6, 9, 8, COPPER)
            m.shell(sg, y, pal.eave+6, 'b58658')
    # Well in the bailey and cobbles that stop at every wall foot.
    open_ground = bailey.difference(sh.union_all([b.g.buffer(.1) for b in made.values()]))
    drape(m, open_ground, 'a99d8b', 46, .12)
    wx, wz = open_ground.representative_point().coords[0]
    m.cyl(wx, wz, m.ground(wx, wz)-.2, 1.5, 1.1, west.STONE, 48, 0, 12)
    for s in (-1, 1):
        m.box(wx+s*1.3, wz, m.ground(wx, wz)+.9, .2, .2, 2.4, '5b4632', 0, 0, 1)
    m.cyl(wx, wz, m.ground(wx, wz)+3.3, 1.9, 1.0, '934d39', 0, 1, 4, 0)
    for name, b, use, ent in (
            ('palace', pal, '城堡宫殿翼（大厅）', '内院侧主门与八角楼梯塔；后厨门在底层西端'),
            ('gallery', gal, '临河长廊翼', '内院侧底层开敞拱廊，向河一面长窗'),
            ('keep', kp, '城堡主塔', '内院侧外石梯上至二层入口（抬高入口）')):
        record(m, b.g, use, choose(m, b.g, [f'castle-{name}']), '1570–1590推定，147加高',
               'Kronborg / Frederiksborg；147布局', len(b.levels)-1, f'{int(b.g.exterior.length//4.6)}跨',
               '砖与砂岩线脚、石板/瓦屋面、铜尖顶', ent, '高坡屋面，宫殿翼阶梯山墙',
               '147各段加4–6层', '城堡建筑群成组', height=(flag_top if name=='keep' else b.eave)-b.lo)


# ---------------------------------------------------------------- town wall
def town_wall(m):
    from register150 import choose, record
    P = p.P
    obj = P['historic']['wall']
    line = G(obj)
    town = G(P['oldTown'])
    voids = [west.clearance(line, P, 3.25)]
    gates = []
    for gobj in obj['gates']:
        pos = G(gobj)
        st = line.project(pos)
        a, b = [line.interpolate(st+t).coords[0] for t in (-20, 20)]
        yaw = west.edge(a, b)[1]
        road = min((q for q in P['roads'] if q['name'] == gobj['crossroad']), key=lambda q: G(q).distance(pos))
        street = G(road)
        s = street.project(pos)
        c, d = [street.interpolate(s+t).coords[0] for t in (-1, 1)]
        diff = west.edge(c, d)[1]-yaw
        width = [4.28, 7.31, 10.75][road['roadClass']]
        half = (width+.67+2.64*abs(cos(diff)))/abs(sin(diff))
        gates.append((pos, yaw, half, gobj['crossroad'], street))
        voids.append(pos.buffer(half+9.5))
    for path in P['paths']:
        if G(path).intersects(line):
            voids.append(G(path).buffer(2.6))
    voidall = sh.union_all(voids)
    remaining = line.difference(voidall)
    T = 2.8
    count = 0
    for piece in parts(remaining):
        cs = list(piece.coords)
        for a, b in zip(cs, cs[1:]):
            L, yaw = west.edge(a, b)
            if L < .5:
                continue
            f = F(m, a[0], a[1], yaw)
            if not town.contains(Point(f.xz(L/2, 12))):
                f = F(m, b[0], b[1], yaw+pi)
            n = int(np.ceil(L/16))
            for i in range(n):
                u0, u1 = L*i/n, L*(i+1)/n
                um = (u0+u1)/2
                levels = [m.ground(*f.xz(u, T/2)) for u in (u0, um, u1)]
                lo, hi = min(levels)-1.4, max(levels)
                top = hi+8.2
                f.quad([(u0, -1.3, lo), (u1, -1.3, lo), (u1, 0, hi+1.2), (u0, 0, hi+1.2)], (0, -1, .6), '9c8d78', 48)
                f.box(um, T/2+.25, lo, u1-u0+.02, T-.5, top-lo, west.STONE, 48)
                f.box(um, .25, lo, u1-u0+.02, .5, hi+1.2-lo, west.STONE, 48)
                skin(f, u0, u1+.02, hi+1.2, top, .5,
                     [(um, .3, hi+3.0, hi+4.6, 'slit', False)], west.STONE, LIME, 48, 0)
                f.box(um, T/2, top-.02, u1-u0, T-1.0, .08, 'a89a86', 46, 1)
                f.box(um, .4, top, u1-u0+.02, .8, 1.1, 'b7a58a', 48)
                for k in range(int((u1-u0)//2.7)):
                    f.box(u0+1.35+2.7*k, .4, top+1.1, 1.4, .8, 1.3, 'b7a58a', 48, 1)
                m.shell(Polygon([f.xz(u0, 0), f.xz(u1, 0), f.xz(u1, T), f.xz(u0, T)]), lo, top, west.STONE)
                count += 1
    near = west.clearance(line, P, 6.5)
    towers = 0
    for k, (x, z) in enumerate(line.coords):
        pt = Point(x, z)
        if pt.distance(remaining) > .05 or near.intersects(pt) or voidall.buffer(4).contains(pt):
            continue
        cs = list(line.coords)
        a, b = cs[max(0, k-1)], cs[min(len(cs)-1, k+1)]
        yaw = west.edge(a, b)[1]
        f = F(m, x, z, yaw)
        if not town.contains(Point(f.xz(0, 12))):
            f = F(m, x, z, yaw+pi)
        lo = min(m.ground(*f.xz(u, v)) for u in (-4, 4) for v in (-6, 2))-1.4
        hi = max(m.ground(*f.xz(u, v)) for u in (-4, 4) for v in (-6, 2))
        top = hi+16
        # Open-backed half tower (Visby): front and side walls, timber floors.
        f.box(0, -6.3, lo, 8.4, 1.4, top-lo, 'a4937d', 48)
        for s in (-1, 1):
            f.box(s*3.5, -2.4, lo, 1.4, 7.8, top-lo, 'a4937d', 48)
        skin(F(m, *f.xz(-4.2, -7.0), f.yaw), 0, 8.4, hi+3, top-1, .5,
             [(4.2, .34, hi+4.5, hi+6.2, 'slit', False), (4.2, .34, hi+10, hi+11.7, 'slit', False)], 'a4937d', LIME)
        for yy in (hi+5.5, hi+10.8):
            f.box(0, -2.4, yy, 5.6, 6.4, .22, '6f5a47', 0, 1, bottom=True)
            for u in (-2, 0, 2):
                f.box(u, -2.4, yy-.3, .3, 6.4, .3, '5b4632', 0, 2)
        for s in (-1, 1):
            west.merlons(m, f.q, f.yaw, -4.2, 4.2, top, -6.3, 2.4) if s < 0 else None
            west.merlons(m, at(*f.xz(s*3.5, -6.3), f.yaw+pi/2), f.yaw+pi/2, 0, 7.8, top, 0, 2.4)
        g_ = Polygon([f.xz(-4.2, -7), f.xz(4.2, -7), f.xz(4.2, 1.5), f.xz(-4.2, 1.5)])
        m.shell(g_, lo, top, 'a4937d')
        record(m, g_, '城墙半开口塔', choose(m, g_, ['wall-halftower']), '13–14世纪推定',
               'Visby Ringmur 半塔（背面开敞）', 3, '前1/侧2', '灰岩、木楼板', '城内侧开敞，木梯上下',
               '雉堞平台', '', '特许成组：城墙防御塔按间距重复', height=top-lo)
        towers += 1
    for pos, yaw, half, name, street in gates:
        x, z = pos.coords[0]
        if getattr(m, 'revision152', False) and name == "旧书街":
            from revision152 import watch
            watch(m,x,z,yaw,half,street)
            continue
        f = F(m, x, z, yaw)
        if not town.contains(Point(f.xz(0, 14))):
            f = F(m, x, z, yaw+pi)
        y = m.ground(x, z)
        d = 5.6
        rise = min(half*.38, 4.4)
        spring = y+6.6
        crown = spring+rise
        topg = crown+2.2
        arch_faces(f, 0, half, spring, rise, -d/2, d/2, crown+.01, 'b3a189', LIME, 16)
        f.box(0, 0, crown, 2*half+.2, d, topg-crown, 'b3a189', 48, bottom=True)
        for s in (-1, 1):
            f.box(s*(half+.5), 0, y-1.5, 1.0, d+.3, spring-y+1.5, LIME, 48, 1)
        f.box(0, -d/2+.4, topg, 2*half+1, .8, 1.0, 'b7a58a', 48)
        f.box(0, d/2-.4, topg, 2*half+1, .8, 1.0, 'b7a58a', 48)
        west.merlons(m, f.q, f.yaw, -half, half, topg+1.0, -d/2+.4, 2.6)
        f.box(0, 0, topg-.05, 2*half, d-1.6, .08, 'a89a86', 46, 1)
        for s in (-1, 1):
            cx, cz = f.xz(s*(half+4.6), 0)
            tg = Polygon(polar(cx, cz, 4.3, 8))
            tlo = m.range(tg)[0]-1.2
            e = topg+5
            m.prism(tg.buffer(.8, join_style=2), tlo, y+1.4, '9c8d78', 48)
            tb = Block(m, tg, [], 'aa957f', 'cdba9e', lo=tlo, base=tlo)
            tb.levels = [tlo, y+1.6, y+6, y+10.5, e]
            tb.eave = e

            def gr(what, i, ff, L, ctx, cx=cx, cz=cz):
                if what == 'role':
                    return 'wall'
                k, y0, y1, _ = ctx
                towards = town.contains(Point(ff.xz(L/2, -3)))
                if k == 1 and towards and i % 4 == 2:
                    return [(L/2, 1.3, y0, y0+2.4, 'door', True)]
                if k >= 2:
                    return [(L/2, .34, y0+1.4, y0+3.0, 'slit', False)]
                return []
            tb.build(gr, quoin=.6)
            m.shell(tg, tlo, e+2, 'aa957f')
            m.cyl(cx, cz, e-.6, 4.9, .8, 'cdba9e', 0, 1, 8)
            west.spire(m, cx, cz, e+.2, 4.85, 9.1, 8, COPPER)
        # Stone stair to the wall walk on the town side, next to the gate.
        st = F(m, *f.xz(half+9.0, d/2+.9), f.yaw)
        n = int(np.ceil((topg-y)/.2))
        for i in range(n):
            u = i*.3
            yy = y+(i+1)*(topg-y)/n
            X, Z = st.xz(u, .6)
            gl = m.ground(X, Z)-.3
            st.box(u, .6, gl, .31, 1.4, yy-gl, west.STONE, 48)
        gfoot = Polygon([f.xz(-half-9, -3), f.xz(half+9, -3), f.xz(half+9, 3), f.xz(-half-9, 3)])
        # The carriageway crosses the arch obliquely. Keep its actual bends.
        passage = Polygon([f.xz(u, v) for u, v in
                           ((-half,-d/2), (half,-d/2), (half,d/2), (-half,d/2))])
        access = list(street.intersection(passage).coords)
        if Point(access[0]).distance(Point(f.xz(0, d/2))) < Point(access[-1]).distance(Point(f.xz(0, d/2))):
            access.reverse()
        record(m, gfoot, f'{name}城门', choose(m, gfoot, ['wall-gate']), '14世纪推定，19世纪拓宽拱口',
               'Visby Norderport / Österport', 2, '1拱+2塔', '石灰岩、砂岩拱圈、铜尖顶',
               '道路穿拱；城内侧石梯上城墙走道，塔门朝城内', '雉堞走道，八角塔铜尖顶',
               '拱口按测绘路宽改为扁拱', '146门位', door=access[0], curb=access[-1], access=access, height=topg-y)
    print('town wall pieces', count, 'towers', towers, 'gates', len(gates), flush=True)


# ---------------------------------------------------------------- lookout
def lookout(m):
    from register150 import choose, record
    g = G(p.a.history['lookout'])
    x, z = g.centroid.coords[0]
    lo, y = m.range(g)
    path = next(G(q) for q in p.P['paths'] if G(q).intersects(g))
    ring = contour(g)
    n = len(ring)
    R0 = max(hypot(u-x, v-z) for u, v in ring)
    deck = y+4.6
    a0 = atan2(ring[0][1]-z, ring[0][0]-x)
    outer_piers = [(u, v) for u, v in ring if path.distance(Point(u, v)) > 2.85]
    inner = ring_pts(x, z, 10.6, n, a0)
    inner_piers = [(u, v) for u, v in inner if path.distance(Point(u, v)) > 2.2]
    for (u, v) in outer_piers:
        m.cyl(u, v, m.ground(u, v)-.8, 1.0, deck-m.ground(u, v)+.8, '91826d', 48, 0, 8)
        m.cyl(u, v, deck-1.2, 1.3, .5, LIME, 0, 1, 8)
    for (u, v) in inner_piers:
        m.box(u, v, m.ground(u, v)-.8, 1.4, 1.4, deck-m.ground(u, v)+.8, '91826d', 48, atan2(v-z, u-x), 0)
    # Segmental arches between neighbouring outer piers, spanning the path gap.
    angs = sorted((atan2(v-z, u-x) % tau, (u, v)) for u, v in outer_piers)
    for (ta, pa), (tb, pb) in zip(angs, angs[1:]+angs[:1]):
        L, yaw = west.edge(pa, pb)
        f = F(m, pa[0], pa[1], yaw)
        if not Polygon(polar(x, z, R0+.1, 48)).contains(Point(f.xz(L/2, 0))) and L < 2:
            continue
        arch_faces(f, L/2, L/2-1.0, deck-2.6, 1.4, -.6, .6, deck-.6, 'a08065', LIME, 10)
        f.box(L/2, 0, deck-.6, L, 1.2, .6, 'a08065', 48)
    slab = Polygon(polar(x, z, R0+.6, n, a0))
    m.prism(slab, deck, deck+.7, 'b6a081', 48)
    soffit(m, slab, deck, 'a89a86')
    for a, b in pairs(polar(x, z, R0+.4, n, a0)):
        m.box(a[0], a[1], deck+.7, .25, .25, 1.05, IRON, 33, 0, 1)
        m.beam(lift(a, deck+1.7), lift(b, deck+1.7), .12, .1, IRON, 33, 1)
    # Stair core where the path ends: door faces the arriving path.
    end = Point(path.coords[-1]) if Point(path.coords[-1]).distance(Point(x, z)) < 3 else Point(path.coords[0])
    prev_pt = path.interpolate(path.project(end)-6 if path.project(end) > 6 else 6)
    ay = atan2(prev_pt.y-z, prev_pt.x-x)
    m.cyl(x, z, lo-.5, 2.6, deck-lo+.5, 'a08065', 48, 0, 12)
    f = F(m, x, z, ay-pi/2)
    f.box(0, 2.75, m.ground(x, z), 1.6, .5, 2.6, DOOR, 0, 0)
    for s in (-1, 1):
        f.box(s*1.05, 2.85, m.ground(x, z), .45, .7, 3.0, LIME, 0, 1)
    f.box(0, 2.85, m.ground(x, z)+2.6, 2.6, .7, .45, LIME, 0, 1)
    drape(m, path.buffer(1.4, cap_style=2).intersection(slab.buffer(2)), 'b3a58f', 46, .23)
    # Tapering tower, lancets set in projecting frames, east door to terrace.
    top = y+28
    shell_band(m, x, z, [(11.4, deck+.7), (9.84, top)], n, 'a08065', mat=48)
    for level in (9, 17, 24):
        rr = 11.4-(level-5.4)*1.56/22.6
        m.cyl(x, z, y+level, rr+.31, .53, 'c7b596', 0, 1, n)
        for i in range(n):
            a = a0+tau*(i+.5)/n
            ff = F(m, x+rr*cos(a), z+rr*sin(a), a-pi/2)
            ff.box(0, -.01, y+level+.7, 1.4, .02, 2.4, GLASS, 32, 1)
            for s in (-1, 1):
                ff.box(s*.85, -.2, y+level+.6, .3, .42, 2.6, 'c7b596', 0, 2)
            ff.box(0, -.2, y+level+3.2, 2.0, .42, .35, 'c7b596', 0, 2)
    ff = F(m, x+11.2*cos(ay), z+11.2*sin(ay), ay-pi/2)
    ff.box(0, -.15, deck+.7, 1.8, .3, 2.8, DOOR, 0, 0)
    ff.box(0, -.35, deck+3.5, 2.6, .6, .4, LIME, 0, 1)
    m.cyl(x, z, top-.9, 9.9, .9, ASH, 48, 0, n, 12.0)
    m.cyl(x, z, top, 12.15, .88, LIME, 0, 0, n)
    # Glazed watch room inside an open colonnade.
    m.cyl(x, z, top+.88, 7.6, 5.4, '6e8a92', 32, 0, n)
    for a, b in pairs(polar(x, z, 11.1, n, a0)):
        m.cyl(a[0], a[1], top+.88, .42, 5.4, '674c3a', 0, 1, 8)
        m.beam(lift(a, top+2.0), lift(b, top+2.0), .12, .1, IRON, 33, 2)
    m.cyl(x, z, top+6.28, 12.6, .7, LIME, 0, 0, n)
    soffit(m, Polygon(polar(x, z, 12.6, n, a0)).difference(Polygon(polar(x, z, 7.6, n, a0))), top+6.28, 'cfc2a8')
    west.spire(m, x, z, top+6.98, 12.73, 19, n, '3f6c65')
    west.pennant(m, x, z, top+26.4, 1.78)
    flag_top = top+26.4+2.78*1.78-.34
    if flag_top>=78:
        m.beacons.append((x,flag_top,z,.75))
    m.shell(Polygon(polar(x, z, 10.6, n)), deck, top+7, 'a08065')
    access = [f.xz(0, 3), path.intersection(slab.buffer(2).boundary).coords[0]]
    record(m, g, '南瞭望塔', choose(m, g, ['lookout-tower']), '1700年代推定',
           '海岸瞭望塔/消防望楼；146十二边形基址', '底层架空+塔身3段+瞭望室', '12面',
           '灰岩、砂岩带、玻璃瞭望室、铜尖顶', '步道穿拱廊下至中心楼梯芯，平台门朝东',
           '外柱廊铜檐与高尖顶', '原建', '', door=access[0], curb=access[-1], access=access, height=flag_top-lo)


# ---------------------------------------------------------------- entry
def build(m, houses, route):
    temple(m, houses)
    city_hall(m, houses)
    castle(m, houses, route)
    town_wall(m)
    lookout(m)
