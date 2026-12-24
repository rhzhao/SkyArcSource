"""OWN11 · read only. Probe the ordinal block around a shell's hit records:
neighbouring records, spatial separation, shared vertices and metadata."""
from pathlib import Path
import sys, struct, collections
import numpy as np
sys.path.insert(0, str(Path(__file__).parent))
from survey import decode, verts, holds, local, NOT_STRUCT
root, packet, si, lo, hi = Path(sys.argv[1]), sys.argv[2], int(sys.argv[3]), int(sys.argv[4]), int(sys.argv[5])
sha, b, head, off, shells, tail, size = decode(root/'graphics/assets'/packet)
s = shells[si]
def cen(j): return verts(b, head, off, j).mean(0)
print('before block:')
for j in range(lo-12, lo):
    q = verts(b, head, off, j); print(' ', j, 'd', head[j,1], 'k', head[j,2], 'c', np.round(q.mean(0),2).tolist(), 'dist', round(float(np.hypot(*(q.mean(0)-s[:3])[[0,2]])),1))
print('after block:')
for j in range(hi+1, hi+13):
    q = verts(b, head, off, j); print(' ', j, 'd', head[j,1], 'k', head[j,2], 'c', np.round(q.mean(0),2).tolist(), 'dist', round(float(np.hypot(*(q.mean(0)-s[:3])[[0,2]])),1))
# block geometry
blk = range(lo, hi+1)
P = np.concatenate([verts(b, head, off, j) for j in blk])
print('block records', hi-lo+1, 'bbox', P.min(0).round(3).tolist(), P.max(0).round(3).tolist())
l = local(P, s)
print('block local max |u|,y,|v|', l[:,0].max().round(3), l[:,1].min().round(3), l[:,1].max().round(3), l[:,2].max().round(3), 'shell e', s[3:6].round(3).tolist())
print('block detail/material', sorted(collections.Counter(zip(head[lo:hi+1,1].tolist(), head[lo:hi+1,2].tolist())).items()))
# Outside block: any record (not in block) with a vertex in the tight shell footprint (+0.5 m) or in Plan::hit box
key = lambda p: tuple(np.round(p*256).astype(np.int64))
bkeys = set(map(key, P))
cx, cz = s[0], s[2]
inter = []; shared = []
for j in range(len(head)):
    if lo <= j <= hi: continue
    q = verts(b, head, off, j)
    if abs(q[0,0]-cx) > 60 or abs(q[0,2]-cz) > 60: continue
    loc = local(q, s)
    tight = (loc[:,0] <= s[3]+0.5) & (loc[:,2] <= s[5]+0.5)
    if tight.any(): inter.append(j)
    if any(key(p) in bkeys for p in q): shared.append(j)
print('outside records with a vertex in tight footprint+0.5m', len(inter))
for j in inter[:30]:
    q = verts(b, head, off, j); print(' ', j, 'd', head[j,1], 'k', head[j,2], 'y', q[:,1].min().round(3), q[:,1].max().round(3), 'held(PlanHit box)', holds(q, s).all())
print('outside records sharing a vertex position with block', len(shared))
for j in shared[:30]:
    q = verts(b, head, off, j); print(' ', j, 'd', head[j,1], 'k', head[j,2], 'c', np.round(q.mean(0),2).tolist())
# Other shells near
d = np.hypot(shells[:,0]-cx, shells[:,2]-cz) - np.linalg.norm(shells[:,[3,5]],axis=1) - np.linalg.norm(s[[3,5]])
for j in np.argsort(d)[:4]: print('shell', j, 'clearance', round(float(d[j]),2), shells[j,:6].round(2).tolist())
# metadata after shells
p = tail
def slab(p, n):
    m = struct.unpack_from('<I', b, p)[0]; return np.frombuffer(b, '<f4', m*n, p+4).reshape(m, n), p+4+m*n*4
lamps, p = slab(p, 4); trees, p = slab(p, 9); assert p == size, (p, size)
for name, arr in [('lamp', lamps), ('tree', trees)]:
    dd = np.hypot(arr[:,0]-cx, arr[:,2]-cz); sel = np.where(dd < 40)[0]
    print(name, 'count', len(arr), 'within 40 m', len(sel))
    for j in sel: print('  ', name, j, arr[j,:4].round(3).tolist(), 'dist', round(float(dd[j]),2), 'in metadata cut box', bool(holds(arr[j,:3], s, 2.5, 12.)))
lights = np.fromfile(root/'graphics/assets'/packet.replace('.z','.lights'), '<f4').reshape(-1,4)
for j,x in enumerate(lights): print('beacon', j, x.round(3).tolist(), 'dist', round(float(np.hypot(x[0]-cx, x[2]-cz)),1))
