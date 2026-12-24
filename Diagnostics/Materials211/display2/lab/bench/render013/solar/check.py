"""Offline gate for solar experiments. Never pool thermal classes or count a cut."""
import csv, json, statistics as st, sys
from pathlib import Path
from collections import defaultdict
from reduce import read,write
from record import validate


def timing(root):
    runs=sorted(root.glob('hot*/pairs.csv'))
    pairs=defaultdict(list)
    for f in runs:
        validate(f.parent)
        for x in read(f):
            if x['valid']=='1':
                pairs[x['heat'],x['id'],x['arm']].append(float(x['delta_fps']))
    summary=[]
    for (heat,shot,arm),vals in sorted(pairs.items()):
        noise=pairs.get((heat,shot,'A'),[])
        bound=max(map(abs,noise),default=0.)
        ok=len(noise)>=3 and len(vals)>=3 and min(vals)>0 and st.median(vals)>bound
        summary.append(dict(heat=heat,id=shot,arm=arm,n=len(vals),controls=len(noise),
            median=round(st.median(vals),4),minimum=round(min(vals),4),maximum=round(max(vals),4),
            max_noise=round(bound,4) if noise else '',fixed_only=(int(ok) if arm!='A' else '')))
    write(root/'fixed.csv',summary)


def images(root):
    rows=[]
    for v in ('181','182'):
        path=root/('pics'+v)
        validate(path)
        run=json.loads((path/'run.json').read_text())
        changes=read(path/'motion.csv')
        assert len(changes)==(len(run['arms'])-2)*len(run['ids'])*run['series']
        for arm in run['arms'][2:]:
            group=[r for r in changes if r['file'].split('-')[2]==arm]
            assert len(group)==run['series']*len(run['ids'])
            assert all(r['against']==r['file'][:3]+'01-A-'+r['file'][8:] for r in group)
            rows.append(dict(build=v,arm=arm,samples=len(group),
                differing=sum(int(r['changed'])>0 for r in group),
                pixels=sum(int(r['changed']) for r in group),
                gt8=sum(int(r['gt8']) for r in group),
                peak=max(int(r['max']) for r in group)))
    write(root/'images.csv',rows)


def flight(root):
    out=[]
    for order in sorted(root.glob('flight*-????')):
        arms=order.name.split('-')[-1]
        assert arms==arms[::-1] and 'A' in arms
        samples=[]
        heat=set()
        shot=None
        for j,arm in enumerate(arms):
            f=order/str(j)
            d=json.loads((f/'run.json').read_text())
            if shot is None: shot,=d['ids']
            assert shot in ('06','07')
            assert (d['build'],d['mode'],d['ids'],d['arms'],d['burst'])==(182,'city',[shot],arm,False)
            frames=read(f/'data/flight.csv')
            assert all(x['variant']==arm and x['id']==shot for x in frames)
            heat.update(x['thermal'] for x in frames)
            r,=[x for x in read(f/'data/results.csv') if x['id']==shot]
            assert int(r['bad_gpu'])==0 and int(r['missing'])==0
            samples.append(r)
        base,alt=(0,3),(1,2)
        if arms[0]!='A': base,alt=alt,base
        row=dict(name=order.name,id=shot,heat='/'.join(sorted(heat)),order=arms)
        valid=len(heat)==1 and heat.issubset({'0','1','2'})
        for metric in ('fps','p95','worst_1s','streaming_pct'):
            for tag,slots in [('A',base),('X',alt)]:
                x,y=[float(samples[k][metric]) for k in slots]
                if metric=='fps':
                    drift=abs(y/x-1)*100
                    row[tag+'_drift']=round(drift,3)
                    valid &= drift<10
                row[tag+'_'+metric]=round((x+y)/2,4)
            row['delta_'+metric]=round(row['X_'+metric]-row['A_'+metric],4)
        row['valid']=int(valid)
        out.append(row)
    write(root/'flights.csv',out)


if __name__=='__main__':
    root=Path(sys.argv[1])
    images(root)
    timing(root)
    flight(root)
