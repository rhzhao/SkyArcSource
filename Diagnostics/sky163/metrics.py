from pathlib import Path
from PIL import Image
import numpy as np,sys
p=Path('/tmp/sky163')
ref=sorted((p/'dev').glob('*/*.png'),key=lambda x:x.name)[:32]
dirs=sys.argv[1:]
def load(x):
 return np.asarray(Image.open(x).convert('RGB'),dtype=np.float32)
for d in dirs:
 vals=[]
 for i,x in enumerate(ref):
  a=load(x); b=load(p/d/x.name); delta=np.abs(a-b)
  vals.append([delta.mean(),np.mean(delta>25)*100])
 y=np.array(vals)
 print(d,'MAE & %>25',y.mean(0).round(2),'by period', y.reshape(4,8,2).mean(1).round(2).tolist())
 print(' '.join(f'{i+1:02d}:{q:.2f}' for i,(q,_) in enumerate(y)))
