"""OWN11 · read only. List records a..z with detail, material, centroid, y range."""
from pathlib import Path
import sys
import numpy as np
sys.path.insert(0, str(Path(__file__).parent))
from survey import decode, verts
root, packet, a, z = Path(sys.argv[1]), sys.argv[2], int(sys.argv[3]), int(sys.argv[4])
sha, b, head, off, shells, tail, size = decode(root/'graphics/assets'/packet)
for j in range(a, z):
    q = verts(b, head, off, j); c = q.mean(0)
    print(j, head[j,0], 'd', head[j,1], 'k', head[j,2], 'rgb', head[j,3:6].tolist(), 'c', np.round(c,2).tolist(), 'y', round(float(q[:,1].min()),3), round(float(q[:,1].max()),3))
