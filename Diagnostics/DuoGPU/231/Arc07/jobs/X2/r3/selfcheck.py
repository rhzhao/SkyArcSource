"""Mechanical checks behind api.md, on source text and the AIR text built in round 1. CPU only."""
import re, hashlib
from pathlib import Path
H = Path(__file__).resolve().parent; J = H.parent; x = (J/'out/x2_daylight.metal').read_text(); t = (J/'ios-compile/tmp/daylight.ll').read_text()
F = Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/work/f230/graphics/src/apple/bench219/F/daylight.metal').read_text()
def ok(n, v): print('OK   ' if v else 'WRONG', n); assert v
ok('library digest 67d7530b…', hashlib.sha256(x.encode()).hexdigest() == '67d7530bbdff079d0ca16c2e3417426330bcc2d8aba77bb71e3a6c8ea53078c7')
ok('F source is an untouched prefix', x.startswith(F))
body = {m[1]: m[0] for m in re.finditer(r'^define [^@]*@"?([^"(]+)"?\(.*?^}', t, re.M|re.S)}; full = lambda n: next(k for k in body if k == n or re.match(rf'_Z\d+{n}\w*$', k) and n in k)
def reach(n):
    seen, todo = set(), [full(n)]
    while todo:
        k = todo.pop()
        if k in seen: continue
        seen.add(k); todo += [c for c in re.findall(r'call [^@\n]*@"?([\w.]+)"?\(', body[k]) if c in body]
    return ''.join(body[k] for k in seen)
D = r'call [^@\n]*@air\.(?:dfd[xy]|fwidth)'; C = r'call [^\n]*@air\.sample_compare_depth_2d[^\n]*'
for n in ('x2_store60','x2_resolve60','x2_empty60','x2_facade_fs60','facade_fs','x2_tree_fs60','x2_air_fs60','facade_vs'):
    r = reach(n); print(f"      {n}: derivative calls {len(re.findall(D, r))}, compare samples {len(re.findall(C, r))}, discard {'air.discard' in r}")
ok('store60 takes three derivatives and samples nothing', len(re.findall(D, reach('x2_store60'))) == 3 and 'air.sample' not in reach('x2_store60'))
ok('the only derivative resolve60 can reach is in hills()', len(re.findall(D, reach('x2_resolve60'))) == 1 and len(re.findall(D, body[full('hills')])) == 1)
ok('hills() is called only for part < 0.5; both X2 and F pass the constant 3.5', len(re.findall(r'hills\(s_22', x[x.index('inline metal::float4 x2_landscape('):x.index('struct X2View')])) == 2 and '3.5, metal::float2(0.0) };' in x and 'f_2.part = 3.5;' in x)
cmp = re.findall(C, reach('x2_resolve60')); ok(f'resolve60 reaches {len(cmp)} depth-compare samples, all with implicit level', len(cmp) == 4 and all(re.search(r'i1 true, <2 x i32> zeroinitializer, i1 false', c) for c in cmp))
S = Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/work/f230/graphics/src/apple'); smp = (S/'inputs.rs').read_text(); tex = (S/'render.rs').read_text(); tex = tex[tex.index('pub(super) fn texture('):][:900]
ok('host makes those textures with one level and equal min/mag filters', 'mipmap' not in tex and 'set_min_filter(MTLSamplerMinMagFilter::Linear)' in smp and 'set_mag_filter(MTLSamplerMinMagFilter::Linear)' in smp and 'NotMipmapped' in smp and 'anisotropy' not in smp)
ok('no discard in the three entries', not any('air.discard' in reach(n) for n in ('x2_store60','x2_resolve60','x2_facade_fs60')))
seg = x[x.index('// ---- X2 begin'):]; seg = seg[:seg.index('struct X2View')]
ok('x2_landscape never reads s.clip', 's_22.clip' not in seg and 's_22.clip' not in x[x.index('inline F1Surface f1_forward('):x.index('inline metal::float4 f1_landscape(')])
ok('no [[invariant]] position in the library', 'invariant' not in x)
ok('every colour-texture sample names level()', all('level(' in l for l in x.splitlines() if re.search(r'\.sample\(', l)))
