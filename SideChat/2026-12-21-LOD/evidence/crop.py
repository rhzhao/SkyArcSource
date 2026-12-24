import sys
from PIL import Image; import numpy as np
# crop.py out zoom dir serial arms(comma) x,y,w,h ...
out,z,d,s,arms=sys.argv[1:6]; z=int(z)
im=[Image.open(f'{d}/{s}-{k}.png') for k in arms.split(',')]
rows=[]
for b in sys.argv[6:]:
    x,y,w,h=map(int,b.split(','))
    rows.append(np.concatenate([np.asarray(i.crop((x,y,x+w,y+h)).resize((w*z,h*z),0)) for i in im],1))
Image.fromarray(np.concatenate(rows,0)).save(out)
