"""Street-facing merchant gables and metal-clad dormers on the north bank."""
import random
from math import atan2, cos, pi, sin

from shapely import STRtree
from shapely.geometry import LineString, Point
from shapely.ops import split

from mesh import G, at, basis, contour, parts


def lots(p):
    """Index street tangents once, then divide a merchant plot along its depth."""
    streets = STRtree([LineString([a, b]) for road in p['roads']
                       for line in parts(G(road))
                       for a, b in zip(line.coords, line.coords[1:]) if a != b])

    def sublots(g):
        road = streets.geometries[streets.nearest(g.centroid)]
        (ax, az), (bx, bz) = road.coords
        tangent = atan2(bz-az, bx-ax)
        x, z, width, depth, angle = basis(g)
        # Snap to the plot's street-facing edge so party walls stay parallel
        # and a slight bend in the street doesn't clip every gable in the row.
        if abs(sin(angle-tangent)) > abs(cos(angle-tangent)):
            angle += pi/2
            width, depth = depth, width
        q = at(x, z, angle)
        for n in (3, 2):
            if not 6 <= width/n <= 10.2 or depth < 1.15*width/n:
                continue
            houses = []
            rest = g
            for i in range(1, n):
                u = width*(i/n-.5)
                cut = LineString([q(u, v, 0)[::2] for v in (-depth, depth)])
                pieces = split(rest, cut).geoms
                if len(pieces) != 2:
                    break
                left, rest = sorted(pieces, key=lambda h: h.centroid.x*cos(angle)
                                    + h.centroid.y*sin(angle))
                houses.append(left)
            else:
                houses.append(rest)
                if all(suitable(h, angle) for h in houses):
                    return houses
        return [g]

    def suitable(house, angle):
        if house.area < 57 or not house.is_valid:
            return False
        _, _, w, d, yaw = basis(house)
        # Reject wedge-shaped end lots and any cut that would turn the
        # ridge across a narrow lot or leave a tiny edge near a corner.
        return (5.95 <= w <= 10.25 and d >= 1.13*w and house.area >= .65*w*d
                and abs(cos(yaw-angle)) >= .96 and house.minimum_clearance >= .12)

    return sublots


# Half silhouettes, measured from the ridge in fractions of width and rise.
BELL = ((0, 1.32), (.068, 1.29), (.11, 1.19), (.14, .96), (.182, .805),
        (.246, .66), (.337, .52), (.409, .46), (.475, .46))
NECK = ((0, 1.23), (.143, 1.23), (.152, .91), (.194, .766), (.26, .628),
        (.362, .49), (.415, .45), (.475, .45))


def parapet(m, front, w, h, wall, stone, profile):
    # The front skin covers the original rake boards but stays behind the
    # existing loft light. Only the part above the roof needs a back face.
    half = [(a*w, b*h) for a, b in profile]
    outline = [(-a, b) for a, b in half[:0:-1]] + half
    for (a, u), (b, v) in zip(outline, outline[1:]):
        fa, fb = front(a, u), front(b, v)
        ra, rb = front(a, u, -.14), front(b, v, -.14)
        ca, cb = front(a, u-.2), front(b, v-.2)
        m.face([front(a, 0), front(b, 0), cb, ca], wall, 0, 2)
        m.face([ca, cb, fb, fa], stone, 0, 2)
        m.face([fa, fb, rb, ra], stone, 0, 2)
        m.face([ra, rb, front(b, h*(1-2*abs(b)/w), -.14),
                front(a, h*(1-2*abs(a)/w), -.14)], wall, 0, 2)
    for sign in (-1, 1):
        a, y = half[-1]
        end = [front(sign*a, 0), front(sign*a, 0, -.14),
               front(sign*a, y, -.14), front(sign*a, y)]
        m.face(end[::sign], wall, 0, 2)


def pediment(m, front, w, h, wall, stone):
    # The third stone tread of a stepped gable finishes 0.40 m above the ridge.
    y, span = h+.40, w*.142
    for v, sign in ((.165, 1), (-.165, -1)):
        ends = [front(-span, y, v), front(span, y, v), front(0, y+.62, v)]
        m.face(ends[::sign], wall, 0, 1)
    for sign in (-1, 1):
        a = sign*span
        cap = [front(a, y, .165), front(a, y, -.165),
               front(0, y+.62, -.165), front(0, y+.62, .165)]
        m.face(cap[::sign], stone, 0, 1)
        m.beam(front(a, y+.04, 0), front(0, y+.66, 0), .43, .13, stone)


def loft(m, front, h, stone, angle):
    # Reuse the original exposed loft door and hoist, adding a window cross,
    # projecting sill, knee brace and a closed metal ferrule on the beam tip.
    for a, b, low, high, z in ((-.04, .04, .42, 1.7, .335),
                               (-.57, .57, 1.07, 1.15, .345)):
        m.face([front(a, low, z), front(b, low, z),
                front(b, high, z), front(a, high, z)], stone, 0, 1)
    x, y, z = front(0, .30, .22)
    m.box(x, z, y, 1.46, .39, .13, stone, 0, angle, 1)
    beam = .87*h
    m.beam(front(0, beam-.67, .08), front(0, beam-.08, .69),
           .13, .16, '473832')
    x, y, z = front(0, beam-.16, .965)
    m.box(x, z, y, .22, .15, .31, '93734c', 33, angle, 1)


def dormer(m, q, e, h, w, side, offset, metal, stone):
    # Extend each cheek and the little ridge exactly to its intersection
    # with the main roof. There is no buried box or hidden rear wall.
    outer = .335*w
    sill = h*(1-2*outer/w)
    scale = min(1., .63*h/1.90)
    head, peak = sill+1.31*scale, sill+1.90*scale
    def point(v, y, u=outer):
        return q(side*u, offset-side*v, e+y)
    def joint(v, y):
        return point(v, y, w*.5*(1-y/h))
    a = .92
    for sign in (-1, 1):
        v = sign*a
        cheek = [point(v, sill), joint(v, head), point(v, head)]
        roof = [point(v, head), joint(v, head), joint(0, peak), point(0, peak)]
        m.face(cheek[::sign], metal, 33, 2)
        m.face(roof[::sign], metal, 33, 2)
    m.face([point(-a, head), point(a, head), point(0, peak)], metal, 33, 2)
    for width, low, high, dz, color, lod in (
            (a, sill, head, 0, stone, 2),
            (.704, sill+.12, head-.13, .022, '354d56', 2),
            (.047, sill+.12, head-.13, .045, stone, 1),
            (.704, head-.52, head-.45, .054, stone, 1)):
        m.face([point(-width, low, outer+dz), point(width, low, outer+dz),
                point(width, high, outer+dz), point(-width, high, outer+dz)], color, 0, lod)


def build(m, p):
    # architecture.town records its actual split parcels, random finishes
    # and heights only for northern heritage plots.
    streets = STRtree([G(o) for o in p['roads']])
    for g, e, h, wall, roof, stepped in m.nora_roofs:
        x, z, w, d, angle = basis(g)
        if len(contour(g)) != 4 or g.area <= .998*w*d:
            continue
        q = at(x, z, angle)
        def distance(sign):
            end = Point(q(0, sign*d/2, e)[::2])
            return end.distance(streets.geometries[streets.nearest(end)])
        dist, sign = min((distance(s), s) for s in (-1, 1))
        if dist > 20:
            continue
        def front(u, y, v=.15):
            return q(sign*u, sign*(d*.5+v), e+y)
        rng = random.Random((round(x*100) << 20) + round(z*100))
        stone = rng.choice(('eee2cd', 'd2c6ab', 'eeeade', 'c8c2b7'))
        if stepped:
            if rng.random() < .58:
                pediment(m, front, w, h, wall, stone)
        elif rng.random() < .81:
            parapet(m, front, w, h, wall, stone, rng.choice((BELL, NECK)))
        loft(m, front, h, stone, angle)
        # The original chimney occupies (+.16 w, +.21 d). Keep paired
        # dormers on the opposite slope and singles at the clear end.
        metal = rng.choice(('436862', '56776f', '5b6471', '38434a'))
        if rng.random() < .53:
            for offset in (-.217*d, .217*d):
                dormer(m, q, e, h, w, -1, offset, metal, stone)
        else:
            dormer(m, q, e, h, w, 1, -.18*d, metal, stone)
