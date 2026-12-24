"""Building registry for the battle sandbox (Dev 237). Needs numpy only.

    python3 graphics/tools/kovik/registry237.py [SOURCE_ROOT]

Joins the 150 inventory with the 152 registers of the rebuilt districts 03, 04 and
06, then measures every surviving building in the district packs which the game
loads (see world/kovik.rs::districts). Writes crates/sky-world/src/battle/registry/:

  registry.csv  one row per identity ever issued. Row order is the ID and append-only.
                height is the main mass (95th percentile of its roof), roofs.bin has the spires.
  roofs.bin     u16 centimetres above base per grid cell, 0 = open air.
  owners.bin    which face, reflection box, lamp and beacon of a pack belongs to
                which ID, for demolition. Read by world/kovik.rs::battle_districts.
"""
import csv
import json
import struct
import sys
import zlib
from math import cos, sin, tau
from pathlib import Path
import numpy as np

HERE = Path(__file__).resolve().parents[3]
ROOT = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE
OUT = HERE/'crates/sky-world/src/battle/registry'
CELL = 1.5      # target roof cell, metres
REACH = 1.2     # eaves, balconies and canopies outside the registered footprint
SPAN = 2.5      # no corner may lie further out, or it is a street, ramp or podium slab
ANNEX = 6.     # outlying parts recognised by their place in the drawing order
WIDE = {'04-4e9f57efc4': 6.5}   # gallery roofs oversail their registered plinth
PACKS = [('01', 'atlas150'), ('02', 'atlas150'), ('03', 'atlas152'), ('04', 'atlas152'),
         ('05', 'atlas150'), ('06', 'atlas152'), ('07', 'atlas150'), ('08', 'atlas154')]
REBUILT = ('03', '04', '06')


def find(rel):
    for root in (HERE, ROOT):
        if (root/rel).exists():
            return root/rel
    raise FileNotFoundError(rel)


def table(rel):
    with open(find(rel), encoding='utf-8-sig', newline='') as f:
        return {r['id']: r for r in csv.DictReader(f)}


# ---- footprints -----------------------------------------------------------

def centroid(q):
    a, b = q, np.roll(q, -1, 0)
    o = q[0]        # local origin, the plan coordinates are thousands of metres
    a, b = a-o, b-o
    w = a[:, 0]*b[:, 1] - b[:, 0]*a[:, 1]
    return o+((a+b)*w[:, None]).sum(0)/(3*w.sum())


def gallery():
    # revision152.exhibition: two shells (s=.9) and the linking lobby.
    c, s = cos(-.38), sin(-.38)

    def at(u, v):
        return 2610+c*u-s*v, -2500+c*v+s*u
    rings = []
    for offset, a, b in [(-32, 57, 32), (58, 32, 25)]:
        ring = []
        for t in np.arange(64)*tau/64:
            u, v = .9*cos(t), .9*sin(t)
            ring.append(at(offset+a*(u+.13*v*v), b*(v*(1-.24*u)+.17*u*u)))
        rings.append(np.array(ring))
    rings.append(np.array([at(*p) for p in [(10, -16), (36, -16), (36, 16), (10, 16)]]))
    return rings


def footprints(live, lots):
    out = {}
    for key, row in live.items():
        here = np.array([float(row['x']), float(row['z'])])
        if key in lots:
            rings = [lots[key]]
        elif key == '03-7e1fdae240':    # stadium, moved without rotation in 152
            q = lots['03-4f598c5220']
            rings = [q+(here-centroid(q))]
        elif key == '06-205127dfdb':    # watchtower on the old gate site
            rings = [np.array([here+7.6*np.array([cos(tau*i/12), sin(tau*i/12)]) for i in range(12)])]
        elif key == '04-4e9f57efc4':
            rings = gallery()
        else:
            raise ValueError(('no footprint', key))
        if len(rings) == 1:
            assert np.hypot(*(centroid(rings[0])-here)) < .01, (key, centroid(rings[0]), here)
        out[key] = rings
    return out


def signed(rings, p):
    """Distance to the outline of a union of rings, negative inside."""
    best = np.full(len(p), np.inf)
    for q in rings:
        dist = np.full(len(p), np.inf)
        inside = np.zeros(len(p), bool)
        for s, e in zip(q, np.roll(q, -1, 0)):
            v = e-s
            if v[0]*v[0]+v[1]*v[1] < 1e-9:
                continue
            w = p-s
            t = np.clip((w[:, 0]*v[0]+w[:, 1]*v[1])/(v[0]*v[0]+v[1]*v[1]), 0, 1)
            dist = np.minimum(dist, np.hypot(w[:, 0]-t*v[0], w[:, 1]-t*v[1]))
            if v[1]:
                level = (s[1] > p[:, 1]) != (e[1] > p[:, 1])
                inside ^= level & (p[:, 0] < s[0]+(p[:, 1]-s[1])*v[0]/v[1])
        best = np.minimum(best, np.where(inside, -dist, dist))
    return best


def oriented(rings):
    """Minimum-area rectangle: centre, half extents, axis of local X."""
    p = np.vstack(rings)
    best = None
    for q in rings:
        for d in np.roll(q, -1, 0)-q:
            n = np.hypot(*d)
            if n < .05:
                continue
            x = d/n
            uv = p@np.array([[x[0], -x[1]], [x[1], x[0]]])
            lo, hi = uv.min(0), uv.max(0)
            area = (hi-lo).prod()
            if best is None or area < best[0]-1e-6:
                m = (lo+hi)/2
                best = area, np.array([x[0]*m[0]-x[1]*m[1], x[1]*m[0]+x[0]*m[1]]), (hi-lo)/2, x
    return best[1:]


# ---- shipped geometry -----------------------------------------------------

class Pack:
    def __init__(self, name, folder):
        data = zlib.decompress(find(f'graphics/assets/{folder}/{name}.z').read_bytes())
        assert data[:8] == b'KOVIK005'
        faces, = struct.unpack_from('<I', data, 8)
        start = np.empty(faces, np.int64)
        o = 20
        for i in range(faces):
            start[i] = o
            o += 6+12*data[o]+(12 if 24 <= data[o+2] <= 27 else 0)
        raw = np.frombuffer(data, 'u1')
        self.n, self.mat = raw[start], raw[start+2]
        self.p = np.empty((faces, 4, 3), np.float32)
        for n in (3, 4):
            k = np.flatnonzero(self.n == n)
            q = raw[(start[k]+6)[:, None]+np.arange(12*n)].copy().view('<f4').reshape(-1, n, 3)
            self.p[k, :n] = q
            if n == 3:
                self.p[k, 3] = q[:, 2]

        def slab(width):
            nonlocal o
            n, = struct.unpack_from('<I', data, o)
            a = np.frombuffer(data, '<f4', n*width, o+4).reshape(n, width)
            o += 4+4*n*width
            return a
        self.shells, self.lamps, self.trees = slab(12), slab(4), slab(9)
        assert o == len(data)
        lights = find(f'graphics/assets/{folder}/{name}.lights').read_bytes()
        self.lights = np.frombuffer(lights, '<f4').reshape(-1, 4)


GRADE = np.fromfile(find('graphics/assets/atlas148/grade.f32'), '<f4').reshape(322, 292, 2)[:, :, 0].copy()
for j, i in zip(*np.nonzero(~np.isfinite(GRADE[1:-1, 1:-1]))):
    # One post inside the old town is left to the wider survey. Its ring is flat.
    ring = np.delete(GRADE[j:j+3, i:i+3].ravel(), 4)
    if np.isfinite(ring).all() and np.ptp(ring) < .2:
        GRADE[j+1, i+1] = ring.mean()


def terrain(p):
    # Same triangle split as sky_world::kovik::stage. NaN where the wider survey wins.
    s, t = (p[:, 0]-64)/16, (p[:, 1]+5536)/16
    i, j = np.floor(s).astype(int), np.floor(t).astype(int)
    u, v = s-i, t-j
    ok = (i >= 0) & (j >= 0) & (i < 291) & (j < 321)
    i, j = np.where(ok, i, 0), np.where(ok, j, 0)
    a, b, c, d = GRADE[j, i], GRADE[j, i+1], GRADE[j+1, i], GRADE[j+1, i+1]
    y = np.where(u+v <= 1, a*(1-u-v)+b*u+c*v, d*(u+v-1)+b*(1-v)+c*(1-u))
    return np.where(ok, y, np.nan)


def neighbours(tag):
    # Closest tagged face before and after each face, in drawing order.
    n = np.arange(len(tag))
    before = tag[np.maximum.accumulate(np.where(tag > 0, n, 0))]
    after = tag[np.minimum.accumulate(np.where(tag > 0, n, len(tag)-1)[::-1])[::-1]]
    return before, after


def owners(pack, ids, shapes, reaches):
    """ID per face. Walls on a shared party line follow the author's drawing order."""
    total = pack.p.sum(1, dtype=np.float64)
    total[pack.n == 3] -= pack.p[pack.n == 3, 3]
    mid = (total/pack.n[:, None])[:, [0, 2]]
    top = pack.p[:, :, 1].max(1)
    ground = terrain(mid)
    order = np.argsort(mid[:, 0], kind='stable')
    xs = mid[order, 0]
    near, beyond = np.full(len(mid), np.inf), np.full(len(mid), np.inf)
    first, second = np.zeros(len(mid), np.int64), np.zeros(len(mid), np.int64)
    ribbon = (pack.mat >= 24) & (pack.mat <= 27)    # road paint
    for i, rings, extra in zip(ids, shapes, reaches):
        q = np.vstack(rings)
        lo, hi = q.min(0)-REACH-extra, q.max(0)+REACH+extra
        k = order[np.searchsorted(xs, lo[0]):np.searchsorted(xs, hi[0], 'right')]
        k = k[(mid[k, 1] >= lo[1]) & (mid[k, 1] <= hi[1]) & ~ribbon[k]]
        d = signed(rings, mid[k])
        ok = (d <= .05) | ((d <= REACH+extra) & ~(top[k] < ground[k]+.45))
        k, d = k[ok], np.maximum(d[ok], -.3)
        corner = signed(rings, pack.p[k][:, :, [0, 2]].reshape(-1, 2).astype(np.float64)).reshape(-1, 4)
        ok = corner.max(1) <= SPAN+extra
        k, d = k[ok], d[ok]
        win = d < near[k]
        a = k[win]
        beyond[a], second[a] = near[a], first[a]
        near[a], first[a] = d[win], i
        k, d = k[~win], d[~win]
        lose = d < beyond[k]
        beyond[k[lose]], second[k[lose]] = d[lose], i
    own = first.copy()
    contested = np.flatnonzero(second > 0)
    vague = contested[beyond[contested]-near[contested] < .3]
    sure = first.copy()
    sure[contested] = 0
    before, after = neighbours(sure)
    for neighbour in (after, before):     # the preceding face has the last word
        for choice in (first, second):
            k = vague[neighbour[vague] == choice[vague]]
            own[k] = choice[k]
    # A cornice over the neighbour's roof, drawn amid its own building.
    k = contested[(before[contested] == second[contested]) & (after[contested] == second[contested])]
    own[k] = second[k]
    # Balconies, awnings and masts further out, drawn between faces of one building.
    before, after = neighbours(own)
    loose = np.flatnonzero((own == 0) & (before == after) & (before > 0) & ~ribbon & ~(top < ground+.45))
    loose = loose[np.argsort(before[loose], kind='stable')]
    for i, rings in zip(ids, shapes):
        k = loose[np.searchsorted(before[loose], i):np.searchsorted(before[loose], i, 'right')]
        if len(k):
            corner = signed(rings, pack.p[k][:, :, [0, 2]].reshape(-1, 2).astype(np.float64)).reshape(-1, 4)
            own[k[corner.max(1) <= ANNEX]] = i
    return own, len(vague)


def box_owners(shells, ids, shapes):
    """Reflection boxes bound L-shapes and courts, so their centre may lie in the open.
    The building which fills most of a box owns it."""
    tag, best = np.zeros(len(shells), '<u4'), np.full(len(shells), .3)
    u, v = (a.ravel() for a in np.meshgrid(np.linspace(-.95, .95, 9), np.linspace(-.95, .95, 9)))
    s = shells.astype(np.float64)
    u, v = u*s[:, 3:4], v*s[:, 5:6]
    p = np.stack([s[:, :1]+s[:, 6:7]*u-s[:, 7:8]*v, s[:, 2:3]+s[:, 7:8]*u+s[:, 6:7]*v], -1)
    for i, rings in zip(ids, shapes):
        q = np.vstack(rings)
        k = np.flatnonzero((p.max(1) > q.min(0)).all(1) & (p.min(1) < q.max(0)).all(1))
        if len(k):
            share = (signed(rings, p[k].reshape(-1, 2)).reshape(len(k), -1) < 0).mean(1)
            win = share > best[k]
            tag[k[win]], best[k[win]] = i, share[win]
    return tag


# ---- roofs ----------------------------------------------------------------

def roof(tris, center, axis, base):
    """Highest geometry per cell, in a grid along the building's own axes."""
    q = tris[:, :, [0, 2]]-center
    u = q[..., 0]*axis[0]+q[..., 1]*axis[1]
    v = -q[..., 0]*axis[1]+q[..., 1]*axis[0]
    p = np.stack([u, v, tris[:, :, 1]-base], -1)
    half = np.array([np.abs(u).max(), np.abs(v).max()])+.01
    n = np.maximum(1, np.ceil(2*half/CELL).astype(int))
    grid = np.zeros(n[::-1])
    size = np.max([np.hypot(*(p[:, a, :2]-p[:, b, :2]).T) for a, b in ((0, 1), (1, 2), (2, 0))], 0)
    steps = np.maximum(1, np.ceil(size/(.4*CELL)).astype(int))
    for m in np.unique(steps):
        a, b = np.meshgrid(np.arange(m+1), np.arange(m+1))
        a, b = a[a+b <= m]/m, b[a+b <= m]/m
        w = np.stack([1-a-b, a, b], 1)
        t = p[steps == m]
        for part in np.array_split(t, max(1, len(t)*len(w)//2_000_000)):
            s = np.einsum('kc,tcd->tkd', w, part).reshape(-1, 3)
            i = np.clip(((s[:, 0]+half[0])/(2*half[0])*n[0]).astype(int), 0, n[0]-1)
            j = np.clip(((s[:, 1]+half[1])/(2*half[1])*n[1]).astype(int), 0, n[1]-1)
            np.maximum.at(grid, (j, i), s[:, 2])
    grid[grid < .5] = 0      # thresholds, kerbs and paving are not a building
    return half, grid


def material(row):
    """0 concrete and render, 1 brick, 2 stone, 3 timber, 4 steel and sheet, 5 curtain glass."""
    s = row['materials'].lower()

    def has(*words):
        return any(w in s for w in words)
    if s.startswith('墙') and '玻璃(' in s:
        return 5
    if has('brick', '砖'):
        return 1
    if has('木架', 'timber', 'board', 'log', '木屋', '木板') or '木屋' in row['use']:
        return 3
    if has('stone', 'granite', 'marble', '石', '岩'):
        return 2
    if has('steel', '钢', '铝', '金属', 'corrugated') and 'glass32' not in s:
        return 4
    return 0


def measure():
    old = table('reports/world150/inventory.csv')
    assert len(old) == 1571
    new = {}
    for d in REBUILT:
        new.update(table(f'reports/world152/{d}.csv'))
    live = {k: r for k, r in old.items() if k[:2] not in REBUILT}
    live.update(new)
    keys = list(old)+sorted(set(new)-set(old))
    ids = {k: i+1 for i, k in enumerate(keys)}
    lots = {f['id']: np.array(f['geometry']['coordinates'][0][:-1])
            for f in json.loads(find('reports/world150/lots.json').read_text())['features']}
    assert lots.keys() == old.keys()
    shapes = footprints(live, lots)
    out, cells, blob = {}, [], bytearray(b'OWNER237')
    offset = 0
    for name, folder in PACKS:
        pack = Pack(name, folder)
        here = [k for k in live if k[:2] == name]
        own, vague = owners(pack, [ids[k] for k in here], [shapes[k] for k in here],
                            [WIDE.get(k, 0) for k in here])
        order = np.argsort(own, kind='stable')
        ranked = own[order]
        for key in here:
            k = order[np.searchsorted(ranked, ids[key]):np.searchsorted(ranked, ids[key]+1)]
            assert len(k), ('nothing drawn on', key)
            quad = k[pack.n[k] == 4]
            tris = np.concatenate([pack.p[k][:, :3], pack.p[quad][:, [0, 2, 3]]]).astype(np.float64)
            center, half, axis = oriented(shapes[key])
            ground = terrain(np.vstack(shapes[key]+[center[None]]))
            base = float(ground.min())
            reach, grid = roof(tris, center, axis, base)
            cells.append(np.round(grid*100).astype('<u2').ravel())
            out[key] = dict(center=center, half=half, axis=axis, base=base, top=float(grid.max()),
                            foot=float(tris[:, :, 1].min()), slope=float(ground.max()-base), body=float(np.percentile(grid[grid > 0], 95)),
                            reach=reach, grid=grid, offset=offset, faces=k, row=live[key])
            offset += grid.size
        # Runs of (count, id), then one id for each reflection box, lamp and beacon.
        change = np.flatnonzero(np.r_[True, own[1:] != own[:-1]])
        runs = np.c_[np.diff(np.r_[change, len(own)]), own[change]].astype('<u4')
        blob += struct.pack('<5I', len(own), len(runs), len(pack.shells), len(pack.lamps), len(pack.lights))
        blob += runs.tobytes()
        tagged = []
        tag = box_owners(pack.shells, [ids[k] for k in here], [shapes[k] for k in here])
        blob += tag.tobytes()
        tagged.append(f'{(tag > 0).sum()}/{len(tag)}')
        for points in (pack.lamps, pack.lights):
            tag, best = np.zeros(len(points), '<u4'), np.full(len(points), .3)
            for key in here:
                d = signed(shapes[key], points[:, [0, 2]].astype(np.float64))
                tag[d < best] = ids[key]
                best = np.minimum(best, d)
            blob += tag.tobytes()
            tagged.append(f'{(tag > 0).sum()}/{len(tag)}')
        print(name, len(here), 'buildings,', (own > 0).sum(), 'of', len(own), 'faces,', vague,
              'party-wall faces,', len(runs), 'runs, boxes/lamps/beacons', *tagged, flush=True)
    return old, live, keys, ids, shapes, out, cells, blob


def main():
    old, live, keys, ids, shapes, out, cells, blob = measure()
    OUT.mkdir(parents=True, exist_ok=True)
    head = 'id key state district material x base z hx height hz ax az reach_x reach_z nx nz offset use'
    with open(OUT/'registry.csv', 'w', newline='', encoding='utf-8') as f:
        w = csv.writer(f, lineterminator='\n')
        w.writerow(head.split())
        for key in keys:
            row = live.get(key) or old[key]
            use = row['use'].replace(',', '，').replace('"', '').replace('\n', ' ')
            if key not in live:
                w.writerow([ids[key], key, 'retired', int(key[:2])]+['']*14+[use])
                continue
            b = out[key]
            nums = [b['center'][0], b['base'], b['center'][1], b['half'][0], b['body'], b['half'][1]]
            nz, nx = b['grid'].shape
            w.writerow([ids[key], key, 'live' if key in old else 'added', int(key[:2]), material(row),
                        *[f'{t:.3f}' for t in nums], *[f'{t:.7f}' for t in b['axis']],
                        *[f'{t:.3f}' for t in b['reach']], nx, nz, b['offset'], use])
    (OUT/'roofs.bin').write_bytes(np.concatenate(cells).tobytes())
    (OUT/'owners.bin').write_bytes(zlib.compress(bytes(blob), 9))


if __name__ == '__main__':
    main()
