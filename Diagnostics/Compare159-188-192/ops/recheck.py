import csv,hashlib,math,os,sys,json
from pathlib import Path
from statistics import median
from collections import defaultdict
D=Path(os.environ['D']);dest=Path(os.environ['DEL'])/'data'
def read(p):
 with p.open() as f:return list(csv.DictReader(f))
def write(n,items):
 if not items:return
 with (dest/(n+'.csv')).open('w',newline='') as f:
    w=csv.DictWriter(f,fieldnames=list(items[0])); w.writeheader(); w.writerows(items)
def check():
 runs=[]
 for name in ('runs','closing-runs','matched-runs'):
    f=dest/(name+'.csv')
    if f.exists():runs.extend(read(f))
 seen=set();quality=[];stages=[];timing=[];issues=[]
 for r in runs:
    v,m,kind=r['build'],r['mode'],r['capture']
    src=Path(r['raw'])
    assert r['hash']==hashlib.sha256(src.read_bytes()).hexdigest()
    assert (v,m,r['run'],kind) not in seen
    seen.add((v,m,r['run'],kind))
    if kind=='stages':stages.append((v,m,r['run'],src))
    if kind=='timing':timing.append((v,m,r['run'],src))
 if '192' in [v for v,m,l,p in stages if l=='hot']:
    for m in ('native','balanced'):stages.append(('192',m,'run1',D/'raw/192'/m/'run1/stages/data/flight.csv'))
 anchor=read(D/'raw/192/native/run1/photos/data/flight.csv')
 fields='scene t x y z bank yaw pitch speed mach'.split()
 for v,m,l,p in stages:
    a=read(p)
    assert len(a)==504
    assert all(not int(x['streaming']) and all(x[k]==anchor[int(x['id'])-1][k] for k in fields) for x in a)
    rr=read(p.parent/'stages.csv'); by=defaultdict(list)
    for r in rr:by[r['id'],r['repeat']].append(r)
    assert len(by)==448
    for i in [f'{n:02d}' for n in range(1,57)]:
        durations=[]; main=[]; mir=[]; n=[]
        for j in range(1,9):
            bars=by[(i,str(j))]; n.append(len(bars))
            durations.append(max(max(float(t['v_start_ms'])+float(t['v_ms']),float(t['f_start_ms'])+float(t['f_ms'])) for t in bars)-min(min(float(t['v_start_ms']),float(t['f_start_ms'])) for t in bars))
            for t in bars:
                pair=(float(t['v_ms']),float(t['f_ms']))
                if t['stage'] in ['Survey and flight','coast']:main.append(pair)
                if t['stage'].lower()=='planar reflection':mir.append(pair)
        heat=[int(x['thermal']) for x in a if x['id']==i]
        assert len(main)==8 and len(mir) in (0,8) and len(set(n))==1
        def col(phase,k):return round(median([p[k] for p in phase]),6) if phase else ''
        quality.append(dict(build=v,mode=m,run=l,id=i,thermal_min=min(heat),thermal_max=max(heat),measurements=sum(n),span=round(median(durations),6),main_v=col(main,0),main_f=col(main,1),mirror_v=col(mir,0),mirror_f=col(mir,1)))
 write('counter-check',quality)
 for folder in sorted((D/'raw').glob('*/*/*/timing')):
    if not (folder/'data/flight.csv').is_file() or (folder/'valid.json').exists():continue
    v,m,l=folder.relative_to(D/'raw').parts[:3]
    rs=read(folder/'data/flight.csv');prev=0
    for r in rs:
        if float(r['t'])<0:continue
        tt=float(r['present_s'])
        if tt<=prev:issues.append(dict(build=v,mode=m,run=l,id=r['id'],t=r['t'],present_s=r['present_s'],gpu_end_s=r['gpu_end_s'],status=r['status'],thermal=r['thermal'],reason='missing' if tt<=0 else 'nonmonotonic'))
        prev=max(tt,prev)
 write('excluded',issues)
 print('counter',len(quality),'invalid timing stamps',len(issues))
 for label in ['run1','hot','closing']:
    for m in ['native','balanced']:
        x=[r for r in quality if r['run']==label and r['mode']==m and r['build']=='192']
        if x:print('192',m,label,round(median([r['span'] for r in x]),3),min(r['thermal_min'] for r in x),max(r['thermal_max'] for r in x))
 dt=read(dest/'timing-qc.csv')
 for v,m,l,p in timing:
    r=[r for r in read(p) if float(r['t'])>=0]
    assert len(r)==next(int(x['rows']) for x in dt if (x['build'],x['mode'],x['run'],x['scope'])==(v,m,l,'measured'))
    assert all(float(t['present_s'])>0 and float(t['gpu_end_s'])>float(t['gpu_start_s'])>0 for t in r)
    assert all(float(b['present_s'])>float(a['present_s']) for a,b in zip(r,r[1:]))
 if '--final' in sys.argv:
    assert len(timing)==8 and len(quality)==11*56
    assert all(r['reason']=='missing' for r in issues)
    from collections import Counter
    assert Counter((r['build'],r['run']) for r in issues)=={('159','full'):5,('159','full2'):3,('192','closing'):10}
if __name__=='__main__':check()
