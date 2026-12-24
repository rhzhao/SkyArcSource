"""Recompute the 019 decision table. No device access and no input writes."""
from pathlib import Path
import csv, statistics as stat, json, os, hashlib, math
from collections import defaultdict
X=Path(os.environ['X'])
HERE=Path(__file__).resolve().parent
DEST=HERE/'results'
DEST.mkdir(exist_ok=True)
median=stat.median

def read(p):
    with p.open(newline='') as f:
        return list(csv.DictReader(f))

def write(p,rows):
    if not rows: return
    with p.open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]))
        w.writeheader()
        for row in rows:
            w.writerow({k:round(v,5) if isinstance(v,float) else v for k,v in row.items()})

def summarize():
    grouped=defaultdict(list)
    rows=[]
    pixels=[]
    stage_detail=[]
    runs=[]
    # A single run may repeat a leg. Quads are identified by first_step,
    # not by arm or leg. Data is never pooled across modes or heat levels.
    for path in sorted((X/'phone').iterdir()):
        if not (path/'run.json').exists():continue
        run=json.loads((path/'run.json').read_text())
        mode=run['mode']
        if mode not in ('photos','stages','flight','timing'):continue
        if not (path/('pixels.csv' if mode=='photos' else 'pairs.csv')).exists():continue
        frames=read(path/'data/flight.csv')
        assert len(frames)>0 and all(v['rt']==v['fx']==v['quality']=='1' and v['interrupted']=='0' for v in frames)
        runs.append(dict(batch=path.name,mode=mode,build=run['build'],arms=run['arms'],reverse=int(run['reverse']),
            ids=','.join(run['ids']),frames=len(frames),heat='/'.join(sorted({r['thermal'] for r in frames})),
            peak_MiB=max(int(r['allocated_bytes']) for r in frames)/2**20,
            max_encode_ms=max(float(r['encode_ms']) for r in frames),
            raw_sha256=hashlib.sha256((path/'data/flight.csv').read_bytes()).hexdigest()))
        if mode=='photos':
            groups=defaultdict(list)
            for r in read(path/'pixels.csv'):
                arm=r['arm']
                if arm=='A':arm='first_A' if r['file'].split('-')[1]=='00' else 'last_A'
                groups[arm].append(r)
            for arm,grp in sorted(groups.items()):
                worst=max(grp,key=lambda r:int(r['peak']))
                pixels.append(dict(batch=path.name,arm=arm,images=len(grp),
                    changed_frames=sum(int(r['changed'])>0 for r in grp),
                    changed=sum(int(r['changed']) for r in grp),gt8=sum(int(r['gt8']) for r in grp),
                    peak=worst['peak'],worst_file=worst['file'] if int(worst['peak']) else '',
                    x=worst['x'] if int(worst['peak']) else '',y=worst['y'] if int(worst['peak']) else ''))
            continue
        stage=mode=='stages'
        slots=read(path/'slots.csv')
        pairs=read(path/'pairs.csv')
        assert len(slots)==4*len(pairs)==len(run['ids'])*len(run['arms'])*4
        keys=('main_v_ms','main_f_ms','mirror_v_ms','mirror_f_ms','compose_f_ms') if stage else ('fps','p95','worst','stream_pct')
        extras=defaultdict(list)
        counters=set()
        if stage:
            for d in read(path/'data/stages.csv'):
                token=(int(d['id']),int(d['repeat']),d['stage'])
                assert token not in counters
                counters.add(token)
                if token[1]>=3:extras[token[0],token[2]].append(float(d['f_ms']))
        for j,r in enumerate(pairs):
            k=int(r['first_step'])
            assert j*4==k
            quad=slots[k:k+4]
            assert [s['slot'] for s in quad]==list('0123')
            order=''.join(s['variant'] for s in quad)
            arm=r['arm']
            assert order==r['order']==(arm+'AA'+arm if run['reverse'] else 'A'+arm*2+'A')
            assert all(s['id']==r['id'] and s['arm']==arm for s in quad)
            a,b=((1,2),(0,3)) if run['reverse'] else ((0,3),(1,2))
            reason=[]
            if r['heat'] not in ('0','1','2'):reason.append('heat')
            for col in ('A_drift','X_drift','A_mirror_drift','X_mirror_drift'):
                if col in r and not float(r[col])<10:reason.append(col)
            for key in keys:
                v=[float(s[key]) for s in quad]
                if not all(map(math.isfinite,v)):
                    reason.append(key)
                    continue
                for side,idx in (('A',a),('X',b)):
                    assert math.isclose(float(r[side+'_'+key]),stat.mean(v[t] for t in idx),abs_tol=1e-7)
            if not int(r['valid']) and not reason:reason.append('missing')
            assert bool(reason)==(r['valid']=='0')
            if stage:
                for name in ('Cloud volume','Condensation','Foliage sunlight','Articulated aircraft sunlight'):
                    g=[extras[n,name] for n in range(k,k+4)]
                    if not any(g):continue
                    vals=[median(v) if len(v)==run['samples']-3 else None for v in g]
                    means=[stat.mean(vals[t] for t in side) if all(vals[t]!=None for t in side) else None for side in (a,b)]
                    stage_detail.append(dict(batch=path.name,first=k,id=r['id'],arm=arm,heat=r['heat'],pass_name=name,
                        A_ms=means[0],X_ms=means[1],gain_ms=means[0]-means[1] if None not in means else None,
                        pair_valid=int(not reason)))
            else:
                # Sensitivity filter for streaming imbalance, in percentage
                # points. It never makes a drift-invalid group valid.
                if abs(float(r['delta_stream_pct']))>10:reason.append('stream_delta>10pp')
            entry=dict(group=mode,batch=path.name,first=k,id=r['id'],arm=arm,order=order,heat=r['heat'],
                original_valid=int(r['valid']),usable=int(not reason),reason=' '.join(reason),
                drift_A=float(r['A_drift']),drift_X=float(r['X_drift']),
                mirror_drift_A=r.get('A_mirror_drift',''),mirror_drift_X=r.get('X_mirror_drift',''),
                stream_delta_pp=r.get('delta_stream_pct',''),gain_pct=float(r['gain_pct']))
            for name in ('main_v_ms','main_f_ms','mirror_v_ms','mirror_f_ms','compose_f_ms','fps','p95','worst'):
                for field in ('A_','X_','gain_'):
                    entry[field+name]=None
                if name in keys:
                    entry['A_'+name]=float(r['A_'+name])
                    entry['X_'+name]=float(r['X_'+name])
                    entry['gain_'+name]=float(r['delta_'+name])*(1 if name in ('fps','worst') else -1)
            rows.append(entry)
            family=path.name.rstrip('0123456789')
            grouped[(family,r['id'],r['heat'],arm)].append(entry)
    summary=[]
    for (family,i,heat,arm),trials in sorted(grouped.items()):
        if arm=='A':continue
        key='fps' if trials[0]['group']!='stages' else 'main_f_ms'
        get=lambda r:r['gain_'+key]
        controls=[r for r in grouped.get((family,i,heat,'A'),[]) if r['usable']]
        good=[r for r in trials if r['usable']]
        noise=max([abs(get(r)) for r in controls],default=None)
        orders={r['order'] for r in good}
        status=[]
        if min(len(good),len(controls))<3:status.append('count')
        if len(orders)<2:status.append('order')
        if not all(get(r)>0 for r in good):status.append('sign')
        if noise is None or not good or median(map(get,good))<=noise:status.append('noise')
        if key=='fps' and good and controls:
            for name in ('gain_p95','gain_worst'):
                if median(r[name] for r in good)<-max(abs(r[name]) for r in controls):status.append(name)
        fields=dict(series=family,id=i,heat=heat,arm=arm,metric=key,n=len(good),total=len(trials),aa=len(controls),
                    orders='/'.join(sorted(orders)),aa_max=noise,screen=' '.join(status) or 'metric-only')
        for name in ('A_'+key,'X_'+key,'gain_'+key,'gain_pct','gain_mirror_f_ms','gain_main_v_ms',
                     'A_p95','X_p95','gain_p95','A_worst','X_worst','gain_worst'):
            v=[r[name] for r in good if r[name]!=None]
            fields[name.replace(key,'primary')]=median(v) if v else None
        fields['low']=min(map(get,good),default=None)
        fields['high']=max(map(get,good),default=None)
        summary.append(fields)
    write(DEST/'runs.csv',runs)
    write(DEST/'pixels.csv',pixels)
    write(DEST/'pairs.csv',rows)
    write(DEST/'extra.csv',stage_detail)
    write(DEST/'summary.csv',summary)
    return rows,summary

if __name__=='__main__':
    assert __debug__
    rows,summary=summarize()
    print(len(rows),'pairs',len(summary),'separate groups')
    for r in summary:
        if r['series']=='flight':
            print(' '.join(str(round(x,2) if type(x)==float else x) for x in
                [r[k] for k in 'id heat arm n total aa aa_max A_primary X_primary gain_primary gain_pct gain_p95 gain_worst screen'.split()]))
