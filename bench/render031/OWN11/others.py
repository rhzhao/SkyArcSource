"""OWN11 · read only. Every other embedded city source near a box: district packets
01-08, the fused region and its metadata. Reports geometry and metadata that a
source-object edit would leave in place, so nothing is attributed by proximity."""
from pathlib import Path
import sys, struct, zlib, collections
import numpy as np
sys.path.insert(0, str(Path(__file__).parent))
from survey import decode, verts, NOT_STRUCT
root = Path(sys.argv[1]); A = root/'graphics/assets'
lo = np.array([1813.93-10, 0, -2637.83-10]); hi = np.array([1831.32+10, 1e9, -2628.82+10])
skip = ('atlas152/06.z', 465473, 467098)
def inbox(q): return ((q[:, [0, 2]] >= lo[[0, 2]]) & (q[:, [0, 2]] <= hi[[0, 2]])).all(1)
c = np.array([1822.2971, -2633.6389])
for pk in ['atlas150/01.z','atlas150/02.z','atlas152/03.z','atlas152/04.z','atlas150/05.z','atlas152/06.z','atlas150/07.z','atlas154/08.z']:
    sha, b, head, off, shells, tail, size = decode(A/pk)
    hits = collections.Counter(); ex = []
    for j in range(len(head)):
        if pk == skip[0] and skip[1] <= j <= skip[2]: continue
        q = verts(b, head, off, j)
        if inbox(q).any():
            st = int(head[j, 2]) not in NOT_STRUCT
            hits[(int(head[j,1]), int(head[j,2]), st)] += 1
            if st and len(ex) < 6: ex.append((j, q[:,1].min().round(2), q[:,1].max().round(2), q.mean(0).round(1).tolist()))
    p = tail
    def slab(p, n):
        m = struct.unpack_from('<I', b, p)[0]; return np.frombuffer(b, '<f4', m*n, p+4).reshape(m, n), p+4+m*n*4
    lamps, p = slab(p, 4); trees, p = slab(p, 9); assert p == size
    lights = np.fromfile(A/pk.replace('.z', '.lights'), '<f4').reshape(-1, 4)
    near = lambda a: int((np.hypot(a[:,0]-c[0], a[:,2]-c[1]) < 40).sum()) if len(a) else 0
    print(pk, sha[:16], 'records near box', sum(hits.values()), dict(hits), 'struct examples', ex, '| shells<40m', near(shells), 'lamps', near(lamps), 'trees', near(trees), 'beacons', near(lights))
b = zlib.decompress((A/'atlas152/fused.z').read_bytes())
def slab(p, n, d='<f4'):
    m = struct.unpack_from('<I', b, p)[0]; return np.frombuffer(b, d, m*n, p+4).reshape(m, n), p+4+m*n*4
v, p = slab(0, 11); i, p = slab(p, 1, '<u4'); s, p = slab(p, 12); sc, p = slab(p, 12); la, p = slab(p, 4); tr, p = slab(p, 11); li, p = slab(p, 4)
assert p == len(b)
ix = i.reshape(-1, 3); vin = inbox(v[:, :3]); t = np.nonzero(vin[ix].any(1))[0]
print('fused tris with a vertex near box', len(t), 'parts', collections.Counter(np.round(v[ix[t,0],10],2).tolist()).most_common(8))
near = lambda a: int((np.hypot(a[:,0]-c[0], a[:,2]-c[1]) < 40).sum())
print('fused shells<40m', near(s), 'screens', near(sc), 'lamps', near(la), 'trees', near(tr), 'beacons', near(li))
