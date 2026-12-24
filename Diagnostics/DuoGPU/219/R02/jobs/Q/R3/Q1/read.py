from PIL import Image, ImageDraw
from pathlib import Path
import csv,sys
I=Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/images/blind/03')
def get(v,n,t='Day',a='K'):
 return Image.open(I/v/t/a/f'frame-{n:04}.png').convert('RGB')
def sample(v,n,t='Day',a='K',rect=None,width=1200):
 im=get(v,n,t,a)
 if rect: im=im.crop(rect)
 if im.width>width: im=im.resize((width,round(width*im.height/im.width)),Image.Resampling.LANCZOS)
 im.save(f'tmp/{v}-{t}-{a}-{n:04}.png',compress_level=1)
if __name__=='__main__':
 for v,n in [('Port',186),('Lake',429),('East',489),('Roof',534)]: sample(v,n)
