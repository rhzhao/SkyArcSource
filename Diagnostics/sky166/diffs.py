import sys,os
from PIL import Image
import numpy as np
from pathlib import Path
base,folder=map(Path,sys.argv[1:])
print("id,pixels,gt8,max,mean")
for path in sorted(folder.glob("*.png")):
 a=np.asarray(Image.open(path))[:,:,:3].astype('int16')
 b=np.asarray(Image.open(base/path.name))[:,:,:3].astype('int16')
 err=np.abs(a-b)
 print(path.stem,(err.max(2)>0).sum(),(err.max(2)>8).sum(),err.max(),round(err.mean(),7),sep=',')
