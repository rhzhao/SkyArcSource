from audit import *
for tag in sys.argv[1:]:
 num,s,*coord=tag.split('_')
 im=Image.fromarray(load(num,s)[0])
 if coord:
  x,y,w,h=map(int,coord)
  assert x>=0 and y>=0 and x+w<=im.width and y+h<=im.height
  im=im.crop((x,y,x+w,y+h))
 else:
  im.thumbnail((880,620),Image.Resampling.LANCZOS)
 im.save(tag+'.png')
