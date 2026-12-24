from sample import *
def cropgrid(rows,name,width=330,height=180):
 out=Image.new('RGB',(width*len(rows[0]),(height+22)*len(rows)))
 draw=ImageDraw.Draw(out)
 for j,row in enumerate(rows):
  for i,(s,img) in enumerate(row):
   draw.text((i*width+4,j*(height+22)+3),s,fill='white')
   out.paste(img.convert('RGB'),(i*width,j*(height+22)+22))
 out.save(root/'tmp'/name)
def cut(a,x,y,w=330,h=180):
 x=max(0,min(a.width-w,x-w//2))
 y=max(0,min(a.height-h,y-h//2))
 return a.crop((x,y,x+w,y+h))
rows=[]
for n,x,y in [(5,30,658),(7,884,385),(13,130,338),(16,1271,418),(21,539,392),(27,1345,355),(28,441,753)]:
 rows.append([(f'{n:02} {t} ({x},{y})',cut(Image.open(path(n,1,t)),x,y)) for t in ('hilloff','hillon')])
cropgrid(rows,'05-07-13-16-21-27-28-roi.png')
def dif(a,b):
 d=ImageChops.difference(a,b)
 r,g,bl,al=d.split()
 c=ImageChops.lighter(ImageChops.lighter(r,g),bl)
 w=a.width
 from re import finditer
 return {i:tuple(v-u for u,v in zip(a.getpixel((i%w,i//w)),b.getpixel((i%w,i//w)))) for m in finditer(b'[^\x00]',c.tobytes()) for i in [m.start()]}
with open(root/'signed.csv','w') as f:
 w=csv.writer(f)
 w.writerow(['q','id','vis0_n','vis1_n','same_pixel_signed','peak','x','y','base','M03_SEA'])
 for q,ids in [(1,[8,9,10,11,23,25]),(2,[11,16,25])]:
  rows=[]; small=[]
  for n in ids:
   a,b,c,d=[Image.open(path(n,q,tag,arm)) for tag in ('vis0','vis1') for arm in 'AB']
   dv=dif(a,b); dr=dif(d,c)
   z=compare(a,b)
   x,y=z[4:6]
   w.writerow([q,f'{n:02}',len(dv),len(dr),sum(dr.get(k)==v for k,v in dv.items()),*z[3:6],*z[7:9]])
   rows.append([(f'{n:02} q{q} {s} ({x},{y})',cut(img,x,y)) for s,img in zip(['vis0 A','vis0 B','vis1 A','vis1 B'],[a,b,c,d])])
   if n in [8,10,16]: small.append([(f'{n:02} q{q} {s}',img.convert('RGB').resize((420,296))) for s,img in zip(['vis0 A','vis0 B'],[a,b])])
  cropgrid(rows,'-'.join(f'{i:02}' for i in ids)+f'-q{q}-vis.png')
  sheet(small,('08-10' if q==1 else '16')+f'-q{q}-wide.png')
