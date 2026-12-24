import numpy as np, collections
from n575 import *
from PIL import Image
a0,a1=img('n61-F',575,0),img('n61-F',575,1); d=(a0!=a1).any(2); pk=np.abs(a0-a1)[...,:3].max(2)
A=aux('n62-N',575,0); k=A['key']; has=k!=0
Z=np.fromfile(f'{M}n61-F/data/575-0000-mainZ.bin',np.float32).reshape(H,W)
g=np.fromfile(f'{M}n61-F/data/575-0000-globals.bin',np.float32); inv=g[16:32].reshape(4,4); eye=g[80:84]; org=g[84:88]
print('eye',eye,'origin',org,'sun',g[88:92])
ys,xs=np.mgrid[0:H,0:W]
nd=np.stack([(xs+.5)/W*2-1,1-(ys+.5)/H*2,Z,np.ones_like(Z)],-1).astype(np.float64)
p=nd@inv.astype(np.float64); P=p[...,:3]/p[...,3:]
P=P+ (org[:3])
# check vs facade local coordinate
loc=A['p']; e=has
print('recon-eye vs local', np.abs((P[e]-org[:3]-eye[:3])-loc[e]).max(0), np.median(np.abs((P[e]-org[:3]-eye[:3])-loc[e]),0))
nf=d&~has
print('nonfacade height hist',np.histogram(P[nf][:,1],bins=[-50,-9,0,1,3,6,10,20,40,80,200,1000]))
for j,i in list(zip(*np.nonzero(d&(pk>=64)))): print(i,j,'facade' if has[j,i] else 'other',pk[j,i],P[j,i].round(2),'dist',np.linalg.norm(P[j,i]-org[:3]-eye[:3]).round(1))
