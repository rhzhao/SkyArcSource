from inspect_frames import *
def roi(name,points,w=260,h=152):
 out=Image.new('RGB',((w+2)*len(points[0][0]),(h+19)*len(points)))
 for j,(ds,i,x,y) in enumerate(points):
  for k,d in enumerate(ds):
   f=Image.open(path(d,i))
   left=max(0,min(2853-w,x-w//2));top=max(0,min(2007-h,y-h//2))
   l=(w+2)*k;m=j*(h+19)
   out.paste(f.crop((left,top,left+w,top+h)),(l,m+18))
   ImageDraw.Draw(out).text((l+2,m+1),f'{i:02} {d.name}  {x},{y}')
   sleep(.04)
 out.save(name+'.png',compress_level=1)
s=runs[6:8];d=runs[9:11]
roi('01-24ROI',[([runs[1]],1,890,1740),([runs[1]],10,850,660),([runs[4]],15,900,1740),([runs[4]],18,620,1290),([runs[4]],21,2290,1375),([runs[4]],24,850,660)],550,210)
roi('Nora01-04ROI',[(s,1,56,192),(d,1,530,347),(d,2,1526,248),(s,2,2404,543),(s,3,2681,668),(d,3,1735,358),(s,4,1259,495),(d,4,2352,787)],320,144)
roi('Mac01-04ROI',[(mac[:3],1,933,1003),(mac[:3],2,2004,1164),(mac[:3],3,2229,1148),(mac[:3],4,842,1262)],330,210)
