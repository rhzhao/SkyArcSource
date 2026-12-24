"""JF5-R6-01. CPU-only part 7 and isolated AO probes. No exported Metal transform."""
from pathlib import Path
import sys
import patch
from verify import fn, wrap, translate, HERE, check, compile_cpu


def run(root):
    libs=patch.frozen(root)
    shared=(HERE/'cpu.cpp').read_text().split('// @MSL')[0]
    # Record the deterministic response in addition to ray inputs, separately from AO.
    shared=patch._replace(shared,'return {r*.23f+.41f,hitWeight};',
                         'record(r*.23f+.41f);record(hitWeight);return {r*.23f+.41f,hitWeight};')
    code=calls=''
    reference=None
    for i,lib in enumerate(patch.LIBS):
        src=libs[lib]
        original=fn(src,'landscape')
        check('(_e5.xyz + _e9.xyz)) : s_22.local;' in original,'part 7 position convention')
        body=translate(fn(wrap(src),'landscape'))
        a=body.index('metal::float2 foot_3 =')
        b=body.index('metal::float3 lake_2 =',a)
        check(body.index(' = water_radiance(')<a and body[b:].split(';')[0].endswith(' * contact_2'),'lake order')
        block=body[a:b].strip()
        if reference is None:reference=block
        check(block==reference and block.count(';')==7,'contact drift')
        print(lib,'part 7 contact CPU slice',patch._hash(block),flush=True)
        helpers=['packet','rotate','sat','gradient','water_light','wash_phase','shore_wash',
                 'period_has','no_direct_sun','sunset','at_night','afterglow','twilight','sunColor','water_radiance']
        code+='namespace test_'+lib+' {\n'+translate('\n'.join(fn(src,n) for n in helpers))+'\n'
        for name in ('A','split','on'):
            replacement=block if name=='A' else (
                'Pair value=evaluate(p_72,_e263,'+('true' if name=='on' else 'false')+',snapshot);\n'
                'float hull_ao=value.h,contact_2=value.c; took=value.fast;')
            result=patch._replace(body,block,replacement+'''
        seen={hull_ao,contact_2,took};
        packetX=_e263.x; mirror=mirror_ray; normal=water_n;''')
            code+='namespace '+name+' {\n'+result+'\n}\n'
        code+='}\n'
        calls+=f'run("{lib}",{i},'+','.join('test_'+lib+'::'+n+'::landscape' for n in ('A','split','on'))+');\n'
    saturated=reference[reference.index('float hull_ao ='):]
    for expr in ('metal::smoothstep(0.32f, 1.39f, hull + (0.42f * _e263.x))',
                 'metal::smoothstep(-1.0f, 2.56f, pier + (0.53f * _e263.x))'):
        saturated=patch._replace(saturated,expr,'1.f')
    unit=(HERE/'contact_cpu.cpp').read_text()
    for key,value in [('FULL',reference),('SATURATED',saturated),('KERNELS',code),('CALLS',calls)]:
        unit=patch._replace(unit,'// @'+key,value)
    for opt in (False,True,'stress'):
        compile_cpu(shared+unit,'contact',opt)


if __name__=='__main__':run(Path(sys.argv[1]))
