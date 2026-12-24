"""Direct, repetition-level tail and allocation observations, including actual flanking F.
Never compute a tail quantile of a mean frame. Neither offscreen frames nor serials are people."""
from stats import *
def datapoints(name):
 from fixed_recap import direction
 arms=batch(name,1)
 order=direction([[(d['tag'],d['env'].get('MAC_MULTI',''),d['env'].get('MAC_DIGEST',''),d['env'].get('SKYARC_X_RESOLVE','')) for d in arms]])[0]
 refs=[i for i,a in enumerate(arms) if a['tag'] in ('F','XF')]
 assert 0==refs[0] and len(arms)-1==refs[-1] and all(d['seq'] and not d['read'] for d in arms)
 assert len(arms[0]['poses'])==400
 assert refs[:2]==[0,1] and refs[-2:]==[len(arms)-2,len(arms)-1], 'adjacent unchanged F runs required at both ends'
 assert all(v-u<=2 for u,v in zip(refs,refs[1:])), 'one candidate per bracket'
 zones=['all','old','lake','east','tail']
 seen=collections.Counter()
 records=[]; per=[]
 for i,q in enumerate(arms):
  valid=q['formal'];assert [int(r['serial']) for r in valid]==list(range(211,611))
  assert len(arms[0]['formal'])==len(valid)
  seen[q['tag']]+=1
  for z in zones:
   samples=[r for r in valid if z=='all' or (int(r['serial'])>600 and z=='tail') or window(int(r['serial']))==z]
   assert len(samples)=={'all':400,'old':138,'lake':175,'east':77,'tail':10}[z]
   gpu=[float(r['gpu_ms']) for r in samples]
   cpu=[float(r['cpu_ms']) for r in samples]
   assert all(0<float(x['gpu_ms']) and int(x['heat'])<2 and int(x.get('heat_before',0))<2 and int(x.get('read_blits',0))==0 for x in samples)
   tmp=dict(series=name,run=q['name'],tag=q['tag'],arm_no=i+1,repeat=seen[q['tag']],period=q['period'],zone=z,n=len(gpu),gpu=st.mean(gpu),median=st.median(gpu),p95=pct(gpu,.95),p99=pct(gpu,.99),worst=max(gpu),worst_serial=int(samples[gpu.index(max(gpu))]['serial']),cpu=st.mean(cpu),alloc=max(int(x['allocated']) for x in samples)/1048576,uploads=sum(int(r['uploads']) for r in samples),charged=sum(int(r['charged']) for r in samples),heat=int(q['peak_heat']))
   per.append(tmp)
 def row(i,z):return per[len(zones)*i+zones.index(z)]
 for left,right in zip(refs,refs[1:]):
  for i in range(left+1,right+1):
   for z in zones:
    ref1,ref2,t=[row(j,z) for j in [left,right,i]]
    pitch=right==left+1
    rec={k:t[k] for k in ('series','run','tag','arm_no','repeat','period','zone','n','uploads','charged','heat')}
    if i==right:rec['tag']='FF' if pitch else 'drift'
    rec.update(left=ref1['run'],right=ref2['run'],direction=order[i])
    both=zip(arms[left]['formal'],arms[right]['formal'])
    spans=[abs(float(u['gpu_ms'])-float(v['gpu_ms'])) for u,v in both if z=='all' or (z=='tail' and int(u['serial'])>600) or window(int(u['serial']))==z]
    assert len(spans)==t['n']
    rec['pair_abs']=round(st.mean(spans),6)
    rec['pair_max']=round(max(spans),6)
    for k in ('gpu','p95','p99','cpu','alloc','median','worst'):
     base=ref1[k] if i==right else (ref1[k]+ref2[k])/2
     rec.update({k+'_F':round(base,6),k:round(t[k],6),k+'_saved':round(base-t[k],6),k+'_drift':round(abs(ref1[k]-ref2[k]),6)})
    rec['percent']=round(100*rec['gpu_saved']/rec['gpu_F'],4)
    records.append(rec)
 outcsv(A/(name+'-individual.csv'),per)
 outcsv(A/(name+'-paired.csv'),records)
 compact=[]
 for tag in dict.fromkeys(r['tag'] for r in records if r['tag'] not in ('FF','drift')):
  for z in zones:
   pp=[x for x in records if x['zone']==z and x['tag']==tag]
   assert len(pp)==2 and [u['direction'] for u in pp]==['up','down']
   same=[r for r in records if r['tag']=='FF' and r['zone']==z]
   assert len(same)==2
   ff=max(r['gpu_drift'] for r in records if r['tag']=='FF' and r['zone']==z)
   lim=max([0.10,ff]+[x['gpu_drift'] for x in pp])
   gains=[x['gpu_saved'] for x in pp]
   av=lambda k:round(st.mean(r[k] for r in pp),5)
   gate=len(pp)>=2 and min(gains)>lim
   c=dict(series=name,tag=tag,zone=z,passes=len(pp),n=pp[0]['n'],F=av('gpu_F'),candidate=av('gpu'),gain=av('gpu_saved'),percent=av('percent'),worst_gain=min(gains),best_gain=max(gains),FF=ff,cut=lim,screen=int(gate),p95_F=av('p95_F'),p95=av('p95'),p99_F=av('p99_F'),p99=av('p99'),p95_gain=av('p95_saved'),p99_gain=av('p99_saved'),cpu_gain=av('cpu_saved'),peak_mib=max(r['alloc'] for r in pp),peak_delta_mib=round(-av('alloc_saved'),5))
   c['pair_abs']=av('pair_abs')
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
   compact.append(c)
   if z=='all':print(name,tag,c['F'],c['candidate'],gains,'gate',lim,gate)
 outcsv(A/(name+'-rollup.csv'),compact)
if __name__=='__main__':
 for n in sys.argv[1:]:datapoints(n)
