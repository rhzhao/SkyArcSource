from pathlib import Path
import hashlib, csv, itertools, io, sys
from PIL import Image,ImageChops
import numpy as np
root=Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/images/blind/01')
idx=root/'index.csv'
sha=lambda b:hashlib.sha256(b).hexdigest()
assert sha(idx.read_bytes())=='c302d11b57616184b7642c7b99dd0afc3e331f07c96c239feed9bade9a2c65b2'
groups={}
for row in csv.DictReader(idx.open()):
    s,t,g=row['label'].split('/')
    f=row['file']
    assert g not in groups.setdefault((s,t,f),{})
    groups[s,t,f][g]=row['sha256']
def main(which):
    with open(which+'-pairs.csv','w') as p,open(which+'-frames.csv','w') as a,open(which+'-points.csv','w') as c:
        wp,wa,wc=map(csv.writer,(p,a,c))
        wp.writerow('set time file a b pixels diff max x y boxInclusive gt1 gt4 gt16 gt64 sumAbsRGBA'.split())
        wa.writerow('set time file groups sha256 width height alphaMin alphaMax meanR meanG meanB'.split())
        wc.writerow('set time file x y max rgbaByGroup'.split())
        for (s,t,f),hashes in groups.items():
            if (s in ('Survey','Nora')) != (which=='main'): continue
            ims={}
            for g,h in hashes.items():
                b=(root/s/t/g/f).read_bytes()
                assert sha(b)==h
                if h in ims:continue
                im=Image.open(io.BytesIO(b)); assert im.mode=='RGBA'
                im.load();ims[h]=im
                w,l=im.size
                gg=''.join(k for k,v in hashes.items() if v==h)
                wa.writerow([s,t,f,gg,h,w,l,*im.getextrema()[3],*[round(np.mean(np.asarray(ch)),4) for ch in im.split()[:3]]])
            assert len(set(im.size for im in ims.values()))==1
            result={};u=np.zeros((l,w),dtype='uint8')
            for i,j in itertools.combinations(hashes,2):
                h,k=sorted((hashes[i],hashes[j]))
                if (h,k) not in result:
                    data=[0,0,'','','',0,0,0,0,0]
                    if h!=k:
                        d=np.asarray(ImageChops.difference(ims[h],ims[k]))
                        m=np.maximum(np.maximum(d[:,:,0],d[:,:,1]),np.maximum(d[:,:,2],d[:,:,3]))
                        np.maximum(m,u,out=u)
                        if m.max():
                            y,x=np.unravel_index(m.argmax(),m.shape)
                            yy,xx=np.nonzero(m)
                            data=[len(xx),m[y,x],x,y,(xx.min().item(),yy.min().item(),xx.max().item(),yy.max().item()),*[np.count_nonzero(m>k1) for k1 in [1,4,16,64]],d.sum()]
                    result[h,k]=data
                wp.writerow([s,t,f,i,j,w*l,*result[h,k]])
            n=np.count_nonzero(u)
            print(s,t,f,len(ims),n,u.max(),flush=True)
            if n:
                mask=u>0 if n<100000 else u==u.max()
                for y,x in zip(*np.nonzero(mask)):
                    v=' '.join(''.join(g for g,v in hashes.items() if v==h)+'='+','.join(map(str,im.getpixel((int(x),int(y))))) for h,im in ims.items())
                    wc.writerow([s,t,f,x,y,u[y,x],v])
if __name__=='__main__':main(sys.argv[1])
