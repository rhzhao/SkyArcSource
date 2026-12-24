#!/usr/bin/env python3
"""N01 offline negative control. CLOSED: no device slot, not a candidate.

transform(src, lib, mode) appends a private copy of the main-view facade chain
to the untouched F text. Nothing in F is edited, so shared helpers, mirror,
lake water, radiance and every original entry stay byte-identical.

  facade_fs -> f1_landscape -> f1_forward -> district_paving        (F)
  n01_facade_fs -> n01_landscape -> n01_forward -> n01_paving       (copy)

mode  COPY   copy without any guard
      FC     N01_KEEP31 is function_constant(231). P1 = true, P2 = false, both
             made from this one library when the function is specialised
      TRUE   the constant is written as text, offline bound for P1
      FALSE  the constant is written as text, offline bound for P2
Original tests of 31 run first, in place, and the constant is and-ed after.
"""
import hashlib, sys
from pathlib import Path

F = Path("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/work/f230/graphics/src/apple/bench219/F")
INPUT = {
    "daylight": "d9148967f64ce605b3cbac2dcfeda91934b2ad2a6ac4b8209141c321d0a47378",
    "clear_dusk": "01fbce1ec3ab591e1ca28dbb06c6e46411f6638687c8a4c2bae5d0ae5bff2fdc",
}
ENTRY = "n01_facade_fs"
# name, header, callee renamed inside this body
CHAIN = (("district_paving", "metal::float3 district_paving(\n", "n01_paving", None),
         ("f1_forward", "inline F1Surface f1_forward(\n", "n01_forward", "district_paving"),
         ("f1_landscape", "inline metal::float4 f1_landscape(\n", "n01_landscape", "f1_forward"),
         ("facade_fs", "fragment facade_fsOutput facade_fs(\n", ENTRY, "f1_landscape"))
NEW = {old: new for old, _, new, _ in CHAIN}
SITE = {"district_paving": ("    if (k_6 == 31.0) {\n", "    if ((k_6 == 31.0) && N01_KEEP31) {\n"),
        "f1_forward": ("(metal::abs(_e2559) < 0.58)) || (s_22.paint.w == 31.0)) {\n",
                       "(metal::abs(_e2559) < 0.58)) || ((s_22.paint.w == 31.0) && N01_KEEP31)) {\n")}
DECL = {"COPY": "", "FC": "constant bool N01_KEEP31 [[function_constant(231)]];\n",
        "TRUE": "constant bool N01_KEEP31 = true;\n", "FALSE": "constant bool N01_KEEP31 = false;\n"}


def once(text, old, new):
    if text.count(old) != 1: raise ValueError(f"anchor count {text.count(old)}: {old.strip()}")
    return text.replace(old, new)


def block(src, head):
    if src.count(head) != 1: raise ValueError(head)
    a = src.index(head)
    return src[a:src.index("\n}\n", a) + 3]


def transform(src, lib, mode):
    if mode not in DECL: raise ValueError(mode)
    if lib not in INPUT: return src
    if hashlib.sha256(src.encode()).hexdigest() != INPUT[lib]: raise ValueError("not frozen 219 F")
    if "n01_" in src.lower(): raise ValueError("name taken")
    out = [src, "\n// N01 offline control, private main-view copy\n", DECL[mode]]
    for name, head, new, callee in CHAIN:
        b = once(block(src, head), name + "(\n", new + "(\n")
        if callee: b = once(b, callee + "(", NEW[callee] + "(")
        if mode != "COPY" and name in SITE: b = once(b, *SITE[name])
        out.append(b + "\n")
    return "".join(out)


if __name__ == "__main__":
    lib, mode, dst = sys.argv[1:]
    Path(dst).write_text(transform((F / f"{lib}.metal").read_text(), lib, mode))
