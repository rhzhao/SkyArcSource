"""C04 Beacon221 · offline geometric check of the Roof 0537-0544 red halo vs
lamp body separation (read only: dev221c source, its assets and the device
run's own nora.csv / flight.csv; no image is generated or modified).

Model, all transcribed from dev221c:
 - route/nora.rs at(t) (quintic knots, pan offsets) and camera(): eye =
   Ry(-yaw) Rx(-pitch) (0,0,30.5), fov 39 deg, aspect 1536/1081, near 0.55,
   infinite reverse Z, look_at(eye, 0, Y); origin = aircraft position.
 - shaders/spray.wgsl obstruction_vs: halo centre = lamp.xyz + (0,1.07,0);
   billboard radius max(0.54 m, clip.w*k/(f*size.y)), k = mix(15,10,sun.w)
   by day, 8 at night.
 - lamp table = the eight district .lights files in kovik::districts order.
Gate: reconstructed absolute eye must equal nora.csv cx,cy,cz of the same
serial (else no pixel claim).
Usage: python3 -B beacon.py SRC221 RUN_DATA_DIR TRACKS_CSV OUT.json
"""
import csv, json, math, struct, sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import numpy as np
import kovik_segments as k

LEAD, DURATION = 2., 21.
PATH = [
    (-2., [-825., 534., -2490.], [149., -18., -23.], [3., -1., 0.], 0., 14.),
    (5., [304., 371., -2703.], [175., -27., -38.], [6., -2., -4.3], -24., 15.8),
    (8.8, [1015., 263., -2867.], [199., -29., -45.], [6., 3., 4.5], 31., 13.6),
    (11.1, [1484., 209., -2975.], [210., -17., -48.], [5., 2., 0.], 10., 12.),
    (14.3, [2187., 167.6, -3122.], [227., -10., -47.], [5., 1., 0.], 1., 10.65),
    (16.8, [2769., 152.6, -3238.], [241., 15., -44.], [2., 33., 1.], 0., 7.8),
    (18.3, [3123., 207., -3300.], [231., 48., -40.], [-3., 0., 2.], 0., -1.),
    (21., [3739., 321., -3398.], [226., 34., -33.], [-1., -4., 2.], 6., -1.),
]
PAN = [0., -3.2, 2.15, 1., 1.5, 2.25, 0., 0.]
OUT_W, OUT_H = 2853, 2007


def at(t):
    t = min(max(t, PATH[0][0]), DURATION)
    i = next(j for j in range(len(PATH) - 1) if PATH[j + 1][0] >= t) if t > PATH[0][0] else 0
    a, b = PATH[i], PATH[i + 1]
    h = b[0] - a[0]; u = (t - a[0]) / h
    p, v = [0.] * 3, [0.] * 3
    for j in range(3):
        c0, c1, c2 = a[1][j], h * a[2][j], .5 * h * h * a[3][j]
        d, e, f = b[1][j] - c0 - c1 - c2, h * b[2][j] - c1 - 2 * c2, h * h * b[3][j] - 2 * c2
        c3, c4, c5 = 10 * d - 4 * e + .5 * f, -15 * d + 7 * e - f, 6 * d - 3 * e + .5 * f
        p[j] = c0 + u * (c1 + u * (c2 + u * (c3 + u * (c4 + u * c5))))
        v[j] = (c1 + u * (2 * c2 + u * (3 * c3 + u * (4 * c4 + u * 5 * c5)))) / h
    ease = u ** 3 * (10 + u * (-15 + 6 * u))
    pitch = a[5] + ease * (b[5] - a[5])
    offset = PAN[i] + ease * (PAN[i + 1] - PAN[i])
    heading = math.degrees(math.atan2(v[0], -v[2]))
    return np.array(p), heading + offset, pitch


def camera(yaw, pitch):
    def ry(x):
        c, s = math.cos(x), math.sin(x); return np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])
    def rx(x):
        c, s = math.cos(x), math.sin(x); return np.array([[1, 0, 0], [0, c, -s], [0, s, c]])
    eye = ry(math.radians(-yaw)) @ rx(math.radians(-pitch)) @ np.array([0, 0, 30.5])
    f = 1 / math.tan(math.radians(39.) / 2); asp = 1536. / 1081.
    proj = np.array([[f / asp, 0, 0, 0], [0, f, 0, 0], [0, 0, 0, .55], [0, 0, -1, 0]])
    fw = -eye / np.linalg.norm(eye); s = np.cross(fw, [0, 1., 0]); s /= np.linalg.norm(s); up = np.cross(s, fw)
    view = np.array([[*s, -s @ eye], [*up, -up @ eye], [*(-fw), fw @ eye], [0, 0, 0, 1.]])
    return eye, proj @ view


def serial(motion_frame):
    """trial.rs motion_index219: motion index = frames.len() - 60 (zero-based,
    lead excluded); nora.csv/flight.csv serial = frames.len() + 1."""
    return motion_frame + int(LEAD * 30) + 1


def project(vp, origin, p):
    q = vp @ np.array([*(np.asarray(p) - origin), 1.])
    if q[3] <= 1e-6:
        return None
    return ((q[0] / q[3] + 1) / 2 * OUT_W - .5, (1 - q[1] / q[3]) / 2 * OUT_H - .5, q[3])


def fused_lights(src):
    """Trailing `pack.append(&mut m.lights)` block of atlas152/fused.z: u32 n, n * [f32; 4] at EOF.
    The unique n with that layout is taken; anything else refuses."""
    import zlib
    b = zlib.decompress(open(f"{src}/graphics/assets/atlas152/fused.z", "rb").read())
    ns = [n for n in range(1, 20000) if len(b) - 16 * n - 4 >= 0 and struct.unpack_from("<I", b, len(b) - 16 * n - 4)[0] == n]
    if len(ns) != 1:
        raise SystemExit(f"fused light block ambiguous: {ns[:5]}")
    n = ns[0]
    return [struct.unpack_from("<4f", b, len(b) - 16 * n + 16 * i) for i in range(n)]


def main():
    src, run, tracks, out = sys.argv[1:5]
    flight = {int(i) + 0: r for i, r in enumerate(csv.DictReader(open(f"{run}/flight.csv")), start=1)}
    nora = {int(r["serial"]): r for r in csv.DictReader(open(f"{run}/nora.csv"))}
    obs = [r for r in csv.reader(open(tracks)) if r and r[0] == "Roof"]
    lights = fused_lights(src)  # kovik::components appends fused.z lights first
    n_fused = len(lights)
    for d, n in k.LAYERS:
        b = open(f"{src}/graphics/assets/{d}/{n}.lights", "rb").read()
        lights += [struct.unpack_from("<4f", b, o) for o in range(0, len(b), 16)]
    res = dict(lights=len(lights), fused_lights=n_fused, frames=[])
    gate = True
    for f in range(537, 545):
        sr = serial(f)
        t = float(nora[sr]["t"])
        p_at, yaw, pitch = at(t)
        fr = flight[sr]
        origin = np.array([float(fr["x"]), float(fr["y"]), float(fr["z"])])
        eye, vp = camera(yaw, pitch)
        cam = origin + eye
        meas = np.array([float(nora[sr][c]) for c in ("cx", "cy", "cz")])
        err = float(np.linalg.norm(cam - meas))
        gate &= err < 0.05
        rows = []
        for li, L in enumerate(lights):
            body = project(vp, origin, L[:3])
            halo = project(vp, origin, (L[0], L[1] + 1.07, L[2]))
            if body and halo and -200 < body[0] < OUT_W + 200 and -200 < body[1] < OUT_H + 200:
                rows.append(dict(light=li, xyz=[round(x, 3) for x in L[:3]], phase=round(L[3], 4),
                                 body_px=[round(body[0], 1), round(body[1], 1)], halo_px=[round(halo[0], 1), round(halo[1], 1)],
                                 dy_halo_body=round(body[1] - halo[1], 2), dist=round(float(np.linalg.norm(np.array(L[:3]) - cam)), 2)))
        o = {(r[1], int(r[2])): r for r in obs}
        res["frames"].append(dict(motion_frame=f, serial=sr, t=t, eye_err_m=round(err, 4), yaw=round(yaw, 4), pitch=round(pitch, 4),
                                  pos_at_minus_flight=[round(x, 3) for x in (p_at - origin)],
                                  observed={tt: dict(lower=[int(o[(tt, f)][3]), int(o[(tt, f)][4])],
                                                      upper=[int(o[(tt, f)][8]), int(o[(tt, f)][9])],
                                                      dy=int(o[(tt, f)][11])) for tt in ("Day", "Dusk") if (tt, f) in o},
                                  lights_in_view=rows))
    res["gate_eye"] = bool(gate)
    json.dump(res, open(out, "x"), indent=1)
    for fr in res["frames"]:
        obs_d = fr["observed"].get("Day")
        near = sorted(fr["lights_in_view"], key=lambda r: abs(r["body_px"][0] - obs_d["lower"][0]) + abs(r["body_px"][1] - obs_d["lower"][1]))[:2]
        print(fr["serial"], fr["eye_err_m"], obs_d, [(r["light"], r["xyz"], r["body_px"], r["halo_px"], r["dy_halo_body"], r["dist"]) for r in near])
    print("gate_eye", res["gate_eye"], "lights", res["lights"])


if __name__ == "__main__":
    main()
