"""Isolate exact spans from the authored meshes for Build 127 comparison only."""
from pathlib import Path
import struct
import numpy as np
from shapely.geometry import box
from mesh import Mesh
from comparator150 import DECK, ROWS, OUT

# The order is part of the camera contract. Never re-sort by generation order.
CASES = (
    '04-68f28cb79c', '04-f4601c8594', '04-869a11be48', '04-da1ec25294',
    '07-f4ea98cbe5', '06-ef1ae13ac9', '06-58c4bb7151', '07-2b6ab87060',
    '02-cec5ec348d', '04-2b398d574a', '04-15ad8e2d5a', '04-4668f0b9a1',
)


def export(samples):
    stage = Mesh(None)
    lines = ['机位,127样本,150地块,原地高度,平移X,平移Y,平移Z']
    for i, key in enumerate(CASES):
        data, g, ground = samples[key]
        z, names, _ = ROWS[i//4]
        x = (2264,2396,2530,2660)[i%4]
        a,b,c,d = g.bounds
        u,v = (c-a)*.5+4, (d-b)*.5+4
        stage.box(x,z,18.,2*u,2*v,DECK-18.,'98958e')
        shift = np.array((x-(a+c)/2,DECK-ground,z-(b+d)/2))
        offset = 0
        while offset<len(data):
            n, detail, k = struct.unpack_from('3B',data,offset)
            colour = data[offset+3:offset+6].hex()
            assert n in (3,4) and not 24<=k<=27, (key,offset,k)
            pts = np.frombuffer(data,'<f4',3*n,offset+6).reshape(-1,3)
            # Omit off-site ground ribbons on the isolated display plinth.
            # The full routes remain in the in-situ street views.
            on_base = (pts[:,0].min()>=a-4 and pts[:,0].max()<=c+4 and
                       pts[:,2].min()>=b-4 and pts[:,2].max()<=d+4)
            if on_base or pts[:,1].max()>ground+1.:
                stage.face(pts+shift, colour, k, 0)
            offset += 6+n*12
        assert offset == len(data) and offset>0, key
        lines.append(f'{i*4+1:02}–{i*4+4:02},{names[i%4]},{key},{ground:.3f},'+
                     ','.join(f'{s:.3f}' for s in shift))
    OUT.mkdir(exist_ok=True,parents=True)
    (OUT/'150.z').write_bytes(stage.packed())
    (OUT/'pairs.csv').write_text('\n'.join(lines)+'\n', encoding='utf-8-sig')
