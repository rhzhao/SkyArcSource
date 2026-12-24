from check import *
def focus():
 out=Image.new('RGB',(1000,4*255));pen=ImageDraw.Draw(out)
 for j,g in enumerate(['ND','NS']):
  ds=group(g)
  data=json.load(open(M/'compare'/(ds[2].parent.name+'-control.json')))['data']
  for i,v in enumerate(data):
   s=v['id'];x,y=v['x'],v['y']
   a,b=[Image.open(d/(s+'.png')) for d in ds[1:3]]
   p,q=[im.getpixel((x,y)) for im in [a,b]]
   assert max(abs(m-n) for m,n in zip(p,q))==v['max']
   print(g,s,x,y,p,q,flush=True)
   for k,im in enumerate([a,b]):
    pos=(j*500+k*250,i*255+24)
    pen.text((pos[0],pos[1]-21),f'{g}{s} {"AB"[k]} {x},{y}',font_size=16)
    out.paste(im.crop((x-124,y-115,x+125,y+116)),pos)
   if i in (0,3):
    d=ImageChops.difference(a,b)
    r,gr,bl,al=d.split()
    mask=ImageChops.lighter(r,ImageChops.lighter(gr,bl))
    print('bbox',mask.getbbox(),'nonzero',sum(mask.histogram()[1:]),'max',mask.getextrema()[1],'alpha',al.getbbox())
 out.save(J/'Nora01-04-points.jpg',quality=98)
def mac():
 for rc in [1,2]:
  for arms,ids in [('abcd',[1,2,3,4]),(['lake0','lake1','lake2'],[24])]:
   ds=[M/('mac-rc'+str(rc)+a)/'data' for a in arms]
   for d in ds:
    rt=rows(d,'route218')
    print(d.parent.name,len(rt),rt[0]['arm'],sum(int(x['hidden_sea']) for x in rt),[i for i in ids if not filecmp.cmp(ds[0]/('%02d.png'%i),d/('%02d.png'%i),shallow=False)], 'same rc1', [filecmp.cmp(M/d.parent.name.replace('rc2','rc1')/'data'/('%02d.png'%i),d/('%02d.png'%i),shallow=False) for i in ids])
   if len(ids)==4:
    states=[('a',1),('b',2),('c',3),('d',4)]
    out=Image.new('RGB',(4*374,4*284)); pen=ImageDraw.Draw(out)
    for i in ids:
     for j,d in enumerate(ds):
      im=Image.open(d/('%02d.png'%i));im.thumbnail((374,264));x=j*374;y=(i-1)*284
      pen.text((x,y),f'Nora{i:02d} {d.parent.name}',font_size=14);out.paste(im,(x,y+20))
    out.save(J/('Mac%d-Nora01-04.jpg'%rc),quality=91)
   else:
    out=Image.new('RGB',(3*450,338)); pen=ImageDraw.Draw(out)
    for j,d in enumerate(ds):
     im=Image.open(d/'24.png');im.thumbnail((450,318));x=j*450
     pen.text((x,0),f'24 {d.parent.name}',font_size=14);out.paste(im,(x,20))
    out.save(J/('Mac%d-24.jpg'%rc),quality=91)
if __name__=='__main__':focus();mac()
