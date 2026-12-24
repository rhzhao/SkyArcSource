"""Build, run and record the X2 CPU comparison. No Metal, no GPU, no device.
   python3 -B run.py            all cases -> out/result.json, out/img/*.png"""
import hashlib, json, os, struct, subprocess, sys, zlib
from pathlib import Path
import numpy as np
H = Path(__file__).resolve().parent
os.environ['TMPDIR'] = str(H/'tmp')
sys.dont_write_bytecode = True
sys.path.insert(0, str(H.parent/'X1'))
import fixture as fx
F = np.float32
TRI = np.dtype([('xy','<i4',(3,2)),('w','<f4',3),('p','<f4',(3,3)),('n','<f4',(3,3)),('paint','<f4',(3,4)),('kind','<i4')])
DAY, DUSK = ([.63,.92,.42],1.), ([-.46,.162,-1.],.24)
NAMES = ['F','G60','G48_p_from_local','G24','loss_position','loss_normal','loss_tint','loss_footprint',
         'bad_rint_material','bad_half_material','bad_half_position','bad_screen_derivative']
FL = F(1/np.tan(np.deg2rad(19.5))); ASPECT = F(2853/2007)

def sh(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()

def pack(path, tris, w, h, crop, eye, origin, basis, sun, time=8.8):
    d = np.array(sun[0], np.float64); d = (d/np.linalg.norm(d)).astype(F)
    head = struct.pack('<8i', 0x58324732, w, h, len(tris), *map(int, crop), 1536, 1081)
    fl = [*eye, time, *origin, 0., *d, sun[1], *(basis[0]*ASPECT/FL), *(basis[1]/FL), *basis[2]]
    path.write_bytes(head + np.array(fl, '<f4').tobytes() + tris.tobytes())

def face_normals(p, eye):
    n = np.cross(p[:,1]-p[:,0], p[:,2]-p[:,0]).astype(np.float64)
    n /= np.maximum(np.linalg.norm(n, axis=1), 1e-30)[:,None]
    n[(n*(eye-p[:,0])).sum(1) < 0] *= -1
    return (np.rint(n*127)/127).astype(F)                       # the engine stores i8/127

def x1_case(path, sun):
    s = fx.load(); T = len(s['tag'])-1
    t = np.zeros(T, TRI)
    t['xy'] = np.rint(s['xy'][1:]*256.).astype(np.int32); t['w'] = s['w'][1:]; t['p'] = s['p'][1:]
    t['paint'] = s['paint'][1:]; t['kind'] = 1
    t['n'] = face_normals(s['p'][1:], s['eye'])[:,None]
    pack(path, t, fx.W, fx.H, s['crop'], s['eye'], s['origin'], s['basis'], sun)
    return s

MATS = [32,37,63,33,34,35,38,39,40,41,42,43,44,45,64,0,1,3,5,24,26,31,46,47,48,49,51,52,54,55,56,57,58,59,60,53]
def synthetic(path, sun, edit=None, seed=3):
    """36 facade materials on tilted walls cut into small triangles, plus a later terrain
    strip in front, an equal-depth repeat, and corners whose material tag is interpolated."""
    r = np.random.default_rng(seed); W, HH = 192, 128; crop = np.array([672, 480])
    x = fx.load(); basis, eye, origin = (x[k].astype(np.float64) for k in ('basis','eye','origin'))
    out = []
    def ray(x, y):
        nx = (x+crop[0])/768-1; ny = 1-(y+crop[1])/540.5
        return basis[2] + basis[0]*nx*float(ASPECT/FL) + basis[1]*ny/float(FL)
    def quad(x0,y0,x1,y1,d0,d1,paint,kind=1,div=1,sentinel=False):
        def at(u,v):
            x, y = x0+(x1-x0)*u, y0+(y1-y0)*v; d = d0+(d1-d0)*u; q = ray(x,y)*d
            return [round(x*256),round(y*256)], d, eye+q
        for j in range(div):
            for i in range(div):
                c = [at((i+a)/div,(j+b)/div) for a,b in ((0,0),(1,0),(1,1),(0,1))]
                for k in ((0,1,2),(0,2,3)):
                    t = np.zeros((), TRI); v = [c[m] for m in k]
                    t['xy'] = [a[0] for a in v]; t['w'] = [a[1] for a in v]; t['p'] = [a[2] for a in v]; t['kind'] = kind
                    pt = np.array(paint, F); t['paint'] = pt[list(k)] if pt.ndim == 2 else pt
                    t['n'] = [.6,-.8,0.] if sentinel else face_normals(t['p'][None], eye)[0]
                    out.append(t)
    cw, ch = W/9, HH/4
    for m, k in enumerate(MATS):
        x, y = (m%9)*cw, (m//9)*ch; col = [*(r.integers(20,200,3)/255.)**2]
        d = [18, 60, 240, 900][m%4]
        quad(x, y, x+cw+.3, y+ch+.3, d, d*1.35, col+[k], div=[1,3,7,14][(m//4)%4], sentinel=m%5==4)
    quad(20, 20, 60, 40, 15, 16, [.2,.1,.05,40.])                         # equal-depth pair, last one wins
    quad(20, 20, 60, 40, 15, 16, [.1,.2,.3,43.])
    quad(100, 60, 160, 100, 14, 17, [[.2,.1,.05,40],[.2,.1,.05,40.00001],[.2,.1,.05,43],[.2,.1,.05,43]])  # mixed tags
    quad(-5, 90, 200, 104, 9, 9.5, [.05,.09,.04,0.], kind=0)              # terrain drawn after the facade
    t = np.array(out, TRI)
    m = np.rint(t['paint'][:,0,3]); wall = (t['kind']==1)&(np.arange(len(t))>=100)
    if edit == 'delete': t = t[~(wall & np.isin(m, [39,40,45]))]             # raster and ray list lose it together
    if edit == 'recolour': t['paint'][wall & (m==44),:,:3] = [.6,.05,.02]
    if edit == 'move':
        k = wall & (m==45); t['p'][k] += np.array([0,6,0],F); t['xy'][k,:,1] -= 40*256
    pack(path, t, W, HH, crop, eye.astype(F), origin.astype(F), basis.astype(F), sun)

def png(path, a):
    a = np.ascontiguousarray(a[...,:3].astype(np.uint8)); raw = b''.join(b'\0'+r.tobytes() for r in a)
    ch = lambda t, d: struct.pack('>I',len(d))+t+d+struct.pack('>I',zlib.crc32(t+d))
    path.write_bytes(b'\x89PNG\r\n\x1a\n'+ch(b'IHDR',struct.pack('>IIBBBBB',a.shape[1],a.shape[0],8,2,0,0,0))+ch(b'IDAT',zlib.compress(raw,9))+ch(b'IEND',b''))

def read(path, w, h):
    b = path.read_bytes(); n = w*h; o = {}
    for i, k in enumerate(NAMES): o[k] = np.frombuffer(b, np.uint8, n*4, i*n*4).reshape(h,w,4)
    at = len(NAMES)*n*4
    o['own'] = np.frombuffer(b,'<i4',n,at).reshape(h,w); o['sten'] = np.frombuffer(b,np.uint8,n,at+4*n).reshape(h,w)
    o['z'] = np.frombuffer(b,'<f4',n,at+5*n).reshape(h,w); o['raw'] = np.frombuffer(b,'<f4',n,at+9*n).reshape(h,w)
    return o

def x1_proxy():
    """X2 through X1's own interface: attributes -> attachment bytes -> material + light on screen order."""
    s = fx.load(); v = fx.vis(s); live = v >= 0; i = v[live]; a = fx.attrs(s, i); ref = fx.reference(s)
    ys, xs = np.nonzero(live); res = {}
    def show(b, name):
        out = fx.canvas(); out[live] = fx.shade(b); d = np.abs(out.astype(int)-ref['rgba']).max(2)
        res[name] = dict(diff_pixels=int((d>0).sum()), diff_over_1=int((d>1).sum()), max_diff=int(d.max()),
                         branch_changed=int((b['branch'] != a['branch']).sum()))
        return out
    exact = {k: x.copy() for k, x in a.items()}; o60 = show(exact, 'G60')
    t = ((a['p']-(s['eye']+s['origin']))*s['basis'][2]).sum(1, dtype=F)
    nx = F(2)*(xs+s['crop'][0]+F(.5)).astype(F)/F(1536)-F(1); ny = F(1)-F(2)*(ys+s['crop'][1]+F(.5)).astype(F)/F(1081)
    d = s['basis'][2]+(nx*(ASPECT/FL))[:,None]*s['basis'][0]+(ny/FL)[:,None]*s['basis'][1]
    c = dict(exact); c['p'] = (d*t[:,None]).astype(F)+s['eye']+s['origin']
    n = a['n']; q = n[:,:2]/np.abs(n).sum(1)[:,None]; sg = np.where(q>=0,F(1),F(-1))
    q = np.where((n[:,2]>=0)[:,None], q, (1-np.abs(q[:,::-1]))*sg); q = np.rint(np.clip(q,-1,1)*32767)/F(32767)
    m = np.concatenate([q,(1-np.abs(q).sum(1))[:,None]],1).astype(F); sg = np.where(q>=0,F(1),F(-1))
    m[:,:2] = np.where((m[:,2]>=0)[:,None], m[:,:2], (1-np.abs(q[:,::-1]))*sg); c['n'] = (m/np.linalg.norm(m,axis=1)[:,None]).astype(F)
    c['base'] = a['base'].astype(np.float16).astype(F); c['fp'] = a['fp'].astype(np.float16).astype(F)
    o24 = show(c, 'G24'); bad = dict(exact); bad['raw'] = np.rint(a['raw']).astype(F); bad['branch'] = fx.branch(bad['raw']); show(bad, 'bad_rint_material')
    png(H/'out/img/x1-proxy-F.png', ref['rgba']); png(H/'out/img/x1-proxy-G24.png', o24)
    assert np.array_equal(o60, ref['rgba'])
    return res

def main():
    (H/'out/img').mkdir(parents=True, exist_ok=True)
    subprocess.run([sys.executable,'-B',str(H/'gen.py')], check=True, stdout=subprocess.DEVNULL)
    exe = H/'tmp/x2cpu'
    subprocess.run(['clang++','-std=c++20','-O2','-ffp-contract=off','-w',f'-I{H}/cpu',str(H/'cpu/main.cpp'),'-o',str(exe)], check=True)
    res = dict(inputs={str(p): sh(p) for p in [H.parent/'X1'/n for n in ('sample.npz','fixture.py','api.md','source.json')]},
               F={n: sh(f'/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/work/f230/graphics/src/apple/bench219/F/{n}.metal') for n in ('daylight','clear_dusk')},
               msl={n: sh(H/f'out/x2_{n}.metal') for n in ('daylight','clear_dusk')}, cases={})
    base = None
    for name, sun, rt in (('x1-day',DAY,1),('x1-day-rt0',DAY,0),('synthetic-day',DAY,1),('synthetic-lowsun',DUSK,1),
                          ('synthetic-delete',DAY,1),('synthetic-recolour',DAY,1),('synthetic-move',DAY,1)):
        src, dst = H/f'tmp/{name}.bin', H/f'tmp/{name}.out'
        s = x1_case(src, sun) if name.startswith('x1') else synthetic(src, sun, name.split('-')[1] if name.count('-') and name.split('-')[1] in ('delete','recolour','move') else None)
        r = json.loads(subprocess.run([str(exe),str(src),str(dst),str(rt)], check=True, capture_output=True, text=True).stdout)
        o = read(dst, r['W'], r['H'])
        if s:                                                  # our raster must be X1's raster
            v = fx.vis(s); tid = np.where(v>=0, s['tid'][v]-1, -1); r['owner_equals_x1'] = bool(np.array_equal(tid, o['own']))
            r['coverage_equals_x1'] = r['coverage_fragments'] == len(s['tid'])
            r['x1_sequential_passes'] = len(fx.depth_passes(s))
        if name == 'synthetic-day': base = o['F']
        elif base is not None and name != 'synthetic-lowsun': r['pixels_changed_by_edit'] = int((o['F'] != base).any(2).sum())
        r['raw_not_integer'] = int((o['raw'] != np.rint(o['raw'])).sum())
        for k in ('F','G60','G24'): png(H/f'out/img/{name}-{k}.png', o[k])
        for k in ('G60','G24','bad_rint_material','bad_screen_derivative'):
            png(H/f'out/img/{name}-diff16-{k}.png', np.minimum(255, np.abs(o[k].astype(int)-o['F'])*16))
        res['cases'][name] = r
    res['x1_proxy'] = x1_proxy()
    # hard gates: exact layout matches F bit for bit, every planted mistake is seen, X1 raster agrees
    for k, r in res['cases'].items():
        assert r['G60']['float_bits_differ'] == 0 and r['G60']['diff_pixels'] == 0, k
        assert all(r[b]['diff_pixels'] > 0 for b in NAMES if b.startswith('bad')), k
        assert r.get('owner_equals_x1', True) and r.get('coverage_equals_x1', True), k
        assert r.get('pixels_changed_by_edit', 1) > 0, k
    (H/'out/result.json').write_text(json.dumps(res, indent=1)+'\n')
    for k, r in res['cases'].items():
        print(k, {a: b for a, b in r.items() if not isinstance(b, dict)})
        for a, b in r.items():
            if isinstance(b, dict): print('   ', a, b)
    print('x1_proxy', res['x1_proxy'])
if __name__ == '__main__': main()
