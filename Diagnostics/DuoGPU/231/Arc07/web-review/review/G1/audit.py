"""Read-only scan of the paired PNGs from the web-review directory. No image output."""
from pathlib import Path
import csv,hashlib,io,json
from PIL import Image
import numpy as np
out=Path("review/G1")
def hashof(data): return hashlib.sha256(data).hexdigest()
early={(int(r['id']),r['side']):r for r in csv.DictReader(open('stage/evidence/display-files.csv')) if 271<=int(r['id'])<=275}
added={(int(r['id']),r['side']):r for r in csv.DictReader(open('qa/added.csv')) if 276<=int(r['id'])<=403}
plan={int(r['id']):r for r in json.load(open('qa/plan.json'))}
def get(n,s):
    key=(n,s)
    path=Path('stage/originals')/f'{n}-{s}.png'
    png=path.read_bytes()
    im=Image.open(io.BytesIO(png))
    assert im.mode=='RGBA',(path,im.mode)
    png_hash=hashof(png)
    rgba=hashof(im.tobytes())
    if n<=275:
        e=early[key]
        assert e['png']=='originals/'+path.name and png_hash==e['png_sha256'] and e['rgba_sha256']==rgba and (int(e['width']),int(e['height']))==im.size
        src,sha=e['original'],e['original_sha256']
    else:
        e=added[key]
        assert e['png']==path.name and png_hash==e['sha256']
        src,sha=e['source'],e['source_sha256']
        assert src==plan[n][s]['path'] and sha==plan[n][s]['sha']
    src_hash={'.png':lambda:png_hash,'.bgra':lambda:hashof(im.tobytes('raw','BGRA')),'.raw':lambda:rgba}[Path(src).suffix]() 
    assert src_hash==sha,(n,s,src_hash,sha)
    return np.asarray(im),{s+'_path':str(path),s+'_png_sha256':png_hash,s+'_rgba_sha256':rgba,s+'_source':src,s+'_source_sha256':sha}
def fmt(v): return ' '.join(str(int(i)) for i in v)
def stats(n):
    if n<=275:
        l=early[n,'L'];r=early[n,'R']
        assert (l['source'],l['serial'],l['layer'])==(r['source'],r['serial'],r['layer'])
        meta=dict(source=l['source'],serial=l['serial'],period='未知',layer=l['layer'],left='rep '+l['rep'],right='rep '+r['rep'],place='未知')
    else:
        meta={k:plan[n][k] for k in ['source','serial','period','layer','left','right','place']}
    a,lh=get(n,'L')
    b,rh=get(n,'R')
    assert a.shape==b.shape
    h,w,_=a.shape
    d=np.abs(a.astype(np.int16)-b)
    peak=d.max(axis=2).astype(np.uint8)
    yy,xx=np.nonzero(peak)
    cnt=len(yy)
    pmax=int(peak.max())
    ppos=np.argmax(peak)
    py,px=divmod(int(ppos),w)
    cmax=0
    cbox=''
    singleton=0
    components=0
    cnt8=0
    if cnt:
        pts=set(zip(xx.tolist(),yy.tolist()))
        for seed in zip(xx.tolist(),yy.tolist()):
            if seed not in pts: continue
            pts.remove(seed)
            stack=[seed]
            x0=y0=1e6
            x1=y1=0
            count=0
            while stack:
                x,y=stack.pop()
                x0=min(x0,x); y0=min(y0,y); x1=max(x1,x); y1=max(y1,y)
                count+=1
                for i in range(x-1,x+2):
                    for j in range(y-1,y+2):
                        if (i,j) in pts:
                            pts.remove((i,j))
                            stack.append((i,j))
            components+=1
            singleton+=int(count==1)
            cnt8+=int(count>=8)
            if count>cmax:
                cmax=count
                cbox=fmt([x0,y0,x1,y1])
    return dict(id=n,**meta,width=w,height=h,changed=cnt,alpha=int((d[:,:,3]>0).sum()),peak=pmax,peak_xy=fmt((px,py)) if cnt else '',peak_L=fmt(a[py,px]) if cnt else '',peak_R=fmt(b[py,px]) if cnt else '',bbox=fmt((xx.min(),yy.min(),xx.max(),yy.max())) if cnt else '',singletons=singleton,components=components,max8=cmax,max8_bbox=cbox,components8plus=cnt8,ge2=int((peak>=2).sum()),ge4=int((peak>=4).sum()),ge8=int((peak>=8).sum()),ge16=int((peak>=16).sum()),**lh,**rh)
if __name__=='__main__':
    with open(out/'measurements.csv','w') as f:
        for n in range(271,404):
            z=stats(n)
            if n==271:
                outcsv=csv.DictWriter(f,fieldnames=z)
                outcsv.writeheader()
            outcsv.writerow(z); f.flush()
            print(n,z['changed'],z['peak'],z['alpha'],z['peak_xy'],z['max8'],z['max8_bbox'],flush=True)
