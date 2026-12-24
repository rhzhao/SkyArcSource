"""Independent cut/heat matched reductions of the device data. Never contact a device."""
from analyze import base,read,write,groups,typical,merge,timing,span
from matrix import labels, codes
from statistics import median

def long_flights():
    logs=[base.parent/'duo170'/'evidence'/run/'flight.csv' for run in ('full172','full172b')]
    short=base/'raw'/'172-A2'/'flight.csv'
    pool=[]
    for tag,files,subset in [('long-all',logs,False),('long-matched',logs,True),('short-matched',[short],True)]:
        bytime=[]
        for p in files:
            r=[q for q in read(p) if float(q['t'])>=0 and (q['city']=='1' if not subset else (int(q['id'])-1)%14 in (5,6))]
            for cut in groups(r,lambda q:q['id']).values():
                bytime.append((cut[0]['period'],timing(cut),span(q['thermal'] for q in cut)))
        for k in ['all','0','1','2','3']:
            res=[(t,h) for n,t,h in bytime if n==k or k=='all']
            assert all(t is not None for t,h in res)
            pool.append(dict(tag=tag,period=k,cuts=len(res),thermal=span(h for t,h in res),**merge([t for t,h in res])))
    write('city172.csv',pool)

def robust():
    variants=[]
    for mode,metric in [('stages','main_f_ms'),('timing','fps')]:
        pairs=[r for r in read(base/(mode+'-pairs.csv')) if r['matched']=='1']
        for heat in sorted({q['heat'] for q in pairs}):
            for key in labels:
                a=[q for q in pairs if q['id'] in ('07','21','35') and q['group']==key and q['heat']==heat]
                for constraint in ('all','drift_le10'):
                    x=[q for q in a if constraint=='all' or float(q['abs_A_drift_pct'])<=10]
                    if not x:continue
                    shots=groups(x,lambda q:q['id'])
                    def delta(q):return float(q['X_minus_A_'+metric])
                    v=[delta(q) for q in x]
                    paired=median(median(delta(q) for q in r) for r in shots.values())
                    rates=[100*delta(q)/float(q["A_"+metric]) for q in x]
                    variants.append(dict(mode=mode,metric=metric,arm=codes.get(key,key),thermal=heat,filter=constraint,
                                         ids=span(shots.keys()),n=len(v),improved=sum(z*(1 if mode=='timing' else -1)>0 for z in v),
                                         median_by_view=paired,min_block=min(v),max_block=max(v),abs_A_drift=median(abs(float(q['drift_A_'+metric])) for q in x),
                                         median_abs_delta=median(abs(z) for z in v),block_pct_median=median(rates),
                                         block_pct_min=min(rates),block_pct_max=max(rates)))
    write('sensitivity.csv',variants)
if __name__=='__main__':
    long_flights()
    robust()
