"""table.py prefixA prefixB : four frames. rmse^2 = shift_std^2 + offset^2 holds exactly by the definition in lod01_quality.
Second part: rmse inside the three defect boxes, for the mean over the shifts and for the single unshifted frame."""
import sys,csv,numpy as np
from PIL import Image
R='/Volumes/SkyArcStorage/Diagnostics/LOD/02/opus/runs/';A,B=sys.argv[1:3]
rd=lambda r:{x['arm']:x for x in csv.DictReader(open(f'{R}{r}/quality.csv'))}
f=lambda x:(float(x['rmse_to_truth']),float(x['shift_std']),max(0,float(x['rmse_to_truth'])**2-float(x['shift_std'])**2)**.5,int(x['main_tris']),int(x['mirror_tris']))
T={}
for p in ('211','325','490','565'):
    a,b=rd(A+p),rd(B+p);t=f(a['today']);print(p,'today rmse %.4f std %.4f offset %.4f main %d mirror %d'%t)
    for k in ('0.5','1'):
        x,y=f(a[k]),f(b[k]);T.setdefault(k,[]).append((x,y))
        print('  %-3s rmse %.4f -> %.4f  std %.4f -> %.4f  offset %.3f -> %.3f  main %d -> %d (%+.1f%%)  mirror %d -> %d (%+.1f%%)'%(k,x[0],y[0],x[1],y[1],x[2],y[2],x[3],y[3],100*(y[3]/x[3]-1),x[4],y[4],100*(y[4]/x[4]-1)))
for k,v in T.items():
    v=np.array(v);s=v.sum(0);print(k,'all four: main %d -> %d (%+.1f%%), mirror %d -> %d (%+.1f%%)'%(s[0,3],s[1,3],100*(s[1,3]/s[0,3]-1),s[0,4],s[1,4],100*(s[1,4]/s[0,4]-1)))
im=lambda r,n,b:np.asarray(Image.open(f'{R}{r}/{n}.png').convert('RGB')).astype(float)[b[1]:b[1]+b[3],b[0]:b[0]+b[2]]
e=lambda x,y:((x-y)**2).mean()**.5
for n,p,b in (('A',211,(465,750,80,50)),('B',325,(1415,380,80,50)),('C',325,(1115,528,80,50))):
    t=im(A+str(p),f'{p}-truth',b)
    for suf in ('-mean',''):
        print(n,'mean ' if suf else 'still','today %.2f'%e(im(A+str(p),f'{p}-today{suf}',b),t),*('| %s: %.2f -> %.2f'%(k,e(im(A+str(p),f'{p}-{k}{suf}',b),t),e(im(B+str(p),f'{p}-{k}{suf}',b),t)) for k in ('0.5','1')))
