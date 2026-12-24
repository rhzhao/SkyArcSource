"""Pixel-wise tilt of the visible geometric normal between source and cut. tilt.py loddir serial tau box [rgbk filter k]"""
from pick import *
d,s,tau,b=sys.argv[1],int(sys.argv[2]),float(sys.argv[3]),tuple(map(int,sys.argv[4].split(',')))
pg=[int(x) for x in sys.argv[5].split(',')];mat=float(sys.argv[6])
z0,w0,P,V=raster(R+'data/'+d,s,0,b,pg);z1,w1,_,_=raster(R+'data/'+d,s,tau,b,pg)
sun=np.array([float(x) for x in sys.argv[7].split(',')]) if len(sys.argv)>7 else None
m=np.isfinite(z0)&np.isfinite(z1);rows=[]
for y,x in zip(*np.where(m)):
    p,c,t=w0[y,x];q,e,u=w1[y,x]
    if p!=q or attr(P[p],t)[0][6]!=mat or attr(P[q],u)[0][6]!=mat: continue
    n0,a0,_=normal(P[p],[t],V[1]);n1,a1,x1=normal(P[q],[u],V[1])
    L=np.linalg.norm(x1[0]-np.roll(x1[0],1,0),axis=1).max()
    ang=np.degrees(np.arccos(np.clip(abs(n0[0]@n1[0]),-1,1)))
    r=[x+b[0],y+b[1],ang,a1[0]**.5,2*a1[0]/L,P[q].f[e,12],P[q].c[e,16],z1[y,x]-z0[y,x],a0[0]**.5]
    if sun is not None: r+= [max(0,n0[0]@sun),max(0,n1[0]@sun)]
    rows.append(r)
r=np.array(rows);np.save(R+f'tmp/tilt_{d}_{s}_{tau}.npy',r)
print(len(r),'px','levels',dict(zip(*np.unique(r[:,6],return_counts=True))))
for n,i in [('angle deg',2),('new sqrt(area) m',3),('new width m',4),('own error m',5),('depth shift m',7),('old sqrt(area) m',8)]+([('N.L old',9),('N.L new',10)] if sun is not None else []): print(f'{n:18}',np.round(np.percentile(r[:,i],[5,25,50,75,95,100]),3))
if sun is not None: print('|d N.L|',np.round(np.percentile(abs(r[:,9]-r[:,10]),[5,25,50,75,95,100]),3))
