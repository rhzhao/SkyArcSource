import csv,os
r='/Volumes/SkyArcStorage/Diagnostics/DuoGPU/223/Solar01/runs/225'
for d in sorted(os.listdir(r)):
  for sub in ('data','') :
    p=f'{r}/{d}/{sub}'
    if os.path.exists(p+'/flight.csv'):
      F=list(csv.DictReader(open(p+'/flight.csv')))
      s=[float(f['present_s']) for f in F if 7.37<=float(f['t'])<9.6 and float(f['present_s'])>0]
      th=sorted(set(f['thermal'] for f in F)); 
      if len(s)>3: print(d,F[0]['w'],F[0]['period'],'fps %.2f'%((len(s)-1)/(s[-1]-s[0])),th)
      break
