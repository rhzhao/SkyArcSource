"""N09. CPU-only raw BGRA offline audit. Output in a new D/jobs/N09/<name>."""
import csv, hashlib, math, sys
from pathlib import Path
from collections import Counter
import numpy as np
from PIL import Image, ImageDraw
D=Path('/Volumes/SkyArcStorage/Diagnostics/Metal217')
F=D/'jobs/DYN/out'
L=F/'q2-loop2'
R=F/'q2-rt2'
cases=[('repeat-030',1,'dome-day'),('repeat-040',5,'lake-dusk'),('with-resident-022',0,'dome-dusk'),('with-resident-037',0,'dome-dusk')]
def rows(d,f):
    with (d/(f+'.csv')).open() as s: return list(csv.DictReader(s))
def save(name,ls):
    with (out/(name+'.csv')).open('x') as f:
        w=csv.DictWriter(f,fieldnames=list(ls[0]))
        w.writeheader()
        w.writerows(ls)
def read(path,w=2853,h=2007):
    a=np.memmap(path,np.uint8,mode='r')
    assert a.size==w*h*4
    return a.reshape(h,w,4)
def mask(a,b): return (a.view('<u4')!=b.view('<u4'))[:,:,0]
def stats(d):
    return ' '.join(f'{k}x{v}' for k,v in sorted(Counter(map(int,d)).items()))
def psnr(ss,n): return round(10*math.log10(255**2*n/ss),6) if ss else 'inf'
def components(x,y):
    pts=set(zip(x.tolist(),y.tolist()))
    result=[]
    while pts:
        stack=[pts.pop()]
        n=0
        while stack:
            i,j=stack.pop()
            n+=1
            near={(u,v) for u in range(i-1,i+2) for v in range(j-1,j+2)} & pts
            pts-=near
            stack.extend(near)
        result.append(n)
    return '+'.join(map(str,sorted(result,reverse=True)))
def rgb(t): return ' '.join(map(str,t[2::-1]))
def panel():
    # Diagnostic layout: unaltered raw RGB windows, and an exact binary difference plot.
    p=Image.new('RGB',(1024,590),'#18212b')
    pen=ImageDraw.Draw(p)
    pen.text((12,7),f'{num}   {tag}   {check}   {shot}     ({x0},{y0}) - ({x1},{y1})     {len(x)} pixels, max {max(peaks)}',fill='white')
    X,Y=xc-16,yc-16
    for offset,im,label in [(0,a,'A   base'),(512,b,'B   redraw')]:
        pen.text((offset+7,30),label+'     1:1     origin '+str((xc-192,yc-112)),fill='white')
        crop=Image.fromarray(im[yc-112:yc+112,xc-192:xc+192,2::-1])
        p.paste(crop,(offset+64,50))
        small=Image.fromarray(im[Y:Y+32,X:X+32,2::-1])
        p.paste(small.resize((256,256),Image.Resampling.NEAREST),(10 if offset==0 else 758,313))
        pen.text((10 if offset==0 else 758,289),label+'   8x    origin '+str((X,Y)),fill='white')
    pen.text((393,289),'Changed pixels   8x     same origin',fill='white')
    p.paste(Image.fromarray(m[Y:Y+32,X:X+32].astype('uint8')*255).resize((256,256),Image.Resampling.NEAREST),(384,313))
    p.save(out/(num+'.png'))
assert len(sys.argv)==2 and sys.argv[1].isalnum()
out=D/'jobs/N09'/sys.argv[1]
out.mkdir(exist_ok=False)
pairs=rows(L,'pairs')
failed=[p for p in pairs if p['expect']=='equal' and p['pass']=='false']
assert len(failed)==len(cases)
frames=rows(L,'frames')
for run in [L,F/'q2-loop1',R]:
    assert len(rows(run,'frames'))==len(frames)==96 and len(rows(run,'scenes'))==len(rows(L,'scenes'))==18
    for name in ['dims.csv','ledger.csv']:assert (run/name).read_bytes()==(L/name).read_bytes()
    print(run.name,'mismatched scene metadata',[(a['scene'],k) for a,b in zip(rows(L,'scenes'),rows(run,'scenes')) for k in a if k not in ('build_s','mib') and a[k]!=b[k]])
    print('frame differences',[(a['scene'],a['shot'],k) for a,b in zip(frames,rows(run,'frames')) for k in a if k!='file' and a[k]!=b[k]])
    print('checks',Counter((p['expect'],p['pass']) for p in rows(run,'pairs')))
summary=[]; pixels=[]; hashes=[]
for idx,(check,s,shot) in enumerate(cases):
    num=f'{idx+1:02}'
    tag=f'mismatch-{idx:03}'
    r=failed[idx]
    assert (check,shot)==(r['check'],r['shot'])
    assert f'{tag} check={check} shot={shot} bounds='+r['bbox'] in (F.parent/'q2-loop2.log').read_text()
    def load(suffix):
        path=L/f'{tag}-{suffix}.bgra'
        im=read(path,1427,1004) if 'mirror' in suffix else read(path)
        hashes.append(dict(id=num,path=path.name,sha256=hashlib.sha256(im).hexdigest()))
        return im
    a,b,ma,mb=map(load,['A','B','A-mirror','B-mirror'])
    assert np.array_equal(ma,mb) and r['mirror_px']=='0'
    ref=f'{s:02}-{shot}'
    assert np.array_equal(a,read(R/f'A-{ref}.bgra')) and np.array_equal(ma,read(R/f'A-{ref}-mirror.bgra',1427,1004))
    m=mask(a,b)
    y,x=np.nonzero(m)
    h,w=m.shape
    x0,y0,x1,y1=map(int,(x.min(),y.min(),x.max(),y.max()))
    xc,yc=(x0+x1)//2,(y0+y1)//2
    assert r['bbox']==f'{x0};{y0};{x1};{y1}' and int(r['diff_px'])==len(x)
    diff=b[m].astype(int)-a[m].astype(int)
    assert not diff[:,3].any()
    peaks=np.abs(diff).max(axis=1)
    ss=int((diff**2).sum())
    edge=np.minimum.reduce([x,w-x-1,y,h-y-1])
    ed=mask(a,read(R/f'B-{ref}.bgra'))
    ey,ex=np.nonzero(ed)
    de=[max(0,int(np.maximum(abs(ex-i),abs(ey-j)).min())) for i,j in zip(x,y)]
    for k,(i,j) in enumerate(zip(x,y)):
        # local edge at changed pixel: max channel contrast to 8 neighbors in A
        around=a[j-1:j+2,i-1:i+2,:3].astype(int)
        contrast=np.abs(around-a[j,i,:3]).max()
        pixels.append(dict(id=num,x=i,y=j,A_RGB=rgb(a[j,i]),B_RGB=rgb(b[j,i]),delta_RGB=rgb(diff[k]),peak=peaks[k],edge_px=edge[k],contrast8=contrast,dist_edit_px=de[k],quad=f'{i//2*2} {j//2*2}'))
    item=dict(id=num,source=tag,check=check,shot=shot,bbox=r['bbox'],n=len(x),sse=ss,psnr_rgb=psnr(ss,w*h*3),psnr_bgra=psnr(ss,w*h*4),psnr_changed_rgb=psnr(ss,len(x)*3),peak=max(peaks),hist=stats(peaks),gt8=sum(peaks>8),gt32=sum(peaks>32),edge_min=edge.min(),components8=components(x,y),tile16=len(set(zip(x//16,y//16))),tile32=len(set(zip(x//32,y//32))),quads=len(set(zip(x//2,y//2))),contrast8=stats([p['contrast8'] for p in pixels[-len(x):]]),tower_changed=len(ex),tower_overlap=ed[m].sum(),dist_edit_min=min(de),mirror=0,alpha=0)
    summary.append(item)
    print(item)
    panel()
save('summary',summary);save('pixels',pixels);save('raw',hashes)
