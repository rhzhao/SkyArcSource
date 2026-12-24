"""Reproducible static checks and CPU comparisons. Run with python3 -B."""
from hashlib import sha256
import os
from pathlib import Path
import re
import subprocess
import sys

import patch

HERE = Path(__file__).resolve().parent
D = Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02')
BASE = D / 'baseline'
LIBS = ['hardware', 'daylight', 'clear_dusk', 'nocturnal', 'night']


def expect_error(fn, *args):
    try:
        fn(*args)
    except ValueError:
        return
    raise AssertionError('accepted bad input')


def fn(src, name):
    m = re.search(r'^[^\n(]+ ' + name + r'\(\n.*?^\}', src, re.M | re.S)
    assert m, name
    return m[0]


def static_check(a, b, mode):
    # Reverse the exact split and compare the entire translation unit.
    marker = '// duo219 F6 ' + mode + '\n'
    assert b.count(marker) == 1
    reduced = b.replace(marker, '')
    for name in patch.ENTRIES:
        orig = fn(a, name)
        wrap = fn(b, name)
        helper = fn(b, 'f6_' + name)
        oh, ob = orig.split(') {\n', 1)
        wh, wb = wrap.split(') {\n', 1)
        assert oh == wh
        init, original = ob.split('\n', 1)
        assert wb.startswith(init + '\n')
        new = helper.split(') {\n', 1)[1]
        if mode == 'split':
            assert new == original, name
        for needle in ['discard_fragment(', '.sample(', 'metal::dfdx(', 'metal::dfdy(', 'metal::fwidth(',
                       'night_air_reflection(', 'mist_volume(', 'sun_visibility(', 'town_sun(',
                       'district_shadow(', 'city_ray(', 'noise(', 'skyBase(', 'label4_(', 'readout(']:
            assert original.count(needle) == new.count(needle), (name, needle)
        assert ('at_night()' in original) == ('at_night()' in new)
        reduced = reduced.replace(helper + '\n\n' + wrap, orig)
    if mode == 'on':
        reduced = reduced.replace(fn(b, 'brdf'), fn(a, 'brdf'))
    assert reduced == a
    for other in ('on', 'split'):
        expect_error(patch.transform, b, other)
    assert patch.transform(a, mode) == b


def adapt(src):
    # Preserve each body and wrapper, changing only language-specific types,
    # constructors, stage attributes and FP literal syntax for the host.
    src = re.sub(r'\[\[.*?\]\]', '', src)
    src = re.sub(r'\b(fragment|device)\s+', '', src)
    src = re.sub(r'\bconstant\b', 'const', src)
    src = re.sub(r'metal::(?:texture2d|depth2d)<[^>]+>|metal::sampler|metal::raytracing::primitive_acceleration_structure|\b(?:type_15|_mslBufferSizes)\b', 'Resource', src)
    src = re.sub(r'\b\w+_fsInput\b', 'Surface', src)
    src = re.sub(r'\b\w+_fsOutput\b', 'Out', src)
    src = re.sub(r'metal::float([234])\(', r'metal::make\1(', src)
    src = src.replace('metal::uint4(', 'metal::makeU4(')
    src = re.sub(r'\b(\d+\.\d+)\b', r'\1f', src)
    return src


def cpu(bases, test):
    common = bases['hardware']
    pieces = ['#include "cpu.hpp"', 'bool sunset(const Globals& g){return g.sunset;}']
    for n in ('sat', 'sq', 'band', 'hash', 'rotate', 'line2_', 'tonemap'):
        src = fn(common, n)
        if n == 'tonemap':
            src = src.replace(') {', ') { record(24,c_8);')
        pieces.append(adapt(src))
    calls = [[], []]
    for variant in LIBS:
        a, b = bases[variant], test[variant]
        for prefix, src in [('ref', a), ('new', b)]:
            pieces.append('namespace ' + prefix + variant + ' {')
            code = [fn(src, n) for n in ['no_direct_sun', 'at_night', 'brdf']]
            for n in patch.ENTRIES:
                if prefix == 'new':
                    code.append(fn(src, 'f6_' + n))
                code.append(fn(src, n))
            pieces.append(adapt('\n'.join(code)))
            pieces.append('}')
        for idx, name in enumerate(patch.ENTRIES):
            params = fn(a, name).split(') {')[0].splitlines()[3:]
            args = ['s', 's.clip']
            for k, p in enumerate(params):
                args.append('g' if 'Globals&' in p else 'Resource{' + str(k+1) + '}')
            call = variant + '::' + name + '(' + ', '.join(args) + ');'
            calls[idx >= 4].append(f'compare("{variant}/{name}", i, [&](){{return ref{call}}}, [&](){{return new{call}}});')
    for name, group in zip(['Aircraft', 'Cockpit'], calls):
        pieces += ['void compare' + name + '(int i, Surface s, Globals g) {', *group, '}']
    pieces.append('#include "cases.hpp"')
    source = '\n'.join(pieces)
    temp = HERE / 'tmp'
    temp.mkdir(exist_ok=True)
    binary = temp / ('fixture-' + sha256((source + (HERE/'cases.hpp').read_text() + (HERE/'cpu.hpp').read_text()).encode()).hexdigest()[:16])
    env = dict(os.environ, TMPDIR=str(temp), CLANG_MODULE_CACHE_PATH=str(temp / 'modules'))
    if not binary.exists():
        subprocess.run(['clang++', '-std=c++17', '-O0', '-ffp-contract=off', '-fno-modules',
                        '-I', str(HERE), '-x', 'c++', '-', '-o', str(binary)], input=source,
                       text=True, check=True, env=env)
    subprocess.run([str(binary)], check=True, env=env)


def main():
    sys.path.insert(0, str(D / 'jobs/MSL/R1/M1'))
    import msl219
    print('M1 sha256', sha256(Path(msl219.__file__).read_bytes()).hexdigest())
    originals = {n: (BASE / 'A1' / (n + '.metal')).read_bytes().decode() for n in LIBS + ['apple', 'post']}
    for name, src in originals.items():
        assert patch.transform(src, 'off') == src
        expect_error(patch.transform, src, 'invalid')
        expect_error(patch.transform, src+'\n', 'on')
        expect_error(patch.transform, src+'\n', 'split')
    expect_error(patch.apply, BASE / 'src218')
    frozen = (BASE / '218.sha256').read_bytes()
    assert sha256(frozen).hexdigest() == '82ac9e581b7e26817cf97defc218535d2905c419b7d584cdf926d14b0005a7c6'
    assert sha256((BASE / 'A1.sha256').read_bytes()).hexdigest() == '03bae8975977705f2733b3905c15c12b44a88b91e0c97c430f0a58137c984513'
    for line in frozen.decode().splitlines():
        digest, name = line.split('  ', 1)
        if name in ('graphics/external_aircraft.rs','graphics/native_shaders.rs','graphics/shaders/air.wgsl',
                    'graphics/shaders/deck.wgsl','graphics/src/apple/frame.rs','graphics/src/apple/scene.rs',
                    'graphics/src/apple/trace.rs','graphics/src/apple/pipeline.rs'):
            assert sha256((BASE / 'src218' / name).read_bytes()).hexdigest() == digest
            print('verified', name, digest)
    assembled = patch.apply(Path(sys.argv[1])) if len(sys.argv)>1 else None
    for mode in ('off', 'split', 'on'):
        outputs = {n: patch.transform(src, mode) for n, src in originals.items()}
        for n in LIBS:
            if mode != 'off':
                static_check(originals[n], outputs[n], mode)
                if assembled is not None:
                    assert outputs[n] == assembled[mode][n + '.metal']
            print(mode, n, sha256(outputs[n].encode()).hexdigest())
        for n in ('apple', 'post'):
            assert originals[n] == outputs[n]
        assert outputs['clear_dusk'] == outputs['daylight'].replace('g.sun.w','0.24f').replace(
            'g.climate.x','0.0f').replace('g.atmosphere.x','0.0f')
        flags = msl219.check_texts(originals, outputs, mode)
        issues = [f for f in flags if f['level'] != 'INFO']
        assert not issues, issues
        print('M1', mode, 'FAIL=0 WARN=0')
        if mode in ('split','on'):
            print('CPU', mode, flush=True)
            cpu(originals, outputs)
    print('roundtrip, scope, bindings, counts, immutability, drift rejection, clear-dusk specialization OK')
    print('clone assembly', 'OK' if assembled else 'not requested')


if __name__ == '__main__':
    main()
