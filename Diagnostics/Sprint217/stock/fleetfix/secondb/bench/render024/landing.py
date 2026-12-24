"""Export test::review_airport captures and check forced full shadow redraw."""
from pathlib import Path
import sys
import numpy as np
from PIL import Image
for name in sys.argv[1:]:
    p=Path(name)
    for j in range(1,9):
        shot=f'L{j:02d}'
        def read(k):
            return Image.frombytes('RGBA',(1536,1081),(p/f'{shot}-{k}.bgra').read_bytes(),'raw','BGRA').convert('RGB')
        a=read(1)
        a.save(p/f'{shot}.png')
        for k in (0, 2):
            delta=np.abs(np.asarray(a,dtype=int)-np.asarray(read(k)))
            print(name,shot,k,(delta.max(2)>0).sum(),delta.max())
            assert not delta.any(), (name,shot,k)
