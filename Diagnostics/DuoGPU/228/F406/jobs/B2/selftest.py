"""CPU only. python3 -B selftest.py. Symbolic F == B2, negative controls, structure.
Expression trees are compared, so neither GPU rounding nor speed is claimed."""
import sys, json, hashlib, difflib, re
from pathlib import Path
from collections import Counter
sys.dont_write_bytecode = True
J = Path(__file__).resolve().parent
D = J.parents[3]
F = D/'227/OldTown/R2'
for p in (D/'219/R02/jobs/F1/R2/F1', D/'227/OldTown'):
    sys.path.insert(0, str(p))
from candidate import transform
from flow_check import Flow
from verify import cases, around
from patch import _function
from inspect_branch import audit
sha = lambda s: hashlib.sha256(s.encode()).hexdigest()
FWD, LAND = 'inline F1Surface f1_forward', 'inline metal::float4 f1_landscape'

def extra(lib):
    yield from cases(lib)
    for k in range(29, 69):                      # shadow, steep/flat, RT and wet grid
        for blocked in (False, True):
            for n in ((.1,.58,.7),(.1,-.5799,.7),(.1,.95,.1)):
                for d in (849.9,1550.,3300.):
                    yield dict(raw=float(k),blocked=blocked,normal=n,distance=d,rt=1.,wet=2.)
    for k in range(30, 68):                      # interpolated tags off integers
        for f in (.2,.4999,.5001,.8):
            yield dict(raw=k+f,rt=1.,normal=(.7,.1,.7))

MUT = [ # old, new, probe
 ('raw >= 38.0','raw > 38.0',dict(raw=38.)),
 ('raw <= 45.0','raw < 45.0',dict(raw=45.)),
 ('(raw >= 38.0) && (raw <= 45.0)','(material_1 >= 38.0) && (material_1 <= 45.0)',dict(raw=37.7)),
 ('(raw == 47.0)','(material_1 == 47.0)',dict(raw=47.2)),
 ('(raw == 31.0)','(material_1 == 31.0)',dict(raw=31.2)),
 ('(raw == 46.0)','(material_1 == 46.0)',dict(raw=around(46.)[0])),
 ('metal::abs(n_27.y) < 0.58','metal::abs(n_27.y) <= 0.58',dict(raw=2.,normal=(.7,-.58,.1))),
 ('footprint_1, curtain || (material_1 == 37.0)','footprint_1, material_1 == 37.0',dict(raw=59.)),
 ('const bool glazed = ((curtain ||','const bool glazed = ((false ||',dict(raw=59.)),
 ('(material_1 != 60.0)','(material_1 != 58.0)',dict(raw=60.)),
 ('(material_1 == 64.0) ? 39.0 : raw','raw',dict(raw=64.)),
 ('} else if (!(kovik)) {','} else {',dict(raw=60.)),
 ('s_22.part, c_23, g, height_tex);\n    if (windows)','s_22.part, albedo, g, height_tex);\n    if (windows)',None),
 ('land_radiance(albedo, p_72, n_27, dist_16, sun_b2','land_radiance(albedo, p_72, n_27, dist_16, light_5',dict(raw=40.)),
 ('finish = finish * 0.78;','finish = c_23 * 0.78;',dict(raw=34.)),
 ('return tonemap(b2_air);','return tonemap(valueF1.color.xyz);',dict(raw=40.)),
 ('n_27 = -(_e50);','n_27 = _e50;',dict(raw=57.,flip=True)),
]

def run(lib):
    f = (F/f'{lib}.metal').read_text()
    b = transform(f, lib)
    assert b == transform(f, lib)
    ref, new = Flow(f,'on'), Flow(b,'on')
    n, seen = 0, Counter()
    for a in extra(lib):
        x, y = ref.shade(**a), new.shade(**a)
        assert x[0] == y[0], (lib, 'value', a)
        assert x[1] == y[1], (lib, 'sample/call order', a)
        n += 1
        for c in {t[0] for t in y[1]}: seen[c] += 1
    assert seen['facade_glass'] and seen['street_contact'] and seen['water_radiance'] and seen['sky_from']
    dead = inert = 0
    for old, repl, probe in MUT:
        assert b.count(old) == (2 if old.startswith('n_27') else 1), old  # sign flip also exists in landscape
        m = Flow(b.replace(old, repl), 'on')
        if probe is None:       # expected no-op: transfer is read only for part == 0
            assert all(ref.shade(**a) == m.shade(**a) for a in (dict(raw=float(k)) for k in range(69)))
            inert += 1
            continue
        assert ref.shade(**probe) != m.shade(**probe), ('missed', old)
        dead += 1
    bad = [(f+' ',lib),(f[:4096],lib),(b,lib),(f,'unknown'),('',lib),
           (f,'clear_dusk' if lib=='daylight' else 'daylight'),
           (f.replace('f_2.part = 3.5;','f_2.part = 4.0;'),lib)]
    for s, l in bad:
        try: transform(s, l)
        except ValueError: continue
        raise AssertionError('accepted bad input')
    # Everything outside the two spots is byte equal, derivative prologue included.
    fa, fb = _function(f,FWD), _function(b,FWD)
    la, lb = _function(f,LAND), _function(b,LAND)
    assert f.replace(fa,'').replace(la,'') == b.replace(fb,'').replace(lb,'')
    cut = '    if (s_22.part == 7.0) {'
    assert la.split(cut)[0] == lb.split(cut)[0]
    # audit() insists that kovik_surface is reachable. B2 folded it into f1_forward, so audit a
    # superset with that call put back. Then prove a derivative or implicit LOD is caught.
    spot = '    metal::float3 finish = metal::float3(0.0);\n'
    assert b.count(spot) == 1
    probe = lambda extra: audit(b.replace(spot, spot + '    kovik_surface();\n' + extra))
    probe('')
    for evil in ('    float z = metal::fwidth(raw);\n', '    float z = noise_tex.sample(repeat_samp, p_72.xz).x;\n'):
        try: probe(evil)
        except ValueError: continue
        raise AssertionError('derivative control')
    assert re.findall(r'\[\[[^]]+\]\]',f) == re.findall(r'\[\[[^]]+\]\]',b)
    sites = {}
    kov = _function(f,'metal::float3 kovik_surface')
    for c in ('facade_glass(','land_radiance(','fog(','tonemap('):
        sites[c[:-1]] = dict(F=fa.count(c)+kov.count(c)*('kovik_surface(' in fa),
                             B2=fb.count(c)+(1 if c in ('fog(','tonemap(') else 0))
    # F also lights leftover paving in the shared tail, then fogs it.
    for c in ('land_radiance','fog','tonemap'): sites[c]['F'] += 1
    (J/'out'/f'{lib}.metal').write_text(b)
    (J/'out'/f'{lib}.diff').write_text(''.join(difflib.unified_diff(f.splitlines(1),b.splitlines(1),f'F/{lib}.metal',f'B2/{lib}.metal')))
    return dict(base=sha(f),output=sha(b),symbolic=n,negatives=dead,inert_control=inert,rejected=len(bad),call_sites=sites)

if __name__ == '__main__':
    for other in ('hardware','nocturnal','night'):
        t = (F/f'{other}.metal').read_text(); assert transform(t, other) is t
    r = {lib: run(lib) for lib in ('daylight','clear_dusk')}
    (J/'selftest.json').write_text(json.dumps(r,indent=1))
    print(json.dumps(r,indent=1))
