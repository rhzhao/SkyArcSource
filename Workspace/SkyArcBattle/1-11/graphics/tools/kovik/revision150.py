"""Offline authoring of the seven replacement districts. See README150.md."""
from pathlib import Path
import hashlib
import json
import os
import tempfile
import numpy as np
import shapely as sh
from collections import Counter
from register150 import Registry, mesh_for_test
import network150 as network
import revision148 as r

ROOT = r.ROOT
REPORT = ROOT / 'reports/world150'
ASSETS = ROOT / 'graphics/assets/atlas150'


def bind():
    import east150, landmarks150, landscape150, civic150
    r.road = r.prev.road = network.road
    r.eastside = east150.eastside
    r.golf, r.island = landscape150.golf, landscape150.island
    r.theatre, r.works = landmarks150.theatre, landmarks150.works
    def landings(m, houses, route):
        civic150.build(m, houses, route)
        network.roman(m, route, houses)
    r.oldtown = landings


def build(m, i):
    if i == 1:
        from port150 import harbour
        harbour(m)
        network.viaduct(m)
    elif i == 2:
        from industrial150 import industrial
        industrial(m, r)
    elif i == 3:
        from sports150 import sports
        sports(m, r)
    elif i == 4:
        from waterfront150 import lakeside
        lakeside(m, r)
    elif i == 5:
        from play150 import rides
        rides(m)
        network.arch(m)
    elif i == 6:
        from heritage150 import heritage
        heritage(m, r)
    elif i == 7:
        from landmarks150 import mall
        from south150 import south
        network.west(m)
        mall(m)
        south(m)
    network.finish(m)


def audit(reg):
    from shapely.geometry import mapping
    tree = sh.STRtree(reg.footprints)
    conflicts = []
    for i, g in enumerate(reg.footprints):
        assert g.area > .01 and g.is_valid, reg.rows[i]
        for j in tree.query(g, predicate='intersects'):
            if j <= i:
                continue
            a = g.intersection(reg.footprints[j]).area
            if a > .05:
                conflicts.append([reg.rows[i]['id'], reg.rows[j]['id'], round(a, 3)])
    features = [dict(type='Feature',id=row['id'],geometry=mapping(g),
                     properties={k:str(row[k]) for k in ('use','family','era','levels','height')})
                for g,row in zip(reg.footprints, reg.rows)]
    (REPORT/'lots.json').write_text(json.dumps(dict(type='FeatureCollection',features=features),
                                               ensure_ascii=False, separators=(',', ':')))
    reg.write(REPORT/'inventory.csv')
    return conflicts


def generate():
    REPORT.mkdir(exist_ok=True, parents=True)
    ASSETS.mkdir(exist_ok=True, parents=True)
    bind()
    from samples150 import CASES, export
    reg = Registry()
    reg.samples = dict.fromkeys(CASES)
    summary = {}
    # Nothing enters the shipping directory until the entire city is generated.
    with tempfile.TemporaryDirectory(dir=ASSETS.parent) as tmp:
        stage = Path(tmp)
        for i in range(1,8):
            m = mesh_for_test()
            m.catalogue = reg
            m.component = i
            start = len(reg.rows)
            print('Start', i, flush=True)
            build(m,i)
            lights = np.array(m.beacons, '<f4').reshape(-1,4)
            assert np.isfinite(lights).all()
            data = m.packed()
            (stage/f'{i:02}.z').write_bytes(data)
            (stage/f'{i:02}.lights').write_bytes(lights.tobytes())
            rows = reg.rows[start:]
            assert rows and m.faces and m.vertices
            summary[i] = dict(buildings=len(rows), families=len(set(t['family'] for t in rows)),
                              faces=m.faces, vertices=m.vertices, triangles=m.indices//3,
                              lamps=len(m.lamps), trees=len(m.trees), beacons=len(m.beacons),
                              digest=hashlib.sha256(data+lights.tobytes()).hexdigest())
            print(i, summary[i], flush=True)
            del m, data
        overlaps = audit(reg)
        export(reg.samples)
        (REPORT/'build.json').write_text(json.dumps(dict(zones=summary,overlaps=overlaps),
                                                    ensure_ascii=False,indent=2)+'\n')
        print('Overlaps > 0.05 m²:',len(overlaps),overlaps[:10])
        for f in sorted(stage.iterdir()):
            dest = ASSETS/f.name
            if not dest.exists() or dest.stat().st_blocks == 0 or dest.read_bytes()!=f.read_bytes():
                os.replace(f,dest)


if __name__ == '__main__':
    generate()
