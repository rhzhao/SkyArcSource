"""R6 offline diagnostics only, ordered after I2/I1 and before C03. No filesystem effects on import."""
from __future__ import annotations

import hashlib
import os
import tempfile
from pathlib import Path

D = Path("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02")
APPLE = Path("graphics/src/apple")
CORE = APPLE / "v219.rs"
CUTTER = APPLE / "c04b219.rs"
MODULES = (CORE, CUTTER)
GEOM = APPLE / "geometry.rs"
SCENE = APPLE / "scene.rs"
RENDER = APPLE / "render.rs"
# These are the unchanged inputs of the V1 step in the contracted ordering.
INPUTS = {
    RENDER: "0b7255fa869ecfae01d9d0e8aa4b10f0c3a34d09b927949d0a5c24beb9c27479",
    Path("crates/sky-world/src/kovik.rs"): "8778230393315f65e50272591ca262e506ac0178da76e3dab6deaa5cda2ad68d",
    Path("graphics/assets/atlas148/grade.f32"): "3c40e5345bd044e420cc09d62d087cc3f6be26abb7c9012a5cbfad0f8833720d",
    GEOM: "a35cba405ea09aedb8d8289af2c1ffd0b04e135e96a33b9afd56aa9230a0d886",
    SCENE: "8a3f7a177bdb756bd42ed8cdd4945bd27b75303938ca0fc7313d3ce1910004cc",
    APPLE / "frame.rs": "bae864c9ff9201cdb143940667d56686dadbd5ba570f121f704dfe75f917567d",
    APPLE / "pipeline.rs": "59694974d7aad7d2cff0b59e8124dec45a40a9947a896ca172aedefd52bcbbc1",
    Path("graphics/src/world/kovik.rs"): "cde4d77df228e95be7ed7cf68d790db2e350c4f46ab96deb013b01149290a9ff",
    Path("graphics/src/world/survey.rs"): "c1d840e5efb098e8f04807cb3cf55ac7756e40996badad0c5f2732a0bc4737e8",
    Path("graphics/src/world.rs"): "eac84cd573a81be2d6a481b6b2bb55fd4957d8f9650bf43574d062b2fea9b24c",
    Path("graphics/shaders/facade.wgsl"): "ae708257428a263bb82a2e7f65d103003d15cb76c4a03a8163a6bd35bada1067",
    Path("graphics/shaders/scene.wgsl"): "d2dbe24f5cb619be96ebd0b6208405f20aa6c7073dae9d78dda37cf3d8e82d07",
}

_FIELD = """    /// Bounds of this immutable page, allocated only for a city experiment.
    pub occ: Vec<[f32; 6]>,
"""
_BINDING = """    // Owned by the same immutable GPU upload. No detached or reusable cache.
    generation219: u64,
    witness219: Option<Buffer>,
    cuts219: Option<Box<([usize; 3], v219::Page)>>,
"""
_BUILD = """        let above_water = MirrorFlags::new(&m, facade);
        let occ = super::lab218::tile_boxes(&m.vertices, &m.indices, &m.scenery, facade);
"""
_BUILD219 = """        use super::lab218::Arm;
        let arm219 = super::lab218::arm();
        let split219 = facade && (matches!(arm219, Arm::VS | Arm::VO)
            || (matches!(arm219, Arm::V) && v219::EDGE_ENABLED));
        let generation219 = if split219 { v219::next_generation() } else { 0 };
        // Witness-only alignment repair. Main, mirror and shadows use the
        // exact same index type, buffer contents and offsets as A.
        let wide_witness219 = facade && matches!(arm219, Arm::VO) && count <= 65536
            && m.scenery.iter().any(|t| t.far.start % 2 != 0);
        let witness219 = if wide_witness219 { store(d, &m.indices).ok() } else { None };
        let above_water = MirrorFlags::new(&m, facade);
        let cuts219 = if split219 && (!wide_witness219 || witness219.is_some()) {
            v219::Page::build(&m.vertices, &m.indices, &m.scenery, generation219, count <= 65536, v219::shore)
        } else {
            None
        };
"""
_BOTH = """        let cuts219 = cuts219.map(|table| {
            let witness = witness219.as_ref().unwrap_or(&i);
            Box::new(([v.contents() as usize, i.contents() as usize, witness.contents() as usize], table))
        });
"""
_ACCESS = """    pub(super) fn cuts219(&self) -> Option<&v219::Page> {
        let (buffers, table) = self.cuts219.as_deref()?;
        (self.facade
            && *buffers == [self.v.contents() as usize, self.i.contents() as usize,
                            self.witness_indices219().1.contents() as usize]
            && self.witness_indices219().1.length() == u64::from(self.len) * u64::from(self.index_bytes219())
            && !buffers.contains(&0)
            && table.matches(&self.scenery, self.len, self.generation219, self.main_index_bytes219(),
                             [self.v.length(), self.i.length()]))
            .then_some(table)
    }

    pub(super) fn witness_indices219(&self) -> (MTLIndexType, &Buffer) {
        match &self.witness219 {
            Some(i) => (MTLIndexType::UInt32, i),
            None => (self.index_type, &self.i),
        }
    }

    #[allow(dead_code)]
    #[must_use = "a failed witness is not a zero-sample result"]
    pub(super) fn witness_draw219(&self, enc: &RenderCommandEncoderRef, ix: Range<u32>)
        -> Result<(), &'static str> {
        let (ty, buf) = self.witness_indices219();
        let offset = u64::from(ix.start) * u64::from(self.index_bytes219());
        if ix.is_empty() || ix.start % 3 != 0 || ix.end % 3 != 0
            || ix.end > self.len || offset % 4 != 0 {
            return Err("V1 invalid witness range or alignment");
        }
        let (ids, table) = self.cuts219.as_deref().ok_or("V1 missing witness page")?;
        let width = match ty { MTLIndexType::UInt16 => 2u64, MTLIndexType::UInt32 => 4u64 };
        // The caller preflights all parents once. Recheck the actual immutable
        // bindings here in O(1), including the widened short-page companion.
        if !self.facade || width != u64::from(self.index_bytes219())
            || buf.length() != width * u64::from(self.len)
            || ids.contains(&0)
            || *ids != [self.v.contents() as usize, self.i.contents() as usize, buf.contents() as usize]
            || !table.matches_upload(self.len, self.generation219, self.main_index_bytes219(),
                                     [self.v.length(), self.i.length()]) {
            return Err("V1 stale witness binding or length");
        }
        enc.set_vertex_buffer(0, Some(&self.v), 0);
        enc.draw_indexed_primitives(MTLPrimitiveType::Triangle, ix.len() as u64, ty, buf, offset);
        Ok(())
    }

    pub(super) fn index_bytes219(&self) -> u32 {
        if self.witness219.is_some() { 4 } else { self.main_index_bytes219() }
    }

    pub(super) fn main_index_bytes219(&self) -> u32 {
        match self.index_type {
            MTLIndexType::UInt16 => 2,
            MTLIndexType::UInt32 => 4,
        }
    }

    pub(super) fn generation219(&self) -> u64 {
        self.generation219
    }

    /// Invalidate before any future in-place editor writes any vertex,
    /// index or material. Only a fresh upload can enable culling again.
    #[allow(dead_code)]
    pub(super) fn invalidate219(&mut self) {
        self.generation219 = 0;
        self.cuts219 = None;
        self.witness219 = None;
    }

    /// Optional VO replay. Identical page, uniform, parent and plane tests.
    #[allow(dead_code)]
    pub(super) fn visit219(
        &self,
        page: usize,
        vp: &[f32; 16],
        origin: &[f32; 4],
        selected: impl FnMut(&Tile) -> bool,
        emit: impl FnMut(Range<u32>, v219::Record),
    ) -> bool {
        if let (Some(table), Some(view)) = (self.cuts219(), v219::View::new(vp, origin)) {
            table.visit(page, &self.scenery, Some(&view), selected, emit)
        } else {
            false
        }
    }

"""

_OLD = """        if super::lab218::arm().city() && !v.preview && !v.map && !map && v.vp.is_finite() {
            let [near,far]=super::lab218::depth_planes(v.vp);
            let p6=[clip[0],clip[1],clip[2],clip[3],near,far];
            let stats=&mut self.experiment218;
            // Count conservative candidates only. All drawing, including
            // index bundling and primitive order, uses the baseline loop.
            for m in &self.city {
                for (i,tile) in m.scenery.iter().enumerate() {
                    if !visible(&clip,tile) || !range(tile,detail) { continue; }
                    stats.batches+=1;
                    stats.selected+=tile.far.len() as u64 / 3;
                    if m.occ.len()==m.scenery.len() && super::lab218::reject(&m.occ[i],s.p,&p6) {
                        stats.rejected+=1;
                        stats.triangles+=tile.far.len() as u64 / 3;
                    }
                }
            }
        }
        for m in &self.city {
            e.set_render_pipeline_state(if m.facade { &pipes.facade } else { town });
            subset(m, e, &m.scenery, |t| visible(&clip, t) && range(t, detail));
        }
"""

_CITY = """        // V219 city begin
        use super::lab218::Arm;
        use geometry::v219::{self, Mode as CityMode};
        let mode219 = match super::lab218::arm() {
            Arm::VS => Some(CityMode::Split),
            Arm::VO => Some(CityMode::Observe),
            Arm::V => Some(CityMode::Cull),
            _ => None,
        };
        let mut edges219 = false;
        if let Some(mode) = mode219.filter(|_| measured && !v.preview && !v.map && !map) {
            let cull = mode == CityMode::Cull;
            let mut audit = v219::Frame::default();
            let plan219 = (|| {
                if cull { self.edges219.begin()?; }
                if self.city.len() != v219::PAGES { return None; }
                let view = v219::View::new(&u.vp, &u.origin)?;
                let selected = |t: &Tile| visible(&clip, t) && range(t, detail);
                let mut counts = v219::Counts::default();
                let mut generations = [0u64; v219::PAGES];
                for (page, m) in self.city.iter().enumerate() {
                    let width = m.main_index_bytes219();
                    if !v219::layout(page, m.scenery.len(), m.len, width, m.index_bytes219(), mode)
                        || m.facade != (page != 0) { return None; }
                    let generation = m.generation219();
                    if page == 0 {
                        if generation != 0 { return None; }
                        if !cull { audit.check(0, width, 0, &m.scenery, selected, None)?; }
                        continue;
                    }
                    let table = m.cuts219()?;
                    if generations[..page].contains(&generation) { return None; }
                    generations[page] = generation;
                    let c = if cull {
                        self.edges219.plan(page, table, &m.scenery, &view, selected)?
                    } else {
                        table.audit(page, &m.scenery, mode, &view, selected, &mut audit)?
                    };
                    counts.add(c)?;
                }
                let ok = if cull { self.edges219.complete(&counts) } else { audit.valid(&counts) };
                ok.then_some(counts)
            })();
            edges219 = cull && plan219.is_some();
            let counts = plan219.unwrap_or(v219::Counts { rejected: u32::MAX, ..Default::default() });
            let stats = &mut self.experiment218;
            stats.batches = counts.batches;
            stats.rejected = counts.rejected;
            stats.selected = counts.selected;
            stats.triangles = counts.triangles;
            if plan219.is_none() {
                if cull { self.edges219.reset(); }
                eprintln!("V1 plan rejected {mode:?}, original city retained, trial invalid");
            }
            if !cull && plan219.is_some() {
                self.receipt219 = Some(v219::Receipt::new(audit, counts, mode));
            }
        }
        // All pages, even the last one, must pass before the first city draw.
        // The original base survey always uses its own LOD and source buffer.
        if edges219 {
            let base = &self.city[0];
            e.set_render_pipeline_state(town);
            subset(base, e, &base.scenery, |t| visible(&clip, t) && range(t, detail));
            for (m, draws) in self.city[1..].iter().zip(self.edges219.pages()) {
                e.set_render_pipeline_state(&pipes.facade);
                for ix in draws { m.draw(e, ix.clone()); }
            }
        } else {
            for m in &self.city {
                e.set_render_pipeline_state(if m.facade { &pipes.facade } else { town });
                subset(m, e, &m.scenery, |t| visible(&clip, t) && range(t, detail));
            }
        }
        // V219 city end
"""


def _once(src: str, anchor: str, replacement: str) -> str:
    if src.count(anchor) != 1:
        raise ValueError(f"V1: missing/ambiguous anchor {anchor[:75]!r}")
    return src.replace(anchor, replacement, 1)


def transform(geometry: str, scene: str) -> tuple[str, str]:
    """Pure transform for the static acceptance harness."""
    start = "pub(super) struct Geometry {"
    geometry = _once(geometry, start, '#[path = "v219.rs"]\npub(super) mod v219;\n\n' + start)
    geometry = _once(geometry, _FIELD, _BINDING)
    geometry = _once(geometry, _BUILD, _BUILD219)
    init = "        Ok(Self {\n            v,\n            i,"
    geometry = _once(geometry, init, _BOTH + init)
    geometry = _once(geometry, "            occ,\n", "            generation219,\n            witness219,\n            cuts219,\n")
    draw = "    pub fn draw(&self, enc: &RenderCommandEncoderRef, ix: Range<u32>) {"
    geometry = _once(geometry, draw, _ACCESS + draw)
    field = "    pub(super) experiment218: super::lab218::Stats,"
    scene = _once(scene, field, field + """
    pub(super) receipt219: Option<geometry::v219::Receipt>,
    edges219: geometry::v219::Edges,""")
    init = "            experiment218: Default::default(),"
    scene = _once(scene, init, init + """
            receipt219: None,
            edges219: geometry::v219::Edges::new(matches!(super::lab218::arm(), super::lab218::Arm::V)
                && geometry::v219::EDGE_ENABLED && geometry::v219::edge_photo(std::env::args())),""")
    scene = _once(scene, _OLD, _CITY)
    for tag in ("lab218::tile_boxes(", "lab218::reject(", "arm().city()", "m.occ["):
        if tag in geometry or tag in scene:
            raise ValueError(f"V1: forbidden legacy path {tag}")
    return geometry, scene


def render_hook(src: str) -> str:
    """Move this command's summary out of Scene. No drawable means no receipt."""
    # Upload accounting is tentative until the drawable exists. Only
    # receipted VS/VO attempts touch this rollback slot.
    before = "        let s = self.surface.as_ref().unwrap();"
    src = _once(src, before, before + "\n        let mut traffic219 = None;")
    start = "                let (n, bytes) = scene.uploaded();"
    src = _once(src, start, """                if scene.receipt219.is_some() {
                    traffic219 = Some(t.nora_stats);
                }
""" + start)
    lost = "        let Some(drawable) = self.layer.next_drawable() else {"
    src = _once(src, lost, lost + """
            if let (Some(previous), Some(t)) = (traffic219, trial.as_mut()) {
                t.nora_stats = previous;
            }""")
    anchor = "        let fx =\n            s.fx.as_ref()"
    src = _once(src, anchor, """        // V1-219: ownership ends with this command, including early returns.
        let receipt219 = self.scene.as_mut().and_then(|scene| {
            // Includes V, which never creates a receipt, and drawable loss.
            // I2 also exports this sentinel in route218.csv on submission.
            if scene.experiment218.rejected == u32::MAX {
                if let Some(t) = trial.as_mut() { t.interrupt(); }
            }
            scene.receipt219.take()
        });
""" + anchor)
    photo = "        if let Some(t) = trial.filter(|t| t.photos) {"
    src = _once(src, photo, "        if let Some(t) = trial.as_mut().filter(|t| t.photos) {")
    error = '                eprintln!("Duo photo error {e}");'
    src = _once(src, "        let receipt219 =", "        let mut receipt219 =")
    src = _once(src, error, "                receipt219 = None;\n" + error)
    post = "        if verify {\n            cmd.wait_until_completed();"
    src = _once(src, post, """        // V1-219: after cmd.commit(), I2 postcommit and existing completion
        // checks. Queue only a tentative receipt. No serial or valid row is
        // published before the I2 flush and the completed callback join.
        if let (Some(receipt), Some(t)) = (receipt219, trial) {
            if (t.diagnostic && cmd.status() != MTLCommandBufferStatus::Completed)
                || !receipt.commit()
            {
                t.interrupt();
            }
        }
""" + post)
    return _target_interrupt(src)


def _target_interrupt(src: str) -> str:
    """Interrupt VS and unprobed VO too. V3 additionally owns probe abort."""
    anchor = '                eprintln!("Metal render target allocation failed {input:?}");'
    if "abort_v3(" in src or "V1 target failure" in src:
        raise ValueError("V1: duplicate or joint target hook")
    return _once(src, anchor, anchor + """
                // V1 target failure in fixed diagnostics.
                if matches!(super::lab218::arm(), super::lab218::Arm::VS | super::lab218::Arm::VO) {
                    if let Some(t) = trial.as_mut() { t.interrupt(); }
                }""")


# The public writer belongs to C03. V1 and V3 must register their own
# verdicts before it runs. Freeze both accepted I2/218 finished() bodies
# apart from an increase in the presentation grace.
_FINISHED = """    pub fn finished(&mut self, now: Instant) -> bool {
        if now.duration_since(*self.end.get_or_insert(now)) < Duration::from_millis(800) {
            return false;
        }
        super::stages::reset();
        match self.flush() {
            Ok(()) => eprintln!(
                "Duo done rows={} interrupted={}",
                self.frames.len(),
                self.interrupted
            ),
            Err(e) => eprintln!("Duo save error {e}"),
        }
        true
    }
"""
_I2_POWER = """        if self.end.is_none() {
            if let Some(probe) = &mut self.probe219 { probe.finish_power(); }
        }
"""


def check_grace(trial: str) -> int:
    import re
    begin = _FINISHED.splitlines(keepends=True)[0]
    end = "    fn flush(&self) -> io::Result<()> {"
    if trial.count(begin) != 1 or trial.count(end) != 1:
        raise ValueError("V1: ambiguous trial finalizer")
    body = trial[trial.index(begin):trial.index(end)]
    match = re.search(r"Duration::from_millis\(([1-9][0-9]*)\)", body)
    if not match or not 800 <= int(match[1]) < 2**64:
        raise ValueError("V1: missing or short callback grace")
    normalized = body[:match.start(1)] + "800" + body[match.end(1):]
    if normalized not in (_FINISHED, _FINISHED.replace(begin, begin + _I2_POWER)):
        raise ValueError("V1: callback wait, flush or terminal order changed")
    return int(match[1])


def finish_hook(src: str, trial: str | None = None) -> str:
    """C03 only. V3 owns the joint endpoint when installed."""
    if trial is None:
        trial = (D/'reviews/R5/01/input/I2/full'/APPLE/'trial.rs').read_text()
    check_grace(trial)
    target = "                if t.finished(now) {\n                    self.trial = None;"
    public = "                    lab218::trial_closed();"
    if (src.count(public) != 1 or src.count("lab218::trial_closed(") != 1
            or target+"\n"+public not in src
            or any(token in src for token in ("geometry::v219::finish(", "mod v3;", "V219 closed",
                                             'lab218::close_part("V1"', 'lab218::close_part_artifacts("V1"'))):
        raise ValueError("V1: missing C03 endpoint, already registered or joint hook")
    return _once(src, target, """                if t.finished(now) {
                    if matches!(lab218::arm(), lab218::Arm::VS | lab218::Arm::VO) {
                        let v1_ok = geometry::v219::finish();
                        lab218::close_part("V1", v1_ok);
                        eprintln!("V219 closed valid={v1_ok}");
                    }
                    self.trial = None;""")


def plan(root: Path) -> dict[Path, str]:
    """Read-only preflight. All anchors, source hashes and outputs checked before writes."""
    root = Path(root).resolve(strict=True)
    if any((root / mod).exists() or (root / mod).is_symlink() for mod in MODULES):
        raise ValueError("V1: existing module, refusing duplicate apply")
    for rel, expected in INPUTS.items():
        f = root / rel
        if f.resolve(strict=True) != f or hashlib.sha256(f.read_bytes()).hexdigest() != expected:
            raise ValueError(f"V1: expected frozen 218 {rel}")
    trial = root / APPLE / "trial.rs"
    if trial.resolve(strict=True) != trial:
        raise ValueError("V1: linked trial input")
    check_grace(trial.read_text())
    geom, scene = transform((root / GEOM).read_text(), (root / SCENE).read_text())
    result = {}
    for mod in MODULES:
        src = Path(__file__).resolve().with_name(mod.name)
        if src.is_symlink() or not src.is_file():
            raise ValueError(f"V1: bad module {mod}")
        data = src.read_bytes()
        if mod == CUTTER and hashlib.sha256(data).hexdigest() != (
                "4e5e3525748dc59b4c561f5cd835bb6102f1a55d0e7b9ce7566558d88e072d07"):
            raise ValueError("V1: C04 frozen R5 source mismatch")
        result[mod] = data.decode("utf-8")
    return {**result, GEOM: geom, SCENE: scene, RENDER: render_hook((root / RENDER).read_text())}


def apply_edge_candidate(root: Path, *, vs_passed=False, vo_passed=False) -> list[str]:
    raise ValueError("V1: archived, no edge variant in R6")


def apply(root: Path) -> list[str]:
    """Only an isolated offline copy inside this delivery's tmp is writable."""
    root = Path(root).absolute()
    work = Path(__file__).resolve().parent / "tmp"
    if work not in root.parents or root.resolve(strict=True) != root or ".." in root.parts:
        raise ValueError("V1: expected a disposable local offline copy")
    files = plan(root)
    # Prepare every file before publication, then swap on the same volume.
    # Hard-link new modules exclusively. Roll back synchronous failures.
    for rel in files:
        if rel not in MODULES and (root / rel).stat().st_nlink != 1:
            raise ValueError(f"V1: refuse shared inode {rel}")
    with tempfile.TemporaryDirectory(dir=root / APPLE, prefix=".v1-") as tmp:
        staging = Path(tmp)
        for rel, content in files.items():
            (staging / rel.name).write_text(content, encoding="utf-8")
            if rel not in MODULES:
                original = root / rel
                (staging / ("old-" + rel.name)).write_bytes(original.read_bytes())
                (staging / rel.name).chmod(original.stat().st_mode & 0o777)
        installed = []
        try:
            for rel in files:
                target = root / rel
                if rel in MODULES:
                    os.link(staging / rel.name, target)
                else:
                    if (target.is_symlink() or target.stat().st_nlink != 1 or
                            hashlib.sha256(target.read_bytes()).hexdigest() != INPUTS[rel]):
                        raise ValueError(f"V1: target changed {rel}")
                    os.replace(staging / rel.name, target)
                installed.append(rel)
        except BaseException:
            for rel in reversed(installed):
                if rel in MODULES:
                    (root / rel).unlink()
                else:
                    os.replace(staging / ("old-" + rel.name), root / rel)
            raise
    return [str(p) for p in files]


def fingerprint() -> str:
    source = Path(__file__).resolve()
    return hashlib.sha256(source.read_bytes() + b"".join(
        source.with_name(mod.name).read_bytes() for mod in MODULES)).hexdigest()
