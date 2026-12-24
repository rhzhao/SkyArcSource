"""sheet.py out zoom serial arm runA runB x,y ... : truth | today | A | B around each block, mean pictures"""
import sys,numpy as np
from PIL import Image
out,z,s,arm,A,B=sys.argv[1:7];z=int(z);R='/Volumes/SkyArcStorage/Diagnostics/LOD/02/opus/runs/'
im=[Image.open(f'{R}{r}/{s}-{k}.png') for r,k in ((A,'truth'),(A,'today-mean'),(A,arm+'-mean'),(B,arm+'-mean'))];rows=[]
for b in sys.argv[7:]:
    x,y=map(int,b.split(','));x=min(max(0,x-32),1536-80);y=min(max(0,y-12),1081-40);rows.append(np.concatenate([np.asarray(i.crop((x,y,x+80,y+40)).resize((80*z,40*z),0)) for i in im],1))
Image.fromarray(np.concatenate(rows,0)).save(out)
