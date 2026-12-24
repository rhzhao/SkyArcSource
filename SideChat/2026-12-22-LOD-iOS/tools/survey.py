"""Whole-flight quality survey. survey.py out.png count run..."""
import csv,os,sys,statistics as st,collections
from PIL import Image,ImageDraw
L=os.environ['L']; out,n=sys.argv[1],int(sys.argv[2]); every=[]
for run in sys.argv[3:]:
    g=collections.defaultdict(list)
    for r in csv.DictReader(open(f'{L}/runs/{run}/survey.csv')): g[(r['cond'],r['arm'])].append(r); every.append((float(r['block'])-float(r['block_today']),run,r))
    for (c,a),v in g.items():
        f=lambda k:[float(i[k]) for i in v]
        print(f"{c:14s} {a:4s} n={len(v)} rmse today {st.mean(f('rmse_today')):.3f} arm {st.mean(f('rmse')):.3f} worst frame {max(f('rmse')):.3f} | worst block arm-today {max(x-y for x,y in zip(f('block'),f('block_today'))):.1f} median {st.median(x-y for x,y in zip(f('block'),f('block_today'))):.1f}")
every.sort(key=lambda x:-x[0]); every=every[:n]
im=Image.new('RGB',(2*(288*2+8),((n+1)//2)*(192+16)))
d=ImageDraw.Draw(im)
for i,(s,run,r) in enumerate(every):
    x,y=(i%2)*(576+8),(i//2)*208
    im.paste(Image.open(f"{L}/runs/{run}/{r['cond']}-{int(r['frame']):04d}-{r['arm']}.png").resize((576,192),0),(x,y+16))
    d.text((x+2,y+2),f"{r['cond']} f{r['frame']} {r['arm']} at {r['block_x']},{r['block_y']} {float(r['block_today']):.1f}->{float(r['block']):.1f}",fill=(255,255,255))
im.save(out)
