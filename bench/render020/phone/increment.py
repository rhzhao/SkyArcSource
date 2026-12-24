"""Incremental performance of a patch beyond the requested shipping specialization.
Only compare normalized effects when both candidates and the A/A in this run,
view and heat level are valid. This is a difference of paired differences, not
a direct adjacent head-to-head. Extra rounds are never silently pooled.
"""
import csv,sys
from pathlib import Path
from statistics import median
from collections import defaultdict
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from measure import require,write

def incremental(src,dst):
    with (src/'pairs.csv').open() as f:rows=list(csv.DictReader(f))
    groups=defaultdict(dict)
    for r in rows:
        key=tuple(r[k] for k in ('batch','id','mode','window'))
        require(r['arm'] not in groups[key], key)
        groups[key][r['arm']]=r
    tests=[('D','S'),('D','P'),('D','K'),('N','X'),('B','F'),('7','D'),('8','D'),('I','U'),('W','R')]
    pairs=[]
    fields=['fps','worst','p95','main_f_ms','mirror_f_ms','stream_pct','allocated_mib']
    for group,variants in groups.items():
        for ref,trial in tests:
            if any(k not in variants for k in ('A',ref,trial)):continue
            a,x,y=(variants[k] for k in ('A',ref,trial))
            require(len({r['metric'] for r in (a,x,y)})==1,'metric')
            require(len({r['reverse'] for r in (a,x,y)})==1,'order')
            tag={k:a[k] for k in ('series','mode','window','id','heat','reverse','batch')}
            tag.update(reference=ref,candidate=trial)
            why=[r['arm']+' '+r['reason'] for r in (a,x,y) if r['usable']!='1']
            if len({r['heat'] for r in (a,x,y)})!=1: why.append('heat')
            if any(abs(float(r.get('X_stream_pct') or 0)-float(y.get('X_stream_pct') or 0))>10 for r in [x]):why.append('load')
            duration=a['metric']
            if all(r.get('A_'+duration) for r in (x,y)):
                if abs(float(x['A_'+duration])/float(y['A_'+duration])-1)>=.10:why.append('local baseline drift')
            else:why.append('no local baseline')
            tag.update(usable=int(not why),reason=', '.join(why))
            if not why:
                tag['aa_ms']=abs(float(a['gain_'+duration]))
                tag['earlier']=int(int(y['first_step'])<int(x['first_step']))
                tag['ms']=float(y['gain_'+duration])-float(x['gain_'+duration])
                tag['pct']=float(y['gain_pct'])-float(x['gain_pct'])
                for key in fields:
                    if x.get('gain_'+key) and y.get('gain_'+key):
                        tag[key]=float(y['gain_'+key])-float(x['gain_'+key])
            pairs.append(tag)
    collected=defaultdict(list)
    for r in pairs:
        key=tuple(r[k] for k in ('series','mode','window','id','heat','reference','candidate'))
        collected[key].append(r)
    summary=[]
    for group,block in sorted(collected.items()):
        live=[r for r in block if r['usable']]
        k=dict(zip(('series','mode','window','id','heat','reference','candidate'),group))
        k.update(total=len(block),n=len(live),reverse=sum(int(r['reverse']) for r in live),earlier=sum(r['earlier'] for r in live))
        if live:
            k.update(aa_max=max(r['aa_ms'] for r in live),positive=sum(r['ms']>0 for r in live))
            for label in ['ms','pct',*fields]:
                if all(label in r for r in live):k[label]=median(r[label] for r in live)
        summary.append(k)
    if pairs:write(dst,{'increment':summary,'matches':pairs})
    print(src,'matched',sum(r['usable'] for r in pairs),'/',len(pairs),'groups',len(summary))
if __name__=='__main__':incremental(*map(Path,sys.argv[1:]))
