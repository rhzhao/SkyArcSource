"""V3: explicit, untimed, VO-only. Import and apply after C03, on a D/work clone."""
from pathlib import Path

HERE = Path(__file__).resolve().parent
WORK = Path("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/work")
MAIN = '        let e = pass("Survey and flight", Some(&t.image), Some(&t.depth));'
BEFORE = """        // V3-219 observer: no state from the witness encoder flows into the main pass.
        if measured && self.v3_active && !map && !v.map && !v.preview {
            if let Some(mut probe) = self.v3_probe.take() {
                probe.pending = Some((|| {
                    if !v.vp.is_finite() || !v.rays || hardware.is_none() {
                        return Err("invalid VO camera or missing hardware RT".to_owned());
                    }
                    let mut slots = Vec::new();
                    let mut bad_parent = false;
                    for (page, m) in self.city.iter().enumerate() {
                        m.visit219(page, &u.vp, &u.origin,
                            |tile| visible(&clip, tile) && range(tile, 1.),
                            |parent, r| {
                                if page != r.page || !m.facade || parent.end > m.len ||
                                    m.scenery.get(r.tile).is_none_or(|t| t.far != parent) {
                                    bad_parent = true;
                                    return;
                                }
                                slots.push(super::v3::Slot {
                                    page, tile:r.tile, parent, first:r.first, count:r.count,
                                    bounds:r.bounds, plane:r.plane,
                                });
                            });
                    }
                    if bad_parent { return Err("V3 wrong parent or PSO".to_owned()); }
                    probe.issue(d, cmd, t.size, v.period, slots, &self.city, pipes, &self.alpha, |e| {
                        self.bind(e, &u, t);
                        e.set_fragment_texture(8, Some(&t.mirror));
                    }, /* VB replay */ )
                })());
                self.v3_probe = Some(probe);
            }
        }
"""
CANCEL = """                if scene.v3_active {
                    if let Some(mut probe) = scene.v3_probe.take() {
                        probe.fail("drawable canceled before submission");
                        if let Some(t) = trial.as_mut() { t.interrupt(); }
                    }
                }
"""
FINISH = """            // V3-219: include the very last submitted frame. No extra waits.
            if let Some(scene) = &mut self.scene {
                if let Some(probe) = scene.v3_probe.as_mut() {
                    if let Err(why) = probe.finish(cmd, scene.experiment218) {
                        probe.fail(&why);
                        t.interrupt();
                        scene.v3_probe = None;
                    } else if probe.sealed() {
                        scene.v3_probe = None;
                    }
                } else if super::v3::requested() {
                    // Explicit request but setup failed. No partial collection.
                    t.interrupt();
                }
            }
"""


def one(src, old, new):
    if src.count(old) != 1:
        raise ValueError(f"V3 anchor drift {old[:90]!r}")
    return src.replace(old, new)


def hooks(mod, scene, render, vb=False):
    if 'mod v3;' in mod or 'v3_probe' in scene or 'V3-219' in render:
        raise ValueError("V3 already installed")
    for key in ('alpha: depth(d, false, true),','opaque: depth(d, true, true),',
                'MTLCompareFunction::GreaterEqual','z.set_depth_write_enabled(write);',
                'if mode != CityMode::Observe','subset(m, e, &m.scenery, selected);'):
        if scene.count(key) != 1:
            raise ValueError('V3 main depth/order contract drift: '+key)
    mod = one(mod, 'mod scene;\n', 'mod scene;\nmod v3;\n')
    field = '    pub(super) experiment218: super::lab218::Stats,'
    init = '            experiment218: Default::default(),'
    scene = one(scene, field, field+'\n    pub(super) v3_probe: Option<Box<super::v3::Probe>>,\n    pub(super) v3_active: bool,')
    scene = one(scene, init, init+'\n            v3_probe: super::v3::Probe::open(d).map(Box::new),\n            v3_active: false,')
    before = one(BEFORE, '/* VB replay */', '''|observer, stamp, queries| {
                        self.hiz_observe219(observer, d, cmd, t, &u, pipes, focus,
                            |tile| visible(&clip, tile), stamp, queries)
                    },''' if vb else '')
    scene = one(scene, MAIN, before+MAIN)
    cancel = '                scene.cancel_uploads(cmd);\n'
    finish = '            t.diagnostic_finished(cmd);\n'
    entry = '            scene.encode(\n'
    render = one(render,entry,'''            scene.v3_active = scene.v3_probe.is_some() && trial.as_ref().is_some_and(|t| t.diagnostic);
'''+entry)
    render = one(render,cancel,cancel+CANCEL)
    render = one(render,finish,finish+FINISH)
    return {'mod.rs': mod, 'scene.rs': scene, 'render.rs': render}


def _target(root):
    root = Path(root).resolve(strict=True)
    if WORK not in root.parents:
        raise ValueError("only D/work clones")
    apple = root / 'graphics/src/apple'
    if apple.resolve(strict=True) != apple:
        raise ValueError("linked target")
    return apple


def _install(root, vb):
    apple = _target(root)
    def read(name):
        path = apple / name
        if path.is_symlink() or path.stat().st_nlink != 1:
            raise ValueError(f"linked source {path}")
        return path.read_text()
    geometry, scene = read('geometry.rs'),read('scene.rs')
    if 'fn visit219' not in geometry or '// V219 city begin' not in scene or '// V219 city end' not in scene:
        raise ValueError('install V1 first')
    trial = read("trial.rs")
    if 'pub fn diagnostic_finished(&mut self, cmd: &CommandBufferRef) {\n        cmd.wait_until_completed();' not in trial:
        raise ValueError('V3 diagnostic completion drift')
    if 'facade: pipe("facade_vs", "facade_fs")?' not in read("pipeline.rs"):
        raise ValueError('V3 facade PSO drift')
    changed = hooks(read('mod.rs'),scene,read('render.rs'),vb)
    changed['v219.rs'], changed['scene.rs'] = tap(read('v219.rs'), changed['scene.rs'])
    additions = {name:(HERE/name).read_text() for name in ('v3.rs','v3_core.rs')}
    if vb:
        if 'fn hiz_query219' not in geometry or 'fn hiz_observe219' not in scene:
            raise ValueError('install V2 adapter first')
        changed['geometry.rs'], additions = vb_sources(geometry, additions)
    for name in additions:
        if (apple/name).exists() or (apple/name).is_symlink():
            raise ValueError(f"existing V3 source {name}")
    for name, text in additions.items():
        with (apple/name).open("x") as f:
            f.write(text)
    for name, text in changed.items():
        (apple/name).write_text(text)
    return list(additions)+list(changed)


def apply(root: Path):
    return _install(root,False)


def apply_hooks(root: Path):
    return apply(root)


OBSERVE = """fn observe(record: Record) {
    V3_RECORDS.with(|r| {
        if let Some(out) = r.borrow_mut().as_mut() { out.push(record); }
    });
}
// Only the synchronous CPU visit between the two V1 markers is tapped.
std::thread_local! {
    static V3_RECORDS: std::cell::RefCell<Option<Vec<Record>>> =
        const { std::cell::RefCell::new(None) };
}
pub(crate) fn v3_begin() {
    V3_RECORDS.with(|r| *r.borrow_mut() = Some(Vec::new()));
}
pub(crate) fn v3_end() -> Option<Vec<Record>> {
    V3_RECORDS.with(|r| r.borrow_mut().take())
}"""


def tap(src, scene):
    src = one(src, 'fn observe(_record: Record) {}', OBSERVE)
    scene = one(scene, '// V219 city begin', '''let v3_tap = measured && self.v3_active && self.v3_probe.as_ref().is_some_and(|p| p.pending.is_some());
        if v3_tap { geometry::v219::v3_begin(); }
        // V219 city begin''')
    scene = one(scene, '// V219 city end', '''if v3_tap {
            let observed = geometry::v219::v3_end();
            if let Some(probe) = self.v3_probe.as_mut() {
                probe.check_visit(observed.as_deref());
            }
        }
        // V219 city end''')
    return src, scene


INDIRECT = """    // V3 diagnostic only. IndexStart is an element offset in the 20-byte command.
    pub(super) fn v3_indirect(&self,e:&RenderCommandEncoderRef,args:&metal::BufferRef,offset:u64) {
        e.set_vertex_buffer(0, Some(&self.v), 0);
        e.draw_indexed_primitives_indirect(MTLPrimitiveType::Triangle,self.index_type,
            &self.i,0,args,offset);
    }

"""


def vb_sources(geometry, additions):
    anchor = '    pub fn draw(&self, enc: &RenderCommandEncoderRef, ix: Range<u32>) {'
    geometry = one(geometry, anchor, INDIRECT+anchor)
    src = additions['v3.rs']
    for a,b in [
        ('// VB module', '#[path = "v3_vb.rs"] mod vb;\nuse super::hiz219;'),
        ('// VB pending','vb:Option<vb::Frame>,'),
        ('// VB device','vb:Option<vb::State>,'),
        ('''            let _ = d;
            if hiz != 0 {
                return Err("V-B not installed".into());
            }''','''            let vb = match hiz {
                0 => None,
                1 => Some(vb::State::new(d,&dir)?),
                _ => return Err("duplicate --v3-hiz".into()),
            };'''),
        ('/* VB init */','vb,'),
        ('// VB callback','replay:impl FnOnce(&hiz219::Observer,[u32;4],&[hiz219::Query])->Result<hiz219::Observation,String>,'),
        ('// VB issue','''let vb=if let Some(state)=&self.vb {
            state.issue(d,cmd,size,self.serial+1,&slots,city,pipes,readonly,&bind,&color,replay)?
        }else{None};'''),
        ('/* VB result */','vb,'),
        ('// VB finish','''if let Some(state)=&mut self.vb {
            state.finish(cmd,serial,&p.slots,&p.batches,p.vb)?;
        }'''),
        ('let _ = self.rows.flush();','if let Some(state)=&mut self.vb {state.flush();}\n        let _ = self.rows.flush();'),
        ('let mode = "VO";','let mode = if self.vb.is_some(){"VB"}else{"VO"};'),
    ]:
        src = one(src,a,b)
    additions['v3.rs']=src
    additions.update({name:(HERE/name).read_text() for name in ('v3_vb.rs','indirect.rs','indirect.metal')})
    return geometry, additions


def apply_vb(root: Path):
    return _install(root,True)
