"""Labelled zoom strips. strip.py out zoom 'title|run:file|...' lines: each row = label;x,y,w,h;name=path;name=path..."""
import sys
from PIL import Image,ImageDraw,ImageFont
out,z=sys.argv[1],int(sys.argv[2])
F=lambda s:ImageFont.truetype('/System/Library/Fonts/Hiragino Sans GB.ttc',s)
rows=[]
for r in sys.argv[3:]:
    q=r.split(';'); x,y,w,h=map(int,q[1].split(','))
    rows.append((q[0],[(n,Image.open(p).convert('RGB').crop((x,y,x+w,y+h)).resize((w*z,h*z),0)) for n,p in (i.split('=',1) for i in q[2:])]))
W=max(sum(i.width+8 for _,i in c) for _,c in rows)+8; H=sum(c[0][1].height+62 for _,c in rows)+8
im=Image.new('RGB',(W,H),(24,24,26)); d=ImageDraw.Draw(im); y=8
for t,c in rows:
    d.text((10,y),t,fill=(255,255,255),font=F(20)); x=8
    for n,i in c:
        d.text((x+2,y+28),n,fill=(190,190,195),font=F(16)); im.paste(i,(x,y+50)); x+=i.width+8
    y+=c[0][1].height+62
im.save(out)
