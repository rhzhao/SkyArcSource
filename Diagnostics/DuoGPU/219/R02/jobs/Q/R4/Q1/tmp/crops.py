from scan import *
def crops(s,coords,w,h,name,scale=1):
 out=Image.new('RGB',(w*2,(h+18)*len(coords)));pen=ImageDraw.Draw(out)
 for j,(f,x,y) in enumerate(coords):
  for k,l in enumerate('KL'):
   i=get(s,f,l).crop((x,y,x+w,y+h))
   out.paste(i,(k*w,j*(h+18)))
   pen.text((k*w,j*(h+18)+h),f'{s}/{l}/frame-{f:04}   {x},{y}',fill='white')
 if scale!=1:out=out.resize(tuple(int(v*scale) for v in out.size))
 out.save(name+'.jpg',quality=98,subsampling=0)
