"""R1 V-A, ordered after I2/I1 and before C03. No filesystem effects on import."""
from __future__ import annotations

import hashlib
from pathlib import Path

D = Path("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02")
APPLE = Path("graphics/src/apple")
CORE = APPLE / "v219.rs"
GEOM = APPLE / "geometry.rs"
SCENE = APPLE / "scene.rs"
# These are the unchanged inputs of the V1 step in the contracted ordering.
INPUTS = {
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
    cuts219: Option<Box<([usize; 2], v219::Page)>>,
"""
_BUILD = """        let occ = super::lab218::tile_boxes(&m.vertices, &m.indices, &m.scenery, facade);
"""
_BUILD219 = """        use super::lab218::Arm;
        let cuts219 = if facade && matches!(super::lab218::arm(), Arm::VS | Arm::VO | Arm::V) {
            v219::Page::build(&m.vertices, &m.indices, &m.scenery)
        } else {
            None
        };
"""
_BOTH = """        let cuts219 = cuts219.map(|table| {
            Box::new(([v.contents() as usize, i.contents() as usize], table))
        });
"""
_ACCESS = """    pub(super) fn cuts219(&self) -> Option<&v219::Page> {
        let (buffers, table) = self.cuts219.as_deref()?;
        (self.facade
            && *buffers == [self.v.contents() as usize, self.i.contents() as usize]
            && !buffers.contains(&0)
            && table.matches(&self.scenery, self.len))
            .then_some(table)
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
    ) {
        if let (Some(table), Some(view)) = (self.cuts219(), v219::View::new(vp, origin)) {
            table.visit(page, &self.scenery, Some(&view), selected, emit);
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
        use geometry::v219::{Mode as CityMode, View as CityView};
        let mode219 = match super::lab218::arm() {
            Arm::VS => Some(CityMode::Split),
            Arm::VO => Some(CityMode::Observe),
            Arm::V => Some(CityMode::Cull),
            _ => None,
        };
        let plan219 = mode219
            .filter(|_| measured && !v.preview && !v.map && !map)
            .and_then(|mode| CityView::new(&u.vp, &u.origin).map(|view| (mode, view)));
        if let Some((mode, view)) = plan219 {
            let stats = &mut self.experiment218;
            for (page, m) in self.city.iter().enumerate() {
                e.set_render_pipeline_state(if m.facade { &pipes.facade } else { town });
                let selected = |t: &Tile| visible(&clip, t) && range(t, detail);
                if let Some(table) = m.cuts219() {
                    let c = table.submit(page, &m.scenery, mode, &view, selected, |ix| m.draw(e, ix));
                    stats.batches += c.batches;
                    stats.rejected += c.rejected;
                    stats.selected += c.selected;
                    stats.triangles += c.triangles;
                    if mode != CityMode::Observe {
                        continue;
                    }
                }
                subset(m, e, &m.scenery, selected);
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
    geometry = _once(geometry, "            occ,\n", "            cuts219,\n")
    draw = "    pub fn draw(&self, enc: &RenderCommandEncoderRef, ix: Range<u32>) {"
    geometry = _once(geometry, draw, _ACCESS + draw)
    scene = _once(scene, _OLD, _CITY)
    for tag in ("lab218::tile_boxes(", "lab218::reject(", "arm().city()", "m.occ["):
        if tag in geometry or tag in scene:
            raise ValueError(f"V1: forbidden legacy path {tag}")
    return geometry, scene


def plan(root: Path) -> dict[Path, str]:
    """Read-only preflight. All anchors, source hashes and outputs checked before writes."""
    root = Path(root).resolve(strict=True)
    if (root / CORE).exists() or (root / CORE).is_symlink():
        raise ValueError("V1: existing module, refusing duplicate apply")
    for rel, expected in INPUTS.items():
        f = root / rel
        if f.resolve(strict=True) != f or hashlib.sha256(f.read_bytes()).hexdigest() != expected:
            raise ValueError(f"V1: expected frozen 218 {rel}")
    geom, scene = transform((root / GEOM).read_text(), (root / SCENE).read_text())
    core = Path(__file__).with_name("v219.rs").read_text()
    return {CORE: core, GEOM: geom, SCENE: scene}


def apply(root: Path) -> list[str]:
    """Only the collector calls this on its own frozen clone under D/work."""
    root = Path(root).resolve(strict=True)
    work = (D / "work").resolve(strict=True)
    if work != D / "work" or work not in root.parents:
        raise ValueError("V1: destination must be a clone below D/work/")
    files = plan(root)
    for rel in files:
        if rel != CORE and (root / rel).stat().st_nlink != 1:
            raise ValueError(f"V1: refuse shared inode {rel}")
    for rel, text in files.items():
        with (root / rel).open("x" if rel == CORE else "w", encoding="utf-8") as f:
            f.write(text)
    return [str(p) for p in files]


def fingerprint() -> str:
    return hashlib.sha256(Path(__file__).read_bytes() + Path(__file__).with_name("v219.rs").read_bytes()).hexdigest()
