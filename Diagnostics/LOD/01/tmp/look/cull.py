import sys
from PIL import Image
import numpy as np
run=sys.argv[1]
im=lambda d,s,a: np.asarray(Image.open(f'runs/{d}/{s}-{a}.png').convert('RGB')).astype(int)
for s,k in ((211,'a'),(325,'a'),(490,'b'),(565,'b')):
    t=im('final03'+k,s,'truth'); I=lambda a:im(run,s,a)
    print(s,'today same',(I('today')!=im('final03'+k,s,'today')).sum(),'1s same',(I('1s')!=im('final03'+k,s,'1s')).sum(),end=' ')
    for a,b in (('1','1s'),):
        m=np.abs(I(a)-I(b)).max(2)>4
        e=lambda x:round(float(np.sqrt(((I(x)-t)[m]**2).mean())),2) if m.any() else 0
        print(f'| {a} vs {b}: {m.sum()} px, rmse there {e(a)} / {e(b)}',end=' ')
    print()
