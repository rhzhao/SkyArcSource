"""Offline eligibility check only. No clock, performance calculation or connection."""
from pathlib import Path
import argparse, csv, json, math, runpy

import frames
from frames import require


def check(flight,trace,route):
    require(len(flight)==len(trace)==len(route)>0, 'unpaired real-time rows')
    frames.callbacks(flight,trace)
    port=0
    for i,(f,n,r) in enumerate(zip(flight,trace,route),1):
        require(str(i)==r['serial']==n['serial'] and f['t']==n['t'],'serial mismatch')
        require(r['arm']==r['requested']==r['actual']=='V' and r['library_origin']=='A','wrong arm')
        b,c,t,k=(int(r[x]) for x in frames.STATS)
        require(0<=c<=b<=t and c<2**32-1 and c<=k<=t and bool(c)==bool(k) and bool(b)==bool(t),
                'invalid plan '+str(i))
        clock=float(f['t'])
        require(math.isfinite(clock) and (clock<0 or float(f['present_s'])>0),'undisplayed flight')
        port+=int(6.18<=clock<7.18 and c>0 and k>0)
    require(port>0,'no edge activity at port')
    return port


def validate(run,i2):
    require(not (run/'complete.json').is_symlink() and (run/'complete.json').is_file(),'no receipt')
    meta=json.loads((run/'run.json').read_text())
    require(meta['mode']=='nora' and meta['arm']=='V' and not meta.get('recovery')
            and not {'--motion219','--v3-proof','--v3-hiz','--v3-merge','--map-cut219'}&set(meta['args'])
            and not any((run/'data').glob('v[13].*')), 'mixed experiment')
    runpy.run_path(str(i2))['validate'](run,mode='nora',arm='V')
    def read(name):
        with (run/'data'/name).open(newline='') as f:
            return list(csv.DictReader(f,strict=True))
    return check(read('flight.csv'),read('nora.csv'),read('route218.csv'))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('run',type=Path)
    parser.add_argument('--i2',type=Path)
    opts=parser.parse_args()
    tool=frames.matching_tool(opts.i2,frames.HERE.parents[3]/'packages/dev221c/proof/src/platform/Apple','duo-nora.py')
    print('Route counters only, active port frames',validate(opts.run,tool))
