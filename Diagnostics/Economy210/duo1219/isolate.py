from measure import *
raw=rows(D.parent/'still/raw.csv')
gr=collections.defaultdict(list)
for x in raw:gr[x['id'],x['arm'],int(x['rep'])].append(float(x['gpu_ms']))
assert len(gr)==28*5*6 and all(len(v)==6 for v in gr.values())
med={k:st.median(v) for k,v in gr.items()}
frames=rows(R/'before-fx.csv'); ref={(x['id'],x['pair']):x for x in rows(R.parent/'pixels.csv')}
stats=[];phones={(x['id'],x['arm']):x for x in frames}
for i in range(1,29):
 n=f'{i:02d}'; out=dict(id=n,scene=cams[n,'E']['scene'],city=phones[n,'E']['city'])
 for ab in ('RE','RM','ME','BP','BR'):
  vals=[med[n,ab[0],k]-med[n,ab[1],k] for k in range(6)]
  out['Mac_'+ab]=round(st.median(vals),4);out['Mac_'+ab+'_positive']=sum(v>0 for v in vals)
 for ab in ('BP','RM'):
  out['Mac_'+ab+'_gt8']=ref[n,ab]['gt8'];out['Mac_'+ab+'_peak']=ref[n,ab]['peak']
 for ab in ('RE','BR'):
  for key in ['med_before_fx','main_v','main_f']:
   out['Duo_'+ab+'_'+key]=round(float(phones[n,ab[0]][key])-float(phones[n,ab[1]][key]),4)
 stats.append(out)
save('isolation.csv',stats)
for p in (0,1):
 group=stats[p*14:p*14+14]
 for sub in [group,[q for q in group if q['city']=='1']]:
  keys=[x for x in stats[0] if 'Mac_' in x and len(x)==6 or 'Duo_' in x]
  print(p,len(sub),{k:round(st.median(v[k] for v in sub),4) for k in keys})
  print('mac R>M',sum(v['Mac_RM_positive']==6 for v in sub))
print('non-positive RE phone',[v['id'] for v in stats if v['Duo_RE_med_before_fx']<0])
print('non-positive BE phone',[v['id'] for v in stats if v['Duo_RE_med_before_fx']+v['Duo_BR_med_before_fx']<0])
print('non-positive BR phone',[v['id'] for v in stats if v['Duo_BR_med_before_fx']<0])
