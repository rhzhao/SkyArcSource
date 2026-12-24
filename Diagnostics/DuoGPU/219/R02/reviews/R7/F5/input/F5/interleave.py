"""CPU-only endpoint and caller isolation. Neither shader files nor M3 are changed."""
from pathlib import Path
import sys
import patch
from verify import HERE, fn, translate, compile_cpu, check


def snippet(src, first, last):
    start=src.index(first)
    return src[start:src.index(last,start)+len(last)]


def run(base):
    libs=patch.frozen(base)
    seen=set()
    for name in patch.LIBS:
        src=libs[name]
        common='\n'.join(fn(src,f) for f in ['rotate','sat','vehicleBox','surface_hit',
                'air_intersection','flying','city_query','city_ray','scene_ray'])
        outer=fn(src,'water_radiance')+'\n'+fn(src,'city_reflection')
        sea=snippet(src,'float _e1043 = g.optics.x;', 'nativeRelief, ridge_mask, _buffer_sizes);')+'\n}'
        pave=snippet(fn(src,'district_paving'),'metal::float4 _e238 = g.origin;', 'nativeRelief, ridge_mask, _buffer_sizes);')
        lake=snippet(fn(src,'landscape'),'metal::float3 _e656 = water_radiance(', 'nativeRelief, ridge_mask, _buffer_sizes);')
        sha=patch._hash(common+outer+sea+pave+lake)
        print('reference',name,sha,'glass',patch._hash(fn(src,'city_reflection')),flush=True)
        if sha in seen:continue
        seen.add(sha)
        # A full independent CPU copy. A failed preemption uses all original
        # post-flight operations including the original relief query and bias.
        scene=translate(fn(src,'scene_ray'))
        start=scene.index('    if (!(water_1)')
        end=scene.index('    float _e95 =')
        guarded=scene[:start].replace('Bounce scene_ray(','Bounce inland_only(')+'''
    if(!preempt(p_20,r_3,reach_5,water_1,hit_3,g,noise_tex,repeat_samp,height_tex,ridge_mask)){
'''+scene[start:end]+'    }\n'+scene[end:]
        harness=(HERE/'winner_cpu.cpp').read_text().split('// @KERNELS')[0]
        harness=harness.replace('// @COMMON',(HERE/'cpu.cpp').read_text().split('struct type_15')[0])
        harness=harness.replace('float2 reflectedHit(', 'float2 oracle(float,float);\nbool inTerrain(float,float,float);\nfloat2 reflectedHit(')
        a=harness.index('    float2 hit=cityD')
        b=harness.index('    logbook.shortLimit',a)
        harness=harness[:a]+'''    float2 hit=oracle(bound,bias);
    logbook.cityBound=bound;
'''+harness[b:]
        harness=patch._replace(harness,'terrainD>=bias && terrainD<=std::max(bound,bias+.001f)','inTerrain(terrainD,bias,bound)')
        harness='#include <string>\nstd::string order;\n'+harness
        harness=patch._replace(harness,'++logbook.materials;', "order+='M'; ++logbook.materials;")
        harness=patch._replace(harness,'logbook.reliefBound=bound;', "order+='T';logbook.reliefBound=bound;")
        harness=patch._replace(harness,'logbook.query(1,', "order+='V';logbook.query(1,")
        unit=(HERE/'interleave_cpu.cpp').read_text().replace('// @GUARDED',guarded)
        for key,part in [('OUTER',outer),('SEA',sea),('PAVING',pave),('LAKE',lake)]:
            unit=unit.replace('// @'+key,translate(part).replace(' = scene_ray(', ' = observe('))
        unit=harness+translate(common)+'\n'+unit
        for fast in (False,True):
            rc,log=compile_cpu(unit,'caller',fast,capture=True)
            check(rc==0,'CPU caller failure '+str(rc)+' '+log[-500:])
            rows=[]
            for line in log.splitlines():
                if line.startswith('CASE,'):rows.append(line[5:])
                else:print(line)
            check(len(rows)==4608,'directed count')
            table=('opaque,rayX,rayY,rayZ,opaquePolicy,queryPolicy,terrainPolicy,source,candidateDistance,material1,terrainDistance,cityBound,admissionID,resolvedDistance,reliefBound,original,trial,kind,id,bounceD,R,G,B,W\n'
                   +'\n'.join(rows)+'\n')
            dest=HERE/('preempt-'+name+('-O2' if fast else '-O0')+'.csv')
            if not dest.exists():dest.write_text(table)
            check(dest.read_text()==table,'directed trace drift')
            print('directed trace',patch._hash(table),flush=True)
    check(len(seen)==2,'unexpected caller profiles')


if __name__=='__main__':
    run(Path(sys.argv[1]))
