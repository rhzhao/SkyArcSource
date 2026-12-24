import pathlib,sys
src=pathlib.Path(__file__).parent
out=pathlib.Path(sys.argv[1])
def lit(name): 
    t=(src/name).read_text()
    assert "'''" not in t and '\\' not in t
    return "r'''"+t+"'''"
body=f'''#!/usr/bin/env python3
"""M02 water materials (Materials 211, node 0.10.25). FP32, equivalent rewrite.

apply(root): root is the temporary copy's repository root. Updates in place
  root/graphics/shaders/waves.wgsl   (whole file; carriers with constant omega)
  root/graphics/shaders/scene.wgsl   (lake/river branch of landscape, sea section)
Touches nothing else. Refuses a second application and any drifted input.
Run standalone:  python3 -B patch.py ROOT
"""
import hashlib, pathlib, sys

WAVES_SHA = "6917dc6e3eba6fda854fb895df423c64e7a9a591ce594d968d98822835f54b63"
LAKE_START = "    let a=packet(p.xz,g.eye.w,"
LAKE_END = "    if sunset() && s.paint.w>.5 {{surface*=vec3f(1.03,.67,.84);}}\\n    return tonemap(fog(surface,s.p));\\n"
LAKE_SHA = "c221d57a15590d440843cbebdb96d319e6761153586730daf61d4a9756585b75"
SEA_START = "// One envelope for the displaced sea"
SEA_SHA = "e219b7177c857b5a8cdc372e6903b657b672c150f7c8e1981510c28874f1e3fc"
MARKERS = ("fn carrier(", "// M02 lakes and rivers.", "// M02 sea.")

NEW_WAVES = {lit("new_waves.wgsl")}
NEW_LAKE = {lit("new_lake.wgsl")}
NEW_SEA = {lit("new_sea.wgsl")}

def sha(t):
    return hashlib.sha256(t.encode()).hexdigest()

def once(text, needle, what):
    n = text.count(needle)
    if n != 1:
        raise SystemExit(f"M02: expected 1 x {{what}}, found {{n}}")
    return text.index(needle)

def apply(root):
    root = pathlib.Path(root)
    shaders = root / "graphics" / "shaders"
    waves_path, scene_path = shaders / "waves.wgsl", shaders / "scene.wgsl"
    waves, scene = waves_path.read_text(), scene_path.read_text()
    for m in MARKERS:
        if m in waves or m in scene:
            raise SystemExit(f"M02: already applied ({{m!r}} present)")
    if sha(waves) != WAVES_SHA:
        raise SystemExit("M02: waves.wgsl differs from the frozen input")
    # Lake and river branch of landscape(), part 7.
    a = once(scene, LAKE_START, "lake start")
    b = once(scene, LAKE_END, "lake end") + len(LAKE_END)
    if not a < b or sha(scene[a:b]) != LAKE_SHA:
        raise SystemExit("M02: lake branch differs from the frozen input")
    scene = scene[:a] + NEW_LAKE + scene[b:]
    # Sea section, from the swell envelope to the end of sea_fs (end of file).
    c = once(scene, SEA_START, "sea start")
    if sha(scene[c:]) != SEA_SHA:
        raise SystemExit("M02: sea section differs from the frozen input")
    scene = scene[:c] + NEW_SEA
    # Anchors that native_shaders.rs matches must survive unchanged.
    for anchor in (
        "fn water_shadow(",
        "// Short crests",
        "let shade_lake=mix(select(.26,.115,period_has(PERIOD_LIT_WATER)),1.,light*vis);",
        "let shore=water_radiance(p,mirror_ray,dist)*exposure;",
        "flight_hit(6u,g.origin.xyz+s.p,rayIn,g.sun.xyz,Bounce(depth/max(.42,-rayIn.y)+.24,vec3f(0.),0.),false)",
    ):
        once(scene, anchor, f"native anchor {{anchor!r}}")
    if "packet(" in scene:
        raise SystemExit("M02: scene.wgsl still calls the removed packet()")
    waves_path.write_text(NEW_WAVES)
    scene_path.write_text(scene)
    print(f"M02 applied: {{waves_path}}, {{scene_path}}")

if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("usage: python3 -B patch.py ROOT")
    apply(pathlib.Path(sys.argv[1]))
'''
out.write_text(body)
