"""Helper lanes against triangle size, and barycentric precision, on X1's sample. Counts only, no time."""
import json, subprocess, sys
from pathlib import Path
import numpy as np
H = Path(__file__).resolve().parent; sys.dont_write_bytecode = True; sys.path[:0] = [str(H.parent), str(H.parent.parent/'X1')]
import run as X, fixture as fx
F = np.float32; s = fx.load(); out = {}
def count(name, t, w, h):
    p = H/f'tmp/{name}.bin'; X.pack(p, t, w, h, (0,0), s['eye'], s['origin'], s['basis'], X.DAY)
    r = json.loads(subprocess.run([str(H/'tmp/count'), str(p), str(H/'tmp/none')], check=True, capture_output=True, text=True).stdout)
    V, a, b = r['visible_facade_pixels'], 4*r['visible_facade_quads'], 4*r['screen_quads']
    return dict(visible_px=V, forward_lanes=a, resolve_lanes=b, helper_share=round(1-V/a,4), lanes_saved=round(1-b/a,4))
T = len(s['tag'])-1; base = np.zeros(T, X.TRI); base['w'] = s['w'][1:]; base['p'] = s['p'][1:]; base['paint'] = s['paint'][1:]; base['kind'] = 1
out['x1_sample_closer'] = {}
for k in (1,2,4,8):                                    # same surfaces, k times nearer on screen
    t = base.copy(); t['xy'] = np.rint(s['xy'][1:]*256.*k); out['x1_sample_closer'][f'x{k}'] = count(f'x{k}', t, fx.W*k, fx.H*k)
out['flat_grid'] = {}
for e in (1,2,4,8,16,32,64,128):                       # one flat wall cut in right triangles of edge e px
    n = 128//e; l = []
    for y in range(n):
        for x in range(n):
            q = np.array([[x,y],[x+1,y],[x+1,y+1],[x,y+1]])*e*256+37
            l += [q[[0,1,2]], q[[0,2,3]]]
    t = np.zeros(len(l), X.TRI); t['xy'] = l; t['w'] = 100; t['kind'] = 1; t['p'] = np.random.default_rng(1).random((len(l),3,3))
    out['flat_grid'][f'{e}px'] = count(f'g{e}', t, 128, 128)
# per 32x32 tile of the real crop
v = fx.vis(s); live = v >= 0; tid = np.where(live, s['tid'][v], 0); tiles = []
for y in range(0,96,32):
    for x in range(0,128,32):
        b = tid[y:y+32,x:x+32]; q = b.reshape(16,2,16,2).transpose(0,2,1,3).reshape(-1,4)
        f = 4*sum(len(set(r[r>0])) for r in q); g = 4*int((q>0).any(1).sum()); n = int((b>0).sum())
        if n: tiles.append(dict(tile=[x//32,y//32], px=n, forward_lanes=f, resolve_lanes=g, saved=round(1-g/f,4), simd32_forward_min=-(-f//32), simd32_resolve_min=-(-g//32)))
out['tiles'] = tiles
# barycentrics: X2 keeps the interpolated value. What if the screen stage rebuilt it instead?
i = v[live]; a = fx.attrs(s, i); ref = fx.shade(a); t = s['tid'][i]; w = s['w'][t]; bc = s['bc'][i]; paint = s['paint'][t]; loc = s['p'][t]-s['eye']
def fma_like(b):                                       # one rounding at the end, as a fused or wider evaluator would give
    q = b.astype(np.float64)/w; return ((q[:,:,None]*paint).sum(1)/q.sum(1)[:,None]).astype(F), ((q[:,:,None]*loc).sum(1)/q.sum(1)[:,None]).astype(F)
def as_fixture(b): return fx.interpolate(b, w, paint), fx.interpolate(b, w, loc)
b2 = bc.copy(); b2[:,2] = F(1)-b2[:,0]-b2[:,1]; b16 = bc.astype(np.float16).astype(F)
u16 = (np.rint(bc*65535)/F(65535)).astype(F); screen = bc
def screen_linear(b): return (b[:,:,None]*paint).sum(1), (b[:,:,None]*loc).sum(1)
out['barycentric'] = {}
for n, (p, l) in dict(stored_after_interpolation=(np.concatenate([a['base'],a['raw'][:,None]],1), a['p']-(s['eye']+s['origin'])), same_formula=as_fixture(bc),
        wider_arithmetic=fma_like(bc), two_stored_third_derived=as_fixture(b2), unorm16=as_fixture(u16), half=as_fixture(b16), perspective_forgotten=screen_linear(bc)).items():
    c = dict(a)
    if n != 'stored_after_interpolation': c.update(p=l+(s['eye']+s['origin']), base=p[:,:3], raw=p[:,3], branch=fx.branch(p[:,3]))
    d = np.abs(fx.shade(c).astype(int)-ref).max(1); e = np.linalg.norm((c['p']-a['p']).astype(np.float64), axis=1)
    out['barycentric'][n] = dict(raw_bits_changed=int((c['raw']!=a['raw']).sum()), branch_changed=int((c['branch']!=a['branch']).sum()), diff_pixels=int((d>0).sum()), max_diff=int(d.max()), max_position_error_m=float(e.max()))
# helper lanes extrapolate outside the triangle
o = {}
for nm, x, y in (('x', s['x'][i]^1, s['y'][i]), ('y', s['x'][i], s['y'][i]^1)):
    h = fx._bary(s, t, x, y); den = (h/w).sum(1); o[nm] = dict(outside=int((h<0).any(1).sum()), most_negative=float(h.min()), min_denominator_over_px=float((den/(bc/w).sum(1)).min()), non_positive=int((den<=0).sum()))
out['helper_extrapolation'] = o; out['x1_branch_noninteger_px'] = int((a['raw']!=np.rint(a['raw'])).sum()); out['px'] = len(i)
(H/'out/grain.json').write_text(json.dumps(out, indent=1)+'\n')
for k, r in out.items():
    if isinstance(r, dict):
        print(k); [print('  ', a, b) for a, b in r.items()]
    elif k != 'tiles': print(k, r)
S = [r['saved'] for r in tiles]; print('tiles', len(S), min(S), max(S), 'simd', sum(r['simd32_forward_min'] for r in tiles), sum(r['simd32_resolve_min'] for r in tiles))
