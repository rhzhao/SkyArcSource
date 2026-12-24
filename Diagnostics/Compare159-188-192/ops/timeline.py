"""Pick one measured repeat per pose whose recorded span is closest to the within-pose median."""
from pathlib import Path
from statistics import median
import csv,json,os,itertools,collections
B=Path(os.environ['DEL']);parent=B/'data';D=Path(os.environ['D'])
def read(p):
    with p.open() as f:return list(csv.DictReader(f))
def save(p,data):
    with p.open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(data[0]));w.writeheader();w.writerows(data)
def overlap(a,b):return max(0.,min(a[1],b[1])-max(a[0],b[0]))
def unpack(data):
    return {x['stage']:[float(x[k]) for k in ('v_start_ms','v_ms','f_start_ms','f_ms')] for x in data}
def total(s):
    return max(max(v[0]+v[1],v[2]+v[3]) for v in s.values())-min(min(v[0],v[2]) for v in s.values())
def common(s):
    # Interval union in stage timestamps; not an ALU occupancy estimate.
    edges=[]
    for vs,vl,fs,fl in s.values():
        edges.extend([(vs,1,0),(vs+vl,-1,0),(fs,0,1),(fs+fl,0,-1)])
    a=b=0;pv=0.;duo=dv=df=0.
    for t,x,y in sorted(edges):
        if a and b:duo+=t-pv
        if a:dv+=t-pv
        if b:df+=t-pv
        pv=t;a+=x;b+=y
    return duo,dv,df
def timelines():
    output=[];spans=[]
    for label in ('','matched-','closing-'):
        if not (parent/(label+'runs.csv')).exists() or not (parent/(label+'passes.csv')).exists():continue
        mp={r['stage']:r['key'] for r in read(parent/(label+'passes.csv'))}
        for r in read(parent/(label+'runs.csv')):
            if r['capture']!='stages':continue
            v=r['build'];m=r['mode'];folder=Path(r['raw']).parent
            trace=read(folder/'stages.csv')
            for n,iter_ in itertools.groupby(trace,key=lambda i:i['id']):
                by={int(rep):unpack(list(series)) for rep,series in itertools.groupby(iter_,key=lambda x:x['repeat'])}
                assert list(by)==list(range(1,9))
                assert all(list(series)==list(by[1]) for series in by.values())
                times=[total(series) for series in by.values()];me=median(times)
                rep=1+min(range(8),key=lambda i:abs(times[i]-me))
                one=by[rep]
                sim,vphase,fphase=common(one)
                slots=dict(build=v,mode=m,run=r['run'],id=n,representative=rep,span_ms=round(total(one),5),median_span_ms=round(me,5))
                spans.append(dict(**slots,v_covered_ms=round(vphase,5),f_covered_ms=round(fphase,5),both_ms=round(sim,5)))
                for name,j in one.items():
                    assert mp[name]!='other'
                    output.append(dict(**slots,stage=name,key=mp[name],v_start=j[0],v_ms=j[1],f_start=j[2],f_ms=j[3]))
    save(parent/'timeline.csv',output);save(parent/'intervals.csv',spans)
    print(len(spans),'sample windows,',len(output),'timed passes')
if __name__=='__main__':timelines()
