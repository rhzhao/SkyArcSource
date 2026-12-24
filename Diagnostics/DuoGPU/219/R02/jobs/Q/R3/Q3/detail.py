from verify import *
from PIL import Image, ImageDraw
def roi(s,t,first,last,box,cols=3,scale=1):
 x,y,X,Y=box
 W,H=int((X-x)*scale),int((Y-y)*scale)
 out=Image.new('RGB',(cols*W,((last-first)//cols+1)*(H+17)))
 for i in range(last-first+1):
  im=Image.open(pairs[s,t][first+i]['K']).convert('RGB').crop(box)
  pos=(i%cols*W,i//cols*(H+17))
  ImageDraw.Draw(out).text(pos,f'{s} {t} K=L {first+i:04d} ({x},{y})',fill='white')
  out.paste(im.resize((W,H)),(pos[0],pos[1]+17))
 out.save(f'tmp/{s}{t}-{first:04d}-{last:04d}-{x}-{y}.png')
if __name__=='__main__':
 for t in ('Day','Dusk'):
  roi('East',t,509,514,(0,1500,2853,2007),1,.42)
  roi('Roof',t,534,539,(1200,1140,1650,1510))
  roi('Port',t,204,209,(450,810,870,1110))
  roi('Lake',t,443,448,(2160,1080,2610,1440))
