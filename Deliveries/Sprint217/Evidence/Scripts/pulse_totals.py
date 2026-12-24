"""Selected Stage counters, split by process to avoid averaging thermal states."""
import csv,statistics
from package_217 import D,save_csv
p=D/'jobs/FX19/real01/poses.csv'
with p.open() as f:rows=list(csv.DictReader(f))
out=[]
for q in [2,1]:
 for number in [28,14]:
  for name in ['pulse0n','pulse1c','pulse2c','pulse3n','pulse4d','pulse5n']:
   full=[x for x in rows if int(x['q'])==q and x['run']==name and int(x['id'])==number and int(x['i'])>=0]
   assert [int(x['i']) for x in full]==list(range(360))
   means=statistics.mean
   for key,seq in [('all',full),('shock',full[234:274]),('outside',full[:234]+full[274:]),('fixed30',full[237:267])]:
    v=dict(q=q,id=number,run=name,mode=seq[0]['mode'],phase=key,samples=len(seq),thermal='|'.join(sorted(set(x['heat'] for x in seq))))
    for k in ['gpu_ms','main_f_ms','mirror_f_ms','main_v_ms','cloud_f_ms','mist_f_ms','upload_us','encode_ms','scissor_px','advance_us']:
     v[k]=round(means(float(x[k] or 0) for x in seq),6)
    v.update(uploads=sum(int(x['uploads']) for x in seq),layer_frames=sum(int(x['layer']) for x in seq),scope_pct=round(v['scissor_px']*100/(2853*2007 if q==2 else 1536*1081),5))
    out.append(v)
save_csv(D/'stock'/'pulse-summary.csv',out)
