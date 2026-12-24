import sys,csv,json;sys.path.insert(0,'graphics/tools/kovik');sys.argv=['x','../base']
import registry237 as R, numpy as np, io, contextlib
with contextlib.redirect_stdout(io.StringIO()): old,live,keys,ids,shapes,out,cells,blob=R.measure()
bad=[]
for k,b in out.items():
    x=b['axis'];z=np.array([-x[1],x[0]]);c=np.array([b['center']+x*u*b['half'][0]+z*v*b['half'][1] for u,v in((0,0),(1,1),(1,-1),(-1,1),(-1,-1))])
    g=R.terrain(c); ring=R.terrain(np.vstack(shapes[k]))
    if abs(b['base']-g.min())>=1: bad.append((k,round(b['base'],2),g.round(2).tolist(),'ring',ring.min().round(2),ring.max().round(2),'foot',round(b['foot'],2),R.signed(shapes[k],c).round(1).tolist()))
print(len(bad));[print(*x) for x in bad[:40]]
f=np.array([b['foot']-b['base'] for b in out.values()]);print('mesh foot minus base',np.percentile(f,[0,1,5,50,95,99,100]).round(2)); print([(k,round(b['foot']-b['base'],2)) for k,b in out.items() if b['foot']-b['base']>.6][:20])
print('slope under footprint',np.percentile([b['slope'] for b in out.values()],[50,95,99,100]).round(2))
# lake next to the lakeside sample
S=np.fromfile('graphics/assets/atlas148/grade.f32','<f4').reshape(322,292,2)
c=out['04-df289f8e48']['center'];j,i=np.nonzero(np.isfinite(S[:,:,1])&(S[:,:,1]>S[:,:,0]+.3));d=np.hypot(i*16+64-c[0],j*16-5536-c[1]);print('open water post nearest',d.min(),i[d.argmin()]*16+64,j[d.argmin()]*16-5536)
