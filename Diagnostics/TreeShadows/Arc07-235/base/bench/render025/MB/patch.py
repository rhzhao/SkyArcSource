#!/usr/bin/env python3
"""MB · hand-written FP32 MSL candidate for Q = packet() + swell().

apply(src: str) -> str rewrites one whole A1 MSL text (hardware / clear_dusk /
daylight / nocturnal / night / apple).  Only the bodies of `packet` and `swell`
change, plus one new private helper `mb_swell_waves` inserted directly before
`swell`.  Signatures, the third packet() call site (river/part 7),
surface_swell() and every caller are untouched.  FP32 only.

What changes (same algorithm, same wave set, same evaluation order for phase):
  packet  : sin(theta)+cos(theta) -> one metal::sincos.  Expression otherwise
            identical (used by the generic river call site).
  swell   : sin/cos of u and v -> two metal::sincos; the two constant packets are
            evaluated by mb_swell_waves with folded constants:
              omega  = sqrt(9.81*sqrt(kx^2+kz^2))   (correctly-rounded FP32)
              a*kx, a*kz                             (correctly-rounded FP32)
            so d.kx = dot(c*(1+0.44 s), a*kx) instead of dot((a*c)*(1+0.44 s), kx).
            theta keeps ((kx*px + kz*pz) - omega*t) + phase order (phase in FP32).
Rounding differences are reassociation-level (a few ulp); see selftest.py.

CLI:  python3 -B patch.py IN.metal [OUT.metal]     (OUT defaults to stdout)
      python3 -B patch.py DIR                       (patches DIR/*.metal in place)
"""
import math
import re
import struct
import sys
from pathlib import Path

MARK = "mb_swell_waves"

PKT_A = dict(a=(0.382, 0.222, 0.153, 0.091), kx=(0.07, 0.098, 0.137, 0.178),
             kz=(0.032, 0.027, -0.024, 0.115), ph=(0.0, 1.36, 3.41, 5.235))
PKT_B = dict(a=(0.041, 0.037, 0.026, 0.018), kx=(-0.066, 0.24, 0.169, 0.045),
             kz=(0.132, 0.042, -0.133, 0.203), ph=(4.68, 1.1, 2.65, 3.92))


def f32(x):
    return struct.unpack("<f", struct.pack("<f", x))[0]


def lit(x):
    s = "%.9g" % f32(x)
    if not any(ch in s for ch in ".e"):
        s += ".0"
    assert f32(float(s)) == f32(x)
    return s


def v4(xs):
    return "metal::float4(" + ", ".join(lit(x) for x in xs) + ")"


def folded(p):
    """FP32 constants the specialised helper uses (each op correctly rounded)."""
    a = [f32(x) for x in p["a"]]
    kx = [f32(x) for x in p["kx"]]
    kz = [f32(x) for x in p["kz"]]
    om = []
    for x, z in zip(kx, kz):
        k2 = f32(f32(x * x) + f32(z * z))
        om.append(f32(math.sqrt(f32(f32(9.81) * f32(math.sqrt(k2))))))
    akx = [f32(i * j) for i, j in zip(a, kx)]
    akz = [f32(i * j) for i, j in zip(a, kz)]
    return dict(a=a, kx=kx, kz=kz, ph=[f32(x) for x in p["ph"]], om=om, akx=akx, akz=akz)


# ---- original shapes (local SSA names normalised) -------------------------------
def norm(s):
    s = re.sub(r"\b_e\d+\b", "_eN", s)
    s = re.sub(r"\b([A-Za-z]+)_\d+\b", r"\1_N", s)
    return re.sub(r"\s+", " ", s).strip()


ORIG_PACKET = norm("""metal::float3 packet(
    metal::float2 p_1, float t_1, metal::float4 amplitude, metal::float4 kx, metal::float4 kz, metal::float4 phase
) {
    metal::float4 theta = (((kx * p_1.x) + (kz * p_1.y)) - (metal::sqrt(9.81 * metal::sqrt((kx * kx) + (kz * kz))) * t_1)) + phase;
    metal::float4 s_23 = metal::sin(theta);
    metal::float4 d_5 = (amplitude * metal::cos(theta)) * (metal::float4(1.0) + (0.44 * s_23));
    return metal::float3(metal::dot(amplitude, s_23 + (0.22 * ((s_23 * s_23) - metal::float4(0.5)))), metal::dot(d_5, kx), metal::dot(d_5, kz));
}""")

ORIG_SWELL = norm("""metal::float3 swell(
    metal::float2 xz, float t_2
) {
    float u_3 = metal::dot(xz, metal::float2(0.009, -0.018)) + (0.114 * t_2);
    float v_21 = metal::dot(xz, metal::float2(0.029, 0.013)) - (0.193 * t_2);
    metal::float2 p_67 = xz + metal::float2((7.2 * metal::sin(u_3)) + (2.3 * metal::cos(v_21)), (4.8 * metal::sin(v_21)) - (5.3 * metal::cos(u_3)));
    metal::float3 _e52 = packet(p_67, t_2, metal::float4(0.382, 0.222, 0.153, 0.091), metal::float4(0.07, 0.098, 0.137, 0.178), metal::float4(0.032, 0.027, -0.024, 0.115), metal::float4(0.0, 1.36, 3.41, 5.235));
    metal::float3 _e73 = packet(p_67, t_2, metal::float4(0.041, 0.037, 0.026, 0.018), metal::float4(-0.066, 0.24, 0.169, 0.045), metal::float4(0.132, 0.042, -0.133, 0.203), metal::float4(4.68, 1.1, 2.65, 3.92));
    metal::float3 h = _e52 + _e73;
    float a_9 = ((7.2 * h.y) * metal::cos(u_3)) + ((5.3 * h.z) * metal::sin(u_3));
    float b_2 = ((4.8 * h.z) * metal::cos(v_21)) - ((2.3 * h.y) * metal::sin(v_21));
    return metal::float3(h.x, (h.y + (0.009 * a_9)) + (0.029 * b_2), (h.z - (0.018 * a_9)) + (0.013 * b_2)) * 2.2432432;
}""")

# ---- replacements ---------------------------------------------------------------
NEW_PACKET = """metal::float3 packet(
    metal::float2 p_1,
    float t_1,
    metal::float4 amplitude,
    metal::float4 kx,
    metal::float4 kz,
    metal::float4 phase
) {
    // MB/Q: one sincos instead of separate sin + cos; expression order unchanged.
    metal::float4 theta = (((kx * p_1.x) + (kz * p_1.y)) - (metal::sqrt(9.81 * metal::sqrt((kx * kx) + (kz * kz))) * t_1)) + phase;
    metal::float4 c_mb;
    metal::float4 s_mb = metal::sincos(theta, c_mb);
    metal::float4 d_mb = (amplitude * c_mb) * (metal::float4(1.0) + (0.44 * s_mb));
    return metal::float3(metal::dot(amplitude, s_mb + (0.22 * ((s_mb * s_mb) - metal::float4(0.5)))), metal::dot(d_mb, kx), metal::dot(d_mb, kz));
}"""


def _wave_block(tag, k):
    return f"""    metal::float4 th{tag} = ((({v4(k['kx'])} * p.x) + ({v4(k['kz'])} * p.y)) - ({v4(k['om'])} * t)) + {v4(k['ph'])};
    metal::float4 c{tag};
    metal::float4 s{tag} = metal::sincos(th{tag}, c{tag});
    metal::float4 g{tag} = c{tag} * (metal::float4(1.0) + (0.44 * s{tag}));
    metal::float3 h{tag} = metal::float3(
        metal::dot({v4(k['a'])}, s{tag} + (0.22 * ((s{tag} * s{tag}) - metal::float4(0.5)))),
        metal::dot(g{tag}, {v4(k['akx'])}),
        metal::dot(g{tag}, {v4(k['akz'])}));
"""


def new_helper():
    A, B = folded(PKT_A), folded(PKT_B)
    return ("""// MB/Q: the two constant swell packets with omega and a*k folded to FP32 literals.
metal::float3 mb_swell_waves(
    metal::float2 p,
    float t
) {
""" + _wave_block("A", A) + _wave_block("B", B) + """    return hA + hB;
}

""")


NEW_SWELL = """metal::float3 swell(
    metal::float2 xz,
    float t_2
) {
    float u_mb = metal::dot(xz, metal::float2(0.009, -0.018)) + (0.114 * t_2);
    float v_mb = metal::dot(xz, metal::float2(0.029, 0.013)) - (0.193 * t_2);
    float cu_mb;
    float su_mb = metal::sincos(u_mb, cu_mb);
    float cv_mb;
    float sv_mb = metal::sincos(v_mb, cv_mb);
    metal::float2 p_mb = xz + metal::float2((7.2 * su_mb) + (2.3 * cv_mb), (4.8 * sv_mb) - (5.3 * cu_mb));
    metal::float3 h = mb_swell_waves(p_mb, t_2);
    float a_mb = ((7.2 * h.y) * cu_mb) + ((5.3 * h.z) * su_mb);
    float b_mb = ((4.8 * h.z) * cv_mb) - ((2.3 * h.y) * sv_mb);
    return metal::float3(h.x, (h.y + (0.009 * a_mb)) + (0.029 * b_mb), (h.z - (0.018 * a_mb)) + (0.013 * b_mb)) * 2.2432432;
}"""


def _span(src, header):
    hits = [m.start() for m in re.finditer(re.escape(header), src)]
    if len(hits) != 1:
        raise ValueError(f"anchor {header!r} found {len(hits)} times, expected 1")
    s = hits[0]
    if s and src[s - 1] != "\n":
        raise ValueError(f"anchor {header!r} not at line start")
    e = src.find("\n}\n", s)
    if e < 0:
        raise ValueError(f"no end for {header!r}")
    return s, e + 2  # keep the trailing newline outside


def apply(src: str) -> str:
    if MARK in src or "c_mb" in src:
        raise ValueError("MB patch already applied (duplicate injection refused)")
    ps, pe = _span(src, "metal::float3 packet(\n")
    ss, se = _span(src, "metal::float3 swell(\n")
    if not ps < pe <= ss:
        raise ValueError("unexpected order: packet must precede swell")
    if norm(src[ps:pe]) != ORIG_PACKET:
        raise ValueError("packet() body differs from the analysed A1 original")
    if norm(src[ss:se]) != ORIG_SWELL:
        raise ValueError("swell() body differs from the analysed A1 original")
    calls = len(re.findall(r"\bpacket\(", src)) - 1
    if calls != 3:
        raise ValueError(f"expected 3 packet() call sites, found {calls}")
    if len(re.findall(r"\bswell\(", src)) != 2:
        raise ValueError("expected swell() definition + exactly one call (surface_swell)")
    out = src[:ps] + NEW_PACKET + src[pe:ss] + new_helper() + NEW_SWELL + src[se:]
    # post-conditions
    assert out.count("metal::float3 packet(\n") == 1 and out.count("metal::float3 swell(\n") == 1
    assert out.count(MARK + "(") == 2
    assert len(re.findall(r"\bpacket\(", out)) == 2  # definition + river call site
    assert "half" not in NEW_PACKET + new_helper() + NEW_SWELL  # FP32 only
    head, tail = src[:ps], src[se:]
    assert out.startswith(head) and out.endswith(tail)
    return out


def main(argv):
    if len(argv) == 2 and Path(argv[1]).is_dir():
        for f in sorted(Path(argv[1]).glob("*.metal")):
            t = f.read_text()
            if "metal::float3 swell(\n" not in t:
                continue
            f.write_text(apply(t))
            print("patched", f)
        return 0
    if len(argv) not in (2, 3):
        print(__doc__)
        return 2
    out = apply(Path(argv[1]).read_text())
    if len(argv) == 3:
        Path(argv[2]).write_text(out)
    else:
        sys.stdout.write(out)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
