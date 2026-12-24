"""Independent CPU oracle for signed glass origins and sloped sea rays."""
from pathlib import Path
import sys
from interleave import snippet
from verify import HERE,translate,fn,check,compile_cpu
import patch

def run(base):
    libs=patch.frozen(base)
    seen=set()
    for name in patch.LIBS:
        src=libs[name]
        glass=fn(src,'city_reflection')
        f=fn(src,'facade_glass')
        land=fn(src,'landscape')
        facade=snippet(f,'metal::float4 _e8 = g.origin;','metal::reflect(eyeRay, n_11);')
        facade+='\n'+snippet(f,'metal::float3 _e166 = city_reflection(', 'nativeRelief, ridge_mask, _buffer_sizes);')
        pane=snippet(land,'metal::float4 _e2643 = g.eye;', 'nativeRelief, ridge_mask, _buffer_sizes);')+'\n}'
        sea=snippet(src,'float _e1043 = g.optics.x;', 'nativeRelief, ridge_mask, _buffer_sizes);')+'\n}'
        signature=patch._hash(glass+facade+pane+sea)
        print('caller slices',name,signature,flush=True)
        if signature in seen:continue
        seen.add(signature)
        variant=fn(src,'city_reflection')
        sign='((metal::dot(n_8, ray_6) > 0.0) ? n_8 : -(n_8))'
        # The mutations are applied to the actual CPU expressions, not to the reference.
        variant=patch._replace(variant,sign,'(fault==1?n_8:(fault==2?-('+sign+'):(fault==5?'+
                               sign.replace('> 0.0','>= 0.0')+':'+sign+')))')
        sea=patch._replace(sea,'metal::float3 rayRT =', 'if(fault==3)slopeRT=metal::float2(0.0);\n metal::float3 rayRT =')
        sea=patch._replace(sea,'0.035, 0.0)','(fault==4?-0.035:0.035), 0.0)')
        unit=(HERE/'vectors_cpu.cpp').read_text()
        for key,part in [('GLASS',variant),('FACADE',facade),('PANE',pane),('SEA',sea)]:
            unit=unit.replace('// @'+key,translate(part))
        unit=(HERE/'cpu.cpp').read_text().split('enum { PERIOD_PURPLE')[0]+unit
        for fast in (False,True):compile_cpu(unit,'vectors',fast)
    check(len(seen)==1,'unexpected caller variants')

if __name__=='__main__':run(Path(sys.argv[1]))
