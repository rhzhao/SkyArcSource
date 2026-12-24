"""S07 sea_fs exact-zero-weight blur taps, Sprint217 experiment only (0.10.30 Build 217 candidate, not for release).

apply(root: pathlib.Path, key="blur_zero_glint") -> dict
  root = an independent COPY of D/proof/M03stable/src (contains graphics/shaders).
  Edits only root/graphics/shaders/scene.wgsl, inside fn sea_fs, the daylight /
  dusk / sunset planar-mirror block (g.atmosphere.w>0.). Night branch untouched.
  Returns {relative_path: (sha256_before, sha256_after)}.

Change: the two blur taps at lookup±smudge enter only through
mix(mirror,blur,.61*glint). glint = smoothstep(160,563,dist)*(1-smoothstep(2100,8400,dist))
is exactly +0.0 for dist<=160 and dist>=8400 (FP32 smoothstep clamps to 0/1 exactly).
There mix(mirror,blur,0.) == mirror for finite blur, so the two Repeat samples are
skipped. glint!=0 (incl. NaN) keeps the original code byte-for-byte, so the
post-clamp lookup±smudge Repeat wrap across v=0/v=1 (S07a counterexample, mirror_crop
rows[0]/rows[H-1]) is preserved. Centre tap, alpha->blocked, reflection, RT scene_ray,
foam, fog, sun glint, geometry, samples on contributing pixels: unchanged.
textureSampleLevel has explicit LOD -> legal in non-uniform control flow; sea_fs has
no derivative ops. No Rust / mirror_crop / SEA change (crop stays conservative:
fewer reads never need more rows). g.sun.w / g.climate.x / g.atmosphere.x counts kept.
"""
import hashlib
import pathlib

KEYS = ("blur_zero_glint",)
TAG = "// S07 blur_zero_glint"
REL = "graphics/shaders/scene.wgsl"
# B = D/proof/M03stable/src (primary). A = D/frozen 216 has the same anchor; accepted
# only for attribution reruns ordered by the main thread.
SHA_IN = {
    "e3359ea7e0888b3d487fff602872d89513f1bbf8da777a2e697fc83ae82abfdc": "B M03stable",
    "d2dbe24f5cb619be96ebd0b6208405f20aa6c7073dae9d78dda37cf3d8e82d07": "A frozen216",
}
FN = "@fragment fn sea_fs("
OLD = (
    " let smudge=vec2f(.0005,.0018+.0017*broad);\n"
    " let blur=.5*(textureSampleLevel(reflected,repeat_samp,lookup+smudge,0.)+\n"
    "      textureSampleLevel(reflected,repeat_samp,lookup-smudge,0.));\n"
    " let mixed=mix(mirror,blur,.61*glint);\n"
)
NEW = (
    " " + TAG + "\n"
    " var mixed=mirror;\n"
    " if glint!=0. {\n"
    " let smudge=vec2f(.0005,.0018+.0017*broad);\n"
    " let blur=.5*(textureSampleLevel(reflected,repeat_samp,lookup+smudge,0.)+\n"
    "      textureSampleLevel(reflected,repeat_samp,lookup-smudge,0.));\n"
    " mixed=mix(mirror,blur,.61*glint);\n"
    " }\n"
)
PROTECTED = ("g.sun.w", "g.climate.x", "g.atmosphere.x", "g.atmosphere.w",
             "fwidth", "dpdx", "dpdy", "textureSample(", "scene_ray(", "flight_hit(")


def _sha(b):
    return hashlib.sha256(b).hexdigest()


def transform(text, key="blur_zero_glint"):
    if key not in KEYS:
        raise ValueError("unknown key " + repr(key))
    if TAG in text:
        raise ValueError("S07 already applied")
    if text.count(FN) != 1:
        raise ValueError("sea_fs anchor not unique")
    if text.count(OLD) != 1:
        raise ValueError("S07 anchor not unique / drifted")
    start = text.index(FN)
    end = text.index("\n}\n", start)
    at = text.index(OLD)
    if not (start < at < end):
        raise ValueError("S07 anchor outside sea_fs")
    out = text.replace(OLD, NEW, 1)
    for f in PROTECTED:
        if out.count(f) != text.count(f):
            raise ValueError("protected token count changed: " + f)
    if out.count("textureSampleLevel(reflected,") != text.count("textureSampleLevel(reflected,"):
        raise ValueError("reflected sample count changed")
    # everything outside sea_fs must be byte-identical
    if out[:start] != text[:start] or out[out.index("\n}\n", start):] != text[end:]:
        raise ValueError("edit leaked outside sea_fs")
    return out


def apply(root, key="blur_zero_glint"):
    path = pathlib.Path(root) / REL
    raw = path.read_bytes()
    before = _sha(raw)
    if TAG.encode() in raw:
        raise ValueError("S07 already applied")
    if before not in SHA_IN:
        raise ValueError("input sha256 not B/A: " + before)
    out = transform(raw.decode("utf-8"), key).encode("utf-8")
    path.write_bytes(out)
    return {REL: (before, _sha(out))}


if __name__ == "__main__":
    import sys
    print(apply(pathlib.Path(sys.argv[1]), *(sys.argv[2:3] or [])))
