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
        assert draft.transform(a) == a
        b = draft.transform(a, 'on')
        assert b == draft.transform(a, 'split')
        if n in ('apple','post'):
            assert a == b
            continue
        core.expect_error(draft.transform, b, 'on')
        core.expect_error(draft.transform, main.transform(a, 'on'), 'split')
        core.expect_error(main.transform, b)
        assert b.count(draft.DECL)==1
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
    return outputs


def exercise(inputs, outputs):
    pieces = ['#include "cpu.hpp"', 'bool sunset(const Globals& g){return g.sunset;}',
              'uint f6AirProfile; bool hasConstant;',
              'namespace metal { bool is_function_constant_defined(uint){return hasConstant;} }']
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
                pieces.append(core.adapt(main.block(src,name,masked)))
            pieces.append('}')
        params=main.parameters(main.block(a,'air_fs').split(') {')[0])
        args=[{'stage_in':'s','position':'s.clip'}.get(attr,'g' if param=='g' else 'Resource{'+str(k+1)+'}')
              for k, (_,param,attr) in enumerate(params)]
        call=lib+'::air_fs('+', '.join(args)+');'
        calls.append(f'compare("{lib}", i, [&](){{return ref{call}}}, [&](){{return new{call}}});')
    pieces.extend(['void run(int i, Surface s, Globals g){', *calls, '}'])
    # Same 4096 boundary cases as main. Generic probes include unknown and
    # undefined constants. Specialized probes use only valid post-vertex roles.
    fixture, sep, _ = (HERE.parent/'cases.hpp').read_text().partition('        compareAircraft(i,s,g);')
    assert sep
    pieces += [fixture, """
        hasConstant=false; f6AirProfile=3u; run(i,s,g);
        hasConstant=true; f6AirProfile=0u; run(i,s,g);
        f6AirProfile=99u; run(i,s,g);
        g.origin.w=0.f; g.seat.w=0.f; g.flap.w=0.f; g.pulse=F4{};
        s.paint.w=float(i%10);
        s.part=float(i%2); g.seat.z=-3.51f; s.occlusion.x=0.f;
        f6AirProfile=1u; run(i,s,g);
        s.part=1.f; g.seat.z=-6.0f; s.occlusion.x=1.f;
        f6AirProfile=2u; run(i,s,g);
        s.part=20.f; g.seat.z=-3.51f; g.flap.w=1.f; s.occlusion.x=0.f;
        s.paint.w=float(i%4);
        f6AirProfile=3u; run(i,s,g);
    }
    printf("air_fs CPU pairs %d (undefined, generic, unknown, 07, 49, quad), RGBA and ordered stub traces exact\\n",checked);
    return checked==4096*6*5 ? 0 : 2;
}
"""]
    tmp=HERE.parent/'tmp'
    out=tmp/'profile_cases'
    env=dict(os.environ, TMPDIR=str(tmp), CLANG_MODULE_CACHE_PATH=str(tmp/'modules'))
    subprocess.run(['clang++','-std=c++17','-O0','-ffp-contract=off','-fno-modules',
                    '-I',str(HERE.parent),'-x','c++','-','-o',str(out)],
                   input='\n'.join(pieces),check=True,env=env,text=True)
    subprocess.run([str(out)],check=True,env=env)


if __name__=='__main__':
    originals = {n:(core.BASE/'A1'/(n+'.metal')).read_text() for n in core.LIBS+['apple','post']}
    outputs=build(originals)
    sys.stdout.flush()
    exercise(originals,outputs)
    if '--write' in sys.argv:
        target=HERE/'libraries'
        target.mkdir(exist_ok=True)
        for n,src in outputs.items():
            path=target/(n+'.metal')
            if path.exists():
                assert path.read_bytes()==src.encode()
            else:
                path.write_bytes(src.encode())
