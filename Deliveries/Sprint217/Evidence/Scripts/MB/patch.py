#!/usr/bin/env python3
"""Sprint217 MB · hand-written FP32 MSL for Q = packet() + swell(), keyed.

apply(src: str, keys=None) -> str      pure, no I/O.
  keys=None  -> all KEYS (full candidate)
  keys=[]    -> returns src unchanged (switch-off == B, byte for byte)
  keys=[k]   -> single independent key generated from the original text

KEYS (each independently revertible, none depends on another's output):
  const_omega   swell's two constant packets: omega = sqrt(9.81*sqrt(kx^2+kz^2))
                replaced by FP32 literals computed with 9.81 rounded to f32 FIRST
                and every op rounded to f32 (the 211 first-draft bug was a f64 chain).
                Rest of the packet expression is the original, in original order.
  fold_ak       contraction/re-association: dot((a*c)*(1+0.44s), kx) ->
                dot(c*(1+0.44s), a*kx) with a*kx, a*kz as f32 literals.
  sincos_swell  swell(): sin/cos of u and v -> two metal::sincos.
  sincos_packet packet() body (shared with the river call site) and, when a
                swell helper exists, the helper: sin+cos -> one metal::sincos.

Only bodies of packet/swell change, plus helper mb_swell_waves (only when
const_omega or fold_ak is on). Signatures, ABI, bindings, call sites,
surface_swell, intersection, samples, derivatives untouched. FP32 only.
"""
import hashlib
import math
import re
import struct
import sys
from pathlib import Path

KEYS = ("const_omega", "fold_ak", "sincos_swell", "sincos_packet")
MARK = "MB217"

# sha256 of the five B (D/proof/M03stable) libraries this patch was analysed on.
B_SHA = {
    "909b0d731ccdcc2eb97f24c457deef017dc63df2db8660d8afba75bb1ca1361a": "hardware",
    "e312480f2438e47838093572b08475987f0b3e21530d366dbc619f364737894a": "daylight",
    "6dcaa77721ff839609842e60b3ad0039d881b34b07dd3eb41ec740c8c50d4c34": "clear_dusk",
    "01fbe86d9bfd5b4b7a94444bb51f62463270cc5dcce93a6c62286518aaa74931": "nocturnal",
    "f537edea2d1c3a2d2b9d2cb1a18ffdd06d520094f8b82ec4af7e7431fd0a647a": "night",
}

PKT_A = dict(a=(0.382, 0.222, 0.153, 0.091), kx=(0.07, 0.098, 0.137, 0.178),
             kz=(0.032, 0.027, -0.024, 0.115), ph=(0.0, 1.36, 3.41, 5.235))
PKT_B = dict(a=(0.041, 0.037, 0.026, 0.018), kx=(-0.066, 0.24, 0.169, 0.045),
             kz=(0.132, 0.042, -0.133, 0.203), ph=(4.68, 1.1, 2.65, 3.92))
# original literal spellings (used verbatim when a value is not folded)
ORIG_LIT = {
    "A": ("metal::float4(0.382, 0.222, 0.153, 0.091)", "metal::float4(0.07, 0.098, 0.137, 0.178)",
          "metal::float4(0.032, 0.027, -0.024, 0.115)", "metal::float4(0.0, 1.36, 3.41, 5.235)"),
    "B": ("metal::float4(0.041, 0.037, 0.026, 0.018)", "metal::float4(-0.066, 0.24, 0.169, 0.045)",
          "metal::float4(0.132, 0.042, -0.133, 0.203)", "metal::float4(4.68, 1.1, 2.65, 3.92)"),
}


def f32(x):
    return struct.unpack("<f", struct.pack("<f", x))[0]


def lit(x):
    """Shortest-safe FP32 literal with explicit f suffix; round-trips exactly."""
    v = f32(x)
    s = "%.9g" % v
    if not any(ch in s for ch in ".e"):
        s += ".0"
    assert f32(float(s)) == v
    return s + "f"


def v4(xs):
    return "metal::float4(" + ", ".join(lit(x) for x in xs) + ")"


G_F32 = f32(9.81)  # 9.81000041961669921875


def omega(kx, kz):
    """Exactly the original op chain, each op rounded to f32, 9.81 as f32."""
    x, z = f32(kx), f32(kz)
    k2 = f32(f32(x * x) + f32(z * z))
    return f32(math.sqrt(f32(G_F32 * f32(math.sqrt(k2)))))


def omega_f64_bug(kx, kz):
    """The 211 first-draft chain (f64 9.81 and f64 intermediates) for the record."""
    return f32(math.sqrt(9.81 * math.sqrt(kx * kx + kz * kz)))


def consts(p):
    return dict(om=[omega(x, z) for x, z in zip(p["kx"], p["kz"])],
                akx=[f32(f32(a) * f32(k)) for a, k in zip(p["a"], p["kx"])],
                akz=[f32(f32(a) * f32(k)) for a, k in zip(p["a"], p["kz"])])


def norm(s):
    s = re.sub(r"\b_e\d+\b", "_eN", s)
    s = re.sub(r"\b([A-Za-z]+)_\d+\b", r"\1_N", s)
    return re.sub(r"\s+", " ", s).strip()


ORIG_PACKET = norm("""metal::float3 packet(
    metal::float2 p_1, float t_1, metal::float4 amplitude, metal::float4 kx, metal::float4 kz, metal::float4 phase
) {
    metal::float4 theta = (((kx * p_1.x) + (kz * p_1.y)) - (metal::sqrt(9.81 * metal::sqrt((kx * kx) + (kz * kz))) * t_1)) + phase;
    metal::float4 s_24 = metal::sin(theta);
    metal::float4 d_5 = (amplitude * metal::cos(theta)) * (metal::float4(1.0) + (0.44 * s_24));
    return metal::float3(metal::dot(amplitude, s_24 + (0.22 * ((s_24 * s_24) - metal::float4(0.5)))), metal::dot(d_5, kx), metal::dot(d_5, kz));
}""")

ORIG_SWELL = norm("""metal::float3 swell(
    metal::float2 xz, float t_2
) {
    float u_3 = metal::dot(xz, metal::float2(0.009, -0.018)) + (0.114 * t_2);
    float v_21 = metal::dot(xz, metal::float2(0.029, 0.013)) - (0.193 * t_2);
    metal::float2 p_72 = xz + metal::float2((7.2 * metal::sin(u_3)) + (2.3 * metal::cos(v_21)), (4.8 * metal::sin(v_21)) - (5.3 * metal::cos(u_3)));
    metal::float3 _e52 = packet(p_72, t_2, metal::float4(0.382, 0.222, 0.153, 0.091), metal::float4(0.07, 0.098, 0.137, 0.178), metal::float4(0.032, 0.027, -0.024, 0.115), metal::float4(0.0, 1.36, 3.41, 5.235));
    metal::float3 _e73 = packet(p_72, t_2, metal::float4(0.041, 0.037, 0.026, 0.018), metal::float4(-0.066, 0.24, 0.169, 0.045), metal::float4(0.132, 0.042, -0.133, 0.203), metal::float4(4.68, 1.1, 2.65, 3.92));
    metal::float3 h = _e52 + _e73;
    float a_9 = ((7.2 * h.y) * metal::cos(u_3)) + ((5.3 * h.z) * metal::sin(u_3));
    float b_2 = ((4.8 * h.z) * metal::cos(v_21)) - ((2.3 * h.y) * metal::sin(v_21));
    return metal::float3(h.x, (h.y + (0.009 * a_9)) + (0.029 * b_2), (h.z - (0.018 * a_9)) + (0.013 * b_2)) * 2.2432432;
}""")

OMEGA_EXPR = "metal::sqrt(9.81 * metal::sqrt(({kx} * {kx}) + ({kz} * {kz})))"


def gen_packet(sincos):
    if not sincos:
        return None
    return """metal::float3 packet(
    metal::float2 p_1,
    float t_1,
    metal::float4 amplitude,
    metal::float4 kx,
    metal::float4 kz,
    metal::float4 phase
) {
    // MB217 sincos_packet: one sincos for sin+cos; all other ops in original order.
    metal::float4 theta = (((kx * p_1.x) + (kz * p_1.y)) - (metal::sqrt(9.81 * metal::sqrt((kx * kx) + (kz * kz))) * t_1)) + phase;
    metal::float4 c_mb;
    metal::float4 s_mb = metal::sincos(theta, c_mb);
    metal::float4 d_5 = (amplitude * c_mb) * (metal::float4(1.0) + (0.44 * s_mb));
    return metal::float3(metal::dot(amplitude, s_mb + (0.22 * ((s_mb * s_mb) - metal::float4(0.5)))), metal::dot(d_5, kx), metal::dot(d_5, kz));
}"""


def _block(tag, p, ks):
    a_l, kx_l, kz_l, ph_l = ORIG_LIT[tag]
    c = consts(p)
    om = v4(c["om"]) if "const_omega" in ks else OMEGA_EXPR.format(kx=kx_l, kz=kz_l)
    out = [f"    metal::float4 th{tag} = ((({kx_l} * p.x) + ({kz_l} * p.y)) - ({om} * t)) + {ph_l};"]
    if "sincos_packet" in ks:
        out += [f"    metal::float4 c{tag};", f"    metal::float4 s{tag} = metal::sincos(th{tag}, c{tag});"]
        cos_t = f"c{tag}"
    else:
        out += [f"    metal::float4 s{tag} = metal::sin(th{tag});"]
        cos_t = f"metal::cos(th{tag})"
    if "fold_ak" in ks:
        out += [f"    metal::float4 d{tag} = {cos_t} * (metal::float4(1.0) + (0.44 * s{tag}));",
                f"    metal::float3 h{tag} = metal::float3(metal::dot({a_l}, s{tag} + (0.22 * ((s{tag} * s{tag}) - metal::float4(0.5)))), "
                f"metal::dot(d{tag}, {v4(c['akx'])}), metal::dot(d{tag}, {v4(c['akz'])}));"]
    else:
        out += [f"    metal::float4 d{tag} = ({a_l} * {cos_t}) * (metal::float4(1.0) + (0.44 * s{tag}));",
                f"    metal::float3 h{tag} = metal::float3(metal::dot({a_l}, s{tag} + (0.22 * ((s{tag} * s{tag}) - metal::float4(0.5)))), "
                f"metal::dot(d{tag}, {kx_l}), metal::dot(d{tag}, {kz_l}));"]
    return "\n".join(out) + "\n"


def gen_helper(ks):
    if not ({"const_omega", "fold_ak"} & ks):
        return ""
    on = ",".join(k for k in KEYS if k in ks)
    return (f"// MB217 helper ({on}): swell's two constant packets, FP32.\n"
            "metal::float3 mb_swell_waves(\n    metal::float2 p,\n    float t\n) {\n"
            + _block("A", PKT_A, ks) + _block("B", PKT_B, ks) + "    return hA + hB;\n}\n\n")


def gen_swell(ks):
    helper = bool({"const_omega", "fold_ak"} & ks)
    sc = "sincos_swell" in ks
    if not helper and not sc:
        return None
    L = ["metal::float3 swell(", "    metal::float2 xz,", "    float t_2", ") {",
         f"    // MB217 swell ({','.join(k for k in KEYS if k in ks)})",
         "    float u_3 = metal::dot(xz, metal::float2(0.009, -0.018)) + (0.114 * t_2);",
         "    float v_21 = metal::dot(xz, metal::float2(0.029, 0.013)) - (0.193 * t_2);"]
    if sc:
        L += ["    float cu_mb;", "    float su_mb = metal::sincos(u_3, cu_mb);",
              "    float cv_mb;", "    float sv_mb = metal::sincos(v_21, cv_mb);"]
        su, cu, sv, cv = "su_mb", "cu_mb", "sv_mb", "cv_mb"
    else:
        su, cu, sv, cv = "metal::sin(u_3)", "metal::cos(u_3)", "metal::sin(v_21)", "metal::cos(v_21)"
    L.append(f"    metal::float2 p_72 = xz + metal::float2((7.2 * {su}) + (2.3 * {cv}), (4.8 * {sv}) - (5.3 * {cu}));")
    if helper:
        L.append("    metal::float3 h = mb_swell_waves(p_72, t_2);")
    else:
        L += ["    metal::float3 _e52 = packet(p_72, t_2, " + ", ".join(ORIG_LIT["A"]) + ");",
              "    metal::float3 _e73 = packet(p_72, t_2, " + ", ".join(ORIG_LIT["B"]) + ");",
              "    metal::float3 h = _e52 + _e73;"]
    L += [f"    float a_9 = ((7.2 * h.y) * {cu}) + ((5.3 * h.z) * {su});",
          f"    float b_2 = ((4.8 * h.z) * {cv}) - ((2.3 * h.y) * {sv});",
          "    return metal::float3(h.x, (h.y + (0.009 * a_9)) + (0.029 * b_2), (h.z - (0.018 * a_9)) + (0.013 * b_2)) * 2.2432432;",
          "}"]
    return "\n".join(L)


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
    return s, e + 2


def apply(src: str, keys=None, check_sha=True) -> str:
    ks = set(KEYS if keys is None else keys)
    bad = ks - set(KEYS)
    if bad:
        raise ValueError(f"unknown keys {sorted(bad)}")
    if MARK in src or "mb_swell_waves" in src or "c_mb" in src:
        raise ValueError("MB patch already applied (duplicate injection refused)")
    if check_sha and hashlib.sha256(src.encode()).hexdigest() not in B_SHA:
        raise ValueError("input sha256 is not one of the five analysed B libraries")
    ps, pe = _span(src, "metal::float3 packet(\n")
    ss, se = _span(src, "metal::float3 swell(\n")
    if not ps < pe <= ss:
        raise ValueError("packet must precede swell")
    if norm(src[ps:pe]) != ORIG_PACKET:
        raise ValueError("packet() differs from analysed original")
    if norm(src[ss:se]) != ORIG_SWELL:
        raise ValueError("swell() differs from analysed original")
    if len(re.findall(r"\bpacket\(", src)) - 1 != 3:
        raise ValueError("expected 3 packet() call sites")
    if len(re.findall(r"\bswell\(", src)) != 2:
        raise ValueError("expected swell() definition + one call")
    if not ks:
        return src
    pk, sw = gen_packet("sincos_packet" in ks), gen_swell(ks)
    mid = src[pe:ss]
    out = (src[:ps] + (pk if pk else src[ps:pe]) + mid + gen_helper(ks)
           + (sw if sw else src[ss:se]) + src[se:])
    assert out.startswith(src[:ps]) and out.endswith(src[se:])
    new = out[ps:len(out) - (len(src) - se)]
    assert "half" not in new and "fma" not in new and "fast::" not in new  # FP32, no explicit FMA/fast
    assert new.count("{") == new.count("}")
    return out


def main(argv):
    if len(argv) not in (2, 3, 4):
        print(__doc__)
        return 2
    keys = None
    if len(argv) == 4:
        keys = [] if argv[3] == "-" else argv[3].split(",")
    out = apply(Path(argv[1]).read_text(), keys)
    if len(argv) >= 3 and argv[2] != "-":
        Path(argv[2]).write_text(out)
    else:
        sys.stdout.write(out)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
