"""Read-only geometry cross-check, run from the SkyArcEngine project root."""
import collections
import hashlib
from pathlib import Path
import struct

def asset(name):
    data = (Path("graphics/assets") / (name + ".mesh")).read_bytes()
    assert data[:8] == b"ARC09M01"
    offset = 12
    count = struct.unpack_from("<I", data, 8)[0]
    records = []
    verts = indices = 0
    for part in range(count):
        i, nv, ni = struct.unpack_from("<III", data, offset)
        assert i == part and ni % 3 == 0
        verts += nv
        indices += ni
        offset += 12
        points = memoryview(data)[offset:offset+nv*44]
        offset += nv*44
        faces = memoryview(data)[offset:offset+ni*4].cast("I")
        offset += ni*4
        if ni: assert max(faces) < nv
        records.append((points,faces))
    assert offset == len(data)
    gpu_bytes = 44 * verts + (2 if verts <= 65536 else 4) * indices
    print(f"{name} {hashlib.sha256(data).hexdigest()} vertices={verts} indices={indices} packed={gpu_bytes}")
    return records

def check_proxy(parts, arc49):
    groups = collections.Counter()
    low = [float("inf")] * 3
    high = [-float("inf")] * 3
    for details, (vs, indices) in parts:
        for off in range(0, len(indices), 3):
            i, j, k = indices[off:off+3]
            x, y, z, finish, part = struct.unpack_from("<fff24xff", vs, i*44)
            if details and part not in (9.,14.) and not (arc49 and part == 1.): continue
            if part == 15.: slot = 1 + (x > 0.)
            elif part in (0., 1., 2., 9., 14., 20.): slot = 0
            elif 3 <= part <= 8: slot = 8 + int(part) - 3
            else: continue
            p = [x,y,z]
            b,c = [struct.unpack_from("<fff",vs,n*44) for n in (j,k)]
            u = [b[i]-p[i] for i in range(3)]
            v = [c[i]-p[i] for i in range(3)]
            if sum((u[i]*v[i-2]-u[i-2]*v[i])**2 for i in range(3)) < 1e-14: continue
            groups[slot] += 1
            low = [min(low[i], p[i], b[i], c[i]) for i in range(3)]
            high = [max(high[i], p[i], b[i], c[i]) for i in range(3)]
    assert set(groups) == ({0,8,9,10,11,12,13} if arc49 else {0,1,2,8,9,10,11,12,13})
    print(f"Arc{49 if arc49 else '07'} proxy slots {sorted(groups.items())} bbox {low} to {high}")

for alt in (False, True):
    prefix = 'arc49' if alt else 'arc09'
    full = asset(prefix)
    mid = asset(prefix+'-lod1')
    proxy = asset(prefix+'-lod2')
    outfit = asset(('arc49-' if alt else '')+'outfit')
    deck = asset(('arc49-' if alt else '')+'cabin')
    assert all(len(m) >= 3 and len(m[2][1]) for m in [full, mid, proxy])
    assert len(deck) > 0
    parts = [(False,m) for m in proxy[:3]+mid[3:]]+[(True,m) for m in outfit]
    check_proxy(parts, alt)
print('PASS -- raw mesh headers, index ranges, rough memory size and proxy slot occupancy before shaders. Procedural Q4 and Arc07 non-proxy lights not included.')
