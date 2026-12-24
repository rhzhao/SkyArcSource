"""Opt-in V2 VO sources and scene helpers. No default-arm or draw-loop patch."""
from pathlib import Path
from hashlib import sha256
import re
import os
import shutil
import tempfile

BASE = Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02')
APPLE = Path('graphics/src/apple')
SOURCES = ('hiz219.rs', 'hiz_math.rs', 'hiz219.metal')
HERE = Path(__file__).parent


def _require(valid, message):
    if not valid:
        raise ValueError('V2: ' + message)


def _target(root):
    root = Path(root).absolute()
    _require('..' not in root.parts and root.resolve(strict=True) == root, 'linked root')
    work = BASE / 'work'
    _require(work in root.parents, 'must be a clone below D/work')
    main = work / 'app'
    _require(not main.exists() or not any(p.samefile(main) for p in (root, *root.parents)),
             'shared main app prohibited')
    apple = root / APPLE
    _require(apple.resolve(strict=True) == apple, 'linked Apple directory')
    for name in ('scene.rs', 'geometry.rs', 'mod.rs', 'pipeline.rs', 'render.rs', 'v219.rs'):
        f = apple / name
        _require(f.is_file() and not f.is_symlink() and f.stat().st_nlink == 1, 'missing or linked ' + name)
    return apple


def _one(src, anchor, replacement):
    _require(src.count(anchor) == 1, 'anchor drift: ' + anchor[:92])
    return src.replace(anchor, replacement)


def _sources(apple):
    _require((apple/'v219.rs').read_text().count('pub(crate) const EDGE_ENABLED: bool = false;') == 1, 'no V-B on edge candidate')
    audit_shaders()
    for name in SOURCES:
        path=apple/name
        _require(not path.exists() and not path.is_symlink(), 'already present: '+name)
    return {name:(HERE/name).read_bytes() for name in SOURCES}


def _commit(apple, data):
    """Clone-local transaction. Move only complete files, restore on exceptions.
    The backup hard links are never opened for writing. Refuse leftovers from
    interrupted installs. No power-loss atomicity or concurrent writers assumed.
    """
    _require(not any(apple.glob('.v2-stage-*')) and not any(apple.glob('*.v2-new')),
             'previous V2 installation incomplete')
    hashes={n:sha256(buf).hexdigest() for n,buf in data.items()}
    stage=Path(tempfile.mkdtemp(dir=apple,prefix='.v2-stage-'))
    attempted=[]
    preserve=False
    try:
        for n,raw in data.items():
            f=apple/n
            if n not in SOURCES:
                _require(f.is_file() and not f.is_symlink() and f.stat().st_nlink==1, 'linked adapter '+n)
                os.link(f,stage/(n+'.old'))
            with (stage/n).open('xb') as out:
                _require(out.write(raw)==len(raw),'short staged write '+n)
        for n in data:
            attempted.append(n)
            if n in SOURCES:
                # Exclusive create. Never replace a file another install created.
                os.link(stage/n,apple/n)
            else:
                (stage/n).replace(apple/n)
        for n,raw in data.items():
            _require((apple/n).read_bytes()==raw,'write mismatch '+n)
    except BaseException as failure:
        errors=[]
        for n in reversed(attempted):
            path=apple/n
            old=stage/(n+'.old')
            try:
                if n in SOURCES:
                    if path.is_file() and not path.is_symlink() and path.samefile(stage/n):
                        path.unlink()
                elif not path.exists() or not path.samefile(old):
                    os.replace(old,path)
            except BaseException as error:
                errors.append((n,str(error)))
        if errors:
            preserve=True
            raise RuntimeError(f'V2 rollback incomplete {errors}, quarantine clone with {stage}') from failure
        raise
    finally:
        if not preserve:
            shutil.rmtree(stage)
    return hashes


def apply(root: Path):
    """Stage only the three private sources. V1 owns main wiring."""
    apple = _target(root)
    return _commit(apple, _sources(apple))


LIBS = ('hardware', 'daylight', 'clear_dusk')


def _coverage(msl):
    """Static check of the known, hash-pinned Naga output format only."""
    heads = re.finditer(r'(?m)^(?:(?:fragment|vertex|inline|static)\s+)*[\w:<>]+\s+(\w+)\s*\([^;{}]*\)\s*\{', msl)
    funcs = {}
    for h in heads:
        name = h[1]
        _require(name not in funcs, 'duplicate shader definition ' + name)
        funcs[name] = msl[h.start():msl.index('\n}', h.end())]
    counts = {}
    for entry in ('facade_fs', 'ridge_fs', 'terrain_fs', 'sky_fs',
                  'facade_vs', 'ridge_vs', 'land_vs', 'sky_vs'):
        out = re.search(r'struct ' + entry + r'Output\s*\{([^{}]*)\};', msl)
        stage = 'fragment' if entry.endswith('_fs') else 'vertex'
        _require(out and funcs.get(entry, '').startswith(f'{stage} {entry}Output '), 'entry ' + entry)
        if stage == 'fragment':
            _require(out[1].count('[[') == 1 and '[[color(0)]]' in out[1], 'fragment output ' + entry)
        else:
            _require(out[1].count('[[position]]') == 1, 'position output ' + entry)
        seen, todo = set(), [entry]
        while todo:
            name = todo.pop()
            if name in seen:
                continue
            seen.add(name)
            _require(name in funcs, 'missing function ' + name)
            body = funcs[name]
            _require(not re.search(r'discard_fragment|\[\[\s*(?:depth|sample_mask|clip_distance|cull_distance)', body + out[1]),
                     'coverage-changing function ' + name)
            todo.extend(n for n in re.findall(r'\b(\w+)\s*\(', body) if n in funcs)
        counts[entry] = len(seen)
    _require(tuple(counts.values()) == (114,69,114,35,14,6,14,1), 'coverage graph drift')
    return counts


def audit_shaders():
    manifest = BASE / 'baseline/A1.sha256'
    _require(sha256(manifest.read_bytes()).hexdigest() ==
             '03bae8975977705f2733b3905c15c12b44a88b91e0c97c430f0a58137c984513', 'A1 manifest drift')
    hashes = {n: h for h, n in (line.split() for line in manifest.read_text().splitlines())}
    checked = {}
    for i, name in enumerate(LIBS, 1):
        file = name + '.metal'
        data = (manifest.parent / 'A1' / file).read_bytes()
        _require(sha256(data).hexdigest() == hashes[file], 'A1 library drift ' + file)
        checked[i] = hashes[file], _coverage(data.decode())
    return checked


def _v1_classes(src):
    """Diagnostic clone only. Carry inherited vetoes from C04's existing run."""
    _require('hiz_veto219' not in src and 'fn visit(' in src, 'V1 overlay drift')
    src = _one(src, '    retain: bool,\n', '    retain: bool,\n    hiz_veto219: bool,\n')
    key = '                    retain: r.class.keep_r2(),\n'
    src = _one(src, key, key + """                    hiz_veto219: r.class.wet || r.class.water
                        || r.class.ribbon || r.class.ground || r.class.odd,
""")
    return src + """
impl Page {
    pub(super) fn hiz_veto219(&self) -> impl Iterator<Item=std::ops::Range<u32>> + '_ {
        self.segments.iter().filter(|s| s.hiz_veto219).map(|s| s.ix.clone())
    }
}
"""


MASK = """
        let hiz_solid219 = if let Some(page) = cuts219.as_ref().filter(|_| facade && super::hiz219::enabled()) {
            // C04 can split a long structure into smaller pieces, all
            // carrying the original water/ribbon/ground veto. Never promote
            // a locally dry piece of a wet structure. Linear ordered scan.
            let mut vetoes = page.hiz_veto219().peekable();
            let odd_short = m.vertices.len() <= 65536 && m.scenery.iter().any(|t| t.far.start % 2 != 0);
            super::hiz219::Targets219::build(generation219, m.indices.len(), odd_short, |tri| {
                let first = (tri*3) as u32;
                while vetoes.peek().is_some_and(|r| r.end <= first) { vetoes.next(); }
                if vetoes.peek().is_some_and(|r| r.contains(&first)) { return false; }
                m.indices[tri*3..tri*3+3].iter().all(|&i| m.vertices.get(i as usize).is_some_and(|v| {
                    if !super::hiz219::target(v.part, v.paint[3]) || !v.p.iter().all(|x| x.is_finite()) {
                        return false;
                    }
                    let level = sky_world::kovik::stage(v.p[0] as f64, v.p[2] as f64)
                        .unwrap_or(0.).max(0.);
                    // Preserve both exact and V1-rounded waterline vetoes.
                    v.p[1] > v219::shore(v.p[0], v.p[2]) && (v.p[1] as f64) > level + 1.
                }))
            })
        } else {
            Default::default()
        };
"""

QUERY = """
    pub(super) fn hiz_ready219(&self) -> bool {
        self.facade && self.cuts219().is_some()
            && self.hiz_solid219.widths_valid([self.main_index_bytes219(), self.index_bytes219()])
            && self.hiz_solid219.matches(self.generation219(), self.len)
    }

    pub(super) fn hiz_query219(&self, first: u32, count: u32, bounds: [f32;6])
        -> super::hiz219::Query {
        self.hiz_solid219.query(if self.facade { self.generation219() } else { 0 },
            self.len, [self.main_index_bytes219(), self.index_bytes219()], first, count, bounds)
    }
"""

DEPTH_PSOS = """            hiz_depth219: (rt && super::hiz219::enabled()).then(||
                pipe("ridge_vs", "").and_then(|ridge|
                    pipe("land_vs", "").map(|land| (ridge, land)))),
"""

REPLAY = """
    #[allow(clippy::too_many_arguments)]
    fn hiz_observe219(
        &self,
        observer: &super::hiz219::Observer, d: &DeviceRef, cmd: &CommandBufferRef,
        t: &Targets, u: &Uniforms, pipes: &Programs, focus: Vec3,
        in_view: impl Fn(&Tile) -> bool, stamp: [u32; 4], queries: &[super::hiz219::Query],
    ) -> Result<super::hiz219::Observation, String> {
        let lib = self.experiment218.library;
        let sha = match lib {
__HASHES__
            _ => return Err("V2 unknown library".into()),
        };
        if super::lab218::lib_origin(lib) != "A" || super::lab218::lib_sha(lib) != sha
            || !super::lab218::lib_note(lib).is_empty() || !super::lab218::partial().is_empty() {
            return Err("V2 unverified coverage".into());
        }
        let mut pages = [0u64; 22];
        if self.city.len() != 23 || self.city.first().is_none_or(|m| m.facade) {
            return Err("V2 missing base survey".into());
        }
        for (page,m) in self.city.iter().enumerate().skip(1) {
            if !m.hiz_ready219() || pages[..page-1].contains(&m.generation219())
                || (m.main_index_bytes219(),m.index_bytes219()) != (if page == 3 {2} else {4}, 4) {
                return Err("V2 stale or unbound compact page".into());
            }
            pages[page-1] = m.generation219();
        }
        pages.sort_unstable();
        let no_proposals = self.city[3].generation219();
        if queries.iter().any(|q| pages.binary_search(&q.generation).is_err()
            || (q.generation == no_proposals && q.opaque_static)) {
            return Err("V2 missing compact coverage".into());
        }
        let (ridge_depth, land_depth) = pipes.hiz_depth219.as_ref()
            .ok_or("V2 depth disabled")?.as_ref().map_err(|e| e.clone())?;
        observer.encode(d, cmd, t.size, u, stamp, queries, |e| {
            send(e, u);
            self.inputs.bind(e);
            e.set_depth_stencil_state(&self.opaque);
__TERRAIN__
        })
    }
"""


def _terrain(scene):
    main = '        let e = pass("Survey and flight", Some(&t.image), Some(&t.depth));'
    _require(scene.count(main) == 1, 'main pass drift')
    scene = scene.split(main, 1)[1]  # Exclude G1's earlier, distinct replay.
    first = '        e.set_render_pipeline_state(&pipes.ridge);\n        subset(&self.land, e, &self.land.scenery,'
    last = '        e.set_render_pipeline_state(&pipes.sea);'
    _require(scene.count(first) == 1 and scene.count(last) == 1, 'terrain anchor drift')
    block = scene[scene.index(first):scene.index(last)]
    _require(block.count('visible(&clip, t)') == 2 and 'm.draw(e, 0..m.cut);' in block,
             'unexpected terrain selection')
    return block


def _adapter(mod, geom, scene, pipeline, render, v1=None):
    if v1 is None:  # Backwards-compatible in-memory V3 static harness only.
        v1 = (HERE.parent / 'V1/v219.rs').read_text()
    _require('use c04b219::shore;' in v1, 'missing shared shore')
    overlay = _v1_classes(v1)
    hashes = '\n'.join(f'            {i} => "{h}",' for i, (h, _) in audit_shaders().items())
    for src in (mod, geom, scene, pipeline):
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
    original = (BASE / 'baseline/src218' / APPLE / 'pipeline.rs').read_text()
    shape = original[original.index('fn descriptors('):original.index('pub(super) struct Programs')]
    # G1 wraps make with a non-probe route. Its only other difference
    # inside this span selects the GP color format for fragment PSOs.
    gp = _one(shape, '    let p = RenderPipelineDescriptor::new();', """    make219(d, lib, vs, fs, alpha, false)
}
fn make219(d: &DeviceRef, lib: &LibraryRef, vs: &str, fs: &str, alpha: bool, probe: bool)
    -> Result<Pipe, String> {
    let p = RenderPipelineDescriptor::new();""")
    gp = _one(gp, '        a.set_pixel_format(if matches!(fs, "cloud_fs" | "shock_fs") {',
              """        a.set_pixel_format(if probe {
            super::gp219::FORMAT
        } else if matches!(fs, "cloud_fs" | "shock_fs") {""")
    _require((shape in pipeline or gp in pipeline)
             and pipeline.count('let pipe = |vs, fs| make(d, &shader, vs, fs, false);') == 1,
             'PSO drift')
    field = '    pub ridge: Pipe,\n'
    pipeline = _one(pipeline, field, '    pub(super) hiz_depth219: Option<Result<(Pipe, Pipe), String>>,\n' + field)
    anchor = '            ridge: pipe("ridge_vs", "ridge_fs")?,\n'
    pipeline = _one(pipeline, anchor, DEPTH_PSOS + anchor)
    block = _terrain(scene)
    # R3 G1 records only the original fine list. Never replay its telemetry.
    gp_fine = """        if let Some(gp)=t.gp219.as_ref().filter(|gp|gp.requested.get()) {
            gp.fine(serde_json::json!(fine.iter().map(|(tile,m)|
                (tile.id,m.gp219_input,m.gp219_packed,m.cut)).collect::<Vec<_>>()), self.grid.length());
        }
"""
    if gp_fine in block:
        block = _one(block,gp_fine,'')
    _require(block == _terrain((BASE / 'baseline/src218' / APPLE / 'scene.rs').read_text()),
             'main terrain differs from 218')
    block = block.replace('&pipes.ridge', 'ridge_depth').replace('&pipes.land', 'land_depth')
    _require('pipes.' not in block and 'land_depth' in block and 'ridge_depth' in block, 'terrain PSOs')
    body = '\n'.join('    ' + line for line in block.replace('visible(&clip, t)', 'in_view(t)').splitlines())
    scene = _one(scene, 'impl Scene {\n', 'impl Scene {\n' + REPLAY.replace('__TERRAIN__', body).replace('__HASHES__', hashes))
    mod = _one(mod, 'mod geometry;\n', 'mod geometry;\nmod hiz219;\n')
    geom = _one(geom, '    pub facade: bool,\n', '    pub facade: bool,\n    hiz_solid219: super::hiz219::Targets219,\n')
    anchor = '        let v = if facade {\n'
    _require('let cuts219 = if split219' in geom.split(anchor)[0], 'V1 build order')
    geom = _one(geom, anchor, MASK + anchor)
    geom = _one(geom, '            above_water,\n', '            above_water,\n            hiz_solid219,\n')
    invalid = '        self.generation219 = 0;\n        self.cuts219 = None;\n'
    geom = _one(geom, invalid, invalid + '        self.hiz_solid219 = Default::default();\n')
    anchor = '    pub fn draw(&self, enc: &RenderCommandEncoderRef, ix: Range<u32>) {'
    geom = _one(geom, anchor, QUERY + anchor)
    return {'mod.rs': mod, 'geometry.rs': geom, 'scene.rs': scene, 'pipeline.rs': pipeline, 'v219.rs': overlay}


def plan_adapter(root: Path):
    """Read-only proposal for V1, after staging in an independent V-B clone."""
    apple = _target(root)
    for name in SOURCES:
        file = apple / name
        _require(not file.is_symlink() and file.stat().st_nlink == 1 and file.read_bytes() == (HERE / name).read_bytes(),
                 'source mismatch: ' + name)
    return _plan(apple)


def _plan(apple):
    files = ['mod.rs', 'geometry.rs', 'scene.rs', 'pipeline.rs', 'render.rs', 'v219.rs']
    texts = [(apple / name).read_text() for name in files]
    _require(all(hook in texts[1] for hook in ('fn visit219','fn main_index_bytes219','fn index_bytes219','fn generation219','fn cuts219')), 'V1 page API missing')
    _require(texts[-1].count('pub(crate) const EDGE_ENABLED: bool = false;') == 1, 'no V-B on edge candidate')
    return _adapter(*texts)


def apply_adapter(root: Path):
    """On failure restore all five files to the already staged state."""
    edits = plan_adapter(root)
    return _commit(_target(root), {name:text.encode() for name,text in edits.items()})


def apply_bundle(root: Path):
    """Install all eight V2 files as one rollback unit in a private clone."""
    apple = _target(root)
    src = _sources(apple)
    edits = _plan(apple)
    return _commit(apple, {**src, **{n:t.encode() for n,t in edits.items()}})
