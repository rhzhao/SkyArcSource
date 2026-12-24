"""CPU only. Run python3 -B verify.py [--emit] from the job directory.

--emit creates both five-library off/split/on families and their manifest.
A repeated run only accepts byte-identical files. No app/work tree writes.
"""
import hashlib
from pathlib import Path
import re
import struct
import sys
from textwrap import indent

import csv
from collections import Counter
import math
from flow_check import Flow
from page_patch import _literal as page
from face_inventory import CORE
from patch import _function, _literal as transform

HERE = Path(__file__).resolve().parent/'literal'
A1 = HERE.parents[4] / 'baseline' / 'A1'
LIBS = ('hardware', 'daylight', 'clear_dusk', 'nocturnal', 'night')
MANIFEST = '03bae8975977705f2733b3905c15c12b44a88b91e0c97c430f0a58137c984513'


def sha(data):
    return hashlib.sha256(data).hexdigest()


def save(rel, data):
    path = HERE / rel
    path.parent.mkdir(exist_ok=True, parents=True)
    if path.is_file():
        assert path.read_bytes() == data, f'changed artifact, retain previous batch: {rel}'
    else:
        with path.open('xb') as f:
            f.write(data)


D = HERE.parents[4]
R1 = HERE / 'control'


def reject(fn, src, mode):
    try:
        fn(src, mode)
    except ValueError:
        return
    raise AssertionError(('did not reject', mode))


def boundaries(base, fs, on):
    # Reconstruct A byte by byte outside the insertion. In particular,
    # clipped mirror, mixed pages and terrain never reach any F1 function.
    for mode, out in (('split', fs), ('on', on)):
        prefix = out[:out.index('struct F1Surface {')]
        suffix = out[out.index('metal::float4 landscape(\n'):]
        undo = (prefix + suffix).replace('// duo219 F1 ' + ('R3 part ' if mode == "on" else "") + mode + '\n', '')
        assert undo.count('= f1_landscape(') == 1
        assert undo.replace('= f1_landscape(', '= landscape(') == base
        assert "f1_landscape(_e4, " in _function(out, "fragment facade_fsOutput facade_fs")
        assert re.findall(r'\[\[[^]]+\]\]', base) == re.findall(r'\[\[[^]]+\]\]', out)
        for needle in ('tracer.intersect(', 'opaque.intersect(', 'intersection_query<triangle_data>',
                       'accept_any_intersection(true)', 'commit_triangle_intersection('):
            assert base.count(needle) == out.count(needle)
        assert out.count('{') == out.count('}') and out.count('(') == out.count(')')
        assert '@GAIN@' not in out and '@FALLBACK@' not in out
    normal = _function(base, 'metal::float3 district_normal')
    assert normal.index('dfdy(p_36)') < normal.index('dfdx(p_36)') < normal.index('metal::cross(_e3, _e4)')
    a = _function(base, 'metal::float4 landscape')
    split = _function(fs, 'inline metal::float4 f1_landscape')
    compact = _function(on, 'inline metal::float4 f1_landscape')
    assert 's_22.part == 88.0' not in compact
    begin = "    float contact_1 ="
    stop = "    if (s_22.part == 7.0) {"
    assert split[split.index(begin):split.index(stop)] == compact[compact.index(begin):compact.index("    const F1Surface")]
    assert split[split.index('    if (landing_1) {\n        float _e3030'):] == compact[compact.index('    if (landing_1) {\n        float _e3030'):]
    assert on.replace(compact,split).replace('// duo219 F1 R3 part on','// duo219 F1 split') == fs
    assert split.count('district_normal(') == split.count('metal::fwidth(') == 1
    assert split.index('district_normal(') < split.index('metal::fwidth(') < split.index('at_night(')
    assert split.index('night_scene(') < split.index('flight_sun(') < split.index('crown_sun(')
    assert split.index('crown_sun(') < split.index('town_sun(') < split.index('building_eclipse(')
    assert split.index('building_eclipse(') < split.index('sun_visibility(') < split.index('f1_forward(')
    # Check both the by-value argument order and the original 3.5 arm.
    fs_body = _function(fs, 'inline F1Surface f1_forward')
    on_body = _function(on, 'inline F1Surface f1_forward')
    args = fs_body.split('\n) {', 1)[0].split('(\n', 1)[1]
    formal = [x.split()[-1] for x in re.sub('<[^>]+>', '', args).split(',')]
    assert formal == re.search(r'= f1_forward\(([^)]+)\);', split)[1].split(', ')
    assert fs_body.split('\n) {')[0] == on_body.split('\n) {')[0]
    start = '    metal::float3 finish = {};\n'
    end = '    return F1Surface { metal::float4(c_23, 0.0), false };\n}'
    assert fs_body == on_body
    assert "f1_illumination" not in on and "f1_roof" not in on and "f1_kovik" not in on
    assert on_body.endswith(end) and fs_body.endswith(end)
    moved = fs_body.split(start)[1].split(end)[0]
    moved, n = re.subn(r'return F1Surface { (_e\d+), true };', r'return \1;', moved)
    assert n == 9
    restore = split.replace('inline metal::float4 f1_landscape(', 'metal::float4 landscape(')
    restore = restore.replace('    float exposed = 1.0;\n', '    float exposed = 1.0;\n' + start)
    restore, n = re.subn(r'(?m)^ +const F1Surface valueF1 = f1_forward\(.+\);\n'
                          r' +if \(valueF1.complete\) { return valueF1.color; }\n'
                          r' +c_23 = valueF1.color.xyz;\n', indent(moved, ' ' * 32), restore)
    assert n == 1 and restore == a


def around(x):
    bits, = struct.unpack('<I', struct.pack('<f', x))
    return [struct.unpack('<f', struct.pack('<I', bits + d))[0] for d in (-1, 0, 1)]



def page_boundaries(base, split, short):
    a = _function(base, "metal::float4 landscape")
    entry = "fragment facade_fsOutput facade_fs"
    e0 = _function(base, entry)
    for stage, text in (("split",split),("on",short)):
        marker = "// duo219 JF1-01 " + stage
        assert text.count(marker) == 1
        assert 'night-original' not in text
        assert re.findall(r"\[\[[^]]+\]\]",base) == re.findall(r"\[\[[^]]+\]\]",text)
        clean = text.replace(marker + "\n", "")
        e1 = _function(clean,entry)
        if stage == 'split':
            bridge = _function(text,"metal::float4 f1_page_split")
            assert bridge.replace("f1_page_split(", "landscape(", 1).split("\n) {")[0] == a.split("\n) {")[0]
            assert e1.replace("= f1_page_split(", "= landscape(") == e0
            assert clean.replace("\n\n" + bridge,"").replace(e1,e0) == base
            args = [line.rstrip(',').split()[-1] for line in a.split("\n) {")[0].splitlines()[1:]]
            assert bridge.endswith("    return landscape(" + ", ".join(args) + ");\n}")
            continue
        prefix = clean.split("CityHit f1_shadow_query(\n")[0]
        assert (prefix + clean[clean.index(a):]).replace(e1,e0) == base
        expected = e0.replace("= landscape(", "= f1_opaque_core(").replace(
            ", vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief,",
            ", nativeScene, nativeRelief,")
        assert e1 == expected
        pro = _function(text, "metal::float4 f1_opaque_core")
        start, end = "    metal::float4 _e5 = g.eye;", "    bool _e60 = at_night("
        assert a[a.index(start):a.index(end)] == pro[pro.index(start):pro.index(end)]
        assert pro.count("metal::fwidth(") == pro.count("district_normal(") == 1
        original = _function(base, "CityHit city_query")
        kept = _function(text, "CityHit f1_shadow_query")
        assert kept.split("\n) {\n")[1][:-1] == original.split("\n) {\n")[1].split(
            "    metal::float2 _e39 = reflectedHit(")[0].replace("if (shadow) {","{")
        town = _function(text,"float f1_town_sun").replace("f1_town_sun(", "town_sun(")
        town = town.replace("    device type_15 const& blocks,",
                            "    device type_15 const& surfaceColors,\n    device type_15 const& blocks,")
        town = town.replace("= f1_shadow_query(","= city_query(").replace(
            "1150.0, g, nativeScene);","1150.0, true, g, nativeScene, surfaceColors, _buffer_sizes);")
        assert town == _function(base,"float town_sun")
        assert "f1_town_sun(p_72, dist_16, g, nativeScene, blocks, _buffer_sizes)" in pro


def cases(lib):
    if lib in ('night','nocturnal'):
        for k in range(69):
            yield dict(raw=float(k), night=True, mirror=bool(k%2), airport=k in (46,48))
        return
    for k in range(-128,128):
        yield dict(raw=float(k), mirror=bool(k%2), rt=float(k%2))
    for raw in (-0.,float('inf'),float('-inf'),float('nan')):
        yield dict(raw=raw)
    for k in range(1,69):
        for point in (k-0.5,float(k)):
            for raw in around(point):
                yield dict(raw=raw,rt=1.,wet=2.,flip=True)
    for raw in around(53.9)+around(60.1):
        yield dict(raw=raw,normal=(0.,-1.,0.),flip=True)
    normals = [(0.,1.,0.),(0.,-1.,0.),(.6,.1,-.6),(-.6,-.1,.6),
               (.58,.71,.41),(.41,.85,.58),(.41,.85001,.58),(.7,-.58,.1)]
    for k in range(69):
        for i,n in enumerate(normals):
            yield dict(raw=float(k),normal=n,distance=(.01,180,619,620,849,850,1549,1550)[i],
                       mirror=i in (0,3),flip=i%2==0,wet=i%3,blocked=i==5,
                       airport=i==4,rt=1.,no_sun=(lib=='hardware' and i==2))
    for k in range(1,6):
        for alpha in (.02499,.025,.02501,.99):
            for frac in (0.,.3125,.375):
                yield dict(raw=k+frac,mask=alpha,rt=1.,normal=(.7,-.01,.7))
    if lib in ('hardware','daylight'):
        # Match the live full-sun gain as well as dusk. Mirrors use their
        # own inputs. Sweep both sides of tree/contact/shadow transitions.
        for k in (0, 6, 32, 33, 34, 35, 37, 38, 40, 45, 46, 47, 48, 53, 57, 59, 61, 64, 67):
            for i,d in enumerate((619.99, 620., 620.01, 2249.99, 2250., 2399.99, 2400., 2400.01, 3249.99, 3250., 3250.01)):
                yield dict(raw=float(k),gain=1.,rt=1.,distance=d,mirror=i%3==0,blocked=i%4==2)
    if lib == 'hardware':
        for water in (False,True):
            for no_sun in (False,True):
                yield dict(raw=31.,rt=1.,water=water,no_sun=no_sun)
        for k in range(69):
            for airport in (False, True):
                yield dict(raw=float(k),night=True,airport=airport,normal=(0.,.15,1.))


def symbolic(lib, base, fs, on, short):
    a,b,c = Flow(base,'a'),Flow(fs,'split'),Flow(on,'on')
    active = lib not in ('night','nocturnal')
    p = Flow(short,'page')
    counts = Counter()
    for args in cases(lib):
        value, trace = a.shade(**args)
        assert [x[0] for x in trace[:2]] == ['district_normal','metal::fwidth']
        assert [x[0] for x in trace[-2:]] == ['fog','tonemap']
        for f in (b,c):
            got, calls = f.shade(**args)
            assert value == got and trace == calls, (lib, f.kind, args, a.calls,f.calls)
            assert ('f1_forward' in f.calls) != args.get('night',False)
        counts['A_FS_F'] += 1
        if args.get('gain') == 1.:
            counts['full_sun'] += 1
        counts['night' if args.get('night') else 'day_branch'] += 1
        raw = args['raw']
        if (math.isfinite(raw) and round(raw) in CORE and not args.get('mirror')
                and args.get('rt',1.) == 1.):
            # Includes generic-hardware night as a defensive shader test.
            # Actual host selection additionally requires validated day/dusk.
            got, calls = p.shade(**args)
            assert value == got and trace == calls, (lib, 'page',args,a.calls,p.calls)
            counts['page_core'] += 1
        if raw == 31. and args.get('water'):
            assert any(x[0]=='water_radiance' for x in trace)
            counts['lit_water'] += 1
        if 1 <= raw <= 5 and any(x[0]=='facade_glass' for x in trace):
            counts['window_reflection'] += 1
    if active:
        assert counts['window_reflection'] and counts['page_core']
        if lib == 'hardware':
            assert counts['lit_water'] == 2 and counts['night'] > 0
        # All negative controls change executed code, not just marker text.
        for text, kind, old, new, args in (
            (on,'on','(s_22.paint.w == 52.0)','(s_22.paint.w == 51.0)',dict(raw=52.)),
            (on,'on','(s_22.paint.w == 47.0)','(s_22.paint.w == 48.0)',dict(raw=47.)),
            (on,'on','(metal::abs(n_13.x) > metal::abs(n_13.z))',
             '(metal::abs(n_13.x) >= metal::abs(n_13.z))',dict(raw=40.,normal=(.6,.1,-.6))),
            (on,'on','(s_22.paint.w == 46.0)','(material_1 == 46.0)',dict(raw=around(46.)[0])),
            (on,'on','(n_12.y > 0.85)','(n_12.y >= 0.85)',dict(raw=6.,normal=(.4,.85,.1))),
            (on,'on','n_27 = -(_e50);','n_27 = _e50;',dict(raw=57.,flip=True)),
            (short,'page','p_42.xz * 13.0','p_42.xz * 12.0',dict(raw=48.)),
        ):
            altered = Flow(text.replace(old,new),kind)
            assert a.shade(**args) != altered.shade(**args), (lib,'missed mutant',old)
            counts['mutants'] += 1
    else:
        assert counts['day_branch'] == 0
        assert 'night_scene' in c.calls and 'f1_forward' not in c.calls
    # Wider defensive domain than the host can select. Only test night
    # where the frozen library actually exposes a night path.
    from itertools import product
    normals = [(0.,1.,0.), (0.,-1.,0.), (.6,.1,-.6), (.41,.85,.58), (.7,-.58,.1)]
    nights = (False,True) if lib=="hardware" else (not active,)
    for k, normal, mirror, rt, airport, night in product(sorted(CORE), normals, (False,True),
                                                        (0.,1.), (False,True), nights):
        for raw in (around(float(k)) if k else [-1.401298464324817e-45,0.,1.401298464324817e-45]):
            args=dict(raw=raw,normal=normal,mirror=mirror,rt=rt,airport=airport,night=night)
            ref=a.shade(**args)
            assert ref == c.shade(**args), (lib,"F crossing",args)
            assert ref == p.shade(**args), (lib,"PSO crossing",args)
            counts["cross_product"]+=1
    print(lib, dict(counts), "day unreachable" if not active else "active",flush=True)
    return counts


def summary():
    output = []
    for file, arm in [('splitWall.csv','FS'),('wall219.csv','F')]:
        rows = [r for r in csv.DictReader((D/'images/b219'/file).open()) if r['arm']==arm]
        assert len(rows) == 10 and all(int(r['a_samples'])==5 for r in rows)
        assert sum(int(r['beyond']) for r in rows)==(219 if arm=='F' else 0)
        for r in rows:
            output.append([r[k] for k in 'period q image arm run a_samples a_unstable changed peak beyond excess position'.split()])
    return sorted(output, key=lambda row:(row[0],row[2],row[3]!='FS'))


def main(emit):
    frozen = A1.parent / 'A1.sha256'
    assert sha(frozen.read_bytes()) == MANIFEST
    for line in frozen.read_text().splitlines():
        digest, filename = line.split()
        assert sha((A1 / filename).read_bytes()) == digest
    for fn in (transform,page):
        for name in ('apple','post'):
            for mode in ('split','on'):
                reject(fn,(A1 / (name + '.metal')).read_text(),mode)
    outputs,counts = {},Counter()
    for name in LIBS:
        filename = name+'.metal'
        src = (A1 / filename).read_text()
        fs,on = transform(src,'split'),transform(src)
        assert fs == (R1/'split'/filename).read_text()
        ps,po = page(src,'split'),page(src)
        for fn in (transform,page):
            assert fn(src,'off') is src and fn(src)==fn(src,'on')
            for mode in ('split','on'):
                for bad in (src+' ',src[:1024],fs,on,ps,po):
                    reject(fn,bad,mode)
            reject(fn,src,'unknown')
        boundaries(src,fs,on)
        page_boundaries(src,ps,po)
        counts.update(symbolic(name,src,fs,on,po))
        for dest, fn in [('',transform),('page/',page)]:
            for mode in ('off','split','on'):
                outputs[dest+mode+'/'+filename] = fn(src,mode).encode()
    for path,data in reversed(list(outputs.items())):
        *prefix,mode,name = path.split('/')
        assert (page if prefix else transform)((A1/name).read_text(),mode).encode()==data
    outputs['variants.sha256'] = ''.join(sha(data)+'  '+name+'\n' for name,data in outputs.items()).encode()
    import io
    buf = io.StringIO()
    out = csv.writer(buf,lineterminator='\n')
    out.writerow('period q image arm run a_samples a_unstable changed peak beyond excess position'.split())
    out.writerows(summary())
    outputs['evidence/b219.csv'] = buf.getvalue().encode()
    for path,data in outputs.items():
        if emit:
            save(path,data)
        else:
            assert (HERE/path).read_bytes()==data
    print('PASS',dict(counts))
    print('PASS 30 full MSL sources, split R2 byte equality, reverse order, ABI, guards, shadow prologue, negatives')
    print('No compiler, rasterizer, per-pixel accuracy, runtime coverage or performance claims.')


if __name__ == '__main__':
    if not __debug__ or sys.argv[1:] not in ([], ['--emit']):
        raise SystemExit('Use python3 -B verify.py [--emit]')
    main('--emit' in sys.argv)
