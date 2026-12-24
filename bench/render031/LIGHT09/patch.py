"""LIGHT09 · lit dynamic-world revisions on a private copy of D/dynloop1.

apply(root): root must be a fresh `cp -c -R D/dynloop1 D/dynextraLights<tag>`.
- graphics/src/world/revision.rs: replaced by LIGHT09/src/revision.rs, only
  if the copy still holds the dynloop1 file (sha256). DYN ops are unchanged;
  Target::Beacon, Op::LitTower/Swap/BeaconsOnly/LampsOnly are opt-in.
- graphics/src/apple/dyn_world.rs: inserts LitCase + lit_revision (non-test,
  unused by the app) and the test module rebuild::light::dyn_light_rebuild.
Nothing else is touched: Scene::build, the live switch, render.rs, MSL and the
hardware-RT path stay as in dynloop1. Every check runs before any write;
anchor drift, a second apply or a master/production path raise an error.
"""
import hashlib
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
D = Path(os.environ.get("D", "/Volumes/SkyArcStorage/Diagnostics/Metal217"))
BASE = {
    "graphics/src/world/revision.rs": "962f12fb694591b26b8987bbb371c56b0432184be63555f547c19bdddef478ec",
    "graphics/src/apple/dyn_world.rs": "b9445b1c2fef15fd71f2be9e718717188d0dfcd8edf29fa04a9ab44ff10a7bce",
}
LIVE_ANCHOR = "/// Only the newest request may install, and only once.\n"
TAIL = '        assert!(failures.is_empty(), "{failures:#?}");\n    }\n}\n'


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def plan(root):
    root = Path(root).resolve()
    if root.parent != D.resolve() or not root.name.startswith("dynextraLights"):
        raise SystemExit(f"LIGHT09: refuse {root}: only {D}/dynextraLights* copies")
    for bad in ("frozen", "template", "lab", "proof", "repro", "dynloop1", "Sprint217", "Workspace"):
        if bad in root.parts:
            raise SystemExit(f"LIGHT09: refuse protected path {root}")
    for rel, digest in BASE.items():
        p = root / rel
        if not p.is_file():
            raise SystemExit(f"LIGHT09: {p} missing")
        if sha(p) != digest:
            raise SystemExit(f"LIGHT09: {rel} is not the dynloop1 file (already applied or drifted)")
    dyn = (root / "graphics/src/apple/dyn_world.rs").read_text()
    if dyn.count(LIVE_ANCHOR) != 1 or dyn.count(TAIL) != 1 or not dyn.endswith(TAIL):
        raise SystemExit("LIGHT09: dyn_world.rs anchors drifted")
    if "mod light {" in dyn or "LitCase" in dyn:
        raise SystemExit("LIGHT09: already applied")
    cases = (HERE / "src/lit_cases.rs").read_text()
    test = (HERE / "src/light_test.rs").read_text()
    dyn = dyn.replace(LIVE_ANCHOR, cases + LIVE_ANCHOR)
    dyn = dyn[: -len(TAIL)] + TAIL[: -len("}\n")] + test + "}\n"
    rev = (HERE / "src/revision.rs").read_text()
    return root, {"graphics/src/world/revision.rs": rev, "graphics/src/apple/dyn_world.rs": dyn}


def apply(root):
    root, out = plan(root)
    for rel, text in out.items():
        (root / rel).write_text(text)
    return sorted(out)


if __name__ == "__main__":
    print(apply(sys.argv[1]))
