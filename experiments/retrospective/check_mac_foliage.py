"""Historic 374, measure OFF separately. No device. No image inputs.
Use -45..44 as the timing report, not warm-up. Compare an isolated shadow rebuild
to its two immediate stable neighbours. Non-events use the same stencil.
Controls can share neighbours. Associations only. Repeated passes are not new poses.
"""
import csv, json, math
from pathlib import Path
from statistics import median as med, mean
from collections import Counter, defaultdict
import snap_guard as s
M=s.V/'Diagnostics/MacUmbra374'
def grid(x):
    p,e=json.loads(x['pos']),json.loads(x['eye'])
    return tuple(round(s.dot(a,[u+v for u,v in zip(p,e)])/120) for a in s.axes)

def read(path,sep):
    with path.open() as f:
        vv=list(csv.DictReader(f,delimiter=sep))
    out={(int(x['route']),int(x['k'])):x for x in vv}
    assert len(out)==len(vv)==720
    return out

def score(run):
    trace=read(run/'trace.tsv','\t')
    timed=read(run/'timing.csv',',')
    for route in range(1,7):
        r={i:trace[route,i] for i in range(-75,45)}
        x={i:timed[route,i] for i in range(-75,45)}
        z={i:1000*float(j['gpu_end_s']) for i,j in x.items()}
        a={i:1000*float(j['gpu_start_s']) for i,j in x.items()}
        b={i:z[i]-max(z[i-1],a[i]) for i in range(-45,45)}
        g={i:z[i]-z[i-1] for i in b}
        f={i:r[i]['folio']=='true' for i in b}
        k={i:grid(r[i])!=grid(r[i-1]) for i in b}
        assert all(r[i]['clear']=='true' and r[i]['stream']=='false' and r[i]['period']=='1' and r[i]['library']=='3' and
                   r[i]['folio'] in ('true','false') and b[i]>0 and max(abs(y-w) for y,w in zip(s.sun,json.loads(r[i]['sun'])))<1e-6 for i in b)
        yield route,f,k,b,g

def residual(z,i):
    return z[i]-.5*(z[i-1]+z[i+1])
def label(xs):
    return round(med(xs),3) if xs else 'NA'
def report(arm):
    runs=sorted((M/'runs').glob('f4-*-'+arm))
    assert len(runs)==4
    vals=defaultdict(list)
    for run in runs:
        for route,f,k,b,g in score(run): vals[route].append((f,k,b,g))
    print('arm',arm,'routes: route n redraw center both other miss busyMean e/c medBusyResidual medControlResidual medGResidual perRunMedians')
    evt=[];ctrl=[];other=[];grid=[];deltas=[];counts=Counter()
    for route,t in vals.items():
        f,k=t[0][:2]
        assert all((a,b)==(f,k) for a,b,_,_ in t)
        busy={i:med(v[2][i] for v in t) for i in f}
        avg=mean(mean(v[2].values()) for v in t)
        good=[i for i in range(-44,44) if not f[i-1] and not f[i+1]]
        yes=[i for i in good if f[i]];no=[i for i in good if not f[i]]
        ev=[residual(busy,i) for i in yes]; co=[residual(busy,i) for i in no]
        evt+=ev;ctrl+=co
        other.extend(residual(busy,i) for i in yes if not k[i])
        grid.extend(residual(busy,i) for i in yes if k[i])
        g={i:med(v[3][i] for v in t) for i in f}
        contrib=Counter((f[i],k[i]) for i in f);counts.update(contrib)
        deltas.append(avg)
        print(route,len(f),sum(f.values()),sum(k.values()),contrib[1,1],contrib[1,0],contrib[0,1],round(avg,3),len(yes),len(no),
              label(ev),label(co),label([residual(g,i) for i in yes]),
              [label([residual(v[2],i) for i in yes]) for v in t])
    print('TOTAL mean busy',round(mean(deltas),4),'redraw/change',counts,'isolated',len(evt),label(evt),'control',len(ctrl),label(ctrl),
          'with grid move',len(grid),label(grid),'without',len(other),label(other))
    assert len(vals)==6
if __name__=='__main__':
    report('off')
    report('on')
