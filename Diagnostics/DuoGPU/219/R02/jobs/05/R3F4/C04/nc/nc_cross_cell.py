"""NC2 · cross-cell negative control for terrain-lattice reuse at C04/F4 seams.

(a) C04 shore() / sky_world stage(): the 16 m lattice index is computed in
    f64 from f32 inputs, so (x - X) / 16 is exact and any reassociation
    (x / 16 - X / 16) gives the same cell. Checked at +-4 ULP around every
    lattice line crossing the city zone, and Python port == Rust (frozen
    asset shim) bit for bit.
(b) Sensitivity: the same harness, applied to the F4 f32 bed-UV form
    ((xz - 16) * 0.0625 + 1536) vs its fused reassociation
    fma(xz, 0.0625, 1535), must find a cell flip (NF4-R2-01 point
    xz = -16368.0009765625). If it finds none, the control itself is broken.
Usage: python3 -B nc_cross_cell.py SRC218 RUST_BIN
"""
import math, struct, subprocess, sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import numpy as np
import kovik_segments as k

f32 = np.float32


def bits(x):
    return struct.unpack("<I", struct.pack("<f", float(x)))[0]


def frombits(b):
    return struct.unpack("<f", struct.pack("<I", b))[0]


def around(v, n=4):
    b = bits(v)
    out = []
    for d in range(-n, n + 1):
        bb = b + d if v >= 0 else b - d
        out.append(frombits(bb))
    return out


def main():
    src, rust = sys.argv[1], sys.argv[2]
    k.load_grade(src)
    W, H, X, Z = 292, 322, 64, -5536
    xs = [v for i in range(0, W - 1, 3) for v in around(X + 16 * i)]
    zs = [v for j in range(0, H - 1, 3) for v in around(Z + 16 * j)]
    pts = [(x, z) for x in xs[::5] for z in zs[::7]]
    # (a1) exact vs reassociated lattice index, f64 over f32 inputs.
    flips = 0
    for x, z in pts:
        s1, s2 = (x - X) / 16., x / 16. - X / 16.
        t1, t2 = (z - Z) / 16., z / 16. - Z / 16.
        flips += (math.floor(s1) != math.floor(s2)) + (math.floor(t1) != math.floor(t2))
    print(f"(a1) shore lattice: {len(pts)} seam points, reassociation cell flips = {flips}")
    # (a2) Python port == Rust shim, bit for bit.
    inp = "".join(f"{bits(x):08x} {bits(z):08x}\n" for x, z in pts)
    out = subprocess.run([rust], input=inp, capture_output=True, text=True, check=True).stdout.split("\n")
    mism = 0
    for (x, z), line in zip(pts, out):
        rb = int(line.split()[2], 16)
        if rb != bits(k.shore(x, z)):
            mism += 1
    wet = sum(1 for x, z in pts if k.shore(x, z) > 1.0)
    print(f"(a2) Python vs Rust shore(): {len(pts)} points, {wet} inside a lake/river stage, mismatches = {mism}")
    # (b) sensitivity on the F4 f32 form.
    scale, half = f32(0.0625), f32(1536.0)
    cand = around(-16368.0009765625, 64) + [frombits(b) for b in range(bits(-16368.0) - 64, bits(-16368.0) + 64)]
    hit = []
    for xz in cand:
        xz = f32(xz)
        a = f32(f32(f32(xz - f32(16.0)) * scale) + half)
        fused = f32(float(xz) * 0.0625 + 1535.0)  # one rounding, as fma
        if math.floor(a) != math.floor(fused):
            hit.append((float(xz), float(a), float(fused)))
    print(f"(b) F4 bed-UV form: {len(cand)} points, fused-reassociation cell flips = {len(hit)}"
          + (f", e.g. xz={hit[0][0]!r} exact={hit[0][1]!r} fused={hit[0][2]!r}" if hit else ""))
    ok = flips == 0 and mism == 0 and len(hit) > 0
    print("PASS" if ok else "FAIL")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
