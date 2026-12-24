"""CPU only. Run python3 -B verify.py [--emit] from the job directory.

--emit creates the local five-library off/split/on sets and their manifest.
A repeated run only accepts byte-identical files. No app/work tree writes.
"""
import hashlib
from pathlib import Path
import re
import struct
import sys
from textwrap import indent

from flow_check import Flow
from patch import _function, transform

HERE = Path(__file__).resolve().parent
A1 = HERE.parents[3] / 'baseline' / 'A1'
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


def reject(src, mode):
    try:
        transform(src, mode)
    except ValueError:
        return
    raise AssertionError(('did not reject', mode))


def boundaries(base, fs, on):
    # Reconstruct A byte by byte outside the insertion. In particular,
    # clipped mirror, mixed pages and terrain never reach any F1 function.
    for mode, out in (('split', fs), ('on', on)):
        prefix = out[:out.index('struct F1Surface {')]
        suffix = out[out.index('metal::float4 landscape(\n'):]
        undo = (prefix + suffix).replace('// duo219 F1 ' + mode + '\n', '')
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
    assert split == _function(on, 'inline metal::float4 f1_landscape')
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
    assert fs_body.split(start)[1] == on_body.split(start)[1]
    assert on_body.count('if (g.origin.w == 0.0)') == 1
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


def cases():
    # Every valid material, plus raw-vs-rounded boundaries and sentinel IDs.
    for k in range(-1, 70):
        for mirror in (False, True):
            yield float(k), mirror, 0.1, 740., 0., 0., False
    for k in [0, 6, 7, 11, 12, 19, 38, 39, 40, 41, 42, 43, 44, 45, 46, 47,
              48, 53, 54, 55, 56, 57, 58, 59, 60, 61, 64, 65, 66, 67]:
        for y, d in [(0.1, 180.), (0.71, 740.), (0.85, 849.), (0.86, 850.),
                     (0.9, 1550.), (1.0, 1551.), (-0.8, 0.01)]:
            yield float(k), False, y, d, 1., 2., False
        yield float(k), False, 0.8, 500., 1., 0., True
        yield float(k), True, 0.8, 500., 1., 0., False
    for k in (0.5, 5.5, 6.5, 7.5, 11.5, 12.5, 18.5, 19.5, 37.5, 38., 39., 40., 41., 42.,
              43., 44., 45., 45.5, 46., 46.5, 47., 47.5, 48., 48.5, 53., 53.5, 53.9,
              54., 58.5, 59.5, 60.1, 60.5, 61.5, 63.5, 64.5, 65.5, 66.5, 67.5):
        for x in around(k):
            yield x, False, 0.87, 800., 1., 2., False


def expressions(fs, on):
    a, f = Flow(fs, False), Flow(on, True)
    hits = set()
    samples = 0
    for num, case in enumerate(cases(), start=1):
        baseline, calls = a.shade(*case)
        output, trace = f.shade(*case)
        assert baseline == output, ('expression mismatch', case, a.calls, f.calls)
        assert calls == trace, ('sampling or fog mismatch', case)
        assert [x[0] for x in trace[-2:]] == ['fog', 'tonemap']
        samples += len(trace)
        if case[1]:
            assert a.calls == f.calls, ('dry mirror selected a main-view helper', case)
        hits.update(x for x in f.calls if x.startswith('f1_'))
    assert hits == {'f1_' + x for x in ('illumination', 'bond', 'brick', 'paving', 'roof', 'kovik')}
    # Sensitivity checks: a swapped paving frequency and a broadened street
    # contact test must both break the symbolic equivalence.
    for before, after, k in [('p.xz * 13.0, tex', 'p.xz * 12.0, tex', 48.),
                             ('(raw == 46.0)', '(k == 46.0)', around(46.)[0])]:
        assert on.count(before) == 1
        altered = Flow(on.replace(before, after), True)
        args = k, False, 0.7, 300., 1., 0., False
        assert a.shade(*args) != altered.shade(*args)
    return num, samples


def main(emit):
    frozen = A1.parent / 'A1.sha256'
    assert sha(frozen.read_bytes()) == MANIFEST
    for line in frozen.read_text().splitlines():
        digest, filename = line.split()
        assert sha((A1 / filename).read_bytes()) == digest
    for name in ('apple', 'post'):
        for mode in ('split', 'on'):
            reject((A1 / (name + '.metal')).read_text(), mode)
    outputs = {}
    for name in LIBS:
        src = (A1 / (name + '.metal')).read_bytes().decode()
        assert transform(src, 'off') is src
        fs = transform(src, 'split')
        on = transform(src)
        for mode in ('split', 'on'):
            for bad in (src + ' ', src[:1024], fs, on):
                reject(bad, mode)
        reject(src, 'unknown')
        boundaries(src, fs, on)
        count, sites = expressions(fs, on)
        print(f'{name}: PASS  FS round-trip, view ABI, derivative order, {count} paths, {sites} traced calls, 2 negative controls')
        for mode, text in (('off', src), ('split', fs), ('on', on)):
            outputs[mode + '/' + name + '.metal'] = text.encode()
    for path, data in reversed(list(outputs.items())):
        mode, name = path.split('/')
        assert transform((A1 / name).read_bytes().decode(), mode).encode() == data
    manifest = ''.join(sha(data) + '  ' + name + '\n' for name, data in outputs.items())
    print(manifest, end='')
    if emit:
        for path, data in outputs.items():
            save(path, data)
        save('variants.sha256', manifest.encode())
    print('PASS  five frozen sources x three modes, reverse order, drift, duplicates, excluded libraries')


if __name__ == '__main__':
    if not __debug__ or sys.argv[1:] not in ([], ['--emit']):
        raise SystemExit('Use python3 -B verify.py [--emit], assertions enabled')
    main('--emit' in sys.argv)

