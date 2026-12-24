"""Pure offline reducer. No GPU/device access. Retain invalid blocks with flags."""
from pathlib import Path
import csv,json,sys,math,statistics as stat
from collections import defaultdict,Counter
from bisect import bisect_right
from record import validate
import shutil
from hashlib import sha256
base=Path(__file__).resolve().parents[1]
raw=base/'raw'
cams=('06','07','21','35','41','49')
def read(f):
    with f.open() as stream:return list(csv.DictReader(stream))
def write(name,rows):
    if not rows:return
    with (base/name).open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=rows[0].keys())
        w.writeheader()
        for row in rows:w.writerow({k:round(v,5) if type(v)==float else v for k,v in row.items()})
def groups(rows,f):
    res=defaultdict(list)
    for row in rows:res[f(row)].append(row)
    return res
def pct(x,p):
    return sorted(x)[math.ceil(len(x)*p)-1]
def typical(x):
    return stat.median(list(x))
def span(rows):
    return '/'.join(sorted({v for x in rows for v in str(x).split('/')}))
def archive(path):
    run=json.loads((path/'run.json').read_text())
    validate(path)
    out=raw/path.name
    out.mkdir(exist_ok=True)
    for f in [path/'run.json',*(path/'data').glob('*.csv')]:
        dest=out/f.name
        if dest.exists():
            assert f.read_bytes()==dest.read_bytes(),(path,'immutable evidence conflict')
        else:
            shutil.copyfile(f,dest)
    keep=('ISO ','Duo ','A1 RT','SkyArc Apple','SkyArc A1','Metal [')
    (out/'progress.txt').write_text('\n'.join(x for x in (path/'launch.log').read_text().splitlines() if x.startswith(keep))+'\n')
    if run['mode']=='photos':
        dest=base/'images'/path.name
        dest.mkdir(parents=True,exist_ok=True)
        for image in sorted((path/'data').glob('*.png')):
            p=dest/image.name
            if not p.exists():shutil.copyfile(image,p)
            assert sha256(image.read_bytes()).digest()==sha256(p.read_bytes()).digest()
    return out

def timing(rows):
    ts=[float(x['present_s']) for x in rows]
    gaps=[(b-a)*1e3 for a,b in zip(ts,ts[1:])]
    good=bool(gaps) and ts[0]>0 and all(g>0 for g in gaps) and ts[-1]-ts[0]>=1.
    if not good:return None
    worst=min(bisect_right(ts,t+1.)-i-1 for i,t in enumerate(ts) if t+1<=ts[-1])
    return gaps,worst
def merge(records):
    intervals=[x for gaps,w in records for x in gaps]
    return dict(fps=len(intervals)*1e3/sum(intervals),p95_ms=pct(intervals,.95),worst_1s=min(w for _,w in records),intervals=len(intervals),elapsed_s=sum(intervals)*.001)

def extract(path):
    run=json.loads((path/'run.json').read_text())
    stage=run['mode']=='stages'
    timing_mode=run['mode']=='timing'
    if not(stage or timing_mode):return [],[]
    rows=read(path/'flight.csv')
    index={}
    if stage:
        for r in read(path/'stages.csv'):
            k=int(r['id']),int(r['repeat']),r['stage']
            assert k not in index
            index[k]=r
    records={}
    steps=[]
    for step,items in groups(rows,lambda r:int(r['step'])).items():
        r=items[0]
        h=[q for q in items if (int(q['rep'])>=3 if stage else float(q['segment_s'])>=.45)]
        if not h: raise RuntimeError((path,step,'no observations after warmup'))
        assert all(q['streaming']=='0' for q in h)
        data=dict(run=path.name,mode=run['mode'],id=r['id'],scene=r['scene'],group=r['block'],step=step,slot=int(r['slot']),variant=r['variant'],heat=span(q['thermal'] for q in h),
                  full_slot_heat=span(q['thermal'] for q in items),
                  kept=len(h),total=len(items),active_mib=max(int(q['allocated_bytes']) for q in h)/1048576,
                  gpu_ms=typical((float(q['gpu_end_s'])-float(q['gpu_start_s']))*1e3 for q in h))
        if stage:
            for label,tag in [('Survey and flight','main'),('Planar reflection','mirror'),('Composite','composite'),('Cloud volume','cloud')]:
                counter=[index.get((step,int(q['rep']),label)) for q in h]
                for col in ('v_ms','f_ms'):
                    vals=[float(row[col]) for row in counter if row]
                    data[tag+'_'+col]=typical(vals) if vals else float('nan')
                    if len(vals)!=len(h) or not all(math.isfinite(t) and t>=0 for t in vals):data['kept']=0
        else:
            result=timing(h)
            if result:
                records[step]=result
                data.update(merge([result]))
            else:
                data['kept']=0
                data.update({k:float('nan') for k in ('fps','p95_ms','worst_1s','intervals','elapsed_s')})
            data['encode_p95_ms']=pct([float(q['encode_ms']) for q in h],.95)
            data['drawable_p95_ms']=pct([float(q['drawable_ms']) for q in h],.95)
            data['skips']=sum(int(q['skips']) for q in h)
        steps.append(data)
    blocks=[]
    for (shot,group),four in groups(steps,lambda r:(r['id'],r['group'])).items():
        assert len(four)==4 and [x['slot'] for x in four]==list(range(4))
        assert ''.join(x['variant'] for x in four)=='A'+group*2+'A'
        heat=span(x['heat'] for x in four)
        valid=all(x['kept'] for x in four) and heat in ('0','1','2')
        pair=dict(run=path.name,mode=run['mode'],id=shot,group=group,heat=heat,matched=int(valid),full_slot_heat=span(x['full_slot_heat'] for x in four),samples=sum(x['kept'] for x in four))
        keys=['main_f_ms','main_v_ms','mirror_f_ms','mirror_v_ms','gpu_ms','cloud_f_ms','composite_f_ms'] if stage else ['fps','p95_ms','worst_1s','gpu_ms','encode_p95_ms','drawable_p95_ms']
        a=[four[0],four[3]]
        x=four[1:3]
        for k in keys:
            def stat_for(rows):
                if timing_mode and k in ('fps','p95_ms','worst_1s') and all(q['step'] in records for q in rows):
                    return merge([records[z['step']] for z in rows])[k]
                return stat.mean(q[k] for q in rows)
            q=stat_for(a);v=stat_for(x)
            pair['A_'+k]=q
            pair['X_'+k]=v
            pair['X_minus_A_'+k]=v-q
            pair['drift_A_'+k]=a[-1][k]-a[0][k]
            pair['drift_X_'+k]=x[-1][k]-x[0][k]
        key='main_f_ms' if stage else 'fps'
        # Report drift separately from acceptance; do not drop large valid differences.
        ref=pair['A_'+key]
        pair['abs_A_drift_pct']=100*abs(pair['drift_A_'+key])/ref if ref>0 else float('nan')
        pair['abs_X_drift_pct']=100*abs(pair['drift_X_'+key])/pair['X_'+key] if pair['X_'+key]>0 else float('nan')
        blocks.append(pair)
    return steps,blocks

def historical():
    duo=base.parent/'duo170'
    pooled=[]
    for tag,d in [('long-1',duo/'evidence/full172'),('long-2',duo/'evidence/full172b'),('short',raw/'172-A2'),('vista',raw/'172-A3')]:
        allrows=[r for r in read(d/'flight.csv') if float(r['t'])>=0]
        for location in (*cams,'urban','residential+towers'):
            for period in ['all','0','1','2','3']:
                if period!='all' and location in cams:continue
                rows=[r for r in allrows if (period=='all' or r['period']==period) and
                      ((location=='urban' and r['city']=='1' and tag.startswith('long')) or
                       (location=='residential+towers' and (int(r['id'])-1)%14 in (5,6)) or r['id']==location)]
                if not rows:continue
                cuts=groups(rows,lambda r:r['id'])
                results=[timing(part) for part in cuts.values()]
                assert all(results)
                pooled.append(dict(run=tag,id=location,period=period,heat=span(r['thermal'] for r in rows),**merge(results),
                           stream_pct=100*stat.mean(float(r['streaming']) for r in rows),
                           encode_p95_ms=pct([float(r['encode_ms']) for r in rows],.95),
                           drawable_p95_ms=pct([float(r['drawable_ms']) for r in rows],.95)))
    write('flight172.csv',pooled)
    table=[]
    for tag,d in [('earlier',duo/'evidence/stages172'),('fresh',raw/'172-A1')]+[(f'control{i}',raw/f'172-control{i}') for i in range(4)]:
        batch=groups(read(d/'flight.csv'),lambda r:r['id'])
        counters=groups(read(d/'summary.csv'),lambda r:r['id'])
        for shot in cams:
            r=batch[shot]
            line=dict(run=tag,id=shot,heat=span(i['thermal'] for i in r),rt=r[0]['rt'])
            passes={s['stage']:s for s in counters[shot]}
            for phase,prefix in [('Survey and flight','main'),('Planar reflection','mirror'),('Composite','final')]:
                for key in ['vertex_ms','fragment_ms']:line[prefix+'_'+key]=float(passes[phase][key])
            line['gpu_ms']=typical(1e3*(float(z['gpu_end_s'])-float(z['gpu_start_s'])) for z in r[1:])
            table.append(line)
    write('control172.csv',table)

def main():
    if len(sys.argv)>1:
        for arg in sys.argv[1:]:archive(Path(arg))
    historical()
    steps=[];blocks=[]
    for cfg in sorted(raw.glob('*/run.json')):
        if json.loads(cfg.read_text())['build']!=173:continue
        ss,bb=extract(cfg.parent);steps.extend(ss);blocks.extend(bb)
    def key(r):return (r['id'],r['group'],r['run'])
    for mode in ['stages','timing']:
        paired=sorted([r for r in blocks if r['mode']==mode],key=key)
        write(mode+'-slots.csv',[r for r in steps if r['mode']==mode])
        write(mode+'-pairs.csv',paired)
        valid=[r for r in paired if r['matched']]
        print(mode,'ABBA',len(valid),'of',len(paired),'thermal',Counter(r['heat'] for r in valid))
        print('unmatched',[(r['run'],r['id'],r['group'],r['heat']) for r in paired if not r['matched']])
        table=[]
        for (group,heat),rs in sorted(groups(valid,lambda r:(r['group'],r['heat'])).items()):
            for label,ids in [('sunlit',['07','21','35']),('residential',['06']),('night',['49']),('vista',['41'])]:
                a=[r for r in rs if r['id'] in ids]
                if not a:continue
                row=dict(group=group,heat=heat,views=label,shots=span(r['id'] for r in a),blocks=len(a))
                for k in (['main_f_ms','main_v_ms','mirror_f_ms','mirror_v_ms','gpu_ms'] if mode=='stages' else ['fps','p95_ms','worst_1s']):
                    vals=[r['X_minus_A_'+k] for r in a]
                    row['med_diff_'+k]=typical(vals)
                    row['lo_diff_'+k]=min(vals)
                    row['hi_diff_'+k]=max(vals)
                    row['med_abs_drift_'+k]=typical(abs(r['drift_A_'+k]) for r in a)
                table.append(row)
        write(mode+'-groups.csv',table)
if __name__=='__main__':main()
