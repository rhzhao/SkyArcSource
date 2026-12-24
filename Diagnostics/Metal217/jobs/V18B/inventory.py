from pathlib import Path
import csv,itertools,hashlib
from PIL import Image
V=Path('/Volumes/SkyArcStorage/Diagnostics')
P=V/'Sprint217/phone217'
R=V/'Metal217/duo-now'
runs=[R/'runs'/(p+str(i)) for p in ('sun01','dusk01','testS1','testD1') for i in (1,2,3)]
mac=[R/('mac-rc'+str(i)+s) for i in (1,2) for s in ['a','b','c','d','lake0','lake1','lake2']]
old=sorted(P.glob('*photos-217-*'))
def rows(d,name):
 return list(csv.DictReader((d/'data'/(name+'.csv')).open()))
if __name__=='__main__':
 m={}
 with open('index.csv','w') as out:
  w=csv.writer(out); w.writerow(['folder','file','width','height','sha256','class'])
  for d in old+runs+mac:
   f=rows(d,'flight');n=rows(d,'nora') if (d/'data/nora.csv').exists() else [];r=rows(d,'route218') if d not in old else []
   print(d.name,len(f),set(tuple(a.get(k) for k in 'period quality rt fx w h out_w out_h weather'.split()) for a in f),end=' ')
   if r:
    print(r[0]['arm'],r[0]['library'],[(k,len(list(g))) for k,g in itertools.groupby(r,lambda a:(a['planar']+a['hidden_sea']))],end=' ')
   print(' '.join(str(m.setdefault(h,len(m))) for p in sorted((d/'data').glob('*.png')) for h in [hashlib.sha256(p.read_bytes()).hexdigest()] if not w.writerow([d.name,p.name,*Image.open(p).size,h,m.setdefault(h,len(m))])))
   if d.name in ['sun012','dusk012','testD12','testS12']:
    for i,a in enumerate(f):
     if n and n[i]['shot']=='0':continue
     print(a['id'],a['scene'],a['t'],a['y'],a['bank'],a['pitch'],r[i]['planar'],r[i]['hidden_sea'],n[i]['agl'] if n else '-',i+1)
