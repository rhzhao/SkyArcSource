"""OCC05 · main-view city batch rejection from current-frame data.

apply(root) patches an independent copy of D/template (root = the copy's top
directory, containing graphics/). It refuses a second application and any
anchor drift. check_msl(directory) verifies the place() assumptions in every
MSL library the run will load (D/proof/AA, D/proof/M03stable).

Runtime switches (read once per process; unknown values mean off):
  SKYARC_OCC05=off|observe|skip
  SKYARC_OCC05_TERRAIN=off|observe|skip
  SKYARC_OCC05_OUT=<existing directory>
"""
from pathlib import Path
import re

HERE = Path(__file__).resolve().parent
MARK = 'OCC05'

# place() must move positions only in these branches. The static-part
# whitelist in occ05.rs (0 1 3 3.5 7 8 9 85 86 89 90) excludes all of them.
PLACE_CONDITIONS = {
    ('<', 58.0), ('<', 84.0), ('==', 3.5), ('==', 4.0), ('==', 6.0), ('==', 7.0),
    ('==', 86.0), ('==', 87.0), ('==', 88.0), ('==', 89.0), ('>', 9.5),
    ('>=', 70.0), ('>=', 79.0),
}
_PART = re.compile(r'\.part\s*(==|>=|<=|<|>)\s*([0-9]+(?:\.[0-9]*)?)')
_WORLD = re.compile(r'\bworld(?:_\d+)?(?:\.[xyz])?\s*(?:\+=|=(?!=))')


class PatchError(RuntimeError):
    pass


V = Path('/Volumes/SkyArcStorage')
MASTERS = [V / 'Diagnostics/Metal217' / n for n in ('template', 'frozen', 'lab', 'proof')] + [
    V / 'Diagnostics/Sprint217', V / 'Deliveries/Sprint217', V / 'Workspace/SkyArcEngine']


def _region(text, start, stop, what):
    if text.count(start) != 1:
        raise PatchError(f'{what}: expected one {start!r}, found {text.count(start)}')
    a = text.index(start)
    b = text.find(stop, a + len(start))
    if b < 0:
        raise PatchError(f'{what}: end of place() not found')
    return text[a:b]


def _check_place(region, writes, what):
    found = {(o, float(v)) for o, v in _PART.findall(region)}
    if found != PLACE_CONDITIONS:
        raise PatchError(f'{what}: place() part branches changed: {sorted(found ^ PLACE_CONDITIONS)}')
    n = len(_WORLD.findall(region))
    if n != writes:
        raise PatchError(f'{what}: place() has {n} position writes, expected {writes}')


def check_wgsl(root):
    p = Path(root) / 'graphics/shaders/scene.wgsl'
    _check_place(_region(p.read_text(), 'fn place(v:MeshIn)->Surface{', '\nfn ', str(p)), 7, str(p))


def check_msl(directory):
    """Verify every *.metal with a place() in `directory`. Returns the names."""
    names = []
    for p in sorted(Path(directory).glob('*.metal')):
        s = p.read_text()
        if 'Surface place(' not in s:
            continue
        _check_place(_region(s, 'Surface place(', '\nmetal::float4 landscape(', str(p)), 8, str(p))
        names.append(p.name)
    if not names:
        raise PatchError(f'{directory}: no MSL library with place()')
    return names


def _once(text, old, new, what):
    n = text.count(old)
    if n != 1:
        raise PatchError(f'{what}: anchor found {n} times: {old[:70]!r}')
    return text.replace(old, new)


MOD_EDITS = [('mod notes;\n', 'mod notes;\nmod occ05;\n')]

GEOMETRY_EDITS = [
    ('    pub above_water: MirrorFlags,\n    pub facade: bool,\n}\n',
     '    pub above_water: MirrorFlags,\n    pub facade: bool,\n'
     '    /// OCC05: world bounds per scenery tile, empty unless SKYARC_OCC05 is set.\n'
     '    pub occ: Vec<[f32; 6]>,\n}\n'),
    ('        let above_water = MirrorFlags::new(&m, facade);\n',
     '        let above_water = MirrorFlags::new(&m, facade);\n'
     '        let occ = super::occ05::tile_boxes(&m.vertices, &m.indices, &m.scenery, facade);\n'),
    ('            above_water,\n            facade,\n        })\n',
     '            above_water,\n            facade,\n            occ,\n        })\n'),
]

SCENE_EDITS = [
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
     '    begin_pass_with(cmd, name, color, depth, measured, None)\n'
     '}\n'
     '// OCC05: the same descriptor, plus an optional visibility result buffer\n'
     '// (observe mode only, main pass only).\n'
     'fn begin_pass_with<\'a>(\n'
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
    ('    district: Texture,\n    cell: Option<([f32; 2], TimeOfDay)>,\n}\n',
     '    district: Texture,\n    cell: Option<([f32; 2], TimeOfDay)>,\n'
     '    occ: super::occ05::State,\n}\n'),
    ('            first_city: Some(q.to_owned()),\n',
     '            first_city: Some(q.to_owned()),\n'
     '            occ: super::occ05::State::new(),\n'),
    ('        /// `vp`, `local`: main-pass matrix and camera in its coordinates (as\n',
     '        /// OCC05: the eye test of `hidden`, shared with the city horizon tier.\n'
     '        pub(crate) fn eye_clear(&self, eye: Vec3) -> bool {\n'
     '            self.clear(eye)\n'
     '        }\n\n'
     '        /// `vp`, `local`: main-pass matrix and camera in its coordinates (as\n'),
    ('        let e = pass("Survey and flight", Some(&t.image), Some(&t.depth));\n',
     '        // OCC05: only measured frames; priming snapshots keep the original loop.\n'
     '        let occ_on = measured && self.occ.mode() != super::occ05::Mode::Off;\n'
     '        let occ_vis = if occ_on {\n'
     '            let slots: usize = self.city.iter().map(|m| m.scenery.len()).sum();\n'
     '            self.occ.prepare(d, slots)\n'
     '        } else {\n'
     '            None\n'
     '        };\n'
     '        let e = match occ_vis.as_ref() {\n'
     '            Some(b) => begin_pass_with(\n'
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
     '        if occ_on {\n'
     '            // OCC05: same pipelines, page order and triangle order. Tiles are\n'
     '            // rejected only from this frame\'s matrix, bounds and terrain.\n'
     '            let started = Instant::now();\n'
     '            let [near, far] = super::occ05::depth_planes(v.vp);\n'
     '            let planes6 = [clip[0], clip[1], clip[2], clip[3], near, far];\n'
     '            let lowest = |a: glam::Vec2, b: glam::Vec2| self.relief.lowest(a, b);\n'
     '            let terrain = self.occ.terrain() != super::occ05::Tier::Off\n'
     '                && !map\n'
     '                && !v.preview\n'
     '                && absolute.is_finite()\n'
     '                && absolute.y >= 64.\n'
     '                && self.relief.eye_clear(absolute);\n'
     '            let reach = if cutoff.is_finite() { cutoff * 0.999 } else { 40000. };\n'
     '            let mut horizon = if terrain {\n'
     '                super::occ05::Horizon::new(absolute, reach, &lowest)\n'
     '            } else {\n'
     '                None\n'
     '            };\n'
     '            let mut occ = self.occ.frame(occ_vis);\n'
     '            for (page, m) in self.city.iter().enumerate() {\n'
     '                e.set_render_pipeline_state(if m.facade { &pipes.facade } else { town });\n'
     '                occ.page(e, page, m, s.p, &planes6, horizon.as_mut(), |t| {\n'
     '                    visible(&clip, t) && range(t, detail)\n'
     '                });\n'
     '            }\n'
     '            let bins = horizon.as_ref().map_or(0, |h| h.built);\n'
     '            drop(horizon);\n'
     '            self.occ.finish(cmd, occ, started.elapsed(), bins);\n'
     '        } else {\n'
     '            for m in &self.city {\n'
     '                e.set_render_pipeline_state(if m.facade { &pipes.facade } else { town });\n'
     '                subset(m, e, &m.scenery, |t| visible(&clip, t) && range(t, detail));\n'
     '            }\n'
     '        }\n'),
]


def _plan(root):
    """Return {path: new_text} without writing; raises on any drift."""
    root = Path(root)
    apple = root / 'graphics/src/apple'
    target = apple / 'occ05.rs'
    files = {apple / 'mod.rs': MOD_EDITS, apple / 'geometry.rs': GEOMETRY_EDITS,
             apple / 'scene.rs': SCENE_EDITS}
    for p in files:
        if not p.is_file():
            raise PatchError(f'missing {p}')
    if target.exists():
        raise PatchError(f'{target} exists: OCC05 already applied')
    out = {}
    for p, edits in files.items():
        text = p.read_text()
        if MARK in text or 'occ05' in text:
            raise PatchError(f'{p}: OCC05 already applied')
        for old, new in edits:
            text = _once(text, old, new, p.name)
        out[p] = text
    out[target] = (HERE / 'occ05.rs').read_text()
    return out


def apply(root):
    """Patch an independent copy of D/template at `root`. Not idempotent."""
    root = Path(root).resolve()
    for master in MASTERS:
        if root == master or master in root.parents:
            raise PatchError(f'refusing to patch a master or archive: {root}')
    check_wgsl(root)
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
