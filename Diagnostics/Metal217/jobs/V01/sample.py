from pathlib import Path
import csv,struct,json
from PIL import Image, ImageChops, ImageDraw
root=Path(__file__).resolve().parent
survey=root.parent.parent/'survey'
def folder(q,tag):
 a={'vis0':'A-B','vis1':'B-A'}.get(tag,'A-A')
 return survey/f'{a}-{q}-photo-{tag}'
def path(n,q,t,arm='A'):
 return folder(q,t)/arm/f'{n:02}.png'
def sign(p):
 with p.open('rb') as f:
  h=f.read(41)
  k,t=struct.unpack('>I4s',h[-8:])
  assert t==b'IDAT' and p.stat().st_size==k+57
  f.seek(k,1)
  return h[16:24],k,f.read(4).hex()
def compare(a,b):
 d=ImageChops.difference(a,b)
 r,g,bl,al=d.split()
 c=ImageChops.lighter(ImageChops.lighter(r,g),bl)
 h=c.histogram()
 peak=c.getextrema()[1]
 x,y=0,0
 if peak:
  i=c.tobytes().index(peak)
  y,x=divmod(i,c.width)
 return [sum(h[1:]),sum(h[9:]),sum(h[33:]),peak,x,y,al.histogram()[0]!=a.width*a.height,a.getpixel((x,y))[:3] if peak else '',b.getpixel((x,y))[:3] if peak else '',c.getbbox()]
def sheet(rows,name,w=422):
 h=round(w*1081/1536)
 out=Image.new('RGB',(w*len(rows[0]),(h+21)*len(rows)))
 draw=ImageDraw.Draw(out)
 for j,row in enumerate(rows):
  for i,(s,img) in enumerate(row):
   draw.text((i*w+4,j*(h+21)+3),s,fill='white')
   out.paste(img.convert('RGB').resize((w,h),Image.Resampling.BILINEAR),(i*w,j*(h+21)+21))
 out.save(root/'tmp'/name)
def hills(nums):
 rows=[]
 for n in nums:
  imgs=[(f'{n:02} {t}',Image.open(path(n,1,t))) for t in ('hilloff','hillon','hill64')]
  for t,b in imgs[1:]:
   z=compare(imgs[0][1],b)
   print(t,z)
   writer.writerow([f'{n:02}',t.split()[1]]+z)
  rows.append([(s,a.convert('RGB').resize((448,315))) for s,a in imgs])
 sheet(rows,'-'.join(f'{n:02}' for n in nums)+'.png',448)
if __name__=='__main__':
 with open(root/'headers.csv','w') as f:
  wr=csv.writer(f)
  wr.writerow(['id','ms','off_bytes','off_crc','on_bytes','on_crc','64_bytes','64_crc','off_eq_on_header_crc','off_eq_64_header_crc'])
  for n in range(1,57):
   x=[sign(path(n,1,t)) for t in ('hilloff','hillon','hill64')]
   ms=list(csv.DictReader((folder(1,'hilloff')/'diff.csv').open()))[(n-1)*4]['ms']
   wr.writerow([f'{n:02}',ms]+[v for s in x for v in s[1:]]+[x[0]==x[1],x[0]==x[2]])
 with open(root/'hill_sample.csv','w') as f:
  writer=csv.writer(f)
  writer.writerow(['id','candidate','n','gt8','gt32','peak','x','y','alpha_diff','off_rgb','candidate_rgb','bbox_exclusive'])
  hills([9,11,23,25])
  hills([2,5,7,13])
  hills([16,21,27,28])
  hills([35,37,39,53])
