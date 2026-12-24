"""C04 Stop221 · offline back-projection of a dev221c photo pixel to the C04
compact-page geometry (read only; no device, no GPU, no cargo).

Rebuilds, from the dev221c source tree only:
 - the photo camera (route::at(leg).camera, 43 deg, aspect 1536/1081,
   near 0.55, infinite reverse Z; origin = aircraft position),
 - scene.rs parent selection (visible sphere test on planes(vp), range LOD
   with detail 1, cutoff assumed infinite -> checked against route218),
 - V1 R3 edge plan (groups of consecutive selected parents, prefix/suffix
   runs with View::outside != 0 and !retain, page 3 unaligned = keep),
 - C04 R3 runs (DEFAULT, shore()).
Validation gate: the reproduced batches / candidates / tris / candidate_tris
must equal the device route218.csv row of the same shot, else the camera or
selection model is wrong and no pixel claim is made.
Then casts the pixel ray (and a +-R window) against every selected compact
triangle and reports page / parent / run / material / trimmed state.
Usage: python3 -B backproject.py SRC221 LEG(0-based) T X Y Z PX PY [R] OUT.json [ROUTE_ROW_JSON]
"""
import json, math, sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import numpy as np
import kovik_segments as k

f32 = np.float32
WORLD = 32768.


def rot_y(a):
    c, s = math.cos(a), math.sin(a)
    return np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])


def rot_x(a):
    c, s = math.cos(a), math.sin(a)
    return np.array([[1, 0, 0], [0, c, -s], [0, s, c]])


def camera(yaw_deg, pitch_deg, aspect):
    eye = rot_y(math.radians(-yaw_deg)) @ rot_x(math.radians(-pitch_deg)) @ np.array([0, 0, 36.])
    f = 1. / math.tan(math.radians(43.) / 2.)
    proj = np.array([[f / aspect, 0, 0, 0], [0, f, 0, 0], [0, 0, 0, 0.55], [0, 0, -1, 0]])  # row-major
    fw = -eye / np.linalg.norm(eye)
    s = np.cross(fw, [0, 1., 0]); s /= np.linalg.norm(s)
    u = np.cross(s, fw)
    view = np.array([[s[0], s[1], s[2], -s @ eye], [u[0], u[1], u[2], -u @ eye],
                     [-fw[0], -fw[1], -fw[2], fw @ eye], [0, 0, 0, 1.]])
    vp = (proj @ view).astype(np.float32).astype(np.float64)
    return eye.astype(np.float32).astype(np.float64), vp


def col_major(vp):
    return [float(vp[r, c]) for c in range(4) for r in range(4)]


def v1_planes(vpc, origin):
    def plane(vp, axis, sign):
        n = [0.] * 3
        c = vp[15] + sign * vp[12 + axis]
        mag = abs(vp[15]) + abs(vp[12 + axis])
        for j in range(3):
            a, b = vp[4 * j + 3], vp[4 * j + axis]
            n[j] = a + sign * b
            c -= n[j] * origin[j]
            mag += (abs(a) + abs(b)) * (WORLD + abs(origin[j]))
        c += 1. + 32. * float(np.finfo(np.float32).eps) * mag
        return n, c
    sides = [plane(vpc, a, s) for a, s in ((0, 1.), (0, -1.), (1, 1.), (1, -1.))]
    near = plane([-x for x in vpc], 2, -1.)
    return sides, near


def pmax(pl, b):
    n, c = pl
    return c + sum(n[j] * (b[j + 3] if n[j] >= 0 else b[j]) for j in range(3))


def outside(view, b):
    sides, near = view
    if pmax(near, b) >= 0:
        return 0
    for i, pl in enumerate(sides):
        if pmax(pl, b) < 0:
            return i + 1
    return 0


def main():
    a = sys.argv[1:]
    src, leg, t, X, Y, Z, px, py = a[0], int(a[1]), float(a[2]), *map(float, a[3:6]), *map(float, a[6:8])
    R = int(a[8]); out = a[9]; route = json.loads(a[10]) if len(a) > 10 else None
    k.load_grade(src)
    yaw = {6: -19.}.get(leg); pitch = {6: 15.}.get(leg)
    if yaw is None:
        raise SystemExit("only leg 6 (shot 07) is transcribed from route.rs")
    aspect = 1536. / 1081.
    eye, vp = camera(yaw, pitch, aspect)
    origin = [X, Y, Z]
    absolute = np.array(origin) + eye
    vpc = col_major(vp)
    view = v1_planes(vpc, origin)
    # scene.rs planes(vp): rows w +- x, w +- y, normalised by xyz length.
    rows = [vp[3] + vp[0], vp[3] - vp[0], vp[3] + vp[1], vp[3] - vp[1]]
    sp = [r / max(np.linalg.norm(r[:3]), 1e-5) for r in rows]
    REACH = [math.inf, 2500., 5000., 10000.]
    pages_out, tris_all, trimmed_log = [], [], []
    ndc_px = 2 * (px + .5) / 2853. - 1, 1 - 2 * (py + .5) / 2007.
    margin = 2 * (R + 4) / 1081.

    def near_pixel(b):
        """Conservative: keep any run whose projected box can reach the pixel window."""
        xs, ys = [], []
        for cx in (b[0], b[3]):
            for cy in (b[1], b[4]):
                for cz in (b[2], b[5]):
                    q = vp @ [cx - origin[0], cy - origin[1], cz - origin[2], 1.]
                    if q[3] <= 1e-6:
                        return True
                    xs.append(q[0] / q[3]); ys.append(q[1] / q[3])
        return min(xs) - margin <= ndc_px[0] <= max(xs) + margin and min(ys) - margin <= ndc_px[1] <= max(ys) + margin
    tot = dict(batches=0, candidates=0, tris=0, candidate_tris=0, parents=0)
    gi = 0
    for d, n in k.LAYERS:
        faces, _ = k.faces_of(open(f"{src}/graphics/assets/{d}/{n}.z", "rb").read())
        for page in k.pages_of(faces):
            gi += 1
            nverts = sum(f[0] for f in page)
            bins = k.bins_of(page)
            parents = []
            at = 0
            for bk, bf in bins:
                pts = np.array([p for f in bf for p in f[3]], dtype=np.float32).astype(np.float64)
                lo, hi = pts.min(0), pts.max(0)
                center = (lo + hi) * .5
                radius = np.linalg.norm(hi - lo) * .5 + .05
                ntri = sum(k.tris(f) for f in bf)
                c = center - np.array(origin)
                vis = all(s[:3] @ c + s[3] >= -radius for s in sp)
                rng = np.sum((center - absolute) ** 2) <= (REACH[bk[0]] + radius) ** 2
                ex = k.exact_with_faces(bf)
                pcs = [p for s_, fl in ex for p in k.pieces(fl, s_, 96.)]
                runs = k.compact_cut(pcs, 192, 40., 2048, 96.)
                parents.append(dict(key=bk, sel=bool(vis and rng), start=at, tris=ntri, runs=runs, faces=bf))
                at += 3 * ntri
            short = nverts <= 65536
            unaligned = short and any(p["start"] % 2 for p in parents)
            # groups of consecutive selected parents
            i = 0
            while i < len(parents):
                if not parents[i]["sel"]:
                    i += 1; continue
                j = i
                while j < len(parents) and parents[j]["sel"]:
                    j += 1
                seq = []
                for pi in range(i, j):
                    p = parents[pi]
                    for r in p["runs"]:
                        b = r[2]
                        keep = r[3][0] or r[3][1]
                        side = 0 if (unaligned or keep) else outside(view, b)
                        seq.append(dict(parent=pi, run=r, side=side, tris=r[1] - r[0]))
                left = 0
                while left < len(seq) and seq[left]["side"]:
                    left += 1
                right = len(seq)
                while right > left and seq[right - 1]["side"]:
                    right -= 1
                total = sum(s["tris"] for s in seq)
                kept = sum(s["tris"] for s in seq[left:right])
                tot["batches"] += len(seq); tot["candidates"] += len(seq) - (right - left)
                tot["tris"] += total; tot["candidate_tris"] += total - kept
                tot["parents"] += j - i
                if left or right < len(seq):
                    for q, s0 in enumerate(seq):
                        if q < left or q >= right:
                            b = s0["run"][2]
                            xs, ys, ws = [], [], []
                            for cx in (b[0], b[3]):
                                for cy in (b[1], b[4]):
                                    for cz in (b[2], b[5]):
                                        h4 = vp @ [cx - origin[0], cy - origin[1], cz - origin[2], 1.]
                                        ws.append(h4[3]); xs.append(h4[0] / h4[3] if h4[3] > 1e-6 else float("nan")); ys.append(h4[1] / h4[3] if h4[3] > 1e-6 else float("nan"))
                            trimmed_log.append(dict(page=gi, group=[i, j], seq_index=q, plane=s0["side"], tris=s0["tris"],
                                                    material_class=list(s0["run"][3]),
                                                    ndc_x=[min(xs), max(xs)], ndc_y=[min(ys), max(ys)], w_min=min(ws)))
                for q, s in enumerate(seq):
                    s["state"] = "trim_prefix" if q < left else ("trim_suffix" if q >= right else
                                 ("first_kept" if q == left and left > 0 else ("last_kept" if q == right - 1 and right < len(seq) else "kept")))
                    s["group"] = (gi, i, j)
                    p = parents[s["parent"]]
                    if not near_pixel(s["run"][2]):
                        continue
                    import bisect
                    cum = p.setdefault("cum", np.cumsum([0] + [k.tris(f) for f in p["faces"]]).tolist())
                    a0 = bisect.bisect_right(cum, s["run"][0]) - 1
                    a1 = bisect.bisect_left(cum, s["run"][1])
                    for f in p["faces"][a0:a1]:
                        q3 = f[3]
                        for tri in ([(0, 1, 2)] + ([(0, 2, 3)] if f[0] == 4 else [])):
                            tris_all.append((q3[tri[0]], q3[tri[1]], q3[tri[2]], gi, s["parent"], s["state"], f[2], s["run"][0],
                                             dict(group_parents=[i, j], seq_index=q, seq_len=len(seq), trimmed_prefix_runs=left,
                                                  trimmed_suffix_runs=len(seq) - right,
                                                  a_draw=[3 * 0 + seq[0]["run"][0], seq[-1]["run"][1]],
                                                  v_draw=([seq[left]["run"][0], seq[right - 1]["run"][1]] if right > left else None),
                                                  parent_start_index=parents[seq[0]["parent"]]["start"])))
                i = j
            pages_out.append(dict(page=gi, district=n, parents=len(parents), selected=sum(p["sel"] for p in parents), unaligned=unaligned))
    res = dict(camera=dict(eye=eye.tolist(), origin=origin, vp_col_major=vpc), reproduced=tot, route=route,
               gate=(route is not None and all(tot[k_] == route[k_] for k_ in ("batches", "candidates", "tris", "candidate_tris"))))
    # ray cast
    V = np.array([[t_[0], t_[1], t_[2]] for t_ in tris_all], dtype=np.float32).astype(np.float64) - np.array(origin)
    inv = np.linalg.inv(vp)

    def ray(px_, py_):
        u = (px_ + .5) / 2853.; v = (py_ + .5) / 2007.
        x, y = 2 * u - 1, 1 - 2 * v
        p0 = inv @ [x, y, 1., 1.]; p1 = inv @ [x, y, .5, 1.]
        p0 = p0[:3] / p0[3]; p1 = p1[:3] / p1[3]
        dvec = p1 - p0
        return p0, dvec / np.linalg.norm(dvec)

    def cast(px_, py_):
        o, dv = ray(px_, py_)
        e1 = V[:, 1] - V[:, 0]; e2 = V[:, 2] - V[:, 0]
        h = np.cross(dv, e2); det = np.einsum('ij,ij->i', e1, h)
        ok = np.abs(det) > 1e-12
        inv_det = np.where(ok, 1. / np.where(ok, det, 1.), 0.)
        s = o - V[:, 0]
        uu = np.einsum('ij,ij->i', s, h) * inv_det
        q = np.cross(s, e1)
        vv = (q @ dv) * inv_det
        tt = np.einsum('ij,ij->i', e2, q) * inv_det
        hit = ok & (uu >= 0) & (vv >= 0) & (uu + vv <= 1) & (tt > 0)
        if not hit.any():
            return None
        idx = np.where(hit)[0]
        order = idx[np.argsort(tt[idx])]
        rows_ = []
        for m in order[:3]:
            tr = tris_all[m]
            rows_.append(dict(dist=float(tt[m]), page=tr[3], parent=tr[4], state=tr[5], material=tr[6], run_first_tri=tr[7], group=tr[8]))
        return rows_
    res["pixel"] = dict(x=px, y=py, hits=cast(px, py))
    win = {}
    for dy in range(-R, R + 1, max(1, R // 2) or 1):
        for dx in range(-R, R + 1, max(1, R // 2) or 1):
            h = cast(px + dx, py + dy)
            win[f"{int(px + dx)},{int(py + dy)}"] = h[0] if h else None
    res["window"] = win
    # Optional: every changed pixel of one image from edgeDiag1/coordinates.csv.
    import os, csv
    coords, image = os.environ.get("C04_COORDS"), os.environ.get("C04_IMAGE")
    if coords and image:
        rows_out = []
        for r in csv.DictReader(open(coords)):
            if r["image"] != image:
                continue
            h = cast(float(r["x"]), float(r["y"]))
            top = h[0] if h else None
            close = sum(1 for z in (h or [])[1:] if z["dist"] - top["dist"] < 0.1) if top else 0
            rows_out.append(dict(x=int(r["x"]), y=int(r["y"]), peak=int(r["peak"]), a=r["a"], v=r["v"],
                                 page=top and top["page"], parent=top and top["parent"], material=top and top["material"],
                                 state=top and top["state"], dist=top and round(top["dist"], 3), near_coplanar=close,
                                 trimmed_prefix=top and top["group"]["trimmed_prefix_runs"],
                                 trimmed_suffix=top and top["group"]["trimmed_suffix_runs"],
                                 group=top and "%d:%d-%d" % (top["page"], *top["group"]["group_parents"])))
        res["changed_pixels"] = rows_out
        with open(out.replace(".json", f"-px{image}.csv"), "x", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=list(rows_out[0].keys()))
            w.writeheader(); w.writerows(rows_out)
    res["pages"] = pages_out
    res["trimmed"] = trimmed_log
    json.dump(res, open(out, "x"), indent=1)
    print(json.dumps({k_: res[k_] for k_ in ("reproduced", "route", "gate", "pixel")}, indent=1))


if __name__ == "__main__":
    main()
