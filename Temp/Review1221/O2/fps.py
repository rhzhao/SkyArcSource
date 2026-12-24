import csv,glob,os,statistics as S,sys
W=dict(town=(7.37,9.6),sub0=(7.37,8.6),dome=(8.6,9.6),port=(6.18,7.37),east=(16.3,17.3),low=(18.6,19.6),away=(19.6,20.6),route=(1,21))
roots=['/Volumes/SkyArcStorage/Diagnostics/DuoGPU/227/OldTown/runs','/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/runs','/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/runs']
print('run,win,frames,fps,frame_ms,gpu_med,union_per_frame,therm,upl,battery')
for r in roots:
  for d in sorted(os.listdir(r)):
    p=f'{r}/{d}/data'
    if not os.path.exists(p+'/flight.csv') : continue
    if os.path.exists(p+'/nora.csv')==False: continue
    F=list(csv.DictReader(open(p+'/flight.csv')));N=list(csv.DictReader(open(p+'/nora.csv')))
    if len(F)!=len(N): print('len',d,len(F),len(N)); 
    if 'shot' in N[0] and any(x['shot'] not in('0','') for x in N): continue
    if sum(float(x['present_s'])>0 for x in F)<100: continue
    ps=sorted(float(x['present_s']) for x in F if float(x['present_s'])>0)
    for w,(a,b) in W.items():
      q=[(f,n) for f,n in zip(F,N) if a<=float(f['t'])<b]
      s=[float(f['present_s']) for f,n in q if float(f['present_s'])>0]
      if len(s)<3: continue
      fps=(len(s)-1)/(s[-1]-s[0])
      g=sorted((float(f['gpu_start_s']),float(f['gpu_end_s'])) for f,n in q)
      u=0;e=0
      for x,y in g:
        if y>e: u+=y-max(x,e); e=y
      th=''.join(sorted(set(f['thermal'] for f,n in q)))
      up=sum(int(n['uploads']) for f,n in q)
      print(f"{r.split('/')[5]}:{d},{w},{len(q)},{fps:.3f},{1000/fps:.2f},{1000*S.median(y-x for x,y in g):.2f},{1000*u/len(q):.2f},{th},{up},{q[0][1]['battery_state']}")
