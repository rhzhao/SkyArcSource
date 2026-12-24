"""Run from the engine root after build.py. All distances are metres."""
from hashlib import sha256
import json
import struct
import zlib

import numpy as np
import shapely as sh
from terrain import BASE, G, OUT, P
from mesh import Mesh
from transport import frame, pt, rail, rail_rows, west_alignment, west_grade


class CheckMesh(Mesh):
    """Measure the actual placement calls used by the railway generator."""

    def __init__(self):
        heights = np.fromfile(BASE/'modern', '<f4').reshape(3073, 3073)
        patch = np.fromfile(OUT/'grade.f32', '<f4').reshape(322, 292, 2)[:, :, 0]
        np.copyto(heights[1190:1512, 1540:1832], patch, where=np.isfinite(patch))
        super().__init__(heights)
        self.piers, self.portals = [], []

    def cyl(self, x, z, y, r, *args, **kwargs):
        if r in (1., 1.32):
            self.piers.append(sh.Point(x, z))

    def box(self, x, z, y, w, d, h, *args, **kwargs):
        if d == 2.35 and h == 1.1:
            self.portals.append((x, z, y))


def verify():
    stats = json.loads((OUT/'manifest.json').read_text())
    for name, file in stats['files'].items():
        data = (OUT/name).read_bytes()
        assert len(data) == file['bytes'] and sha256(data).hexdigest() == file['sha256'], name
    city = zlib.decompress((OUT/'city.z').read_bytes())
    key, faces, nv, ni = struct.unpack_from('<8sIII', city)
    assert key == b'KOVIK005' and faces and (nv, ni) == (stats['vertices'], 3*stats['triangles'])

    blocks = {o['id']: G(o) for o in P['cbd']['blocks']}
    lots = {o['id']: o for o in P['lots']}
    assert set(blocks) == {*('N'+str(i) for i in range(1, 7)), 'S1', 'S2', 'S3', 'S4'}
    assert set(lots) == set(blocks)-{'S4'}
    assert G(P['cbd']['landmarkReserve']).equals(blocks['S4'])
    for key, lot in lots.items():
        tower, podium = G(lot['upper']), G(lot['podium'])
        assert blocks[key].buffer(.001).covers(podium) and podium.buffer(.001).covers(tower)
        assert 1/3 <= tower.area/podium.area <= .5
        if key.startswith('N'):
            assert 28 <= lot['storeys'] <= 32

    # Check footprints (before decorative cornices and roof overhangs).
    buildings = [G(o) for o in (P['ordinaryBuildings'] + P['hillside']['homes']
                                + P['industrialQuarter']['buildings'] + P['lots'])]
    tree = sh.STRtree(buildings)
    line = west_alignment()
    roads = [G(o).buffer([3.2, 5.4, 8.1][o['roadClass']]) for o in P['roads']
             if o['name'] != '西渡大桥'] + [line.buffer(9.35)]
    reserved = [blocks['S4'], G(P['railway']['reserve']), G(P['historic']['wall']['reserve']),
                G(P['lake']), G(P['river']), *(G(o) for o in P['parks'])]
    for zone in reserved + roads:
        assert not len(tree.query(zone, predicate='intersects')), zone.bounds
    ships = [G(o).distance(G(o['ship'])) for o in P['berths']]
    assert len(ships) == 3 and all(1 < d < 2 for d in ships)
    m = CheckMesh()
    crossing = frame(m, line, 6, west_grade(m, line))
    assert all(m.ground(r[1],r[2]) > 0 for r in [crossing[0],crossing[-1]])
    assert min(y-m.ground(x,z) for row in crossing for off in (-9.35,0,9.35)
               for x,y,z in [pt(row,off)]) > 0
    railway = P['railway']
    gradients = {}
    turnout = []
    for segment, limit in [('main', .04), ('passengerBranch', .027), ('southernExit', .027)]:
        rows = rail_rows(railway, segment)
        _, x, z, _, _, y = np.asarray(rows).T
        slope = max(abs(np.diff(y))/np.hypot(np.diff(x),np.diff(z)))
        assert slope <= limit+1e-5 and min(h-m.ground(a,b) for a,b,h in zip(x,z,y)) > 0
        gradients[segment] = round(float(slope*100), 2)
        i = 0 if segment == 'southernExit' else -1
        turnout.append([x[i], z[i], y[i]])
    assert np.max(np.ptp(turnout, axis=0)) < .01
    rail(m, P)
    supports = sh.MultiPoint(m.piers)
    assert supports.distance(G(P['river'])) > 7
    assert min(supports.distance(r) for r in roads) > 1.4
    clearance = min(y-m.ground(x,z)-.44 for x,z,y in m.portals)
    assert clearance > 5
    print(json.dumps(dict(footprints=len(buildings), conflicts=0, reserved_m2=round(blocks['S4'].area),
        berths_m=[round(s,2) for s in ships], bridge_m=round(line.length), portal_count=len(m.portals),
        pier_count=len(m.piers), portal_center_clearance_m=round(clearance,2),
        peak_grade_percent=gradients, files_verified=len(stats['files'])), indent=2))


if __name__ == '__main__':
    verify()
