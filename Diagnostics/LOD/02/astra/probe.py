import numpy as np,sys
def view(s):
 a=next(l for l in open('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs/D1/data/views.csv') if l.startswith(str(s)+',')).split(',')
 return np.array(a[3:6],float),np.array(a[6:9],float),np.array([int(x,16) for x in a[9].split()],np.uint32).view('f').reshape(4,4)
def load(i,d='orig'):
 b=np.memmap('data/%s/page%02d.lod'%(d,i),'I','r');n,m,k,l,_,_,e,_=map(int,b[2:10]);c=b[10:10+18*n].reshape(-1,18);o=10+18*n;t=b[o:o+m*4].reshape(-1,4);o+=4*m;p=b[o:o+k*3].view('f').reshape(-1,3);o+=k*3
 r=np.memmap('data/pages/page%02d.bin'%i,'I','r');v=r[5:5+11*int(r[2])].view('f').reshape(-1,11)
 return c,t,p,v,np.r_[b[o:o+l],b[o+l::4]]
def cut(c,eye,h=1081):
 f=c.view('f')
 def ok(j,k):return f[:,k]*(h*2.8239129/2)<=np.maximum(.55,np.linalg.norm(f[:,j:j+3]-eye,axis=1)-f[:,j+3])
 return ok(4,12)&~ok(8,13)
def screen(p,s=211):
 o,e,m=view(s);q=np.einsum('...i,ij->...j',p-o,m[:3])+m[3];return np.concatenate([q[...,:2]/q[...,3:]*[768,-540.5]+[768,540.5],q[...,3:]],-1)
if __name__=='__main__':
 for i in range(23):
  c,t,p,v,a=load(i,sys.argv[1] if len(sys.argv)>1 else 'orig');f=c.view('f');q=screen(f[:,:3]);ids=np.where(cut(c,view(211)[1])&(q[:,2]>0)&(np.linalg.norm(q[:,:2]-[505,775],axis=1)<50+2000*f[:,3]/q[:,2]))[0]
  for j in ids:
   u,n=c[j,14:16];b=t[u:u+n];b=b[b[:,3]!=4294967295];x=p[b[:,:3]];w=screen(x)
   for z in np.where((w[:,:,0].min(1)<523)&(w[:,:,0].max(1)>485)&(w[:,:,1].min(1)<790)&(w[:,:,1].max(1)>760)&(w[:,:,2].min(1)>0)&(np.ptp(w[:,:,0],axis=1)>5))[0]:
    print(i,j,c[j,16],b[z],w[z].round(1).flatten(),v[a[b[z,3]],3:],x[z].flatten())
