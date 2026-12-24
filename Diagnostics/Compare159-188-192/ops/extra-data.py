from equal import *
rs=read(B/'data/counter-check.csv')
spans=[]
for v,m,lab in dict.fromkeys((r['build'],r['mode'],r['run']) for r in rs):
    for tag,ns in list(banks())[:7]:
       subset=[r for r in rs if (r['build'],r['mode'],r['run'])==(v,m,lab) and r['id'] in ns]
       row=dict(build=v,mode=m,run=lab,subset=tag,shots=len(ns),heat_min=min(int(r['thermal_min']) for r in subset),heat_max=max(int(r['thermal_max']) for r in subset))
       for field in ('span','main_v','main_f','mirror_v','mirror_f'):
          val=[float(r[field]) for r in subset if r[field]!='']
          row[field+'_n']=len(val);row[field+'_med']=median(val) if val else None
       spans.append(row)
save('counter-summary',spans)
for r in spans:
 if r['subset']=='same-sun':print(*(r[k] for k in ['build','mode','run','span_med','main_f_med','mirror_f_med']))
