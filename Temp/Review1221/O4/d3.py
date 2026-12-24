import numpy as np, collections
from n575 import *
ML='/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/maclab/'
rd=lambda p:np.fromfile(p,np.uint8).reshape(H,W,4).astype(int)
f1=rd(ML+'d3cut01-f1/490-0001.bgra'); c=rd(ML+'d3cut01-split/490-0001.bgra'); d=(f1!=c).any(2); print('post diff px',d.sum())
A=aux('n62-N','490',0); k=A['key']; h=k!=0; pg=((k>>19)&31).astype(int); t=(k&0x7ffff).astype(int)
CUT=126467
Hq,Wq=H//2*2,W//2*2; X=np.arange(Wq)^1; Y=np.arange(Hq)^1
sl=lambda a:a[:Hq,:Wq]; pg,t,h,d=map(sl,(pg,t,h,d))
def batF(t): return t//248
def batC(t): return np.where(t<CUT,t//248,10**6+(t-CUT)//248)
def cond(B,tt,ix): # pair separated by batch boundary
    return B(tt)!=B(tt[ix])
sepF=np.zeros_like(d);xor=np.zeros_like(d);cross=np.zeros_like(d);near=np.zeros_like(d)
for ix in ((slice(None),X),(Y,slice(None))):
    ok=h&h[ix]&(pg==7)&(pg[ix]==7)&(t!=t[ix]); a=cond(batF,t,ix);b=cond(batC,t,ix)
    adj=np.abs(t-t[ix])<=2
    cross|=ok; near|=ok&adj; xor|=ok&adj&(a!=b)
tail=h&(pg==7)&(t>=CUT)
print('page7 tail px',tail.sum(),'cross',(cross&tail).sum(),'adjacent-index cross',(near&tail).sum(),'batch relation changes',(xor&tail).sum())
print('diff px in page7 tail',(d&tail).sum(),'of which cross',(d&cross&tail).sum(),'adjacent',(d&near&tail).sum(),'batch relation changes',(d&xor&tail).sum())
base=(xor&tail).sum()/max(1,(near&tail).sum()); hit=(d&xor&tail).sum()/max(1,(d&near&tail).sum())
print('share of batch-change among adjacent-cross: all %.3f  diff %.3f'%(base,hit))
