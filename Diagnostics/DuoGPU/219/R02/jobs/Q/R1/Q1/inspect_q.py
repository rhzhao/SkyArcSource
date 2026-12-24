from audit import *
from PIL import ImageDraw,ImageFont
import sys
def preview(name,items,w,n):
 th=round(w*2007/2853)
 hh=th+24
 panel=Image.new('RGB',(n*w,hh*((len(items)+n-1)//n)))
 dr=ImageDraw.Draw(panel)
 for i,(g,f,a) in enumerate(items):
  x=i%n*w;y=i//n*hh
  im=get(g,f,a)
  dr.text((x+5,y+2),f'{g}/{a}/{f}',font=ImageFont.load_default(size=16))
  panel.paste(im.resize((w,th),Image.Resampling.LANCZOS),(x,y+24))
 panel.save(out/'tmp'/name,quality=95,subsampling=0)
if __name__=='__main__':
 for g,f in groups:
  if g.startswith('Survey'):
   if int(f[:2]) in (1,3,5,7,9,11,13,15,17,19,21,23,25,27):
    preview(f'S{f[:2]}-{int(f[:2])+1:02}.jpg',[(g,f,'K'),(g,f'{int(f[:2])+1:02}.png','K')],1120,1)
  if g.startswith('Nora'):
   preview(f'{g[5:]}-{f[:-4]}.jpg',[(g,f,a) for a in groups[g,f]],620,2)
