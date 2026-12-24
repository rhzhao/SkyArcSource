from audit import *
from PIL import ImageDraw,ImageFont
targets=[(1,2580,922),(2,653,1699),(3,2664,1021),(4,1308,874),(4,159,875)]
panel=Image.new('RGB',(1000,5*250));draw=ImageDraw.Draw(panel)
with (out/'samples.csv').open('w') as sf:
 r=csv.writer(sf);r.writerow('set file x y K L M N O P'.split())
 for j,period in enumerate(['Day','Dusk']):
  g='Nora/'+period
  for i,(n,x,y) in enumerate(targets):
   f=f'Nora-{n:02}.png'
   im=get(g,f,'K')
   v=[get(g,f,a).getpixel((x,y)) for a in groups[g,f]]
   r.writerow([g,f,x,y,*('/'.join(map(str,p[:3])) for p in v)])
   crop=im.crop((x-62,y-28,x+63,y+28)).resize((500,224),Image.Resampling.NEAREST)
   l=500*j;t=250*i
   panel.paste(crop,(l,t+25))
   draw.text((l,t),f'{g}/K/{f} {x},{y}',font=ImageFont.load_default(size=16))
   draw.rectangle((l+242,t+130,l+257,t+145),outline='magenta',width=1)
panel.save(out/'tmp'/'Nora-01-04-samples.jpg',quality=99,subsampling=0)
