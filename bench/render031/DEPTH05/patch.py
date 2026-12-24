"""DEPTH05 · same-frame GPU HiZ city verdicts (measurement only, never skips).

apply(root)    patch an independent copy of D/template (or a D/lab copy with the
               same anchors). Refuses mother copies, refuses a second run, and
               checks every anchor in every file before writing anything.
check_msl(dir) verify the shader assumptions against the real libraries
               (D/proof/AA/*.metal): terrain fragments never discard or write
               depth, terrain clip = vp * (p - origin), the parts place() moves.

Compatible with ../prep_host.py in either order (disjoint anchors).
Runtime: SKYARC_DEPTH05=off|depth|pyramid|cull|observe|null|nullrun[+check][+all][+rows]
(options.py forwards DEPTH05=... and points SKYARC_DEPTH05_OUT at the trial).
"""
from pathlib import Path
import hashlib
import re
import sys

HERE = Path(__file__).resolve().parent
V = Path('/Volumes/SkyArcStorage')
D = V / 'Diagnostics' / 'Metal217'
MARK = 'mod depth05;'

SCENE = [
    # 1. begin_pass keeps its descriptor; begin_pass_with adds the observe hook.
    ("""fn begin_pass<'a>(
    cmd: &'a CommandBufferRef,
    name: &str,
    color: Option<&TextureRef>,
    depth: Option<&TextureRef>,
    measured: bool,
) -> &'a Encoder {
    let pass = RenderPassDescriptor::new();
""", """fn begin_pass<'a>(
    cmd: &'a CommandBufferRef,
    name: &str,
    color: Option<&TextureRef>,
    depth: Option<&TextureRef>,
    measured: bool,
) -> &'a Encoder {
    begin_pass_with(cmd, name, color, depth, measured, None)
}
// DEPTH05: the same descriptor. Only the observe arm passes `decorate`, which
// may add a visibility result buffer or store (never alter) the depth.
fn begin_pass_with<'a>(
    cmd: &'a CommandBufferRef,
    name: &str,
    color: Option<&TextureRef>,
    depth: Option<&TextureRef>,
    measured: bool,
    decorate: Option<&dyn Fn(&RenderPassDescriptorRef)>,
) -> &'a Encoder {
    let pass = RenderPassDescriptor::new();
"""),
    ("""        super::stages::attach(pass, name);
    }
    let e = cmd.new_render_command_encoder(pass);
""", """        super::stages::attach(pass, name);
    }
    if let Some(f) = decorate {
        f(pass);
    }
    let e = cmd.new_render_command_encoder(pass);
"""),
    # 2. Prepass, pyramid and verdicts right before the main pass.
    ("""        let e = pass("Survey and flight", Some(&t.image), Some(&t.depth));
""", """        // DEPTH05 (measurement only, never skips): same-frame terrain depth
        // into a private target, min pyramid and per-batch city verdicts. The
        // batch list and the terrain draws repeat the main-pass predicates.
        if self.depth05.active() {
            let d05_detail = if v.preview {
                (0.42 * v.vp.row(1).truncate().length() / 1.73205).clamp(0.42, 1.)
            } else {
                1.
            };
            let d05_origin = Vec3::new(u.origin[0], u.origin[1], u.origin[2]);
            if self.depth05.begin(d, &self.city, t.size, measured) {
                for (page, m) in self.city.iter().enumerate() {
                    for tile in &m.scenery {
                        if visible(&clip, tile) && range(tile, d05_detail) {
                            self.depth05.push(page, m, tile, d05_origin);
                        }
                    }
                }
                match pipes.d05.as_ref() {
                    Some(dp) => {
                        if let Some(e) = self.depth05.prepass(cmd) {
                            self.bind(e, &u, t);
                            e.set_depth_stencil_state(&self.opaque);
                            e.set_render_pipeline_state(&dp.ridge);
                            subset(&self.land, e, &self.land.scenery, |t| visible(&clip, t));
                            let mut d05_fine = Vec::with_capacity(geometry::SLOTS);
                            subset(&self.land, e, &self.land.tiles, |t| {
                                if !visible(&clip, t) {
                                    return false;
                                }
                                if t.center.distance_squared(focus) < geometry::DETAIL.powi(2) {
                                    if let Some(m) = self.stream.active.get(&t.id) {
                                        d05_fine.push(m);
                                        return false;
                                    }
                                }
                                true
                            });
                            e.set_render_pipeline_state(&dp.land);
                            for m in &d05_fine {
                                m.draw(e, 0..m.cut);
                            }
                            e.end_encoding();
                        }
                        self.depth05.after_prepass(cmd, Mat4::from_cols_array(&u.vp));
                    }
                    None => self.depth05.fallback("selected library has no DEPTH05 pipelines"),
                }
            }
        }
        let e = if self.depth05.decorates_main() {
            let d05 = &self.depth05;
            let decorate = |p: &RenderPassDescriptorRef| d05.decorate_main(p);
            begin_pass_with(cmd, "Survey and flight", Some(&t.image), Some(&t.depth), measured, Some(&decorate))
        } else {
            pass("Survey and flight", Some(&t.image), Some(&t.depth))
        };
"""),
    # 3. Null controls only; every other arm keeps the original loop text.
    ("""        for m in &self.city {
            e.set_render_pipeline_state(if m.facade { &pipes.facade } else { town });
            subset(m, e, &m.scenery, |t| visible(&clip, t) && range(t, detail));
        }
""", """        if self.depth05.replaces_city() {
            for (page, m) in self.city.iter().enumerate() {
                e.set_render_pipeline_state(if m.facade { &pipes.facade } else { town });
                self.depth05.draw_city(e, page, m, |t| visible(&clip, t) && range(t, detail));
            }
        } else {
        for m in &self.city {
            e.set_render_pipeline_state(if m.facade { &pipes.facade } else { town });
            subset(m, e, &m.scenery, |t| visible(&clip, t) && range(t, detail));
        }
        }
"""),
    # 4. Observe: per-batch error check right after the main-pass terrain.
    ("""        e.set_render_pipeline_state(&pipes.land);
        for (_, m) in &fine {
            m.draw(e, 0..m.cut);
        }
""", """        e.set_render_pipeline_state(&pipes.land);
        for (_, m) in &fine {
            m.draw(e, 0..m.cut);
        }
        if self.depth05.probes() {
            if let Some(dp) = pipes.d05.as_ref() {
                self.depth05.probe(e, &self.city, &dp.town_probe, &dp.facade_probe, &self.alpha);
            }
            e.set_depth_stencil_state(&self.opaque);
        }
"""),
    # 5. Optional depth comparison and slot hand-off after the main pass.
    ("""        e.end_encoding();
        let e = pass("Edge AA and grade", Some(&t.color), None);
""", """        e.end_encoding();
        if self.depth05.active() {
            self.depth05.after_main(cmd, &t.depth);
        }
        let e = pass("Edge AA and grade", Some(&t.color), None);
"""),
    ("""    district: Texture,
    cell: Option<([f32; 2], TimeOfDay)>,
}
""", """    district: Texture,
    cell: Option<([f32; 2], TimeOfDay)>,
    depth05: super::depth05::Depth05,
}
"""),
    ("""            first_city: Some(q.to_owned()),
        })
    }
""", """            first_city: Some(q.to_owned()),
            depth05: super::depth05::Depth05::new(d),
        })
    }
"""),
]

GEOMETRY = [
    ("""    pub above_water: MirrorFlags,
    pub facade: bool,
}
""", """    pub above_water: MirrorFlags,
    pub facade: bool,
    /// DEPTH05: world box and unknown flag per scenery tile (empty when off).
    pub(super) d05: Vec<[f32; 7]>,
}
"""),
    ("""        let count = m.vertices.len();
        let above_water = MirrorFlags::new(&m, facade);
""", """        let count = m.vertices.len();
        let above_water = MirrorFlags::new(&m, facade);
        let d05 = super::depth05::boxes(&m);
"""),
    ("""            above_water,
            facade,
        })
""", """            above_water,
            facade,
            d05,
        })
"""),
    ("""    pub(super) fn has_trees(&self) -> bool {
""", """    /// DEPTH05: one indexed draw whose count and first index come from
    /// `args` (20-byte MTLDrawIndexedPrimitivesIndirectArguments). Same
    /// vertex buffer, index buffer and index type as `draw`.
    pub(super) fn draw_indirect05(&self, enc: &RenderCommandEncoderRef, args: &metal::BufferRef, offset: u64) {
        enc.set_vertex_buffer(0, Some(&self.v), 0);
        enc.draw_indexed_primitives_indirect(MTLPrimitiveType::Triangle, self.index_type, &self.i, 0, args, offset);
    }
    pub(super) fn has_trees(&self) -> bool {
"""),
]

PIPELINE = [
    ("""    pub post: Pipe,
}
""", """    pub post: Pipe,
    pub d05: Option<super::depth05::Pipes>,
}
"""),
    ("""            post: make(d, &post, "vs", "fs", false)?,
        })
""", """            post: make(d, &post, "vs", "fs", false)?,
            d05: depth05_pipes(d, &shader),
        })
"""),
    ("""pub(super) struct Programs {
""", """// DEPTH05: the terrain prepass uses this library's own ridge_vs and land_vs
// with no fragment stage (ridge_fs and terrain_fs never discard or write
// depth; patch.check_msl verifies). Probes keep colour writes off and run an
// empty fragment function. Built only when SKYARC_DEPTH05 selects a mode.
fn depth05_probe(d: &DeviceRef, lib: &LibraryRef, probe: &LibraryRef, vs: &str) -> Result<Pipe, String> {
    let p = RenderPipelineDescriptor::new();
    p.set_label(&format!("{vs} + depth05_probe_fs"));
    p.set_vertex_function(Some(&*lib.get_function(vs, None)?));
    p.set_vertex_descriptor(descriptors(vs));
    p.set_depth_attachment_pixel_format(DEPTH);
    p.set_fragment_function(Some(&*probe.get_function("depth05_probe_fs", None)?));
    let a = p.color_attachments().object_at(0).unwrap();
    a.set_pixel_format(COLOR);
    a.set_write_mask(MTLColorWriteMask::None);
    d.new_render_pipeline_state(&p)
        .map_err(|e| format!("{vs} + depth05_probe_fs: {e}"))
}
fn depth05_pipes(d: &DeviceRef, shader: &LibraryRef) -> Option<super::depth05::Pipes> {
    if !super::depth05::wanted() {
        return None;
    }
    let built = (|| -> Result<super::depth05::Pipes, String> {
        let probe = d.new_library_with_source(super::depth05::PROBE_MSL, &CompileOptions::new())?;
        Ok(super::depth05::Pipes {
            ridge: make(d, shader, "ridge_vs", "", false)?,
            land: make(d, shader, "land_vs", "", false)?,
            town_probe: depth05_probe(d, shader, &probe, "settlement_vs")?,
            facade_probe: depth05_probe(d, shader, &probe, "facade_vs")?,
        })
    })();
    built.map_err(|e| eprintln!("DEPTH05 FALLBACK pipelines: {e}")).ok()
}
pub(super) struct Programs {
"""),
]

MOD = [("mod ray;\n", "mod ray;\nmod depth05;\n")]

FILES = {
    'graphics/src/apple/scene.rs': SCENE,
    'graphics/src/apple/geometry.rs': GEOMETRY,
    'graphics/src/apple/pipeline.rs': PIPELINE,
    'graphics/src/apple/mod.rs': MOD,
}
NEW = 'graphics/src/apple/depth05.rs'


def _guard(root: Path):
    r = root.resolve()
    if not r.is_dir():
        raise RuntimeError(f'{r} is not a directory')
    parts = r.parts
    if 'Sprint217' in parts:
        raise RuntimeError(f'refusing Sprint217 archive {r}')
    if r == V / 'Workspace' or (V / 'Workspace') in r.parents:
        raise RuntimeError(f'refusing workspace tree {r}')
    for name in ('template', 'frozen', 'lab', 'proof'):
        mother = D / name
        if r == mother or mother in r.parents:
            raise RuntimeError(f'refusing mother copy {r}')
    return r


def _strip(text: str) -> str:
    # Drop comments, string and char literals well enough for these files.
    text = re.sub(r'//[^\n]*', '', text)
    text = re.sub(r'r#".*?"#', '""', text, flags=re.S)
    text = re.sub(r'"(?:\\[\s\S]|[^"\\])*"', '""', text)
    return re.sub(r"'(?:\\.|[^'\\\n])'", "''", text)


def _net(text: str):
    t = _strip(text)
    return tuple(t.count(o) - t.count(c) for o, c in ('()', '[]', '{}'))


def _balanced(text: str) -> bool:
    depth = {'(': 0, '[': 0, '{': 0}
    pair = {')': '(', ']': '[', '}': '{'}
    for ch in _strip(text):
        if ch in depth:
            depth[ch] += 1
        elif ch in pair:
            depth[pair[ch]] -= 1
            if depth[pair[ch]] < 0:
                return False
    return all(v == 0 for v in depth.values())


def apply(root):
    """Patch one independent copy. Returns a summary dict; raises on any drift."""
    r = _guard(Path(root))
    src = HERE / 'depth05.rs'
    if not src.is_file():
        raise RuntimeError(f'missing {src}')
    if (r / NEW).exists():
        raise RuntimeError(f'{r / NEW} exists: DEPTH05 already applied?')
    texts = {}
    for rel, edits in FILES.items():
        p = r / rel
        if not p.is_file():
            raise RuntimeError(f'missing {p}')
        s = p.read_text()
        if 'depth05' in s.lower():
            raise RuntimeError(f'{p} already mentions depth05')
        for old, new in edits:
            n = s.count(old)
            if n != 1:
                raise RuntimeError(f'{rel}: anchor found {n} times:\n{old}')
            if _net(old) != _net(new):
                raise RuntimeError(f'{rel}: edit changes bracket balance:\n{old}')
            s = s.replace(old, new)
        if not _balanced(s):
            raise RuntimeError(f'{rel}: unbalanced brackets after patch')
        texts[rel] = s
    body = src.read_text()
    if not _balanced(body):
        raise RuntimeError('depth05.rs: unbalanced brackets')
    for rel, s in texts.items():
        (r / rel).write_text(s)
    (r / NEW).write_text(body)
    return {
        'root': str(r),
        'files': sorted(texts) + [NEW],
        'depth05.rs sha256': hashlib.sha256(body.encode()).hexdigest(),
        'env': 'SKYARC_DEPTH05=off|depth|pyramid|cull|observe|null|nullrun[+check][+all][+rows]',
    }


# ----------------------------------------------------------------- MSL checks
SIG = re.compile(r'^(?:(?:vertex|fragment|kernel)\s+)?[A-Za-z_][\w:]*(?:<[^\n>]*>)?\s+(\w+)\($', re.M)
PLACE_PARTS = sorted(['== 4.0', '== 88.0', '== 87.0', '>= 70.0', '< 84.0', '> 9.5', '< 58.0', '== 6.0'])


def functions(src: str) -> dict:
    out = {}
    for m in SIG.finditer(src):
        name = m.group(1)
        i = src.find('{', m.end())
        close = src.find(')', m.end())
        if i < 0 or close < 0 or src.find(';', m.end(), i) >= 0:
            continue
        depth, j = 0, i
        while j < len(src):
            if src[j] == '{':
                depth += 1
            elif src[j] == '}':
                depth -= 1
                if depth == 0:
                    break
            j += 1
        out[name] = src[m.start():j + 1]
    return out


def reach(funcs: dict, entry: str) -> set:
    seen, todo = {entry}, [entry]
    while todo:
        body = funcs[todo.pop()]
        for name in funcs:
            if name not in seen and re.search(r'\b' + name + r'\(', body):
                seen.add(name)
                todo.append(name)
    return seen


def check_msl(directory):
    """Raise if any library breaks a DEPTH05 assumption; return per-file notes."""
    d = Path(directory)
    libs = sorted(p for p in d.glob('*.metal') if p.name != 'post.metal')
    if not libs:
        raise RuntimeError(f'no libraries in {d}')
    notes, places = {}, {}
    for p in libs:
        src = p.read_text()
        f = functions(src)
        need = ['ridge_vs', 'land_vs', 'ridge_fs', 'terrain_fs', 'settlement_vs', 'facade_vs', 'land_fs', 'facade_fs', 'place', 'unpack_survey']
        missing = [n for n in need if n not in f]
        if missing:
            raise RuntimeError(f'{p.name}: missing {missing}')
        note = {}
        # Terrain fragments: depth-only prepass must cover exactly what the main pass writes.
        for fs in ('ridge_fs', 'terrain_fs'):
            r = reach(f, fs)
            bad = [n for n in r if 'discard_fragment' in f[n]]
            if bad or '[[depth(' in f[fs]:
                raise RuntimeError(f'{p.name}: {fs} discards or writes depth via {bad}')
        # City fragments: a discard would only make the probe count more (conservative).
        note['city_fs_discard'] = sorted(n for fs in ('land_fs', 'facade_fs') for n in reach(f, fs) if 'discard_fragment' in f[n])
        # Terrain clip = vp * (p - origin), no other displacement.
        for vs in ('ridge_vs', 'land_vs'):
            b = f[vs]
            if not (re.search(r'= g\.origin;', b) and re.search(r'= g\.vp;', b) and re.search(r'_e\d+ \* metal::float4\(p_\d+, 1\.0\)', b)):
                raise RuntimeError(f'{p.name}: {vs} clip is not vp * (p - origin)')
            if 'place(' in b:
                raise RuntimeError(f'{p.name}: {vs} calls place()')
        # Parts moved by place(): must equal depth05::displaced().
        pb = f['place']
        cut = re.search(r'metal::float3 (p_\d+) = _e\d+ - _e\d+\.xyz;', pb)
        if not cut:
            raise RuntimeError(f'{p.name}: place() final position not found')
        head, tail = pb[:cut.start()], pb[cut.end():]
        parts = sorted(set(re.findall(r'v_\d+\.part ((?:==|>=|<=|>|<) [\d.]+)', head)))
        # '>= 79.0' only picks the swell strength inside the 70..84 branch.
        if parts != sorted(PLACE_PARTS + ['>= 79.0']):
            raise RuntimeError(f'{p.name}: place() moves parts {parts} != {PLACE_PARTS}')
        writes = (len(re.findall(r'\bworld_1 = ', head)), len(re.findall(r'\bworld_1\.[xyz] = ', head)))
        if writes != (6, 2) or re.search(r'\bworld_1(?:\.[xyz])? = ', tail):
            raise RuntimeError(f'{p.name}: place() position writes {writes} changed')
        if not re.search(r'= g\.vp;[\s\S]*_e\d+ \* metal::float4\(' + cut.group(1) + r', 1\.0\)', tail):
            raise RuntimeError(f'{p.name}: place() clip is not vp * (world - origin)')
        for vs in ('settlement_vs', 'facade_vs'):
            if 'place(' not in f[vs]:
                raise RuntimeError(f'{p.name}: {vs} no longer uses place()')
        if 'metal::int4(a_2.normal_material.xyz, 127)' not in f['facade_vs'] and not re.search(r'normal_material\.xyz, 127\)', f['facade_vs']):
            raise RuntimeError(f'{p.name}: facade_vs no longer packs class 127 (part 3.5)')
        if '(tag_1 == 127) ? 3.5' not in f['unpack_survey'] and not re.search(r'== 127\) \? 3\.5', f['unpack_survey']):
            raise RuntimeError(f'{p.name}: unpack_survey 127 -> 3.5 changed')
        places[p.name] = hashlib.sha256(re.sub(r'\b_e\d+\b|\bv_\d+\b', '_', pb).encode()).hexdigest()[:16]
        note['place'] = places[p.name]
        notes[p.name] = note
    notes['place_identical_across_libraries'] = len(set(places.values())) == 1
    return notes


if __name__ == '__main__':
    if len(sys.argv) == 3 and sys.argv[1] == 'check_msl':
        print(check_msl(sys.argv[2]))
    elif len(sys.argv) == 2:
        print(apply(sys.argv[1]))
    else:
        raise SystemExit('usage: patch.py <copy root> | patch.py check_msl <dir>')
