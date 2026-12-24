"""CPU-only rejected clock sharing. Never written to a Metal candidate."""
from pathlib import Path
import sys
import verify as v
import patch


def negative(name,callback,*args):
    try:
        callback(*args)
    except AssertionError as err:
        if str(err)!='CPU divergence 1':
            raise
        print('REJECTED negative control:',name,flush=True)
        return
    raise AssertionError('negative control did not reproduce on this compiler: '+name)


def run(base):
    bases=patch.frozen(base)
    split,on=v.variants(bases,patch.transform)
    for lib,src in on.items():
        lake=patch._function(src,'f5_lake')
        bad=lake.replace('g.eye.w','t').replace('    float dist = dist_16;',
                   '    float t = g.eye.w;\n    float dist = dist_16;')
        on[lib]=patch._replace(src,lake,bad)
    negative('reuse one clock throughout lake including falls',v.cpu_material,bases,split,on)

if __name__=="__main__":
    run(Path(sys.argv[1]))
