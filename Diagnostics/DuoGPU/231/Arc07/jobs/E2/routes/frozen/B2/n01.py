"""N01 candidate source, CLOSED by default. Same library, one function constant.
transform(src, lib) -> str. Host may take only facade_vs + facade_fs from it:
  P1 = facade_fs with N01_KEEP31=true   (full F logic, same interface)
  P2 = facade_fs with N01_KEEP31=false  (both 31 tests folded away)
Every other entry, mirror and map keep PSOs of the untouched F library.
"""
import hashlib

INPUT = {
    "daylight": "d9148967f64ce605b3cbac2dcfeda91934b2ad2a6ac4b8209141c321d0a47378",
    "clear_dusk": "01fbce1ec3ab591e1ca28dbb06c6e46411f6638687c8a4c2bae5d0ae5bff2fdc",
}
DECL = "constant bool N01_KEEP31 [[function_constant(231)]];\n\n"
SITES = (
    ("metal::float3 district_paving(\n", None, DECL),
    ("metal::float3 district_paving(\n", "    if (k_6 == 31.0) {\n", "    if (N01_KEEP31 && (k_6 == 31.0)) {\n"),
    ("inline F1Surface f1_forward(\n", "(metal::abs(_e2559) < 0.58)) || (s_22.paint.w == 31.0)) {\n",
     "(metal::abs(_e2559) < 0.58)) || (N01_KEEP31 && (s_22.paint.w == 31.0))) {\n"),
)


def transform(src, lib):
    if lib not in INPUT: return src
    if hashlib.sha256(src.encode()).hexdigest() != INPUT[lib]: raise ValueError("not frozen 219 F")
    for head, old, new in SITES:
        if src.count(head) != 1: raise ValueError(head)
        a = src.index(head); b = src.index("\n}\n", a) + 3
        if old is None: src = src[:a] + new + src[a:]; continue
        body = src[a:b]
        if body.count(old) != 1: raise ValueError(old)
        src = src[:a] + body.replace(old, new) + src[b:]
    return src
