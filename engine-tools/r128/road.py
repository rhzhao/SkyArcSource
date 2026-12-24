import numpy as np,json,struct
from pathlib import Path
grid=np.fromfile('.local/r128/grid',dtype='f4').reshape(3073,3073)
p=json.load(open('fixtures/world/Studio06.json'))
print(np.reshape(p['regions'][6]['polygonXZ'],(-1,2))[::5].astype(int).tolist()[:20])
for z in range(-2880,-2144,16):
 print(z,''.join('~' if h<=0 else str(min(9,round(h/6))) for h in grid[1536+z//16,1536+752//16:1536+1728//16]))
