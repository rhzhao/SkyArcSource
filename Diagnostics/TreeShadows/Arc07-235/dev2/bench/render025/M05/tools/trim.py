"""M05 · Conservative per-tile card trim for the grove atlas.

Derive, for each of the 72 atlas tiles (36 elevation + 36 overhead), the
smallest horizontal-edged trapezoid in card space (st in [0,1]^2) that
contains every point at which linear filtering can return a nonzero alpha.
Two variants: FULL (128x112 tile only, filtered==0) and BLEND (union of the
full tile and the 12x14 small tile, 0<filtered). Everything outside such a
trapezoid samples alpha exactly 0 and is discarded by tree_fs/leaf_fs, so
trimming the card to it removes only fragments that never write.

Usage: python3 -B trim.py ATLAS.rgba8 > table.json
"""
import hashlib, itertools, json, sys
import numpy as np

MARGIN = 0.75  # texels of extra guard beyond the 1-texel bilinear footprint


def hull(points):
    pts = sorted(set(map(tuple, points)))
    if len(pts) <= 2:
        return pts
    def cross(o, a, b):
        return (a[0]-o[0])*(b[1]-o[1]) - (a[1]-o[1])*(b[0]-o[0])
    lower, upper = [], []
    for p in pts:
        while len(lower) >= 2 and cross(lower[-2], lower[-1], p) <= 0:
            lower.pop()
        lower.append(p)
    for p in reversed(pts):
        while len(upper) >= 2 and cross(upper[-2], upper[-1], p) <= 0:
            upper.pop()
        upper.append(p)
    return lower[:-1] + upper[:-1]


def footprints(alpha, sx, sy, ox, oy):
    """Corners of the st rectangles that a nonzero texel can influence.
    Texel (r,c) centre maps to st = ((c+ox)/sx, (r+oy)/sy)."""
    r, c = np.nonzero(alpha)
    gx, gy = (1+MARGIN)/sx, (1+MARGIN)/sy
    cx, cy = (c+ox)/sx, (r+oy)/sy
    out = []
    for dx, dy in itertools.product((-gx, gx), (-gy, gy)):
        out.append(np.stack([cx+dx, cy+dy], 1))
    p = np.clip(np.concatenate(out), 0., 1.)
    return p


def trapezoid(points):
    h = np.array(hull(points))
    y0, y1 = h[:, 1].min(), h[:, 1].max()
    eps = 1e-9
    def side(sign):
        # sign=+1 left edge (maximise x), -1 right edge (minimise x)
        best, arg = None, None
        cand = list(itertools.combinations(range(len(h)), 2)) + [(i, i) for i in range(len(h))]
        for i, j in cand:
            (xa, ya), (xb, yb) = h[i], h[j]
            if i == j or abs(yb-ya) < 1e-12:
                if i != j:
                    continue
                a0 = a1 = xa
            else:
                k = (xb-xa)/(yb-ya)
                a0, a1 = xa+k*(y0-ya), xa+k*(y1-ya)
            if not (-eps <= a0 <= 1+eps and -eps <= a1 <= 1+eps):
                continue
            line = a0+(a1-a0)*(h[:, 1]-y0)/max(y1-y0, 1e-12)
            if sign > 0 and np.any(h[:, 0] < line-eps):
                continue
            if sign < 0 and np.any(h[:, 0] > line+eps):
                continue
            score = sign*(a0+a1)
            if best is None or score > best:
                best, arg = score, (a0, a1)
        return arg
    l0, l1 = side(+1)
    r0, r1 = side(-1)
    return [float(np.clip(v, 0, 1)) for v in (l0, r0, l1, r1, y0, y1)]


def area(t):
    l0, r0, l1, r1, y0, y1 = t
    return .5*((r0-l0)+(r1-l1))*(y1-y0)


def main(path):
    raw = open(path, 'rb').read()
    atlas = np.frombuffer(raw, np.uint8).reshape(1024, 1024, 4)
    a = atlas[:, :, 3]
    full, blend = [], []
    for t in range(72):
        x0, y0 = t % 8*128, t//8*112
        tile = a[y0:y0+112, x0:x0+128]
        # Shader: px = x0 + st.x*127 + .5 -> texel c centre at st.x = c/127.
        f = footprints(tile, 127., 111., 0., 0.)
        # Small: px = 1+14t + st.x*12 -> centre (j+.5)/12, rows (k+.5)/14.
        small = a[1009:1023, 1+14*t:1+14*t+12]
        s = footprints(small, 12., 14., .5, .5)
        full.append(trapezoid(f))
        blend.append(trapezoid(np.concatenate([f, s])))
    json.dump({
        'atlas_sha256': hashlib.sha256(raw).hexdigest(),
        'margin_texels': MARGIN,
        'full': full, 'blend': blend,
        'full_area': [area(t) for t in full],
        'blend_area': [area(t) for t in blend],
    }, sys.stdout, indent=1)


if __name__ == '__main__':
    main(sys.argv[1])
