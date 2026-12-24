from pathlib import Path
def setup(name,parts):
 dest=Path('tools')/(name+'.py')
 t=(Path('archive/review-E')/dest.name).read_text()
 for a,b in parts:
  assert t.count(a)==1,(name,a)
  t=t.replace(a,b)
 tmp=dest.with_suffix('.new')
 tmp.write_text(t);tmp.replace(dest)
setup('stats',[
 ('def summary(name,rr):','def summary(name,rr,blocks):'),
 (",p95F=fix(pct(vals('ref'),.95)),p95=fix(pct(vals('alt'),.95))", ""),
 (" outcsv(A/(name+'-details.csv'),rr)", " import fixed_recap\n fixed_recap.augment(out,rr,blocks)\n outcsv(A/(name+'-details.csv'),rr)"),
 (" outcsv(A/(name+'-summary.csv'),compact)", " fixed_recap.append(compact,out)\n outcsv(A/(name+'-summary.csv'),compact)"),
 (" name=sys.argv[1];data=[]\n for n in sys.argv[2:]:\n  b=batch(n,1)\n  if b:data.extend(pair(n,b))\n if data:summary(name,data)", " import fixed_recap\n blocks=[batch(n,1) for n in sys.argv[2:]]\n assert all(blocks)\n summary(sys.argv[1],[p for n,b in zip(sys.argv[2:],blocks) for p in pair(n,b)],blocks)")
])
setup('sequence_comparison',[(" out=pair(n,b)\n summary(n,out)", " # Primary before/after and real single-run percentiles live in continuous_pairs.py.\n for d in b:prim(d)")])
setup('continuous_pairs',[
 ('def datapoints(name):',"""def datapoints(name):
 from fixed_recap import direction"""),
 (" refs=[i for i,a in enumerate(arms)", """ order=direction([[(d['tag'],d['env'].get('MAC_MULTI',''),d['env'].get('MAC_DIGEST',''),d['env'].get('SKYARC_X_RESOLVE','')) for d in arms]])[0]
 refs=[i for i,a in enumerate(arms)"""),
 (" assert len(arms[0]['poses'])==400",""" assert len(arms[0]['poses'])==400
 assert refs[:2]==[0,1] and refs[-2:]==[len(arms)-2,len(arms)-1], 'adjacent unchanged F runs required at both ends'
 assert all(v-u<=2 for u,v in zip(refs,refs[1:])), 'one candidate per bracket'"""),
 ("    rec.update(left=ref1['run'],right=ref2['run'])","""    rec.update(left=ref1['run'],right=ref2['run'],direction=order[i])
    both=zip(arms[left]['formal'],arms[right]['formal'])
    spans=[abs(float(u['gpu_ms'])-float(v['gpu_ms'])) for u,v in both if z=='all' or (z=='tail' and int(u['serial'])>600) or window(int(u['serial']))==z]
    assert len(spans)==t['n']
    rec['pair_abs']=round(st.mean(spans),6)
    rec['pair_max']=round(max(spans),6)"""),
 ("   ff=max(r['gpu_drift']", """   assert len(pp)==2 and [u['direction'] for u in pp]==['up','down']
   same=[r for r in records if r['tag']=='FF' and r['zone']==z]
   assert len(same)==2
   ff=max(r['gpu_drift']"""),
 ("   compact.append(c)", """   c['pair_abs']=av('pair_abs')
   c['pair_max']=max(x['pair_max'] for x in pp)
   c['abs_cut']=max([lim]+[r['pair_abs'] for r in pp+same])
   c['abs_screen']=int(min(gains)>c['abs_cut'])
   c['cpu_shift']=max(abs(x['cpu_saved'])/max(x['cpu_F'],1e-9) for x in pp)
   for metric in ('p95','p99'):
    cut=max([.10]+[x[metric+'_drift'] for x in pp+same])
    c[metric+'_noise']=cut
    c[metric+'_alert']=int(any(x[metric+'_saved']<-cut for x in pp))
    c[metric+'_repeat_gain']=int(all(x[metric+'_saved']>cut for x in pp))
   c['stable']=int(c['abs_screen'] and c['cpu_shift']<=.20 and not c['p95_alert'] and not c['p99_alert'])
   compact.append(c)""")
])
setup('within',[
 ("   def col(tab,k)", """   assert [a['direction'] for a in u]==[a['direction'] for a in v]==['up','down'],(prefix,t,z)
   def col(tab,k)"""),
 ("pass_positive=int(min(adj)>limit),pass_negative=int(max(adj)<-limit)","pass_positive=int(min(adj)>limit and int(u[0]['n'])>1),pass_negative=int(max(adj)<-limit and int(u[0]['n'])>1)"),
 ("   rr.append(item)", """   item['abs_cut']=max([limit]+col(u+v+noise,'pair_abs'))
   item['above_abs']=int(item['pass_positive'] and min(adj)>item['abs_cut'])
   for metric in ('p95','p99'):
    k=metric+'_saved' if seq else 'rep_'+metric+'_gain'
    delta=diff(k)
    item[metric+'_net1'],item[metric+'_net2']=delta
    item[metric+'_avg']=round(st.mean(delta),6)
   rr.append(item)""")
])
