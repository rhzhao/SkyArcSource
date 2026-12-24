"""Offline cross-district checks on the *packed* map, inventory and registered ground polygons."""
import ast
import csv
import hashlib
import json
import math
from collections import Counter
from pathlib import Path
from statistics import median
import struct
import zlib
import numpy as np
import shapely as sh
from shapely.geometry import shape, LineString

ROOT = Path(__file__).resolve().parents[3]
DATA = ROOT / 'reports/world150'
ASSETS = ROOT / 'graphics/assets/atlas150'


def packet(zone, stats):
    data = (ASSETS / f'{zone}.z').read_bytes()
    lights = (ASSETS / f'{zone}.lights').read_bytes()
    assert hashlib.sha256(data + lights).hexdigest() == stats['digest']
    assert len(lights) == 16 * stats['beacons']
    lit = np.frombuffer(lights, '<f4').reshape(-1, 4)
    assert np.isfinite(lit).all()
    buf = zlib.decompress(data)
    assert buf[:8] == b'KOVIK005'
    faces, verts, indices = struct.unpack_from('<III', buf, 8)
    assert (faces, verts, indices) == (stats['faces'], stats['vertices'], 3*stats['triangles'])
    start, seen = 20, 0
    materials = Counter()
    for _ in range(faces):
        n, lod, mat = buf[start:start+3]
        assert n in (3, 4) and lod <= 3
        start += 6 + 12*n + (12 if 24 <= mat <= 27 else 0)
        seen += n
        materials[mat] += 1
    assert seen == verts and (seen - faces * 2) * 3 == indices
    for key, width in [('proxies', 12), ('lamps', 4), ('trees', 9)]:
        count, = struct.unpack_from('<I', buf, start)
        start += 4
        assert stats.get(key, count) == count
        assert np.isfinite(np.frombuffer(buf, '<f4', width*count, start)).all()
        start += 4*width*count
    assert start == len(buf)
    return lit, sum(materials[k] for k in range(54,60))


def check():
    build = json.loads((DATA/'build.json').read_text())
    lots = json.loads((DATA/'lots.json').read_text())['features']
    with (DATA/'inventory.csv').open(encoding='utf-8-sig') as f:
        rows = list(csv.DictReader(f))
    assert [f['id'] for f in lots] == [r['id'] for r in rows]
    assert len(rows) == len({r['id'] for r in rows})
    polygons = [shape(f['geometry']) for f in lots]
    tree = sh.STRtree(polygons)
    report = dict(count=len(rows), types=len({r['family'] for r in rows}),
                  paths=Counter(r['source'] for r in rows), unpaired={},
                  bad_routes=[], overlaps=[], no_beacon=[], zones={})
    lights = {}
    for i, stats in build['zones'].items():
        z = i.zfill(2)
        lights[z], painted = packet(z, stats)
        subset = [r for r in rows if r['id'].startswith(z)]
        assert len(subset) == stats['buildings']
        ds = sorted((float(r['distance']), r['id'], r['nearest']) for r in subset if r['nearest'])
        report['zones'][z] = dict(window_material_54_59_faces=painted,
            closest_pair=ds[0] if ds else None,
            median_same_family_m=round(median(d for d, *_ in ds), 2) if ds else None,
            same_family_within_295=sum(d<295 for d,*_ in ds))
    # The threshold is world elevation, not building height. This is a
    # footprint proximity check, not an exact roof-vertex reconstruction.
    from register150 import mesh_for_test
    surface=mesh_for_test()
    report.update(elevated=0,two_point=0,two_point_over_25m=0)
    from scipy.spatial import cKDTree
    houses = [r for r in rows if r['street_group']]
    xy = np.array([(float(r['x']),float(r['z'])) for r in houses])
    neighbours = cKDTree(xy).query(xy,k=5)[1]
    report['old_town'] = dict(houses=len(houses), streets=len({r['street_group'] for r in houses}),
            close_duplicates=[r['id'] for r,ids in zip(houses,neighbours)
                              if any(houses[j]['family']==r['family'] for j in ids[1:])])
    groups=Counter(r['street_group'] for r in houses)
    report['old_town'].update(group_sizes=Counter(groups.values()),
        primary_family=sum(r['family'] in r['design_basis'].split(' · ')[-1] for r in houses),
        across_streets=sum(bool(r['other_streets']) for r in houses))
    assert len(houses)==1240 and min(groups.values())>=5 and max(groups.values())<=8
    long = []
    for i,(r,g) in enumerate(zip(rows,polygons)):
        uid = r['id']
        assert g.is_valid and g.area > .01
        for j in tree.query(g, predicate='intersects'):
            if j > i and (area:=g.intersection(polygons[j]).area) > .05:
                report['overlaps'].append([uid, rows[j]['id'], area])
        ground=surface.ground(float(r['x']),float(r['z']))
        if ground+float(r['height'] or 0)>=78:
            report['elevated']+=1
            if not any(g.distance(sh.Point(x,z)) <= 2 for x,_,z,_ in lights[uid[:2]]):
                report['no_beacon'].append(uid)
        route = [(p[0],p[-1]) for p in ast.literal_eval(r['route'])]
        if not route:
            report['unpaired'][uid] = r['use']
            continue
        assert math.dist(route[0], ast.literal_eval(r['door'])) < .02
        assert math.dist(route[-1], ast.literal_eval(r['curb'])) < .02
        path = LineString(route)
        assert abs(path.length-float(r['walk_m'])) < .02
        if len(route)==2:
            report['two_point']+=1
            if path.length>25:
                report['two_point_over_25m']+=1
        if path.length > 25:
            long.append(r)
        for j in tree.query(path, predicate='intersects'):
            if i != j and (length:=polygons[j].intersection(path).length) > .05:
                report['bad_routes'].append([uid, rows[j]['id'], round(length, 3)])
    report['walks_over_25m'] = len(long)
    with (DATA/'long-walks.csv').open('w', newline='', encoding='utf-8-sig') as f:
        w = csv.DictWriter(f, 'id use entry source walk_m route'.split(), extrasaction='ignore')
        w.writeheader()
        w.writerows(sorted(long, key=lambda r:-float(r['walk_m'])))
    (DATA/'checks.json').write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n')
    print(report['count'], report['paths'], 'overlaps',report['overlaps'], 'crossings', report['bad_routes'],
          'missing lights', report['no_beacon'])
    assert not report['old_town']['close_duplicates']
    assert not report['paths']['端点连线待校']
    assert not report['bad_routes'] and not report['overlaps'] and not report['no_beacon']
    assert not any(s['window_material_54_59_faces'] for s in report['zones'].values())


if __name__ == '__main__':
    check()
