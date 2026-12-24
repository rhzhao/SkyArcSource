from pathlib import Path
from PIL import Image,ImageChops,ImageDraw
import csv,sys
s=Path(__file__).resolve().parents[2]/'survey'
def load(key,i,side='A'):
 p=s/key/side/f'{i:02}.png'
 im=Image.open(p)
 assert im.size==((1536,1081) if '-1-photo' in key else (2853,2007)) and im.mode=='RGBA'
 im.load()
 return im
def compare(a,b,key,i,out,shot=False):
 d=ImageChops.difference(a,b)
 r,g,bl,alpha=d.split()
 m=ImageChops.lighter(ImageChops.lighter(r,g),bl)
 h=m.histogram()
 k=max(j for j,n in enumerate(h) if n)
 pos=m.point([255 if j==k else 0 for j in range(256)]).getbbox() if k else None
 x=y=None
 if pos:
  y=pos[1];x=m.crop((0,y,a.width,y+1)).point([255 if j==k else 0 for j in range(256)]).getbbox()[0]
  if shot:
   w=150;l=min(a.width-w*2,max(0,x-w));t=min(a.height-w,max(0,y-w//2))
   rect=(l,t,l+2*w,t+w)
   img=Image.new('RGB',(w*4,w+20));img.paste(a.crop(rect),(0,20));img.paste(b.crop(rect),(w*2,20))
   ImageDraw.Draw(img).text((3,2),f'{i:02} {key}  ({x},{y}) local ({x-l},{y-t})')
   img.save(f'{i:02}-{key}.png')
 row=[f'{i:02}',key,sum(h[1:]),sum(h[9:]),sum(h[33:]),k,x,y,a.getpixel((x,y)) if k else '',b.getpixel((x,y)) if k else '',m.getbbox(),bool(alpha.getbbox())]
 out.writerow(row)
 print(*row,flush=True)
def sheet(i,ims,key,w=360):
 h=round(w*1081/1536)
 img=Image.new('RGB',(w*len(ims),h+20))
 for j,(name,a) in enumerate(ims):
  img.paste(a.resize((w,h),Image.Resampling.BILINEAR),(j*w,20)); ImageDraw.Draw(img).text((j*w+4,2),f'{i:02} {name}')
 img.save(f'{i:02}-{key}.jpg',quality=93)
def run(mode):
 with open(f'{mode}.csv','x') as f:
  out=csv.writer(f);out.writerow('id key n gt8 gt32 peak x y ref test bbox alpha'.split())
  if mode=='hill':
   for i in [1,2,3,4,5,6,7,8,9,10,11,12,13,14,20,21,22,23,24,27,28,34,35,38,41,48,52,55]:
    a=load('A-A-1-photo-hilloff',i);ims=[('hilloff',a)]
    if i in [6,7,8,10,13,20,21,22,24,27,28,34,38,41,52]:
     for val in ['on','64']:
      b=load('A-A-1-photo-hill'+val,i);ims.append(('hill'+val,b));compare(a,b,'hill'+val,i,out,True)
    sheet(i,ims,'hill',480)
  if mode=='vis':
   for q,ids in [(1,[10,20,21,22,24,27]),(2,[16,21,24,27])]:
    for i in ids:
     ims=[]
     for t,pref in enumerate(['A-B','B-A']):
      key=f'{pref}-{q}-photo-vis{t}'
      a,b=[load(key,i,u) for u in ('AB' if t==0 else 'BA')]
      compare(a,b,f'q{q}vis{t}',i,out,True)
      ims.extend([(pref+' AA',a),(pref+' M03+SEA',b)])
      if t==1:compare(ims[0][1],a,f'q{q}ref',i,out);compare(ims[1][1],b,f'q{q}cand',i,out)
     sheet(i,ims,f'q{q}vis')
  if mode=='sun':
   for i in [6,7,13,20,21,27]:
    ims=[]
    for val in ['direct','bounce','sky','all']:
     key='A-Sunsplit_'+val+'-1-photo-power1'
     a,b=[load(key,i,u) for u in 'AB']
     if ims:compare(ims[0][1],a,'ref'+val,i,out)
     else:ims.append(('ref',a))
     ims.append((val,b));compare(a,b,val,i,out)
    sheet(i,ims,mode,380)
    for x,y in {27:[(1462,1058),(405,915),(1279,382)],20:[(496,476),(788,399)],21:[(1237,951),(286,756)],6:[(776,420)],7:[(1447,645)],13:[(129,634)]}[i]:
     print(i,x,y,[a.getpixel((x,y))[:3] for _,a in ims])
if __name__=='__main__':run(sys.argv[1])
