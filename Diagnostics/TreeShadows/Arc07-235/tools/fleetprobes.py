import numpy as np, re, sys
from pathlib import Path
D=Path(__file__).resolve().parents[1]
ships=[(int(i),float(x),float(y),float(z),float(r)) for i,x,y,z,r in re.findall(r'ship (\d+) x=([-\d.]+) y=([-\d.]+) z=([-\d.]+) r=([-\d.]+)',(D/'logs/ship-cpu.log').read_text())]
f=np.fromfile(D/'shots/repeated-dusk-ctrl1/horizon.bin',np.uint8).reshape(3073,3073,4)
for i,x,y,z,r in ships:
 u,v=round(x/16+1536),round(z/16+1536)
 s=f[v-1:v+2,u-1:u+2]
 q=(s[:,:,2]*256.+s[:,:,3])/12.-512
 print(i,x,y,z,r,round(q.min()),round(q.max()))
