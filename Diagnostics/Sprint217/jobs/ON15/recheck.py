import csv,json,hashlib,sys,math,statistics as st
from pathlib import Path
from bisect import bisect_right
D=Path(sys.argv[1]); H=Path(sys.argv[2])
plan=json.loads((D/'Plan.json').read_text()); W=plan['window_sec']
runs=list(csv.DictReader((D/'runs.csv').open()))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
print('PlanMtime',(D/'Plan.json').stat().st_mtime,'first start',runs[0]['start'])
for n,r in enumerate(runs):
  if n: print('rest',r['block'],r['slot'],round(float(r['start'])-float(runs[n-1]['end']),1),'planned',r['planned_pause'])
out=[]
for r in runs:
  f=D/r['name']
  same=all(sha(f/x)==sha(H/'Raw'/r['name']/x) for x in ('data/flight.csv','data/nora.csv','run.json','metrics.json'))
  fl=list(csv.DictReader((f/'data/flight.csv').open())); no=list(csv.DictReader((f/'data/nora.csv').open()))
  lead=[a for a in fl if float(a['t'])<0]
  leadheat=sorted({a['thermal'] for a in lead})
  fr=[]
  for a,b in zip(fl,no):
    t=float(a['t'])
    if t<0: continue
    fr.append(dict(t=t,id=a['id'],p=float(a['present_s']),e=float(a['gpu_end_s']),s=float(a['gpu_start_s']),heat=int(a['thermal']),up=int(b['uploads']),enc=float(a['encode_ms']),wait=float(a['drawable_ms']),cpu=float(a['cpu_ms'])))
  for i in range(1,len(fr)): fr[i]['dt']=(fr[i]['p']-fr[i-1]['p'])*1e3; fr[i]['ge']=(fr[i]['e']-fr[i-1]['e'])*1e3
  heatchg=[(round(fr[i]['t'],3),fr[i-1]['heat'],fr[i]['heat']) for i in range(1,len(fr)) if fr[i]['heat']!=fr[i-1]['heat']]
  ps=[x['p'] for x in fr]
  cnt=[(bisect_right(ps,p+1.0)-i-1,i) for i,p in enumerate(ps) if p+1.0<=ps[-1]]
  mn=min(c for c,_ in cnt); ties=[fr[i]['t'] for c,i in cnt if c==mn]
  secstart={}
  for x in fr: secstart.setdefault(x['id'],x['t'])
  def win(sel,both):
    d=[fr[i]['dt'] for i in range(1,len(fr)) if sel(fr[i]['t']) and (not both or sel(fr[i-1]['t']))]
    d.sort(); n=len(d)
    if not n: return None
    lin=lambda q: d[0] if n==1 else (lambda k:(d[int(math.floor(k))]+(d[min(n-1,int(math.floor(k))+1)]-d[int(math.floor(k))])*(k-math.floor(k))))((n-1)*q)
    return dict(n=n,mean=round(st.mean(d),3),med=round(st.median(d),3),p95nr=round(d[math.ceil(n*.95)-1],3),p99nr=round(d[math.ceil(n*.99)-1],3),p95lin=round(lin(.95),3),max=round(d[-1],3))
  rec=dict(block=int(r['block']),pos=int(r['slot']),period=int(r['period']),run=r['name'][-6:],rawsame=same,leadheat=leadheat,heatchg=heatchg,worst_n=mn,worst_ties=(round(min(ties),3),round(max(ties),3),len(ties)),tmax=round(fr[-1]['t'],3),sec=secstart)
  for k,(l,h) in enumerate(W):
    rec[f'W{k+1}e']=win(lambda t:l<=t<h,False); rec[f'W{k+1}b']=win(lambda t:l<=t<h,True)
    rec[f'W{k+1}up']=sum(x['up'] for x in fr if l<=x['t']<h)
  ids=sorted(secstart); 
  for j,s in enumerate(ids):
    s0=secstart[s]; s1=secstart[ids[j+1]] if j+1<len(ids) else 99
    rec[f'S{s}']=win(lambda t:s0<=t<s1,True)
    rec[f'S{s}_0.2']=win(lambda t:s0<=t<s0+.2,False); rec[f'S{s}_0.5']=win(lambda t:s0+.2<=t<s0+.5,False)
  rec['all']=win(lambda t:t>=0,True)
  rec['gapsW1_5']=sum(1 for i in range(1,len(fr)) if fr[i]['t']<17.3 and fr[i]['s']>fr[i-1]['e'])
  rec['enc_all']=round(st.mean(x['enc'] for x in fr),3); rec['cpu_all']=round(st.mean(x['cpu'] for x in fr),3)
  out.append(rec)
json.dump(out,open(sys.argv[3],'w'),indent=0,ensure_ascii=False)
for r in out:
  print(r['block'],r['pos'],r['period'],r['run'],'raw',r['rawsame'],'lead',r['leadheat'],'chg',r['heatchg'],'worst',r['worst_n'],r['worst_ties'],'tmax',r['tmax'])
  print('  all',r['all'],'enc',r['enc_all'],'cpu',r['cpu_all'],'gapsW1-5',r['gapsW1_5'])
  for k in range(1,7): print(f'  W{k} e',r[f'W{k}e'],' b',r[f'W{k}b'],'up',r[f'W{k}up'])
  for s in ('01','02','03','04'): print(f'  S{s}',r[f'S{s}'],'0-.2',(r[f'S{s}_0.2'] or {}).get('mean'),'.2-.5',(r[f'S{s}_0.5'] or {}).get('mean'))
