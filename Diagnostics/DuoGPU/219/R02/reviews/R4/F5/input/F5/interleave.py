"""Isolated JF5-R3-02 CPU slice. No shader emission, no M3 import or wiring."""
from pathlib import Path
import sys
import patch
from verify import check, compile_cpu, fn, HERE, translate


def run(base):
    libs=patch.frozen(base)
    seen=set()
    for name in patch.LIBS:
        src=libs[name]
        kernel='\n'.join(fn(src,f) for f in ['rotate','sat','vehicleBox','surface_hit',
                'air_intersection','flying','city_query','city_ray','scene_ray'])
        outer=patch._replace(fn(src,'water_radiance'),' = scene_ray(',' = observe_scene(')
        sha=patch._hash(kernel+'\n'+outer)
        print('CPU reference',name,sha,flush=True)
        if sha in seen: continue
        seen.add(sha)
        common=(HERE/'cpu.cpp').read_text().split('struct type_15')[0]
        harness=(HERE/'winner_cpu.cpp').read_text().replace('// @COMMON',common)
        experiment=(HERE/'interleave_cpu.cpp').read_text().replace('// @WATER',translate(outer))
        # The reference sees the already resolved city like the unmodified winner fixture.
        # The alternative receives the opaque hit plus one optional coplanar candidate.
        start=harness.index('        Trace a=run(scene_ray,0)')
        end=harness.index('        ++winners[a.kind]',start)
        harness=harness[:start]+'''        Trace a=run(scene_ray,0);
        audit(a,g,p,r,dist,water,vehicle,surface);
'''+harness[end:]
        harness=harness[:harness.index('    auto counts=')]+harness[harness.index('    // Three nonzero Euler'):]
        harness=harness[:harness.index('    counts("including directed cases")')]+'''
    summary(serial);
    g.canopy_origin.z=1; p={0,0,0}; r={0,.5f,sqrtf(.75f)};
    surface[1]={.2f,.3f,.4f,131073.f}; surface[2]=surface[1];
    auto directed=[&](float opaque,float resolved,float relief,float w,int kind){
        first=opaque; cityD=resolved; cityPrim=1; terrainD=relief; surface[1].w=w;
        auto out=trial();
        require(out.kind==kind && (kind!=2 || out.id==1),"directed winner");
    };
    directed(6.00225f,6.0003f,6.00075f,131073.f,3);
    directed(8,8,9,0,3);               // low ID tie rejects city, tail
    directed(8,8,8,131073.f,3);         // low ID tie, terrain wins equal
    directed(8,8,8-.002f,131073.f,3);   // strict preemption threshold
    directed(8,8,nextafterf(8-.002f,0),131073.f,3);
    directed(8,8,9,131073.f,2);         // low ID admitted
    directed(8,8-.002f,7.999f,131073.f,2);
    directed(6.002f,6.002f,6.001f,131073.f,3);
    directed(1100,1100,1200,131073.f,3); // limit equality, tail
    r.y=.26f/8.f; r.z=sqrtf(1-r.y*r.y);
    directed(8,8,8,0,0);               // shore rejection must not issue tail
    summary(serial);
    require(stats.raw==1 && stats.fixed==0 && stats.strict && stats.tails &&
            stats.sameLo && stats.shore && stats.lowId && stats.moved,"branch audit");
    water_gates(vehicle,surface);
    return 0;
}
'''
        unit=harness.replace('// @KERNELS',translate(kernel)+'\n'+experiment)
        for fast in (False,True):
            compile_cpu(unit,'interleave',fast)
    check(len(seen)==2,'unexpected reference profile')


if __name__=='__main__':
    run(Path(sys.argv[1]))
