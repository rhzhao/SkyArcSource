"""Trace 10. Union of *logged* active channels. Device-wide percentages, never a stage counter."""
from reader import *
from decimal import Decimal
import numpy as np,statistics as st
from bisect import bisect_left,bisect_right
if not __debug__:raise RuntimeError('assertions required')
F='Fragment';V='Vertex'
def label(s):return 'unlabeled' if s in ('Render Command 7','Render Command 8')else s
windows=dict(town=(7.37,9.6),east=(16.3,17.3),port=(6.18,7.18),lake=(14.3,15.3),roof=(17.8,18.8),dome=(8.6,9.6),sub0=(7.37,8.60),low_partial=(18.5,19.5))
def med(a):return st.median(a) if a else ''
def merge(v):
 out=[]
 for a,b in sorted(v):
  assert a<b
  if out and a<=out[-1][1]:out[-1][1]=max(b,out[-1][1])
  else:out.append([a,b])
 return out
def duration(v):return sum(b-a for a,b in merge(v))
class CounterRead:
 def __init__(self,t,p,d):
  assert len(t)>1 and len(t)==len(p) and np.diff(t).min()>=d and 0<=p.min()<=p.max()<=100
  self.t,self.p,self.d=t,p,int(d)
  self.total=np.r_[0,np.cumsum(p,dtype=np.float64)]
  i=np.flatnonzero(np.diff(t)>d)
  self.holes=list(zip((t[i]+d).tolist(),t[i+1].tolist()))
 def span(self,a,b):
  # Interpret each sample as [tick,tick+d). No imputation, edge clipping included.
  t,p,d=self.t,self.p,self.d
  assert a<b
  i=int(t.searchsorted(a-d,side='right'));j=int(t.searchsorted(b,side='left'))
  if i>=j:return 0,b-a,0.
  left=max(a-int(t[i]),0);right=max(int(t[j-1])+d-b,0)
  covered=(j-i)*d-left-right
  total=float((self.total[j]-self.total[i])*d-left*p[i]-right*p[j-1])
  gap=max(0,int(t[i])-a,b-int(t[j-1])-d)
  if covered<b-a:
   for x,y in self.holes:
    if x>=b:break
    if y>a:gap=max(gap,min(y,b)-max(x,a))
  assert 0<covered<=b-a and 0<=gap<=b-a-covered
  return covered,gap,total
 def stats(self,a,b):
  z=b-a;d=self.d;t=self.t
  # Backward convention at tick T covers [T-d,T), equivalent to forward on [a+d,b+d).
  c,g,value=self.span(a,b);c2,g2,v2=self.span(a+d,b+d)
  i=int(t.searchsorted(a+d,'left'));j=int(t.searchsorted(b-d,'right'));n=max(j-i,0)
  val=float(self.total[j]-self.total[i]) if n else 0.
  ok=n>=8 and 100*min(c,c2)>=99*z
  return dict(ns=z,lead_ns=c,trail_ns=c2,largest_gap_ns=max(g,g2),inner_n=n,
    leading_pct=value/c if c else '',trailing_pct=v2/c2 if c2 else '',guard_pct=val/n if n else '',guard_sum=val,
    density_ok=ok,filter='|'.join(x for x,y in [('lt8',n<8),('missing',100*min(c,c2)<99*z)] if y))
def sweep(intervals):
 edges=defaultdict(list)
 for i,(l,h)in enumerate(intervals):
  assert l<h;edges[l].append((1,i));edges[h].append((-1,i))
 a=None;active=set()
 for b in sorted(edges):
  if active:yield a,b,tuple(sorted(active))
  for v,i in sorted(edges[b]):
   if v<0:active.remove(i)
   else:active.add(i)
  a=b
 assert not active
def owns(cmd,kind,active,meta):
 return len(active[kind])>1 and any(i in meta and meta[i][0]==cmd for i in active[kind])
def test():
 act={V:[0],F:[1,2]};m={0:('V-only','a',V),1:('B','x',F),2:('C','y',F)}
 assert not owns('V-only',F,act,m)and owns('B',F,act,m)and owns('C',F,act,m)
 assert not owns('V-only',V,act,m)
 del m[2];assert owns('B',F,act,m)and not owns('C',F,act,m)
 c=CounterRead(np.array([10,20,30,60,70]),np.array([10.,20.,30.,60.,70.]),10)
 for a in range(-4,84):
  for b in range(a+1,90):
   got=c.span(a,b);mask={x+j:k for x,k in zip(c.t,c.p)for j in range(10)}
   n=0;g=0;r=0;v=0
   for t in range(a,b):
    if t in mask:n+=1;r=0;v+=mask[t]
    else:r+=1;g=max(g,r)
   assert got==(n,g,v)
 d=CounterRead(np.arange(0,220,10),np.arange(22,dtype=float),10)
 assert not d.stats(10,89)['density_ok'] and d.stats(10,100)['density_ok'] and d.stats(10,100)['inner_n']==8
 assert list(sweep([(0,10),(5,10),(10,14),(20,22)]))==[(0,5,(0,)),(5,10,(0,1)),(10,14,(2,)),(20,22,(3,))]
def main(out):
 test()
 g=list(raw('metal-gpu-intervals'));enc=list(target('metal-application-encoders-list'))
 assert len(g)==14256 and len(enc)==7116
 assert all(x['state']=='Active'and x['channel-name']in(F,V)for x in g)
 em={x['encoder-id']:x for x in enc};assert len(em)==len(enc)
 groups=defaultdict(list)
 for x in enc:groups[x['cmdbuffer-id']].append(label(x['encoder-label']))
 assert all(len(set(names))==len(names)for names in groups.values())
 rows=read(M/'join2/commands.csv');commands={r['cmd']:r for r in rows};assert len(commands)==len(rows)==831
 assert set(groups)==set(commands) and sum(r['eligible']=='True' for r in rows)==829
 for r in rows:
  assert int(r['encoders'])==len(groups[r['cmd']])
  if r['eligible']=='True': assert max(abs(int(r[q]))for q in ('start_diff_ns','end_diff_ns'))<=43
 meta={};spans=[];joins=[];unmapped=[];bycmd=defaultdict(list);detail=defaultdict(list)
 for i,x in enumerate(g):
  c=x['channel-name'];a=int(x['start']);b=a+int(x['duration']);spans.append((a,b))
  if x['process']!=proc or x['encoder-id']not in em:
   unmapped.append(dict(kind='unmapped_target'if x['process']==proc else 'not_target',channel=c,lo=a,hi=b))
   continue
  cmd=x['cmdbuffer-id'];q=em[x['encoder-id']];r=commands[cmd]
  assert all(x[k]==q[k] for k in ('frame-number','cmdbuffer-id','gpu'))and x['frame-number']==r['frame']
  stg=label(q['encoder-label'])
  meta[i]=(cmd,stg,c)
  joins.append((cmd,x['encoder-id'],stg,c,a,b));bycmd[cmd].append((a,b));detail[cmd,stg,c].append((a,b))
 assert Counter(z['kind'] for z in unmapped)=={'unmapped_target':16,'not_target':21}
 assert Counter(joins)==Counter((x['cmd'],x['enc'],x['stage'],x['channel'],int(x['lo']),int(x['hi']))for x in read(M/'join2/parts.csv'))
 assert Counter(len(v) for v in detail.values())=={1:14215,2:2} and all(len(merge(v))==len(v) for v in detail.values())
 assert all(abs(duration(bycmd[q])-float(r['union_ms'])*1e6)<1 for q,r in commands.items())
 known=defaultdict(lambda:defaultdict(list));jobs=defaultdict(lambda:defaultdict(list));multi=defaultdict(list)
 slices=0
 for a,b,ids in sweep(spans):
  slices+=1
  active={k:[i for i in ids if g[i]['channel-name']==k]for k in (F,V)}
  mapped={meta[i][0]for i in ids if i in meta}
  unm=any(i not in meta for i in ids)
  for kind in (F,V):
   if len(active[kind])>1:multi[kind].append((a,b))
  for q in mapped:
   for name,pred in [('live',True),('parallel',all(active.values())),('cross',len(mapped)>1),('unknown',unm),('sameF',owns(q,F,active,meta)),('sameV',owns(q,V,active,meta))]:
    if pred:jobs[q][name].append((a,b))
  for i in ids:
   if i not in meta:continue
   q,s,c=meta[i];w=known[meta[i]]
   other=V if c==F else F
   category='unmapped_overlap'if unm else 'same_channel'if len(active[c])>1 else 'single'if len(ids)==1 else 'opposite'
   for name,pred in [(category,True),('cross',any(cmd!=q for cmd in mapped)),('internal',any(z!=i and z in meta and meta[z][0]==q for z in ids)),('parallel',bool(active[other])),('any_same',len(active[c])>1)]:
    if pred:w[name].append((a,b))
 base=M/'rt2a';ct=CounterRead(np.load(base/'time_ns.npy',mmap_mode='r'),np.load(base/'pct.npy',mmap_mode='r'),2750)
 assert len(ct.holes)==101
 isolated=[];partrows=[];frames=[];classes=['single','opposite','same_channel','unmapped_overlap']
 for cmd,r in commands.items():
  v=jobs[cmd];j={name+'_ns':duration(v[name])for name in ['live','parallel','cross','unknown','sameF','sameV']}
  assert j['live_ns']==duration(bycmd[cmd])
  a0=min(a for a,_ in bycmd[cmd]);a1=max(b for _,b in bycmd[cmd])
  jf=min(a1,int(ct.t[-1])+ct.d);jo=max(a0,int(ct.t[0]))
  j.update(start_ns=a0,end_ns=a1,entirely_out=int(jo>=jf),outside_ns=a1-a0-max(jf-jo,0))
  frames.append(dict(r,**j))
  for s in groups[cmd]:
   for c in [V,F]:
    k=(cmd,s,c);w=known[k]
    values={name+'_ns':duration(w[name])for name in classes+['cross','internal','parallel','any_same']}
    length=duration(detail[k]);assert sum(values[z+'_ns']for z in classes)==length
    key=dict(serial=r['serial'],cmd=cmd,t=r['t'],eligible=r['eligible'],stage=s,channel=c)
    partrows.append(dict(key,logged_ns=length,**values))
    if c==F:
     for category in classes:
      for a,b in merge(w[category]):
       measure=ct.stats(a,b)
       is_usable=r['eligible']=='True'and category in ('single','opposite')and measure['density_ok']
       why=[measure['filter']]if measure['filter']else []
       if category not in ('single','opposite'): why.append(category)
       if r['eligible']!='True':why.append('ineligible')
       if a<int(ct.t[0])or b>int(ct.t[-1])+ct.d:why.append('outside_counter')
       measure['filter']='|'.join(why)
       is_usable=is_usable and 'outside_counter'not in why
       assert is_usable==(not why)
       first=min(e[0]for e in detail[k]);last=max(e[1]for e in detail[k])
       isolated.append(dict(key,condition=category,lo=a,hi=b,phase_pct=50*(a+b-2*first)/(last-first),**measure,retain=is_usable,continuous=is_usable and measure['largest_gap_ns']==0))
 assert len(partrows)==2*len(enc)and len(isolated)>0
 # Validate per-command overlap from the actual participating parts, merged not summed.
 for frame in frames:
  q=frame['cmd']
  for kind in [V,F]:
   subject=duration([ab for s in groups[q]for ab in known[q,s,kind]['any_same']])
   assert frame['same'+kind[0]+'_ns']==subject
 info=list(raw('gpu-performance-state-info'));assert len(info)==1
 raw_p=list(raw('gpu-performance-state-intervals'));assert len(raw_p)==258
 pp=[(int(p['start']),int(p['start'])+int(p['duration']),p['gpu-performance-state'],p['is-induced']) for p in raw_p]
 assert len({p['track-label']for p in raw_p})==1 and all(a<b<=c for (a,b,_,_),(c,_,_,_)in zip(pp,pp[1:]))
 assert all(v[1]>v[0]for v in pp)
 flags=dict(fixed=info[0]['consistent-state-enabled'],n=len(pp),first=pp[0][0],last=pp[-1][1],induced=dict(Counter(x[3]for x in pp)),labels=dict(Counter(x[2]for x in pp)),distinct_labels_across_rows=sum(v[2]!=w[2] for v,w in zip(pp,pp[1:])),contiguous_label_changes=sum(v[1]==w[0] and v[2]!=w[2]for v,w in zip(pp,pp[1:])),gaps=sum(v[1]<w[0]for v,w in zip(pp,pp[1:])))
 save(out/'state.csv',[dict(lo=a,hi=b,label=c,induced=d)for a,b,c,d in pp])
 for frame in frames:
  q=frame['cmd']
  frame['state_ns']=duration([(max(a,l),min(b,h))for a,b in bycmd[q]for l,h,c,d in pp if max(a,l)<min(b,h)])
  frame['span_ms']=(frame['end_ns']-frame['start_ns'])/1e6
 save(out/'unknown.csv',unmapped);save(out/'frames.csv',frames);save(out/'parts.csv',partrows);save(out/'fragment-slices.csv',isolated)
 stats=[];times=[];overlap=[];stages=sorted({x['stage']for x in partrows})
 for win,(lo,hi) in windows.items():
  def ok(r):return r['eligible']=='True' and Decimal(str(lo))<=Decimal(r['t'])<Decimal(str(hi))
  win_frames=[x for x in frames if ok(x)];count=len(win_frames)
  svec=[v for x in win_frames for v in bycmd[x['cmd']]]
  item=dict(window=win,lo=lo,hi=hi,frames=count,
    union_ns=duration(svec),sum_cb_ns=sum(x['live_ns']for x in win_frames),shared_excess_ns=sum(x['live_ns']for x in win_frames)-duration(svec),
    parallel_ns=duration([v for x in win_frames for v in jobs[x['cmd']]['parallel']]),
    intercmd_ns=duration([v for x in win_frames for v in jobs[x['cmd']]['cross']]),
    unknown_ns=duration([v for x in win_frames for v in jobs[x['cmd']]['unknown']]))
  item.update(state_frames=sum(x['state_ns']>0 for x in win_frames),outside_frames=sum(x['outside_ns']>0 for x in win_frames),no_overlap_frames=sum(x['entirely_out']for x in win_frames),last_ns=max(x['end_ns']for x in win_frames))
  overlap.append(item)
  for s in stages:
   for channel in (V,F):
    ps=[x for x in partrows if ok(x)and x['stage']==s and x['channel']==channel]
    n=sum(x['logged_ns']>0 for x in ps)
    times.append(dict(window=win,stage=s,channel=channel,frames=count,observed=n,
      observed_median_ms=med([x['logged_ns']/1e6 for x in ps if x['logged_ns']]),
      zero_filled_ms=med([x['logged_ns']/1e6 for x in ps]+[0.]*(count-len(ps))),
      **{k:sum(x[k]for x in ps)for k in ['logged_ns','parallel_ns','cross_ns','internal_ns','any_same_ns','single_ns','opposite_ns','same_channel_ns','unmapped_overlap_ns']}))
   for kind in classes:
    rr=[x for x in isolated if ok(x)and x['stage']==s and x['condition']==kind]
    valid=[x for x in rr if x['retain']]
    uninterrupted=[x for x in valid if x['continuous']]
    nn=sum(x['inner_n']for x in uninterrupted)
    by=defaultdict(list)
    for x in valid:by[x['cmd']].append(x)
    n=sum(x['inner_n']for x in valid);weight=sum(x['ns']for x in valid)
    vals=[sum(x['guard_sum']for x in v)/sum(x['inner_n']for x in v)for v in by.values()]
    stats.append(dict(window=win,stage=s,condition=kind,frames=count,seen=len(set(x['cmd']for x in rr)),used=len(by),
      total_slices=len(rr),retained_slices=len(valid),ns=sum(x['ns']for x in rr),retained_ns=weight,
      insufficient=sum(x['inner_n']<8 for x in rr),coverage_failed=sum('missing'in x['filter']for x in rr),
      worst_hole_all_ns=max((x['largest_gap_ns']for x in rr),default=''),worst_hole_retained_ns=max((x['largest_gap_ns']for x in valid),default=''),
      no_gap_slices=len(uninterrupted),no_gap_frames=len({x['cmd']for x in uninterrupted}),no_gap_samples=nn,strict_pct=sum(x['guard_sum']for x in uninterrupted)/nn if nn else '',
      phase_median_pct=med([x['phase_pct']for x in valid]),samples=n,device_rt_pct_weighted=sum(x['guard_sum']for x in valid)/n if n else '',
      device_rt_pct_frame_median=med(vals),
      **{k:sum(x[k]*x[w]for x in valid)/sum(x[w]for x in valid)if valid else '' for k,w in [('leading_pct','lead_ns'),('trailing_pct','trail_ns')]}))
 save(out/'concurrency.csv',overlap);save(out/'stage.csv',times);save(out/'device-rt.csv',stats)
 counts={r['window']:r['union_ns'] for r in overlap}
 extra=counts['sub0']+counts['dome']-counts['town']
 assert extra>0
 details=dict(state=flags,subwindow_recount_ns=extra,earliest_tick_ns=int(ct.t[0]),last_tick_ns=int(ct.t[-1]),forward_end_ns=int(ct.t[-1])+ct.d,gpu_end_ns=max(v[1]for v in spans),raw=len(g),mapped=len(meta),unmapped=len(unmapped),frames=len(rows),eligible=829,stages=stages,sweep_cells=slices,
    active_union_ns=duration(spans),same_channel_overlap_ns={k:duration(multi[k])for k in [V,F]},counter_scope='device, no attribution',recorded_channels=[V,F],guard_ns=ct.d,density='>=8 guarded, >=99% both conventions')
 (out/'audit.json').write_text(json.dumps(details,indent=2));print(details)
 for x in overlap[:2]:print(x)
if __name__=='__main__':
 out=M/sys.argv[1];out.mkdir();main(out)
