"""C05 R3 · read-only offline site check for the K06-340 move/rebuild targets.

Usage: python3 -B sites.py <220 src root>
Decodes all eight district packets exactly in districts() order and, for each
candidate offset, counts what lies in the destination footprint (K06-340 box
+ 2.5 m, translated): structural faces (first vertex), shells within
r_a + r_b + 8 m (DYN rule), lamps, trees and district lights within 40 m.
Ground height and water are not available here: dyn219.rs checks them at
run time through sky_world::{ground, water} and refuses on failure.
"""
from pathlib import Path
import struct, sys, zlib, hashlib, math

LAYERS = [('atlas150', '01'), ('atlas150', '02'), ('atlas152', '03'), ('atlas152', '04'),
          ('atlas150', '05'), ('atlas152', '06'), ('atlas150', '07'), ('atlas154', '08')]
NOT_STRUCT = {24, 25, 26, 27, 28, 31, 46, 47, 51, 52}
LO = (1813.93, 20.67, -2637.82); HI = (1831.32, 42.63, -2628.77)
SHELL = (1822.2971, 30.118883, -2633.6389, 4.2493453, 7.8288827, 7.8186622)
M = 2.5
CANDS = {'move': [(60, 0, 25), (0, 0, 40), (-40, 0, 0), (40, 0, 0), (0, 0, -40), (60, 0, -25), (80, 0, 0)],
         'rebuild': [(400, 0, -300), (300, 0, 300), (-300, 0, 300), (-400, 0, -300), (500, 0, 0), (0, 0, 500), (0, 0, -500), (-500, 0, 0)]}


def decode(raw):
    b = zlib.decompress(raw)
    assert b[:8] == b'KOVIK005'
    n = struct.unpack_from('<I', b, 8)[0]
    p, firsts = 20, []
    for _ in range(n):
        m, k = b[p], b[p + 2]
        if k not in NOT_STRUCT:
            firsts.append(struct.unpack_from('<3f', b, p + 6))
        p += 6 + 12 * m + 12 * (24 <= k <= 27)
    def slab(p, w):
        c = struct.unpack_from('<I', b, p)[0]
        return [struct.unpack_from(f'<{w}f', b, p + 4 + 4 * w * i) for i in range(c)], p + 4 + 4 * w * c
    shells, p = slab(p, 12)
    lamps, p = slab(p, 4)
    trees, p = slab(p, 9)
    assert p == len(b), (p, len(b))
    return firsts, shells, lamps, trees


def main():
    root = Path(sys.argv[1]) / 'graphics/assets'
    world = {'firsts': [], 'shells': [], 'lamps': [], 'trees': [], 'lights': []}
    for i, (d, n) in enumerate(LAYERS):
        raw = (root / d / f'{n}.z').read_bytes()
        f, s, l, t = decode(raw)
        lights = (root / d / f'{n}.lights').read_bytes()
        L = [struct.unpack_from('<4f', lights, 16 * j) for j in range(len(lights) // 16)]
        print(f'layer {i} {d}/{n}.z sha256 {hashlib.sha256(raw).hexdigest()[:16]} struct {len(f)} shells {len(s)} lamps {len(l)} trees {len(t)} lights {len(L)}')
        for key, v in (('firsts', f), ('shells', [(i, j, x) for j, x in enumerate(s)]), ('lamps', l), ('trees', t), ('lights', L)):
            world[key] += v
    r0 = math.hypot(SHELL[3], SHELL[5])
    for kind, cands in CANDS.items():
        for off in cands:
            lo = [LO[a] + off[a] - M for a in range(3)]
            hi = [HI[a] + off[a] + M for a in range(3)]
            c = (SHELL[0] + off[0], SHELL[2] + off[2])
            faces = sum(1 for q in world['firsts'] if lo[0] <= q[0] <= hi[0] and lo[2] <= q[2] <= hi[2])
            shells = [(i, j) for i, j, s in world['shells'] if not (i == 5 and j == 340)
                      and math.hypot(s[0] - c[0], s[2] - c[1]) < r0 + math.hypot(s[3], s[5]) + 8]
            near = lambda pts: sum(1 for q in pts if math.hypot(q[0] - c[0], q[2] - c[1]) < 40)
            print(f'{kind} {off}: faces {faces} shells {len(shells)} lamps {near(world["lamps"])} trees {near(world["trees"])} lights {near(world["lights"])}')
    c = (SHELL[0], SHELL[2])
    own = sum(1 for q in world['firsts'] if LO[0] - M <= q[0] <= HI[0] + M and LO[2] - M <= q[2] <= HI[2] + M)
    print(f'origin: struct first-vertex faces in K06 box (all packets) {own}')


if __name__ == '__main__':
    main()
