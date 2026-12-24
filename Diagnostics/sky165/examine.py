from pathlib import Path as P
import numpy as np
from PIL import Image
p=P('/tmp/sky165')
load=lambda f:np.asarray(Image.open(f).convert('RGBA'))
im=load(p/'a1/01.png'); ref=load(P('reports/apple164/frames/01.png'))
mask=(im!=ref).any(axis=2)
for cls in ['old','candidate']:
 print(cls)
 for img in sorted(p.glob('native-'+cls+'-*/01.png')):
  a=load(img)
  print(img.parent.name, np.any(a!=im,axis=2).sum(),np.any(a[mask]!=im[mask],axis=1).sum(),np.any(a[mask]!=ref[mask],axis=1).sum())
