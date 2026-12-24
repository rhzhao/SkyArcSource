"""Opt-in V2 VO sources and scene helpers. No default-arm or draw-loop patch."""
from pathlib import Path
from hashlib import sha256

BASE = Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02')
APPLE = Path('graphics/src/apple')
SOURCES = ('hiz219.rs', 'hiz_math.rs', 'hiz219.metal')
HERE = Path(__file__).parent


def _require(valid, message):
    if not valid:
        raise ValueError('V2: ' + message)


def _target(root):
    root = Path(root).resolve(strict=True)
    work = BASE / 'work'
    _require(work in root.parents, 'must be a clone below D/work')
    apple = root / APPLE
    _require(apple.resolve(strict=True) == apple, 'linked Apple directory')
    for name in ('scene.rs', 'geometry.rs', 'mod.rs', 'pipeline.rs', 'render.rs'):
        f = apple / name
        _require(f.is_file() and not f.is_symlink(), 'missing or linked ' + name)
    return apple


def _one(src, anchor, replacement):
    _require(src.count(anchor) == 1, 'anchor drift: ' + anchor[:92])
    return src.replace(anchor, replacement)


def apply(root: Path):
    """Stage three files only. No public hook until apply_adapter."""
    apple = _target(root)
    data = {name: (HERE / name).read_bytes() for name in SOURCES}
    for name in data:
        file = apple / name
        _require(not file.exists() and not file.is_symlink(), 'already present: ' + name)
    for name, raw in data.items():
        with (apple / name).open('xb') as out:
            out.write(raw)
    return {name: sha256(raw).hexdigest() for name, raw in data.items()}


MASK = """
        let hiz_solid219 = if facade && super::hiz219::enabled() && m.indices.len() % 3 == 0 {
            m.indices.chunks_exact(3).map(|tri| {
                let Some(a) = m.vertices.get(tri[0] as usize) else { return false };
                let k = a.paint[3];
                tri.iter().all(|&i| m.vertices.get(i as usize).is_some_and(|v| {
                    super::hiz219::solid(v.part, v.paint[3]) && v.paint[3] == k
                        && v.p.iter().all(|x| x.is_finite())
                }))
            }).collect::<Vec<bool>>()
        } else {
            Vec::new()
        };
"""

QUERY = """
    pub(super) fn hiz_query219(&self, first: u32, count: u32, bounds: [f32;6])
        -> super::hiz219::Query {
        super::hiz219::Query {
            bounds,
            opaque_static: self.facade && super::hiz219::trusted(&self.hiz_solid219, first, count),
        }
    }
"""

REPLAY = """
    #[allow(clippy::too_many_arguments)]
    fn hiz_observe219(
        &self,
        observer: &super::hiz219::Observer, d: &DeviceRef, cmd: &CommandBufferRef,
        t: &Targets, u: &Uniforms, pipes: &Programs, focus: Vec3,
        in_view: impl Fn(&Tile) -> bool, stamp: [u32; 4], queries: &[super::hiz219::Query],
    ) -> Result<super::hiz219::Observation, String> {
        observer.encode(d, cmd, t.size, u, stamp, queries, |e| {
            self.bind(e, u, t);
            e.set_fragment_texture(8, Some(&t.mirror));
            e.set_depth_stencil_state(&self.opaque);
__TERRAIN__
        })
    }
"""


def _terrain(scene):
    first = '        e.set_render_pipeline_state(&pipes.ridge);\n        subset(&self.land, e, &self.land.scenery,'
    last = '        e.set_render_pipeline_state(&pipes.sea);'
    _require(scene.count(first) == 1 and scene.count(last) == 1, 'terrain anchor drift')
    block = scene[scene.index(first):scene.index(last)]
    _require(block.count('visible(&clip, t)') == 2 and 'm.draw(e, 0..m.cut);' in block,
             'unexpected terrain selection')
    return block


def _adapter(mod, geom, scene, pipeline, render):
    for src in (mod, geom, scene):
        _require('hiz219' not in src and 'hiz_solid219' not in src, 'adapter already installed')
    _require('pub(super) const DEPTH: MTLPixelFormat = MTLPixelFormat::Depth32Float;' in pipeline
             and 'ridge: pipe("ridge_vs", "ridge_fs")?' in pipeline
             and 'land: pipe("land_vs", "terrain_fs")?' in pipeline
             and 'facade: pipe("facade_vs", "facade_fs")?' in pipeline,
             'pipeline drift')
    _require('MTLTextureUsage::RenderTarget | MTLTextureUsage::ShaderRead' in render,
             'texture usage drift')
    _require('opaque: depth(d, true, true)' in scene and 'MTLCompareFunction::GreaterEqual' in scene
             and 'z.set_depth_write_enabled(write)' in scene, 'reverse depth drift')
    block = _terrain(scene)
    _require(block == _terrain((BASE / 'baseline/src218' / APPLE / 'scene.rs').read_text()),
             'main terrain differs from 218')
    body = '\n'.join('    ' + line for line in block.replace('visible(&clip, t)', 'in_view(t)').splitlines())
    scene = _one(scene, 'impl Scene {\n', 'impl Scene {\n' + REPLAY.replace('__TERRAIN__', body))
    mod = _one(mod, 'mod geometry;\n', 'mod geometry;\nmod hiz219;\n')
    geom = _one(geom, '    pub facade: bool,\n', '    pub facade: bool,\n    hiz_solid219: Vec<bool>,\n')
    anchor = '        let above_water = MirrorFlags::new(&m, facade);\n'
    geom = _one(geom, anchor, anchor + MASK)
    geom = _one(geom, '            above_water,\n', '            above_water,\n            hiz_solid219,\n')
    anchor = '    pub fn draw(&self, enc: &RenderCommandEncoderRef, ix: Range<u32>) {'
    geom = _one(geom, anchor, QUERY + anchor)
    return {'mod.rs': mod, 'geometry.rs': geom, 'scene.rs': scene}


def apply_adapter(root: Path):
    """Opt-in hooks, after V1, C03 and apply; V3 owns the only actual call."""
    apple = _target(root)
    for name in SOURCES:
        file = apple / name
        _require(not file.is_symlink() and file.read_bytes() == (HERE / name).read_bytes(),
                 'source mismatch: ' + name)
    files = ['mod.rs', 'geometry.rs', 'scene.rs', 'pipeline.rs', 'render.rs']
    texts = [(apple / name).read_text() for name in files]
    _require('fn visit219' in texts[1], 'V1.visit219 missing')
    edits = _adapter(*texts)
    for name in edits:
        f = apple / (name + '.v2-new')
        _require(not f.exists() and not f.is_symlink(), 'staged adapter exists')
    # Replace each path instead of modifying a potentially shared hardlink.
    for name, data in edits.items():
        with (apple / (name + '.v2-new')).open('x') as out:
            out.write(data)
    for name in edits:
        (apple / (name + '.v2-new')).replace(apple / name)
    return {name: sha256(data.encode()).hexdigest() for name, data in edits.items()}
