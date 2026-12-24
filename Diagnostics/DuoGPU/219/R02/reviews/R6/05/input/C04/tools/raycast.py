"""C04 Beacon221 · cast the observed Roof red peaks into the real compact
district geometry (8 KOVIK packets) with the validated nora camera, and report
the first hits (district, face ordinal, material, face RGB byte colour,
distance, height above the hit roof). Read only. Lights from beacon.py.
Usage: python3 -B raycast.py SRC221 RUN_DATA_DIR TRACKS_CSV BEACON_JSON OUT.json
"""
import csv, json, math, struct, sys, zlib, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import numpy as np
import beacon as bc
import kovik_segments as k


def faces_rgb(blob):
    """Like kovik_segments.faces_of, plus the face RGB bytes."""
    raw = zlib.decompress(blob)
    faces, nv, ni = struct.unpack_from("<3I", raw, 8)
    pos, out = 20, []
    for i in range(faces):
        n, detail, kk, r, g, b = raw[pos:pos + 6]
        pos += 6
        pts = struct.unpack_from("<%df" % (3 * n), raw, pos)
        pos += 12 * n
        if 24 <= kk <= 27:
            pos += 12
        q = [pts[3 * j:3 * j + 3] for j in range(n)]
        out.append((q, kk, (r, g, b), i))
    return out


def main():
    src, run, tracks, bjson, out = sys.argv[1:6]
    tri, meta = [], []
    for d, n in k.LAYERS:
        for q, kk, rgb, i in faces_rgb(open(f"{src}/graphics/assets/{d}/{n}.z", "rb").read()):
            for t in ([(0, 1, 2)] + ([(0, 2, 3)] if len(q) == 4 else [])):
                tri.append([q[t[0]], q[t[1]], q[t[2]]])
                meta.append((n, i, kk, rgb))
    V = np.array(tri, dtype=np.float32).astype(np.float64)
    lo, hi = V.min(1), V.max(1)
    nora = {int(r["serial"]): r for r in csv.DictReader(open(f"{run}/nora.csv"))}
    flight = {i: r for i, r in enumerate(csv.DictReader(open(f"{run}/flight.csv")), start=1)}
    obs = [r for r in csv.reader(open(tracks)) if r and r[0] == "Roof"]
    lights = json.load(open(bjson))
    res = []
    for r in obs:
        tod, f = r[1], int(r[2])
        sr = bc.serial(f)
        t = float(nora[sr]["t"]); _, yaw, pitch = bc.at(t)
        fr = flight[sr]; origin = np.array([float(fr["x"]), float(fr["y"]), float(fr["z"])])
        eye, vp = bc.camera(yaw, pitch)
        cam = origin + eye
        inv = np.linalg.inv(vp)
        for label, (px, py) in (("lower", (int(r[3]), int(r[4]))), ("upper", (int(r[8]), int(r[9])))):
            x = 2 * (px + .5) / bc.OUT_W - 1; y = 1 - 2 * (py + .5) / bc.OUT_H
            p0 = inv @ [x, y, 1., 1.]; p1 = inv @ [x, y, .5, 1.]
            p0 = p0[:3] / p0[3] + origin; p1 = p1[:3] / p1[3] + origin
            dv = (p1 - p0) / np.linalg.norm(p1 - p0)
            # coarse slab filter then Moller-Trumbore
            tmin = np.max(np.minimum((lo - cam) / np.where(dv == 0, 1e-12, dv), (hi - cam) / np.where(dv == 0, 1e-12, dv)), axis=1)
            tmax = np.min(np.maximum((lo - cam) / np.where(dv == 0, 1e-12, dv), (hi - cam) / np.where(dv == 0, 1e-12, dv)), axis=1)
            cand = np.where((tmax >= np.maximum(tmin, 0)) & (tmin < 5000))[0]
            hits = []
            for m in cand:
                a, b, c = V[m]
                e1, e2 = b - a, c - a
                h = np.cross(dv, e2); det = e1 @ h
                if abs(det) < 1e-12:
                    continue
                s = cam - a; u = (s @ h) / det
                if u < 0 or u > 1:
                    continue
                q = np.cross(s, e1); v = (dv @ q) / det
                if v < 0 or u + v > 1:
                    continue
                tt = (e2 @ q) / det
                if tt > 0:
                    hits.append((tt, m))
            hits.sort()
            rows = [dict(dist=round(tt, 3), district=meta[m][0], face=meta[m][1], material=meta[m][2], rgb=list(meta[m][3]),
                         point=[round(x_, 3) for x_ in (cam + tt * dv)]) for tt, m in hits[:4]]
            res.append(dict(tod=tod, frame=f, peak=label, px=[px, py], cam=[round(x_, 3) for x_ in cam], hits=rows))
            print(tod, f, label, (px, py), rows[:2])
    json.dump(res, open(out, "x"), indent=1)


if __name__ == "__main__":
    main()
