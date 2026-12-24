"""C03 R4dynB · 222 dynamic diagnostic package wiring (replaces R4dyn; R4dyn unchanged).

    apply(root, c05=None, c01=None) -> list[str]
    revert(root, c05=None) -> list[str]
    fingerprint() -> str

`root` is a private, repeatable clone of D/packages/dev221c/proof/src (the
installed 221) strictly below D/work, never D/work/app and never the
package itself. apply():
  1. checks root's scene.rs / mod.rs / trace.rs / trial.rs equal 221c;
  2. checks the C05 and C01 R4dyn deliveries expose what C03 calls;
  3. copies C05 dyn219.rs to graphics/src/world/ and runs the C05
     patch.py apply_hooks(root) (world.rs `mod dyn219;`, kovik.rs record,
     packet-end, shell, lamp hooks and prescan);
  4. copies C01 dyn219_evidence.rs to graphics/src/apple/;
  5. adds C03's graphics/src/apple/dyn219.rs and the call sites in mod.rs,
     scene.rs, trace.rs and trial.rs (six DYN shots, photos only).
Any failure after step 3 restores everything. Without `--duo photos
--dynamic219 <mode>` the 221 paths run unchanged: ordinary photos, Nora,
meter, map, timing and image numbers are untouched. Never touches D/work/app,
the package or any shared source. No top-level side effects, no bytecode.
"""
from __future__ import annotations

import hashlib
import importlib.util
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
D = HERE.parents[3]  # .../R02
APP = D / "work" / "app"
PROOF = D / "packages/dev221c/proof/src"
C05_DIR = D / "jobs/CORE/R4dyn/C05/dynamic"
C01_DIRS = [D / "jobs/CORE/R4dyn/C01/dynamic", D / "jobs/CORE/R4dyn/C01"]
GLUE = "graphics/src/apple/dyn219.rs"
EVID = "graphics/src/apple/dyn219_evidence.rs"
WORLD_SRC = "graphics/src/world/dyn219.rs"
BASE_FILES = ["graphics/src/apple/scene.rs", "graphics/src/apple/mod.rs",
              "graphics/src/apple/trace.rs", "graphics/src/apple/trial.rs"]
TAG = "// DYN219 (C03 R4dynB, diagnostic only)"

NEED_C05 = ["Redo", "pub fn parse(args: &[String]) -> (Option<Mode>, Option<String>)",
            "pub fn arm(mode: Mode)", "pub fn with<R>", "pub fn disarm() -> Option<Dyn219>",
            "pub fn views(&self) -> Vec<View>", "pub fn regions(&self) -> Vec<(&'static str, [f32; 3], [f32; 3])>",
            "pub fn expectations(&self) -> Vec<(&'static str, i64)>", "pub fn finish(&mut self) -> Report",
            "pub fn ignored_line(why: &str) -> String", "pub const BOX: [f32; 6]",
            "pub struct View", "pub name: &'static str", "pub label: &'static str", "pub eye: [f32; 3]", "pub target: [f32; 3]"]
NEED_C01 = ["pub struct Collector", "pub struct Region", "pub enum Channel", "pub enum Obs", "pub struct Shot<'a>",
            "pub fn new(edit: &str, build: u32, regions: &[Region]) -> Result<Self, String>",
            "pub fn triangles(", "pub fn soup(", "pub fn table(", "pub fn gpu(", "pub fn view(",
            "pub fn unavailable(", "pub fn expect(", "pub fn shot(&mut self, shot: &Shot)",
            "pub fn lines(&self) -> Vec<String>"]


def _edits() -> list[tuple[str, str, str]]:
    S, M, T, R = ("graphics/src/apple/scene.rs", "graphics/src/apple/mod.rs",
                  "graphics/src/apple/trace.rs", "graphics/src/apple/trial.rs")
    return [
        # mod.rs: modules, decision next to lab218::init, seal at trial end.
        (M, "mod lab218;\n", f"mod lab218;\n{TAG}\nmod dyn219;\nmod dyn219_evidence;\n"),
        (M, "        lab218::init(&args, trial.is_some());\n",
         f"        lab218::init(&args, trial.is_some());\n        dyn219::init(&args, trial.is_some()); {TAG}\n"),
        (M, "                if t.finished(now) {\n",
         f"                if t.finished(now) {{\n                    dyn219::seal(\"trial finished\"); {TAG}\n"),
        # scene.rs: build-time collection at the real upload sites.
        (S, '        super::lab218::mark("scene_build_start", "");\n',
         f'        super::lab218::mark("scene_build_start", "");\n        super::dyn219::begin_build(); {TAG}\n'),
        (S, "        world::kovik::districts(&mut city, |m| {\n",
         f"        world::kovik::districts(&mut city, |m| {{\n            super::dyn219::page(&m); {TAG}\n"),
        (S, "            pages.push(Geometry::district(d, m));\n        });\n",
         f"            pages.push(Geometry::district(d, m));\n        }});\n        super::dyn219::after_districts(); {TAG}\n"),
        (S, "        let beacons = buffer(d, bytemuck::cast_slice(&city.lights));\n",
         f"        super::dyn219::city(&city); {TAG}\n        let beacons = buffer(d, bytemuck::cast_slice(&city.lights));\n"),
        (S, "        let (terrain, heights) = world::terrain_for(bake);\n",
         f"        let (terrain, heights) = world::terrain_for(bake);\n        super::dyn219::terrain(&terrain); {TAG}\n"),
        (S, "        let inputs = Inputs::new(d, heights, &ridge, &blocks)?;\n",
         f"        super::dyn219::blocks(&blocks); {TAG}\n        let inputs = Inputs::new(d, heights, &ridge, &blocks)?;\n"),
        (S, "        // 219 (C03): frozen scene resource fingerprint, read back by trials.\n",
         f"        super::dyn219::built(rt.as_ref().map(|(_, t)| t.triangles() as u64)); {TAG}\n"
         "        // 219 (C03): frozen scene resource fingerprint, read back by trials.\n"),
        # scene.rs: per-frame uniform block and pass states (only when on).
        (S, "        if hardware.is_none() && direct && self.cell != Some(cell) {\n",
         f"        let dyn219_drawn = super::dyn219::on() && hardware.is_none() && direct && self.cell != Some(cell); {TAG}\n"
         "        if hardware.is_none() && direct && self.cell != Some(cell) {\n"),
        (S, "        self.planar_encoded = u.atmosphere[3] > 0. && sea.peek().is_some() && !self.experiment218.hidden_sea;\n",
         "        self.planar_encoded = u.atmosphere[3] > 0. && sea.peek().is_some() && !self.experiment218.hidden_sea;\n"
         f"        if super::dyn219::on() {{ {TAG}\n"
         "            super::dyn219::frame_state(bytemuck::cast_slice(std::slice::from_ref(&u)), self.planar_encoded,\n"
         "                hardware.is_some(), direct, self.cell == Some(cell), dyn219_drawn, self.leaves.is_some(), !map && direct);\n"
         "        }\n"),
        (S, '            if self.leaves.as_ref() != Some(&key) {\n                let e = pass("Foliage sunlight", None, Some(&self.foliage));\n',
         '            if self.leaves.as_ref() != Some(&key) {\n'
         f'                super::dyn219::foliage_drawn(); {TAG}\n'
         '                let e = pass("Foliage sunlight", None, Some(&self.foliage));\n'),
        (S, "        if let Some((batch, n)) = traffic.filter(|_| night) {\n",
         f"        if super::dyn219::on() {{ {TAG} the exact tests of the three draw branches below\n"
         "            super::dyn219::lights(traffic.as_ref().filter(|_| night).map(|(_, n)| *n as u64),\n"
         "                self.avenues.as_ref().map(|a| a.length() / 44), self.beacons.as_ref().map(|b| b.length() / 16));\n"
         "        }\n"
         "        if let Some((batch, n)) = traffic.filter(|_| night) {\n"),
        # trace.rs: exact BLAS build input.
        (T, "        let levels = self.classes.each_ref().map(Store::len);\n",
         "        let levels = self.classes.each_ref().map(Store::len);\n"
         f"        super::dyn219::blas(&self.classes.each_ref().map(|c| (&c.points[..], &c.surfaces[..])), &self.terrain, &self.indices); {TAG}\n"),
        # trial.rs: six DYN shots for `--duo photos --dynamic219` only.
        (R, "        if nora.is_some() { order = vec![0]; }\n",
         f"        if let Some(o) = super::dyn219::photo_order(args, mode, LEGS.len(), |i| route::at(i, LEGS[i].photo).p.to_array()) {{ {TAG}\n"
         "            order = o;\n        }\n"
         "        if nora.is_some() { order = vec![0]; }\n"),
        (R, "            let id = route::number(self.period as usize, i);\n",
         "            let id = super::dyn219::shot_id(self.cursor) // DYN219 (C03 R4dynB, diagnostic only): ids 01..06\n"
         "                .unwrap_or_else(|| route::number(self.period as usize, i));\n"),
        (R, '        let path = PathBuf::from(std::env::var_os("HOME")?)\n',
         f"        let dyn219 = super::dyn219::photos_requested(args, mode); {TAG}\n"
         '        if dyn219 && arg("--run") != Some(label) {\n'
         '            eprintln!("Duo save error --dynamic219 needs an explicit valid --run");\n'
         "            return None;\n        }\n"
         '        let path = PathBuf::from(std::env::var_os("HOME")?)\n'),
        (R, "        if gp219 || nora.is_some() {\n            if let Err(e) = fs::create_dir_all(path.parent()?).and_then(|_|fs::create_dir(&path)) {\n",
         f"        if gp219 || nora.is_some() || dyn219 {{ {TAG} exclusive run directory\n"
         "            if let Err(e) = fs::create_dir_all(path.parent()?).and_then(|_|fs::create_dir(&path)) {\n"),
        (R, "        use glam::{Mat4, Vec2, Vec3};\n",
         "        use glam::{Mat4, Vec2, Vec3};\n"
         f"        if let Some(c) = super::dyn219::camera(self.cursor, sample.p, aspect) {{ {TAG}\n"
         "            return c;\n        }\n"),
        (R, "            self.picture = Some(read);\n",
         "            self.picture = Some(read);\n"
         f"            super::dyn219::photo_frame(self.cursor, self.frames.len(), &v.vp, v.eye, v.pose.p, v.camera, {TAG}\n"
         "                v.period, v.quality, v.rays, fx, self.sample218.library);\n"),
        (R, "        let cold = self.nora.is_none() && self.cursor == 0 && self.cold_photo.is_none();\n",
         "        let cold = self.nora.is_none() && self.cursor == 0 && self.cold_photo.is_none()\n"
         f"            && !super::dyn219::on(); {TAG} DYN shots skip the cold re-shoot\n"),
        (R, '        } else {\n            dir.join(format!("{:02}.png",self.id))\n        };\n',
         f'        }} else if let Some(p) = super::dyn219::photo_path(&dir, self.cursor)? {{ {TAG}\n'
         '            p\n'
         '        } else {\n            dir.join(format!("{:02}.png",self.id))\n        };\n'),
        (R, "        buffer219.flush()?;\n",
         f"        buffer219.flush()?;\n        super::dyn219::photo_written(self.cursor, &dest); {TAG}\n"),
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
    if r == APP.absolute() or PROOF.absolute() in [r, *r.parents]:
        raise RuntimeError("refusing D/work/app or the 221c package; clone it first")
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


def _c01_file(c01) -> pathlib.Path:
    for d in ([pathlib.Path(c01)] if c01 else C01_DIRS):
        f = pathlib.Path(d) / "dyn219_evidence.rs"
        if f.is_file():
            return f.resolve()
    raise RuntimeError("missing C01 R4dyn dyn219_evidence.rs")


def _c05_patch(c05: pathlib.Path) -> pathlib.Path:
    p = c05 / "patch.py"
    if not p.is_file():
        raise RuntimeError(f"missing C05 R4dyn patch.py in {c05} (apply_hooks for world.rs/kovik.rs)")
    return p


def _deliveries(c05: pathlib.Path, c01f: pathlib.Path) -> list[str]:
    src5 = c05 / "dyn219.rs"
    if not src5.is_file():
        raise RuntimeError(f"missing {src5}")
    t5, t1 = _read(src5), _read(c01f)
    miss = [n for n in NEED_C05 if n not in t5] + [n for n in NEED_C01 if n not in t1]
    if miss:
        raise RuntimeError(f"delivery interface differs from C03 wiring: {miss}")
    return [f"C05 {src5} sha256={_sha(src5)}", f"C05 {_c05_patch(c05)} sha256={_sha(_c05_patch(c05))}",
            f"C01 {c01f} sha256={_sha(c01f)}"]


def apply(root: pathlib.Path, c05=None, c01=None) -> list[str]:
    root = _guard(root)
    c05 = pathlib.Path(c05 or C05_DIR).resolve()
    c01f = _c01_file(c01)
    for rel in BASE_FILES:
        if _sha(root / rel) != _sha(PROOF / rel):
            raise RuntimeError(f"{rel} is not the dev221c file")
    for rel in (GLUE, EVID, WORLD_SRC):
        if (root / rel).exists():
            raise RuntimeError(f"{rel} exists (already applied?)")
    log = ["base dev221c proof"] + _deliveries(c05, c01f)
    _plan(root, True)  # every anchor before any write
    m5 = _load(_c05_patch(c05), "c03_c05_r4dyn")
    (root / WORLD_SRC).write_bytes((c05 / "dyn219.rs").read_bytes())
    try:
        m5.apply_hooks(root)
        log.append("C05 dyn219.rs copied, apply_hooks done")
        files = _plan(root, True)
        for p, t in files.items():
            p.write_text(t, encoding="utf-8")
            log.append(f"edit {p.relative_to(root)}")
        (root / EVID).write_bytes(c01f.read_bytes())
        (root / GLUE).write_bytes((HERE / "src/dyn219.rs").read_bytes())
        log += [f"create {EVID}", f"create {GLUE}"]
    except Exception:
        for rel in (GLUE, EVID):
            if (root / rel).exists():
                (root / rel).unlink()
        try:
            m5.revert(root)
        finally:
            if (root / WORLD_SRC).exists():
                (root / WORLD_SRC).unlink()
        raise
    log.append(f"c03 fingerprint {fingerprint()}")
    return log


def revert(root: pathlib.Path, c05=None) -> list[str]:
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
    _load(_c05_patch(c05), "c03_c05_r4dyn").revert(root)
    if (root / WORLD_SRC).exists():
        (root / WORLD_SRC).unlink()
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
