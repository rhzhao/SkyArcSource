"""OWN11 · read only. Item-by-item manifest of one source-record instance.
Usage: manifest.py <root> <packet> <first> <last> <shell> <out dir (new)>
Writes manifest.csv (one row per emitted triangle) and summary.txt. Refuses to
overwrite. The constants printed under `rust:` are what patch.py embeds."""
from pathlib import Path
import sys, collections, struct
import numpy as np
sys.path.insert(0, str(Path(__file__).parent))
from survey import decode, verts, local, NOT_STRUCT

FNV0, FNVP, M64 = 0xcbf29ce484222325, 0x100000001b3, (1 << 64) - 1


def fnv(data, h=FNV0):
    for x in data:
        h = ((h ^ x) * FNVP) & M64
    return h


def f32(x):
    return np.float32(x)


def vertex(points, j, k, rgb, ribbon, extra):
    """Same construction as kovik::append_city before Mesh::cluster."""
    p = points[j]
    if ribbon:
        s, t, w = extra
        paint = [[s, s, t, t][j], f32([-0.5, 0.5, 0.5, -0.5][j]) * w, w, f32(k)]
    else:
        r, g, b = [(f32(c) / f32(255.)) * (f32(c) / f32(255.)) for c in rgb]
        paint = [r, g, b, f32(k)]
    n = [f32(0.6), f32(-0.8), f32(0.)]
    if 54 <= k <= 60:
        a = points[0].astype(np.float32)
        ab = points[1] - a
        ac = points[2] - a
        c = np.cross(ab, ac).astype(np.float32)
        ln = np.float32(np.sqrt(np.float32((c * c).sum())))
        if ln > 0 and np.isfinite(ln):
            n = list((c / ln).astype(np.float32))  # try_normalize; exact parity not claimed
    return [f32(x) for x in p] + n + [f32(x) for x in paint]


def main():
    root, pk, first, last, si, out = Path(sys.argv[1]), sys.argv[2], int(sys.argv[3]), int(sys.argv[4]), int(sys.argv[5]), Path(sys.argv[6])
    out.mkdir(parents=True, exist_ok=False)
    sha, b, head, off, shells, tail, size = decode(root / 'graphics/assets' / pk)
    s = shells[si]
    rows, keys = [], []
    raw = FNV0
    hist = collections.Counter()
    for j in range(first, last + 1):
        n, d, k = (int(x) for x in head[j, :3])
        rgb = head[j, 3:6].tolist()
        ribbon = 24 <= k <= 27
        start = int(off[j]) - 6
        nbytes = 6 + 12 * n + 12 * ribbon
        raw = fnv(b[start:start + nbytes], raw)
        q = verts(b, head, off, j).copy()
        extra = np.frombuffer(b, '<f4', 3, int(off[j]) + 12 * n) if ribbon else None
        vv = [vertex(q, i, k, rgb, ribbon, extra) for i in range(n)]
        tris = [(0, 1, 2)] + ([(0, 2, 3)] if n == 4 else [])
        for t in tris:
            tri = q[list(t)]
            area2 = float((np.cross(tri[1] - tri[0], tri[2] - tri[0]) ** 2).sum())
            st = k not in NOT_STRUCT
            key = tuple(int(np.float32(x).view(np.uint32)) for i in t for x in vv[i])
            keys.append(key)
            rt = st and d == 0 and area2 > 1e-10
            hist[(d, k, rt)] += 1
            rows.append((j, len(rows), n, d, k, *rgb, int(st), int(rt), *[round(float(x), 4) for x in tri.ravel()]))
    dup = len(keys) - len(set(keys))
    digest = FNV0
    for key in sorted(keys):
        digest = fnv(struct.pack('<30I', *key), digest)
    P = np.array([r[-9:] for r in rows]).reshape(-1, 3)
    shell_bits = [int(np.float32(x).view(np.uint32)) for x in s]
    with open(out / 'manifest.csv', 'x') as f:
        f.write('record,triangle,n,detail,material,r,g,b,structural,rt_tier0,x0,y0,z0,x1,y1,z1,x2,y2,z2\n')
        for r in rows:
            f.write(','.join(map(str, r)) + '\n')
    lines = [
        f'packet {pk} sha256 {sha}',
        f'records {first}..={last} ({last - first + 1}) triangles {len(rows)} duplicate keys {dup}',
        f'bbox {P.min(0).round(3).tolist()} {P.max(0).round(3).tolist()}',
        f'shell {si} {s.tolist()}',
        f'detail/material/rt -> triangles {sorted(hist.items())}',
        f'rt tier0 (d0, structural, non-degenerate) {sum(v for (d, k, rt), v in hist.items() if rt)}',
        f'materials {sorted(set(k for (d, k, rt) in hist))}',
        'rust:',
        f'  RECORD_FNV = 0x{raw:016x}',
        f'  KEY_DIGEST = 0x{digest:016x}',
        f'  TRIANGLES = {len(rows)}',
        f'  SHELL_BITS = [{", ".join(f"0x{x:08x}" for x in shell_bits)}]',
    ]
    (out / 'summary.txt').open('x').write('\n'.join(lines) + '\n')
    print('\n'.join(lines))


if __name__ == '__main__':
    main()
