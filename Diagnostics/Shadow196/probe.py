import numpy as np,pandas as pd,os
from pathlib import Path
x=np.memmap('unlimited.bin','f',mode='r').reshape(-1,12)
sel=(x[:,11]==2)&np.isin(x[:,10],[6,35,39,43,44])
assert sel.sum()==91342
with open('priority.bin','wb') as f:
 x[x[:,11]<2].tofile(f)
 x[sel].tofile(f)
