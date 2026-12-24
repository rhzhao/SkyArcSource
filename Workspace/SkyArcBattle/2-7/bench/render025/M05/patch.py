"""M05 · Materials 211 vegetation candidate.

apply(root): root is a pathlib.Path to the root of a *temporary copy* of the
repository. Replaces root/graphics/shaders/grove.wgsl with the complete FP32
rewrite in grove.wgsl next to this script. No other file is written.

Input  : graphics/shaders/grove.wgsl of Build 210 / frozen 211
         (sha256 b074a35d..., or a file with the same anchors).
Output : graphics/shaders/grove.wgsl = ./grove.wgsl (sha256 printed).

Checks before writing (any failure raises, nothing is written):
  * the input is the original grove (anchors present exactly once, not
    already patched by M05);
  * the two native_shaders.rs anchors inside grove.wgsl remain exactly once
    in the output, entry signatures are unchanged;
  * the uniform reads frozen by clear_dusk (g.sun.w, g.climate.x,
    g.atmosphere.x) keep the same count, so the clear dusk asserts hold;
  * the trim table was derived from the atlas in this copy
    (graphics/assets/grove.rgba8), when the copy contains it.

Run standalone: python3 -B patch.py ROOT
"""
import hashlib
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
MARK = "// M05 · Materials 211 vegetation."
ORIGINAL_SHA = "b074a35d3fd483ce0cb04c6a5b5f25150aed53fb701515c5b2d57d380090b647"
ATLAS_SHA = "4f9bdfe926e65f4a2c7256f4d742b9f696afabede9115b4ca5fe565532c3c14f"
# Replaced by native_shaders.rs. Must survive verbatim and once.
NATIVE = (
    "let layers=select(c.yw,c.xz,g.sun.w>.5);",
    "let shade=select(fract(v.c.w)*2.,floor(v.c.w)/255.,g.sun.w>.5);",
)
SIGNATURES = (
    "fn grove_occlusion(c:vec4f,p:vec3f)->f32{",
    "@vertex fn grove_vs(v:MeshIn,@builtin(vertex_index) i:u32)->Surface {",
    "@fragment fn tree_fs(s:Surface)->@location(0) vec4f {",
)
# Original-only anchors: prove the input is the Build 210 body.
ORIGINAL = (
    "var uv=corner[i%6u];",
    "let tile=v.c.x+select(0.,36.,overhead);",
    "if afterglow(){",
    "if d<620. {mask*=canopy_visibility(pos,d,s.local);}",
)
UNIFORMS = ("g.sun.w", "g.climate.x", "g.atmosphere.x")


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def apply(root):
    root = pathlib.Path(root)
    target = root / "graphics" / "shaders" / "grove.wgsl"
    source = target.read_text()
    new = (HERE / "grove.wgsl").read_text()
    if MARK in source:
        raise SystemExit("M05: grove.wgsl already patched, refusing to apply twice")
    if sha(source.encode()) != ORIGINAL_SHA:
        print("M05: note, grove.wgsl differs from frozen 211; checking anchors")
    for a in NATIVE + SIGNATURES + ORIGINAL:
        n = source.count(a)
        if n != 1:
            raise SystemExit(f"M05: input anchor found {n}x, expected 1: {a}")
    for a in NATIVE + SIGNATURES:
        n = new.count(a)
        if n != 1:
            raise SystemExit(f"M05: output anchor found {n}x, expected 1: {a}")
    if new.count(MARK) != 1:
        raise SystemExit("M05: candidate marker missing")
    for u in UNIFORMS:
        if source.count(u) != new.count(u):
            raise SystemExit(f"M05: {u} count {source.count(u)} -> {new.count(u)}")
    if ATLAS_SHA not in new:
        raise SystemExit("M05: trim table is not bound to the expected atlas")
    atlas = root / "graphics" / "assets" / "grove.rgba8"
    if atlas.exists():
        got = sha(atlas.read_bytes())
        if got != ATLAS_SHA:
            raise SystemExit(
                f"M05: grove.rgba8 is {got}, trim table was built for {ATLAS_SHA}; "
                "rerun tools/trim.py + tools/emit.py")
    else:
        print(f"M05: note, {atlas} not in this copy; table bound to atlas {ATLAS_SHA[:12]}")
    target.write_text(new)
    print(f"M05: wrote {target} sha256 {sha(new.encode())}")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("usage: python3 -B patch.py ROOT")
    apply(pathlib.Path(sys.argv[1]))
