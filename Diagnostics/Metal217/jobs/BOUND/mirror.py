"""BOUND · Python mirror of bounds.rs table() + city_empty_ref (logic check only).

Builder in f64 (as Rust), traversal in numpy float32 (as the Rust reference /
MSL without fast-math). Adversarial: any segment an inflated exact test says
may touch a triangle must never be reported empty. Usage:
    python3 -I mirror.py OUT_DIR [rays] [seed]
"""
import json
import math
import os
import sys

import numpy as np

F = np.float32
MAGIC, VERSION, HEADER, RES, EMPTY = 0x31444E42, 1, 16, 16, 0xFFFFFFFF
PAD, CPU_MARGIN, BUDGET = 0.05, 0.002, 96 << 20
FINE_SIZES = [2.0, 4.0, 8.0, 16.0]
MAX_CAND, MAX_DISTINCT, INDEX_EPS, COORD_LIMIT = 8, 32, 1e-7, 1.0e6
G_FRACTION, M_ABS, M_REL, MAX_STEPS, BIG = F(0.4), F(0.02), F(1e-6), 2048, F(1e30)
FMAX = float(np.finfo(np.float32).max)


def bits(x):
    return int(np.array([x], dtype=np.float32).view(np.uint32)[0])


def unbits(u):
    return np.array([u], dtype=np.uint32).view(np.float32)[0]


def f32_down(x):
    y = F(x)
    if float(y) <= x:
        return y
    return np.nextafter(y, F(-np.inf))


def f32_up(x):
    return -f32_down(-x)


def span(lo, hi, org, size):
    return (math.floor((lo - PAD - org) / size - INDEX_EPS),
            math.floor((hi + PAD - org) / size + INDEX_EPS))


def tri_box(P, t):
    xs = [float(P[3 * t + k][0]) for k in range(3)]
    zs = [float(P[3 * t + k][2]) for k in range(3)]
    return min(xs), max(xs), min(zs), max(zs)


def disabled():
    w = [0] * HEADER
    w[0], w[15] = MAGIC, VERSION
    return w


def plan(P):
    if len(P) < 3 or len(P) % 3:
        return None
    A = np.asarray(P, dtype=np.float64)
    if not np.isfinite(A).all() or np.abs(A).max() > COORD_LIMIT:
        return None
    lo, hi = A.min(0), A.max(0)
    tris = len(P) // 3
    for fine in FINE_SIZES:
        C = fine * RES
        org = [math.floor((lo[0] - PAD) / C) * C - C, math.floor((lo[2] - PAD) / C) * C - C]
        n = [math.floor((hi[0] + PAD - org[0]) / C) + 2, math.floor((hi[2] + PAD - org[1]) / C) + 2]
        cells = n[0] * n[1]
        reach = max(abs(org[0]), abs(org[1])) + C * max(n)
        if cells > (1 << 24) or reach >= fine * (1 << 23):
            continue
        used = set()
        for t in range(tris):
            b = tri_box(P, t)
            x0, x1 = span(b[0], b[1], org[0], C)
            z0, z1 = span(b[2], b[3], org[1], C)
            for z in range(max(z0, 0), min(z1, n[1] - 1) + 1):
                for x in range(max(x0, 0), min(x1, n[0] - 1) + 1):
                    used.add(z * n[0] + x)
        size = 4 * (HEADER + cells * 4 + len(used) * RES * RES * 8)
        if size <= BUDGET:
            return dict(fine=fine, C=C, org=org, n=n)
    return None


def clip(tri, r):
    a = [list(p) for p in tri]
    for k in range(4):
        axis, bound, ge = [(0, r[0], True), (0, r[1], False), (2, r[2], True), (2, r[3], False)][k]
        inside = (lambda q: q[axis] >= bound) if ge else (lambda q: q[axis] <= bound)
        b = []
        n = len(a)
        for i in range(n):
            cur, prev = a[i], a[(i + n - 1) % n]
            ci, pi = inside(cur), inside(prev)
            if ci != pi:
                t = (bound - prev[axis]) / (cur[axis] - prev[axis])
                q = [prev[j] + t * (cur[j] - prev[j]) for j in range(3)]
                q[axis] = bound
                b.append(q)
            if ci:
                b.append(cur)
        a = b
        if not a:
            break
    return a


def sub(a, b):
    return [a[0] - b[0], a[1] - b[1], a[2] - b[2]]


def cross(a, b):
    return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]


def dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


EMPTY_REC = [0, 0, 0, bits(1.0), bits(-1.0), bits(FMAX), bits(-FMAX), 0]


def record(v, cands, c):
    y0 = min(q[1] for q in v)
    y1 = max(q[1] for q in v)
    cands = sorted(cands, key=lambda a: -a[1])
    distinct = []
    for u, a in cands:
        for d in distinct:
            if abs(dot(d[0], u)) > 0.9999:
                d[1] += a
                break
        else:
            if len(distinct) < MAX_DISTINCT:
                distinct.append([u, a])
    distinct.sort(key=lambda a: -a[1])
    best = None
    for u, _ in distinct[:MAX_CAND]:
        n32 = [F(u[0]), F(u[1]), F(u[2])]
        n = [float(x) for x in n32]
        s = [dot(n, sub(q, c)) for q in v]
        lo, hi = min(s), max(s)
        if best is None or hi - lo < best[2] - best[1]:
            best = (n32, lo, hi)
    if best is None:
        n, lo, hi = [F(0)] * 3, F(-1), F(1)
    else:
        n, lo, hi = best[0], f32_down(best[1] - CPU_MARGIN), f32_up(best[2] + CPU_MARGIN)
    return [bits(n[0]), bits(n[1]), bits(n[2]), bits(lo), bits(hi),
            bits(f32_down(y0 - CPU_MARGIN)), bits(f32_up(y1 + CPU_MARGIN)), 0]


def block(P, lst, x0, z0, f):
    verts = [[] for _ in range(RES * RES)]
    cands = [[] for _ in range(RES * RES)]
    for t in lst:
        tri = [[float(x) for x in P[3 * t + k]] for k in range(3)]
        b = tri_box(P, t)
        ix0, ix1 = span(b[0], b[1], x0, f)
        iz0, iz1 = span(b[2], b[3], z0, f)
        nrm = cross(sub(tri[1], tri[0]), sub(tri[2], tri[0]))
        ln = math.sqrt(dot(nrm, nrm))
        unit = [x / ln for x in nrm] if ln > 0 and math.isfinite(ln) else None
        for iz in range(max(iz0, 0), min(iz1, RES - 1) + 1):
            for ix in range(max(ix0, 0), min(ix1, RES - 1) + 1):
                cx, cz = x0 + ix * f, z0 + iz * f
                poly = clip(tri, [cx - PAD, cx + f + PAD, cz - PAD, cz + f + PAD])
                if not poly:
                    continue
                cell = iz * RES + ix
                verts[cell].extend(poly)
                if unit is not None:
                    s = [0.0, 0.0, 0.0]
                    for i in range(1, len(poly) - 1):
                        cc = cross(sub(poly[i], poly[0]), sub(poly[i + 1], poly[0]))
                        s = [s[j] + cc[j] for j in range(3)]
                    cands[cell].append((unit, 0.5 * math.sqrt(dot(s, s))))
    out = []
    for cell in range(RES * RES):
        if not verts[cell]:
            out.append(list(EMPTY_REC))
            continue
        c = [x0 + (cell % RES + 0.5) * f, 0.0, z0 + (cell // RES + 0.5) * f]
        out.append(record(verts[cell], cands[cell], c))
    return out


def table(P):
    p = plan(P)
    if p is None:
        return disabled()
    tris = len(P) // 3
    n, C, org, fine = p["n"], p["C"], p["org"], p["fine"]
    cells = n[0] * n[1]
    lists = {}
    for t in range(tris):
        b = tri_box(P, t)
        x0, x1 = span(b[0], b[1], org[0], C)
        z0, z1 = span(b[2], b[3], org[1], C)
        for z in range(max(z0, 0), min(z1, n[1] - 1) + 1):
            for x in range(max(x0, 0), min(x1, n[0] - 1) + 1):
                lists.setdefault(z * n[0] + x, []).append(t)
    coarse = [[EMPTY, bits(FMAX), bits(-FMAX), 0] for _ in range(cells)]
    fine_words, stored = [], 0
    gy0, gy1 = FMAX, -FMAX
    for c in sorted(lists):
        recs = block(P, lists[c], org[0] + (c % n[0]) * C, org[1] + (c // n[0]) * C, fine)
        ys = [(float(unbits(r[5])), float(unbits(r[6]))) for r in recs]
        ys = [y for y in ys if y[0] <= y[1]]
        if not ys:
            continue
        y0, y1 = min(y[0] for y in ys), max(y[1] for y in ys)
        coarse[c] = [stored, bits(y0), bits(y1), 0]
        stored += 1
        gy0, gy1 = min(gy0, y0), max(gy1, y1)
        for r in recs:
            fine_words.extend(r)
    coff = HEADER
    foff = coff + cells * 4
    w = [MAGIC, 1, n[0], n[1], bits(org[0]), bits(org[1]), bits(fine), RES, coff, foff,
         stored, bits(PAD), tris, bits(gy0), bits(gy1), VERSION]
    for cc in coarse:
        w.extend(cc)
    w.extend(fine_words)
    return w


# ---------------------------------------------------------------- traversal (f32)
def fw(t, i):
    return t["f"][i]


def axis(o, d, a, b):
    if d == F(0):
        return (-BIG, BIG) if (o >= a and o <= b) else (BIG, -BIG)
    t1, t2 = (a - o) / d, (b - o) / d
    return min(t1, t2), max(t1, t2)


def rect(o, d, x0, x1, z0, z1, lo, hi):
    a = axis(o[0], d[0], x0, x1)
    b = axis(o[2], d[2], z0, z1)
    return max(a[0], b[0], lo), min(a[1], b[1], hi)


def overlap(va, vb, lo, hi, m):
    return max(va, vb) >= lo - m and min(va, vb) <= hi + m


def dot32(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def sign(x):
    return 1 if x > 0 else (-1 if x < 0 else 0)


def fine_clear(t, o, d, ab, lohi, geo, base, m, g2, st):
    a, b = ab
    tlo, thi = lohi
    x0, z0, f, res = geo
    px, pz = o[0] + d[0] * a, o[2] + d[2] * a
    fx = int(min(max(np.floor((px - x0) / f), F(0)), F(res - 1)))
    fz = int(min(max(np.floor((pz - z0) / f), F(0)), F(res - 1)))
    sx, sz = sign(d[0]), sign(d[2])
    while True:
        st[0] += 1
        if st[0] > MAX_STEPS:
            return False
        cx0 = x0 + F(fx) * f
        cz0 = z0 + F(fz) * f
        iv = rect(o, d, cx0 - g2, cx0 + f + g2, cz0 - g2, cz0 + f + g2, tlo, thi)
        if iv[0] <= iv[1]:
            r = base + (fz * res + fx) * 8
            if overlap(o[1] + iv[0] * d[1], o[1] + iv[1] * d[1], fw(t, r + 5), fw(t, r + 6), m):
                n = (fw(t, r), fw(t, r + 1), fw(t, r + 2))
                oc = (o[0] - (cx0 + F(0.5) * f), o[1], o[2] - (cz0 + F(0.5) * f))
                s0, sd = dot32(n, oc), dot32(n, d)
                if overlap(s0 + iv[0] * sd, s0 + iv[1] * sd, fw(t, r + 3), fw(t, r + 4), m):
                    return False
        tx = (cx0 + f - o[0]) / d[0] if sx > 0 else ((cx0 - o[0]) / d[0] if sx < 0 else BIG)
        tz = (cz0 + f - o[2]) / d[2] if sz > 0 else ((cz0 - o[2]) / d[2] if sz < 0 else BIG)
        if min(tx, tz) > b:
            return True
        if tx <= tz:
            fx += sx
        else:
            fz += sz
        if fx < 0 or fx >= res or fz < 0 or fz >= res:
            return True


def city_empty(t, start, direction, cap):
    w = t["w"]
    if len(w) < HEADER or w[0] != MAGIC or w[1] != 1 or w[15] != VERSION:
        return False
    o = tuple(F(x) for x in start)
    dd = tuple(F(x) for x in direction)
    cap = F(cap)
    if not all(np.isfinite(x) for x in o + dd) or not np.isfinite(cap):
        return False
    d = tuple(F(0) if abs(x) < F(1e-20) else x for x in dd)
    dm = max(abs(x) for x in d)
    om = max(abs(x) for x in o)
    pad = fw(t, 11)
    if not dm > 0 or dm > F(1e18) or om > F(1e7) or cap > F(1e8) or not pad >= F(0.01):
        return False
    g2 = G_FRACTION * pad
    ln = np.sqrt(dot32(d, d))
    tmax = max(cap, F(0.111))
    m = M_ABS + M_REL * (om + tmax * ln)
    tm = m / ln
    tlo, thi = F(0.11) - tm, tmax + tm
    if not overlap(o[1] + tlo * d[1], o[1] + thi * d[1], fw(t, 13), fw(t, 14), m):
        return True
    ncx, ncz = w[2], w[3]
    ox, oz, f, res = fw(t, 4), fw(t, 5), fw(t, 6), w[7]
    coff, foff = w[8], w[9]
    c = f * F(res)
    g = rect(o, d, ox - g2, ox + F(ncx) * c + g2, oz - g2, oz + F(ncz) * c + g2, tlo, thi)
    if g[0] > g[1]:
        return True
    px, pz = o[0] + d[0] * g[0], o[2] + d[2] * g[0]
    cx = int(min(max(np.floor((px - ox) / c), F(0)), F(ncx - 1)))
    cz = int(min(max(np.floor((pz - oz) / c), F(0)), F(ncz - 1)))
    sx, sz = sign(d[0]), sign(d[2])
    st = [0]
    while True:
        st[0] += 1
        if st[0] > MAX_STEPS:
            return False
        x0 = ox + F(cx) * c
        z0 = oz + F(cz) * c
        iv = rect(o, d, x0 - g2, x0 + c + g2, z0 - g2, z0 + c + g2, tlo, thi)
        if iv[0] <= iv[1]:
            ci = coff + (cz * ncx + cx) * 4
            blk = w[ci]
            if blk != EMPTY and overlap(o[1] + iv[0] * d[1], o[1] + iv[1] * d[1],
                                        fw(t, ci + 1), fw(t, ci + 2), m):
                base = foff + blk * res * res * 8
                if not fine_clear(t, o, d, iv, (tlo, thi), (x0, z0, f, res), base, m, g2, st):
                    return False
        tx = (x0 + c - o[0]) / d[0] if sx > 0 else ((x0 - o[0]) / d[0] if sx < 0 else BIG)
        tz = (z0 + c - o[2]) / d[2] if sz > 0 else ((z0 - o[2]) / d[2] if sz < 0 else BIG)
        if min(tx, tz) > thi:
            return True
        if tx <= tz:
            cx += sx
        else:
            cz += sz
        if cx < 0 or cx >= ncx or cz < 0 or cz >= ncz:
            return True


def wrap(w):
    return {"w": w, "f": np.array(w, dtype=np.uint32).view(np.float32)}


# ---------------------------------------------------------------- adversary
def may_hit(T, o, d, cap):
    """Inflated exact test in f64, vectorised over triangles."""
    o = np.asarray(o, np.float64)
    d = np.asarray(d, np.float64)
    lo, hi = 0.11 - 1e-4, max(float(cap), 0.111) + 1e-4
    a, b, c = T[:, 0], T[:, 1], T[:, 2]
    e1, e2 = b - a, c - a
    pv = np.cross(d, e2)
    det = np.einsum("ij,ij->i", e1, pv)
    scale = np.linalg.norm(e1, axis=1) * np.linalg.norm(e2, axis=1) * np.linalg.norm(d)
    ok = np.abs(det) > 1e-12 * np.maximum(scale, 1e-30)
    inv = np.where(ok, 1.0 / np.where(ok, det, 1.0), 0.0)
    s = o - a
    u = np.einsum("ij,ij->i", s, pv) * inv
    qv = np.cross(s, e1)
    v = np.einsum("ij,j->i", qv, d) * inv
    tt = np.einsum("ij,ij->i", e2, qv) * inv
    eps = 1e-6
    hit = ok & (u >= -eps) & (v >= -eps) & (u + v <= 1 + eps) & (tt >= lo) & (tt <= hi)
    if hit.any():
        return True
    # parallel / degenerate: thin-edge distance by sampling
    for k in np.nonzero(~ok)[0]:
        for p, q in ((a[k], b[k]), (b[k], c[k]), (c[k], a[k])):
            for sfr in np.linspace(0, 1, 65):
                x = p + sfr * (q - p)
                tq = np.clip(np.dot(x - o, d) / np.dot(d, d), lo, hi)
                if np.linalg.norm(x - (o + tq * d)) < 1e-3:
                    return True
    return False


class Rng:
    def __init__(self, s):
        self.s = s & 0xFFFFFFFFFFFFFFFF

    def next(self):
        s = self.s
        s ^= (s << 13) & 0xFFFFFFFFFFFFFFFF
        s ^= s >> 7
        s ^= (s << 17) & 0xFFFFFFFFFFFFFFFF
        self.s = s
        return (s >> 11) / float(1 << 53)

    def range(self, a, b):
        return a + (b - a) * self.next()


def quad(out, a, b, c, d):
    out.extend([a, b, c, a, c, d])


def tower(out, cx, cz, w, l, y0, h, yaw):
    s, c = math.sin(yaw), math.cos(yaw)
    at = lambda x, z, y: [cx + c * x - s * z, y, cz + s * x + c * z]
    hw, hl = w / 2, l / 2
    cs = [(-hw, -hl), (hw, -hl), (hw, hl), (-hw, hl)]
    for i in range(4):
        p, q = cs[i], cs[(i + 1) % 4]
        quad(out, at(p[0], p[1], y0), at(q[0], q[1], y0), at(q[0], q[1], y0 + h), at(p[0], p[1], y0 + h))
    top = [at(p[0], p[1], y0 + h) for p in cs]
    quad(out, *top)


def city(rng, off=(0.0, 0.0)):
    pts = []
    for _ in range(40):
        yaw = 0.0 if rng.next() < 0.5 else rng.range(0, 6.3)
        tower(pts, rng.range(1000, 1400), rng.range(-3000, -2600), rng.range(6, 40), rng.range(6, 40),
              rng.range(-2, 3), rng.range(8, 160), yaw)
    quad(pts, [1024, 0, -2816], [1088, 0, -2816], [1088, 50, -2816], [1024, 50, -2816])
    pts += [[1100, 5, -2700], [1300, 5.001, -2700], [1300, 5, -2700.0005]]
    pts += [[1150, 9, -2750], [1150, 9, -2750], [1170, 12, -2740]]
    pts += [[900, 300, -3100], [1500, 300, -3100], [1200, 300, -2500]]
    return [[float(F(p[0] + off[0])), float(F(p[1])), float(F(p[2] + off[1]))] for p in pts]


def facade_ray(P, rng):
    nt = len(P) // 3
    t = int(rng.next() * nt) % nt
    a, b, c = P[3 * t], P[3 * t + 1], P[3 * t + 2]
    n = cross(sub(b, a), sub(c, a))
    l = math.sqrt(dot(n, n))
    n = [x / l for x in n] if l > 0 else [0, 1, 0]
    u, v = rng.next(), rng.next()
    if u + v > 1:
        u, v = 1 - u, 1 - v
    side = 1.0 if rng.next() < 0.5 else -1.0
    p = [a[k] + u * (b[k] - a[k]) + v * (c[k] - a[k]) + side * n[k] * 0.11 for k in range(3)]
    d = [rng.range(-1, 1), rng.range(-1, 0.6), rng.range(-1, 1)]
    if dot(d, n) * side < 0:
        k2 = 2 * dot(d, n)
        d = [d[k] - k2 * n[k] for k in range(3)]
    l = max(math.sqrt(dot(d, d)), 1e-9)
    cap = [0.0, 30.0, 400.0, 1100.0][int(rng.next() * 4) % 4]
    return p, [x / l for x in d], cap


def aimed_ray(P, rng):
    """Aim exactly at a vertex / edge point; cap at, just before or past it."""
    nt = len(P) // 3
    t = int(rng.next() * nt) % nt
    a, b = P[3 * t + int(rng.next() * 3) % 3], P[3 * t + int(rng.next() * 3) % 3]
    s = [0.0, 0.5, 1.0, rng.next()][int(rng.next() * 4) % 4]
    tgt = [a[k] + s * (b[k] - a[k]) for k in range(3)]
    o = [tgt[0] + rng.range(-80, 80), tgt[1] + rng.range(-20, 80), tgt[2] + rng.range(-80, 80)]
    if rng.next() < 0.2:  # start on a cell boundary
        o[0] = 2.0 * round(o[0] / 2.0)
    d = sub(tgt, o)
    dist = math.sqrt(dot(d, d))
    d = [x / dist for x in d]
    k = int(rng.next() * 6) % 6
    cap = dist - 0.01 if k == 4 else (dist + 0.01 if k == 5 else dist * [1.0, 0.999, 1.001, 3.0][k])
    return o, d, cap


def random_ray(i, rng, off=(0.0, 0.0)):
    o = [rng.range(950, 1450) + off[0], rng.range(-5, 320), rng.range(-3050, -2550) + off[1]]
    if i % 7 == 1:
        o[0] = 1024.0 + off[0] + 2.0 * math.floor(rng.next() * 100)
    if i % 11 == 1:
        o[2] = -2816.0 + off[1]
    d = [rng.range(-1, 1), rng.range(-1, 1), rng.range(-1, 1)]
    k = i % 13
    if k == 1:
        d = [1.0, 0.0, 0.0]
    elif k == 3:
        d = [0.0, -1.0, 0.0]
    elif k == 5:
        d = [0.0, 0.0, -1.0]
    elif k == 7:
        d = [1.0, 0.0, 1.0]
    elif k == 9:
        d = [-1.0, 1e-25, 1.0]
    elif k == 11:
        d = [x * 37.0 for x in d]
    cap = [0.0, 0.05, 25.0, 300.0, 1100.0, 5000.0][int(rng.next() * 6) % 6]
    return o, d, cap


def flat_wall_checks():
    pts = []
    quad(pts, [0, 0, 0], [200, 0, 0], [200, 120, 0], [0, 120, 0])
    t = wrap(table(pts))
    o = [57.3, 60.0, -0.11]
    return {
        "leave_down": city_empty(t, o, [0.3, -0.4, -0.866], 1100.0) is True,
        "graze_away": city_empty(t, o, [1.0, 0.0, -0.0005], 1100.0) is True,
        "graze_into": city_empty(t, o, [1.0, 0.0, 0.002], 1100.0) is False,
        "back_through": city_empty(t, o, [0.0, 0.0, 1.0], 5.0) is False,
        "hit_at_tmin_edge": city_empty(t, [57.3, 60.0, -0.2], [0.0, 0.0, 1.0], 0.2) is False,
        "hit_at_cap": city_empty(t, [57.3, 60.0, -50.0], [0.0, 0.0, 1.0], 50.0) is False,
        "disabled_empty": city_empty(wrap(table([])), o, [0, 1, 0], 10.0) is False,
        "disabled_nan": table([[float("nan"), 0, 0], [1, 0, 0], [0, 1, 0]])[1] == 0,
    }


def main():
    out = sys.argv[1]
    rays = int(sys.argv[2]) if len(sys.argv) > 2 else 6000
    seed = int(sys.argv[3]) if len(sys.argv) > 3 else 0x5EED217B
    off = (float(sys.argv[4]), float(sys.argv[5])) if len(sys.argv) > 5 else (0.0, 0.0)
    os.makedirs(out, exist_ok=False)
    rng = Rng(seed)
    P = city(rng, off)
    w = table(P)
    t = wrap(w)
    T = np.asarray(P, np.float64).reshape(-1, 3, 3)
    stats = {"triangles": len(P) // 3, "words": len(w), "fine": float(unbits(w[6])),
             "blocks": w[10], "kinds": {}}
    fails = []
    for i in range(rays):
        kind = ["facade", "aimed", "random"][i % 3]
        o, d, cap = (facade_ray(P, rng) if kind == "facade" else
                     aimed_ray(P, rng) if kind == "aimed" else random_ray(i, rng, off))
        o32 = [float(F(x)) for x in o]
        d32 = [float(F(x)) for x in d]
        c32 = float(F(cap))
        empty = city_empty(t, o32, d32, c32)
        hit = may_hit(T, o32, d32, c32)
        k = stats["kinds"].setdefault(kind, {"rays": 0, "reachable": 0, "proved_empty": 0, "false_skip": 0})
        k["rays"] += 1
        k["reachable"] += int(hit)
        k["proved_empty"] += int(empty)
        if empty and hit:
            k["false_skip"] += 1
            fails.append({"i": i, "o": o32, "d": d32, "cap": c32})
            break  # first false skip stops the run
    stats["flat_wall"] = flat_wall_checks()
    stats["false_skips"] = fails
    stats["seed"] = seed
    stats["offset"] = off
    with open(os.path.join(out, "mirror.json"), "w") as fh:
        json.dump(stats, fh, indent=1)
    print(json.dumps(stats, indent=1))
    ok = not fails and all(stats["flat_wall"].values())
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
