"""Read indexed L/R originals only. Validate PNG and source bytes, report exact channel distances."""
import csv, json, io, hashlib
from pathlib import Path
from PIL import Image
import numpy as np
def sha(b): return hashlib.sha256(b).hexdigest()
def rows(p):return {(int(r["id"]),r["side"]):r for r in csv.DictReader(open(p))}
old=rows("stage/evidence/display-files.csv")
new=rows("qa/added.csv")
plan={int(r["id"]):r for r in json.load(open("qa/plan.json"))}
out=Path("review/G2")
results=[]
for i in range(271,404):
    row=plan.get(i,{})
    imgs=[]
    data={'id':str(i),'source':row.get('source',old.get((i,'L'),{}).get('source')),'serial':row.get('serial', old.get((i,'L'),{}).get('serial')),'layer':row.get('layer',old.get((i,'L'),{}).get('layer')),'period':row.get('period','未知'),'place':row.get('place',''),'kind':row.get('kind','自身波动')}
    for s in 'LR':
        src=(new if row else old)[i,s]
        p=Path(f'stage/originals/{i}-{s}.png')
        assert src['png']==(p.name if row else str(p.relative_to('stage')))
        b=p.read_bytes()
        image=Image.open(io.BytesIO(b))
        assert image.mode=="RGBA"
        png=sha(b)
        rgba=sha(image.tobytes())
        ref=Path(src["source" if row else "original"])
        assert ref.is_relative_to('/Volumes/SkyArcStorage/Diagnostics/DuoGPU')
        rb=ref.read_bytes()
        refhash=sha(rb)
        assert refhash==src['source_sha256' if row else 'original_sha256']
        assert png==src['sha256' if row else 'png_sha256']
        if row:
            assert row[s]['path']==str(ref) and row[s]['sha']==refhash
        else:
            assert rgba==src['rgba_sha256']
        assert (rb==b if ref.suffix=='.png' else rb==image.tobytes('raw','BGRA') if ref.suffix=='.bgra' else ref.suffix=='.raw' and rb==image.tobytes()),(i,s,ref.name)
        data.update({s:row.get("left" if s=="L" else "right",src.get('source','')+' rep'+src.get('rep','')),s+'_path':str(p),s+'_sha256':png,s+'_rgba':rgba,s+'_source':str(ref),s+'_source_sha256':refhash})
        imgs.append(np.asarray(image))
    l,r=imgs
    assert l.shape==r.shape
    h,w,_=l.shape
    d=np.maximum(l,r)-np.minimum(l,r)
    m=np.maximum(np.maximum(d[:,:,0],d[:,:,1]),d[:,:,2])
    n=int(np.count_nonzero(m))
    peak=int(m.max())
    a=int(np.count_nonzero(d[:,:,3]))
    data.update(width=w,height=h,rgb_px=n,alpha_px=a,peak=peak,percent='%.8f'%(100*n/w/h),over1=int((m>1).sum()),over3=int((m>3).sum()),over15=int((m>15).sum()),over63=int((m>63).sum()))
    if row.get('expect')!=None and (n,peak)!=(row["expect"],row['peak']):print(i,n,peak,"mismatch",row['expect'],row['peak'])
    if n:
        y,x=np.nonzero(m)
        v=m[y,x]; z=v.argmax()
        bx,by=x[z],y[z]
        la,ra=l[y,x,:3].astype(int),r[y,x,:3].astype(int)
        delta=ra-la
        dy=delta[:,0]*.2126+delta[:,1]*.7152+delta[:,2]*.0722
        def triplet(p):return ','.join(map(str,p))
        tile=64 if w>=1536 else 16
        hotspots=(y//tile)*100+(x//tile)
        bins=np.bincount(hotspots,weights=v)
        top=sorted((i for i in np.nonzero(bins)[0]),key=lambda i:-bins[i])[:3]
        data.update(bounds=triplet([x.min(),y.min(),x.max(),y.max()]),peak_xy=f'{bx},{by}',peak_rgb_L=triplet(la[z]),peak_rgb_R=triplet(ra[z]),peak_count=int((v==peak).sum()),mean_abs_Y_on_diff='%.3f'%np.abs(dy).mean(),mean_signed_Y_on_diff='%.3f'%dy.mean(),darkened=int((dy<0).sum()),lightened=int((dy>0).sum()),top_tile=' / '.join(f'{k%100*tile},{k//100*tile}({(hotspots==k).sum()})' for k in top))
    print(i,data['serial'],n,a,peak,data.get('peak_xy',''),data.get('top_tile',''),flush=True)
    results.append(data)
    if len(results)==1:
        f=(out/'measure.csv').open('w',newline='')
        writer=csv.DictWriter(f,fieldnames=data.keys())
        writer.writeheader()
    writer.writerow(data);f.flush()
f.close()
