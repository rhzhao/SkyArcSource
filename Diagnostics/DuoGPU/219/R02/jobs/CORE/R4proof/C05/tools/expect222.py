"""C05 R4proof · independent offline expectations for the 222 dynamic diagnostic.

Usage: python3 -I -B expect222.py <dry222a src root> <out.json>

Read only. Rebuilds K06-340 exactly as dry222a does and applies dry222a's own
rules, transcribed from the packaged source (sha256 printed):
  kovik::append_city   part = [3.5,3.51,3.52,3.53][detail]; triangles (0,1,2),(0,2,3)
  world::cluster       reach = [inf, 2500, 5000, 10000][detail]
  trace::class_of      inf->0, >7500->1, >3750->2, else 3
  trace::trace_tier    cap >= 7.5M: tier = class; else class<2 keeps, class 2
                       with paint[3] in {6,35,39,43,44} keeps 2, otherwise class+1
  trace::solid         f32 |(p1-p0)x(p2-p0)|^2 > 1e-10 (glam Vec3 scalar order)
  trace::building_surface  district part; drop k in 23.5..28.5, 31, 51, 52, 46, 47
  trace::fit           keeps tiers < open, open in 1..=5 (CLASSES = 5 outside tests)
for every mode (offsets as dyn219.rs: near (60,0,25), far (400,0,-300), dy 0)
and every possible `open`, desktop and mobile caps, plus no-RT. Also the
map-wide paint counts per packet (faces and reflection shells) with the
exact f32 shell-tint comparison dyn219.rs::shells uses.
"""
from pathlib import Path
import hashlib, json, struct, sys, zlib
import numpy as np

LAYERS = [('atlas150', '01'), ('atlas150', '02'), ('atlas152', '03'), ('atlas152', '04'),
          ('atlas150', '05'), ('atlas152', '06'), ('atlas150', '07'), ('atlas154', '08')]
FIRST, LAST = 465473, 467098
F = np.float32
OFF = {'old': (F(0), F(0), F(0)), 'near': (F(60), F(0), F(25)), 'far': (F(400), F(0), F(-300))}
KEEP2 = {6, 35, 39, 43, 44}


def records(b):
    n = struct.unpack_from('<I', b, 8)[0]
    p = 20
    for j in range(n):
        m, d, k = b[p], b[p + 1], b[p + 2]
        rgb = tuple(b[p + 3:p + 6])
        q = np.frombuffer(b, '<f4', 3 * m, p + 6).reshape(m, 3)
        p += 6 + 12 * m + 12 * (24 <= k <= 27)
        yield j, m, d, k, rgb, q
    return p


def tail(b):
    n = struct.unpack_from('<I', b, 8)[0]
    p = 20
    for _ in range(n):
        m, k = b[p], b[p + 2]
        p += 6 + 12 * m + 12 * (24 <= k <= 27)
    c = struct.unpack_from('<I', b, p)[0]
    return np.frombuffer(b, '<f4', 12 * c, p + 4).reshape(c, 12)


def area2(a, b_, c):
    u = (b_ - a).astype(F)
    v = (c - a).astype(F)
    x = F(u[1] * v[2] - v[1] * u[2])
    y = F(u[2] * v[0] - v[2] * u[0])
    z = F(u[0] * v[1] - v[0] * u[1])
    return F(F(F(x * x) + F(y * y)) + F(z * z))


def tier(cls, k, mobile):
    if cls < 2 or not mobile:
        return cls
    if cls == 2 and k in KEEP2:
        return 2
    return cls + 1


def main():
    root, out = Path(sys.argv[1]), Path(sys.argv[2])
    srcs = {r: hashlib.sha256((root / r).read_bytes()).hexdigest() for r in
            ('graphics/src/apple/trace.rs', 'graphics/src/world.rs', 'graphics/src/world/kovik.rs', 'graphics/src/world/dyn219.rs')}
    raw6 = (root / 'graphics/assets/atlas152/06.z').read_bytes()
    b6 = zlib.decompress(raw6)
    k06 = [(m, d, k, rgb, q.copy()) for j, m, d, k, rgb, q in records(b6) if FIRST <= j <= LAST]
    assert len(k06) == LAST - FIRST + 1
    tris = []  # (detail, k, rgb, [p0,p1,p2])
    for m, d, k, rgb, q in k06:
        for t in [(0, 1, 2)] + ([(0, 2, 3)] if m == 4 else []):
            tris.append((d, k, rgb, q[list(t)]))
    assert len(tris) == 3245
    drop_k = lambda k: 23.5 <= k <= 28.5 or k in (31, 51, 52, 46, 47)
    border = []
    per_site = {}
    for site, o in OFF.items():
        rows = []
        for d, k, rgb, p in tris:
            pp = (p + np.array(o, F)).astype(F)
            a2 = area2(pp[0], pp[1], pp[2])
            ok = bool(np.isfinite(pp).all() and a2 > F(1e-10))
            if F(1e-11) < a2 < F(1e-9):
                border.append((site, float(a2)))
            cls = [0, 3, 2, 1][d]
            rows.append((d, k, cls, ok, not drop_k(k)))
        per_site[site] = rows

    def blas(site, mobile, open_):
        return sum(1 for d, k, cls, ok, surf in per_site[site] if ok and surf and tier(cls, k, mobile) < open_)

    by_detail = {d: sum(1 for t in tris if t[0] == d) for d in range(4)}
    excluded_k = sum(1 for d, k, cls, ok, surf in per_site['old'] if not surf)
    degenerate = {s: sum(1 for r in per_site[s] if not r[3]) for s in OFF}
    table = {}
    for cap, mobile in (('desktop_ge_7.5M', False), ('mobile_5.8M', True)):
        table[cap] = {}
        for open_ in range(5, 0, -1):
            table[cap][f'open{open_}'] = {s: blas(s, mobile, open_) for s in OFF}
        table[cap]['tiers_present'] = sorted({tier(cls, k, mobile) for d, k, cls, ok, surf in per_site['old'] if ok and surf})

    modes = {}
    for mode, (old, near, far) in {
            'base': ('old', None, None), 'reject': ('old', None, None), 'undo': ('old', None, None), 'paint': ('old', None, None),
            'remove': (None, None, None), 'move': (None, 'near', None), 'redo': (None, 'near', None), 'rebuild': (None, None, 'far')}.items():
        modes[mode] = {'raster_main_mirror_shadow_casters': {'old': 3245 if old else 0, 'near': 3245 if near else 0, 'far': 3245 if far else 0}}
        for cap in table:
            modes[mode][f'blas_{cap}'] = {
                f'open{o}': {'old': table[cap][f'open{o}']['old'] if old else 0,
                             'near': table[cap][f'open{o}']['near'] if near else 0,
                             'far': table[cap][f'open{o}']['far'] if far else 0} for o in range(5, 0, -1)}
        modes[mode]['no_rt'] = 'no BLAS content rows at all (BLAS channel absent)'

    # Map-wide paint: key = K06 dominant structural (k, rgb) by triangles.
    hist = {}
    for d, k, rgb, p in tris:
        if not (k in (24, 25, 26, 27, 28, 31, 46, 47, 51, 52)):
            hist[(k, rgb)] = hist.get((k, rgb), 0) + 1
    key = sorted(hist.items(), key=lambda kv: (-kv[1], kv[0]))[0][0]
    lin = [F(F(c) / F(255)) for c in key[1]]
    lin = [F(x * x) for x in lin]
    lin_bits = [int(np.array(x, F).view(np.uint32)) for x in lin]
    paint = {'key': {'k': key[0], 'rgb': list(key[1]), 'linear_bits': [f'{x:08x}' for x in lin_bits]}, 'packets': []}
    total_faces = total_k06 = total_shells = 0
    for i, (dname, n) in enumerate(LAYERS):
        b = zlib.decompress((root / 'graphics/assets' / dname / f'{n}.z').read_bytes())
        faces = k06f = before = 0
        for j, m, d, k, rgb, q in records(b):
            if k == key[0] and rgb == key[1] and not (24 <= k <= 27):
                if i == 5 and FIRST <= j <= LAST:
                    k06f += 1
                else:
                    faces += 1
                    if i < 5 or (i == 5 and j < FIRST):
                        before += 1
        sh = tail(b)
        tint_bits = sh[:, 8:11].copy().view(np.uint32)
        match = int(((sh[:, 11] == F(key[0])) & (tint_bits == np.array(lin_bits, np.uint32)).all(axis=1)).sum())
        paint['packets'].append({'layer': i, 'packet': f'{dname}/{n}', 'faces_other': faces, 'faces_k06': k06f, 'shells_recoloured': match,
                                 'faces_painted_before_k06_check': before})
        total_faces += faces
        total_k06 += k06f
        total_shells += match
    shell340 = tail(b6)[340]
    paint['expected_DYN219'] = {'painted_k06_faces': total_k06, 'painted_other_faces': total_faces, 'shells_painted': total_shells}
    paint['shell_340'] = {'tint_rgb': [float(x) for x in shell340[8:11]], 'tint_k': float(shell340[11]),
                          'recoloured': bool(shell340[11] == F(key[0]) and list(shell340[8:11].view(np.uint32)) == lin_bits)}
    pre = sum(p_['faces_painted_before_k06_check'] for p_ in paint['packets'])
    paint['cross_packet'] = {'faces_painted_before_packet5_check': pre,
                             'rule': 'an in-stream refusal in packet 5 cannot undo these: the run is invalid (hard blocker)'}

    res = {'sources_sha256': srcs, 'atlas152_06_sha256': hashlib.sha256(raw6).hexdigest(),
           'k06': {'triangles': 3245, 'by_detail': by_detail, 'class_by_detail': {0: 0, 1: 3, 2: 2, 3: 1},
                   'building_surface_excluded': excluded_k, 'degenerate_by_site': degenerate,
                   'near_threshold_area2': border},
           'tiers': table, 'modes': modes, 'paint': paint}
    out.write_text(json.dumps(res, indent=1))
    print(json.dumps({k: res[k] for k in ('sources_sha256', 'k06', 'tiers')}, indent=1))
    print(json.dumps(paint['expected_DYN219']), json.dumps(paint['shell_340']), json.dumps(paint['cross_packet']))


if __name__ == '__main__':
    main()
