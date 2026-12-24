"""Build only the isolated draft and compare its air_fs with frozen A on CPU."""
import importlib.util
import sys
from pathlib import Path
import os
import subprocess
from hashlib import sha256

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import check as core
import patch as main

spec = importlib.util.spec_from_file_location('draft', HERE/'patch.py')
draft = importlib.util.module_from_spec(spec)
spec.loader.exec_module(draft)


def build(inputs):
    outputs = {}
    for n, a in inputs.items():
        assert draft.transform(a, 'off') == a
        core.expect_error(draft.transform, a, 'invalid')
        b = draft.transform(a, 'on')
        assert b == draft.transform(a, 'split')
        if n in ('apple','post'):
            assert a == b
            continue
        core.expect_error(draft.transform, b, 'on')
        core.expect_error(draft.transform, main.transform(a, 'on'), 'split')
        core.expect_error(main.transform, b)
        assert draft.transform(a) == b
        assert b.count(draft.DECL)==1
        assert 'is_function_constant_defined' not in b
        assert b.count('function_constant(')==1
        note = '\n// f6AirProfile function_constant(0)\n/* [[function_constant(0)]] */\n'
        assert draft.transform(a+note)==b+note
        core.expect_error(draft.transform, a+'\nconstant uint other [[function_constant(0)]];')
        core.expect_error(draft.transform, a+'\nconstant bool f6Jet = false;')
        x, y = (main.block(src, 'air_fs') for src in (a,b))
        assert a == b.replace(draft.DECL + y, x)
        assert x.partition(') {')[0] == y.partition(') {')[0]
        assert 'float part [[user(loc4), flat]];' in main.block(a, 'air_fsInput', struct=True)
        for token in ['.sample(', 'metal::dfdx(', 'metal::dfdy(', 'metal::fwidth(',
                      'metal::discard_fragment();', 'night_air_reflection(', 'mist_volume(']:
            assert x.count(token)==y.count(token)
        assert x.count('metal::discard_fragment();')==2
        outputs[n]=b
        print(n,sha256(b.encode()).hexdigest(), 'only air_fs + constant, signature unchanged, two discards')
    sys.path.insert(0, str(core.D/'jobs/MSL/R3/M1'))
    import msl219
    print('M1', sha256(Path(msl219.__file__).read_bytes()).hexdigest())
    for mode in ('split','on'):
        issues = msl219.check_texts(inputs, outputs, mode, allow_bind=('function_constant(0)',))
        for item in issues:
            if item['level'] != 'INFO':
                print(mode,item)
        assert not any(f['level']=='FAIL' or
                       f['level']=='WARN' and f['cat'] not in ('全局','绑定') and not (f['cat']=='链' and f['lib']=='night') for f in issues)
    return outputs


def exercise(inputs, outputs, policy):
    pieces = ['#include "cpu.hpp"', 'bool sunset(const Globals& g){return g.sunset;}',
              'uint f6AirProfile;']
    for n in ('sat', 'sq', 'band', 'hash', 'rotate', 'line2_', 'tonemap'):
        src = main.block(inputs['hardware'], n)
        if n == 'tonemap':
            src = src.replace(') {', ') { record(24,c_8);')
        pieces.append(core.adapt(src))
    calls=[]
    for lib,b in outputs.items():
        a=inputs[lib]
        for prefix, src in (('ref',a),('new',b)):
            pieces.append('namespace '+prefix+lib+' {')
            masked=main._mask(src)
            for name in ['no_direct_sun','at_night','brdf','air_fs']:
                part=main.block(src,name,masked)
                if prefix=='new' and name=='air_fs':
                    # Only emulate the explicitly bound uint. Derive every
                    # predicate from the actual MSL declaration on each call.
                    flags=draft.DECL.split('\n',1)[1]
                    part=part.replace(') {',') {\n'+flags,1)
                pieces.append(core.adapt(part))
            pieces.append('}')
        params=main.parameters(main.block(a,'air_fs').split(') {')[0])
        args=[{'stage_in':'s','position':'s.clip'}.get(attr,'g' if param=='g' else 'Resource{'+str(k+1)+'}')
              for k, (_,param,attr) in enumerate(params)]
        call=lib+'::air_fs('+', '.join(args)+');'
        calls.append(f'compare("{lib}", i, [&](){{return ref{call}}}, [&](){{return new{call}}});')
    pieces.extend(['void run(int i, Surface s, Globals g){', *calls, '}'])
    # Same 4096 boundary cases as main. Generic probes include explicit zero and
    # unknown values. Specialized probes use only valid post-vertex roles.
    fixture, sep, _ = (HERE.parent/'cases.hpp').read_text().partition('        compareAircraft(i,s,g);')
    assert sep
    pieces += [fixture, """
        f6AirProfile=0u; run(i,s,g);
        f6AirProfile=99u; run(i,s,g);
        g.origin.w=0.f; g.seat.w=0.f; g.flap.w=0.f; g.pulse=F4{};
        // Cartesian coverage: light period x raw part x tag x adjacent float.
        const int period=i%4, role=(i/4)%6, side=(i/24)%3, tag=(i/72)%16;
        g.sun.w=sun[period];g.sunset=period==2;g.optics.x=1.f;
        const float jetTags[]={4.9f,5.1f,7.9f,8.1f,5.f,8.f,0,1,2,3,4,5,6,7,8,9};
        const float quadTags[]={0.5f,1.5f,2.5f,0,1,2,3};
        auto edge=[&](float x){return side==0 ? x : std::nextafter(x,side==1?-1.f:200.f);};
        const float raw07=role%3==2?15.f:float(role%3);
        s.paint.w=edge(jetTags[tag]);
        s.part=raw07==15.f?0.f:raw07; g.seat.z=-3.51f; s.occlusion.x=0.f;
        f6AirProfile=1u; run(i,s,g);
        const float raw49=float(role%2);
        s.part=raw49==0.f?1.f:raw49; g.seat.z=-6.0f; s.occlusion.x=1.f;
        // Interpolated tags and separately the representable raw +100 domain.
        f6AirProfile=2u; run(i,s,g);
        float encoded=edge(100.f+jetTags[tag]);
        if(encoded<100.f) encoded=100.f;
        s.paint.w=encoded-100.f;run(i,s,g);
        s.part=20.f; g.seat.z=-3.51f; g.flap.w=1.f; s.occlusion.x=0.f;
        s.paint.w=edge(quadTags[tag%7]);
        f6AirProfile=3u; run(i,s,g);
    }
    printf("air_fs CPU pairs %d (generic, unknown, 07 raw 0/1/15, 49 interpolated + encoded 0/1, quad, four periods), RGBA and ordered stub traces exact\\n",checked);
    return checked==4096*6*5 ? 0 : 2;
}
"""]
    tmp=HERE.parent/'tmp'
    out=tmp/('profile_cases_'+policy)
    env=dict(os.environ, TMPDIR=str(tmp), CLANG_MODULE_CACHE_PATH=str(tmp/'modules'))
    subprocess.run(['clang++','-std=c++17','-O0','-ffp-contract='+policy,'-fno-modules',
                    '-I',str(HERE.parent),'-x','c++','-','-o',str(out)],
                   input='\n'.join(pieces),check=True,env=env,text=True)
    subprocess.run([str(out)],check=True,env=env)


if __name__=='__main__':
    originals = {n:(core.BASE/'A1'/(n+'.metal')).read_text() for n in core.LIBS+['apple','post']}
    outputs=build(originals)
    sys.stdout.flush()
    for policy in ('off','on'):
        print('CPU -ffp-contract='+policy,flush=True)
        exercise(originals,outputs,policy)
    if '--write' in sys.argv:
        target=HERE/'libraries'
        target.mkdir(exist_ok=True)
        for n,src in outputs.items():
            path=target/(n+'.metal')
            if path.exists():
                assert path.read_bytes()==src.encode()
            else:
                path.write_bytes(src.encode())
