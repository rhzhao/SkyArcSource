"""S05 rock/snow: gate the zero-weight crag fine layer (grain, bands) on M03stable.

Root form: apply(root: pathlib.Path, keys=None) -> {relpath: (sha_before, sha_after)}.
`root` must be an independent copy of D/proof/M03stable/src. Only
root/graphics/shaders/scene.wgsl is rewritten. No other I/O.

Key `crag_fine_gate`:
  crag_core gains the footprint used by its own crag_finish. When
  1-smoothstep(.7,6.,foot) is exactly 0 the two fine samples
  (noise3 grain, noise bands) are skipped and set to .5, so
  (bands-.5) and (grain-.5) are exactly 0 and crag_finish returns
  body*1*tail bit-identically for any fade value. Non-zero fade runs the
  original expressions in the original order. Noise uses explicit LOD 0
  (common.wgsl textureSampleLevel), so the branch has no derivative.
  The M03 share flag is only raised when the near core was fully sampled,
  so a skipped core can never be reused at another footprint.
"""
import hashlib
import pathlib

KEYS = ("crag_fine_gate",)
SRC_SHA = {"graphics/shaders/scene.wgsl": "e3359ea7e0888b3d487fff602872d89513f1bbf8da777a2e697fc83ae82abfdc"}
MARK = "// S05: fine layer gated"

EDITS = {
    "crag_fine_gate": [
        ("fn crag_core(p:vec3f)->Crag{\n",
         "fn crag_core(p:vec3f,foot:f32)->Crag{\n"),
        (" let grain=noise3(p*vec3f(.67,.88,.59));\n", ""),
        (" let bands=noise(vec2f(.096*q.x,.37*q.y+1.18*scree));\n",
         " " + MARK + " by the exact crag_finish weight; .5 is a neutral\n"
         " // centre, so the skipped term is exactly zero (explicit LOD 0, no derivative).\n"
         " var grain=.5;\n"
         " var bands=.5;\n"
         " if 1.-smoothstep(.7,6.,foot)!=0. {\n"
         "  grain=noise3(p*vec3f(.67,.88,.59));\n"
         "  bands=noise(vec2f(.096*q.x,.37*q.y+1.18*scree));\n"
         " }\n"),
        ("    if !k.crag_ok {core=crag_core(p);}\n",
         "    if !k.crag_ok {core=crag_core(p,scale);}\n"),
        ("      share.crag=crag_core(p);share.crag_ok=true;\n",
         "      share.crag=crag_core(p,footprint);share.crag_ok=smoothstep(.7,6.,footprint)!=1.;\n"),
    ],
}

REL = "graphics/shaders/scene.wgsl"
CLEAR = ("g.sun.w", "g.climate.x", "g.atmosphere.x")


def _sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def transform(text: str, keys=None) -> str:
    keys = tuple(KEYS if keys is None else keys)
    for k in keys:
        if k not in KEYS:
            raise KeyError(f"S05: unknown key {k}")
    if MARK in text:
        raise RuntimeError("S05: already applied")
    before = {f: text.count(f) for f in CLEAR}
    out = text
    for k in keys:
        for old, new in EDITS[k]:
            n = out.count(old)
            if n != 1:
                raise RuntimeError(f"S05: anchor count {n} != 1: {old.strip()[:60]}")
            out = out.replace(old, new)
    # every crag_core call now carries a footprint; none left in the old form
    if "crag_fine_gate" in keys and "crag_core(p)" in out:
        raise RuntimeError("S05: stale crag_core(p) call")
    for f, c in before.items():
        if out.count(f) != c:
            raise RuntimeError(f"S05: clear read count changed for {f}")
    return out


def apply(root, keys=None) -> dict:
    root = pathlib.Path(root).resolve()
    if "/Diagnostics/Sprint217/proof" in str(root):
        raise RuntimeError("S05: refusing to touch D/proof; pass a copy")
    path = root / REL
    raw = path.read_bytes()
    before = _sha(raw)
    text = raw.decode("utf-8")
    if MARK in text:
        raise RuntimeError("S05: already applied")
    if before != SRC_SHA[REL]:
        raise RuntimeError(f"S05: input sha {before} != M03stable {SRC_SHA[REL]}")
    out = transform(text, keys).encode("utf-8")
    path.write_bytes(out)
    return {REL: (before, _sha(out))}
