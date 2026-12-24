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
for t,st in [('Day','KR'),('Dusk','LM')]:
 sheet([f'Scene1/{t}/{s}' for s in st],[f'DYN-{k:02}.png' for k in [1,1,2,2,4]],[(1080,857,1660,1370),(2370,915,2853,1358),(183,410,855,785),(1200,398,1450,551),(0,415,165,1075)],t)
for t,F in [('Twilight',['32.png','35.png']),('Night',['46.png','49.png'])]:
 for f,R in zip(F,[[(1090,960,1530,1430),(1650,697,1990,1010),(875,920,1220,1240),(1290,1320,1610,1620)],[(875,780,1260,1200),(1930,1200,2590,1570),(2020,1630,2590,2007)]]):
  sheet([f'Survey/{t}/K'],[f]*len(R),R,'crop'+f[:-4])
