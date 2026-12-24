"""OWN11 · read only. Decode one KOVIK005 district packet with record ordinals and
check whether the faces around a shell form a separable source-record set.
Usage: survey.py <root> <packet e.g. atlas152/06.z> <shell index> [--dump out.npz]
No GPU, no build. Prints record runs, connectivity and neighbour overlaps."""
from pathlib import Path
import struct, zlib, sys, collections, hashlib
import numpy as np

STRUCT_ROAD = (24, 25, 26, 27, 28)
NOT_STRUCT = {24, 25, 26, 27, 28, 31, 46, 47, 51, 52}


def decode(path):
    raw = path.read_bytes()
    sha = hashlib.sha256(raw).hexdigest()
    b = zlib.decompress(raw)
    magic, n, nv, ni = struct.unpack_from('<8s3I', b)
    assert magic == b'KOVIK005', magic
    p = 20
    head = np.empty((n, 6), np.uint8)
    off = np.empty(n, np.int64)
    for j in range(n):
        h = b[p:p + 6]
        head[j] = np.frombuffer(h, np.uint8)
        off[j] = p + 6
        m, k = h[0], h[2]
        p += 6 + 12 * m + 12 * (24 <= k <= 27)
    assert int((head[:, 0].astype(np.int64) - 2).sum()) * 3 == ni
    m = struct.unpack_from('<I', b, p)[0]
    shells = np.frombuffer(b, '<f4', m * 12, p + 4).reshape(m, 12).copy()
    p += 4 + m * 48
    return sha, b, head, off, shells, p, len(b)


def verts(b, head, off, j):
    m = int(head[j, 0])
    return np.frombuffer(b, '<f4', m * 3, int(off[j])).reshape(m, 3)


def local(p, s):
    d = p - s[:3]
    a, c = s[6], s[7]
    return np.stack((abs(d[..., 0] * a + d[..., 2] * c), d[..., 1], abs(d[..., 0] * c - d[..., 2] * a)), -1)


def holds(p, s, margin=2.5, above=6.):
    l = local(p, s)
    return (l[..., 0] <= s[3] + margin) & (l[..., 2] <= s[5] + margin) & (l[..., 1] >= -s[4] - margin) & (l[..., 1] <= s[4] + above)


def main():
    root, packet, si = Path(sys.argv[1]), sys.argv[2], int(sys.argv[3])
    sha, b, head, off, shells, tail, size = decode(root / 'graphics/assets' / packet)
    print('packet', packet, sha, 'records', len(head), 'shells', len(shells))
    s = shells[si]
    print('shell', si, 'centre', s[:3].tolist(), 'extent', s[3:6].tolist(), 'axis', s[6:8].tolist(), 'rest', s[8:].tolist())
    # Neighbourhood: every record with its first vertex within 90 m of the shell centre.
    first = np.array([np.frombuffer(b, '<f4', 3, int(o)) for o in off]) if False else None
    cx, cz = s[0], s[2]
    near = []
    for j in range(len(head)):
        q = verts(b, head, off, j)
        if abs(q[0, 0] - cx) < 90 and abs(q[0, 2] - cz) < 90:
            near.append(j)
    near = np.array(near)
    print('records within 90 m', len(near), 'ordinal range', near.min(), near.max())
    det = head[near, 1].astype(int)
    mat = head[near, 2].astype(int)
    structural = ~np.isin(mat, list(NOT_STRUCT))
    # Plan::hit per record: all vertices held, top > bottom+1 (per triangle; quads split, same test is conservative per record)
    hit = np.zeros(len(near), bool)
    for t, j in enumerate(near):
        q = verts(b, head, off, j)
        tris = [q[[0, 1, 2]]] + ([q[[0, 2, 3]]] if len(q) == 4 else [])
        hit[t] = structural[t] and any(holds(x, s).all() and x[:, 1].max() > s[1] - s[4] + 1 for x in tris)
    hj = near[hit]
    print('Plan::hit records', len(hj), 'ordinal range', hj.min(), hj.max())
    runs = []
    a = hj[0]
    for x, y in zip(hj[:-1], hj[1:]):
        if y != x + 1:
            runs.append((a, x)); a = y
    runs.append((a, hj[-1]))
    print('hit runs', len(runs), 'largest', sorted(runs, key=lambda r: r[0] - r[1])[:8])
    # Contiguous record block containing the hit records: extend to include non-hit records interleaved
    lo, hi = hj.min(), hj.max()
    block = np.arange(lo, hi + 1)
    inblk = np.isin(near, block)
    print('records in [lo,hi]', hi - lo + 1, 'of which near', inblk.sum(), 'non-hit inside block', (inblk & ~hit).sum())
    # Report non-hit records inside block: are they inside the shell footprint?
    for t in np.where(inblk & ~hit)[0][:20]:
        q = verts(b, head, off, near[t])
        print('  in-block non-hit', near[t], 'd', det[t], 'k', mat[t], 'y', q[:, 1].min(), q[:, 1].max(), 'held', holds(q, s).tolist())
    # Records outside block that are hit? none by construction. Records outside block whose verts are inside the tight footprint
    np.savez_compressed(Path(sys.argv[5]) if len(sys.argv) > 5 and sys.argv[4] == '--dump' else Path('/dev/null'), near=near) if False else None


if __name__ == '__main__':
    main()
