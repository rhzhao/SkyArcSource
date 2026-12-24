"""Analyze actual on-screen trials. Never combine flight, stills and GPU stage captures.
Only validated, hash-linked inputs. Uses presentation time for complete one-second windows
and flight time for membership in the predeclared route windows. No extrapolated FPS."""
from sweep import P,seal,nora,table,sha
from pathlib import Path
from collections import Counter,defaultdict
from decimal import Decimal
from statistics import mean,median
import csv,os,json,math,bisect,sys
R=Path(os.environ['R'])/'Data'
W={'lead':(-2,0),'full':(0,21),'entry':(0,.2),'upto500ms':(.2,.5),'steady':(.5,21),'port':(6.18,7.18),'dome':(8.60,9.60),'lake':(14.3,15.3),'east':(16.30,17.30),'crest':(17.8,18.8),'exit':(19.6,20.6),'no_sea':(557/30,21)}
def save(name,rows):
 if not rows:return
 p=R/('Duo218-'+name+'.csv');p.parent.mkdir(parents=True,exist_ok=True)
 with p.with_suffix('.tmp').open('w',newline='') as f:
  w=csv.DictWriter(f,fieldnames=list(dict.fromkeys(k for r in rows for k in r)),lineterminator='\n')
  w.writeheader();w.writerows({k:(round(v,7) if type(v)==float else v)for k,v in r.items()}for r in rows)
 p.with_suffix('.tmp').replace(p)
def percent(v,q):return nora['pct'](v,q)
def cuts(tag,v):
 if not v:return {}
 return {tag+'_mean':mean(v),tag+'_med':median(v),tag+'_95':percent(v,.95),tag+'_99':percent(v,.99),tag+'_max':max(v)}
def ms(k,r):return float(r[k])
def delta(a,b,r):return (ms(b,r)-ms(a,r))*1e3
def present(r):return int(round(Decimal(r['present_s'])*10**8))
def heatstr(r):
 return '|'.join(str(a)+':'+str(b) for a,b in sorted(Counter(int(x['thermal'])for x in r).items()))
def get(rows):
 # The first submitted frame may have no presentation callback during start-up.
 pairs=[(x,present(x))for x in rows if present(x)>0]
 t=[b for a,b in pairs]
 gaps=[(y-x)*1e-5 for x,y in zip(t,t[1:])]
 if not gaps:return {}
 assert min(gaps)>0
 best=min(((bisect.bisect_right(t,v+10**8)-i-1,i) for i,v in enumerate(t) if v+10**8<=t[-1]),default=None)
 timing=dict(fps=1000/mean(gaps),events=len(t),callbacks_missing=len(rows)-len(t),**cuts('gap',gaps))
 if best:
  n,i=best
  timing.update(worst_frames=n,worst_from=float(pairs[i][0]['t']),worst_to=float(pairs[i+n][0]['t']),worst_id=pairs[i][0]['id'],worst_end_id=pairs[i+n][0]['id'])
 gstart=[float(r['gpu_start_s']) for r,_ in pairs]
 gend=[float(r['gpu_end_s']) for r,_ in pairs]
 timing.update(cuts('gpu_to_show',[(s/1e8-gend[i])*1000 for i,s in enumerate(t)]))
 # Use the union of command intervals. When commands overlap, summing durations overstates busy time.
 if len(gstart)>1 and all(0<x<y for x,y in zip(gstart,gend)):
  stamps=sorted(zip(gstart,gend));begin=left=stamps[0][0];right=stamps[0][1]
  idle=overlap=0.
  for x,y in stamps[1:]:
   idle+=max(0.,x-right)
   overlap+=max(0.,min(right,y)-x)
   right=max(y,right)
  timing.update(gpu_idle_pct=idle/(right-begin)*100,overlap_ms=overlap*1000)
 return timing
def base(meta,summary,label):
 return dict(label=label,mode=meta['mode'],period=meta['period'],q=meta['quality'],arm=meta['arm'],launch=meta['start'],size='x'.join(str(x)for x in summary['size']),lib='|'.join(str(x)for x in summary['libs']))
def summarize(ident,window,v,live=False):
 a=dict(ident,window=window,n=len(v),heat=heatstr(v),top_mib=max(int(r['allocated_bytes']) for r in v)/1048576,uploads=sum(int(r['uploads']) for r in v),charged=sum(int(r['charged'])for r in v),
        clean=sum(r['uploads']==r['streaming']=='0' for r in v),planar=sum(int(r['planar'])for r in v),hidden=sum(int(r['hidden_sea'])for r in v),skips=sum(int(r['skips'])for r in v),
        candidates=sum(int(r['candidates'])for r in v),candidate_tris=sum(int(r['candidate_tris'])for r in v),drawn_tris_candidates_only=sum(int(r['tris'])for r in v))
 gpu=[delta('gpu_start_s','gpu_end_s',r) for r in v]
 assert min(gpu)>0,(ident,window)
 for k in ['encode_ms','cpu_ms','hud_ms','drawable_ms']:a.update(cuts(k[:-3],[ms(k,r) for r in v]))
 a.update(cuts('gpu',gpu))
 if live:a.update(get(v))
 return a
def stages(ident,d,f,sink):
 st=table(d/'stages.csv')
 by=defaultdict(dict)
 is_nora=ident['mode'].startswith('nora')
 ids={v['id']:i for i,v in enumerate(f[::9])}if not is_nora else {}
 for row in st:
  i=int(row['repeat'])-1
  if not is_nora:i+=ids[row['id']]*9+1
  b=by[row['stage']]
  assert i not in b and 0<=i<len(f) and f[i]['id']==row['id'],row
  b[i]=row
 for k,v in by.items():
  groups=list(W) if is_nora else list(ids)
  for w in groups:
   subset=[i for i,r in enumerate(f)if (W[w][0]<=float(r['t'])<W[w][1] if is_nora else w==r['id'] and i%9!=0)]
   samples=[v[i]for i in subset if i in v]
   if not samples:continue
   sink.append(dict(ident,window=w,stage=k,frames=len(subset),issued=len(samples),heat=heatstr([f[i] for i in subset]),**cuts('v',[float(x['v_ms']) for x in samples]),**cuts('f',[float(x['f_ms']) for x in samples])))
def runs():
 data=[];stats=[];receipts=[];points=[];hashes={};rolls={}
 for file in sorted((P/'runs').glob('*/complete.json'),key=lambda f:f.stat().st_mtime):
  d=file.parent;label=d.name;meta=json.loads((d/'run.json').read_text());m=meta['mode']
  shot=int(meta['ids'][0])if len(meta['ids'])==1 else None
  s=seal(label,m,meta['period'],meta['arm'],meta['quality'],shot)
  ident=base(meta,s,label);hashes[label]=sha(file)
  receipts.append(dict(ident,frames=s['rows'],thermal=str(s['thermal']),peak_mib=s['peak']/1048576,planar=s['planar'],hidden=s['hidden_sea'],candidates=s['candidates'],complete=sha(file),input=meta['receipt'],seconds=s['elapsed']))
  b=d/'data';f=table(b/'flight.csv');a=table(b/'route218.csv')
  for x,y in zip(f,a):x.update(y)
  if m in ('nora-stages','stages'):stages(ident,b,f,stats)
  if m.startswith('nora'):
   for w,(lo,hi) in W.items():
    group=[r for r in f if lo<=float(r['t'])<hi]
    if not group:continue
    row=summarize(ident,w,group,m=='nora')
    data.append(row)
    if m=='nora':
     if w=='full':
      official=json.loads((d/'metrics.json').read_text())['all']
      assert round(row['fps'],3)==official['fps'] and official['worst_second']['frames']==row['worst_frames']
     rolls[(label,w)]=row
  else:
   for idx in meta['ids']:
    rows=[r for r in f if r['id']==idx]
    if not rows:continue
    groups={'full':[r for r in rows if float(r['t'])>=0]}
    if m in ('timing','city','shock'):
     groups.update({w:[r for r in rows if a<=float(r['t'])<b]for w,(a,b)in {'lead':(-60,0),'entry':(0,.2),'upto500ms':(.2,.5),'steady':(.5,60),'transonic':(7.8,274/30)}.items()if w!='transonic'or int(idx)%14==0})
    for w,rows in groups.items():
     if rows:points.append(summarize(dict(ident,location=idx),w,rows,m in ('timing','city','shock')))
 save('receipts',receipts);save('route',data);save('stages',stats);save('targets',points)
 return rolls,hashes
def contrast(runs,hashes):
 contrasts=[]
 for file in sorted((P/'batches').glob('*.ok.json')):
  stem=file.name.split('.')[0]
  src=file.with_name(stem+'.start.json');assert file.exists()
  receipt=json.loads(file.read_text());meta=json.loads(src.read_text())
  assert receipt['source']==sha(src) and receipt['results']=={x[0]:hashes[x[0]]for x in meta['cases']}
  if meta['order'] not in ('ABBA','BAAB','AAAA') or meta['cases'][0][1]!='nora':continue
  tag=meta['order'];pickA=[i for i,x in enumerate(tag if tag!='AAAA' else 'ABBA')if x=='A']
  for w in W:
   l=[runs[(c[0],w)]for c in meta['cases']]
   a,b=[l[i]for i in pickA],[v for i,v in enumerate(l)if i not in pickA]
   temp=[set(e.split(':')[0]for e in y['heat'].split('|'))for y in l]
   row=dict(name=stem,q=l[0]['q'],p=l[0]['period'],variant=b[0]['arm'],window=w,order=tag,thermal_clean=int(len(set.union(*temp))==1),thermal_order=','.join(y['heat']for y in l))
   for k in ('fps','gap_95','gap_99','worst_frames','gpu_mean','gpu_med','gpu_95','gpu_99','gpu_idle_pct','encode_mean','gpu_to_show_med','uploads','charged','top_mib'):
    if all(k in e for e in l):
     sign=1 if k in ('fps','worst_frames')else -1
     row[k+'_benefit']=sign*(mean(z[k]for z in b)-mean(z[k]for z in a))
   contrasts.append(row)
 save('pairwise',contrasts)
 return contrasts
if __name__=='__main__':
 data,h=runs();pairs=contrast(data,h)
 for (k,w),v in data.items():
  if w=='full':print(k,v['arm'],v['p']if 'p'in v else v['period'],v['q'],v['heat'],round(v['fps'],2),v['worst_frames'],v['worst_from'],round(v['gpu_mean'],3))
 print('verified',len(h),'runs and',len(pairs),'window contrasts')
