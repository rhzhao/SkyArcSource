"""MAIN THREAD, own compile slot, no GPU:  python3 -B air.py  -> air.json
Compiles every library of this round to AIR text (five at a time) and checks what the entry points can reach."""
import json, re, subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
if not __debug__: raise RuntimeError('assertions required')
H = Path(__file__).resolve().parent; T = H/'tmp/air'
A = Path('/Volumes/SkyArcStorage/Diagnostics/MacShader/Arc07-Q2/work/x1fix/graphics/src/apple')
def functions(text):
    o = {}
    for f in re.split(r'(?m)^define ', text)[1:]:
        f = f[:f.index('\n}\n')]; o[re.search(r'@([\w.]+)\(', f)[1]] = f
    return o
def explicit(lines):
    """True when every sample names its level. The flag follows the texel offset."""
    v = [re.search(r'<2 x i32> (?:zeroinitializer|<[^>]*>), i1 (true|false)', l) for l in lines]
    assert all(v), 'unknown sample form'
    return [m[1] == 'true' for m in v]
def audit(o, root):
    assert root in o, root
    seen, todo = set(), [root]
    while todo:
        n = todo.pop()
        if n in seen or n not in o: continue
        seen.add(n); todo += re.findall(r'call [^@\n]*@([\w.]+)\(', o[n])
    text = '\n'.join(o[n] for n in seen); calls = [l for l in text.splitlines() if ' call ' in l]
    count = lambda r: sum(bool(re.search(r, l)) for l in calls)
    tex = explicit([l for l in calls if '@air.sample_texture_2d.' in l]); cmp = explicit([l for l in calls if '@air.sample_compare_depth_2d.' in l])
    return dict(functions=len(seen), air_lines=text.count('\n')+1, derivatives=count(r'@air\.(?:dfdx|dfdy|fwidth)'),
                texture_samples=len(tex), implicit_texture_lod=tex.count(False), depth_compares=len(cmp), implicit_level=cmp.count(False),
                fog_calls=count(r'@_Z3fogDv3_f'), tonemap_calls=count(r'@_Z7tonemapDv3_f'), window_sky_calls=count(r'@_Z10window_skyDv3_f'),
                ray_starts=count(r'@air\.(?:intersect|reset)\w*'), discards=count(r'@air\.discard'))
def build(job):
    name, src = job; ll = T/f'{name}.ll'
    subprocess.run(['xcrun', '-sdk', 'macosx', 'metal', '-w', '-S', '-emit-llvm', '-o', str(ll), str(src)], check=True)
    return name, functions(ll.read_text())
if __name__ == '__main__':
    T.mkdir(parents=True, exist_ok=True); jobs, r = [], {}
    for p, s in (('daylight', ''), ('clear_dusk', '_clear_dusk')):
        jobs += [(p+'-base', (H/'host' if s else A)/f'pilot231{s}.metal'), (p+'-r1', (H/'host' if s else A)/f'xresolve_r1{s}.metal'), (p+'-r2', H/f'host/xresolve_r2{s}.metal')]
        jobs += [(f'{p}-{k}', H/f'forward/{d}/{p}.metal') for k, d in (('XI', 'r1'), ('XI2', 'r2'), ('XI0', 'null'))]
    with ThreadPoolExecutor(5) as e: L = dict(e.map(build, jobs))
    for p in ('daylight', 'clear_dusk'):
        b = L[p+'-base']
        r[p] = q = dict(F=audit(b, 'facade_fs'), store=audit(b, 'x2_store60'), base=audit(b, 'x2_resolve60'), r1=audit(L[p+'-r1'], 'x2_resolve60_r1'),
                        r2=audit(L[p+'-r2'], 'x2_resolve60_r2'), **{k: audit(L[f'{p}-{k}'], 'facade_fs') for k in ('XI', 'XI2', 'XI0')})
        assert 'x2_screen' in L[p+'-r2']
    (H/'air.json').write_text(json.dumps(r, indent=1) + '\n'); print(json.dumps(r, indent=1))
    for p, q in r.items():
        assert q['store']['derivatives'] == 3, p
        for k in ('r1', 'r2'):
            assert q[k]['derivatives'] == q[k]['implicit_level'] == q[k]['implicit_texture_lod'] == q[k]['discards'] == 0, (p, k)
            assert q[k]['depth_compares'] == 4 and q[k]['texture_samples'] > 0, (p, k)
        for k in ('XI', 'XI2'): assert q[k]['implicit_level'] == q[k]['implicit_texture_lod'] == 0 and q[k]['derivatives'] == q['F']['derivatives'], (p, k)
        assert q['base']['implicit_level'] == q['F']['implicit_level'] == q['XI0']['implicit_level'] == 4, p
        for k, one in (('r1', 'r2'), ('XI', 'XI2')):        # a single call may be inlined, so at most one
            assert q[k]['fog_calls'] > 1 >= q[one]['fog_calls'] and q[one]['air_lines'] < q[k]['air_lines'], (p, k)
    print('air ok')
