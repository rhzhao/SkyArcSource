"""Export X1's sample for main.rs. python3 -B make_fixture.py -> fixture/ (inputs and X1's CPU reference)."""
import hashlib, json, sys
from pathlib import Path
import numpy as np
sys.dont_write_bytecode = True
H = Path(__file__).resolve().parent; X1 = H.parent.parent/'X1'; sys.path.insert(0, str(X1))
import fixture as fx
F = np.float32
WANT = {'sample.npz': '714a3ac84b95cfdeb2a3a24859a4474b776170175e8324ddac58da9ddda36065', 'fixture.py': '2641fd5fea4b9ab1b8670680a8b5f2da5fe6a7aef79a86309c8ccde1473d4df9'}
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
for n, w in WANT.items(): assert sha(X1/n) == w, f'X1/{n} changed'
s = fx.load(); T = len(s['tag'])-1; W, HH = fx.W, fx.H
v = np.zeros((T*3+6, 11), F)
xy = np.rint(s['xy'][1:].astype(np.float64)*256)/256; w = s['w'][1:].astype(np.float64)   # X1's own 1/256 px snap
v[:T*3,0] = ((xy[...,0]/W*2-1)*w).reshape(-1); v[:T*3,1] = ((1-xy[...,1]/HH*2)*w).reshape(-1)
v[:T*3,2] = .55; v[:T*3,3] = w.reshape(-1)                                               # reverse Z, z/w = 0.55/w
v[:T*3,4:7] = (s['p'][1:]-s['eye']).reshape(-1,3); v[:T*3,7:] = s['paint'][1:].reshape(-1,4)
q = [(20.25,30.25),(90.25,30.25),(90.25,60.25),(20.25,60.25)]                             # later opaque quad, in front of everything
for i, k in enumerate((0,1,2,0,2,3)): v[T*3+i] = [q[k][0]/W*2-1, 1-q[k][1]/HH*2, .55, 1, 0,0,1, .1,.5,.2,0]
tan = 1/np.tan(np.deg2rad(19.5)); asp = 2853/2007
p = np.zeros((6,4), F); p[0,:3] = s['eye']+s['origin']
p[1,:3] = s['basis'][0]*asp/tan; p[2,:3] = s['basis'][1]/tan; p[3,:3] = s['basis'][2]
p[4] = [1536,1081,*s['crop']]; p[5] = [W,HH,0,0]
o = H/'fixture'; o.mkdir(exist_ok=True)
r = fx.reference(s); vis = r['vis']; live = vis >= 0; a = fx.attrs(s, vis[live])
fp = np.zeros((HH,W), F); fp[live] = a['fp']
files = {'vertices.bin': v, 'params.bin': p, 'ref_rgba.bin': r['rgba'], 'ref_id.bin': r['id'].astype('<u4'), 'ref_raw.bin': r['raw'].astype('<f4'), 'ref_fp.bin': fp}
for n, x in files.items(): (o/n).write_bytes(np.ascontiguousarray(x).tobytes())
m = dict(triangles=T, width=W, height=HH, stride=44, live=int(live.sum()), noninteger=int((a['raw']!=np.rint(a['raw'])).sum()),
         x1={n: sha(X1/n) for n in WANT}, files={n: sha(o/n) for n in files})
(o/'manifest.json').write_text(json.dumps(m, indent=1)+'\n'); print(m)
