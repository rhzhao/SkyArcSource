from pathlib import Path
import sys,numpy as np,os
for name in sys.argv[1:]:
 p=Path(name)
 imgs=[p/f"03-{i:04}.bgra" for i in range(12)]
 assert len(imgs)==12,imgs
 def read(f):return np.memmap(f,mode='r',dtype=np.uint8).reshape(-1,4)[:,:3]
 a=read(imgs[-1])
 counts=[int(np.count_nonzero((a!=read(f)).any(1))) for f in imgs]
 print(p.name,*counts)
