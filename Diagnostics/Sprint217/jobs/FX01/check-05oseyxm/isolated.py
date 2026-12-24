"""Install replay and Nora for the three-aircraft Build 217 lab only."""
from pathlib import Path
from tempfile import TemporaryDirectory
import importlib.util
import sys


HERE = Path('/Volumes/SkyArcStorage/Workspace/SkyArcEngine/bench/render030')
STOCK = Path('/Volumes/SkyArcStorage/Diagnostics/Sprint217/jobs/FX01/check-05oseyxm')
APPLE = Path("graphics/src/apple")
GEOMETRY = APPLE / "geometry.rs"
SCENE = APPLE / "scene.rs"
UPLOAD = "                self.active.insert(id, g);\n"
COUNT = "                self.uploaded.0 += 1;\n                self.uploaded.1 += size;\n"
ADVANCE = "    pub fn advance(&mut self, d: &DeviceRef, tiles: &[Tile], p: Vec3, v: Vec3, settle: bool) {\n"
RESET = "        self.uploaded = (0, 0);\n"
VISIBLE = "u.atmosphere[3] > 0. && sea.peek().is_some()"


def once(text, before, after):
    if text.count(before) != 1:
        raise ValueError(f"expected one match, got {text.count(before)} for {before!r}")
    return text.replace(before, after)


def checked(root, path):
    p = root / path
    if p.resolve() != p or p.is_symlink():
        raise ValueError(f"unexpected link: {p}")
    return p


def apply_probe(name, work):
    spec = importlib.util.spec_from_file_location(name, HERE / name / "patch.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.apply(work)


def generator(native):
    src = once(native, "mod arc49;", "pub(super) mod arc49;")
    for name in ("lighting", "condensation"):
        path = f'src/apple/{name}.wgsl'
        src = once(src, f'include_str!("{path}")', f'&fs::read_to_string("{path}").unwrap()')
    return src


def instrument(scene):
    swap = '    #[cfg(all(test, target_os = "macos"))]\n    pub(super) fn swap_experiment'
    scene = once(scene, swap, '''    #[cfg(all(test, target_os = "macos"))]
    pub(super) fn exchange211(&mut self, variant: &str, p: &mut Programs) {
        let active = match variant {
            "daylight" => self.daylight.as_mut().unwrap(),
            "clear_dusk" => self.clear_dusk.as_mut().unwrap(),
            "nocturnal" => self.nocturnal.as_mut().unwrap(),
            "hardware" => &mut self.rt.as_mut().unwrap().0,
            _ => unreachable!(),
        };
        std::mem::swap(active, p);
    }
''' + swap)
    pipes = 'let pipes = self.nocturnal.as_ref().filter(|_| eligible_night).unwrap_or(pipes);'
    scene = once(scene, pipes, pipes + '''
        #[cfg(all(test, target_os = "macos"))]
        crate::apple::review::ACTIVE211.with(|x| {
            let expected = x.get();
            if !expected.is_empty() {
                assert_eq!(self.fleet.len(), 2);
                assert!(!map && !quad && !arc49 && !s.arc49 && u.seat[2] >= -5.0, "expected Arc07");
                let actual = if std::ptr::eq(&self.rt.as_ref().unwrap().0, pipes) { "hardware" }
                else if self.daylight.as_ref().is_some_and(|p| std::ptr::eq(p,pipes)) { "daylight" }
                else if self.clear_dusk.as_ref().is_some_and(|p| std::ptr::eq(p,pipes)) { "clear_dusk" }
                else if self.nocturnal.as_ref().is_some_and(|p| std::ptr::eq(p,pipes)) { "nocturnal" }
                else { "unknown" };
                assert_eq!(expected, actual);
            }
        });''')
    field = "    pub(super) sea_hidden: bool,"
    scene = once(scene, field, field + '''
    pub(super) test_clear_mirror: bool,
    pub(super) nora_dark: bool,
    pub(super) nora_planar: bool,''')
    init = "            sea_hidden: false,"
    scene = once(scene, init, init + '''
            test_clear_mirror: false,
            nora_dark: false,
            nora_planar: false,''')
    # Both telemetry consumers must observe the final decision after SEA and dark.
    return once(scene, "        if " + VISIBLE + " && !self.sea_hidden {", '''
        if self.nora_dark { self.sea_hidden = true; }
        if self.sea_hidden && self.test_clear_mirror {
            eprintln!("211 clear elided mirror");
            begin_pass(cmd, "Clear elided mirror", Some(&t.mirror), None, false).end_encoding();
        }
        self.planar_encoded = ''' + VISIBLE + ''' && !self.sea_hidden;
        self.nora_planar = self.planar_encoded;
        if self.planar_encoded {''')


def main():
    if sys.argv[1:] != ["STREAM", "SEA"]:
        raise SystemExit("usage: python3 -B stock_integrate.py STREAM SEA")
    sys.dont_write_bytecode = True
    frozen = checked(STOCK, "frozen")
    lab = checked(STOCK, "lab")
    if not frozen.is_dir() or not lab.is_dir() or frozen.samefile(lab):
        raise ValueError("need separate stock/frozen and stock/lab trees")

    # Always start from the frozen files, including the existing Nora declaration.
    files = {p: checked(frozen, p).read_text() for p in (
        GEOMETRY, SCENE, APPLE / "route.rs", APPLE / "route/nora.rs", APPLE / "review.rs",
        Path("graphics/native_shaders.rs"), Path("graphics/Cargo.toml"),
        Path("graphics/external_aircraft.rs"), Path("graphics/src/session.rs"),
    )}
    route = files[APPLE / "route.rs"]
    if route.count("mod nora;") != 1 or route.count('#[path = "route/nora.rs"]') != 1:
        raise ValueError("expected the single stock Nora route module")
    cargo = Path("graphics/Cargo.toml")
    files[cargo] = once(files[cargo], '"wgsl-in","spv-out"', '"wgsl-in","spv-out","msl-out"')
    files[Path("graphics/generate211.rs")] = generator(files[Path("graphics/native_shaders.rs")])
    review = APPLE / "review.rs"
    if "generate211" in files[review] or "bench/render025/" in files[review]:
        raise ValueError("frozen review already instrumented")
    files[review] += '\n#[path="../../generate211.rs"] mod generate211;\n'
    for name in ("replay.rs", "nora.rs"):
        rel = Path("bench/render025") / name
        files[rel] = (HERE / name).read_text()
        files[review] += f'include!("../../../{rel}");\n'

    # Temporarily expose the old anchors to both unchanged probes. Restore the
    # upload counters unconditionally, even with SKYARC_STREAM211 unset.
    geometry = once(files[GEOMETRY], UPLOAD + COUNT, UPLOAD)
    files[GEOMETRY] = once(geometry, ADVANCE + RESET, ADVANCE)
    planar = "        self.planar_encoded = " + VISIBLE + ";\n        if self.planar_encoded {"
    files[SCENE] = once(files[SCENE], planar, "        if " + VISIBLE + " {")
    targets = {p: checked(lab, p) for p in files}
    # Stage under lab. No live files are opened for writing, even if a lab
    # was populated using hard links. Fail before publishing on anchor drift.
    with TemporaryDirectory(prefix=".stock-", dir=lab) as tmp:
        work = Path(tmp)
        for p, text in files.items():
            (work / p).parent.mkdir(parents=True, exist_ok=True)
            (work / p).write_text(text)
        apply_probe("STREAM", work)
        apply_probe("SEA", work)
        geometry = once((work / GEOMETRY).read_text(), UPLOAD, UPLOAD + COUNT)
        (work / GEOMETRY).write_text(once(geometry, ADVANCE, ADVANCE + RESET))
        (work / SCENE).write_text(instrument((work / SCENE).read_text()))
        for dst in targets.values():
            dst.parent.mkdir(parents=True, exist_ok=True)
        for p, dst in targets.items():
            (work / p).replace(dst)


if __name__ == "__main__":
    main()
