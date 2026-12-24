"""CPU-only rejected clock sharing. Never written to a Metal candidate."""
from pathlib import Path
import sys
import verify as v
import patch


from negative import run_negative


def run(base):
    bases=patch.frozen(base)
    split,on=v.variants(bases,patch.transform)
    for lib,src in on.items():
        lake=patch._function(src,'f5_lake')
        bad=lake.replace('g.eye.w','t').replace('    float dist = dist_16;',
                   '    float t = g.eye.w;\n    float dist = dist_16;')
        on[lib]=patch._replace(src,lake,bad)
    run_negative('clock',v.material_unit(bases,split,on))

if __name__=="__main__":
    run(Path(sys.argv[1]))
