import numpy as np, sys
from PIL import Image, ImageDraw
D='/Volumes/SkyArcStorage/Temp/Battle/1-10/blocks.txt'
a=np.loadtxt(D); W,H=460,430
cs=sorted(set(a[:,1])); sheet=Image.new('RGB',(W*len(cs),H*3))
sun=np.array([.75,.75,.5]);sun/=np.linalg.norm(sun)
def rot(q):
    x,y,z,w=q
    return np.array([[1-2*(y*y+z*z),2*(x*y-z*w),2*(x*z+y*w)],[2*(x*y+z*w),1-2*(x*x+z*z),2*(y*z-x*w)],[2*(x*z-y*w),2*(y*z+x*w),1-2*(x*x+y*y)]])
eye=np.array([.45,.42,.85]);eye/=np.linalg.norm(eye)
R=np.cross([0,1,0],eye);R/=np.linalg.norm(R);U=np.cross(eye,R)
for n in range(3):
  top=a[a[:,0]==n]; size=[34,64,110][n]; mid=np.array([0,[7,4,42][n],0])
  for j,c in enumerate(cs):
    z=np.full((H,W),-1e9); img=np.tile(np.array([.30,.36,.30]),(H,W,1))
    s=W/size
    for r in top[top[:,1]==c]:
      M=rot(r[8:12]); p=r[2:5]-mid; h=r[5:8]
      for ax in range(3):
        for sg in(-1,1):
          nn=M[:,ax]*sg
          if nn@eye<=1e-6: continue
          o=p+nn*h[ax]; b,d=[(ax+1)%3,(ax+2)%3]; e1=M[:,b]*h[b]; e2=M[:,d]*h[d]
          A=np.array([[e1@R,e2@R],[e1@U,e2@U]]); det=np.linalg.det(A)
          if abs(det)<1e-9: continue
          ox,oy=o@R,o@U; ex=abs(e1@R)+abs(e2@R); ey=abs(e1@U)+abs(e2@U)
          x0=max(0,int((ox-ex)*s+W/2)); x1=min(W,int((ox+ex)*s+W/2)+2); y0=max(0,int(H/2-(oy+ey)*s)); y1=min(H,int(H/2-(oy-ey)*s)+2)
          if x0>=x1 or y0>=y1: continue
          X,Y=np.meshgrid((np.arange(x0,x1)+.5-W/2)/s-ox,(H/2-np.arange(y0,y1)-.5)/s-oy)
          u=(A[1,1]*X-A[0,1]*Y)/det; v=(-A[1,0]*X+A[0,0]*Y)/det
          dep=o@eye+u*(e1@eye)+v*(e2@eye)
          m=(abs(u)<=1)&(abs(v)<=1)&(dep>z[y0:y1,x0:x1])
          z[y0:y1,x0:x1][m]=dep[m]
          img[y0:y1,x0:x1][m]=r[12:15]*(.35+1.5*max(0,nn@sun)+.25*max(0,nn[1]))
    im=Image.fromarray((np.clip(img*1.2,0,1)**(1/2.2)*255).astype('uint8'))
    ImageDraw.Draw(im).text((8,8),f'{["18m brick","12m sheet works","90m curtain wall"][n]}  collapse {c}',fill='white')
    sheet.paste(im,(j*W,n*H))
sheet.save(sys.argv[1])
