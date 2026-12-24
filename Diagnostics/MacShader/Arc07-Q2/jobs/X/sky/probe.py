"""Text and arithmetic only: which reflected rays can show the shared window sky at all?  python3 -B probe.py -> probe.json
Uses the recorded X2 round-1 inputs and visibility. Runs no candidate and compiles nothing.
x2_glass keeps the sky with weight smoothstep(-0.04, 0.06, ray.y) once the ray points down, so ray.y <= -0.04 throws it away."""
import json, struct
from pathlib import Path
import numpy as np
X = Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs/X2/tmp'); H = Path(__file__).resolve().parent
def scene(name):
    b = (X/f'{name}.bin').read_bytes(); h = struct.unpack_from('8i', b); f = struct.unpack_from('21f', b, 32); W, Hh, T = h[1:4]
    a = np.frombuffer(b, '<f4', offset=116).reshape(T, 40).astype('f8'); xy = np.frombuffer(b, '<i4', offset=116).reshape(T, 40)[:, :6].reshape(T, 3, 2).astype('f8')
    o = (X/f'{name}.out').read_bytes(); N = W*Hh; at = len(o) - 13*N
    own = np.frombuffer(o, '<i4', N, at); sten = np.frombuffer(o, 'u1', N, at + 4*N); i = np.flatnonzero((own >= 0) & (sten == 1)); t = own[i]
    px, py = (i % W)*256 + 128., (i // W)*256 + 128.; v = xy[t]
    e = [(v[:, (k+1)%3, 0]-v[:, k, 0])*(py-v[:, k, 1]) - (v[:, (k+1)%3, 1]-v[:, k, 1])*(px-v[:, k, 0]) for k in range(3)]
    q = np.stack([e[1], e[2], e[0]], 1) / a[t, 6:9]; q /= q.sum(1, keepdims=True)          # perspective weights
    rel = (a[t, 9:18].reshape(-1, 3, 3) * q[:, :, None]).sum(1) - np.array(f[:3]); n = (a[t, 18:27].reshape(-1, 3, 3) * q[:, :, None]).sum(1)
    return t, rel, n, np.rint(a[t, 30])
def count(t, rel, n, own_tag, turn, up):
    rel, n = rel.copy(), n.copy()
    if up: rel[:, 1] *= -1; n[:, 1] *= -1
    k = own_tag if turn < 0 else (t//2 + turn) % 69; d = rel/np.linalg.norm(rel, axis=1, keepdims=True); y = d[:, 1] - 2*(d*n).sum(1)*n[:, 1]
    glass = np.isin(k, (1, 2, 4, 5)) & (abs(n[:, 1]) < .58)
    return dict(pane_pixels=int(glass.sum()), sky_can_show=int((glass & (y > -.04)).sum()), highest_ray_y=round(float(y[glass].max()), 4) if glass.any() else None)
out = []
for name, turns in (('synthetic-day', (0, 17, 34, 51, -1)), ('synthetic-lowsun', (0, 34, -1)), ('synthetic-delete', (-1,)), ('synthetic-recolour', (-1,)), ('synthetic-move', (-1,)), ('x1-day', (0, 34, -1))):
    s = scene(name)
    for turn in turns:
        for up in (0, 1): out.append(dict(input=name, turn=turn, camera='looking up (mirrored)' if up else 'original', **count(*s, turn, up))); print(out[-1])
(H/'probe.json').write_text(json.dumps(out, indent=1) + '\n')
