"""OWN11 · read only. Print spatially coherent ordinal runs near a shell:
each run is a maximal ordinal range whose record centroids stay within R m of the shell."""
from pathlib import Path
import sys, collections
import numpy as np
sys.path.insert(0, str(Path(__file__).parent))
from survey import decode, verts
root, packet, si, a, z, R = Path(sys.argv[1]), sys.argv[2], int(sys.argv[3]), int(sys.argv[4]), int(sys.argv[5]), float(sys.argv[6])
sha, b, head, off, shells, tail, size = decode(root/'graphics/assets'/packet)
s = shells[si]
cur = None
for j in range(a, z):
    c = verts(b, head, off, j).mean(0); near = np.hypot(c[0]-s[0], c[2]-s[2]) < R
    if near and cur is None: cur = [j, j, c, c]
    elif near: cur[1] = j; cur[2] = np.minimum(cur[2], c); cur[3] = np.maximum(cur[3], c)
    elif cur is not None:
        print('run', cur[0], cur[1], 'n', cur[1]-cur[0]+1, 'lo', cur[2].round(1).tolist(), 'hi', cur[3].round(1).tolist(), 'mats', sorted(collections.Counter(head[cur[0]:cur[1]+1,2].tolist()).items())); cur = None
if cur is not None: print('run', cur[0], cur[1], 'open')
