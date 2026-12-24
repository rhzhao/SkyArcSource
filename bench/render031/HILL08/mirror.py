"""Line-by-line Python mirror of hill08.rs on a small synthetic map.

Static logic check only (no Rust, no GPU, small grid). Verifies:
  1. top=0 reproduces a direct port of TraceBuilder::mobile_relief exactly;
  2. the proxy has the same open-edge length as the original (no crack or
     T-junction) for every tested configuration;
  3. the exact deviation bounds dense random samples and stays <= tol;
  4. shore, steep and crest cells are never inside a merged block.
Usage: python3 -B mirror.py <new output dir>
"""
import math, random, sys, json
from pathlib import Path

W = 48                     # 64 m cells per side (real map: 768)
NODES = 4 * W + 1
SPAN = W * 32.0            # half extent in metres
DISK = 900.0               # scaled stand-in for the 10240 m disk
FREE, SHORE, STEEP, CREST, UNTESTED = 0, 1, 2, 3, 255


def terrain(seed):
    rnd = random.Random(seed)
    waves = [(rnd.uniform(0.002, 0.02), rnd.uniform(0.002, 0.02), rnd.uniform(0, 6.3), rnd.uniform(0.2, 2.0)) for _ in range(6)]
    h = [0.0] * (NODES * NODES)
    for v in range(NODES):
        for u in range(NODES):
            x, z = u * 16 - SPAN, v * 16 - SPAN
            y = 40 + sum(a * math.sin(fx * x + fz * z + p) for fx, fz, p, a in waves)
            y -= 70 * max(0.0, (x + z) / (2 * SPAN))              # slope into a sea corner
            y += 120 * math.exp(-((x - 300) ** 2) / 900.0) * (z < 400)  # sharp ridge (cliff faces)
            if (x + 500) ** 2 + (z - 500) ** 2 < 160 ** 2:          # alpine lake basin
                y = min(y, 25.0)
            y += 30 * max(0.0, 1 - abs(z + 600) / 25.0)             # crest line
            h[v * NODES + u] = float(f32(y))
    return h


def f32(x):
    import struct
    return struct.unpack('f', struct.pack('f', x))[0]


def water(x, z):
    return 25.0 if (x + 500) ** 2 + (z - 500) ** 2 < 175 ** 2 else 0.0


def mobile_relief(h):
    """Direct port of TraceBuilder::mobile_relief (DISK scaled)."""
    point = lambda x, z: (x * 16.0 - SPAN, h[z * NODES + x], z * 16.0 - SPAN)
    fine = fine_map(h)
    out = []
    def push(a, b, c):
        if max(a[1], b[1], c[1]) >= -9.0:
            out.append((a, b, c))
    for z in range(W):
        for x in range(W):
            u, v = x * 4, z * 4
            k = z * W + x
            if fine[k]:
                for a, b in [(u, v), (u + 2, v), (u, v + 2), (u + 2, v + 2)]:
                    l, r = point(a, b + 2), point(a + 2, b)
                    push(point(a, b), l, r)
                    push(r, l, point(a + 2, b + 2))
            else:
                split = [x > 0 and fine[k - 1], z + 1 < W and fine[k + W], x + 1 < W and fine[k + 1], z > 0 and fine[k - W]]
                corner = [point(u, v), point(u, v + 4), point(u + 4, v + 4), point(u + 4, v)]
                a, b, c, d = corner
                if True not in split:
                    push(a, b, d); push(d, b, c); continue
                mid = [point(u, v + 2), point(u + 2, v + 4), point(u + 4, v + 2), point(u + 2, v)]
                centre = point(u + 2, v + 2)
                for i in range(4):
                    p, q = corner[i], corner[(i + 1) % 4]
                    if split[i]:
                        push(p, mid[i], centre); push(mid[i], q, centre)
                    else:
                        push(p, q, centre)
    return out


def fine_map(h):
    fine = [False] * (W * W)
    for z in range(W):
        for x in range(W):
            dx = x * 64.0 + 32.0 - SPAN
            dz = z * 64.0 + 32.0 - SPAN
            ys = [h[(4 * z + 2 * j) * NODES + 4 * x + 2 * i] for j in range(3) for i in range(3)]
            fine[z * W + x] = dx * dx + dz * dz < DISK * DISK or (min(ys) < 3.0 and max(ys) >= -9.0)
    return fine


class Plan:
    def __init__(self, h, fine, lvl):
        self.h, self.fine, self.lvl = h, fine, lvl

    def node(self, u, v):
        return (float(u), float(v), self.h[v * NODES + u])

    def leaf_of(self, x, z):
        n = 1 << self.lvl[z * W + x]
        return (x & ~(n - 1), z & ~(n - 1), n)

    def native(self, cx, cz, u, v):
        k = cz * W + cx
        if self.lvl[k] == 0 and self.fine[k]:
            return True
        bx, bz, n = self.leaf_of(cx, cz)
        return (u == 4 * bx or u == 4 * (bx + n)) and (v == 4 * bz or v == 4 * (bz + n))

    def edge_native(self, along_u, t, far, line):
        first = t // 4 - 1 if t % 4 == 0 else t // 4
        for c in range(first, t // 4 + 1):
            if (self.native(c, far, t, line) if along_u else self.native(far, c, line, t)):
                return True
        return False

    def ring(self, bx, bz, n):
        u0, v0, u1, v1 = 4 * bx, 4 * bz, 4 * (bx + n), 4 * (bz + n)
        r = [(u0, v0)]
        if bx > 0:
            r += [(u0, v) for v in range(v0 + 2, v1, 2) if self.edge_native(False, v, bx - 1, u0)]
        r.append((u0, v1))
        if bz + n < W:
            r += [(u, v1) for u in range(u0 + 2, u1, 2) if self.edge_native(True, u, bz + n, v1)]
        r.append((u1, v1))
        if bx + n < W:
            r += [(u1, v) for v in reversed(range(v0 + 2, v1, 2)) if self.edge_native(False, v, bx + n, u1)]
        r.append((u1, v0))
        if bz > 0:
            r += [(u, v0) for u in reversed(range(u0 + 2, u1, 2)) if self.edge_native(True, u, bz - 1, v0)]
        return r

    def leaf(self, bx, bz, n):
        k = bz * W + bx
        u0, v0, u1, v1 = 4 * bx, 4 * bz, 4 * (bx + n), 4 * (bz + n)
        out = []
        if n == 1 and self.lvl[k] == 0 and self.fine[k]:
            for a, b in [(u0, v0), (u0 + 2, v0), (u0, v0 + 2), (u0 + 2, v0 + 2)]:
                l, r = self.node(a, b + 2), self.node(a + 2, b)
                out.append((self.node(a, b), l, r))
                out.append((r, l, self.node(a + 2, b + 2)))
            return out
        ring = self.ring(bx, bz, n)
        if len(ring) == 4:
            a, b, c, d = self.node(u0, v0), self.node(u0, v1), self.node(u1, v1), self.node(u1, v0)
            return [(a, b, d), (d, b, c)]
        centre = self.node((u0 + u1) // 2, (v0 + v1) // 2)
        for i in range(len(ring)):
            p, q = ring[i], ring[(i + 1) % len(ring)]
            out.append((self.node(*p), self.node(*q), centre))
        return out

    def emit(self):
        out = []
        for z in range(W):
            for x in range(W):
                bx, bz, n = self.leaf_of(x, z)
                if (bx, bz) != (x, z):
                    continue
                for t in self.leaf(bx, bz, n):
                    if max(t[0][2], t[1][2], t[2][2]) >= -9.0:
                        out.append(t)
        return out


def interpolate(tris, u, v):
    best = (-math.inf, math.nan)
    for a, b, c in tris:
        det = (b[0] - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (b[1] - a[1])
        if abs(det) < 1e-9:
            continue
        l1 = ((u - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (v - a[1])) / det
        l2 = ((b[0] - a[0]) * (v - a[1]) - (u - a[0]) * (b[1] - a[1])) / det
        l0 = 1 - l1 - l2
        y = l0 * a[2] + l1 * b[2] + l2 * c[2]
        m = min(l0, l1, l2)
        if m >= -1e-5:
            return y
        if m > best[0]:
            best = (m, y)
    return best[1]


def base_eval(base, u, v, centre):
    du, dv = centre[0] - u, centre[1] - v
    ln = math.hypot(du, dv)
    pu, pv = (u + du / ln * 1e-2, v + dv / ln * 1e-2) if ln > 1e-6 else (u, v)
    cell = lambda p: min(max(int(math.floor(p * 0.25)), 0), W - 1)
    return interpolate(base.leaf(cell(pu), cell(pv), 1), u, v)


def deviation(base, tris, u0, v0, u1, v1):
    centre = ((u0 + u1) * 0.5, (v0 + v1) * 0.5)
    worst = 0.0
    for v in range(v0, v1 + 1, 2):
        for u in range(u0, u1 + 1, 2):
            worst = max(worst, abs(base_eval(base, u, v, centre) - interpolate(tris, u, v)))
    keys = [lambda p: p[0], lambda p: p[1], lambda p: p[0] + p[1], lambda p: p[0] - p[1]]
    for t in tris:
        for a, b in [(t[0], t[1]), (t[1], t[2]), (t[2], t[0])]:
            for key in keys:
                ka, kb = key(a), key(b)
                if abs(kb - ka) < 1e-3:
                    continue
                hi = max(ka, kb)
                k = math.floor(min(ka, kb) * 0.5) * 2 + 2
                while k < hi - 1e-4:
                    r = (k - ka) / (kb - ka)
                    pu, pv = a[0] + r * (b[0] - a[0]), a[1] + r * (b[1] - a[1])
                    g = a[2] + r * (b[2] - a[2])
                    worst = max(worst, abs(base_eval(base, pu, pv, centre) - g))
                    k += 2
    return worst


def free_map(h, cfg):
    m = 2 * W + 1
    wn = [water(i * 32 - SPAN, j * 32 - SPAN) for j in range(m) for i in range(m)]
    wcell = [max(wn[(2 * z + j) * m + 2 * x + i] for j in range(3) for i in range(3)) for z in range(W) for x in range(W)]
    at = lambda u, v: h[v * NODES + u]
    reason = [FREE] * (W * W)
    for z in range(W):
        for x in range(W):
            w = max(wcell[j * W + i] for j in range(max(z - 1, 0), min(z + 1, W - 1) + 1) for i in range(max(x - 1, 0), min(x + 1, W - 1) + 1))
            u0, v0 = 4 * x, 4 * z
            lo, steep, bend = math.inf, 0.0, 0.0
            for v in range(v0, v0 + 5):
                for u in range(u0, u0 + 5):
                    y = at(u, v)
                    lo = min(lo, y)
                    if u < u0 + 4: steep = max(steep, abs(at(u + 1, v) - y))
                    if v < v0 + 4: steep = max(steep, abs(at(u, v + 1) - y))
                    if u > 0 and u + 1 < NODES: bend = max(bend, abs(at(u - 1, v) - 2 * y + at(u + 1, v)))
                    if v > 0 and v + 1 < NODES: bend = max(bend, abs(at(u, v - 1) - 2 * y + at(u, v + 1)))
            reason[z * W + x] = SHORE if not (lo - w >= cfg['shore']) else STEEP if not (steep <= cfg['slope'] * 16) else CREST if not (bend <= cfg['crest']) else FREE
    return reason


def settle(base, reason, cfg, l, bx, bz, lvl, devs):
    if l == 0:
        return
    n = 1 << l
    if all(reason[z * W + x] == FREE for z in range(bz, bz + n) for x in range(bx, bx + n)):
        u0, v0, u1, v1 = 4 * bx, 4 * bz, 4 * (bx + n), 4 * (bz + n)
        a, b, c, d = base.node(u0, v0), base.node(u0, v1), base.node(u1, v1), base.node(u1, v0)
        dev = deviation(base, [(a, b, d), (d, b, c)], u0, v0, u1, v1)
        if dev <= cfg['tol']:
            for z in range(bz, bz + n):
                for x in range(bx, bx + n):
                    lvl[z * W + x] = l
            devs[bz * W + bx] = dev
            return
    half = n // 2
    for dx, dz in [(0, 0), (half, 0), (0, half), (half, half)]:
        settle(base, reason, cfg, l - 1, bx + dx, bz + dz, lvl, devs)


def build(h, cfg):
    fine = fine_map(h)
    base = Plan(h, fine, [0] * (W * W))
    baseline = len(base.emit())
    reason = [UNTESTED] * (W * W) if cfg['top'] == 0 else free_map(h, cfg)
    lvl, devs = [0] * (W * W), [0.0] * (W * W)
    nt = 1 << cfg['top']
    if cfg['top'] > 0:
        for bz in range(0, W, nt):
            for bx in range(0, W, nt):
                settle(base, reason, cfg, cfg['top'], bx, bz, lvl, devs)
    plan = Plan(h, fine, lvl)
    memo = {}
    for z in range(W):
        for x in range(W):
            bx, bz, n = plan.leaf_of(x, z)
            if n > 1 and (bx, bz) == (x, z):
                u0, v0, u1, v1 = 4 * x, 4 * z, 4 * (x + n), 4 * (z + n)
                memo[(x, z, n)] = ([(u0, v0), (u0, v1), (u1, v1), (u1, v0)], devs[z * W + x])
    rounds = 0
    while cfg['top'] > 0:
        rounds += 1
        assert rounds <= 256
        split = []
        for z in range(W):
            for x in range(W):
                bx, bz, n = plan.leaf_of(x, z)
                if (bx, bz) != (x, z) or (n == 1 and fine[z * W + x]):
                    continue
                ring = plan.ring(x, z, n)
                if n == 1 and ring == base.ring(x, z, 1):
                    continue
                if (x, z, n) in memo and memo[(x, z, n)][0] == ring:
                    continue
                tris = plan.leaf(x, z, n)
                dev = deviation(base, tris, 4 * x, 4 * z, 4 * (x + n), 4 * (z + n))
                if dev <= cfg['tol']:
                    memo[(x, z, n)] = (ring, dev)
                elif n > 1:
                    split.append((x, z, n))
                else:
                    for cx, cz in [(x - 1, z), (x + 1, z), (x, z - 1), (x, z + 1)]:
                        if 0 <= cx < W and 0 <= cz < W and plan.lvl[cz * W + cx] > 0:
                            split.append(plan.leaf_of(cx, cz))
        if not split:
            break
        for bx, bz, n in sorted(set(split)):
            if plan.leaf_of(bx, bz) != (bx, bz, n):
                continue
            l = plan.lvl[bz * W + bx] - 1
            for z in range(bz, bz + n):
                for x in range(bx, bx + n):
                    plan.lvl[z * W + x] = l
    leaves = []
    for z in range(W):
        for x in range(W):
            bx, bz, n = plan.leaf_of(x, z)
            if (bx, bz) != (x, z):
                continue
            if n == 1 and (fine[z * W + x] or plan.ring(x, z, 1) == base.ring(x, z, 1)):
                continue
            leaves.append((bx, bz, n, memo[(x, z, n)][1]))
    soup = plan.emit()
    assert 0 < len(soup) <= baseline
    return dict(soup=soup, baseline=baseline, lvl=plan.lvl, reason=reason, leaves=leaves, rounds=rounds, plan=plan, base=base)


def open_length(tris):
    edges = {}
    nid = lambda p: (round(p[0]), round(p[1]))
    for t in tris:
        for a, b in [(0, 1), (1, 2), (2, 0)]:
            e = tuple(sorted((nid(t[a]), nid(t[b]))))
            edges[e] = edges.get(e, 0) + 1
    border = lambda q: q[0] in (0, NODES - 1) or q[1] in (0, NODES - 1)
    return sum(math.dist(a, b) * 16 for (a, b), c in edges.items() if c == 1 and not (border(a) and border(b)))


def node_tris(soup):
    """World soup -> node-unit triangles for the edge check."""
    return [tuple(((p[0] + SPAN) / 16, (p[2] + SPAN) / 16, p[1]) for p in t) for t in soup]


def main(out):
    out = Path(out)
    out.mkdir()
    results = []
    for seed in (1, 2):
        h = terrain(seed)
        direct = mobile_relief(h)
        ident = build(h, dict(tol=0.5, slope=0.25, crest=1.5, shore=8.0, top=0))
        world = lambda t: tuple((p[0] * 16.0 - SPAN, p[2], p[1] * 16.0 - SPAN) for p in t)
        assert [world(t) for t in ident['soup']] == direct, 'identity failed'
        base_open = open_length(ident['soup'])
        for top in (1, 2, 3):
            for tol in (0.25, 0.5, 2.0):
                cfg = dict(tol=tol, slope=0.25, crest=1.5, shore=8.0, top=top)
                p = build(h, cfg)
                open_len = open_length(p['soup'])
                assert abs(open_len - base_open) < 1e-6, ('crack', seed, cfg, base_open, open_len)
                rnd = random.Random(seed * 100 + top)
                sampled, exact = 0.0, 0.0
                for bx, bz, n, dev in p['leaves']:
                    assert dev <= tol + 1e-9
                    exact = max(exact, dev)
                    for z in range(bz, bz + n):
                        for x in range(bx, bx + n):
                            assert n == 1 or p['reason'][z * W + x] == FREE
                    tris = p['plan'].leaf(bx, bz, n)
                    u0, v0, size = 4 * bx, 4 * bz, 4 * n
                    centre = (u0 + size / 2, v0 + size / 2)
                    for _ in range(300):
                        u, v = u0 + rnd.random() * size, v0 + rnd.random() * size
                        d = abs(base_eval(p['base'], u, v, centre) - interpolate(tris, u, v))
                        assert d <= dev + 2e-4, ('sample above exact bound', d, dev)
                        sampled = max(sampled, d)
                counts = [sum(1 for z in range(W) for x in range(W) if p['plan'].leaf_of(x, z) == (x, z, 1 << l)) for l in range(4)]
                row = dict(seed=seed, top=top, tol=tol, original=ident['baseline'], proxy=len(p['soup']), leaves=counts,
                           changed=len(p['leaves']), exact_max=round(exact, 4), sampled_max=round(sampled, 4),
                           rounds=p['rounds'], open_original=round(base_open, 3), open_proxy=round(open_len, 3),
                           free=p['reason'].count(FREE), shore=p['reason'].count(SHORE), steep=p['reason'].count(STEEP), crest=p['reason'].count(CREST))
                results.append(row)
                print(json.dumps(row))
    (out / 'mirror.json').write_text(json.dumps(results, indent=1))
    print('mirror ok', len(results), 'configurations')


if __name__ == '__main__':
    main(sys.argv[1])
