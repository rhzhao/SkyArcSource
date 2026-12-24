"""CPU-only negative control. Build in memory and tmp, never change any candidate."""
from pathlib import Path
import sys
import verify as v
import patch


def run(base):
    bases=patch.frozen(base)
    split,on=v.variants(bases,patch.transform)
    for lib,src in on.items():
        lake=patch._function(src,'f5_lake')
        before,fall=lake.split('    if (paint.w > 0.5) {')
        bad=before+'    if (paint.w > 0.5) {'+fall.replace('g.eye.w','t')
        on[lib]=patch._replace(src,lake,bad)
    try:
        v.cpu_material(bases,split,on)
    except AssertionError as err:
        if str(err)!='CPU divergence 1':
            raise
        print('REJECTED negative control: local clock reuse in the waterfall arm.')
        return
    print('No divergence on this compiler. See the archived CPU negative control.')


if __name__=='__main__':
    run(Path(sys.argv[1]))
