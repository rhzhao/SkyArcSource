"""Can the real 31 faces act as a positive control on Nora? For every projected
31 pixel centre, trace the 22 submitted facade pages of that frame. A nearer
facade disproves the sample. Terrain, base town, trees and aircraft are absent,
so survivors stay 'not proven', never 'visible'."""
import csv, json, math
import multiprocessing as mp
import numpy as np
import replay as R


def project(v, cam):
    eye, s, u, f, _ = cam
    d = v.astype(np.float64) - eye; z = d @ f; q = 1 / math.tan(math.radians(39) / 2)
    with np.errstate(divide="ignore", invalid="ignore"):
        x = (d @ s * q / (2853 / 2007) / z * .5 + .5) * R.W; y = (.5 - d @ u * q / z * .5) * R.H
    return x.astype(np.float32), y.astype(np.float32), z.astype(np.float32), d


def rays(d, tri):                      # Moller-Trumbore, distance along unit view z
    a, e1, e2 = tri[:, 0], tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]
    h = np.cross(d, e2); k = (e1 * h).sum(1)
    with np.errstate(divide="ignore", invalid="ignore"):
        s = -a; b = (s * h).sum(1) / k; q = np.cross(s, e1); c = (q @ d) / k; t = (e2 * q).sum(1) / k
    return np.where((b >= 0) & (c >= 0) & (b + c <= 1) & (t > 0), t, np.inf)


def frame(job):
    serial, ps, shot = job; out = []
    cam = R.camera(serial); q = 1 / math.tan(math.radians(39) / 2); _, s, u, f, _ = cam
    x, y, z, d31 = project(TRI31, cam); pix = []
    for i in range(len(x)):
        if (z[i] <= .55).any(): continue
        for py in range(max(0, math.ceil(y[i].min() - .5)), min(R.H - 1, math.floor(y[i].max() - .5)) + 1):
            for px in range(max(0, math.ceil(x[i].min() - .5)), min(R.W - 1, math.floor(x[i].max() - .5)) + 1):
                ray = f + s * ((px + .5) / R.W * 2 - 1) * (2853 / 2007) / q + u * (1 - (py + .5) / R.H * 2) / q
                t = rays(ray, d31[i:i + 1])[0]
                if np.isfinite(t): pix.append((i, px, py, ray, t))
    if not pix: return out
    best = [(np.inf, 0, 0)] * len(pix)
    for g, a, b in ps:
        X, Y, Z, D = project(V[g - 1][a:b], cam); front = (Z > .55).all(1); cross = ~front & (Z > .55).any(1)
        x0, x1, y0, y1 = X.min(1), X.max(1), Y.min(1), Y.max(1)
        for j, (i, px, py, ray, t) in enumerate(pix):
            k = np.flatnonzero(cross | (front & (x0 <= px + .55) & (x1 >= px + .45) & (y0 <= py + .55) & (y1 >= py + .45)))
            if not len(k): continue
            T = rays(ray, D[k]); m = MAT[g - 1][a:b][k]; T[m == 31] = np.inf; n = int(T.argmin())
            if T[n] < best[j][0]: best[j] = (float(T[n]), g, int(m[n]))
    for (i, px, py, _, t), (T, g, m) in zip(pix, best):
        state = "facade_occluded" if T < t * (1 - 1e-6) else "depth_tie" if T <= t * (1 + 1e-6) else "unproven"
        out.append([serial, round((serial - 1) / 30 - 2, 5), shot, i, px, py, round(t, 4), "" if T == np.inf else round(T, 4), g or "", m if g else "", state])
    return out


def enclosure():
    """Leave each 31 face centre in 2,048 upper directions. Any facade hit within
    60 m closes that direction. An open one would make 31 visible from somewhere."""
    near = V[18][(np.abs(V[18].mean(1) - TRI31.reshape(-1, 3).mean(0)) < [60, 60, 60]).all(1) & (MAT[18] != 31)].astype(np.float64)
    i = np.arange(2048) + .5; h = i / 2048; a = i * math.pi * (3 - 5 ** .5); r = np.sqrt(1 - h * h)
    dirs = np.column_stack((r * np.cos(a), h, r * np.sin(a))); free = []; gap = []
    for c in TRI31.astype(np.float64).mean(1):
        rel = near - c; ok = np.zeros(len(dirs), bool); lo, hi = rel.min(1), rel.max(1)
        cap = rel[(lo[:, 0] < 22) & (hi[:, 0] > -22) & (lo[:, 2] < 22) & (hi[:, 2] > -22)]
        for j, d in enumerate(dirs):
            t = rays(d, cap).min(); ok[j] = t < np.inf
            if ok[j]: gap.append(t * d[1])
        free += [[round(float(z), 4) for z in (*c, *dirs[j])] for j in np.flatnonzero(~ok)]
    return dict(directions=len(dirs) * len(TRI31), open=len(free), open_rays=free[:8], hit_height_above_centre=[round(min(gap), 4), round(max(gap), 4)])


def main():
    global V, MAT, TRI31
    pages = R.load(); parents = {}
    for r in csv.DictReader(open(R.D1 / "parent.csv")):
        parents.setdefault(int(r["serial"]), []).append((int(r["page"]), int(r["first_index"]) // 3, int(r["end_index"]) // 3))
    shot = {int(l[0]): int(float(l[2])) for l in csv.reader(open(R.D1 / "poses.csv"))}
    V = [p["corners"][0][p["corners"][1][:, None], p["corners"][2]] for p in pages]; MAT = [p["mat"] for p in pages]; TRI31 = pages[18]["tri31"]
    at = pages[18]["at31"][0]
    jobs = [(s, ps, shot[s]) for s, ps in sorted(parents.items()) if s and any(q == 19 and a <= at < b for q, a, b in ps)]
    with mp.get_context("fork").Pool(4) as pool:
        shell = pool.apply_async(enclosure); out = [r for rs in pool.map(frame, jobs, 4) for r in rs]; shell = shell.get()
    R.table("visible31.csv", "serial t shot face31 x y depth31 nearest_facade page material state".split(), out)
    c = {}
    for r in out: k = ("lead" if r[1] < 0 else "shot" if r[2] else "route"); c.setdefault(k, {}).setdefault(r[-1], 0); c[k][r[-1]] += 1
    n = dict(enclosure=shell, min_occlusion_gap_m=round(min(r[6] - r[7] for r in out if r[-1] == 'facade_occluded'), 4), centres=len(out), frames=len({r[0] for r in out}), by_phase=c, survivors=[r for r in out if r[-1] != "facade_occluded"][:12],
             occluders=sorted({(r[8], r[9]) for r in out if r[-1] == "facade_occluded"}))
    (R.HERE / "visible31.json").write_text(json.dumps(n, indent=1, default=int) + "\n"); print(json.dumps(n, default=int))


main()
