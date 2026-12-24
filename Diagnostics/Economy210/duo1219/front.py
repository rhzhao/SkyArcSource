from measure import *
fs=rows(R/'fixed.csv')
samples=collections.defaultdict(dict)
for r in rows(R/'stage-samples.csv'):
 k=r['id'],r['arm'],int(r['repeat'])
 start=float(r['f_start_ms']);end=start+float(r['f_ms'])
 samples[k][r['stage']]=(min(start,float(r['v_start_ms'])),max(end,float(r['v_start_ms'])+float(r['v_ms'])),start,end)
assert len(samples)==672
groups=collections.defaultdict(list)
for (n,a,it),q in samples.items():
 assert min(t[0] for t in q.values())==0
 assert 'District depth' not in q and 'Foliage sunlight' not in q
 start=min(t[0] for t in q.values())
 stop=q['Edge AA and grade'][3]
 composite=q['Composite'][2]
 assert max(t[1] for name,t in q.items() if name!='Composite')<=stop+0.05
 groups[n,a].append((stop-start,composite-stop))
def med(x):return round(st.median(x),4)
out=[]
for r in fs:
 n=r['id'];a=r['arm'];ms,wait=zip(*groups[n,a]); assert len(ms)==8
 out.append(dict(id=n,arm=a,city=r['city'],med_before_fx=med(ms),min_before_fx=round(min(ms),4),max_before_fx=round(max(ms),4),med_after_aa_to_comp_f=med(wait),span_gpu=r['median_ms'],main_v=r['main_v'],main_f=r['main_f'],mirror_v=r['mirror_v'],mirror_f=r['mirror_f']))
save('before-fx.csv',out)
sums=[]
for p in range(2):
 for group in ('all','city','core','mirror-all','mountain'):
  ss=[r for r in out if (int(r['id'])-1)//14==p and (group=='all' or (group=='city' and r['city']=='1') or (group=='core' and int(r['id'])-p*14 in (6,7)) or (group=='mountain' and int(r['id'])-p*14==9) or (group=='mirror-all' and int(r['id'])-p*14 not in (9,11)))]
  for key in ('med_before_fx','med_after_aa_to_comp_f','span_gpu','main_v','main_f'):
   vals={a:[float(r[key]) for r in ss if r['arm']==a] for a in 'ERB'}
   row=dict(period=p,scope=group,n=len(ss)//3,metric=key,**{a:med(vals[a]) for a in 'ERB'})
   for a,b in ['BE','BR','RE']:
    row[a+b+'_delta']=med([x-y for x,y in zip(vals[a],vals[b])]);row[a+b+'_pct']='' if key=='med_after_aa_to_comp_f' else round(st.median(100*(1-y/x) for x,y in zip(vals[a],vals[b])),2)
   sums.append(row)
save('stage-groups.csv',sums)
