"""C03 R3links · `--dynamic219` wiring for a separate 220 diagnostic clone.

    apply(root, c05=None, c01=None) -> list[str]
    revert(root, c05=None) -> list[str]
    fingerprint() -> str

`root` is a private clone strictly below D/work, never D/work/app itself,
of either the frozen 220 source (D/packages/dev220a/proof/src) or a 221-line
tree that carries the C03 R3 static mainline. apply():
  1. checks root's scene.rs / mod.rs / trace.rs are 220 byte for byte, or
     carry the C03 R3 markers (221);
  2. checks the C05 and C01 deliveries exist and expose what C03 calls;
  3. runs C05 patch.apply(root) + apply_hooks(root) (world.rs, kovik.rs);
  4. copies C01 dyn219_evidence.rs to graphics/src/apple/;
  5. adds C03's graphics/src/apple/dyn219.rs and the call sites in mod.rs,
     scene.rs and trace.rs.
Any failure after step 3 reverts C05's hooks. The C03 static mainline (R2/R3)
is not touched. Without --dynamic219 the app runs the 220 path. No
top-level side effects; no bytecode is written.
"""
from __future__ import annotations

import hashlib
import importlib.util
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
D = HERE.parents[3]  # .../R02
APP = D / "work" / "app"  # never patched in place (held 220, now the 221 line)
PROOF = D / "packages/dev220a/proof/src"  # immutable 220 reference
# A 221-line tree carries C03 R3 (static mainline); accepted when all of these hold.
C03_R3 = {"graphics/src/apple/scene.rs": ["super::lab218::digest_begin();", "super::lab218::digest_mesh(1, &m);"],
          "graphics/src/apple/lab218.rs": ["pub(super) const SEAL_VERSION: u32 = 2;"]}
C05_DIR = D / "jobs/CORE/R3/C05/dynamic"
C01_DIR = D / "jobs/CORE/R3/C01/dynamic"
GLUE = "graphics/src/apple/dyn219.rs"
EVID = "graphics/src/apple/dyn219_evidence.rs"
BASE_FILES = ["graphics/src/apple/scene.rs", "graphics/src/apple/mod.rs", "graphics/src/apple/trace.rs"]

# Names C03 calls; a delivery without them is refused instead of guessed.
NEED_C05 = ["pub enum Mode", "pub fn parse(args: &[String]) -> (Option<Mode>, Option<String>)",
            "pub fn arm(mode: Mode)", "pub fn with<R>", "pub fn disarm() -> Option<Dyn219>",
            "pub fn views(&self) -> Vec<View>", "pub fn finish(&mut self) -> Report",
            "pub fn ignored_line(why: &str) -> String", "pub const BOX: [f32; 6]", "pub const MARGIN: f32",
            "pub struct Report", "pub ok: bool", "pub lines: Vec<String>"]
NEED_C01 = ["pub struct Collector", "pub struct Region", "pub enum Channel",
            "pub fn new(edit: &str, build: u32, regions: &[Region]) -> Result<Self, String>",
            "pub fn triangles(", "pub fn soup(&mut self, ch: Channel, name: &str, pos: &[[f32; 3]], class: Option<&[u8]>)",
            "pub fn table(&mut self, ch: Channel, name: &str, bytes: &[u8], row: usize)",
            "pub fn gpu(&mut self, ch: Channel, name: &str, what: &str, bytes: u64, dims: [u32; 2])",
            "pub fn view(&mut self, name: &str, floats: &[f32])",
            "pub fn stream(&mut self, active: &[(u32, u64)], pending: bool, uploaded: (u32, u64))",
            "pub fn unavailable(&mut self, ch: Channel, name: &str, why: &str)",
            "pub fn lines(&self) -> Vec<String>"]

TAG = "// DYN219 (C03 R3links, diagnostic only)"


def _edits() -> list[tuple[str, str, str]]:
    return [
        ("graphics/src/apple/mod.rs", "mod lab218;\n",
         f"mod lab218;\n{TAG}\nmod dyn219;\nmod dyn219_evidence;\n"),
        ("graphics/src/apple/mod.rs", "        lab218::init(&args, trial.is_some());\n",
         "        lab218::init(&args, trial.is_some());\n        dyn219::init(&args, trial.is_some()); " + TAG + "\n"),
        ("graphics/src/apple/mod.rs", "                if t.finished(now) {\n",
         "                if t.finished(now) {\n                    dyn219::seal(\"trial finished\"); " + TAG + "\n"),
        ("graphics/src/apple/scene.rs", '        super::lab218::mark("scene_build_start", "");\n',
         '        super::lab218::mark("scene_build_start", "");\n        super::dyn219::begin_build(); ' + TAG + "\n"),
        ("graphics/src/apple/scene.rs",
         "        world::kovik::districts(&mut city, |m| {\n",
         "        world::kovik::districts(&mut city, |m| {\n            super::dyn219::page(&m); " + TAG + "\n"),
        ("graphics/src/apple/scene.rs", "            pages.push(Geometry::district(d, m));\n        });\n",
         "            pages.push(Geometry::district(d, m));\n        });\n        super::dyn219::after_districts(); " + TAG + "\n"),
        ("graphics/src/apple/scene.rs", "        let beacons = buffer(d, bytemuck::cast_slice(&city.lights));\n",
         "        super::dyn219::city(&city); " + TAG + "\n        let beacons = buffer(d, bytemuck::cast_slice(&city.lights));\n"),
        ("graphics/src/apple/scene.rs", "        let (terrain, heights) = world::terrain_for(bake);\n",
         "        let (terrain, heights) = world::terrain_for(bake);\n        super::dyn219::terrain(&terrain); " + TAG + "\n"),
        ("graphics/src/apple/scene.rs", "        // 219 (C03): frozen scene resource fingerprint, read back by trials.\n",
         "        super::dyn219::built(rt.as_ref().map(|(_, t)| t.triangles() as u64)); " + TAG + "\n"
         "        // 219 (C03): frozen scene resource fingerprint, read back by trials.\n"),
        ("graphics/src/apple/scene.rs", "        let (focus, drift) = v.pose.streaming_focus(v.camera, v.eye);\n",
         "        if super::dyn219::on() { " + TAG + "\n"
         "            let active: Vec<(u32, u64)> = self.stream.active.iter().map(|(k, g)| (*k as u32, g.v.length())).collect();\n"
         "            super::dyn219::frame(&v.vp.to_cols_array(), v.eye.to_array(), &active, self.stream.pending(), self.stream.uploaded);\n"
         "        }\n"
         "        let (focus, drift) = v.pose.streaming_focus(v.camera, v.eye);\n"),
        ("graphics/src/apple/scene.rs", "        let inputs = Inputs::new(d, heights, &ridge, &blocks)?;\n",
         "        super::dyn219::blocks(&blocks); " + TAG + "\n        let inputs = Inputs::new(d, heights, &ridge, &blocks)?;\n"),
        ("graphics/src/apple/trace.rs", "        let levels = self.classes.each_ref().map(Store::len);\n",
         "        let levels = self.classes.each_ref().map(Store::len);\n"
         "        super::dyn219::blas(&self.classes.each_ref().map(|c| (&c.points[..], &c.surfaces[..])), &self.terrain, &self.indices); " + TAG + "\n"),
    ]


def _read(p: pathlib.Path) -> str:
    return p.read_text(encoding="utf-8")


def _sha(p: pathlib.Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def _load(path: pathlib.Path, name: str):
    old = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        spec = importlib.util.spec_from_file_location(name, path)
        if spec is None or spec.loader is None:
            raise RuntimeError(f"cannot load {path}")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod
    finally:
        sys.dont_write_bytecode = old


def _guard(root: pathlib.Path) -> pathlib.Path:
    work = D / "work"
    r = pathlib.Path(root).absolute()
    if r.resolve() != r or work not in r.parents:
        raise RuntimeError(f"{root}: expected a non-linked clone below {work}")
    if r == APP.absolute():
        raise RuntimeError("refusing D/work/app (frozen 220); clone it first")
    return r


def _plan(root: pathlib.Path, forward: bool) -> dict[pathlib.Path, str]:
    files: dict[pathlib.Path, str] = {}
    for rel, old, new in _edits():
        p = root / rel
        if p not in files:
            if p.is_symlink() or (p.exists() and p.stat().st_nlink != 1):
                raise RuntimeError(f"{rel}: not a private clone file")
            files[p] = _read(p)
        a, b = (old, new) if forward else (new, old)
        n = files[p].count(a)
        if n != 1:
            raise RuntimeError(f"{rel}: expected 1 match, found {n}: {a[:60]!r}")
        files[p] = files[p].replace(a, b, 1)
    return files


def _base(root: pathlib.Path) -> str:
    """'220' (byte-equal to the 220 proof source) or '221/C03-R3' (the C03
    R3 static mainline present); anything else is refused."""
    if all(_sha(root / rel) == _sha(PROOF / rel) for rel in BASE_FILES):
        return "220 (dev220a proof)"
    if all(all(m in _read(root / rel) for m in ms) for rel, ms in C03_R3.items()):
        return "221 line (C03 R3 static mainline present)"
    raise RuntimeError("root is neither the 220 proof source nor a C03-R3 (221) tree")


def _deliveries(c05: pathlib.Path, c01: pathlib.Path) -> list[str]:
    src5, pat5, src1 = c05 / "dyn219.rs", c05 / "patch.py", c01 / "dyn219_evidence.rs"
    for p in (src5, pat5, src1):
        if not p.is_file():
            raise RuntimeError(f"missing delivery {p}")
    t5, t1 = _read(src5), _read(src1)
    miss = [n for n in NEED_C05 if n not in t5] + [n for n in NEED_C01 if n not in t1]
    if miss:
        raise RuntimeError(f"delivery interface differs from C03 wiring: {miss}")
    return [f"C05 dyn219.rs sha256={_sha(src5)}", f"C05 patch.py sha256={_sha(pat5)}",
            f"C01 dyn219_evidence.rs sha256={_sha(src1)}"]


def apply(root: pathlib.Path, c05: pathlib.Path | None = None, c01: pathlib.Path | None = None) -> list[str]:
    root = _guard(root)
    c05 = pathlib.Path(c05 or C05_DIR).resolve()
    c01 = pathlib.Path(c01 or C01_DIR).resolve()
    log0 = [f"base {_base(root)}"]
    for rel in (GLUE, EVID):
        if (root / rel).exists():
            raise RuntimeError(f"{rel} exists (already applied?)")
    log = log0 + _deliveries(c05, c01)
    _plan(root, True)  # anchors before any write
    m5 = _load(c05 / "patch.py", "c03_c05_dynamic")
    m5.apply(root)
    m5.apply_hooks(root)
    log.append("C05 apply + apply_hooks done")
    try:
        files = _plan(root, True)
        for p, t in files.items():
            p.write_text(t, encoding="utf-8")
            log.append(f"edit {p.relative_to(root)}")
        (root / EVID).write_bytes((c01 / "dyn219_evidence.rs").read_bytes())
        (root / GLUE).write_bytes((HERE / "src/dyn219.rs").read_bytes())
        log += [f"create {EVID}", f"create {GLUE}"]
    except Exception:
        for p in (root / GLUE, root / EVID):
            if p.exists():
                p.unlink()
        m5.revert(root)
        raise
    log.append(f"c03 fingerprint {fingerprint()}")
    return log


def revert(root: pathlib.Path, c05: pathlib.Path | None = None) -> list[str]:
    root = _guard(root)
    c05 = pathlib.Path(c05 or C05_DIR).resolve()
    files = _plan(root, False)
    if (root / GLUE).read_bytes() != (HERE / "src/dyn219.rs").read_bytes():
        raise RuntimeError(f"{GLUE} changed since apply, refusing")
    log = []
    for p, t in files.items():
        p.write_text(t, encoding="utf-8")
        log.append(f"revert {p.relative_to(root)}")
    for rel in (GLUE, EVID):
        (root / rel).unlink()
        log.append(f"remove {rel}")
    _load(c05 / "patch.py", "c03_c05_dynamic").revert(root)
    log.append("C05 revert done")
    return log


def fingerprint() -> str:
    h = hashlib.sha256()
    for p in sorted([HERE / "patch.py", *(HERE / "src").rglob("*")]):
        if p.is_file():
            h.update(p.relative_to(HERE).as_posix().encode() + b"\0" + p.read_bytes())
    return h.hexdigest()


if __name__ == "__main__":
    sys.dont_write_bytecode = True
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "apply" and len(sys.argv) == 3:
        print("\n".join(apply(pathlib.Path(sys.argv[2]))))
    elif cmd == "revert" and len(sys.argv) == 3:
        print("\n".join(revert(pathlib.Path(sys.argv[2]))))
    elif cmd == "fingerprint":
        print(fingerprint())
    else:
        print("usage: patch.py apply ROOT | revert ROOT | fingerprint", file=sys.stderr)
        sys.exit(2)
