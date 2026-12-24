"""Compare A (= all three F5 arms' scene_ray) with the pinned M3 default, never defer_air."""
from pathlib import Path
import sys
import patch
from pinned import load
from verify import check, compile_cpu, fn, translate, HERE


def compare(inputs,m3):
    shared=['rotate','sat','vehicleBox','surface_hit','air_intersection','flying','city_query','city_ray','scene_ray']
    unique=set()
    for lib in patch.LIBS:
        src=inputs[lib]
        code='\n'.join(fn(src,n) for n in shared)
        block=m3.block(src)
        check(block in m3.transform(src,'on') and ' = flying(' in block and
              'm3_flying(' not in block and 'm3_air_' not in block,'M3 default')
        code+='\n'+block
        sha=patch._hash(code)
        print('winner fixture',lib,sha,flush=True)
        if sha in unique:
            continue
        unique.add(sha)
        commons=(HERE/'cpu.cpp').read_text().split('struct type_15')[0]
        unit=(HERE/'winner_cpu.cpp').read_text().replace('// @COMMON',commons).replace('// @KERNELS',translate(code))
        for fast in (False,True):
            compile_cpu(unit,'winner',fast)
    check(len(unique)==2,'new profile')


if __name__=='__main__':
    compare(patch.frozen(Path(sys.argv[1])),load('M3',sys.argv[2]))
