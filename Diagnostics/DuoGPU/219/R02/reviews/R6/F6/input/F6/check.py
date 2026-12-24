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
    return patch.block(src, name)


def stage_guard(src):
    # Run before CPU adaptation can strip attributes.
    code = patch._mask(src)
    for name in patch.ENTRIES:
        helper = patch.block(src, 'f6_'+name, code)
        entry = patch.block(src, name, code)
        if not helper.startswith('inline metal::float4 f6_') or any(t in helper for t in ('[[', 'Output', '.local.')):
            raise ValueError('stage-only type or packed field in helper')
        if entry.count('return '+name+'Output { f6_'+name+'(')!=1:
            raise ValueError('missing stage output wrapper')
        if helper.count('discard_fragment(') != {'air_fs':2,'canopy_fs':1}.get(name,0):
            raise ValueError('discard drift')


def static_check(a, b, mode):
    # Reverse the exact split and compare the entire translation unit.
    marker = '// duo219 F6 ' + mode + '\n'
    assert b.count(marker) == 1
    stage_guard(b)
    reduced = b.replace(marker, '')
    am, bm = patch._mask(a), patch._mask(b)
    for name in patch.ENTRIES:
        orig = patch.block(a, name, am)
        wrap = patch.block(b, name, bm)
        helper = patch.block(b, 'f6_' + name, bm)
        oh, ob = orig.split(') {\n', 1)
        wh, wb = wrap.split(') {\n', 1)
        assert oh == wh
        init, original = ob.split('\n', 1)
        assert wb.startswith(init + '\n')
        new = helper.split(') {\n', 1)[1]
        if name=='air_fs':
            # Inline the two stage values to reverse the interface split.
            arg=re.search(r'const Surface (\w+) = ',init)[1]
            assert ', f6_dx, f6_dy) };' in wb
            for axis in ('x','y'):
                expr='metal::dfd'+axis+'('+arg+'.p)'
                ident='f6_d'+axis
                assert wb.count('const metal::float3 '+ident+' = '+expr+';')==1
                assert new.count(ident)==1 and 'metal::dfd'+axis+'(' not in new
                new=new.replace(ident,expr)
        if mode == 'split':
            restored = re.sub(r'\breturn ([^;{}]+);', r'return '+name+r'Output { \1 };',new)
            assert restored == original, name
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
    # Remove only recognised stage argument attributes. Reject any other
    # occurrence rather than erasing a newly introduced return attribute.
    src = re.sub(r'\[\[(?:stage_in|position|(?:buffer|texture|sampler)\(\d+\))\]\]', '', src)
    if '[[' in src or re.search(r'inline\s+\w+_fsOutput', src):
        raise ValueError('unsupported stage attribute or helper output')
    src = re.sub(r'\b(fragment|device)\s+', '', src)
    src = re.sub(r'\bconstant\b', 'const', src)
    src = re.sub(r'metal::(?:texture2d|depth2d)<[^>]+>|metal::sampler|metal::raytracing::primitive_acceleration_structure|\b(?:type_15|_mslBufferSizes)\b', 'Resource', src)
    src = re.sub(r'\b\w+_fsInput\b', 'Surface', src)
    src = re.sub(r'\b\w+_fsOutput\b', 'Out', src)
    src = re.sub(r'metal::float([234])\(', r'metal::make\1(', src)
    src = src.replace('metal::uint4(', 'metal::makeU4(')
    src = re.sub(r'\b(\d+\.\d+)\b', r'\1f', src)
    return src


def cpu(bases, test, contract='off', trial=''):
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
            masked = patch._mask(src)
            code = [patch.block(src, n, masked) for n in ['no_direct_sun', 'at_night', 'brdf']]
            for n in patch.ENTRIES:
                if prefix == 'new':
                    code.append(patch.block(src, 'f6_' + n, masked))
                code.append(patch.block(src, n, masked))
            pieces.append(adapt('\n'.join(code)))
            pieces.append('}')
        for idx, name in enumerate(patch.ENTRIES):
            params = patch.parameters(fn(a, name).split(') {')[0])
            args = []
            for k, (typ, param, attr) in enumerate(params):
                args.append({'stage_in':'s', 'position':'s.clip'}.get(attr,
                      'g' if param=='g' else 'Resource{' + str(k+1) + '}'))
            call = variant + '::' + name + '(' + ', '.join(args) + ');'
            calls[idx >= 4].append(f'compare("{variant}/{name}", i, [&](){{return ref{call}}}, [&](){{return new{call}}});')
    for name, group in zip(['Aircraft', 'Cockpit'], calls):
        pieces += ['void compare' + name + '(int i, Surface s, Globals g) {', *group, '}']
    pieces.append('#include "cases.hpp"')
    if trial:
        assert trial in ('zero','lifetime','rough')
        pieces.insert(0, '#define F6_'+trial.upper()+' 1')
    source = '\n'.join(pieces)
    temp = HERE / 'tmp'
    temp.mkdir(exist_ok=True)
    binary = temp / ('fixture-' + contract + '-' + sha256((source + ((HERE/'trial_trace.hpp').read_text() if trial else '') + (HERE/'cases.hpp').read_text() + (HERE/'cpu.hpp').read_text()).encode()).hexdigest()[:16])
    env = dict(os.environ, TMPDIR=str(temp), CLANG_MODULE_CACHE_PATH=str(temp / 'modules'))
    if not binary.exists():
        subprocess.run(['clang++', '-std=c++17', '-O0', '-ffp-contract='+contract, '-fno-modules',
                        '-I', str(HERE), '-x', 'c++', '-', '-o', str(binary)], input=source,
                       text=True, check=True, env=env)
    subprocess.run([str(binary)], check=True, env=env)


def rejection_checks(original, reference):
    source = patch.transform(original, 'on')
    helper = fn(source, 'f6_air_fs')
    for old, bad in [('inline metal::float4 f6_air_fs','inline air_fsOutput f6_air_fs'),
                     ('s.local;', 's.local.xz;'), ('metal::discard_fragment();', '')]:
        assert old in helper
        expect_error(stage_guard, source.replace(helper, helper.replace(old, bad, 1)))
    expect_error(adapt, 'inline air_fsOutput bad() {}')
    expect_error(adapt, 'float x [[color(0)]];')
    expect_error(patch.parameters, 'fragment X x(X q [[stage_in]], constant Globals& g [[buffer(1)]]')
    assert patch.block('float test() { /* } */ if (true) {\n} // }\nreturn 1.; }\n', 'test').endswith('return 1.; }')
    pipe = (BASE/'src218/graphics/src/apple/pipeline.rs').read_text()
    assert patch.dispatch(reference, pipe, reference) == 1
    for old,bad in [('accel.sizes_for(self.block_count, quad, arc49)','accel.sizes_for(self.block_count, quad, false)'),
                    ('&pipes.air);\n            plane.mid.draw','&pipes.skin);\n            plane.mid.draw'),
                    ('if shock_visible {','if !shock_visible {'),
                    ('&pipes.rotor } else { &pipes.canopy','&pipes.canopy } else { &pipes.rotor')]:
        assert old in reference
        expect_error(patch.dispatch,reference.replace(old,bad,1),pipe,reference)
    for old,bad in [('skin: pipe("air_vs", "skin_fs")','skin: pipe("air_vs", "air_fs")'),
                    ('"settlement_vs", "land_fs", false','"air_vs", "air_fs", false')]:
        assert old in pipe
        expect_error(patch.dispatch,reference,pipe.replace(old,bad),reference)
    # Preserve string contents, nested comments, and code after comment-like strings.
    decorated = 'let s="// duo219 "; let x=br##"a "# /* // "##; /* /* nested */ */'
    assert patch._compact(decorated) == 'lets="// duo219 ";letx=br##"a "# /* // "##;'
    probe = 'extra.canopy = other(d, &lib, "air_vs", "canopy_fs", true, x, extra)?;'
    overlay = 'alt.skin = alt_make(d, &lib, "air_vs", "skin_fs", false, z)?;'
    assert patch.dispatch(decorated + reference, decorated + pipe + probe + overlay, reference) == 1
    for changed in [probe.replace('true', 'false'), probe.replace('air_vs', 'deck_vs'),
                    overlay.replace('skin_fs', 'air_fs'), overlay.replace('false', 'true')]:
        expect_error(patch.dispatch, reference, pipe + changed, reference)
    fake = 'let sample = r#"air:pipe("air_vs","air_fs")?"#;'
    expect_error(patch.dispatch,reference,fake+pipe.replace('air: pipe("air_vs", "air_fs")','air: pipe("air_vs", "rotor_fs")'),reference)
    inserted = 'fn profile_air() { let x = "air_fs"; } fn compile('
    char = """let x = '"'; let y = '}';"""
    assert patch._compact(char,True)=="""letx='"';lety='}';"""
    probe = 'Programs { air: make219(d,&lib,"air_vs","air_fs",false)?, canopy: produce(d,&lib,"air_vs","canopy_fs",true)?, ..base }'
    clean = pipe.replace('fn compile(', inserted) + 'diag.air = hash; flags.glass = false;' + char
    assert patch.dispatch(reference, clean + probe, reference)==1
    for bad in [probe.replace('false','true'),probe.replace('true','false'),
                probe.replace('"air_fs"','"skin_fs"'),probe.replace('false','unknown'),
                'Programs { air: other.skin, ..base }',
                'Programs { shadow: alpha("shadow_vs","")?, ..base }',
                'Programs { solar: make(d,&lib,"sky_vs","solar_depth",true)?, ..base }']:
        expect_error(patch.dispatch,reference,clean+bad,reference)
    for old,bad in [('Some(self.jet_depth(&u))','Some(&self.shadow)'),
                    ('&pipes.shadow','&pipes.air'),('if let Some(solar) = &pipes.solar','if let Some(solar) = None'),
                    ('proxy.draw(e, 0..end);','proxy.draw(e, 0..0);'),
                    ('u.power[3] < 16.', 'u.power[3] <= 16.'),
                    ('(5, self.jet_depth(u))','(5, &self.shadow)'),
                    ('[512, 1536]','[512, 512]')]:
        assert old in reference
        expect_error(patch.dispatch,reference.replace(old,bad),pipe,reference)
    for old,bad in [('"shadow_vs", ""','"shadow_vs", "unused"'),('"shadow_vs", ""','"air_vs", ""'),
                    ('"sky_vs", "solar_depth"','"sky_vs", "air_fs"'),
                    ('&shader, vs, fs, false','&shader, vs, fs, true')]:
        assert old in pipe
        expect_error(patch.dispatch,reference,pipe.replace(old,bad),reference)
    extras=['pass("Articulated aircraft sunlight",None,None);',
            'pass("other",None,Some(&self.shadow));','let x=self.landing_depth.as_ref();',
            'self.jet_depth(&u);','e.set_fragment_texture(5, Some(&other));',
            'e.set_fragment_texture(5u64, Some(&other));','e.set_fragment_texture(0x05, None);']
    for extra in extras:
        expect_error(patch.dispatch,reference+extra,pipe,reference)
    draw=reference[reference.index('let aircraft = !map'):reference.index('let detail = if v.preview')]
    assert patch.dispatch(reference+draw,pipe,reference)==2
    expect_error(patch.dispatch,reference+draw+extras[4],pipe,reference)
    anchor = 'self.bind(e, &rev, t);'
    assert reference.count(anchor)==1
    protected = ['0b101','0o5u64','0x_0_5_u64','00_5usize','(0b_0101_u32)',
                 '12','012u64','0xC','0x_0c_u64','0b11_00','0o14u64','slot::PAINT_49']
    unrelated = ['0b100','0o15u64','0x1_5','1_20u64']
    for copies, src in enumerate([reference,reference+draw],1):
        def override(arg):
            return src.replace(anchor,anchor+' e.set_fragment_texture('+arg+', None);')
        for arg in protected:
            expect_error(patch.dispatch,override(arg),pipe,reference)
        for arg in unrelated:
            assert patch.dispatch(override(arg),pipe,reference)==copies
        print('dispatch copies',copies,'rejected',protected,'accepted',unrelated)
    expect_error(patch.dispatch,reference.replace('e.set_fragment_bytes(1,','e.set_fragment_bytes(2,'),pipe,reference)
    print('extra caster/depth/slot copies rejected, shared shadow + two body dispatches accepted')
    for name in patch.SHADOW:
        body=patch.block(original,name)
        changed=original.replace(body,body.replace('{','{ ',1))
        for mode in ('on','split'):
            expect_error(patch.transform,changed,mode)
    print('shadow caster/receiver, texture, six MSL dependencies, alpha and Programs literals rejected on drift')
    print('unrelated diagnostics, chars and adjacent function accepted')
    extra = '\n// a new external reader\nfloat foreign() { return brdf(extra).x; }\n'
    assert patch.transform(original+extra, 'split').endswith(extra)
    expect_error(patch.transform, original+extra, 'on')
    print('strings/comments, renamed constructors, alpha roles, BRDF reader split/on OK')
    print('stage attributes, packed access, discard, parser and six dispatch negatives rejected')


def main():
    sys.path.insert(0, str(D / 'jobs/MSL/R5/M1'))
    import msl219
    print('M1 sha256', sha256(Path(msl219.__file__).read_bytes()).hexdigest())
    originals = {n: (BASE / 'A1' / (n + '.metal')).read_bytes().decode() for n in LIBS + ['apple', 'post']}
    for name, src in originals.items():
        assert patch.transform(src, 'off') == src
        expect_error(patch.transform, src, 'invalid')
        if name in LIBS:
            for mode in ('split', 'on'):
                for old in ('[[texture(12)]]', 'float _e235 = g.seat.z;', 'float _e8 = sat(metal::dot(n_17, h_8));'):
                    assert old in src
                    expect_error(patch.transform, src.replace(old, old+' '), mode)
    expect_error(patch.apply, BASE / 'src218')
    frozen = (BASE / '218.sha256').read_bytes()
    assert sha256(frozen).hexdigest() == '82ac9e581b7e26817cf97defc218535d2905c419b7d584cdf926d14b0005a7c6'
    assert sha256((BASE / 'A1.sha256').read_bytes()).hexdigest() == '03bae8975977705f2733b3905c15c12b44a88b91e0c97c430f0a58137c984513'
    for line in frozen.decode().splitlines():
        digest, name = line.split('  ', 1)
        if name in ('graphics/external_aircraft.rs','graphics/native_shaders.rs','graphics/shaders/air.wgsl',
                    'graphics/shaders/deck.wgsl','graphics/src/apple/frame.rs','graphics/src/apple/scene.rs',
                    'graphics/src/apple/inputs.rs','graphics/src/apple/trace.rs','graphics/src/apple/pipeline.rs'):
            assert sha256((BASE / 'src218' / name).read_bytes()).hexdigest() == digest
            print('verified', name, digest)
    rejection_checks(originals['hardware'], (BASE/'src218/graphics/src/apple/scene.rs').read_text())
    assembled = patch.apply(Path(sys.argv[1])) if len(sys.argv)>1 else None
    for mode in ('off', 'split', 'on'):
        outputs = {n: patch.transform(src, mode) for n, src in originals.items()}
        for n in LIBS:
            if mode != 'off':
                static_check(originals[n], outputs[n], mode)
                if assembled is not None:
                    assert (originals[n] if n=='night' else outputs[n]) == assembled[mode][n + '.metal']
            print(mode, n, sha256(outputs[n].encode()).hexdigest())
        for n in ('apple', 'post'):
            assert originals[n] == outputs[n]
        assert outputs['clear_dusk'] == outputs['daylight'].replace('g.sun.w','0.24f').replace(
            'g.climate.x','0.0f').replace('g.atmosphere.x','0.0f')
        flags = msl219.check_texts(originals, outputs, mode)
        issues = [f for f in flags if f['level'] != 'INFO']
        assert not issues, issues
        print('M1', mode, 'FAIL=0 WARN=',len(issues), issues)
        if mode in ('split','on'):
            print('CPU', mode, flush=True)
            for policy in ('off','on'):
                print('Clang CPU -O0 -ffp-contract='+policy, flush=True)
                cpu(originals, outputs, policy)
    # Foreign edits are only allowed outside the checked slice.
    for n in LIBS:
        mixed = originals[n] + '\n// unrelated extra module\nfloat outside_f6() { return 3.0; }\n'
        assert patch.transform(mixed).endswith(mixed[len(originals[n]):])
    print('roundtrip, scope, bindings, counts, immutability, drift rejection, clear-dusk specialization OK')
    print('clone assembly', 'OK' if assembled else 'not requested')


if __name__ == '__main__':
    main()
