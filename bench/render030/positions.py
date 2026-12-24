"""iPhone Stage and Mac diagnostic windows are separate observations, not subtraction."""
import csv,statistics as stat, json
from package_217 import D,R,save_csv
with (R/'Nora/Stages/nora_frames.csv').open() as fd:
 rows=list(csv.DictReader(fd))
out=[]
for p in (1,0):
 fr=[r for r in rows if r['period']==str(p) and float(r['t'])>=0]
 assert len(fr)==630 and all(int(r['serial'])==61+i and abs(float(r['t'])-i/30)<.00001 and r['aircraft']=='Arc07' and r['quality']==r['rt']==r['fx']=='1' for i,r in enumerate(fr))
 worst=max(range(601),key=lambda j:sum(float(x['gpu_ms']) for x in fr[j:j+30]))
 for key,a,b in [('all',0,630),('worst30',worst,worst+30),('dome',258,288),('lake',429,459),('E085',489,519),('exit',534,564),('end',585,615)]:
  z=fr[a:b]
  values=dict(period=p,thermal='/'.join(sorted(set(r['thermal'] for r in z))),zone=key,first=a,last=b-1,first_serial=a+61,last_serial=b+60,uploads=sum(int(r['uploads']) for r in z),count_planar=sum(int(r['planar']) for r in z))
  values.update({k:round(stat.mean(float(r[k] or 0) for r in z),4) for k in ('gpu_ms','main_f_ms','main_v_ms','planar_f_ms','planar_v_ms','leaf_f_ms','encode_ms','drawable_ms')})
  out.append(values)
  print(p,key,a,b-1,*[values[k] for k in ['gpu_ms','main_f_ms','main_v_ms','planar_f_ms','uploads']])
save_csv(R/'Evidence/Track/DuoFixed.csv',out)
