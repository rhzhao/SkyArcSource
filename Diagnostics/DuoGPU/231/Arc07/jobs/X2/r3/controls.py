"""Write negative-control fixtures for the already built round-2 program. python3 -B controls.py
Each keeps X1's 43,871 triangles and 12x11 grid, so the vertex floor stays put. Only the visible part differs."""
import hashlib, json, subprocess
from pathlib import Path
import numpy as np
H = Path(__file__).resolve().parent; X = H.parent/'r2/fixture'; F = np.float32
base = np.fromfile(X/'vertices.bin', F).reshape(-1,11); wall, later = base[:-6].copy(), base[-6:]; params = np.fromfile(X/'params.bin', F).reshape(6,4); T = len(wall)//3
right, up, look = (params[i,:3].astype(np.float64) for i in (1,2,3)); full = params[4].astype(np.float64)
def pad(v):
    out = np.zeros((T*3,11), F); out[:len(v)] = v; out[len(v):] = v[0]; return out                 # repeats of one corner: zero area
def grid(edge):
    v = []
    for y in range(0,96,edge):
        for x in range(0,128,edge):
            for i, j in ((0,0),(1,0),(1,1),(0,0),(1,1),(0,1)):
                px, py = x+i*edge, y+j*edge; w = 100.; nx = (px+full[2])/full[0]*2-1; ny = 1-(py+full[3])/full[1]*2
                v.append([(px/128*2-1)*w, (1-py/96*2)*w, .55, w, *((look+right*nx+up*ny)*w), .2, .1, .05, 40])
    return np.array(v, F)
big = grid(128)[:6].copy(); big[:,1] = np.where(big[:,1] < 0, -100., big[:,1])                     # one quad, two triangles, whole cell
def fnv(b):
    b += bytes(-len(b)%8); h = 0xcbf29ce484222325
    for w in np.frombuffer(b,'<u8').tolist(): h = ((h^w)*0x100000001b3)&0xffffffffffffffff
    return f'{h:016x}'
one = wall.copy(); one[:,7:] = [.2,.1,.05,40]
ids = np.fromfile(X/'ref_id.bin','<u4'); keep = np.unique(ids[ids>0])-1
sets = {'x1': wall, 'big': pad(big), **{f'grid{e}': pad(grid(e)) for e in (2,4,8,16)}, 'x1-one-material': one, 'x1-visible-only': pad(wall.reshape(T,3,11)[keep].reshape(-1,11))}
rows = {}
for n, v in sets.items():
    d = H/'controls'/n; d.mkdir(parents=True, exist_ok=True); (d/'vertices.bin').write_bytes(np.concatenate([v,later]).astype(F).tobytes()); (d/'params.bin').write_bytes((X/'params.bin').read_bytes())
    r = json.loads(subprocess.run([str(H/'tmp/lanes'), str(d/'vertices.bin')], check=True, capture_output=True, text=True).stdout)
    r.update(ratio_if_helpers_cost=round(r['f_dear_lanes']/r['x_dear_px'],3), ratio_if_helpers_free=1.0, vertices_fnv=fnv((d/'vertices.bin').read_bytes()), sha256=hashlib.sha256((d/'vertices.bin').read_bytes()).hexdigest()); rows[n] = r
    print(n, {k: r[k] for k in ('visible_px','f_dear_lanes','x_dear_px','ratio_if_helpers_cost')})
(H/'controls/expected.json').write_text(json.dumps(rows, indent=1)+'\n')
