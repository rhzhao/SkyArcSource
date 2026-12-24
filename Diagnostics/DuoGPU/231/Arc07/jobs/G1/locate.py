"""Save unaltered 1:1 crops and independent location aids under G1 only."""
from pathlib import Path
from collections import deque
from PIL import Image,ImageDraw
from hashlib import sha256
import csv
import numpy as np
from prelim import HERE, BLIND, rows
from compare import read_pair,vec,signed

def write_csv(name, records):
    with (HERE/name).open('w',encoding='utf8',newline='') as fp:
        w=csv.DictWriter(fp,fieldnames=list(records[0]))
        w.writeheader()
        w.writerows(records)

def bounds(im,x,y,w,h):
    a=max(0,min(x-w//2,im.width-w))
    b=max(0,min(y-h//2,im.height-h))
    return (a,b,a+w,b+h)

def connected(yxs):
    unseen=set(yxs)
    result=[]
    for seed in yxs:
        if seed not in unseen:
            continue
        pending=deque([seed])
        unseen.remove(seed)
        members=[]
        while pending:
            y,x=pending.popleft()
            members.append((y,x))
            for yy in (y-1,y,y+1):
                for xx in (x-1,x,x+1):
                    if (yy,xx) in unseen:
                        pending.append((yy,xx))
                        unseen.remove((yy,xx))
        result.append(sorted(members))
    assert not unseen
    return result

def image_card(r,left,right,ys,xs,vals,x,y,folder,extra=''):
    tag=r['id']
    # Full frame is only downscaled in these context panels. Source pixels kept in separate RGBA files.
    W=520
    H=round(W*left.height/left.width)
    C=(1124,H+504)
    card=Image.new('RGB',C,(31,33,37))
    draw=ImageDraw.Draw(card)
    d1=Image.new('RGB',left.size,'black')
    d1d=ImageDraw.Draw(d1)
    for yy,xx,a in zip(ys,xs,vals):
        d1d.point((int(xx),int(yy)),fill='#ffd141' if a>2 else '#50e0ff')
    window=bounds(left,x,y,257,193)
    detail=bounds(left,x,y,33,25)
    for a,side,src in ((14,'L',left),(574,'R',right)):
        draw.text((a,7),f"{tag} {side}    {r['group']} / {r['seq']}    {src.width} x {src.height}    full field (scaled for context)",fill='white')
        card.paste(src.convert('RGB').resize((W,H),Image.Resampling.LANCZOS),(a,27))
    xx0,yy0=window[0],window[1]
    for i,(side,src) in enumerate((('L',left),('R',right),('mask',d1))):
        px=14+i*278
        draw.text((px,H+37),f"{side}   x {xx0}..{window[2]-1}    y {yy0}..{window[3]-1}   1:1",fill='white')
        local=src.crop(window)
        if side!='mask':
            local.save(folder/f'{tag}-{side}-crop{extra}.png')
        card.paste(local.convert('RGB'),(px,H+57))
        dx,dy=px+x-xx0,H+57+y-yy0
        for k in (-1,1):
            draw.line((dx,H+57+(-1 if k<0 else 193),dx,H+57+(-5 if k<0 else 197)),fill='#ff8263')
            draw.line((px+(-5 if k<0 else 257),dy,px+(-1 if k<0 else 261),dy),fill='#ff8263')
        draw.text((px,H+266),f"{side}   x {detail[0]}..{detail[2]-1}    y {detail[1]}..{detail[3]-1}   8x",fill='white')
        detailim=src.crop(detail).convert('RGB').resize((264,200),Image.Resampling.NEAREST)
        card.paste(detailim,(px,H+286))
        dx,dy=px+(x-detail[0])*8+3,H+286+(y-detail[1])*8+3
        draw.line((dx,H+281,dx,H+285),fill='#ff8263',width=2)
        draw.line((dx,H+486,dx,H+490),fill='#ff8263',width=2)
        draw.line((px-5,dy,px-1,dy),fill='#ff8263',width=2)
        draw.line((px+264,dy,px+268,dy),fill='#ff8263',width=2)
        if side=='mask':
            draw.rectangle((dx-6,dy-6,dx+7,dy+7),outline='#f85466',width=1)
    # Context locator on a dedicated panel with per-pixel support (max bin).
    a,b=849,H+57
    full=left.convert('L').resize((257,181),Image.Resampling.LANCZOS)
    card.paste(full.point(lambda v:v*.5).convert('RGB'),(a,b))
    draw.text((a,H+37),'All differences / target',fill='white')
    for idx in np.argsort(vals):
        draw.point((a+int(xs[idx])*257//left.width,b+int(ys[idx])*181//left.height),
                   fill='#ffd141' if vals[idx]>2 else '#50e0ff')
    tx,ty=a+x*257//left.width,b+y*181//left.height
    draw.rectangle((tx-6,ty-6,tx+6,ty+6),outline='#f85466',width=2)
    for j,(s,col) in enumerate([
        (f"{tag}   x={x}, y={y}",'white'),
        (f"L   {vec(left.getpixel((x,y)))}",'white'),
        (f"R   {vec(right.getpixel((x,y)))}",'white'),
        ('d   '+' '.join(signed(q-p) for p,q in zip(left.getpixel((x,y)),right.getpixel((x,y)))),'white'),
        (f'changed pixels   {len(xs)}','white'),('1-2 channel levels','#50e0ff'),('3+ channel levels','#ffd141'),
        ('target pixel / ticks','#ff8263'),('zero-based, top-left origin','white')]):
        draw.text((a,H+272+22*j),s,fill=col)
    card.save(folder/f'{tag}-LR-{folder.name}.png')
    return window,detail

def main():
    focus=HERE/'focus'
    focus.mkdir(exist_ok=True)
    adj=HERE/'adjacent'
    adj.mkdir(exist_ok=True)
    with (HERE/'rgba.csv').open() as fp:
        records=list(csv.DictReader(fp))
    assert len(records)==270
    candidates=[(r,stat) for r,stat in zip(rows(),records) if stat['x']]
    points,components,summary,neighbors=[],[],[],[]
    for r,stat in candidates:
        assert r['id']==stat['id']
        tag=r['id']
        left,right=read_pair(r)
        # For raw inputs keep transparent lossless decoded originals for view_image.
        if r['group']!='K':
            for side,source in [('L',left),('R',right)]:
                dest=focus/f'{tag}-{side}-original.png'
                source.save(dest)
                with Image.open(dest) as chk:
                    assert chk.tobytes()==source.tobytes()
        l,r2=np.asarray(left),np.asarray(right)
        ys,xs=np.where(np.any(l!=r2,axis=2))
        vals=np.abs(r2[ys,xs].astype('i2')-l[ys,xs]).max(axis=1)
        assert len(vals)==int(stat['diff_pixels'])
        y,x=int(ys[vals.argmax()]),int(xs[vals.argmax()])
        assert (x,y)==(int(stat['x']),int(stat['y']))
        window,detail=image_card(r,left,right,ys,xs,vals,x,y,focus)
        yxs=[(int(yy),int(xx)) for yy,xx in zip(ys,xs)]
        cc=connected(yxs)
        comp_number={xy:i for i,comp in enumerate(cc,1) for xy in comp}
        cc_peak={}
        for (yy,xx),v in zip(yxs,vals):
            k=comp_number[yy,xx]
            if k not in cc_peak or v>cc_peak[k][0]:
                cc_peak[k]=(v,xx,yy)
            lv,rv=left.getpixel((xx,yy)),right.getpixel((xx,yy))
            delta=[q-p for p,q in zip(lv,rv)]
            points.append(dict(id=tag,x=xx,y=yy,L_RGBA=vec(lv),R_RGBA=vec(rv),
                               dR=signed(delta[0]),dG=signed(delta[1]),dB=signed(delta[2]),dA=signed(delta[3]),
                               max_abs=v,component=k,primary=int((xx,yy)==(x,y))))
        for k,comp in enumerate(cc,1):
            ys0,xs0=zip(*comp)
            a,b,c,d=min(xs0),min(ys0),max(xs0),max(ys0)
            peak,px,py=cc_peak[k]
            components.append(dict(id=tag,component=k,n=len(comp),x0=a,y0=b,x1=c,y1=d,w=c-a+1,h=d-b+1,
                                   max_abs=peak,peak_x=px,peak_y=py,includes_primary=int((y,x) in comp)))
        main_cc=comp_number[y,x]
        largest=max(range(len(cc)), key=lambda j:len(cc[j]))
        summary.append(dict(id=tag,n=len(vals),n_cc=len(cc),primary_cc=main_cc,primary_cc_n=len(cc[main_cc-1]),
                            largest_cc=largest+1,largest_n=len(cc[largest]),over16=sum(len(c)>16 for c in cc),
                            x=x,y=y,crop_xyxy_exclusive=vec(window),detail_xyxy_exclusive=vec(detail),
                            original_L=r['L'],original_R=r['R'],local_L=f'focus/{tag}-L-crop.png',local_R=f'focus/{tag}-R-crop.png',
                            location=f'focus/{tag}-LR-focus.png'))
        if r['group']!='K':
            for near in (int(tag)-1,int(tag)+1):
                nr=rows()[near-1]
                assert nr['group']==r['group'] and abs(int(nr['seq'])-int(r['seq']))==1
                nl,nt=read_pair(nr)
                ny,nx=np.where(np.any(np.asarray(nl)!=np.asarray(nt),axis=2))
                nv=np.abs(np.asarray(nt)[ny,nx].astype('i2')-np.asarray(nl)[ny,nx]).max(axis=1)
                neighbors.append((near,nr,nl,nt,ny,nx,nv,x,y))
    for _,nr,nl,nt,ny,nx,nv,x,y in sorted(neighbors):
        image_card(nr,nl,nt,ny,nx,nv,x,y,adj)
    write_csv('points.csv',points)
    write_csv('components.csv',components)
    write_csv('location.csv',summary)
    print('verified',len(points),'points in',len(components),'components')
if __name__=='__main__':
    main()
