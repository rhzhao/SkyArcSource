from inspect_v02 import *
with open('water.csv','x') as f:
 out=csv.writer(f);out.writerow('id key n gt8 gt32 peak x y ref test bbox alpha'.split())
 for i,rect in [(15,(0,300,410,970)),(19,(240,165,600,440)),(21,(0,815,1450,1081)),(22,(120,590,610,1000)),(24,(0,230,725,500)),(26,(720,106,1200,370)),(27,(180,360,580,560))]:
  a=load('A-A-1-photo-hilloff',i);b=load('A-A-1-photo-hillon',i)
  if i in [15,19,26]:compare(a,b,'hillonExtra',i,out,True)
  compare(a.crop(rect),b.crop(rect),'hillROI',i,out)
  c=load('A-B-1-photo-vis0',i,'B');d=load('A-B-1-photo-vis0',i)
  compare(d.crop(rect),c.crop(rect),'visROI',i,out)
  print(i,rect)
  if i==22:
   delta=ImageChops.difference(c,d).convert('RGB'); print('vis22',[(x,y) for y in range(1081) for x in []])
   for j in range(0,1081,100):
    r,g,bl=delta.crop((0,j,1536,j+100)).split(); m=ImageChops.lighter(ImageChops.lighter(r,g),bl);print(j,m.getbbox(),sum(m.histogram()[1:]))
  w,h=a.crop(rect).size
  dest=Image.new('RGB',(w,h*3+60))
  for j,(name,im) in enumerate([('off',a),('on',b),('vis0 B',c)]):
   ImageDraw.Draw(dest).text((3,j*(h+20)+2),f'{i:02} {name} {rect}');dest.paste(im.crop(rect),(0,j*(h+20)+20))
  if dest.height>1350:dest.thumbnail((1250,1350))
  dest.save(f'{i:02}-water.png')
