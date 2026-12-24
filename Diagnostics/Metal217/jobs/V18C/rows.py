from inspect217 import *
from collections import Counter
def compare(a,b,keys,subset=None):
 return [i+1 for i,(x,y) in enumerate(zip(a,b)) if (subset is None or i+1 in subset) and any(x[k]!=y[k] for k in keys.split())]
def total(a,i):return tuple(sum(int(x[k]) for x in a[:i]) for k in ['uploads','charged_bytes'])
for g in 'sdSDml':
 ds=paths(g)
 f=[read(p) for p in ds]
 r=[read(p,'route218') if (p/'route218.csv').exists() else [] for p in ds]
 print(g)
 for i,p in enumerate(ds):
  assert not compare(f[0],f[i],'id period scene city t x y z speed mach bank yaw pitch quality rt fx w h out_w out_h weather full_mirror mist_test low_power')
  if r[i]:
   assert [int(x['serial']) for x in r[i]]==list(range(1,len(f[i])+1))
  if g in 'sdl':
   if r[i]:print(p.parent.name,compare(r[0 if g=='l' else 1],r[i],'uploads charged'),compare(r[0 if g=='l' else 1],r[i],'planar hidden_sea'))
   continue
  a=read(p,'nora')
  b=read(ds[0 if g=='m' else 1],'nora')
  assert len(a)==len(f[i])==690 and not compare(a,b,'serial id t cx cy cz agl gear shot aircraft throttle') and not compare(f[i],a,'id t')
  if r[i]:
   assert not compare(a,r[i],'uploads planar serial') and all(x['charged_bytes']==y['charged'] for x,y in zip(a,r[i]))
   if r[i][0]['arm']=='B':assert [int(x['serial']) for x in r[i] if x['hidden_sea']=='1']==list(range(618,691))
  shots=[int(x['serial']) for x in a if x['shot']=='1']
  print(p.parent.name,'vs A1 #up,stream,skip deltas',*[len(compare(x,y,k)) for x,y,k in [(a,b,'uploads charged_bytes'),(f[i],f[0 if g=='m' else 1],'streaming'),(f[i],f[0 if g=='m' else 1],'skips')]])
  print('serial S/skip/thermal cumulative upl',[(j,''.join(f[i][j-1][k] for k in ('streaming','skips','thermal')),total(a,j)) for j in shots+[618,690]])
  print('tail S/skip',Counter((x['streaming'],x['skips']) for x in f[i][617:]),'tail uploads',[(x['serial'],x['uploads']) for x in a[617:] if int(x['uploads'])>0], '±3 upl',[[int(x['serial']) for x in a[j-4:j+3] if x['uploads']!='0'] for j in shots])
  if i==2: print('last before shots',[(max([int(x['serial']) for x in a[:j] if int(x['uploads'])] or [0]),j) for j in shots])
