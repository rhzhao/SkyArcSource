"""Pole221 step 1 · cast output-pixel rays into the real compact district
geometry for a motion frame (validated nora camera from beacon.py) and list
the first hits. Used only to identify which faces form the lamp head / pole.
Usage: python3 -B probe_rays.py SRC221 RUN_DATA_DIR FRAME W H "x,y;x,y;..." OUT.json"""
import json, sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import numpy as np, csv
import beacon as bc
import kovik_segments as k
from raycast import faces_rgb


def load_tris(src):
    tri, meta = [], []
    for d, n in k.LAYERS:
        for q, kk, rgb, i in faces_rgb(open(f"{src}/graphics/assets/{d}/{n}.z", "rb").read()):
            for t in ([(0, 1, 2)] + ([(0, 2, 3)] if len(q) == 4 else [])):
                tri.append([q[t[0]], q[t[1]], q[t[2]]]); meta.append((n, i, kk, rgb, len(q)))
    return np.array(tri, dtype=np.float32).astype(np.float64), meta


def cam_for(run, frame, w, h):
    nora = {int(r["serial"]): r for r in csv.DictReader(open(f"{run}/nora.csv"))}
    flight = {i: r for i, r in enumerate(csv.DictReader(open(f"{run}/flight.csv")), start=1)}
    sr = bc.serial(frame)
    t = float(nora[sr]["t"]); _, yaw, pitch = bc.at(t)
    fr = flight[sr]; origin = np.array([float(fr["x"]), float(fr["y"]), float(fr["z"])])
    eye, vp = camera(yaw, pitch, w / h)
    err = float(np.linalg.norm(origin + eye - np.array([float(nora[sr][c]) for c in ("cx", "cy", "cz")])))
    return origin, eye, vp, err, t


def camera(yaw, pitch, aspect):
    import math
    def ry(x):
        c, s = math.cos(x), math.sin(x); return np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])
    def rx(x):
        c, s = math.cos(x), math.sin(x); return np.array([[1, 0, 0], [0, c, -s], [0, s, c]])
    eye = ry(math.radians(-yaw)) @ rx(math.radians(-pitch)) @ np.array([0, 0, 30.5])
    f = 1 / math.tan(math.radians(39.) / 2)
    proj = np.array([[f / aspect, 0, 0, 0], [0, f, 0, 0], [0, 0, 0, .55], [0, 0, -1, 0]])
    fw = -eye / np.linalg.norm(eye); s = np.cross(fw, [0, 1., 0]); s /= np.linalg.norm(s); up = np.cross(s, fw)
    view = np.array([[*s, -s @ eye], [*up, -up @ eye], [*(-fw), fw @ eye], [0, 0, 0, 1.]])
    return eye, proj @ view


def cast(V, origin, eye, vp, ndc):
    inv = np.linalg.inv(vp)
    p0 = inv @ [ndc[0], ndc[1], 1., 1.]; p1 = inv @ [ndc[0], ndc[1], .5, 1.]
    p0 = p0[:3] / p0[3] + origin; p1 = p1[:3] / p1[3] + origin
    dv = (p1 - p0) / np.linalg.norm(p1 - p0); o = origin + eye
    e1 = V[:, 1] - V[:, 0]; e2 = V[:, 2] - V[:, 0]
    h = np.cross(dv, e2); det = np.einsum('ij,ij->i', e1, h)
    with np.errstate(divide='ignore', invalid='ignore'):
        inv_det = 1. / det
        s = o - V[:, 0]; u = np.einsum('ij,ij->i', s, h) * inv_det
        q = np.cross(s, e1); v = (q @ dv) * inv_det; tt = np.einsum('ij,ij->i', e2, q) * inv_det
    ok = (np.abs(det) > 1e-12) & (u >= 0) & (v >= 0) & (u + v <= 1) & (tt > 0)
    idx = np.where(ok)[0]
    return sorted(zip(tt[idx].tolist(), idx.tolist()))


def main():
    src, run, frame, w, h, pts, out = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4]), int(sys.argv[5]), sys.argv[6], sys.argv[7]
    V, meta = load_tris(src)
    origin, eye, vp, err, t = cam_for(run, frame, w, h)
    res = dict(frame=frame, t=t, eye_err_m=err, hits=[])
    for p in pts.split(";"):
        x, y = map(float, p.split(","))
        ndc = (2 * (x + .5) / bc.OUT_W - 1, 1 - 2 * (y + .5) / bc.OUT_H)
        hs = cast(V, origin, eye, vp, ndc)[:3]
        res["hits"].append(dict(px=[x, y], hits=[dict(dist=round(d, 3), tri=i, district=meta[i][0], face=meta[i][1],
                                                       material=meta[i][2], rgb=list(meta[i][3])) for d, i in hs]))
        print((x, y), [(round(d, 2), meta[i][0], meta[i][1], meta[i][2], meta[i][3]) for d, i in hs])
    json.dump(res, open(out, "x"), indent=1)
    print("eye_err", err)


if __name__ == "__main__":
    main()
