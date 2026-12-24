#!/usr/bin/env python3
"""A r1 · main-facade capability cut for pages whose uploaded keys stay in KEEP.

  python3 -B gen.py            rebuild every delivered .metal and .diff

Only facade_fs is redirected, to a private chain placed just before it:
  facade_fs -> qa_landscape -> qa_forward -> qa_paving -> qa_road
Every original function, shared by water, glass, mirror and night, is unchanged.
No function constant: the 231 B2 AIR check showed one constant reader reorders
fast-math in 55 unrelated functions.

Equality claim, exact on the source text: for any paint.w with rint(paint.w) in
KEEP, the private chain takes the same branches and evaluates the same
expressions as F. Raw tests such as paint.w == 33.0 are kept raw, so a value one
ULP off still falls through exactly like F.
"""
import difflib, hashlib, json, os, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
F = Path(os.environ.get("ARC07_F", "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/work/lab5-fc/graphics/src/apple/bench219/F"))
SHA = {"daylight": "d9148967f64ce605b3cbac2dcfeda91934b2ad2a6ac4b8209141c321d0a47378",
       "clear_dusk": "01fbce1ec3ab591e1ca28dbb06c6e46411f6638687c8a4c2bae5d0ae5bff2fdc"}
# Union of the material keys on the 21 pages of 02-Kovik-v5 that carry no 31.
KEEP = (0, 24, 25, 26, 32, 33, 37, 38, 39, 40, 41, 42, 43, 44, 45, 46, 47, 48,
        50, 57, 59, 60, 61, 62, 63, 65, 66, 67)
CHAIN = (("district_road", "metal::float3 district_road(\n", "qa_road", None),
         ("district_paving", "metal::float3 district_paving(\n", "qa_paving", "district_road"),
         ("f1_forward", "inline F1Surface f1_forward(\n", "qa_forward", "district_paving"),
         ("f1_landscape", "inline metal::float4 f1_landscape(\n", "qa_landscape", "f1_forward"))
ENTRY = "fragment facade_fsOutput facade_fs(\n"


def one(t, a, b=""):
    if t.count(a) != 1: raise ValueError(f"anchor x{t.count(a)}: {a.strip()[:70]}")
    return t.replace(a, b)


def block(t, head):
    if t.count(head) != 1: raise ValueError(head)
    i = t.index(head); return t[i:t.index("\n}\n", i) + 3]


def cut(t, a, b):
    """Drop from unique line a up to, not including, the next line b."""
    if t.count(a) != 1: raise ValueError(f"cut x{t.count(a)}: {a.strip()[:70]}")
    i = t.index(a); return t[:i] + t[t.index(b, i + len(a)):]


def road(t):                                        # tags 27, 28 absent
    t = cut(t, "    if (tag == 27.0) {\n", "    float half_road = ")
    return cut(t, "        if (tag == 28.0) {\n", "        if (narrow) {\n")


def paving(t):                                      # 1-5, 6, 7, 9, 11-14, 16, 18-23, 29-31 absent
    t = one(t, "    metal::float2 w = metal::float2(0.355, 0.313);\n    metal::float3 glass = {};\n")
    t = cut(t, "    if (k_6 == 31.0) {\n", "    float near_2 = ")
    last = "                                float _e1137 = "
    i, j = t.index("    float near_2 = "), t.index(last)
    k = t.index("                            }\n", j)
    tail = "".join(l[28:] for l in t[j:k].splitlines(True))
    return t[:i] + tail + t[t.index("    metal::float3 _e1156 = c_19;\n"):]


def forward(t):                                     # 34, 35, 49, 51-53, 64 and the 1-5 / 31 tail absent
    a = "    if ((s_22.paint.w >= 47.0) && (s_22.paint.w <= 53.0)) {\n"
    i = t.index(a); j = t.index("    float material_1 = metal::rint(s_22.paint.w);\n")
    lamp = t[i:j]; p = lamp.index("        if ((s_22.paint.w == 47.0) || (s_22.paint.w == 53.0)) {\n")
    q = lamp.index("        if (s_22.paint.w == 49.0) {\n")
    lamp = "".join(l[4:] for l in lamp[p:q].splitlines(True))
    t = t[:i] + one(lamp, "((s_22.paint.w == 47.0) || (s_22.paint.w == 53.0))", "(s_22.paint.w == 47.0)") + t[j:]
    t = one(t, "(((s_22.paint.w == 33.0) || (s_22.paint.w == 34.0)) || (s_22.paint.w == 35.0))", "(s_22.paint.w == 33.0)")
    t = one(t, "            bool metal_ = s_22.paint.w == 33.0;\n")
    i = t.index("            if (metal_) {\n"); e = t.index("            } else {\n                if (s_22.paint.w == 35.0) {\n", i)
    body = "".join(l[4:] for l in t[i:e].splitlines(True)[1:])
    t = t[:i] + body + t[t.index("            metal::float3 _e2521 = finish;\n"):]
    t = one(t, "if (((s_22.paint.w >= 38.0) && (s_22.paint.w <= 45.0)) || (material_1 == 64.0)) {", "if ((s_22.paint.w >= 38.0) && (s_22.paint.w <= 45.0)) {")
    t = one(t, "(material_1 == 64.0) ? 39.0 : s_22.paint.w", "s_22.paint.w")
    return cut(t, "    float _e2559 = n_27.y;\n", "    return F1Surface { metal::float4(c_23, 0.0), false };\n")


EDIT = {"district_road": road, "district_paving": paving, "f1_forward": forward}


def build(src, mode="CUT", keys=()):
    out = []
    for name, head, new, callee in CHAIN:
        b = one(block(src, head), name + "(\n", new + "(\n")
        if callee: b = one(b, callee + "(", next(n for o, _, n, _ in CHAIN if o == callee) + "(")
        if mode == "CUT" and name in EDIT: b = EDIT[name](b)
        out.append(b + "\n")
    ent = one(block(src, ENTRY), "f1_landscape(", "qa_landscape(")
    if mode == "WITNESS":                            # diagnostic only, never timed
        keep = " || ".join(f"(key_qa == {k}.0)" for k in keys)
        ent = one(ent, "    return facade_fsOutput { _e5 };\n",
                  f"    float key_qa = metal::rint(varyings_50.paint.w);\n    bool kept_qa = {keep};\n"
                  "    return facade_fsOutput { kept_qa ? _e5 : metal::float4(1.0, 0.0, 1.0, 1.0) };\n")
    i = src.index(ENTRY)
    return src[:i] + f"// Arc07-Q2 A r1 {mode}, private main-facade chain\n" + "".join(out) + ent + src[i + len(block(src, ENTRY)):]


def load(lib):
    b = (F / f"{lib}.metal").read_bytes()
    if hashlib.sha256(b).hexdigest() != SHA[lib]: raise SystemExit(f"{lib}: not the frozen F")
    return b.decode()


def main():
    (HERE / "controls").mkdir(exist_ok=True); sums = []
    def put(p, t, base):
        (HERE / p).write_text(t); sums.append(f"{hashlib.sha256(t.encode()).hexdigest()}  {p}")
        if base:
            d = "".join(difflib.unified_diff(base.splitlines(True), t.splitlines(True), f"F/{Path(p).name}", f"A-r1/{p}"))
            (HERE / (p[:-6] + ".diff")).write_text(d)
    for lib in SHA:
        s = load(lib); put(f"{lib}.metal", build(s), s)
    s = load("daylight")
    put("controls/daylight-COPY.metal", build(s, "COPY"), s)
    put("controls/daylight-WITNESS.metal", build(s, "WITNESS", KEEP), None)
    put("controls/daylight-WITNESS-POS.metal", build(s, "WITNESS", [k for k in KEEP if k != 33]), None)
    # readable: what the cut removes relative to the verbatim copy
    d = difflib.unified_diff(build(s, "COPY").splitlines(True), build(s).splitlines(True), "COPY", "CUT")
    (HERE / "cut-only.diff").write_text("".join(d))
    (HERE / "out/metal.sha256").write_text("\n".join(sums) + "\n"); print("\n".join(sums))


if __name__ == "__main__": main()
