from audit import *
# The raster has a remainder on the bottom and right. Omit one border tile on every side for motion estimation.
Y,X=np.mgrid[1:24,1:34].reshape(2,-1)*80
def pyramid(im):
 l=im.convert('L').crop((0,0,2800,2000))
 return {s:np.asarray(l.reduce(s),np.int16) for s in (16,8,4)}
def offsets(s,r):
 dy,dx=np.mgrid[-r:r+1,-r:r+1].reshape(2,-1)*s
 return np.stack([dx,dy],-1)
def blocks(p,s,v):
 h=80//s
 slab=np.lib.stride_tricks.sliding_window_view(p[s],(h,h))
 return slab[(Y[:,None]+v[:,:,1])//s,(X[:,None]+v[:,:,0])//s]
zero=np.zeros((len(Y),1,2),dtype=np.int32)
def fit(a,b,c):
 for s in (16,8,4):
  if s==16:
   v=zero+offsets(s,4)
  else:
   v=np.clip((best[:,:,None,:]+offsets(s,1)).reshape(len(Y),-1,2),-80,80)
  diff=blocks(b,s,zero)
  left=blocks(a,s,-v)
  right=blocks(c,s,v)
  score=np.abs(left-diff).mean((2,3))+np.abs(right-diff).mean((2,3))+0.002*np.abs(v).sum(2)
  if s==16:
   top=score.argsort(axis=1)[:,:2]
   best=np.concatenate([np.take_along_axis(v,top[:,:,None],axis=1),zero],axis=1)
  else:
   idx=score.argmin(axis=1)
   best=v[np.arange(len(Y)),idx][:,None]
 d1=(diff-blocks(a,s,-best))[:,0];d2=(diff-blocks(c,s,best))[:,0]
 vals=[(np.abs(d1)+np.abs(d2)).mean((1,2))/2,
       np.minimum(np.abs(d1),np.abs(d2)).__mul__((np.abs(d1-d2)<=12)&((d1*d2.astype(np.int32))>0)).mean((1,2)),
       np.abs((d1+d2).mean((1,2))*.5),
       np.abs(d1.mean((1,2))),
       np.abs(d2.mean((1,2)))]
 return best[:,0],vals
def main():
 detail=[];summary=[]
 for lab,rr in itertools.groupby(rows,key=lambda r:r['label']):
  if lab.endswith('/L') or not lab.startswith(('Dome','East')):continue
  a=b=None
  print(lab,flush=True)
  for r in rr:
   n=int(r['file'][6:-4])
   c=pyramid(read(r))
   if a is not None:
    v,vals=fit(a,b,c)
    for i,(x,y) in enumerate(zip(X,Y)):
     detail.append([lab,n-1,x,y,*v[i],*[round(m[i],3) for m in vals]])
    summary.append([lab,n-1,*[round(m.mean(),3) for m in vals],*[z for m in vals for z in (round(m.max(),3),X[m.argmax()],Y[m.argmax()])]])
   a,b=b,c
 fields='mae pulse curvature incoming outgoing'
 write('tiles.csv','label frame x y dx dy '+fields,detail)
 write('motion.csv','label frame '+fields+' '+' '.join(t+q for t in fields.split() for q in ('Peak','X','Y')),summary)
if __name__=='__main__':main()
