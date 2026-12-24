from probe import *
from PIL import Image
c,t,p,v,a=load(1)
sun=np.array([.63,.92,.42]);sun/=np.linalg.norm(sun)
r=np.loadtxt('orig-risk.csv',delimiter=',',skiprows=1)
ids=r[(r[:,0]==1)&np.isin(r[:,1],[2272,2275]),3].astype(int)
X,Y=np.meshgrid(np.arange(492,526)+.5,np.arange(759,789)+.5)
xy=np.c_[X.ravel(),Y.ravel(),np.ones(X.size)]
def get(d,k='1'):return np.array(Image.open(f'runs/{d}/211-{k}.png'),float)[759:789,492:526,:3].reshape(-1,3)
b=get('base');truth=get('base','truth');today=get('base','today');iso=get('isolate')
N=np.cross(p[88254]-p[88251],p[88255]-p[88251]).astype(float);N/=np.linalg.norm(N)
print('normal',N,'cos',N@sun,'threshold',.58*(N@sun))
hits=np.zeros(X.size,bool);coverage=hits.copy()
for j in ids:
 x=p[t[j,:3]].astype(float);w=screen(x);uv=np.einsum('ij,jk->ik',xy,np.linalg.inv(np.c_[w[:,:2],np.ones(3)]))
 mask=uv.min(1)>=0;uv/=w[:,2];uv/=uv.sum(1)[:,None];q=np.einsum("ij,jk->ik",uv,x)+[0,.12,0]
 ray=np.einsum("ij,j->i",p[88251]-q,N)/(sun@N);pt=q+ray[:,None]*sun
 h=np.zeros(X.size,bool)
 for k in range(79200,80200):
  if t[k,3]==4294967295:continue
  z=p[t[k,:3]].astype(float)
  if abs((z-p[88251])@N).max()>.005:continue
  A=np.c_[z[:,0:2],np.ones(3)]
  if abs(np.linalg.det(A))<1e-5:continue
  h|=np.einsum("ij,jk->ik",np.c_[pt[:,:2],np.ones(X.size)],np.linalg.inv(A)).min(1)>=0
 assert np.isfinite(uv).all() and np.isfinite(ray).all()
 hits|=mask&h&(ray>=.58);coverage|=mask
print('coverage,hit',coverage.sum(),hits.sum())
for d,x in [('base',b),('isolate',iso),('today',today),('gate',get('gate'))]+[(d,get(d)) for d in sys.argv[1:]]:
 for m in [hits,coverage&~hits]:
  print(d,len(x[m]),'mean red',round(x[m,0].mean(),1),'red deficit>30',((np.minimum(truth[m,0],today[m,0])-x[m,0])>30).sum(),'rmse',round(np.sqrt(((x[m]-truth[m])**2).mean()),2))
