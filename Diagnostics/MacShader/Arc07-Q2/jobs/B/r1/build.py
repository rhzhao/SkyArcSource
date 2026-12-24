"""Replay B/r1. python3 -B build.py [--check]
Runs the unmodified 228 script on the frozen Mac F and requires the exact bytes
that build 228 shipped as FB. --check compares files instead of writing."""
import sys, hashlib, difflib, json
from pathlib import Path
sys.dont_write_bytecode = True
H = Path(__file__).resolve().parent
F = Path("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/work/lab5-fc/graphics/src/apple/bench219/F")
sha = lambda b: hashlib.sha256(b).hexdigest()
SCRIPT = "4575944a9d0be63895c99cd3d4980300850096a17d3fc2a6dd73a952cc424cd9"
LIB = {"daylight": ("d9148967f64ce605b3cbac2dcfeda91934b2ad2a6ac4b8209141c321d0a47378",
                    "9edd7c7c78e0c52658c0f7388ca72210ef221c12751e10476f34bb298b3ac021"),
       "clear_dusk": ("01fbce1ec3ab591e1ca28dbb06c6e46411f6638687c8a4c2bae5d0ae5bff2fdc",
                      "63b57bff7701cc32c91e5f03b68bb4c1ad8deda8a4e4c33282bb493dee4fd24b")}
NULL = "\n// B/r1 switch null control: F text, separate library and PSO, same route as FB.\n"
assert sha((H / "FB.py").read_bytes()) == SCRIPT, "FB.py is not the 228 script"
import FB
check, rep = "--check" in sys.argv, {}
def put(rel, text):
    p, b = H / rel, text.encode()
    if check: assert p.read_bytes() == b, rel
    else: p.parent.mkdir(exist_ok=True); p.write_bytes(b)
    return sha(b)
for lib, (base, want) in LIB.items():
    raw = (F / f"{lib}.metal").read_bytes(); assert sha(raw) == base, lib
    f = raw.decode(); b = FB.transform(f, lib)
    assert put(f"{lib}.metal", b) == want, lib
    d = "".join(difflib.unified_diff(f.splitlines(1), b.splitlines(1), f"F/{lib}.metal", f"FB/{lib}.metal"))
    rep[lib] = dict(F=base, FB=want, diff=put(f"{lib}.diff", d), null=put(f"null/{lib}.metal", f + NULL))
variant = {"entry": "facade_fs", "fc": None, "route": "all",
           "mixed": {"route": "uploaded_clean_merge", "selector": "route.rs:select", "otherwise": "F",
                     "input": "uploaded FacadeVertex bytes and indices, once per upload"},
           "switch_null": {"library": "null/daylight.metal", "entry": "facade_fs", "route": "same as mixed"}}
put("variant.json", json.dumps(variant, indent=1) + "\n")
put("hashes.json", json.dumps(rep, indent=1) + "\n")
print("checked" if check else "written", json.dumps(rep))
