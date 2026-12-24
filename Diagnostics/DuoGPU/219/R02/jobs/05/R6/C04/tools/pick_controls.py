"""C04 R5 · positive-control picker from the real camera (N05-R4-05).

For one nora frame (motion index k, serial k+61, validated eye gate) this
replays scene.rs parent selection (visible sphere test, range LOD detail 1,
clear-sky cutoff = +inf as V1/V3 use) on the 22 compact pages, cuts runs with
C04 R3 DEFAULT/shore, keeps runs whose box is strictly inside all four side
planes with a 2 % margin (plane 0 by V1's test), and then ray-casts the
projected box centre against ALL compact triangles: a run qualifies only if
the first hit is one of its own triangles (truly visible, not just in view).
Picks N qualified runs at a fixed stride over (page, parent, run) order, so
the controls spread across pages. Read only; nothing is rendered.
R6: FRAME is "m<motion index>" or "s<serial>" (serial = motion + 61, as in
nora.csv); a bare number is refused. Occlusion now tests every triangle of
every selected compact parent (R5 tested candidate runs only, J05-R5);
base page city[0], terrain, water and the aircraft are still NOT tested, so
a pick is "first hit among compact pages", not a full visibility proof.
Usage: python3 -B pick_controls.py SRC221 RUN_DATA_DIR m250|s311 W H N OUT.json"""
import json, math, sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import numpy as np
import probe_rays as pr
import kovik_segments as k
import beacon as bc


def main():
    src, run, ftxt, W, H, N, out = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4]), int(sys.argv[5]), int(sys.argv[6]), sys.argv[7]
    if ftxt[:1] == "m":
        frame = int(ftxt[1:])
    elif ftxt[:1] == "s":
        frame = int(ftxt[1:]) - 61
    else:
        raise SystemExit("frame must be m<motion> or s<serial>")
    k.load_grade(src)
    origin, eye, vp, err, t = pr.cam_for(run, frame, W, H)
    if err > 0.01:
        raise SystemExit(f"eye gate failed {err}")
    absolute = origin + eye
    rows = [vp[3] + vp[0], vp[3] - vp[0], vp[3] + vp[1], vp[3] - vp[1]]
    sp = [r / max(np.linalg.norm(r[:3]), 1e-5) for r in rows]
    REACH = [math.inf, 2500., 5000., 10000.]
    cands, tri, owner = [], [], []
    page_no = 0
    for d, n in k.LAYERS:
        faces, _ = k.faces_of(open(f"{src}/graphics/assets/{d}/{n}.z", "rb").read())
        for page in k.pages_of(faces):
            page_no += 1
            for pi, (bk, bf) in enumerate(k.bins_of(page)):
                pts = np.array([p for f in bf for p in f[3]], dtype=np.float32).astype(np.float64)
                lo, hi = pts.min(0), pts.max(0)
                center = (lo + hi) * .5; radius = np.linalg.norm(hi - lo) * .5 + .05
                c = center - origin
                if not all(s[:3] @ c + s[3] >= -radius for s in sp):
                    continue
                if np.sum((center - absolute) ** 2) > (REACH[bk[0]] + radius) ** 2:
                    continue
                cum_all = np.cumsum([0] + [k.tris(f) for f in bf])
                for f in bf:  # every triangle of the selected parent is an occluder
                    q = f[3]
                    for tt in ([(0, 1, 2)] + ([(0, 2, 3)] if f[0] == 4 else [])):
                        tri.append([q[tt[0]], q[tt[1]], q[tt[2]]])
                parent_base = len(tri) - int(cum_all[-1])
                ex = k.exact_with_faces(bf)
                pcs = [p for s_, fl in ex for p in k.pieces(fl, s_, 96.)]
                runs = k.compact_cut(pcs, 192, 40., 2048, 96.)
                cum = np.cumsum([0] + [k.tris(f) for f in bf])
                for ri, r in enumerate(runs):
                    b = r[2]
                    corners = [bc.project(vp, origin, (x, y, z)) for x in (b[0], b[3]) for y in (b[1], b[4]) for z in (b[2], b[5])]
                    if any(q is None for q in corners):
                        continue
                    xs = [q[0] for q in corners]; ys = [q[1] for q in corners]
                    mx, my = .02 * bc.OUT_W, .02 * bc.OUT_H
                    if min(xs) < mx or max(xs) > bc.OUT_W - mx or min(ys) < my or max(ys) > bc.OUT_H - my:
                        continue
                    owner.append((parent_base + int(r[0]), parent_base + int(r[1])))
                    cands.append(dict(page=page_no, district=n, parent=pi, run=ri, first_tri_in_parent=int(r[0]), tris=int(r[1] - r[0]),
                                      px=[round(float(np.mean(xs)), 1), round(float(np.mean(ys)), 1)], wet=bool(r[3][0]), water=bool(r[3][1])))
    # Visibility by ray against all candidate-run triangles (a conservative
    # stand-in for "all compact geometry in view": every in-view occluder of a
    # fully-inside run is itself in a selected parent; runs partly outside the
    # 2 % margin are not candidates but can still occlude -> marked unverified).
    V = np.array(tri, dtype=np.float32).astype(np.float64)
    lookup = np.full(len(tri), -1, dtype=np.int64)
    for ci, (a, b) in enumerate(owner):
        lookup[a:b] = ci
    # Visit candidates at a fixed stride (spread over pages), verify each by
    # ray, stop at N qualified. Deterministic order: (page, parent, run).
    ok, tried = [], 0
    stride = max(1, len(cands) // max(4 * N, 1))
    order = list(range(0, len(cands), stride)) + [i for i in range(len(cands)) if i % stride]
    for ci in order:
        if len(ok) >= N:
            break
        cnd = cands[ci]
        if cnd["wet"] or cnd["water"]:
            continue
        tried += 1
        ndc = (2 * (cnd["px"][0] + .5) / bc.OUT_W - 1, 1 - 2 * (cnd["px"][1] + .5) / bc.OUT_H)
        hits = pr.cast(V, origin, eye, vp, ndc)
        if hits and lookup[hits[0][1]] == ci:
            cnd["hit_dist"] = round(hits[0][0], 2)
            ok.append(cnd)
    picked = sorted(ok, key=lambda c: (c["page"], c["parent"], c["run"]))
    res = dict(frame=frame, serial=bc.serial(frame), t=t, eye_err_m=err, grid=[W, H], candidates=len(cands),
               tried=tried, qualified=len(ok), stride=stride, picked=picked,
               frame_arg=ftxt, occluders="all triangles of selected compact parents",
               note="base page city[0], terrain, water and aircraft not tested; not a substitute for V3's port positive controls 247-276")
    json.dump(res, open(out, "x"), indent=1)
    print(json.dumps({k_: res[k_] for k_ in ("frame", "serial", "t", "candidates", "tried", "qualified", "stride")}))
    for p in picked:
        print(p)


if __name__ == "__main__":
    main()
