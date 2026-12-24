import sys, numpy as np
from PIL import Image
S='/Volumes/SkyArcStorage/Diagnostics/Metal217/survey/'
def L(run,sub,i): return np.asarray(Image.open(f'{S}{run}/{sub}/{i}.png').convert('RGBA')).astype(np.int16)
def d(a,b):
    m=np.abs(a[...,:3]-b[...,:3]).max(-1); return m
for i in sys.argv[1:]:
    off=L('A-A-2-photo-hilloff','A',i); on=L('A-A-2-photo-hillon','A',i); h64=L('A-A-2-photo-hill64','A',i)
    a=d(off,h64); b=d(off,on); c=d(h64,on)
    A=a>0; B=b>0; C=c>0
    def s(m,x): 
        if not m.any(): return '0'
        y,xx=np.unravel_index(np.argmax(x),x.shape); return f'{int(m.sum())}/pk{int(x.max())}@({xx},{y}) gt8={int((x>8).sum())}'
    print(i,'off-64',s(A,a),'| off-on',s(B,b),'| 64-on',s(C,c),'| off-on&off-64 overlap',int((A&B).sum()), '| off-on minus off-64',int((B&~A).sum()))
