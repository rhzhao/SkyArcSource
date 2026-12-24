import os, numpy as np, collections
from PIL import Image
from pathlib import Path
out=Path(os.environ["TMPDIR"])
def path(mode,c,name):
    return Path(mode+c)/c/name
def load(mode,c,name):
    return np.fromfile(path(mode,c,name),'u4').reshape(1081,1536)
def components(coords):
    points=set(coords)
    while points:
        q=[points.pop()]
        f=[]
        while q:
            p=q.pop()
            f.append(p)
            for i in range(p[0]-1,p[0]+2):
                for j in range(p[1]-1,p[1]+2):
                    if (i,j) in points: points.remove((i,j)); q.append((i,j))
        xs,ys=zip(*f)
        yield len(f),min(xs),min(ys),max(xs),max(ys)
def im(arr):
    return Image.frombytes("RGB",(1536,1081),arr.tobytes(),"raw","BGRX")
names={mode: sorted(f.name for f in path(mode,'A','').glob('*.bgra')) for mode in ['still','move']}
for mode in names:
    for name in names[mode]:
        a=load(mode,'A',name)
        res=[]
        common=[]
        for c in 'NTZ':
            b=load(mode,c,name)
            y,x=np.nonzero(a!=b)
            d=np.abs(a[y,x].view(np.uint8).reshape(-1,4).astype(int)-b[y,x].view(np.uint8).reshape(-1,4)).max(1)
            objs=sorted(components(zip(x[d>8].tolist(),y[d>8].tolist())), reverse=True)
            common.append(set(zip(x[d>8],y[d>8])))
            if len(d):
                z=d.argmax()
                res.append((c,len(d),int(max(d)),int(x[z]),int(y[z]),len(common[-1]),objs[:3]))
        print(mode, name, len(set.intersection(*common)),res)
        if mode=='still' or name.endswith(('3333.bgra','3433.bgra','3833.bgra')):
            canvas=Image.new('RGB',(1536,1080))
            for i,c in enumerate('ANTZ'):
                canvas.paste(im(load(mode,c,name)).resize((768,540)),((i%2)*768,(i//2)*540))
            canvas.save(out/(name[:-5]+'.'+mode+'.png'))
