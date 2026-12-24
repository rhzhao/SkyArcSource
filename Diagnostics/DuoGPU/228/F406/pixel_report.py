from collect import *
from check_pair import fixed
import numpy as np
from PIL import Image
import fixed as photos
def analyze(k,p,arm):
    l=photos.checked(k,p,'F')
    r=photos.checked(k,p,arm)
    report=photos.diff(l,r)
    out=[]
    for j in range(1,6):
        paths=[P/'runs'/e['name']/'data'/f'Nora-{j:02}.png' for e in (l,r)]
        with Image.open(paths[0])as a, Image.open(paths[1])as b:
            require(a.size==b.size==(2853,2007),'resolution')
            aa,bb=[np.asarray(v.convert('RGBA'),np.int16) for v in (a,b)]
        delta=np.abs(aa-bb)
        d=delta.max(axis=2)
        y,x=np.nonzero(d)
        require(len(y)==report['diff'][j-1],'different comparison')
        ext=int(d.max())
        i,jj=np.unravel_index(d.argmax(),d.shape)
        peak=[int(jj),int(i)] if ext else []
        r0=aa[i,jj].tolist() if ext else []
        r1=bb[i,jj].tolist() if ext else []
        out.append(dict(scene=f'{(k-4)*10+p*5+j:02}',period=p,arm=arm,changed=len(x),peak=ext,over1=int((d>1).sum()),over5=int((d>5).sum()),sample=peak,before=r0,after=r1,sha_left=sha(paths[0]),sha_right=sha(paths[1])))
    return out
if __name__=='__main__':
    k,p,arm=sys.argv[1:]
    rs=analyze(int(k),int(p),arm)
    file=P/f'R{k}'/f'{arm}-{p}-pixel.csv'
    if not file.exists():output(file,rs)
    print(arm,p,sum(x['changed']for x in rs),max(x['peak']for x in rs),sum(x['over5']for x in rs))
