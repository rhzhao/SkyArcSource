import sys,numpy as np,itertools
sys.path.insert(0,'tools'); import trim
a=np.fromfile('../../frozen/graphics/assets/grove.rgba8',np.uint8).reshape(1024,1024,4)[:,:,3]
A=40
ang=np.arange(A)*2*np.pi/A
N=np.stack([np.cos(ang),np.sin(ang)],1)
def best_quad(pts):
    h=np.array(trim.hull(pts))
    d=(h@N.T).max(0)  # support: n.x<=d
    best=1e9
    # unit square constraints are checked on vertices
    for i in range(A):
      for j in range(i+1,A):
        if (ang[j]-ang[i])>=np.pi: break
        for k in range(j+1,A):
          if (ang[k]-ang[j])>=np.pi: break
          for l in range(k+1,A):
            if (ang[l]-ang[k])>=np.pi or (ang[i]+2*np.pi-ang[l])>=np.pi: continue
            idx=[i,j,k,l]; V=[]
            ok=True
            for m in range(4):
              p,q=idx[m],idx[(m+1)%4]
              M=np.array([N[p],N[q]]); v=np.linalg.solve(M,[d[p],d[q]])
              if v.min()<-1e-6 or v.max()>1+1e-6: ok=False;break
              V.append(v)
            if not ok: continue
            V=np.array(V); x,y=V[:,0],V[:,1]
            ar=.5*abs(np.dot(x,np.roll(y,-1))-np.dot(y,np.roll(x,-1)))
            best=min(best,ar)
    return best
for t in [0,5,17,40,50]:
    tile=a[t//8*112:t//8*112+112,t%8*128:t%8*128+128]
    f=trim.footprints(tile,127.,111.,0.,0.)
    print(t,round(trim.area(trim.trapezoid(f)),3),round(best_quad(f),3),flush=True)
