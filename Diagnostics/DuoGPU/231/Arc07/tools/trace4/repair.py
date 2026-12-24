from pathlib import Path
P=Path(__file__).parent
def sub(a,b):
 global t
 assert t.count(a)==1,a
 t=t.replace(a,b)
f='reader.py';t=(P.parent/'trace3'/f).read_text()
sub('D=Path','if not __debug__:raise RuntimeError("require non-optimized Python")\nD=Path')
sub("v=x.text if x.text else x.get('fmt','')","v=x.text.strip() if x.text and x.text.strip() else x.get('fmt','')")
(P/f).write_text(t)
f='overlap.py';t=(P.parent/'trace3'/f).read_text()
sub('from reader import *','from reader import *\nfrom decimal import Decimal')
sub("('sameF',len(active[F])>1),('sameV',len(active[V])>1)","('sameF',owns(q,F,active,meta)),('sameV',owns(q,V,active,meta))")
sub('def test():','''def owns(cmd,kind,active,meta):
 return len(active[kind])>1 and any(i in meta and meta[i][0]==cmd for i in active[kind])
def test():
 act={V:[0],F:[1,2]};m={0:('V-only','a',V),1:('B','x',F),2:('C','y',F)}
 assert not owns('V-only',F,act,m)and owns('B',F,act,m)and owns('C',F,act,m)
 assert not owns('V-only',V,act,m)
 del m[2];assert owns('B',F,act,m)and not owns('C',F,act,m)''')
sub(' frames.append(dict(r,**j))',''' a0=min(a for a,_ in bycmd[cmd]);a1=max(b for _,b in bycmd[cmd])
  jf=min(a1,int(ct.t[-1])+ct.d);jo=max(a0,int(ct.t[0]))
  j.update(start_ns=a0,end_ns=a1,entirely_out=int(jo>=jf),outside_ns=a1-a0-max(jf-jo,0))
  frames.append(dict(r,**j))''')
sub("       isolated.append(dict(key,condition=category,lo=a,hi=b,**measure,retain=is_usable))","""       why=[measure['filter']]if measure['filter']else []
       if category not in ('single','opposite'): why.append(category)
       if r['eligible']!='True':why.append('ineligible')
       if a<int(ct.t[0])or b>int(ct.t[-1])+ct.d:why.append('outside_counter')
       measure['filter']='|'.join(why)
       is_usable=is_usable and 'outside_counter'not in why
       assert is_usable==(not why)
       first=min(e[0]for e in detail[k]);last=max(e[1]for e in detail[k])
       isolated.append(dict(key,condition=category,lo=a,hi=b,phase_pct=50*(a+b-2*first)/(last-first),**measure,retain=is_usable,continuous=is_usable and measure['largest_gap_ns']==0))""")
sub(' save(out/\'unknown.csv\',unmapped);',""" # Validate per-command overlap from the actual participating parts, merged not summed.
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
 save(out/'unknown.csv',unmapped);""")
sub("lo<=float(r['t'])<hi","Decimal(str(lo))<=Decimal(r['t'])<Decimal(str(hi))")
sub('  overlap.append(item)',"""  item.update(state_frames=sum(x['state_ns']>0 for x in win_frames),outside_frames=sum(x['outside_ns']>0 for x in win_frames),no_overlap_frames=sum(x['entirely_out']for x in win_frames),last_ns=max(x['end_ns']for x in win_frames))
  overlap.append(item)""")
sub("    valid=[x for x in rr if x['retain']]", """    valid=[x for x in rr if x['retain']]
    uninterrupted=[x for x in valid if x['continuous']]
    nn=sum(x['inner_n']for x in uninterrupted)""")
sub("      samples=n,device_rt_pct_weighted", """      no_gap_slices=len(uninterrupted),no_gap_frames=len({x['cmd']for x in uninterrupted}),no_gap_samples=nn,strict_pct=sum(x['guard_sum']for x in uninterrupted)/nn if nn else '',
      phase_median_pct=med([x['phase_pct']for x in valid]),samples=n,device_rt_pct_weighted""")
sub(" details=dict(raw=len(g)", """ counts={r['window']:r['union_ns'] for r in overlap}
 extra=counts['sub0']+counts['dome']-counts['town']
 assert extra>0
 details=dict(state=flags,subwindow_recount_ns=extra,earliest_tick_ns=int(ct.t[0]),last_tick_ns=int(ct.t[-1]),forward_end_ns=int(ct.t[-1])+ct.d,gpu_end_ns=max(v[1]for v in spans),raw=len(g)""")
(P/f).write_text(t)
