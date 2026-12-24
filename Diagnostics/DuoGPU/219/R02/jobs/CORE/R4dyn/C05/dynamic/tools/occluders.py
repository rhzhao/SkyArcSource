"""C05 R4dyn · read-only: export real structural triangles near the three
K06-340 sites (old, move near, rebuild far) from all eight district packets
of the 221 source, in districts() order, for views.rs.
Usage: occluders.py <221 src root> <out.bin (new, inside this job tmp)> <k06.bin>
occluders: every structural record (K06-340 itself excluded) with any vertex
within 600 m (xz) of a site centre. k06: the 3245 K06-340 triangles."""
from pathlib import Path
import struct, sys, zlib, hashlib
LAYERS = [('atlas150', '01'), ('atlas150', '02'), ('atlas152', '03'), ('atlas152', '04'),
          ('atlas150', '05'), ('atlas152', '06'), ('atlas150', '07'), ('atlas154', '08')]
NOT_STRUCT = {24, 25, 26, 27, 28, 31, 46, 47, 51, 52}
FIRST, LAST = 465473, 467098
C = (1822.2971, -2633.6389)
SITES = [C, (C[0] + 60, C[1] + 25), (C[0] + 400, C[1] - 300)]
R2 = 600.0 ** 2
root, out, k06p = Path(sys.argv[1]) / 'graphics/assets', Path(sys.argv[2]), Path(sys.argv[3])
for p in (out, k06p):
    assert not p.exists(), p
occ, k06 = [], []
for li, (d, n) in enumerate(LAYERS):
    raw = (root / d / f'{n}.z').read_bytes()
    b = zlib.decompress(raw)
    cnt = struct.unpack_from('<I', b, 8)[0]
    p = 20
    for j in range(cnt):
        m, k = b[p], b[p + 2]
        q = struct.unpack_from(f'<{3 * m}f', b, p + 6)
        p += 6 + 12 * m + 12 * (24 <= k <= 27)
        if k in NOT_STRUCT:
            continue
        own = li == 5 and FIRST <= j <= LAST
        pts = [q[3 * i:3 * i + 3] for i in range(m)]
        tris = [(0, 1, 2)] + ([(0, 2, 3)] if m == 4 else [])
        if own:
            k06 += [pts[a] + pts[b_] + pts[c] for a, b_, c in tris]
            continue
        if any(min((x - s[0]) ** 2 + (z - s[1]) ** 2 for s in SITES) < R2 for x, _, z in pts):
            occ += [pts[a] + pts[b_] + pts[c] for a, b_, c in tris]
    print(f'layer {li} {d}/{n}.z sha256 {hashlib.sha256(raw).hexdigest()[:16]}')
assert len(k06) == 3245, len(k06)
for path, rows in ((out, occ), (k06p, k06)):
    data = struct.pack('<I', len(rows)) + b''.join(struct.pack('<9f', *r) for r in rows)
    with open(path, 'xb') as f:
        f.write(data)
    print(path.name, len(rows), 'tris sha256', hashlib.sha256(data).hexdigest())
