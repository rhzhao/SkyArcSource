"""C04 Beacon221 · constant-velocity fit of the Roof red peaks (alternative to
the static triangulation). Unknowns p0 (at frame 537) and v (m/s); each frame
contributes the perpendicular distance to its pixel ray. Reports v, residuals
and the implied object speed, so 'static roof lamp' can be tested against
'moving object'. Usage: python3 -B movefit.py RUN_DATA_DIR TRACKS_CSV OUT.json"""
import csv, json, sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import numpy as np
import triangulate as tg


def fit(rays, times):
    A, b = [], []
    for (o, d), t in zip(rays, times):
        P = np.eye(3) - np.outer(d, d)
        A.append(np.hstack([P, P * t])); b.append(P @ o)
    A = np.vstack(A); b = np.concatenate(b)
    x, *_ = np.linalg.lstsq(A, b, rcond=None)
    p0, v = x[:3], x[3:]
    res = [float(np.linalg.norm((np.eye(3) - np.outer(d, d)) @ (p0 + v * t - o))) for (o, d), t in zip(rays, times)]
    return p0, v, res


def main():
    run, tracks, out = sys.argv[1:4]
    cams = tg.setup(run)
    obs = [r for r in csv.reader(open(tracks)) if r and r[0] == "Roof"]
    rep = {}
    for tod in ("Day", "Dusk"):
        rows = [r for r in obs if r[1] == tod]
        times = [(int(r[2]) - 537) / 30. for r in rows]
        for lab, cx, cy in (("lower", 3, 4), ("upper", 8, 9)):
            rays = [tg.ray(cams[int(r[2])], int(r[cx]), int(r[cy])) for r in rows]
            p0, v, res = fit(rays, times)
            _, sres = tg.solve(rays)
            rep[f"{tod}/{lab}"] = dict(p0=p0.round(3).tolist(), v_mps=v.round(3).tolist(), speed=round(float(np.linalg.norm(v)), 3),
                                       moving_residual_m=[round(x, 3) for x in res], static_residual_m=[round(x, 3) for x in sres])
    json.dump(rep, open(out, "x"), indent=1)
    for k_, v in rep.items():
        print(k_, v["p0"], v["v_mps"], v["speed"], max(v["moving_residual_m"]), max(v["static_residual_m"]))


if __name__ == "__main__":
    main()
