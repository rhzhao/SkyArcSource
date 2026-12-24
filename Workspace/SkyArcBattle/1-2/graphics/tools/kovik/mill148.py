"""Note 15. Three installations on the original sawtooth mills, from bud to bloom."""
from math import atan2, cos, sin, tau
from random import Random

from mesh import G, Point, at, contour, pairs

# Enamel face, folded edge, highlight. Each workshop has its own leading colour.
ENAMEL = (
    ("e0775a", "ad403a", "ffa182"),
    ("eda835", "bd6137", "ffd078"),
    ("f3ddbd", "c88972", "fff0d5"),
)
STEM, LEAF, BRASS = "28635f", "4e9a84", "d89946"


def bloom(m, pos, radius, angle, stage, palette):
    """Fold each sheet along its midrib. Curl the bud up and the open petals out."""
    x, y, z = pos
    face, shadow, light = palette
    spread = (0.51, 0.80, 1.0)[stage]
    lift = (1.25, 0.86, 0.32)[stage]
    for i in range(7):
        q = at(x, z, angle + tau * i / 7)
        length = radius * (1 if i % 2 else 0.92)
        height = length * lift
        root = q(0, 0, y)
        tip = q(length * spread, 0, y + height)
        rib = q(0.61 * length * spread, 0, y + height * 0.51 - radius * 0.07)
        for side, colour in ((-1, shadow), (1, face)):
            wing = q(0.7 * length * spread, side * radius * spread * 0.35, y + height * 0.68)
            m.face([root, rib, wing][::side], colour)
            m.face([wing, rib, tip][::side], light if side == 1 else face)
    m.cyl(x, z, y - 0.19, radius * 0.21, radius * 0.29, BRASS, n=8)


def bouquet(m, g, eave, stage):
    # The three footprints are asymmetric; keep all sheet-metal petals over the roof.
    x, z = g.centroid.coords[0]
    scale = min(1.0, g.centroid.distance(g.boundary) / 12)
    root = eave + 4
    m.cyl(x, z, eave - 0.2, 2.1, 4.2, STEM, n=10)
    m.cyl(x, z, root - 0.54, 2.26, 0.54, BRASS, lod=1, n=10)
    for i in range(5):
        angle = 0.55 + stage * 0.61 + tau * i / 4
        q = at(x, z, angle)
        reach = (7.2 if i < 4 else 0.7) * scale
        height = (8.2, 10.6, 7.5, 9.9, 16.5)[i] * scale
        stem = [q(0.66, 0, root), q(0.32 * reach, 0, root + height * 0.57),
                q(reach, 0, root + height)]
        for a, b in zip(stem, stem[1:]):
            m.beam(a, b, 0.48, 0.48, STEM, lod=0)
        if i < 4:
            tip = q(10 * scale, 1.3, root + 5.1 * scale)
            rib = q(6 * scale, 0.5, root + 3.3 * scale)
            for sign, colour in ((1, STEM), (-1, LEAF)):
                m.face([stem[0], rib, tip, q(5 * scale, 1.6 * sign, root + 4 * scale)],
                       colour, 0, 1)
        bloom(m, stem[-1], (5.35 if i == 4 else 3.96) * scale, angle, stage,
              ENAMEL[(stage if i == 4 else stage + i) % 3])


def frontage(m, g, base, h, stage, west):
    """Use the mill's bay spacing to leave the loading door and projecting sign free."""
    for a, b in pairs(contour(g)):
        length, yaw = west.edge(a, b)
        if length < 23:
            continue
        q = at(*a, yaw)
        bays = round(length / 8.3)
        pitch = length / bays
        for bay in range(bays):
            if bay == bays // 2 - 1 or (length > 46 and bay == bays // 2):
                continue
            u = (bay + 0.5) * pitch
            face, shadow, light = ENAMEL[(stage + bay) % 3]
            # A folded copper and enamel sunshade above each old window bay.
            top = base + h - 1.7
            for side, colour in ((1, face), (-1, shadow)):
                edge = u + pitch * 0.43 * side
                m.face([q(u, -0.4, top), q(edge, -0.4, top - 0.45),
                        q(edge, -1.65, top - 1.25), q(u, -3, top - 0.76)], colour, 0, 1)
                m.beam(q(edge, -0.3, top - 2.6), q(edge, -1.65, top - 1.25),
                       0.12, 0.12, STEM, lod=2)
            # Tie three raised leaves to the wall between sill and canopy.
            foot = q(u, -0.65, top - 6.2)
            for k, colour in ((-1, LEAF), (0, light), (1, STEM)):
                tip = q(u + k * 2.35, -0.9, top - 1.2 - abs(k))
                for side in (-1, 1):
                    m.face([foot, q(u + k * 1.15 + 0.76 * side, -0.7, top - 3.2), tip],
                           colour if side == 1 else face, 0, 1)
            # Step the boxes independently down the steep seaward elevations.
            x, _, z = q(u, -1, 0)
            y = m.ground(x, z)
            west.block(m, q, yaw, u, -1, y - 1.0, 3.1, 1.18, 1.9, "855843", lod=2)
            west.block(m, q, yaw, u, -1, y + 0.9, 2.94, 1.08, 0.3, LEAF, lod=2)
            west.block(m, q, yaw, u, -1, y + 1.2, 2.58, 0.83, 0.21, face, lod=2)


def build(m, P, west, cut=None):
    pin = Point(1018, -4029)
    mills = [(i, o) for i, o in enumerate(P["industrialQuarter"]["buildings"])
             if cut is None or not G(o).intersects(cut)]
    nearby = sorted((G(o).distance(pin), i) for i, o in mills
                    if o["use"] == "工坊" and G(o).distance(pin) < 150)
    # Parcel IDs are shared. Sample three distinct building indices instead.
    chosen = sorted(Random(15).sample(nearby, 3))
    stages = {i: s for (_, i), s in zip(chosen, (2, 0, 1))}
    for i, o in mills:
        west.mill(m, o, i)
        if i in stages:
            g = G(o)
            base = max(m.ground(*p) for p in g.segmentize(6).exterior.coords) + 0.24
            h = 9.5 + 1.4 * (i % 3)
            bouquet(m, g, base + h, stages[i])
            frontage(m, g, base, h, stages[i], west)
    return tuple(stages)
