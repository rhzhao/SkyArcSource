# ON2 independent read-only AA/AB pass over existing Nora strip PNGs (q1 dusk). stdout only.
import glob, os, csv, numpy as np
from PIL import Image
N='/Volumes/SkyArcStorage/Diagnostics/Sprint217/stock/nora/'
A,B,A2=[N+x for x in ('A-1-1-strip-check','B-1-1-strip-check','A-1-1-strip-control')]
fr=sorted(int(os.path.basename(p)[6:10]) for p in glob.glob(A+'/frame-*.png'))
raw={r['frame']:r for r in csv.DictReader(open(B+'/raw.csv'))}
ld=lambda d,f: np.asarray(Image.open(f'{d}/frame-{f:04}.png').convert('RGB')).astype(np.int16)
tot={'AA':0,'AB':0,'A2B':0}; worst=[]
for f in fr:
    a,b,a2=ld(A,f),ld(B,f),ld(A2,f)
    r={}
    for k,(x,y) in {'AA':(a,a2),'AB':(a,b),'A2B':(a2,b)}.items():
        m=np.abs(x-y).max(axis=2); r[k]=(int((m>0).sum()),int(m.max()))
        tot[k]+= r[k][0]>0
    s=raw[str(f)]
    bonly=int(((np.abs(a-b).max(2)>0)&(np.abs(a-a2).max(2)==0)).sum())
    worst.append((r['AB'][1],f,r,s['skip'],s['planar'],bonly))
print('frames',len(fr),fr[0],fr[-1],'frames-with-diff',tot)
for w in sorted(worst,reverse=True)[:12]: print('peakAB',w)
print('skip frames',[(w[1],w[2],w[5]) for w in worst if w[3]=='1'])
