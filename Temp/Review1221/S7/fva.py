import csv,statistics as st,sys,collections,json
from pathlib import Path
G=Path('/Volumes/SkyArcStorage/Deliveries/DuoGPU219')
def rd(p): return list(csv.DictReader(open(p,encoding='utf-8')))
def load(d):
    fl=rd(d/'flight.csv'); no=rd(d/'nora.csv')
    assert len(fl)==len(no)
    return [(float(x['t']),float(x['present_s']),float(x['gpu_start_s']),float(x['gpu_end_s']),int(y['uploads']),int(y['charged_bytes']),int(x['thermal'])) for x,y in zip(fl,no)]
def win(fs,lo,hi):
    a=[r for r in fs if lo<=r[0]<hi]
    p=[r[1] for r in a]
    g=sorted(b-c for b,c in zip(p[1:],p[:-1]))
    def q(x):
        i=(len(g)-1)*x; j=int(i); return (g[j]+(g[min(j+1,len(g)-1)]-g[j])*(i-j))*1000
    low=10**9
    for i,l in enumerate(p):
        if l+1>p[-1]+1e-9: break
        low=min(low,sum(1 for t in p[i+1:] if t<=l+1+1e-9))
    return dict(fps=(len(p)-1)/(p[-1]-p[0]),p99=q(.99),slow=low,gpu=st.median((r[3]-r[2])*1000 for r in a),up=sum(r[4] for r in a))
def metrics(d):
    fs=load(d)
    s=win(fs,1,21); f=win(fs,0,21); t=win(fs,7.37,9.60)
    return dict(fps1=s['fps'],p99_1=s['p99'],slow1=s['slow'],fps=f['fps'],p99=f['p99'],slow=f['slow'],town_fps=t['fps'],town_gpu=t['gpu'],town_up=t['up'],heat=''.join(map(str,sorted({r[6] for r in fs}))))
rows=[]
runs=rd(G/'runs.csv')
for r in runs:
    if r['build']=='221' and r['usable_block']=='True' :
        rows.append(dict(src='221',block=r['block'],p=r['p'],q=r['q'],stage=r['stage'],cand=r['candidate'],arm=r['arm'],slot=int(r['slot']),run=r['run'],**metrics(G/r['frames_path'])))
B=Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/227/OldTown/runs')
for i,(n,arm) in enumerate([('r3-1A','A'),('r3-2F','F'),('r3-3F','F'),('r3-4A','A')],1):
    rows.append(dict(src='225/227',block='r3',p='0',q='1',stage='flight',cand='F',arm=arm,slot=i,run=n,**metrics(B/n/'data')))
B=Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/runs')
for i,(n,arm) in enumerate([('five4-1-F','F'),('five4-2-A','A'),('five4-3-A','A'),('five4-4-F','F')],1):
    rows.append(dict(src='229',block='five4',p='0',q='1',stage='flight',cand='F',arm=arm,slot=i,run=n,**metrics(B/n/'data')))
w=csv.DictWriter(open('/Volumes/SkyArcStorage/Temp/Review1221/S7/fva_runs.csv','w'),rows[0].keys()); w.writeheader(); w.writerows(rows)
K=['fps1','fps','town_fps','town_gpu','p99_1','p99','slow1','slow']
groups=collections.defaultdict(list)
for r in rows: groups[(r['src'],r['block'],r['p'],r['q'])].append(r)
print('src block p q arms n heat', *K, 'town_up')
for k,g in sorted(groups.items()):
    arms=sorted({x['arm'] for x in g})
    if 'F' not in arms: continue
    g.sort(key=lambda x:x['slot'])
    A=[x for x in g if x['arm']=='A']; F=[x for x in g if x['arm']=='F']
    out=[]
    for m in K:
        a=st.fmean(x[m] for x in A); f=st.fmean(x[m] for x in F); out.append(f'{a:.3f}>{f:.3f}({f-a:+.3f})')
    print(*k, ''.join(x['arm'] if x['arm']!='F' else 'F' for x in g), len(g), ''.join(sorted({x['heat'] for x in g})), *out, [x['town_up'] for x in g])
def pooled(sel,label):
    A=[x for x in rows if sel(x) and x['arm']=='A']; F=[x for x in rows if sel(x) and x['arm']=='F']
    print(label,len(A),len(F),*[f"{m}:{st.fmean(x[m] for x in A):.3f}>{st.fmean(x[m] for x in F):.3f}" for m in K])
conf=['balF1','balF2','balF1r']
pooled(lambda x:x['block'] in ['balF1','balF2'],'221 day confirm')
pooled(lambda x:x['block'] in conf,'221 day bal 3 blocks')
pooled(lambda x:x['block'] in ['fDr','fDreverse'],'221 dusk deepen')
print('--- all arms in 221 blocks containing candidate A (same-code)')
for k,g in sorted(groups.items()):
    if k[0]=='221' and g[0]['cand']=='A':
        g.sort(key=lambda x:x['slot'])
        A=[x for x in g if x['slot'] in (1,4)]; Bm=[x for x in g if x['slot'] in (2,3)]
        print(k, *[f"{m}:{st.fmean(x[m] for x in Bm)-st.fmean(x[m] for x in A):+.3f}" for m in K], ''.join(sorted({x['heat'] for x in g})))
