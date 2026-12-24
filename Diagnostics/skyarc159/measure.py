from pathlib import Path
import csv,statistics as st,subprocess,io,sys
P=Path('/tmp/skyarc159')
bins=['restore','ref160','r161']
data=[]
labels={'restore':{'0':'C159'},'ref160':{'0':'Rust160'},'r161':{'LocalFlow':'Rust161','Reference160':'Rust161_compat'}}
for group in range(3):
 for exe in bins[group:]+bins[:group]:
  s=subprocess.check_output([str(P/(exe+'-bench'))],text=True)
  for row in csv.DictReader(io.StringIO(s)):
   row['version']=labels[exe][row['version']]
   row['run']=str(group*10+int(row['run']))
   data.append(row)
outpath=Path(sys.argv[1])
with outpath.open('w') as f:
 w=csv.DictWriter(f,data[0].keys(),lineterminator='\n')
 w.writeheader();w.writerows(data)
for c in ['sea','yaw','takeoff','approach']:
 for weather in ('0','2'):
  runs=[r for r in data if r['case']==c and r['weather']==weather]
  assert len(runs)==120
  assert len({(r['ticks'],r['speed_mps'],r['end'],r['peak_slip_deg'],r['min_altitude_m'],r['mean_drag_n']) for r in runs if r['version']!='Rust161'})==1
  med=[st.median(int(r['ns_per_tick']) for r in runs if r['version']==v) for v in ['C159','Rust160','Rust161_compat','Rust161']]
  print(c,weather,med,round(100*(med[-1]/med[0]-1),2))
