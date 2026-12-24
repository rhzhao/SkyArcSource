#!/usr/bin/env python3
"""MB CPU-only self test (no Metal compile, no GPU).

python3 -B selftest.py BASELINE_DIR OUT_DIR
 1. applies patch.apply to every A1 MSL in BASELINE_DIR that defines swell(),
    writes OUT_DIR/<name>.metal + sha256, checks untouched prefix/suffix,
    duplicate-injection refusal and diff scope;
 2. FP32 numpy emulation of original vs candidate swell() over a grid of
    positions / times, both against an FP64 reference.
"""
import difflib
import hashlib
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import patch  # noqa: E402

F = np.float32


def dot(a, b):
    return ((a[0] * b[0] + a[1] * b[1]) + a[2] * b[2]) + a[3] * b[3]


def packet_orig(px, pz, t, P, dt):
    a, kx, kz, ph = (np.array(P[k], dtype=dt)[:, None] for k in ("a", "kx", "kz", "ph"))
    th = ((kx * px + kz * pz) - np.sqrt(dt(9.81) * np.sqrt(kx * kx + kz * kz)) * t) + ph
    s, c = np.sin(th), np.cos(th)
    d = (a * c) * (dt(1) + dt(0.44) * s)
    return dot(a, s + dt(0.22) * (s * s - dt(0.5))), dot(d, kx), dot(d, kz)


def waves_new(px, pz, t, K):
    a, kx, kz, ph, om, akx, akz = (np.array(K[k], dtype=F)[:, None] for k in ("a", "kx", "kz", "ph", "om", "akx", "akz"))
    th = ((kx * px + kz * pz) - om * t) + ph
    s, c = np.sin(th), np.cos(th)
    g = c * (F(1) + F(0.44) * s)
    return dot(a, s + F(0.22) * (s * s - F(0.5))), dot(g, akx), dot(g, akz)


def swell(x, z, t, dt, new):
    u = (x * dt(0.009) + z * dt(-0.018)) + dt(0.114) * t
    v = (x * dt(0.029) + z * dt(0.013)) - dt(0.193) * t
    su, cu, sv, cv = np.sin(u), np.cos(u), np.sin(v), np.cos(v)
    px = x + (dt(7.2) * su + dt(2.3) * cv)
    pz = z + (dt(4.8) * sv - dt(5.3) * cu)
    if new:
        A = waves_new(px, pz, t, patch.folded(patch.PKT_A))
        B = waves_new(px, pz, t, patch.folded(patch.PKT_B))
    else:
        A = packet_orig(px, pz, t, patch.PKT_A, dt)
        B = packet_orig(px, pz, t, patch.PKT_B, dt)
    hx, hy, hz = (A[i] + B[i] for i in range(3))
    a = (dt(7.2) * hy) * cu + (dt(5.3) * hz) * su
    b = (dt(4.8) * hz) * cv - (dt(2.3) * hy) * sv
    k = dt(2.2432432)
    return np.stack([hx * k, ((hy + dt(0.009) * a) + dt(0.029) * b) * k, ((hz - dt(0.018) * a) + dt(0.013) * b) * k])


def numeric():
    rng = np.random.default_rng(211)
    rows = []
    for span, tmax in ((2e3, 600.0), (2e4, 3600.0), (6e4, 86400.0)):
        n = 200000
        x = rng.uniform(-span, span, n)
        z = rng.uniform(-span, span, n)
        t = rng.uniform(0, tmax, n)
        ref = swell(x, z, t, np.float64, False)
        o = swell(x.astype(F), z.astype(F), t.astype(F), F, False).astype(np.float64)
        c = swell(x.astype(F), z.astype(F), t.astype(F), F, True).astype(np.float64)
        rows.append((span, tmax, np.abs(c - o).max(axis=1), np.abs(o - ref).max(axis=1), np.abs(c - ref).max(axis=1),
                     np.abs(ref).max(axis=1)))
    return rows


def main(base, outdir):
    base, outdir = Path(base), Path(outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    report = []
    n = 0
    for f in sorted(base.glob("*.metal")):
        src = f.read_text()
        if "metal::float3 swell(\n" not in src:
            report.append(f"skip {f.name}: no swell()")
            continue
        out = patch.apply(src)
        try:
            patch.apply(out)
            raise SystemExit(f"FAIL {f.name}: duplicate injection not refused")
        except ValueError:
            pass
        ps = src.index("metal::float3 packet(\n")
        se = src.index("\n}\n", src.index("metal::float3 swell(\n")) + 2
        assert out[:ps] == src[:ps] and out.endswith(src[se:])
        diff = [l for l in difflib.unified_diff(src.splitlines(), out.splitlines(), lineterm="", n=0)
                if l.startswith(("+", "-")) and not l.startswith(("+++", "---"))]
        (outdir / f.name).write_text(out)
        report.append(f"{f.name}: in {hashlib.sha256(src.encode()).hexdigest()} out "
                      f"{hashlib.sha256(out.encode()).hexdigest()} diff_lines {len(diff)} "
                      f"packet_calls {out.count('packet(') - 1} helper_calls {out.count('mb_swell_waves(') - 1}")
        n += 1
    report.append(f"patched {n} files; duplicate refusal OK; prefix/suffix untouched")
    report.append("numeric FP32 emulation (component max |err| over 200k samples, components x/dhdx/dhdz):")
    for span, tmax, co, oref, cref, mag in numeric():
        report.append(f" span ±{span:g} m t≤{tmax:g}s |cand-orig| {np.array2string(co, precision=3)} "
                      f"|orig-f64| {np.array2string(oref, precision=3)} |cand-f64| {np.array2string(cref, precision=3)} "
                      f"max|h| {np.array2string(mag, precision=3)}")
    text = "\n".join(report)
    (outdir / "selftest.txt").write_text(text + "\n")
    print(text)


if __name__ == "__main__":
    main(*sys.argv[1:3])
