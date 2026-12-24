"""Audit anonymous Arc07 pairs and directly adjacent frames with lossless evidence.
Only uses original blind inputs and writes inside its own job directory.
"""
import os
for env in ('OPENBLAS_NUM_THREADS','VECLIB_MAXIMUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS'):
    os.environ[env]='1'
import csv, io, sys
from collections import Counter
import numpy as np
import PIL
from PIL import Image,ImageChops,ImageDraw
from g3view import HERE, BLIND, SIDES, read, decode, size, digest
from verify_files import verify_files
OUT=HERE/'evidence'
OUT.mkdir(exist_ok=True)
def emit(name, records):
    if not records: raise ValueError(name+' empty')
    with (HERE/name).open('w',encoding='utf-8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(records[0]))
        w.writeheader(); w.writerows(records)
def source(row,side):
    raw=read(row,side)
    if digest(raw)!=row[side+'_sha']: raise ValueError(row[side]+' changed')
    im=decode(row,raw)
    if row['group']=='K':
        with Image.open(io.BytesIO(raw)) as png:
            if raw[24]!=8 or png.mode not in ('RGB','RGBA'): raise ValueError('non RGB(A)8')
            png.verify()
    else:
        native=np.frombuffer(raw,np.uint8).reshape((im.height,im.width,4))
        a=np.asarray(im)
        for i,j in enumerate((2,1,0,3)):
            if not np.array_equal(native[...,j],a[...,i]): raise ValueError('bad BGRA decode')
    return im
def numbers(d):
    return ' '.join(str(int(x)) for x in d)
def pos(v):
    return ' '.join(f'{int(i):+}' for i in v)
def bbox4(w,h,x,y,dw,dh):
    l=max(0,min(w-dw,x-dw//2)); t=max(0,min(h-dh,y-dh//2))
    return l,t,l+dw,t+dh
def bounds(xs,ys):
    return [min(xs),min(ys),max(xs),max(ys)]
def components(xs,ys):
    """Eight-neighbor components of the exact nonzero pixel mask. No dilation."""
    rem=set(zip(map(int,xs),map(int,ys)))
    result=[]
    for cx,cy in zip(map(int,xs),map(int,ys)):
        if (cx,cy) not in rem: continue
        rem.remove((cx,cy)); q=[(cx,cy)]
        for x,y in q:
            for tx in range(x-1,x+2):
                for ty in range(y-1,y+2):
                    if (tx,ty) in rem:
                        rem.remove((tx,ty)); q.append((tx,ty))
        result.append(q)
    return sorted(result,key=lambda a:-len(a))
def evidence(row,ims,mask,xy,delta):
    n=row['id']; w,h=size(row)
    x,y=xy
    W=448; H=288; fh=round(h*W/w)
    rect=bbox4(w,h,x,y,W,H)
    tiny=bbox4(w,h,x,y,49,29)
    sheet=Image.new('RGB',(W*3+8,fh+H+29*9+3*26+8),(17,19,25))
    draw=ImageDraw.Draw(sheet)
    y2=fh+26; y3=y2+26+H
    def title(col,yt,st):
        draw.text((col*(W+4)+3,yt+5),n+'   '+st,fill='white')
    refs={}
    for j,(side,im) in enumerate(zip(SIDES,ims)):
        # K uses its unmodified original. Raw motion cases receive a same-size RGBA mirror.
        if row['group']=='K':
            refs['full_'+side]=os.path.relpath(BLIND/row[side],HERE)
        else:
            imgpath=OUT/(n+'-'+side+'-RGBA.png')
            im.save(imgpath,compress_level=1)
            refs['full_'+side]=str(imgpath.relative_to(HERE))
        crop=im.crop(rect)
        cp=OUT/(n+'-'+side+'-crop.png')
        crop.save(cp,compress_level=1)
        refs['crop_'+side]=str(cp.relative_to(HERE))
        title(j,0,f'{side}   full {w} x {h}   /   reduced')
        title(j,y2,f'{side}   1:1   from {rect[0]}, {rect[1]}')
        title(j,y3,f'{side}   9x nearest   from {tiny[0]}, {tiny[1]}')
        sheet.paste(im.convert('RGB').resize((W,fh),Image.Resampling.LANCZOS),(j*(W+4),26))
        sheet.paste(crop.convert('RGB'),(j*(W+4),y2+26))
        sheet.paste(im.crop(tiny).convert('RGB').resize((49*9,29*9),Image.Resampling.NEAREST),(j*(W+4),y3+26))
    # Exact binary mask for tracing. Orange locator and gray background only in the montage.
    m=Image.fromarray(mask.astype(np.uint8)*255)
    mp=OUT/(n+'-mask.png')
    m.save(mp)
    refs['mask']=str(mp.relative_to(HERE))
    title(2,0,'all differences (cyan)   /   crop box (orange)')
    title(2,y2,f'1:1   changed pixels   /   max at {x}, {y}')
    title(2,y3,'9x   R-L RGBA  '+pos(delta))
    bg=ims[0].convert('L').point(lambda a: 0.42*a).convert('RGB')
    loc=bg.resize((W,fh),Image.Resampling.LANCZOS)
    locd=ImageDraw.Draw(loc)
    locd.rectangle((rect[0]*W/w,rect[1]*fh/h,(rect[2]-1)*W/w,(rect[3]-1)*fh/h),outline='#ff9911',width=2)
    ys,xs=np.nonzero(mask)
    for a,b in zip(xs,ys):
        u,v=int(a*W/w),int(b*fh/h)
        locd.rectangle((u-1,v-1,u+1,v+1),fill='#00ffff')
    z=2*(W+4)
    sheet.paste(loc,(z,26))
    local=bg.crop(rect)
    local.paste((0,255,255),(0,0,W,H),m.crop(rect))
    a=x-rect[0]; b=y-rect[1]
    ImageDraw.Draw(local).rectangle((a-8,b-8,a+8,b+8),outline='#ff9911')
    sheet.paste(local,(z,y2+26))
    fine=bg.crop(tiny)
    fine.paste((0,255,255),(0,0,49,29),m.crop(tiny))
    fine=fine.resize((49*9,29*9),Image.Resampling.NEAREST)
    a=(x-tiny[0])*9; b=(y-tiny[1])*9
    ImageDraw.Draw(fine).rectangle((a-1,b-1,a+9,b+9),outline='#ff9911')
    sheet.paste(fine,(z,y3+26))
    shp=OUT/(n+'-LR-locator.png')
    sheet.save(shp,compress_level=1)
    refs['locator']=str(shp.relative_to(HERE))
    refs['crop_xywh']=numbers([rect[0],rect[1],W,H])
    return refs
def compare(row,ims):
    w,h=size(row); a,b=[np.asarray(im) for im in ims]
    m=a.view('<u4')[...,0]!=b.view('<u4')[...,0]
    ys,xs=np.nonzero(m)
    diff=b[m].astype('i2')-a[m]
    n=len(xs)
    maxabs=np.abs(diff).max(axis=1)
    peak=int(maxabs.max()) if n else 0
    # Independent PIL verification of union across all channels, including alpha.
    channels=ImageChops.difference(*ims).split()
    union=ImageChops.lighter(ImageChops.lighter(*channels[:2]),ImageChops.lighter(*channels[2:]))
    if w*h-union.histogram()[0]!=n or union.getextrema()[1]!=peak or not np.array_equal(np.asarray(union)[m],maxabs):
        raise ValueError('RGBA mask disagrees with PIL at '+row['id'])
    base=dict(id=row['id'],group=row['group'],seq=row['seq'])
    r=dict(base,L=row['L'],R=row['R'],width=w,height=h,sha_status='ok',pixels=w*h,
           verdict='不同' if n else '相同',diff_px=n,max_abs=peak,alpha_changed='是' if channels[3].getextrema()[1] else '否',
           L_alpha=numbers(ims[0].getextrema()[3]),R_alpha=numbers(ims[1].getextrema()[3]),
           max_r=channels[0].getextrema()[1],max_g=channels[1].getextrema()[1],max_b=channels[2].getextrema()[1],
           max_a=channels[3].getextrema()[1],x='',y='',L_rgba='',R_rgba='',dR='',dG='',dB='',dA='',
           peak_px=0,bbox_inclusive='',components8=0,largest8=0,largest8_box='',eq1=int((maxabs==1).sum()),
           eq2=int((maxabs==2).sum()),gt2=int((maxabs>2).sum()),
           full_L='',crop_L='',full_R='',crop_R='',mask='',locator='',crop_xywh='',
           identity='不可判',surface_temporal='不可判',ui='不可判')
    points=[]
    if n:
        peak_i=int(maxabs.argmax())
        x=int(xs[peak_i]); y=int(ys[peak_i])
        d=diff[peak_i]
        c=components(xs,ys)
        if sum(map(len,c))!=n: raise ValueError('component count')
        r.update(x=x,y=y,L_rgba=numbers(a[y,x]),R_rgba=numbers(b[y,x]),
                 dR=int(d[0]),dG=int(d[1]),dB=int(d[2]),dA=int(d[3]),
                 peak_px=int((maxabs==peak).sum()),bbox_inclusive=numbers(bounds(xs,ys)),
                 components8=len(c),largest8=len(c[0]),largest8_box=numbers(bounds(*zip(*c[0]))))
        r.update(evidence(row,ims,m,(x,y),d))
        for i,(tx,ty) in enumerate(zip(xs,ys)):
            points.append(dict(base,x=int(tx),y=int(ty),L_rgba=numbers(a[ty,tx]),R_rgba=numbers(b[ty,tx]),
                               dR=int(diff[i,0]),dG=int(diff[i,1]),dB=int(diff[i,2]),dA=int(diff[i,3]),
                               max_abs=int(maxabs[i]),primary=int(i==peak_i)))
    return r,points

def temporal(last,now,old_ims,ims,prev_points,points):
    if last['group']!=now['group'] or int(last['seq'])+1!=int(now['seq']): raise ValueError('nonadjacent')
    base=dict(group=now['group'],prev_id=last['id'],id=now['id'],prev_seq=last['seq'],seq=now['seq'])
    result=base.copy()
    for s,prev,cur in zip(SIDES,old_ims,ims):
        diff=ImageChops.difference(prev,cur)
        a=np.asarray(prev).view('<u4')[...,0]; b=np.asarray(cur).view('<u4')[...,0]
        changed=(a!=b)
        result[s+'_changed_px']=int(np.count_nonzero(changed))
        result[s+'_repeat']=int(not changed.any())
        result[s+'_unchanged_rows']=int((~changed.any(axis=1)).sum())
        result[s+'_unchanged_cols']=int((~changed.any(axis=0)).sum())
        # Grid anchored at top left. Include the last 57 px in each bottom tile.
        tile=np.add.reduceat(changed.reshape(changed.shape[0],-1,64).sum(axis=2),np.arange(0,changed.shape[0],64),axis=0)
        ty,tx=map(int,np.unravel_index(tile.argmin(),tile.shape))
        result[s+'_grid_min_px']=int(tile[ty,tx])
        result[s+'_grid_min_x']=tx*64
        result[s+'_grid_min_y']=ty*64
        opposite='R' if s=='L' else 'L'
        nxt=np.asarray(ims[SIDES.index(opposite)]).view('<u4')[...,0]
        result[s+'_prev_vs_'+opposite+'_now_changed_px']=int(np.count_nonzero(a!=nxt))
        counts=np.array(diff.histogram(),np.int64).reshape(4,256)
        result[s+'_mad_rgb']=round(float((counts[:3].sum(0)*np.arange(256)).sum()/(3*a.size)),8)
    positions=sorted({(p['x'],p['y']) for p in prev_points+points},key=lambda t:(t[1],t[0]))
    local=[]
    for x,y in positions:
        p,q,l,r=[np.asarray(i.getpixel((x,y)),dtype='i2') for i in [*old_ims,*ims]]
        before=q-p; after=r-l
        local.append(dict(base,x=x,y=y,prev_L=numbers(p),prev_R=numbers(q),prev_RminusL=pos(before),
                          L=numbers(l),R=numbers(r),RminusL=pos(after),delta_d_screen=pos(after-before)))
    result['screen_px_prev_or_now']=len(positions)
    return result,local

def main():
    rows=verify_files()
    print('Python',sys.version.split()[0],'PIL',PIL.__version__,'numpy',np.__version__)
    pairs=[]; all_points=[]; edges=[]; edge_samples=[]
    last=None
    for row in rows:
        ims=[source(row,s) for s in SIDES]
        pair,points=compare(row,ims)
        pairs.append(pair); all_points.extend(points)
        if row['group']!='K':
            if int(row['seq'])!=1:
                edge,samples=temporal(last,row,old_ims,ims,prev_points,points)
                edges.append(edge); edge_samples.extend(samples)
            last,old_ims,prev_points=row,ims,points
    if len(pairs)!=270 or len(edges)!=236 or len(all_points)!=sum(p['diff_px'] for p in pairs):
        raise ValueError('coverage')
    emit('pairs.csv',pairs)
    emit('points.csv',all_points)
    emit('adjacent.csv',edges)
    emit('screen_samples.csv',edge_samples)
    print(Counter((p['group'],p['verdict']) for p in pairs))
    print('total',len(pairs),'pairs,',sum(p['pixels'] for p in pairs),'positions,',len(all_points),'changed')
    print('adjacent',len(edges),'edges,',len(edge_samples),'screen records')
if __name__=='__main__': main()
