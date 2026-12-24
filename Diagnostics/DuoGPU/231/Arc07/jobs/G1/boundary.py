"""Inspect additional locations near apparent silhouette, waterfront, window and roof edges."""
from PIL import Image,ImageDraw
from atlas import grouped
from prelim import rows,HERE
from compare import read_pair
from locate import bounds,write_csv
ADDITIONAL={'003':[1,106,130,257,272,274], '008':[2,10], '011':[2,5], '013':[2,5],
            '017':[1,17,90,98,103], '019':[1,28,32,35,39,52,73], '023':[2],
            '026':[1,16,42,121,128,136,142], '027':[1,11,27,37,39]}
def main():
    dest=HERE/'edge'
    dest.mkdir(exist_ok=True)
    pts=grouped('points.csv')
    cc=grouped('components.csv')
    out=[]
    for r in rows():
        tag=r['id']
        if tag not in ADDITIONAL:continue
        src=read_pair(r)
        pick=ADDITIONAL[tag]
        sh=Image.new('RGB',(1010,len(pick)*202),'#202326')
        draw=ImageDraw.Draw(sh)
        for j,k in enumerate(pick):
            c=cc[tag][k-1]
            assert int(c['component'])==k
            x,y=int(c['peak_x']),int(c['peak_y'])
            window=bounds(src[0],x,y,81,43)
            draw.text((5,202*j+4),f"{tag}   cc {k}    L   |   R   |   locations in cc {k}    x={x} / y={y}    4x nearest    n={c['n']}   max={c['max_abs']}",fill='white')
            a,b,_,_=window
            cropped=[s.crop(window).convert('RGB').resize((324,172),Image.Resampling.NEAREST) for s in src]
            annotated=cropped[0].convert('L').convert('RGB')
            pen=ImageDraw.Draw(annotated)
            for p in pts[tag]:
                if int(p['component'])!=k:continue
                i0,j0=int(p['x'])-a,int(p['y'])-b
                assert 0<=i0<81 and 0<=j0<43
                pen.rectangle((4*i0,4*j0,4*i0+3,4*j0+3),fill='#ffd141' if int(p['max_abs'])>2 else '#50e0ff')
            for offset,tile in zip((4,341,678),cropped+[annotated]):
                sh.paste(tile,(offset,j*202+22))
            out.append(dict(id=tag,component=k,x=x,y=y,x0=a,y0=b,x1=a+80,y1=b+42,row=j+1,
                            edge_image=f'edge/{tag}-LR-edge.png'))
        sh.save(dest/f'{tag}-LR-edge.png')
    write_csv('edge.csv',out)
    print('additional areas',len(out))
if __name__=='__main__':
    main()
