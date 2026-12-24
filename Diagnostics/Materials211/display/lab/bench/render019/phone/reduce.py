"""Offline, counterbalanced pairs. Treat the entire slot's heat as the matching key."""
import csv,json,statistics as st,sys,math
from bisect import bisect_right
from pathlib import Path
from collections import defaultdict
from record import validate

def read(path):
    with path.open() as f:return list(csv.DictReader(f))

def write(path,rows):
    if not rows:return
    with path.open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)

def measure(path):
    validate(path)
    run=json.loads((path/'run.json').read_text())
    if run['mode'] not in ('stages','timing','flight'):
        raise ValueError('Use moving.py or report.py for flights')
    stage=run['mode']=='stages'
    blocks=defaultdict(list)
    counters=defaultdict(list)
    if stage:
        for x in read(path/'data/stages.csv'):
            if int(x['repeat'])>=3:
                counters[int(x['id']),x['stage']].append(x)
    for x in read(path/'data/flight.csv'):
        blocks[int(x['step'])].append(x)
    samples=[]
    pairs=[]
    for i,block in blocks.items():
        rows=[r for r in block if (int(r['rep'])>=3 if stage else float(r['segment_s'])>=(1.0 if run['mode']=='flight' else .45))]
        r=rows[0]
        sample=dict(batch=path.name,id=r['id'],arm=r['block'],slot=int(r['slot']),variant=r['variant'],
                    heat='/'.join(sorted(set(q['thermal'] for q in block))),kept=len(rows),
                    allocated_mib=max(float(q['allocated_bytes']) for q in rows)/1048576)
        if stage:
            for label,key in [('Survey and flight','main'),('Planar reflection','mirror'),('Composite','compose')]:
                data=counters[i,label]
                if key=='mirror' and not data and ((int(r['id'])-1)%14 in (8,9,10) or r['variant']=='M'):
                    data=[dict(v_ms=0., f_ms=0.)]*len(rows)
                for axis in ('v_ms','f_ms'):
                    sample[key+'_'+axis]=st.median(float(q[axis]) for q in data) if len(data)==len(rows) else math.nan
        else:
            ts=[float(r['present_s']) for r in rows]
            gaps=[1000*(b-a) for a,b in zip(ts,ts[1:])]
            ok=ts[0]>0 and ts[-1]-ts[0]>=1 and min(gaps)>0
            sample.update(stream_pct=100*st.mean(int(q['streaming']) for q in rows),fps=1000/st.mean(gaps) if ok else math.nan,
                          p95=sorted(gaps)[math.ceil(.95*len(gaps))-1] if ok else math.nan,
                          worst=min(bisect_right(ts,t+1)-i-1 for i,t in enumerate(ts) if t+1<=ts[-1]) if ok else math.nan)
        samples.append(sample)
        if i%4!=3:continue
        slots=samples[-4:]
        assert [q['slot'] for q in slots]==[0,1,2,3]
        a,b=[slots[0],slots[3]],slots[1:3]
        if run['reverse']:a,b=b,a
        heat={q['heat'] for q in slots}
        pair=dict(batch=path.name,id=r['id'],arm=r['block'],order=''.join(q['variant'] for q in slots),
                  heat='/'.join(sorted(heat)))
        main='main_f_ms' if stage else 'fps'
        valid=len(heat)==1 and heat.issubset({'0','1','2'})
        for name,values in [('A',a),('X',b)]:
            v,w=[q[main] for q in values]
            drift=100*abs(w-v)/v if v>0 else math.nan
            pair[name+'_drift']=drift
            valid &= drift<10
        # Main-fragment and mirror throughput can drift independently.
        # Require both to be stable before using any stage pair.
        if stage:
            for name,values in [('A',a),('X',b)]:
                v,w=[q['mirror_f_ms'] for q in values]
                drift=0 if w==v==0 else 100*abs(w-v)/v if v>0 else math.nan
                pair[name+'_mirror_drift']=drift
                valid &= drift<10
        for key in list(sample)[8:]:
            x,y=[st.mean(q[key] for q in z) for z in (a,b)]
            pair['A_'+key]=x
            pair['X_'+key]=y
            pair['delta_'+key]=y-x
            valid &= math.isfinite(x+y)
        pair['gain_pct']=(pair['delta_'+main]/pair['A_'+main])* (-100 if stage else 100)
        pair['valid']=int(valid)
        pair['first_step']=i-3
        pairs.append(pair)
        print(r['id'],r['block'],pair['heat'],int(valid),*(round(pair[k],2) for k in ('A_'+main,'X_'+main,'gain_pct','A_drift','X_drift')))
    write(path/'slots.csv',samples)
    write(path/'pairs.csv',pairs)
if __name__=='__main__':
    for file in sys.argv[1:]:measure(Path(file))
