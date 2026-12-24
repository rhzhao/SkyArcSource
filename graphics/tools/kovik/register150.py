"""City-wide parcel decisions and reproducible audit records for the merged map."""
from pathlib import Path
import csv
import hashlib
from zlib import crc32
from math import hypot, floor
from collections import defaultdict
import numpy as np

RADIUS = 295.0
STREETS = Path(__file__).parent / 'standard150/streets.npy'


def begin_sample(m):
    # Optional offline comparison, no extra vertices in an ordinary build.
    if hasattr(registry(m), 'samples'):
        m.sample_start = len(m.records)



def mesh_for_test():
    import revision148 as r
    from mesh import Mesh
    grade = np.fromfile(r.dest / 'grade.f32', '<f4').reshape(*r.h.shape, 2)
    np.copyto(r.h, grade[:, :, 0], where=np.isfinite(grade[:, :, 0]))
    r.stage[:] = grade[:, :, 1]
    return Mesh(r.a.height)


def center(g):
    p = g.centroid
    return round(p.x, 3), round(p.y, 3)


def index(x, z):
    return floor(x/RADIUS), floor(z/RADIUS)


class Registry:
    def __init__(self):
        self.rows, self.footprints, self.ids = [], [], set()
        self.cells = defaultdict(list)
        self.decisions = {}

    def near(self, x, z):
        i, j = index(x, z)
        for a in range(i-1, i+2):
            for b in range(j-1, j+2):
                for r in self.cells.get((a, b), ()):
                    d = hypot(x-r['x'], z-r['z'])
                    if d <= RADIUS:
                        yield r, d

    def write(self, path):
        by_type = defaultdict(list)
        for row in self.rows:
            by_type[row['family']].append(row)
        for row in self.rows:
            x, z = row['x'], row['z']
            peers = [(hypot(p['x']-x, p['z']-z), p['id']) for p in by_type[row['family']] if p is not row]
            d, key = min(peers) if peers else ('', '')
            row.update(nearest=key, distance=round(d, 2) if key else '')
            row['other_streets'] = ''
            if row['street_group']:
                peers = sorted((hypot(p['x']-x,p['z']-z),p['id'],p) for p in by_type[row['family']]
                               if p['street_group'] and p['street_group']!=row['street_group'])
                observations=[]
                for d,other,p in peers:
                    if d>=60:break
                    details=[f"{name}{row[k]}/{p[k]}" for k,name in
                             [('levels','楼层'),('bays','开间'),('use','用途')]
                             if row[k]!=p[k]]
                    details.append(f"檐顶高差{abs(row['height']-p['height']):.1f}米")
                    observations.append(f"{other} {d:.1f}米 " + '、'.join(details))
                row['other_streets']=' | '.join(observations)
        if self.rows:
            with path.open('w', newline='', encoding='utf-8-sig') as f:
                w = csv.DictWriter(f, self.rows[0].keys())
                w.writeheader()
                w.writerows(self.rows)


def registry(m):
    if not hasattr(m, 'catalogue'):
        m.catalogue = Registry()
    return m.catalogue


def choose(m, g, pool, *, exclude=(), preferred=()):
    """Penalty based on position, independent of the mesh author's detail RNG."""
    reg = registry(m)
    begin_sample(m)
    x, z = center(g)
    scores = defaultdict(float)
    nearby = []
    candidates = list(pool)
    for p, d in reg.near(x, z):
        if p['family'] in candidates:
            scores[p['family']] += 5*(1-d/RADIUS)**2
            nearby.append((d, p['id']))
    candidates = [k for k in candidates if k not in exclude] or candidates
    def cost(key):
        seed = crc32(f'{x}/{z}'.encode())
        # Streets with a common builder share a small repertoire, while the
        # historical proximity cost still discriminates within each repertoire.
        return scores[str(key)] - (11 if key in preferred else 0) + (crc32(f'{seed}:{key}'.encode()) % 1000)/1000
    chosen = min(candidates, key=cost)
    reg.decisions[x, z] = ' '.join(k for d, k in sorted(nearby))
    return chosen


def record(m, g, use, family, era, ref, levels, bays, materials, entry, roof,
           change='', exception='', *, door=None, curb=None, height=None, access=None, street_group="", design_basis=""):
    reg = registry(m)
    x, z = center(g)
    key = hashlib.blake2s(f'{x},{z},{use}'.encode(), digest_size=5).hexdigest()
    zone = getattr(m, 'component', 0)
    uid = f'{zone:02d}-{key}'
    if uid in reg.ids:
        raise ValueError(('duplicate registry ID', uid, x, z, use))
    reg.ids.add(uid)
    if uid in getattr(reg, 'samples', {}):
        reg.samples[uid] = (m.records[m.sample_start:], g, m.ground(x,z))
    if door is not None:
        door = tuple(round(float(a),4) for a in door)
    if curb is not None:
        curb = tuple(round(float(a),4) for a in curb)
    path = list(access) if access is not None else [door,curb] if door and curb else []
    path = tuple(tuple(round(float(t),4) for t in p) for p in path)
    length = sum(hypot(a[0]-b[0],a[-1]-b[-1]) for a,b in zip(path,path[1:]))
    row = dict(id=uid, x=x, z=z, use=use, family=str(family), era=era, ref=ref, levels=levels,
               bays=bays, materials=materials, entry=entry, roof=roof, change=change, exception=exception,
               door=door, curb=curb, height=height,
               route=path, walk_m=round(length,2) if path else '',
               source='折线实测' if access is not None else '端点连线待校' if path else '非通行或待校',
               neighbours=reg.decisions.pop((x,z),''), street_group=street_group, design_basis=design_basis)
    reg.cells[index(x, z)].append(row)
    reg.rows.append(row)
    reg.footprints.append(g)
    return uid
