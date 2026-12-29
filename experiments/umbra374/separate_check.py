import json
B='./receipts/'
m=json.load(open('cross.json'));t=json.load(open(B+'time4.json'));c=json.load(open(B+'count.json'))
K={'busy':'gpu_busy_mean_ms','raw':'cb_latency_mean_ms','span':'completion_interval_mean_ms','p95':'gpu_busy_p95_ms','p99':'gpu_busy_p99_ms','mx':'gpu_busy_max_ms'}
n=0;w=0
for r in m['count']:
    for a,b in K.items():
        for i,x in enumerate(t['routes'][r]['runs'],1):
            w=max(w,abs(x[b]-m['runs'][f'{i}-{r}'][a]));n+=1
        for s in('off','on'): w=max(w,abs(t['routes'][r][s+'_mean'][b]-m['cmp'][a][r][s]));n+=1
for a,b in K.items():
    d=t['overall_equal_weight']['delta'][b];w=max(w,abs(d['mean']-m['cmp'][a]['all']['d_ms']),abs(d['mean_percent_of_off']-m['cmp'][a]['all']['d_pct']));n+=2
print('time compared',n,'max abs diff',w)
print('work schema',json.dumps(c['total']['main']['work']))
cols=dict(town_sun_entry=6,city_native_any=7,city_second_native_hit=12,city_rt_total=None,grove_entry=8,canopy_compare=9,avenue_entry=10,avenue_after_early_out=11)
bad=[];n=0;T={}
for r,e in m['count'].items():
    x=c['segments'][r]['main']
    for s in('off','on'):
        v=e['c'+s]['total']
        n+=1; bad+= [(r,s,'base')] if v[0]!=x['receivers_'+s] else []
        for k,q in cols.items():
            if q is None: continue
            n+=1; y=x['work'][k]
            if y[s]!=v[q]: bad.append((r,s,k,y,v[q]))
        for q in range(16): T[s,q]=T.get((s,q),0)+v[q]
    n+=3
    for a,q in(('full_skip',1),('transition',2),('proof_failures',5)):
        if x[a]!=e['con']['total'][q]: bad.append((r,a))
print('count compared',n,'bad',bad)
for q in(0,1,2,5,7,9,12): print(q,T['off',q],T['on',q],(T['on',q]/T['off',q]-1)*100 if T['off',q] else None)
print('skip',T['on',1]/T['on',0]*100); print('groups4/5 col5',[ (r,e['con']['g45'][5]) for r,e in m['count'].items()])
print({r:t['routes'][r]['delta']['gpu_busy_mean_ms'] for r in m['count']})
for i in c['issues']: print({k:v for k,v in i.items() if k!='examples'},i.get('examples',[])[:20])
print(c['notes'],t['limits'])
