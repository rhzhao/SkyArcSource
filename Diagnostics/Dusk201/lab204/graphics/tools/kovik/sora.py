"""Clock, spires and merchant-house details for the south bank of the Kova."""
from math import cos, sin, pi, tau
from random import Random

from shapely import STRtree
from shapely.geometry import Point

from architecture import COPPER, LIME, PLASTER, SLATE, TILE
from mesh import G, at, basis, contour, polar


PATINA = '53867a'
SEAM = '335953'
GILT = 'e6b657'
DARK = '263339'

# Pins inside existing houses, so a change to plot ordering cannot move a tower.
SITES = ((Point(1779, -2359), 'clock'), (Point(2131, -2060), 'spire'),
         (Point(1533, -2346), 'cupola'))


def _roundel(m, q, u, v, y, r, color, lod=1, n=12):
    ring = [q(u + r*cos(tau*i/n), v, y + r*sin(tau*i/n)) for i in range(n)]
    for i in range(1, n-1):
        m.face([ring[0], ring[i], ring[i+1]], color, 0, lod)


def _clock(m, q, v, y):
    # Each face has its own outward-facing frame. All four clocks read 10:10.
    for depth, radius, color in ((.04, 2.82, LIME), (.08, 2.65, GILT), (.12, 2.5, DARK)):
        _roundel(m, q, 0, v+depth, y, radius, color, 0, 24)
    def mark(angle, start, end, half, depth, lod):
        c, s = cos(angle), sin(angle)
        m.face([q(c*r - s*w, v+depth, y + s*r + c*w)
                for r, w in ((start, -half), (end, -half), (end, half), (start, half))],
               GILT, 0, lod)
    for i in range(12):
        mark(i*pi/6, 1.93, 2.33, .12 if i % 3 == 0 else .07, .17, 2)
    mark(29*pi/36, -.25, 1.45, .115, .19, 0)
    mark(pi/6, -.28, 1.93, .08, .22, 0)
    _roundel(m, q, 0, v+.26, y, .21, GILT, 2)


def _vent(m, q, u, v, y, radius, height):
    """An arched louvre with a pale stone surround."""
    spring = y + height - radius
    for r, depth, color in ((radius+.16, .04, LIME), (radius, .08, DARK)):
        m.face([q(u-r, v+depth, y), q(u+r, v+depth, y),
                q(u+r, v+depth, spring), q(u-r, v+depth, spring)], color, 0, 2)
        crown = [q(u+r*cos(i*pi/6), v+depth, spring+r*sin(i*pi/6)) for i in range(7)]
        for i in range(1, 6):
            m.face([crown[0], crown[i], crown[i+1]], color, 0, 2)
    for i in range(1, 5):
        h = y + (spring-y)*i/5
        m.face([q(u-radius, v+.12, h), q(u+radius, v+.12, h),
                q(u+radius, v+.12, h+.11), q(u-radius, v+.12, h+.11)], '596564', 33, 1)


def _tower(m, kind, x, z, ang, eave, ridge, wall):
    # The square drum starts inside the hip. Its two intermediate cornices
    # follow the vent sill and the clock floor, not the floors of the house.
    clock = kind == 'clock'
    w, height = {'clock': (8.1, 14.7), 'spire': (6.4, 10.2),
                 'cupola': (4.7, 4.7)}[kind]
    top = ridge + height
    m.box(x, z, eave-.1, w, w, top-eave+.1, wall, 0, ang)
    for y, over, h, color in ((ridge+.46, .27, .4, LIME), (top-.82, .33, .49, LIME),
                              (top-.33, .51, .33, SEAM)):
        m.box(x, z, y, w+2*over, w+2*over, h, color, 0, ang)
    if clock:
        m.box(x, z, top-7.48, w+.66, w+.66, .39, LIME, 0, ang)
    for i in range(4):
        q = at(x, z, ang + i*pi/2)
        ax, _, az = q(w/2-.18, w/2-.18, 0)
        m.box(ax, az, ridge+.72, .63, .63, height-1.5, LIME, 0, ang, 2)
        if clock:
            _clock(m, q, w/2, top-3.98)
        for u in (-.165*w, .165*w):
            _vent(m, q, u, w/2, ridge+1.1, w*.104, (6.3 if clock else height-.85)-1.6)
        if kind == 'spire':
            m.cyl(ax, az, top, .71, 4.6, SEAM, 33, 0, 6, 0)

    # The gilded weather vane belongs only to the bridge clock. The east
    # tower has a tall needle and corner pinnacles, the west a low bell cap.
    if clock:
        profile = [(0, 5.92, SEAM), (1.25, 4.65, PATINA), (3.9, 4.12, PATINA),
                   (5.3, 3.45, PATINA), (6.5, 2.1, SEAM), (6.9, 2.32, PATINA),
                   (7.2, 1.95, DARK), (10.6, 1.95, SEAM), (10.95, 2.5, PATINA),
                   (12.6, 2.18, PATINA), (14, 1.12, PATINA), (15, .78, SEAM),
                   (15.5, .86, PATINA), (21, .13, GILT)]
        for ax, az in polar(x, z, 2, 8, ang+pi/8):
            m.box(ax, az, top+6.95, .28, .28, 3.94, PATINA, 33, ang, 2)
    elif kind == 'spire':
        profile = [(0, 4.48, SEAM), (2.3, 3.27, PATINA), (4.6, 2.73, SEAM),
                   (5, 2.85, PATINA), (16.7, .81, SEAM), (17.2, .96, PATINA),
                   (21, .11, GILT)]
    else:
        profile = [(0, 3.56, SEAM), (.84, 2.65, PATINA), (2.45, 2.25, PATINA),
                   (3.8, 1.2, SEAM), (4.35, .89, PATINA), (4.8, 1.12, PATINA),
                   (8.3, .1, GILT)]
    for (y, r, col), (yy, rr, _) in zip(profile, profile[1:]):
        m.band(polar(x, z, r, 8, ang+pi/8), polar(x, z, rr, 8, ang+pi/8),
               top+y, top+yy, col, 33)
    peak = top + profile[-1][0]
    m.cyl(x, z, peak, .16, .54, GILT, 33, 0, 8, .51)
    m.cyl(x, z, peak+.54, .51, .54, GILT, 33, 0, 8, .12)
    m.cyl(x, z, peak+1.08, .12, 2.9 if clock else 1.42, GILT, 33, 0, 6, 0)
    if clock:
        q = at(x, z, ang)
        tip = q(2.34, 0, peak+2.43)
        m.face([q(0, 0, peak+1.9), q(3.4, 0, peak+1.78), tip, q(0, 0, peak+2.43)], GILT)
        m.face([q(0, 0, peak+2.43), tip, q(3.12, 0, peak+3.02), q(0, 0, peak+3.24)], GILT)


def _dormer(m, q, u, edge, run, e, rise, wall, roof, pediment=False):
    # Both cheeks and the tiny roof planes terminate on the parent slope.
    # 'run' is half the width on the long side, the hip inset at the end.
    if pediment:
        front, half, sill, spring, tip = edge+.13, 2.32, e, e+.55*rise, e+.93*rise
    else:
        front, half = edge-.25*run, .97
        sill, spring, tip = e+.25*rise, e+.64*rise, e+.82*rise
    back = edge - run*(spring-e)/rise
    peak = q(u, front, tip)
    end = q(u, edge - run*(tip-e)/rise, tip)
    m.face([q(u-half, front, sill), q(u+half, front, sill),
            q(u+half, front, spring), q(u-half, front, spring)], wall, 0, 2)
    m.face([q(u-half, front, spring), q(u+half, front, spring), peak], wall, 0, 2)
    for side in (-1, 1):
        x = u + side*half
        corner = q(x, front, spring)
        rear = q(x, back, spring)
        cheek = [q(x, front, sill), rear, corner]
        slope = [corner, rear, end, peak]
        m.face(cheek[::side], wall, 0, 2)
        m.face(slope[::side], roof, 60, 2)
        m.beam(corner, peak, .21, .18, LIME, 0, 1)
    if pediment:
        _roundel(m, q, u, front+.05, e+.41*rise, .98, LIME)
        _roundel(m, q, u, front+.09, e+.41*rise, .73, DARK)
        m.beam(q(u-.72, front+.12, e+.41*rise), q(u+.72, front+.12, e+.41*rise),
               .08, .08, LIME)
        m.beam(q(u, front+.12, e+.41*rise-.72), q(u, front+.12, e+.41*rise+.72),
               .08, .08, LIME)
    else:
        m.face([q(u-.6, front+.04, sill+.16), q(u+.6, front+.04, sill+.16),
                q(u+.6, front+.04, spring-.06), q(u-.6, front+.04, spring-.06)], DARK, 0, 2)
        m.beam(q(u, front+.07, sill+.16), q(u, front+.07, spring-.06), .09, .09, LIME)
        m.beam(q(u-.8, front+.08, sill+.14), q(u+.8, front+.08, sill+.14), .2, .15, LIME)


def _portal(m, q, ang, sign, w, d, y, color, awning):
    """Dress the door and awning already placed by architecture.town."""
    u, v = -.19*w, sign*d/2
    for side in (-1, 1):
        x, _, z = q(u+side*.89, v, y)
        m.box(x, z, y+.1, .31, .45, 2.6, LIME, 46, ang, 1)
        m.box(x, z, y+2.46, .48, .55, .25, LIME, 0, ang, 1)
    x, _, z = q(u, v, y)
    m.box(x, z, y+2.64, .39, .69, .52, LIME, 46, ang, 1)
    # A hanging guild sign beside the shop, clear of the cloth canopy.
    post = u-1.7
    m.beam(q(post, v, y+3.53), q(post, v+sign*1.69, y+3.53), .12, .12, DARK, 33)
    m.beam(q(post, v, y+3.97), q(post, v+sign*1.14, y+3.53), .08, .08, DARK, 33)
    x, _, z = q(post, v+sign, y)
    m.box(x, z, y+2.54, .16, 1.07, .96, color, 0, ang, 1)
    for side in (-1, 1):
        pts = [q(post+side*.1, v+sign+dv, y+3+dy)
               for dv, dy in ((0, .34), (.35, 0), (0, -.34), (-.35, 0))]
        m.face(pts[::side], GILT, 33, 1)
    if awning:
        hem = v+sign*.86
        for i in range(9):
            left = w*(.17-.23+.46*i/9)
            right = left+w*.46/9
            m.face([q(left, hem, y+2.65), q(right, hem, y+2.65),
                    q(right, hem, y+3.04), q(left, hem, y+3.04)][::sign],
                   awning if i % 2 == 0 else LIME, 0, 1)


def _street(roads, q, u, v):
    # Test the direction as well as the distance, to reject courtyard walls
    # and houses that merely have a lane running past the corner.
    x, _, z = q(u, v, 0)
    p = Point(x, z)
    road = roads.geometries[roads.nearest(p)]
    dist = p.distance(road)
    if dist > 19:
        return False
    x, _, z = q(u*1.75, v*1.75, 0)
    return dist - Point(x, z).distance(road) > 4


def build(m, p):
    roads = STRtree([G(o) for o in p['roads']])
    for i, house in enumerate(p['ordinaryBuildings']):
        if house['zone'] != 'heritage':
            continue
        g = G(house)
        if m.north(g.centroid) or len(contour(g)) != 4:
            continue
        x, z, w, d, ang = basis(g)
        if g.area <= .998*w*d:
            continue  # architecture.roof uses a different roof on clipped parcels
        q = at(x, z, ang)
        # Replay the south-bank choices locally. Never advance the city's RNG.
        r = Random(23187+i)
        wall = r.choice(PLASTER)
        y = m.base(g)
        e = y + r.choice([3, 3, 3, 4, 4, 4])*3.32
        h = min(.34*w, 4.6)
        roof = r.choice(SLATE+COPPER+TILE[:2])
        hip = min(3.8, d*.24)
        kind = next((name for pin, name in SITES if g.contains(pin)), None)
        if kind:
            # Leave the positive end clear for town's chimney at (.16w, .21d).
            ax, _, az = q(0, -.18*d, 0)
            _tower(m, kind, ax, az, ang, e, e+h, wall)
        doors = []
        for sign in (-1, 1):
            paint = r.choice(['293d40', '573429', '36443b'])
            cloth = r.choice(['a14e35', '385e56', 'cec0a4']) if r.random() < .46 else None
            if _street(roads, q, 0, sign*d/2):
                doors.append((sign, paint, cloth))
        sides = [sign for sign in (-1, 1) if _street(roads, q, sign*w/2, 0)]
        if not doors and not sides and r.random() > .36:
            continue
        for sign, paint, cloth in doors:
            _portal(m, q, ang, sign, w, d, y, paint, cloth)
            if not kind and w > 12 and r.random() < .55:
                end = at(x, z, ang if sign > 0 else ang+pi)
                _dormer(m, end, 0, d/2, hip, e, h, wall, roof, True)
        if kind:
            continue
        trim = SEAM if roof in COPPER else ('6d392b' if roof in TILE else '333b44')
        ridge = d/2-hip
        m.beam(q(0, -ridge, e+h), q(0, ridge, e+h), .32, .27, trim, 0, 2)
        for sign in (-1, 1):
            for side in (-1, 1):
                m.beam(q(side*w/2, sign*d/2, e), q(0, sign*ridge, e+h), .19, .16, trim)
        for sign in sides:
            face = at(x, z, ang-sign*pi/2)
            # Keep the nearest cheek clear of the chimney's stone cap.
            span = min(d*.16, d*.21-1.66) if sign > 0 else d*.16
            for u in (-span, span):
                _dormer(m, face, u, w/2, w/2, e, h, wall, roof)
