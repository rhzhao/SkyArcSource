"""C05 · read-only same-source building fixture from the frozen 218 source.

Usage: python3 -B fixture.py <src218 root> <out.bin>

Decodes graphics/assets/atlas152/06.z (KOVIK005) exactly as OWN11/survey.py
does, takes the OWN11-proven instance K06-340 (records 465473..=467098) plus
NEIGH records on each side in original packet order, and writes a flat
triangle stream. Ownership comes only from the OWN11 proof: K06-340 = owner 1,
every other record = owner 0 (not editable). Refuses when the record bytes
(FNV-1a 64), triangle count or detail-0 count drift from the OWN11 constants,
when out exists, or when out lies outside this job directory.

Record (little endian, 64 B): 9 f32 position, 4 u32 paint bits
(r, g, b as kovik squares the byte colour, then f32(material)), u32 owner,
u8 detail, u8 material, u16 0, u32 packet record ordinal.
"""
from pathlib import Path
import hashlib, struct, sys, zlib

HERE = Path(__file__).resolve().parent
PACKET = 'graphics/assets/atlas152/06.z'
FIRST, LAST = 465_473, 467_098
RECORD_FNV, TRIANGLES, DETAIL0 = 0x1229_0B54_AC5E_E058, 3245, 843
NEIGH = 600
MAGIC = b'C05FIX01'
FNV0, FNVP, M64 = 0xCBF29CE484222325, 0x100000001B3, (1 << 64) - 1


def fnv(data, h=FNV0):
    for x in data:
        h = ((h ^ x) * FNVP) & M64
    return h


def f32bits(x):
    return struct.unpack('<I', struct.pack('<f', x))[0]


def decode(raw):
    b = zlib.decompress(raw)
    magic, n, nv, ni = struct.unpack_from('<8s3I', b)
    if magic != b'KOVIK005':
        raise SystemExit(f'packet magic {magic!r}; refusing')
    p, recs = 20, []
    for _ in range(n):
        m, d, k = b[p], b[p + 1], b[p + 2]
        recs.append((p, m, d, k, b[p + 3:p + 6]))
        p += 6 + 12 * m + 12 * (24 <= k <= 27)
    return b, recs


def main():
    root, out = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
    if HERE not in out.parents:
        raise SystemExit(f'{out} is outside {HERE}; refusing')
    if out.exists():
        raise SystemExit(f'{out} exists; refusing')
    raw = (root / PACKET).read_bytes()
    sha = hashlib.sha256(raw).hexdigest()
    b, recs = decode(raw)
    h, tris, d0 = FNV0, 0, 0
    rows = []
    lo, hi = max(0, FIRST - NEIGH), min(len(recs) - 1, LAST + NEIGH)
    for j in range(lo, hi + 1):
        p, m, d, k, rgb = recs[j]
        ribbon = 24 <= k <= 27
        owner = 1 if FIRST <= j <= LAST else 0
        if owner:
            h = fnv(b[p:p + 6 + 12 * m + 12 * ribbon], h)
        q = [struct.unpack_from('<3f', b, p + 6 + 12 * i) for i in range(m)]
        if ribbon:
            # Ribbon paint is derived per vertex; keep the record-level
            # material only. Surface identity still differs per material.
            paint = [0, 0, 0, f32bits(float(k))]
        else:
            c = [(x / 255.0) ** 2 for x in rgb]
            paint = [f32bits(c[0]), f32bits(c[1]), f32bits(c[2]), f32bits(float(k))]
        for t in [(0, 1, 2)] + ([(0, 2, 3)] if m == 4 else []):
            pos = [x for i in t for x in q[i]]
            rows.append(struct.pack('<9f4IIBBHI', *pos, *paint, owner, d, k, 0, j))
            if owner:
                tris += 1
                d0 += d == 0
    if (h, tris, d0) != (RECORD_FNV, TRIANGLES, DETAIL0):
        raise SystemExit(f'K06-340 drifted: fnv {h:016x} triangles {tris} detail0 {d0}; refusing')
    body = MAGIC + struct.pack('<I', len(rows)) + b''.join(rows)
    with open(out, 'xb') as f:
        f.write(body)
    print(f'packet {PACKET} sha256 {sha}')
    print(f'records {lo}..={hi} triangles {len(rows)} owner1 {tris} detail0 {d0} fnv {h:016x}')
    print(f'fixture {out.name} sha256 {hashlib.sha256(body).hexdigest()}')


if __name__ == '__main__':
    main()
