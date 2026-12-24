"""C05 R4dyn · read-only: tree instances (all eight packets of dev221c) against
the frozen DYN-01..06 sight lines. A tree is a vertical cylinder at its root
(x, y, z) with height h and crown radius 1.45·r (kovik::tree). Checks each
view's centre sight line (eye -> target), with 1 m extra radius and height."""
import json, math, struct, sys, zlib
from pathlib import Path
LAYERS = [('atlas150', '01'), ('atlas150', '02'), ('atlas152', '03'), ('atlas152', '04'),
          ('atlas150', '05'), ('atlas152', '06'), ('atlas150', '07'), ('atlas154', '08')]
root = Path(sys.argv[1]) / 'graphics/assets'
views = json.load(open(sys.argv[2]))['views']
trees = []
for d, n in LAYERS:
    b = zlib.decompress((root / d / f'{n}.z').read_bytes())
    cnt = struct.unpack_from('<I', b, 8)[0]; p = 20
    for _ in range(cnt):
        m, k = b[p], b[p + 2]; p += 6 + 12 * m + 12 * (24 <= k <= 27)
    for w in (12, 4):
        c = struct.unpack_from('<I', b, p)[0]; p += 4 + 4 * w * c
    c = struct.unpack_from('<I', b, p)[0]
    trees += [struct.unpack_from('<9f', b, p + 4 + 36 * i) for i in range(c)]
print('trees', len(trees))
worst = 0
for v in views:
    e, t = v['eye'], v['target']
    near = []
    for tr in trees:
        x, y, z, h, r = tr[:5]
        # closest approach in xz of segment e->t to the trunk axis, and ray height there
        ax, az, bx, bz = e[0], e[2], t[0], t[2]
        dx, dz = bx - ax, bz - az
        u = max(0.0, min(1.0, ((x - ax) * dx + (z - az) * dz) / (dx * dx + dz * dz)))
        cx, cz = ax + u * dx, az + u * dz
        dist = math.hypot(x - cx, z - cz)
        ray_y = e[1] + u * (t[1] - e[1])
        if dist < 1.45 * r + 1.0 and ray_y < y + h + 1.0:
            near.append((round(dist, 2), round(ray_y - (y + h), 2)))
    worst = max(worst, len(near))
    print(v['id'], 'trees intersecting the centre sight line:', len(near), near[:3])
sys.exit(1 if worst else 0)
