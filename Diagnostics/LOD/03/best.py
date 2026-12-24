"""Where did a change help or hurt most? best.py old_run new_run cond frame [n]"""
import sys,numpy as np
from PIL import Image
o,n,c,f=sys.argv[1:5]; m=int(sys.argv[5]) if len(sys.argv)>5 else 3
L=lambda r,a: np.asarray(Image.open(f'runs/{r}/{c}-{int(f):04d}-{a}-soft.png').convert('RGB')).astype(float)
t=L(n,'truth')
def b(x):
    e=((x-t)**2).mean(2); h,w=e.shape; h//=48; w//=48
    return np.sqrt(e[:h*48,:w*48].reshape(h,48,w,48).mean((1,3)))
A,B,T=b(L(o,'g1')),b(L(n,'g1')),b(L(n,'today'))
print(c,f,'rmse old %.3f new %.3f today %.3f'%tuple(np.sqrt(((x-t)**2).mean()) for x in (L(o,'g1'),L(n,'g1'),L(n,'today'))))
for name,d in (('better',A-B),('worse',B-A)):
    for i in np.argsort(-d,axis=None)[:m]:
        y,x=divmod(i,d.shape[1]); print(' ',name,x*48,y*48,'old %.1f new %.1f today %.1f'%(A[y,x],B[y,x],T[y,x]))
