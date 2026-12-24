"""Labelled comparison. plate.py out.png zoom 'title' row... ; row = serial@x,y,w,h@label=run/arm[:still]@label=run/arm...   mean over the shifts unless :still"""
import sys
from PIL import Image,ImageDraw,ImageFont
R='/Volumes/SkyArcStorage/Diagnostics/LOD/02/opus/runs/';out,z,title=sys.argv[1],int(sys.argv[2]),sys.argv[3]
F=lambda s:ImageFont.truetype('/System/Library/Fonts/Hiragino Sans GB.ttc',s)
rows=[]
for a in sys.argv[4:]:
    s,b,*c=a.split('@');b=tuple(map(int,b.split(',')));cells=[]
    for k in c:
        l,p=k.split('=');still=p.endswith(':still');p=p.replace(':still','');r,arm=p.split('/')
        im=Image.open(f"{R}{r}/{s}-{arm if arm=='truth' or still else arm+'-mean'}.png").convert('RGB');cells.append((l,im.crop((b[0],b[1],b[0]+b[2],b[1]+b[3])).resize((b[2]*z,b[3]*z),0)))
    rows.append((f'画面 {s}，框 {",".join(map(str,b))}',cells))
W=max(sum(i.width+8 for _,i in c) for _,c in rows)+8;H=44+sum(c[0][1].height+54 for _,c in rows);o=Image.new('RGB',(W,H),'white');d=ImageDraw.Draw(o);d.text((8,8),title,'black',F(22));y=44
for n,c in rows:
    d.text((8,y),n,'#666',F(14));x=8;y+=20
    for l,i in c: d.text((x,y),l,'black',F(16));o.paste(i,(x,y+24));x+=i.width+8
    y+=c[0][1].height+34
o.save(out);print(out,o.size)
