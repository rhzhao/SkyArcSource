"""Where did a change help or hurt? worst.py runA runB serial arm [n] : 16 px blocks, |mean picture - truth| B minus A"""
import sys,numpy as np
from PIL import Image,ImageFilter
R='/Volumes/SkyArcStorage/Diagnostics/LOD/02/opus/runs/';A,B,s,arm=sys.argv[1:5];n=int(sys.argv[5]) if len(sys.argv)>5 else 8
im=lambda r,k:np.asarray(Image.open(f'{R}{r}/{s}-{k}.png').filter(ImageFilter.GaussianBlur(1))).astype(float)
def block(r):
    d=((im(r,arm+'-mean')-im(r,'truth'))**2).mean(2)[:1072];return d.reshape(67,16,96,16).mean((1,3))
a,b=block(A),block(B);t=block(A) if False else ((im(A,'today-mean')-im(A,'truth'))**2).mean(2)[:1072].reshape(67,16,96,16).mean((1,3))
print(f'{s} {arm}: blurred rmse today {t.mean()**.5:.3f}  {A} {a.mean()**.5:.3f}  {B} {b.mean()**.5:.3f}   blocks better by >1 {int((a**.5-b**.5>1).sum())} worse by >1 {int((b**.5-a**.5>1).sum())}')
d=b**.5-a**.5
for name,o in (('worse',np.argsort(-d.ravel())),('better',np.argsort(d.ravel()))): print(' ',name,[(int(k%96*16),int(k//96*16),round(float(d.ravel()[k]),1)) for k in o[:n]])
