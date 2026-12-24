"""Run both CPU contraction modes for every distinct kernel even if M3 diverges."""
from pathlib import Path
import sys
import verify as v
import patch


def compare(base,tool):
    inputs=patch.frozen(base)
    m3=v.module(tool)
    selected=v.variants(inputs,patch.transform_deferred)[1]
    mismatches=[]

    def inspect(unit,name,fast):
        try:
            v.compile_cpu(unit,name,fast)
        except AssertionError as err:
            if str(err)!='CPU divergence 5':
                raise
            mismatches.append((name,fast))
            print('BLOCKED: M3 differed from A; F5 matched A. Continue collecting other profiles.',flush=True)
    v.cpu_winner(inputs,selected,m3,compiler=inspect)
    print('M3 comparison blocked profiles:',mismatches)
    return 1 if mismatches else 0


if __name__=='__main__':
    sys.exit(compare(*map(Path,sys.argv[1:])))
