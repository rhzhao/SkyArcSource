from sample import *
rows=[]
for n,x,y in [(9,420,510),(10,425,323),(11,938,340),(21,1130,906),(23,609,414),(25,580,757),(27,1000,420)]:
 t='vis0' if n==10 else 'hilloff'
 a=Image.open(path(n,1,t))
 b=Image.open(path(n,1,'vis0','B') if n==10 else path(n,1,'hillon'))
 rect=(x-275,y-130,x+275,y+130)
 aa,bb=a.crop(rect),b.crop(rect)
 print(n,rect,compare(aa,bb),compare(a,b)[-1])
 rows.append([(f'{n:02} {s} {rect}',img) for s,img in [(t+' A',aa),('vis0 B' if n==10 else 'hillon A',bb)]])
out=Image.new('RGB',(1100,7*280))
d=ImageDraw.Draw(out)
for j,row in enumerate(rows):
 for i,(s,a) in enumerate(row):
  d.text((550*i,280*j+2),s,fill='white')
  out.paste(a,(550*i,280*j+20))
out.save(root/'tmp'/'09-10-11-21-23-25-27-edge.png')
