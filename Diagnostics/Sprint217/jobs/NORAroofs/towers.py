"""Identify east-shore towers using district 04 shell IDs, report actual face maxima."""
from decode import decode, np, Path
import csv
p,s=decode(4)
f=p.mean(1)
idx=np.nonzero((f[:,0]>2850)&(f[:,0]<3250)&(f[:,2]>-3660)&(f[:,2]<-2850)&(p[:,:,1].max(1)>=80))[0]
ss=[70,74,77,81,85,90,94,97,102,124,129,198,201,210,214,218,222,228,232,236,240,276,280,281]
last=[73,76,80,84,89,93,96,101,106,128,131,200,203,213,217,221,224,231,235,239,242,278,280,281]
ix=np.array(ss)[((f[idx,None,0]-s[ss,0])**2+(f[idx,None,2]-s[ss,2])**2).argmin(1)]
# The north edge of tower 85 is marginally closer to the southern edge of
# 281 than to 85's centre. It belongs to 85's contiguous batch.
ix[(idx>=548884)&(idx<570120)]=85
assert ix[np.r_[True,ix[1:]!=ix[:-1]]].tolist()==ss
rows=[]
for a,b in zip(ss,last):
    sel=idx[ix==a]
    q=p[sel]
    top=q[:,:,1].max()
    u,v=np.unravel_index(q[:,:,1].argmax(),q.shape[:2])
    x,z=q[u,v,[0,2]]
    lowX,_,lowZ=q.min((0,1))
    hiX,_,hiZ=q.max((0,1))
    shell=max(float(y)+float(h) for y,h in s[a:b+1, [1,4]])
    assert top>=shell
    rows.append([f'E{a:03}',s[a,0],s[a,2],top,x,z,lowX,hiX,lowZ,hiZ,shell,sel[u],v,sel[0],sel[-1],len(sel)])
with Path(__file__).with_name('east.csv').open('w',newline='') as fd:
    w=csv.writer(fd,lineterminator='\n')
    w.writerow('id,x,z,top_y,peak_x,peak_z,xmin80,xmax80,zmin80,zmax80,proxy_y,peak_face,vertex,first_face,last_face,faces80'.split(','))
    for r in sorted(rows,key=lambda t:t[2]):
        w.writerow([r[0]]+[f'{v:.6f}' for v in r[1:11]]+r[11:])
