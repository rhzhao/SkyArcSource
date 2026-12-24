from pathlib import Path
import statistics as st,csv,os,collections,json,hashlib,math,sys
D=Path(os.environ['D']); R=Path(os.environ['R'])
def rows(p):
 with p.open() as f: return list(csv.DictReader(f))
def save(p,r):
 with (R/p).open('w',newline='') as f:
  w=csv.DictWriter(f,fieldnames=r[0]);w.writeheader();w.writerows(r)
def root(mode,a,p,tag=''):
 lab=f'{a}{p}{tag}'
 ds=[x.parent for x in (D/mode/lab).glob('*/data/flight.csv')]
 assert len(ds)==1,ds
 d=ds[0]; info=json.loads((d.parent/'run.json').read_text())
 assert info['build']==210 and info['arm']==a and info['period']==p and info['mode']==mode and info['weather']==0
 assert 'Apple A20 Pro GPU' in (d.parent/'launch.log').read_text()
 return d
def heat(r):
 return '/'.join(sorted(set(q['thermal'] for q in r)))
def common(x,a):
 assert (x['quality'],x['rt'],x['fx'])=={'E':('0','0','0'),'R':('1','0','1'),'B':('1','1','1')}[a]
 assert [x[k] for k in 'weather interrupted low_power status w h out_w out_h'.split()]=='0 0 0 4 1536 1081 2853 2007'.split()
 assert int(x['period'])==(int(x['id'])-1)//14
cams={(r['id'],r['arm']):r for r in rows(R/'cameras.csv')}
def stages():
 stats=[];raw=[];vals=[]
 for i in range(1,29):
  n=f'{i:02d}';p=(i-1)//14
  for a in 'ERB':
   d=root('stages',a,p)
   shots=[r for r in rows(d/'flight.csv') if r['id']==n];assert len(shots)==9
   for s in shots:
    common(s,a)
    for k in 't x y z speed mach bank yaw pitch'.split():assert cams[n,a][k]==s[k]
   b=shots[1:];ms=[(float(r['gpu_end_s'])-float(r['gpu_start_s']))*1000 for r in b]
   assert min(ms)>0
   fields=dict(id=n,scene=b[0]['scene'],arm=a,heat=heat(b),city=b[0]['city'])
   labels=collections.defaultdict(list)
   for r in rows(d/'stages.csv'):
    if r['id']==n:labels[r['stage']].append(r)
   for name,g in labels.items():
    assert [int(o['repeat']) for o in g]==list(range(1,9))
    raw.extend([dict(arm=a,**o) for o in g])
    vals.append(dict(**fields,stage=name,samples=8,v_ms=round(st.median(float(o['v_ms']) for o in g),4),f_ms=round(st.median(float(o['f_ms']) for o in g),4)))
   def stage(name,kind='f_ms'):
    return round(st.median(float(o[kind]) for o in labels[name]),4) if name in labels else ''
   stats.append(dict(**fields,median_ms=round(st.median(ms),4),min_ms=round(min(ms),4),max_ms=round(max(ms),4),main_v=stage('Survey and flight','v_ms'),main_f=stage('Survey and flight'),mirror_v=stage('Planar reflection','v_ms'),mirror_f=stage('Planar reflection'),cloud_f=stage('Cloud volume'),aircraft_f=stage('Articulated aircraft sunlight'),aa_f=stage('Edge AA and grade'),composite_f=stage('Composite'),peak_mib=round(max(int(r['allocated_bytes'])/2**20 for r in b),1)))
 save('fixed.csv',stats);save('passes.csv',vals);save('stage-samples.csv',raw)
 print(len(raw),'valid counter rows')
 for p in (0,1):
  for a in 'ERB':
   group=[x for x in stats if (int(x['id'])-1)//14==p and x['arm']==a]
   print(p,a,'heat',set(x['heat'] for x in group),'pass',sum(x['mirror_f']!='' for x in group),'no mirror at',[x['id'] for x in group if x['mirror_f']==''],'peak MiB',max(x['peak_mib'] for x in group))
 print('id, name, total / main fragment / reflection fragment (E R B)')
 for i in range(28):
  m=stats[i*3:i*3+3];print(m[0]['id'],m[0]['scene'],*[[round(r[k],2) if r[k]!='' else '-' for r in m] for k in ('median_ms','main_f','mirror_f')])
if __name__=='__main__':stages()
