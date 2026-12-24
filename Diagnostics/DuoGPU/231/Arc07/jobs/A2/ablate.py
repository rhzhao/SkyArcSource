"""A2 · facade-no-rt (FRQ). Diagnostic only; never a candidate, never a default.

transform(src, lib, arm) -> str
  arm 'FRQ', lib 'daylight' / 'clear_dusk': every hardware ray query that
  facade_fs can reach returns its own original miss value. Other libraries
  are returned unchanged. The host must take ONLY facade_fs from the result.
`enabled=False` emits the same text with the constant off (negative control).
"""
import hashlib

ARM = "FRQ"
FROZEN = {  # B = 228/F406/work/f230, bench219/F
    "daylight": "d9148967f64ce605b3cbac2dcfeda91934b2ad2a6ac4b8209141c321d0a47378",
    "clear_dusk": "01fbce1ec3ab591e1ca28dbb06c6e46411f6638687c8a4c2bae5d0ae5bff2fdc",
}
UNCHANGED = ("hardware", "nocturnal", "night")
FLAG = "FRQ_FACADE_NO_RT"
# leaf function -> its own "maximum distance" parameter, returned on a miss
LEAVES = {
    "airHit": "rayBound",
    "nativeAny": "rayBound_1",
    "nativeHit": "rayBound_2",
    "reflectedHit": "rayBound_3",
    "reliefHit": "rayBound_4",
    "reliefAny": "rayBound_5",
}


def _once(text, old, new, what):
    n = text.count(old)
    if n != 1:
        raise ValueError(f"FRQ: {what}: expected 1 match, found {n}")
    return text.replace(old, new)


def transform(src, lib, arm, *, enabled=True):
    if arm != ARM:
        raise ValueError(f"unknown arm {arm!r}")
    if lib in UNCHANGED:
        return src
    if lib not in FROZEN:
        raise ValueError(f"unknown library {lib!r}")
    got = hashlib.sha256(src.encode()).hexdigest()
    if got != FROZEN[lib]:
        raise ValueError(f"FRQ: {lib} is not frozen F: {got}")
    value = "true" if enabled else "false"
    out = src
    for name, bound in LEAVES.items():
        head = f"metal::float2 {name}(\n"
        a = out.find(head)
        if a < 0 or out.count(head) != 1:
            raise ValueError(f"FRQ: definition of {name}")
        b = out.index("\n) {", a)
        sig = out[a : b + 4]
        if f"float {bound},\n" not in sig or "{" in sig[:-1]:
            raise ValueError(f"FRQ: signature of {name}")
        miss = f"return metal::float2({bound}, -1.0f);"
        if out.count(miss) != 1:
            raise ValueError(f"FRQ: miss value of {name}")
        out = _once(out, sig, f"{sig}\n    if ({FLAG}) {miss}\n", name)
    first = "metal::float2 airHit(\n"
    return _once(out, first, f"constant bool {FLAG} = {value};\n\n{first}", "flag")
