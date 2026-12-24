from audit import *
from PIL import ImageDraw
def sheet(labels,F,rois,name):
 w=max(x1-x0 for x0,y0,x1,y1 in rois)
 h=sum(y1-y0+22 for x0,y0,x1,y1 in rois)
 s=Image.new('RGB',(len(labels)*w,h))
 d=ImageDraw.Draw(s)
 for j,l in enumerate(labels):
  y=0
  for f,r in zip(F,rois):
   with Image.open(files[l,f]) as im:
    c=im.crop(r)
    d.text((j*w+3,y+3),l+'/'+f+' '+str(r[:2]),font_size=14)
    s.paste(c,(j*w,y+22))
    y+=22+c.height
 s.save(name+'.png')
