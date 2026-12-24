from PIL import Image,ImageDraw
from pathlib import Path
import sys, numpy as np
I=Path(sys.argv[1]);loc,sun,seq,win,scale,mode=sys.argv[2:]; scale=float(scale)
ff=seq.split(',')
for j,n in enumerate(ff):
 f=f'frame-{int(n):04}.png'
 tiles=[]
 for arm in 'KL':
  im=Image.open(I/loc/sun/arm/f).convert('RGB')
  if win!='all': im=im.crop(tuple(map(int,win.split(','))))
  tiles.append(im)
 if 'd' in mode:
  a,b=[np.asarray(x).astype(np.int16) for x in tiles]
  tiles.append(Image.fromarray((np.abs(a-b).max(axis=2).astype(np.int32)*int(mode.split('d')[1])).clip(0,255).astype('uint8')).convert('RGB'))
 if mode=='K':tiles=tiles[:1]
 if mode=='L':tiles=tiles[1:2]
 if mode.startswith('only'):tiles=tiles[-1:]
 width,height=(int(scale*z) for z in im.size)
 if j==0:sheet=Image.new('RGB',(len(tiles)*width,len(ff)*(height+18)));dr=ImageDraw.Draw(sheet)
 for u,tile in enumerate(tiles):
  x,y=width*u,(height+18)*j
  dr.text((x+3,y+1),f'{loc}/{sun}/'+('diff' if mode.startswith('only') else 'L' if mode=='L' else ['K','L','diff'][u])+'/'+f,fill='white')
  sheet.paste(tile.resize((width,height),Image.Resampling.LANCZOS if scale<1 else Image.Resampling.NEAREST),(x,y+18))
sheet.save('tmp/'+loc+'-'+sun+'-'+seq+'-'+win+'-'+mode+'.png')
