"""Regenerate residential summaries from unmodified device exports, no device access."""
from pathlib import Path
from statistics import median,mean
import csv, json, sys

def rows(path):
    with path.open() as f:
        return list(csv.DictReader(f))

def write(path, records):
    if not records:return
    with path.open("w",newline="") as f:
        w=csv.DictWriter(f,fieldnames=records[0])
        w.writeheader()
        w.writerows(records)

def summary(p):
    # The prefix identifies the repeated 06 flights, not a fixed-camera timing mode.
    runs=[]
    for d in sorted(p.glob('short[0-9][1-4][AM]')):
        if not (d/'data/results.csv').exists():continue
        batch,slot,variant=d.name[5:]
        src=json.loads((d/'run.json').read_text())
        assert src['mode']=='city' and src['build']==178 and src['arms']==variant and src['ids']==['06']
        table=rows(d/'data/flight.csv')
        assert {r['variant'] for r in table}=={variant}
        assert all(float(r['gpu_end_s'])>float(r['gpu_start_s'])>0 and r['status']=='4' for r in table)
        assert all([int(r[k]) for k in 'quality rt fx w h out_w out_h low_power interrupted mist_test full_mirror'.split()]==[1,1,1,1536,1081,2853,2007,0,0,0,0] for r in table)
        shot,=[r for r in rows(d/'data/results.csv') if r['id']=='06']
        assert int(shot['missing'])==int(shot['bad_gpu'])==0
        ts=[float(r['present_s']) for r in table if float(r['t'])>=0]
        assert all(a<b for a,b in zip(ts,ts[1:])) and ts[0]>0
        assert abs(float(shot['fps'])-(len(ts)-1)/(ts[-1]-ts[0]))<.001
        entry=dict(batch=batch,slot=slot,variant=variant,heat='/'.join(sorted(set(r['thermal'] for r in table))))
        for k in 'fps p95 worst_1s gpu_med encode_p95 drawable_p95 peak_mib streaming_pct'.split():
            entry[k]=float(shot[k])
        runs.append(entry)
    write(p/'moving-slots.csv',runs)
    blocks=[]
    for b in sorted({r['batch'] for r in runs}):
        s=[r for r in runs if r['batch']==b]
        if len(s)<4:continue
        assert [r['slot'] for r in s]==list('1234')
        order=''.join(t['variant'] for t in s)
        assert order in ('AAAA','MAAM','AMMA')
        a,x=([s[0],s[3]],[s[1],s[2]])
        if order=='MAAM':a,x=x,a
        heats={r['heat'] for r in s}
        valid=len(heats)==1 and heats.issubset({'0','1','2'})
        line=dict(batch=b,order=order,heat='/'.join(sorted(heats)))
        for tag,group in [('A',a),('X',x)]:
            drift=100*abs(group[1]['fps']/group[0]['fps']-1)
            line[tag+'_drift']=round(drift,3)
            valid &= drift < 10
        for k in list(s[0])[4:]:
            av=mean(r[k] for r in a)
            xv=mean(r[k] for r in x)
            line['A_'+k]=round(av,4)
            line['X_'+k]=round(xv,4)
            line['delta_'+k]=round(xv-av,4)
        line['valid']=int(valid)
        blocks.append(line)
    write(p/'moving-pairs.csv',blocks)
    for r in blocks:
        print(*(r[k] for k in ('batch','order','heat','valid','A_fps','X_fps','delta_fps','delta_p95','delta_worst_1s')))
    for k in ['delta_fps','delta_p95','delta_worst_1s']:
        aa=[abs(r[k]) for r in blocks if r['order']=='AAAA' and r['valid']]
        m=[r[k] for r in blocks if r['order']!='AAAA' and r['valid']]
        if aa and m:print(k,'noise',len(aa),max(aa),'M',len(m),median(m))
    segments=[]
    for name in ['run1A','run2M','run3M','run4A']:
        for r in rows(p/name/'data/results.csv'):
            if r['id'].isdigit() or r['id']=='city':segments.append(dict(run=name,**r))
    write(p/'long.csv',segments)
    fixed=[]
    for name in ('pass1','pass2','confirm','confirmR'):
        fixed.extend(r for r in rows(p/name/'pairs.csv') if r['arm'] in ['M','A'])
    write(p/'fixed.csv',fixed)
    for shot in ('06','20','34','48'):
        print(shot,end=' ')
        for arm in ('A','M'):
            x=[float(r['delta_fps']) for r in fixed if r['id']==shot and r['valid']=='1' and r['arm']==arm]
            print(arm,len(x),*(round(n,3) for n in (min(x),median(x),max(x))),end=' ')
        print()

if __name__=='__main__': summary(Path(sys.argv[1]))
