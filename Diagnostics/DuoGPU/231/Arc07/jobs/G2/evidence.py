"""Re-decode raw bytes through Pillow. Keep exact 1:1 crops, all signed deltas, 8-connected components and in-frame locators."""
from initial import HOME, BLIND, dims, original
from integrity import entries, digest
from PIL import Image, ImageDraw, ImageChops
import csv, collections
import numpy as np

OUT=HOME/"evidence"

def crop_box(w,h,x,y,cw,ch):
    lx=min(max(0,x-cw//2),w-cw)
    ty=min(max(0,y-ch//2),h-ch)
    return lx,ty,lx+cw,ty+ch

def group8(points):
    todo=set(points)
    chunks=[]
    while todo:
        first=min(todo,key=lambda p:(p[1],p[0]))
        todo.remove(first)
        stack=[first]
        chunk=[]
        while stack:
            x,y=stack.pop()
            chunk.append((x,y))
            for xx in (x-1,x,x+1):
                for yy in (y-1,y,y+1):
                    q=(xx,yy)
                    if q in todo:
                        stack.append(q)
                        todo.remove(q)
        chunks.append(chunk)
    return chunks

def cross(draw,pt,gap=5,reach=16):
    x,y=pt
    for sign in (-1,1):
        for line in ((x+sign*gap,y,x+sign*reach,y),(x,y+sign*gap,x,y+sign*reach)):
            draw.line(line,fill='black',width=4)
            draw.line(line,fill='#ffdf1d',width=2)

def card(record,ref,pair,changes,peak):
    tag=record['id']
    x,y=peak
    w,h=dims(record)
    page=Image.new('RGB',(1552,1048),(28,28,31))
    draw=ImageDraw.Draw(page)
    def label(ix,y,text):
        draw.text((ix*520+5,y),text,fill='#ffffff')
    def paste(ix,y,patch):
        page.paste(patch,(ix*520,y))
    # All crops are bounded, including the left edge at x=2.
    native=crop_box(w,h,x,y,512,288)
    close=crop_box(w,h,x,y,32,18)
    for i,side in enumerate('LR'):
        img=pair[i]
        if record['group']!='K':
            img.save(OUT / (tag+'-'+side+'-decoded.png'),compress_level=1)
        label(i,4,f"{tag} {side}     full view    {w}x{h}  RGB")
        paste(i,22,img.convert('RGB').resize((512,360),Image.Resampling.LANCZOS))
        label(i,392,f"{tag} {side}    1:1    x={native[0]}..{native[2]-1}  y={native[1]}..{native[3]-1}")
        patch=img.crop(native)
        patch.save(OUT/(tag+'-'+side+'-crop.png'),compress_level=1)
        paste(i,412,patch.convert('RGB'))
        label(i,713,f"{tag} {side}    16x nearest   x={close[0]}..{close[2]-1}  y={close[1]}..{close[3]-1}   RGBA {ref[side+'_RGBA']}")
        paste(i,733,img.crop(close).convert('RGB').resize((512,288),Image.Resampling.NEAREST))
    mask=Image.new('RGB',(w,h),(0,0,0))
    small=Image.new('RGB',(512,360),(10,13,16))
    markers=ImageDraw.Draw(small)
    def pos(q):
        return (q[0]*512//w, q[1]*360//h)
    for q in changes:
        mask.putpixel(q,(255,255,255))
        u,v=pos(q)
        markers.rectangle((u-1,v-1,u+1,v+1),fill='#28dbff')
    mask.save(OUT/(tag+'-delta-mask.png'),compress_level=1)
    cross(markers,pos(peak))
    markers.point(pos(peak),fill='#ffdf1d')
    label(2,4,f"{tag} all differences (cyan)   n={len(changes)}    peak ({x},{y}) yellow")
    paste(2,22,small)
    label(2,392,f"{tag}  1:1  mask in same crop   white = changed    yellow guides = peak")
    native_mask=mask.crop(native)
    cross(ImageDraw.Draw(native_mask),(x-native[0],y-native[1]))
    paste(2,412,native_mask)
    label(2,713,f"{tag}   16x  mask   peak outlined    R-L RGBA {changes[peak]}")
    close_mask=mask.crop(close).resize((512,288),Image.Resampling.NEAREST)
    xx,yy=(x-close[0])*16,(y-close[1])*16
    ImageDraw.Draw(close_mask).rectangle((xx,yy,xx+15,yy+15),outline='#ffdf1d',width=2)
    paste(2,733,close_mask)
    label(0,1026,f"{tag}  origin at top left (0,0). No alignment. Full RGB, raw 1:1 RGB and nearest detail are unmarked. Masks include alpha.")
    page.save(OUT / (tag+'-LR-locate.png'),compress_level=1)
    return native,close

def run():
    OUT.mkdir(exist_ok=True)
    with (HOME/'pixels.csv').open(newline='') as f:
        refs=list(csv.DictReader(f))
    rows=entries()
    assert len(refs)==len(rows)
    points=[];components=[];evidence=[]
    for row,ref in zip(rows,refs):
        tag=row['id']
        assert tag==ref['id']
        if not int(ref['diff_pixels']):
            continue
        pair=[original(row,s) for s in 'LR']
        for s,img in zip('LR',pair):
            assert digest(img.tobytes())==ref[s+'_RGBA_sha256']
        # PIL's interleaved RGBA getbbox can omit RGB changes when alpha matches.
        channels=ImageChops.difference(*pair).split()
        union=channels[0]
        for other in channels[1:]:
            union=ImageChops.lighter(union,other)
        yidx,xidx=np.nonzero(np.asarray(union))
        coords=list(zip(xidx.tolist(),yidx.tolist()))
        assert len(coords)==int(ref['diff_pixels'])
        delta={q:tuple(int(b)-int(a) for a,b in zip(pair[0].getpixel(q),pair[1].getpixel(q))) for q in coords}
        strength=lambda q:max(map(abs,delta[q]))
        peak=max(coords,key=strength)
        assert peak==(int(ref['x']),int(ref['y'])) and strength(peak)==int(ref['max_abs'])
        assert delta[peak]==tuple(int(ref['d'+c]) for c in 'RGBA')
        assert sum(1 for q in coords if delta[q][3]!=0)==int(ref['alpha_pixels'])
        assert union.getbbox()==(int(ref['bbox_x0']),int(ref['bbox_y0']),int(ref['bbox_x1_incl'])+1,int(ref['bbox_y1_incl'])+1)
        clusters=group8(coords)
        order={}
        for key,cluster in enumerate(clusters,1):
            for point in cluster: order[point]=key
            xs,ys=zip(*cluster)
            hot=max(sorted(cluster,key=lambda q:(q[1],q[0])),key=strength)
            components.append((tag,key,len(cluster),min(xs),min(ys),max(xs),max(ys),*hot,strength(hot),*delta[hot],int(peak in cluster)))
        for q in coords:
            points.append((tag,order[q],*q,*pair[0].getpixel(q),*pair[1].getpixel(q),*delta[q],strength(q),int(q==peak)))
        native,close=card(row,ref,pair,delta,peak)
        evidence.append((tag,*peak,*native,*close,len(clusters),max(map(len,clusters)),len(clusters[order[peak]-1]),
                         'evidence/'+tag+'-LR-locate.png','evidence/'+tag+'-delta-mask.png'))
        print(tag,'all',len(coords),'CC8',len(clusters),'largest',max(map(len,clusters)),'peak-CC8',len(clusters[order[peak]-1]),'max histogram',sorted(collections.Counter(map(strength,coords)).items()))
    for path,header,table in [
        ('points.csv','id cc8 x y L_R L_G L_B L_A R_R R_G R_B R_A dR dG dB dA absmax peak',points),
        ('components.csv','id cc8 n x0 y0 x1_incl y1_incl peak_x peak_y max_abs dR dG dB dA contains_primary',components),
        ('evidence.csv','id x y crop_x0 crop_y0 crop_x1_excl crop_y1_excl zoom_x0 zoom_y0 zoom_x1_excl zoom_y1_excl cc8_count cc8_largest cc8_at_peak locator mask',evidence)]:
        with (HOME / path).open('w',newline='') as f:
            writer=csv.writer(f)
            writer.writerow(header.split())
            writer.writerows(table)
if __name__=='__main__': run()
