"""Second derivation in numpy plus comparison with archived lists. Read-only outside r2."""
import csv,numpy as np
from pathlib import Path
from collections import defaultdict
rd=lambda p:list(csv.DictReader(open(p))); D=rd('draws.csv'); V=rd('views.csv')
prior={(int(r['serial']),int(r['page']),int(r['first']),int(r['end'])):r['tilebox_off']for r in rd('../draws-all.csv')}
S={int(v['serial'])for v in V}; mine={(int(r['serial']),int(r['page']),int(r['first']),int(r['end'])):r['tilebox_off']for r in D}
assert {k for k in prior if k[0]in S}==set(mine); diff=[k for k in mine if prior[k]!=mine[k]]
print('frames',len(S),'draw identities equal round one',len(mine),'tilebox_off differences',len(diff),diff[:4])
B={(int(r['page']),int(r['tile'])):np.array([float(r[k])for k in('x0','y0','z0','x1','y1','z1')])for r in rd('boxes.csv')}
M={int(v['serial']):(np.frombuffer(bytes.fromhex(v['vp_f32_hex']),'>f4').astype(float).reshape(4,4),np.array([float(v[k])for k in('px','py','pz')]))for v in V}
bad=more=n=0
for r in D:
    vp,o=M[int(r['serial'])]; ok=True
    for t in range(int(r['tile_first']),int(r['tile_end'])):
        b=B[int(r['page']),t]; c=np.array([[b[0+3*(q&1)],b[1+3*(q>>1&1)],b[2+3*(q>>2&1)]]for q in range(8)])-o
        q=np.c_[c,np.ones(8)]@vp; e=np.stack([q[:,3]+q[:,0],q[:,3]-q[:,0],q[:,3]+q[:,1],q[:,3]-q[:,1]])
        if not (e<0).all(1).any(): ok=False;break
    n+=1; bad+=(r['tilebox_off']=='1')and not ok; more+=ok and r['tilebox_off']=='0'
print('numpy corners, no margin:',n,'draws, unsafe skips',bad,'extra skips lost to the margin',more); assert not bad
o={int(r['serial']):r for r in rd('../../../maclab/fmobile01/observed.csv')}
g=max(abs(np.float32(o[int(v['serial'])][k])-np.float32(v[k]))for v in V if int(v['serial'])in o for k in('eye_x','eye_y','eye_z','px','py','pz'))
print('camera versus archived Mac F run, five points, largest coordinate gap',float(g))
sk={(int(r['serial']),int(r['page']),int(r['first']),int(r['end']))for r in rd('skip_mask.csv')}
assert sk=={k for k,v in mine.items()if v=='1'}; import re
assert sk=={tuple(map(int,x))for x in re.findall(r'\((\d+), (\d+), (\d+), (\d+)\),',open('skip_mask.rs').read())}
F=rd('frames.csv'); out=[]
for w,f in(('five_points',[r for r in F if int(r['serial'])in(211,325,490,565,610)]),('town289_348',[r for r in F if r['set']=='town289_348']),('east520_579',[r for r in F if r['set']=='east520_579']),('all123',F)):
    s=lambda k:sum(int(r[k])for r in f); ids={int(r['serial'])for r in f}; t=sorted(int(r['skip_tris'])for r in f)
    out.append(dict(window=w,frames=len(f),draws=s('draws'),tris=s('tris'),skip_draws=s('skip_draws'),skip_draw_pct=round(100*s('skip_draws')/s('draws'),3),skip_tris=s('skip_tris'),skip_tri_pct=round(100*s('skip_tris')/s('tris'),4),frames_with_skip=sum(x>0 for x in t),skip_tris_median=t[len(t)//2],skip_tris_max=t[-1],possible_draws=s('possible_draws'),possible_tri_pct=round(100*s('possible_tris')/s('tris'),4),pages=' '.join(map(str,sorted({k[1]for k in sk if k[0]in ids})))))
with open('summary.csv','w')as h:
    q=csv.DictWriter(h,out[0]);q.writeheader();q.writerows(out)
for r in out:print(r)
for w,a,b in(('town',289,348),('east',520,579)):
    on=off=ch=0
    for i in range(a+1,b+1):
        x={k[1:]:v for k,v in mine.items()if k[0]==i-1};y={k[1:]:v for k,v in mine.items()if k[0]==i}
        for k in x.keys()&y.keys():on+=x[k]=='0'and y[k]=='1';off+=x[k]=='1'and y[k]=='0'
        ch+=x.keys()!=y.keys()
    print(w,'same draw starts skipping',on,'returns',off,'frame pairs whose draw list itself changes',ch)
print('five points',[(r['serial'],r['draws'],r['skip_draws'],r['skip_tris'],r['kept_draws'])for r in F if int(r['serial'])in(211,325,490,565,610)])
p=defaultdict(lambda:[0,0])
for r in D:
    if r['tilebox_off']=='1':p[r['set'],r['page']][0]+=1;p[r['set'],r['page']][1]+=int(r['tris'])
print(dict(p)); c=rd('cpu.csv'); print('CPU extra as share of base',round(np.median([float(r['delta_ns_per_frame'])/float(r['base_ns_per_frame'])for r in c]),2))
