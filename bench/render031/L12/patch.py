"""L12 · owned street lamps on a real building, on a private copy of D/dynextraLights09.

apply(root): root must be a fresh `cp -c -R D/dynextraLights09 D/dynextraLights<tag>`
(never dynextraLights09 itself). Every check runs before any write; base drift,
a second apply, the source copy or a master/production path raise an error.

- graphics/src/world/revision.rs  <- L12/src/revision.rs (full file, sha-checked base)
  Target::Lit, Op::Relight, Op::SwapOr (proof + chain substitute), frontage lamp
  ownership, expected BLAS census per cut. LIGHT09/DYN ops behave as before.
- graphics/src/apple/dyn_world.rs <- L12/src/dyn_world.rs (full file, sha-checked base)
  LampCase + lamp_revision (non-test, unused by the app), LRun generalised to any
  shot list (LIGHT09 behaviour unchanged), new test light::dyn_lamp_rebuild.
- graphics/src/apple/scene.rs: build_world passes the held district pages to
  resolve_with (read only). Scene::build (no revision) is untouched.
- graphics/src/apple/trace.rs: test-only (cfg(all(test, target_os = "macos")))
  census of the building trace set by 64 m cell, open classes and cap.
Nothing else is touched: render.rs, MSL, the hardware-RT path and quality stay as
in dynextraLights09.
"""
import hashlib
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
D = Path(os.environ.get("D", "/Volumes/SkyArcStorage/Diagnostics/Metal217"))
SOURCE = "dynextraLights09"
BASE = {
    "graphics/src/world/revision.rs": "6ed7aa2be55660f8e37a9afefe3a464362b338f5f37da8d38b63bd58f02fa188",
    "graphics/src/apple/dyn_world.rs": "f544d789f427037a240c843e1ea2c3f538b2225e25bcbd56c4a1c0657277eacb",
    "graphics/src/apple/scene.rs": "2b049d51a858ca81b092fb5995742c903f43ec7dcbcbfccd7e4b1b4a9fb1eedc",
    "graphics/src/apple/trace.rs": "998211a662ea7fc7840a2c35ce052c98694ef8e7537d3f3b74f25b81dd3218cc",
}
FULL = {
    "graphics/src/world/revision.rs": "src/revision.rs",
    "graphics/src/apple/dyn_world.rs": "src/dyn_world.rs",
}
SCENE = [
    (
        "                let mut plan = rev.resolve(&city)?;\n",
        "                // L12: the held pages let a Lit target read face materials.\n"
        "                let mut plan = rev.resolve_with(&city, &held)?;\n",
    ),
]
TRACE = [
    (
        "    jets: Vec<Vehicle>,\n    drone: Vehicle,\n}\n\nstruct Vehicle {\n",
        "    jets: Vec<Vehicle>,\n    drone: Vehicle,\n"
        "    // L12 (Metal217 offscreen test): building trace set by 64 m cell, the\n"
        "    // classes still open after the budget, and the device cap.\n"
        "    #[cfg(all(test, target_os = \"macos\"))]\n"
        "    pub(super) census: Vec<u32>,\n"
        "    #[cfg(all(test, target_os = \"macos\"))]\n"
        "    pub(super) open: usize,\n"
        "    #[cfg(all(test, target_os = \"macos\"))]\n"
        "    pub(super) cap: usize,\n"
        "}\n\nstruct Vehicle {\n",
    ),
    (
        "        // Build the largest AS before any other structures are resident.\n",
        "        // L12: census of exactly the soup that goes into the BLAS.\n"
        "        #[cfg(all(test, target_os = \"macos\"))]\n"
        "        let census = {\n"
        "            let side = crate::world::revision::CENSUS_SIDE;\n"
        "            let mut cells = vec![0u32; side * side];\n"
        "            for store in &self.classes {\n"
        "                for t in store.points.chunks_exact(3) {\n"
        "                    let c = crate::world::revision::census_cell(Vec3::from(t[0]), Vec3::from(t[1]), Vec3::from(t[2]));\n"
        "                    cells[c as usize] += 1;\n"
        "                }\n"
        "            }\n"
        "            cells\n"
        "        };\n"
        "        #[cfg(all(test, target_os = \"macos\"))]\n"
        "        let (open, cap) = (self.open, self.cap);\n"
        "        // Build the largest AS before any other structures are resident.\n",
    ),
    (
        "        Ok(Trace {\n            rays,\n            terrain,\n            surfaces,\n            jets,\n            drone,\n        })\n",
        "        Ok(Trace {\n            rays,\n            terrain,\n            surfaces,\n            jets,\n            drone,\n"
        "            #[cfg(all(test, target_os = \"macos\"))]\n"
        "            census,\n"
        "            #[cfg(all(test, target_os = \"macos\"))]\n"
        "            open,\n"
        "            #[cfg(all(test, target_os = \"macos\"))]\n"
        "            cap,\n"
        "        })\n",
    ),
]
MARK = "L12 (Metal217 offscreen test)"


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def anchored(text: str, edits, name: str) -> str:
    for old, new in edits:
        if text.count(old) != 1:
            raise SystemExit(f"L12: {name} anchor drifted ({text.count(old)} matches): {old.splitlines()[0]!r}")
        text = text.replace(old, new)
    return text


def plan(root):
    root = Path(root).resolve()
    if root.parent != D.resolve() or not root.name.startswith("dynextraLights"):
        raise SystemExit(f"L12: refuse {root}: only {D}/dynextraLights* copies")
    if root.name == SOURCE:
        raise SystemExit(f"L12: refuse {root}: the {SOURCE} source copy stays as it is")
    for bad in ("frozen", "template", "lab", "proof", "repro", "dynloop1", "Sprint217", "Workspace"):
        if bad in root.parts:
            raise SystemExit(f"L12: refuse protected path {root}")
    for rel, digest in BASE.items():
        p = root / rel
        if not p.is_file():
            raise SystemExit(f"L12: {p} missing")
        if sha(p) != digest:
            raise SystemExit(f"L12: {rel} is not the {SOURCE} file (already applied or drifted)")
    out = {rel: (HERE / src).read_text() for rel, src in FULL.items()}
    scene = (root / "graphics/src/apple/scene.rs").read_text()
    trace = (root / "graphics/src/apple/trace.rs").read_text()
    if "resolve_with" in scene or MARK in trace:
        raise SystemExit("L12: already applied")
    out["graphics/src/apple/scene.rs"] = anchored(scene, SCENE, "scene.rs")
    out["graphics/src/apple/trace.rs"] = anchored(trace, TRACE, "trace.rs")
    for rel, text in out.items():
        if text.count("{") != text.count("}"):
            raise SystemExit(f"L12: {rel} braces unbalanced after patch")
    return root, out


def apply(root):
    root, out = plan(root)
    for rel, text in out.items():
        (root / rel).write_text(text)
    return sorted(out)


if __name__ == "__main__":
    print(apply(sys.argv[1]))
