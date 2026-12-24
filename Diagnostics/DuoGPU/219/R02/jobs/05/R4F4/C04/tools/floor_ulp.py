"""C04 R4F4 · big-coordinate negative control for the city_floor index
(A1 hardware.metal: grid = (p.xz + (2048, 7168)) / 64; cell = uint(grid);
sub = uint(fract(grid) * 6)). Compares the IEEE f32 evaluation in source
order with a fast-math style fused form fma(p, 1/64, (32, 112)) (single
rounding) at +-64 ULP around every cell and subcell boundary inside the
shader box. Any (cell, sub) disagreement is a pixel that may read another
bitmap bit under reassociation: pruning there is not provably equivalent.
Also checks the shader box edges (x 512 / 4550, z -5600 / -510, y 1.0).
Usage: python3 -B floor_ulp.py OUT.json"""
import json, math, struct, sys
import numpy as np

f32 = np.float32


def bits(x):
    return struct.unpack("<I", struct.pack("<f", float(x)))[0]


def frombits(b):
    return struct.unpack("<f", struct.pack("<I", b & 0xffffffff))[0]


def around(v, n):
    b = bits(v)
    return [frombits(b + d if v >= 0 else b - d) for d in range(-n, n + 1)]


def idx_exact(p, off):
    g = f32(f32(f32(p) + f32(off)) / f32(64.))
    return int(g), int(f32(f32(g - f32(math.floor(g))) * f32(6.)))


def idx_fused(p, off):
    g = f32(float(f32(p)) / 64. + off / 64.)          # one rounding
    return int(g), int(f32(f32(g - f32(math.floor(g))) * f32(6.)))


def scan(lo, hi, off, axis):
    flips, pts = 0, []
    k0 = math.ceil((lo + off) / 64.); k1 = math.floor((hi + off) / 64.)
    for k in range(k0, k1 + 1):
        for m in range(6):
            edge = 64. * k + 64. * m / 6. - off
            if not (lo <= edge <= hi):
                continue
            for p in around(edge, 64):
                if not (lo <= p <= hi):
                    continue
                a, b = idx_exact(p, off), idx_fused(p, off)
                if a != b:
                    flips += 1
                    if len(pts) < 12:
                        pts.append(dict(axis=axis, p=p, p_bits=hex(bits(p)), exact=a, fused=b))
    return flips, pts


def main():
    out = sys.argv[1]
    fx, px = scan(512., 4550., 2048., "x")
    fz, pz = scan(-5600., -510., 7168., "z")
    # Sensitivity control: the F4 bed-UV form ((xz - 16) * 0.0625 + 1536) vs
    # fma(xz, 0.0625, 1535) at the NF4-R2-01 point must flip, or this harness
    # cannot see reassociation at all.
    sens = 0
    for q in around(-16368.0009765625, 64):
        a = f32(f32(f32(f32(q) - f32(16.)) * f32(0.0625)) + f32(1536.))
        b = f32(float(f32(q)) * 0.0625 + 1535.)
        sens += math.floor(a) != math.floor(b)
    res = dict(flips_x=fx, flips_z=fz, examples=px + pz, sensitivity_flips_f4_point=sens,
               note="source-order f32 vs single-rounding fused form; whether AGX actually reassociates is unverified")
    json.dump(res, open(out, "x"), indent=1)
    print(json.dumps(res, indent=1)[:2500])


if __name__ == "__main__":
    main()
