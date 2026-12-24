"""Pole221 · exact sample-centre coverage and nearest-occluder test for the
East waterfront lamp pole (district 04, faces 464461-464465 = pole box
0.16 x 0.16 x 5.90 m; head 464466-464470, material 47) on the two real
sampling grids, from the validated nora camera. Read only; no rendering.

K = balanced q1: render grid 1536 x 1081, camera aspect 1536/1081.
L = native q2:   render grid 2853 x 2007, camera aspect 2853/2007.
For every pole triangle: raster-space vertices, then every render-grid pixel
centre (i+.5, j+.5) inside (edge functions; ties on an edge counted apart).
Each covered centre is ray-cast against all district triangles within 60 m
of the lamp: visible if the nearest hit is the pole itself, else occluded
(occluder face/material reported). Also projected pole width in grid px.
Usage: python3 -B pole_cover.py SRC221 RUN_K RUN_L "frames" OUT.json"""
import json, math, sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import numpy as np
import probe_rays as pr
import kovik_segments as k
from raycast import faces_rgb

POLE = range(464461, 464466)
HEAD = range(464466, 464471)


def main():
    src, run_k, run_l, frames, out = sys.argv[1:6]
    frames = [int(f) for f in frames.split(",")]
    fs = faces_rgb(open(f"{src}/graphics/assets/atlas152/04.z", "rb").read())
    lamp = np.array([3054.35, 24.5, -3272.88])
    near_t, near_m = [], []
    for q, kk, rgb, i in fs:
        if any(abs(p[0] - lamp[0]) < 60 and abs(p[2] - lamp[2]) < 60 for p in q):
            for t in ([(0, 1, 2)] + ([(0, 2, 3)] if len(q) == 4 else [])):
                near_t.append([q[t[0]], q[t[1]], q[t[2]]]); near_m.append((i, kk, rgb))
    NT = np.array(near_t, dtype=np.float32).astype(np.float64)
    pole_idx = [j for j, m in enumerate(near_m) if m[0] in POLE]
    head_idx = [j for j, m in enumerate(near_m) if m[0] in HEAD]
    res = dict(pole_faces=list(POLE), head_faces=list(HEAD), neighbourhood_tris=len(near_t), rows=[])
    for mode, run, W, H in (("K", run_k, 1536, 1081), ("L", run_l, 2853, 2007)):
        for f in frames:
            origin, eye, vp, err, t = pr.cam_for(run, f, W, H)
            cam = origin + eye

            def rast(p):
                c = vp @ [*(np.asarray(p) - origin), 1.]
                return np.array([(c[0] / c[3] + 1) / 2 * W, (1 - c[1] / c[3]) / 2 * H]), c[3]
            cover, ties, visible, occ = set(), 0, 0, {}
            spans = []
            for j in pole_idx:
                (a, wa), (b, wb), (c, wc) = (rast(v) for v in NT[j])
                lo = np.floor(np.minimum(np.minimum(a, b), c)).astype(int); hi = np.ceil(np.maximum(np.maximum(a, b), c)).astype(int)
                area = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
                if abs(area) < 1e-12:
                    continue
                for yy in range(lo[1], hi[1] + 1):
                    for xx in range(lo[0], hi[0] + 1):
                        p = np.array([xx + .5, yy + .5])
                        e = [(b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0]),
                             (c[0] - b[0]) * (p[1] - b[1]) - (c[1] - b[1]) * (p[0] - b[0]),
                             (a[0] - c[0]) * (p[1] - c[1]) - (a[1] - c[1]) * (p[0] - c[0])]
                        e = [x * np.sign(area) for x in e]
                        if all(x > 0 for x in e):
                            cover.add((xx, yy))
                        elif all(x >= 0 for x in e):
                            ties += 1; cover.add((xx, yy))
            # projected pole width: raster x-span of the box at mid height
            mid = [(3054.27, 24.5, -3272.96), (3054.43, 24.5, -3272.96), (3054.43, 24.5, -3272.8), (3054.27, 24.5, -3272.8)]
            xs = [rast(p)[0][0] for p in mid]
            top, bot = rast((3054.35, 27.26, -3272.88))[0], rast((3054.35, 21.54, -3272.88))[0]
            inv = np.linalg.inv(vp)
            for xx, yy in sorted(cover):
                ndc = (2 * (xx + .5) / W - 1, 1 - 2 * (yy + .5) / H)
                p0 = inv @ [ndc[0], ndc[1], 1., 1.]; p1 = inv @ [ndc[0], ndc[1], .5, 1.]
                p0 = p0[:3] / p0[3] + origin; p1 = p1[:3] / p1[3] + origin
                dv = (p1 - p0) / np.linalg.norm(p1 - p0)
                e1 = NT[:, 1] - NT[:, 0]; e2 = NT[:, 2] - NT[:, 0]
                hh = np.cross(dv, e2); det = np.einsum('ij,ij->i', e1, hh)
                with np.errstate(divide='ignore', invalid='ignore'):
                    s = cam - NT[:, 0]; u = np.einsum('ij,ij->i', s, hh) / det
                    qq = np.cross(s, e1); v = (qq @ dv) / det; tt = np.einsum('ij,ij->i', e2, qq) / det
                ok = (np.abs(det) > 1e-12) & (u >= -1e-9) & (v >= -1e-9) & (u + v <= 1 + 1e-9) & (tt > 0)
                idx = np.where(ok)[0]
                if not len(idx):
                    continue
                m = idx[np.argmin(tt[idx])]
                if m in pole_idx or m in head_idx:
                    visible += 1
                else:
                    key = f"{near_m[m][0]}:{near_m[m][1]}"
                    occ[key] = occ.get(key, 0) + 1
            res["rows"].append(dict(mode=mode, frame=f, t=t, eye_err_m=round(err, 5), grid=[W, H],
                                    distance_m=round(float(np.linalg.norm(lamp - cam)), 2),
                                    pole_width_grid_px=round(max(xs) - min(xs), 3),
                                    pole_x_grid=[round(min(xs), 3), round(max(xs), 3)],
                                    pole_y_grid=[round(top[1], 2), round(bot[1], 2)],
                                    covered_centres=len(cover), edge_ties=ties, visible_centres=visible, occluded=occ,
                                    covered_rows=len({y for _, y in cover})))
            r = res["rows"][-1]
            print(mode, f, r["distance_m"], r["pole_width_grid_px"], r["pole_x_grid"], r["pole_y_grid"], r["covered_centres"], r["visible_centres"], r["occluded"], r["edge_ties"])
    json.dump(res, open(out, "x"), indent=1)


if __name__ == "__main__":
    main()
