"""GEO05 · main-view static city: order-preserving frustum rejection of
contiguous index segments inside each parent batch (render031 / Metal217).

apply(root) patches an independent copy of D/template (root = the copy's top
directory, containing graphics/). Compatible order on a D/occgeom* copy:

    prep_host.apply(root)  ->  GEO05 patch.apply(root)  ->  spatial31.apply(root)

It refuses masters and archives, a second application, an OCC05-patched copy
and any anchor drift; nothing is written unless every check and anchor passes.
check_msl(directory) verifies the vertex-function assumptions in every MSL
library a run will load (D/proof/AA, D/proof/M03stable). No MSL is changed, so
there is no transform().

Runtime switches (read once per process; unknown or out-of-range values = off):
  SKYARC_GEO05=off|observe|skip      SKYARC_GEO05_SEG=2048 (16..1048576)
  SKYARC_GEO05_GROUP=8 (1..4096)     SKYARC_GEO05_MINGAP=1024 (0..2^30)
  SKYARC_GEO05_QUERY=1|0 (observe)   SKYARC_GEO05_AUDIT=0 (skip, triangles/frame)
  SKYARC_GEO05_OUT=<existing directory>
"""
from pathlib import Path
import re

HERE = Path(__file__).resolve().parent
MARK = 'geo05'


class PatchError(RuntimeError):
    pass


V = Path('/Volumes/SkyArcStorage')
MASTERS = [V / 'Diagnostics/Metal217' / n for n in ('template', 'frozen', 'lab', 'proof')] + [
    V / 'Diagnostics/Sprint217', V / 'Deliveries/Sprint217', V / 'Workspace/SkyArcEngine']

# ---------------------------------------------------------------------------
# Assumptions about what the main-pass vertex functions compute.

# place() moves positions only in these branches; geo05.rs static_class()
# (0 1 3 7 8 9 85 86 89 90 and 127 = part 3.5) excludes all of them.
PLACE_CONDITIONS = {
    ('<', 58.0), ('<', 84.0), ('==', 3.5), ('==', 4.0), ('==', 6.0), ('==', 7.0),
    ('==', 86.0), ('==', 87.0), ('==', 88.0), ('==', 89.0), ('>', 9.5),
    ('>=', 70.0), ('>=', 79.0),
}
MOVING = {4.0, 6.0, 87.0, 88.0}  # plus the ranges 10..57 and 70..83
STATIC = {0, 1, 3, 7, 8, 9, 85, 86, 89, 90}
_PART = re.compile(r'\.part\s*(==|>=|<=|<|>)\s*([0-9]+(?:\.[0-9]*)?)')
_WORLD = re.compile(r'\bworld(?:_\d+)?(?:\.[xyz])?\s*(?:\+=|=(?!=))')


def _need(text, needle, what):
    if needle not in text:
        raise PatchError(f'{what}: expected {needle!r}')


def _region(text, start, stop, what):
    if text.count(start) != 1:
        raise PatchError(f'{what}: expected one {start!r}, found {text.count(start)}')
    a = text.index(start)
    b = text.find(stop, a + len(start))
    if b < 0:
        raise PatchError(f'{what}: end of {start!r} not found')
    return text[a:b]


def _check_place(region, writes, what):
    found = {(o, float(v)) for o, v in _PART.findall(region)}
    if found != PLACE_CONDITIONS:
        raise PatchError(f'{what}: place() part branches changed: {sorted(found ^ PLACE_CONDITIONS)}')
    n = len(_WORLD.findall(region))
    if n != writes:
        raise PatchError(f'{what}: place() has {n} position writes, expected {writes}')
    for s in STATIC:
        if s in MOVING or 10 <= s < 58 or 70 <= s < 84:
            raise PatchError(f'{what}: static class {s} is a moving branch')


def check_wgsl(root):
    root = Path(root)
    p = root / 'graphics/shaders/scene.wgsl'
    s = p.read_text()
    region = _region(s, 'fn place(v:MeshIn)->Surface{', '\nfn ', str(p))
    _check_place(region, 7, str(p))
    _need(region, 'let p=world-g.origin.xyz;', str(p))
    _need(region, 'return Surface(g.vp*vec4f(p,1.),', str(p))
    _need(s, 'select(f32(tag),3.5,tag==127)', str(p))
    _need(s, '@vertex fn settlement_vs(input:Survey)->Surface{return place(unpack_survey(input));}', str(p))
    f = root / 'graphics/shaders/facade.wgsl'
    t = f.read_text()
    _need(t, 'let packed=Survey(a.p,vec4i(a.normal_material.xyz,127),', str(f))
    _need(t, 'return place(unpack_survey(packed));', str(f))


def check_rust(root):
    """Vertex layouts, pipelines and city-page lifetime the tables rely on."""
    apple = Path(root) / 'graphics/src/apple'
    pipe = (apple / 'pipeline.rs').read_text()
    for needle in ('facade: pipe("facade_vs", "facade_fs")?,', 'town: pipe("settlement_vs", "land_fs")?,',
                   'make(d, &shader, "settlement_vs", "land_fs", false)',
                   '&[(Float3, 0), (Char4, 12), (Float, 16), (Short2, 20)],',
                   '"settlement_vs" | "ridge_vs" | "district_vs" => stream(',
                   '"facade_vs" | "facade_depth_vs" => stream('):
        _need(pipe, needle, 'pipeline.rs')
    surv = (Path(root) / 'graphics/src/world/survey.rs').read_text()
    for needle in ('let class = if v.part == 3.5 { 127 } else { v.part as i8 };', '            xyz: v.p,\n',
                   'packed.normal_class[3] = packed.info as i8;', '            xyz: packed.xyz,\n'):
        _need(surv, needle, 'survey.rs')
    geo = (apple / 'geometry.rs').read_text()
    for needle in ('enc.set_vertex_buffer(0, Some(&self.v), 0);', 'u64::from(ix.start) * width,',
                   '(pack(d, &m.indices, |&i| i as u16)?, MTLIndexType::UInt16)',
                   '(store(d, &m.indices)?, MTLIndexType::UInt32)'):
        _need(geo, needle, 'geometry.rs')
    scene = (apple / 'scene.rs').read_text()
    if scene.count('city: pages,') != 1:
        raise PatchError('scene.rs: city pages are not assigned exactly once')
    for bad in ('self.city.push', 'self.city =', '&mut self.city', 'self.city.iter_mut', 'self.city.retain',
                'self.city.clear', 'self.city.insert', 'self.city.remove', 'self.city.swap', 'city.truncate'):
        if bad in scene:
            raise PatchError(f'scene.rs: city pages are mutated ({bad}); tables would go stale')
    for needle in ('fn planes(vp: Mat4) -> [Vec4; 4] {', 'let clip = planes(v.vp);'):
        _need(scene, needle, 'scene.rs')
    frame = (apple / 'frame.rs').read_text()
    for needle in ('vp: vp.to_cols_array(),', 'origin: s.p.extend(0.).to_array(),'):
        _need(frame, needle, 'frame.rs')


def check_msl(directory):
    """Verify every *.metal with a place() in `directory`. Returns the names."""
    names = []
    for p in sorted(Path(directory).glob('*.metal')):
        s = p.read_text()
        if 'Surface place(' not in s:
            continue
        region = _region(s, 'Surface place(', '\nmetal::float4 landscape(', str(p))
        _check_place(region, 8, str(p))
        m = re.search(r'metal::float4 (_e\d+) = g\.origin;\s*metal::float3 (p_\d+) = (_e\d+) - \1\.xyz;', region)
        if not m:
            raise PatchError(f'{p}: p = world - g.origin not found in place()')
        q = re.search(r'metal::float4x4 (_e\d+) = g\.vp;', region)
        if not q or not re.search(r'return Surface \{' + q.group(1) + r' \* metal::float4\(' + m.group(2) + r', 1\.0\),', region):
            raise PatchError(f'{p}: clip = g.vp * float4(p, 1) not found in place()')
        if not re.search(r'\(tag_\d+ == 127\) \? 3\.5 : static_cast<float>\(tag_\d+\)', s):
            raise PatchError(f'{p}: unpack_survey class 127 -> 3.5 not found')
        fv = _region(s, 'vertex facade_vsOutput facade_vs(', '\n}\n', str(p))
        if not re.search(r'metal::int4\(a_\d+\.normal_material\.xyz, 127\)', fv) or 'place(' not in fv:
            raise PatchError(f'{p}: facade_vs does not pass class 127 to place()')
        sv = _region(s, 'vertex settlement_vsOutput settlement_vs(', '\n}\n', str(p))
        if 'unpack_survey(' not in sv or 'place(' not in sv:
            raise PatchError(f'{p}: settlement_vs does not call unpack_survey/place')
        if re.search(r'depth_clip|\[\[\s*clip_distance', s):
            raise PatchError(f'{p}: depth clamp or clip distances present')
        names.append(p.name)
    if not names:
        raise PatchError(f'{directory}: no MSL library with place()')
    return names


# ---------------------------------------------------------------------------
# Edits.

MOD_EDITS = [('mod notes;\n', 'mod notes;\nmod geo05;\n')]

GEOMETRY_EDITS = [
    ('    pub(super) fn has_trees(&self) -> bool {\n',
     '    /// GEO05: the index buffer the main pass draws from and its index\n'
     '    /// width in bytes. Read-only; segment bounds come from these bytes.\n'
     '    pub(super) fn geo05_indices(&self) -> (&Buffer, u64) {\n'
     '        let width = match self.index_type {\n'
     '            MTLIndexType::UInt16 => 2,\n'
     '            MTLIndexType::UInt32 => 4,\n'
     '        };\n'
     '        (&self.i, width)\n'
     '    }\n'
     '    pub(super) fn has_trees(&self) -> bool {\n'),
]

SCENE_EDITS = [
    ('    city: Vec<Geometry>,\n    land: Geometry,\n',
     '    city: Vec<Geometry>,\n'
     '    // GEO05: segment tables of `city`, built with it (empty when off).\n'
     '    geo: super::geo05::State,\n'
     '    land: Geometry,\n'),
    ('            block_count,\n            city: pages,\n',
     '            block_count,\n'
     '            geo: super::geo05::State::build(&pages),\n'
     '            city: pages,\n'),
    # begin_pass keeps its signature and descriptor; one optional buffer added.
    ('fn begin_pass<\'a>(\n'
     '    cmd: &\'a CommandBufferRef,\n'
     '    name: &str,\n'
     '    color: Option<&TextureRef>,\n'
     '    depth: Option<&TextureRef>,\n'
     '    measured: bool,\n'
     ') -> &\'a Encoder {\n'
     '    let pass = RenderPassDescriptor::new();\n',
     'fn begin_pass<\'a>(\n'
     '    cmd: &\'a CommandBufferRef,\n'
     '    name: &str,\n'
     '    color: Option<&TextureRef>,\n'
     '    depth: Option<&TextureRef>,\n'
     '    measured: bool,\n'
     ') -> &\'a Encoder {\n'
     '    begin_pass_vis(cmd, name, color, depth, measured, None)\n'
     '}\n'
     '// GEO05: the same descriptor, plus an optional visibility result buffer\n'
     '// (observe mode with queries, main pass only).\n'
     'fn begin_pass_vis<\'a>(\n'
     '    cmd: &\'a CommandBufferRef,\n'
     '    name: &str,\n'
     '    color: Option<&TextureRef>,\n'
     '    depth: Option<&TextureRef>,\n'
     '    measured: bool,\n'
     '    visibility: Option<&BufferRef>,\n'
     ') -> &\'a Encoder {\n'
     '    let pass = RenderPassDescriptor::new();\n'),
    ('    let e = cmd.new_render_command_encoder(pass);\n    e.set_label(name);\n    e\n}\n',
     '    if let Some(buffer) = visibility {\n'
     '        pass.set_visibility_result_buffer(Some(buffer));\n'
     '    }\n'
     '    let e = cmd.new_render_command_encoder(pass);\n    e.set_label(name);\n    e\n}\n'),
    ('        let e = pass("Survey and flight", Some(&t.image), Some(&t.depth));\n',
     '        // GEO05: measured frames only; priming snapshots keep the original loop.\n'
     '        let geo_on = measured && self.geo.active();\n'
     '        let geo_vis = if geo_on { self.geo.prepare(d) } else { None };\n'
     '        let e = match geo_vis.as_ref() {\n'
     '            Some(b) => begin_pass_vis(\n'
     '                cmd,\n'
     '                "Survey and flight",\n'
     '                Some(&t.image),\n'
     '                Some(&t.depth),\n'
     '                measured,\n'
     '                Some(b),\n'
     '            ),\n'
     '            None => pass("Survey and flight", Some(&t.image), Some(&t.depth)),\n'
     '        };\n'),
    ('        for m in &self.city {\n'
     '            e.set_render_pipeline_state(if m.facade { &pipes.facade } else { town });\n'
     '            subset(m, e, &m.scenery, |t| visible(&clip, t) && range(t, detail));\n'
     '        }\n',
     '        if geo_on {\n'
     '            // GEO05: same pages, pipelines, parent gate and triangle order.\n'
     '            // Only segments proved outside this frame\'s clip volume are omitted.\n'
     '            let started = Instant::now();\n'
     '            let [near, far] = super::geo05::depth_planes(v.vp);\n'
     '            let planes6 = [clip[0], clip[1], clip[2], clip[3], near, far];\n'
     '            let mut geo = self.geo.frame(geo_vis, v.vp, s.p, planes6);\n'
     '            for (page, m) in self.city.iter().enumerate() {\n'
     '                e.set_render_pipeline_state(if m.facade { &pipes.facade } else { town });\n'
     '                geo.page(&self.geo, e, page, m, |t| visible(&clip, t) && range(t, detail));\n'
     '            }\n'
     '            self.geo.finish(cmd, geo, started.elapsed());\n'
     '        } else {\n'
     '            for m in &self.city {\n'
     '                e.set_render_pipeline_state(if m.facade { &pipes.facade } else { town });\n'
     '                subset(m, e, &m.scenery, |t| visible(&clip, t) && range(t, detail));\n'
     '            }\n'
     '        }\n'),
]

# Strings prep_host.py and spatial31.py must still find exactly once.
FOREIGN = {'scene.rs': ['    image: Texture,', '    pub fn streaming(&self) -> bool {']}


def _once(text, old, new, what):
    n = text.count(old)
    if n != 1:
        raise PatchError(f'{what}: anchor found {n} times: {old[:70]!r}')
    return text.replace(old, new)


def _plan(root):
    """Return {path: new_text} without writing; raises on any drift."""
    root = Path(root)
    apple = root / 'graphics/src/apple'
    target = apple / 'geo05.rs'
    files = {apple / 'mod.rs': MOD_EDITS, apple / 'geometry.rs': GEOMETRY_EDITS,
             apple / 'scene.rs': SCENE_EDITS}
    for p in files:
        if not p.is_file():
            raise PatchError(f'missing {p}')
    if target.exists():
        raise PatchError(f'{target} exists: GEO05 already applied')
    if (apple / 'occ05.rs').exists() or 'mod occ05;' in (apple / 'mod.rs').read_text():
        raise PatchError('OCC05 is applied to this copy; GEO05 replaces the same city loop. Use a fresh copy.')
    out = {}
    for p, edits in files.items():
        text = p.read_text()
        if MARK in text:
            raise PatchError(f'{p}: GEO05 already applied')
        before = {f: text.count(f) for f in FOREIGN.get(p.name, [])}
        for old, new in edits:
            text = _once(text, old, new, p.name)
        for f, n in before.items():
            if text.count(f) != n:
                raise PatchError(f'{p.name}: edit would change the prep_host anchor {f!r}')
        out[p] = text
    out[target] = (HERE / 'geo05.rs').read_text()
    return out


def apply(root):
    """Patch an independent copy of D/template at `root`. Not idempotent."""
    root = Path(root).resolve()
    for master in MASTERS:
        if root == master or master in root.parents:
            raise PatchError(f'refusing to patch a master or archive: {root}')
    check_wgsl(root)
    check_rust(root)
    plan = _plan(root)
    for p, text in plan.items():
        p.write_text(text)
    return sorted(str(p.relative_to(root)) for p in plan)


if __name__ == '__main__':
    import sys
    if len(sys.argv) != 2:
        sys.exit('usage: patch.py <independent copy of D/template>')
    for name in apply(sys.argv[1]):
        print('patched', name)
