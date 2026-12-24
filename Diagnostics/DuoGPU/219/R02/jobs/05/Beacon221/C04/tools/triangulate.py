"""C04 Beacon221 · triangulate the Roof red peaks from the validated nora camera.

Each observed peak (Q3 tracks.csv, frames 537-544) defines a world ray through
the pixel centre. If a peak is a static world point, its 8 rays meet; the
least-squares point and its residual are reported per peak, time of day.
Then: vertical/horizontal offset upper - lower, predicted pixel separation
of a pure +1.07 m vertical offset at the triangulated lower point (the
obstruction_vs model), compared with the observed separations.
Negative control: the same solve on rays of a point shifted 1 px per frame
must give a larger residual; and a synthetic static point must be recovered.
Usage: python3 -B triangulate.py RUN_DATA_DIR TRACKS_CSV OUT.json
"""
import csv, json, sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import numpy as np
import beacon as bc


def setup(run):
    nora = {int(r["serial"]): r for r in csv.DictReader(open(f"{run}/nora.csv"))}
    flight = {i: r for i, r in enumerate(csv.DictReader(open(f"{run}/flight.csv")), start=1)}
    cams = {}
    for f in range(537, 545):
        sr = bc.serial(f)
        t = float(nora[sr]["t"]); _, yaw, pitch = bc.at(t)
        fr = flight[sr]; origin = np.array([float(fr["x"]), float(fr["y"]), float(fr["z"])])
        eye, vp = bc.camera(yaw, pitch)
        cams[f] = (origin, eye, vp)
    return cams


def ray(cam, px, py):
    origin, eye, vp = cam
    inv = np.linalg.inv(vp)
    x = 2 * (px + .5) / bc.OUT_W - 1; y = 1 - 2 * (py + .5) / bc.OUT_H
    p0 = inv @ [x, y, 1., 1.]; p1 = inv @ [x, y, .5, 1.]
    p0 = p0[:3] / p0[3] + origin; p1 = p1[:3] / p1[3] + origin
    d = (p1 - p0) / np.linalg.norm(p1 - p0)
    return origin + eye, d


def solve(rays):
    A = np.zeros((3, 3)); b = np.zeros(3)
    for o, d in rays:
        P = np.eye(3) - np.outer(d, d); A += P; b += P @ o
    x = np.linalg.solve(A, b)
    res = [float(np.linalg.norm((np.eye(3) - np.outer(d, d)) @ (x - o))) for o, d in rays]
    return x, res


def main():
    run, tracks, out = sys.argv[1:4]
    cams = setup(run)
    obs = [r for r in csv.reader(open(tracks)) if r and r[0] == "Roof"]
    report = {}
    for tod in ("Day", "Dusk"):
        rows = [r for r in obs if r[1] == tod]
        lower = [ray(cams[int(r[2])], int(r[3]), int(r[4])) for r in rows]
        upper = [ray(cams[int(r[2])], int(r[8]), int(r[9])) for r in rows]
        xl, rl = solve(lower); xu, ru = solve(upper)
        per = []
        for r in rows:
            f = int(r[2]); origin, eye, vp = cams[f]
            bl = bc.project(vp, origin, xl); bu = bc.project(vp, origin, xu)
            b107 = bc.project(vp, origin, xl + [0, 1.07, 0])
            per.append(dict(frame=f, observed_dy=int(r[11]), lower_obs=[int(r[3]), int(r[4])], upper_obs=[int(r[8]), int(r[9])],
                            lower_reproj=[round(bl[0], 1), round(bl[1], 1)], upper_reproj=[round(bu[0], 1), round(bu[1], 1)],
                            dist_lower_m=round(float(np.linalg.norm(xl - (origin + eye))), 2),
                            dy_pred_1p07m=round(bl[1] - b107[1], 2), dy_triangulated=round(bl[1] - bu[1], 2)))
        report[tod] = dict(lower_point=xl.round(3).tolist(), lower_residual_m=[round(x, 3) for x in rl],
                           upper_point=xu.round(3).tolist(), upper_residual_m=[round(x, 3) for x in ru],
                           upper_minus_lower=(xu - xl).round(3).tolist(), frames=per)
    # Negative controls.
    f0 = list(cams)[0]
    truth = report["Day"]["lower_point"]
    syn = []
    for f, cam in cams.items():
        p = bc.project(cam[2], cam[0], np.array(truth))
        syn.append(ray(cam, p[0] - .5 + .5, p[1] - .5 + .5))
    xs, rs = solve(syn)
    drift = []
    for i, (f, cam) in enumerate(cams.items()):
        p = bc.project(cam[2], cam[0], np.array(truth))
        drift.append(ray(cam, p[0] + 3 * i, p[1]))
    xd, rd = solve(drift)
    report["negative_control"] = dict(synthetic_recovered_err_m=round(float(np.linalg.norm(xs - truth)), 4),
                                      synthetic_max_residual_m=round(max(rs), 4),
                                      drifting_point_max_residual_m=round(max(rd), 3))
    json.dump(report, open(out, "x"), indent=1)
    print(json.dumps(report, indent=1))


if __name__ == "__main__":
    main()
