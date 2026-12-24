"""V3: explicit, untimed, VO-only. Offline source transform. Writes only under this job’s tmp."""
import hashlib
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
WORK = Path("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/work")
MAIN = '        let e = pass("Survey and flight", Some(&t.image), Some(&t.depth));'
BEFORE = """        // V3-219 observer: no state from the witness encoder flows into the main pass.
        if measured && self.v3_active && !map && !v.map && !v.preview {
            if let Some(mut probe) = self.v3_probe.take() {
                probe.pending = Some((|| {
                    if !v.vp.is_finite() || !v.rays || hardware.is_none() ||
                        geometry::v219::View::new(&u.vp,&u.origin).is_none() {
                        return Err("invalid VO camera or missing hardware RT".to_owned());
                    }
                    let mut slots = Vec::new();
                    let mut parents=Vec::new();
                    let mut expected=Vec::new();
                    let mut summary=super::v3::Summary::default();
                    let mut bad_parent = false;
                    for (page, m) in self.city.iter().enumerate() {
                        let runs=summary.page(page,m.generation219(),m.main_index_bytes219(),
                            m.scenery.iter().enumerate().filter_map(|(i,tile)| {
                                if !visible(&clip,tile) || !range(tile,1.) {return None;}
                                if page!=0 {parents.push((page,i,tile.far.clone()));}
                                Some((i,tile.far.clone(),tile.reach.to_bits()))
                            }))?;
                        expected.extend(runs.into_iter().map(|ix|super::v3::Draw {
                            object:m as *const Geometry as usize, generation:m.generation219(),
                            width:u64::from(m.main_index_bytes219()), range:ix,
                        }));
                        if page==0 && !m.facade {continue;}
                        if !m.facade || m.cuts219().is_none() {
                            return Err(format!("V3 missing cuts on page {page}"));
                        }
                        if !m.visit219(page, &u.vp, &u.origin,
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
                            }) {
                            return Err(format!("V3 invalid visit page {page}"));
                        }
                    }
                    if bad_parent { return Err("V3 wrong parent or PSO".to_owned()); }
                    probe.issue(d, cmd, &u, t.size, v.period, self.experiment218.library, slots, summary, expected, &parents, &self.city, pipes, &self.alpha, |e| {
                        // Same VS globals, ridge sampler, block table and lengths.
                        // No fragment execution, acceleration structure or RT lookup.
                        send(e,&u);
                        self.inputs.bind(e);
                        let sizes=hardware.unwrap().1.sizes_for(self.block_count,
                            u.flap[3]>0.5,u.seat[2]< -5.0);
                        e.set_vertex_bytes(20,12,sizes.as_ptr().cast());
                    }, /* VB replay */ )
                })());
                self.v3_probe = Some(probe);
            }
        }
"""
CANCEL = """            if super::v3::launched() {
                self.abort_v3("drawable canceled before submission");
                if let Some(t) = trial.as_mut() { t.interrupt(); }
            }
"""
FINISH = """            // V3-219: include the very last submitted frame. No extra waits.
            if super::v3::launched() {
                if let Some(scene) = &mut self.scene {
                    if let Some(mut probe) = scene.v3_probe.take() {
                        if let Err(why) = probe.finish(cmd, scene.experiment218, scene.v3_city()) {
                            probe.fail(&why);
                            scene.v3_close(&why);
                            t.interrupt();
                        } else {
                            scene.v3_probe=Some(probe);
                        }
                    } else {
                        scene.v3_close("missing probe or interrupted setup");
                        t.interrupt();
                    }
                } else {
                    super::v3::abort("missing scene");
                    t.interrupt();
                }
            }
"""
ENTRY = """            scene.v3_active = super::v3::requested() && trial.as_ref().is_some_and(|t| t.diagnostic);
            if scene.v3_active && scene.v3_probe.is_none() {
                scene.v3_probe = super::v3::Probe::open(&self.d).map(Box::new);
            }
"""
CLOSE = """
impl Scene {
    pub(super) fn v3_city(&self)->&[Geometry]{ &self.city }
    pub(super) fn v3_close(&mut self,why:&str) {
        self.v3_active=false;
        if let Some(mut probe)=self.v3_probe.take() {probe.fail(why);}
        super::v3::abort(why);
        if let Some((p,_))=self.rt.as_mut(){p.v3_depth=None; /* VB release */}
        for p in self.daylight.iter_mut().chain(self.clear_dusk.iter_mut()) {
            p.v3_depth=None; /* VB release */
        }
        #[cfg(any(target_os = "ios", test))]
        if let Some(p)=self.nocturnal.as_mut(){p.v3_depth=None; /* VB release */}
    }
}
"""
ABORT = """    pub(super) fn finalize_v3(&mut self,v1_ok:bool) {
        use super::lab218::{arm, Arm};
        if !matches!(arm(),Arm::VO|Arm::VS){return;}
        let mut valid=v1_ok && !super::v3::launched();
        if super::v3::requested() {
            if let Some(scene)=self.scene.as_mut() {
                if let Some(mut probe)=scene.v3_probe.take() {
                    match probe.publish(v1_ok) {
                        Ok(())=>valid=true,
                        Err(why)=>probe.fail(&why),
                    }
                }
                scene.v3_close("missing final proof");
            }else{super::v3::abort("no scene at finalization");}
        }
        eprintln!("V219 closed valid={valid}");
        if super::v3::launched() {
            super::lab218::close_part("V3", valid);
        }
    }
    pub(super) fn abort_v3(&mut self,why:&str) {
        if super::v3::launched() {
            if let Some(scene)=self.scene.as_mut(){scene.v3_close(why);}
            else {super::v3::abort(why);}
        }
    }
"""


def pipeline(src):
    for anchor in ['p.set_vertex_descriptor(descriptors(vs));',
                   'p.set_depth_attachment_pixel_format(DEPTH);',
                   'if !fs.is_empty() {','if !fs.is_empty() && !matches!(fs, "leaf_fs" | "solar_depth") {',
                   'let pipe = |vs, fs| make(d, &shader, vs, fs, false);']:
        if src.count(anchor)!=1:
            raise ValueError('V3 depth PSO drift '+anchor)
    field='    pub facade: Pipe,'
    init='            facade: pipe("facade_vs", "facade_fs")?,'
    src=one(src,field,'    pub v3_depth: Option<(Pipe,Pipe)>,\n'+field)
    return one(src,init,"""            v3_depth: if rt && super::v3::requested() {
                pipe("facade_vs","").and_then(|facade|
                    pipe("sky_vs","").map(|sky|(facade,sky)))
                    .map_err(|e|eprintln!("V3 depth PSO unavailable: {e}")).ok()
            } else {None},
"""+init)


# Only the frozen Naga dialect. File and manifest SHA checks are mandatory too.
# Walk each root separately so shared helpers cannot hide a bad leaf.
def coverage_graph(src):
    heads=re.finditer(r'(?m)^(?:(?:fragment|vertex|inline|static)\s+)*[\w:<>]+\s+(\w+)\s*\([^;{}]*\)\s*\{',src)
    funcs={}
    for h in heads:
        name=h[1]
        if name in funcs:
            raise ValueError('V3 ambiguous shader function '+name)
        funcs[name]=src[h.start():src.index('\n}',h.end())]
    counts={}
    for entry in ('facade_fs','ridge_fs','terrain_fs','sky_fs','facade_vs','ridge_vs','land_vs','sky_vs'):
        out=re.search(r'struct\s+'+entry+r'Output\s*\{([^{}]*)\};',src)
        if not out or entry not in funcs or not funcs[entry].startswith(
                ('fragment ' if entry.endswith('_fs') else 'vertex ')+entry+'Output '):
            raise ValueError('V3 entry or output drift '+entry)
        if entry.endswith('_fs'):
            if out[1].count('[[')!=1 or '[[color(0)]]' not in out[1]:
                raise ValueError('V3 non-color fragment output '+entry)
        elif '[[position]]' not in out[1]:
            raise ValueError('V3 missing vertex position '+entry)
        todo=[entry]
        seen=set()
        while todo:
            name=todo.pop()
            if name in seen: continue
            seen.add(name)
            body=funcs[name]
            if re.search(r'\bdiscard_fragment\b|\[\[\s*(?:depth|sample_mask|clip_distance|cull_distance)\b',body+'\n'+out[1]):
                raise ValueError(f'V3 coverage change {entry} via {name}')
            todo.extend(n for n in re.findall(r'\b(\w+)\s*\(',body) if n in funcs)
        counts[entry]=len(seen)
    sky=funcs['sky_vs']
    if not all(re.search(expr,sky) for expr in (
            r'uint i \[\[vertex_id\]\]',r'\(i << 1u\) & 2u',r'static_cast<float>\(i & 2u\)',
            r'\* 2\.0\) - metal::float2\(1\.0\)',r'float4\(xy_\d+, 0\.0, 1\.0\)')):
        raise ValueError('V3 fullscreen control triangle drift')
    return counts


# facade/ridge/terrain/sky FS, facade/ridge/land/sky VS
FROZEN_CALLS = {'hardware.metal': (114, 69, 114, 35, 14, 6, 14, 1), 'daylight.metal': (114, 69, 114, 35, 14, 6, 14, 1), 'clear_dusk.metal': (114, 69, 114, 35, 14, 6, 14, 1)}


def frozen():
    base=WORK.parent/'baseline'
    manifest=(base/'A1.sha256').read_bytes()
    if hashlib.sha256(manifest).hexdigest()!='03bae8975977705f2733b3905c15c12b44a88b91e0c97c430f0a58137c984513':
        raise ValueError('V3 frozen A1 manifest drift')
    for line in manifest.decode().splitlines():
        sha,name=line.split()
        src=(base/'A1'/name).read_bytes()
        if hashlib.sha256(src).hexdigest()!=sha:
            raise ValueError('V3 frozen A1 source drift '+name)
        if name not in ('hardware.metal','daylight.metal','clear_dusk.metal'):
            continue
        if sha not in (HERE/'v3.rs').read_text():
            raise ValueError('V3 runtime fingerprint mismatch '+name)
        graph=coverage_graph(src.decode())
        if tuple(graph.values())!=FROZEN_CALLS[name]:
            raise ValueError('V3 changed shader reachability '+name)


def one(src, old, new):
    if src.count(old) != 1:
        raise ValueError(f"V3 anchor drift {old[:90]!r}")
    return src.replace(old, new)


# Immutable I2 R6 finalizer. Only an increased grace may differ.
_FINISHED="""    pub fn finished(&mut self, now: Instant) -> bool {
        if self.end.is_none() {
            if let Some(probe) = &mut self.probe219 { probe.finish_power(); }
        }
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


def check_grace(trial):
    start=_FINISHED.splitlines(True)[0]
    end='    fn flush(&self) -> io::Result<()> {'
    if trial.count(start)!=1 or trial.count(end)!=1:
        raise ValueError('ambiguous Trial::finished or flush')
    body=trial[trial.index(start):trial.index(end)]
    pattern=re.escape(_FINISHED).replace('800',r'([1-9][0-9]{0,19})')
    match=re.fullmatch(pattern,body)
    if not match or not 800<=int(match[1])<2**64:
        raise ValueError('V3 callback grace below 800 ms or Trial::finished order drift')
    return int(match[1])


def joint_hook(mod,render):
    target="""                if t.finished(now) {
                    self.trial = None;"""
    public="                    lab218::trial_closed();"
    if (target+'\n'+public not in mod or mod.count('lab218::trial_closed(')!=1
            or mod.count('if t.finished(now)')!=1
            or any(k in mod+render for k in ('lab218::close_part(', 'lab218::close_part_artifacts(',
                                             'geometry::v219::finish(', 'V219 closed', 'finalize_v3('))):
        raise ValueError('C03 finalizer missing, out of order, or V ledger already installed')
    return one(mod,target,"""                if t.finished(now) {
                    if matches!(lab218::arm(), lab218::Arm::VS | lab218::Arm::VO) {
                        let v1_ok = geometry::v219::finish();
                        lab218::close_part("V1", v1_ok);
                        self.gpu.finalize_v3(v1_ok);
                    }
                    self.trial = None;""")


def hooks(mod, scene, render, vb=False):
    if 'mod v3;' in mod or 'v3_probe' in scene or 'V3-219' in render:
        raise ValueError("V3 already installed")
    for key in ('alpha: depth(d, false, true),','opaque: depth(d, true, true),',
                'MTLCompareFunction::GreaterEqual','z.set_depth_write_enabled(write);',
                'pub(super) experiment218: super::lab218::Stats,'):
        if scene.count(key) != 1:
            raise ValueError('V3 main depth/order contract drift: '+key)
    mod = one(mod, 'mod scene;\n', 'mod scene;\nmod v3;\n')
    init_lab = '        lab218::init(&args, trial.is_some());'
    mod = one(mod,init_lab,init_lab+'\n        let trial=if v3::init(&args,trial.is_some()){trial}else{None};')
    bg='        if !on {\n            if let Some(t) = self.trial.as_mut() {'
    mod=one(mod,bg,'        if !on {\n            self.gpu.abort_v3("background");\n            if let Some(t) = self.trial.as_mut() {')
    lost='            let Some(s) = self.session.as_mut() else {\n                self.trial = None;'
    mod=one(mod,lost,lost.replace('self.trial = None;', 'self.gpu.abort_v3("lost session"); self.trial = None;'))
    mod=joint_hook(mod,render)
    field = '    pub(super) experiment218: super::lab218::Stats,'
    init = '            experiment218: Default::default(),'
    scene = one(scene, field, field+'\n    pub(super) v3_probe: Option<Box<super::v3::Probe>>,\n    pub(super) v3_active: bool,')
    scene = one(scene, init, init+'\n            v3_probe: None,\n            v3_active: false,')
    before = one(BEFORE, '/* VB replay */', '''|observer, stamp, queries| {
                        self.hiz_observe219(observer, d, cmd, t, &u, pipes, focus,
                            |tile| visible(&clip, tile), stamp, queries)
                    },''' if vb else '')
    scene = one(scene, MAIN, before+MAIN) + CLOSE.replace('/* VB release */','p.hiz_depth219=None;' if vb else '')
    cancel = '                scene.cancel_uploads(cmd);\n                scene.invalidate_shadows();\n            }\n'
    finish = '            t.diagnostic_finished(cmd);\n'
    entry = '            scene.encode(\n'
    foreground='    pub fn foreground(&mut self, active: bool) {'
    render=one(render,foreground,ABORT+foreground)
    fail='                eprintln!("Metal render target allocation failed {input:?}");'
    if render.count('// V1 target failure in fixed diagnostics.')!=1:
        raise ValueError('V1 missing interrupt for target failure')
    render=one(render,fail,fail+"""
                if super::v3::launched() {
                    self.abort_v3("render target allocation failed");
                }""")
    render = one(render,entry,ENTRY+entry)
    rollback = render.index("t.nora_stats = previous;")
    if not render.index("let Some(drawable) = self.layer.next_drawable()") < rollback < render.index(cancel):
        raise ValueError("unsubmitted receipt rollback drift")
    render = one(render,cancel,cancel+CANCEL)
    render = one(render,finish,finish+FINISH)
    return {'mod.rs': mod, 'scene.rs': scene, 'render.rs': render}


def prepare(read,vb=False):
    """Static assembly only. Refuse stale or mixed C04 and V1 sources."""
    check_grace(read("trial.rs"))
    if hashlib.sha256(read("c04b219.rs").encode()).hexdigest()!="4e5e3525748dc59b4c561f5cd835bb6102f1a55d0e7b9ce7566558d88e072d07":
        raise ValueError("R5 C04 identity mismatch")
    frozen()
    geometry, scene = read('geometry.rs'),read('scene.rs')
    if 'fn visit219' not in geometry or '// V219 city begin' not in scene or '// V219 city end' not in scene:
        raise ValueError('install V1 first')
    for attr in ('witness_draw219','witness_indices219','main_index_bytes219','generation219','index_bytes219'):
        if ('fn '+attr+'(') not in geometry:
            raise ValueError('V3 requires the P0 V1 API: '+attr)
    v1=read('v219.rs')
    if 'EDGE_ENABLED: bool = false' not in v1 or 'fn verify_final219(' not in v1:
        raise ValueError("V remains sealed, R5 V1 final verifier required")
    if 'Mode::Split => draw(ix)'  in v1 or 'fn observe(_record: Record) {}' not in v1 or 'v1.frames.csv' not in v1:
        raise ValueError('V3 rejects physical split control')
    if any(key not in v1 for key in ('merged_hash','parent_hash','a_hash','unaligned_parent')) or 'self.experiment218.batches == 0' in scene:
        raise ValueError('V3 requires V1 verified empty selection support')
    if "fn finish()" not in v1 or "Result<(), &'static str>" not in geometry.split("fn witness_draw219(",1)[1].split("{",1)[0]:
        raise ValueError("V3 requires R4 finalization and fallible witnesses")
    trial = read("trial.rs")
    if 'pub fn diagnostic_finished(&mut self, cmd: &CommandBufferRef) {\n        cmd.wait_until_completed();' not in trial:
        raise ValueError('V3 diagnostic completion drift')
    # The original draw body and subset implementation are immutable.
    base=WORK.parent/'baseline/src218/graphics/src/apple'
    for name,text,begin,end in [('geometry.rs',geometry,'    pub fn draw(', '    pub(super) fn has_trees'),
                                ('scene.rs',scene,"fn subset<'a>(", '// Same uniforms, material functions')]:
        original=(base/name).read_text()
        if original[original.index(begin):original.index(end)] not in text:
            raise ValueError('V3 requires 218 original draw and subset')
    if 'facade: pipe("facade_vs", "facade_fs")?' not in read("pipeline.rs"):
        raise ValueError('V3 facade PSO drift')
    changed = hooks(read('mod.rs'),scene,read('render.rs'),vb)
    changed['pipeline.rs']=pipeline(read('pipeline.rs'))
    changed['geometry.rs']=draw_tap(geometry)
    changed['v219.rs'], changed['scene.rs'] = tap(read('v219.rs'), changed['scene.rs'])
    additions = {name:(HERE/name).read_text() for name in ('v3.rs','v3_core.rs','v3_close.rs','tail_io.rs')}
    additions["v3.rs"]=one(additions["v3.rs"],"/* V1 final */",
            'super::geometry::v219::verify_final219(&self.dir,"nora-stages","VO")?;')
    if vb:
        if 'EDGE_ENABLED: bool = true' in v1:
            raise ValueError('V-B cannot be installed on the edge candidate')
        if 'fn hiz_query219' not in geometry or 'fn hiz_observe219' not in scene or 'hiz_depth219' not in changed['pipeline.rs']:
            raise ValueError('install V2 adapter first')
        changed['geometry.rs'], additions = vb_sources(changed['geometry.rs'], additions)
    return additions,changed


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
        if v3_tap { geometry::v219::v3_begin(); super::v3::begin_calls(); }
        // V219 city begin''')
    scene = one(scene, '// V219 city end', '''if v3_tap {
            let observed = geometry::v219::v3_end();
            let calls=super::v3::end_calls();
            if let Some(probe) = self.v3_probe.as_mut() {
                probe.check_visit(observed.as_deref(),calls.as_deref());
            }
        }
        // V219 city end''')
    return src, scene


EMIT = """    pub(super) fn v3_emit(e:&RenderCommandEncoderRef,v:&metal::BufferRef,ty:MTLIndexType,
        buf:&metal::BufferRef,ix:Range<u32>,indirect:Option<(&metal::BufferRef,usize,u64)>)->Result<(),&'static str> {
        let width=match ty {MTLIndexType::UInt32=>4u64,MTLIndexType::UInt16=>2u64};
        let offset=u64::from(ix.start)*width;
        if ix.is_empty() || ix.start%3!=0 || ix.end%3!=0 || offset%4!=0
            || u64::from(ix.end)*width>buf.length() || v.length()<24 {
            return Err("invalid indexed witness");
        }
        e.set_vertex_buffer(0,Some(v),0);
        if let Some((args,slot,at))=indirect {
            // VB indirect
        }else{
            e.draw_indexed_primitives(MTLPrimitiveType::Triangle,ix.len() as u64,ty,buf,offset);
        }
        Ok(())
    }

"""
INDIRECT = """if args.contents().is_null() || args.length()%20!=0
                || (slot as u64).checked_mul(20)!=Some(at)
                || at.checked_add(20).is_none_or(|end|end>args.length()) {
                return Err("invalid static argument binding")
            }
            // SAFETY: private immutable CPU-written full/control buffer only.
            // The GPU-written proposal buffer never enters this interface.
            let words=unsafe{args.contents().cast::<[u32;5]>().add(slot).read_unaligned()};
            if words != [ix.end-ix.start,1,ix.start,0,0] {
                return Err("static argument differs from expected index range")
            }
            e.draw_indexed_primitives_indirect(MTLPrimitiveType::Triangle,ty,buf,0,args,at);"""
DIRECT = 'let _=(args,slot,at);return Err("indirect disabled");'
V1_DRAW = """        enc.set_vertex_buffer(0, Some(&self.v), 0);
        enc.draw_indexed_primitives(MTLPrimitiveType::Triangle, ix.len() as u64, ty, buf, offset);
        Ok(())"""
V3_DRAW = """        Self::v3_emit(enc,&self.v,ty,buf,ix,None)"""


def draw_tap(geometry):
    # Capture exactly the nonempty calls that reach the original indexed draw.
    # The V1 witness has a different function and never enters this hook.
    call="""        enc.draw_indexed_primitives(
            MTLPrimitiveType::Triangle,
            ix.len() as u64,
            self.index_type,
            &self.i,
            u64::from(ix.start) * width,
        );"""
    anchor='    pub fn draw(&self, enc: &RenderCommandEncoderRef, ix: Range<u32>) {'
    geometry=one(geometry,V1_DRAW,V3_DRAW)
    geometry=one(geometry,anchor,EMIT.replace('// VB indirect',DIRECT)+anchor)
    return one(geometry,call,call+'\n        super::v3::observe_draw(self,width,&ix);')


def vb_sources(geometry, additions):
    anchor = '    pub fn draw(&self, enc: &RenderCommandEncoderRef, ix: Range<u32>) {'
    geometry = one(geometry,DIRECT,INDIRECT)
    start=geometry.index('    pub(super) fn witness_draw219(')
    end=geometry.index('\n    }',start)+6
    checked=geometry[start:end].replace('witness_draw219(', 'v3_indirect(').replace('ix: Range<u32>)','ix: Range<u32>, args:&metal::BufferRef,slot:usize,at:u64)')
    geometry=one(geometry,anchor,one(checked,'buf,ix,None)','buf,ix,Some((args,slot,at)))')+'\n'+anchor)
    src = additions['v3.rs']
    for a,b in [
        ('const HAS_VB: bool = false;', 'const HAS_VB: bool = true;'),
        ('/* VB complete */','|| RUN.get().is_none_or(|r| r.hiz != usize::from(self.vb.is_some())) || self.vb.as_ref().is_some_and(|state| !state.complete())'),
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
            state.issue(d,cmd,u,size,self.serial+1,&slots,city,pipes,readonly,&bind,replay)?
        }else{None};'''),
        ('/* VB result */','vb,'),
        ('// VB finish','''if let Some(state)=&mut self.vb {
            state.finish(cmd,serial,&p.slots,&p.batches,p.vb,&mut self.controls)?;
        }'''),
        ('let _ = self.rows.flush();','if let Some(state)=&mut self.vb {state.flush();}\n        let _ = self.rows.flush();'),
        ('let mode = "VO";','let mode = if self.vb.is_some(){"VB"}else{"VO"};'),
    ]:
        src = one(src,a,b)
    additions['v3.rs']=src
    additions.update({name:(HERE/name).read_text() for name in ('v3_vb.rs','indirect.rs','indirect.metal')})
    return geometry, additions


def _target(root):
    """R7 override: never emit to a project, work clone, package or older job."""
    root=Path(root).absolute()
    apple=root/'graphics/src/apple'
    if (HERE/'tmp' not in root.parents or '..' in root.parts or
            apple.resolve(strict=True)!=apple or not apple.is_dir()):
        raise ValueError('private V3 CPU fixture only')
    return apple


def _fixture(root,variant,transform,*,r7=False):
    import os
    import tempfile
    apple=_target(root)
    dest=HERE/'c03-r7' if r7 else HERE
    # Compare all generated sources with the archived preimages and full overlay.
    expected={name:sha for sha,name in (line.split() for line in
              (dest/('before-'+variant+'.sha256')).read_text().splitlines())}
    def read(name):
        path=apple/name
        if path.is_symlink() or not path.is_file() or path.stat().st_nlink!=1:
            raise ValueError('linked fixture source '+name)
        data=path.read_bytes()
        if hashlib.sha256(data).hexdigest()!=expected[name]:
            raise ValueError('stale fixture source '+name)
        return data.decode()
    additions,changed=transform(read)
    output={**additions,**changed}
    folder=dest/'full'/variant/'graphics/src/apple'
    if output!={p.name:p.read_text() for p in folder.iterdir()}:
        raise ValueError('changed diagnostic source')
    done=[]
    with tempfile.TemporaryDirectory(dir=apple,prefix='.overlay-') as tmp:
        stage=Path(tmp)
        for name,text in output.items():
            (stage/name).write_text(text)
        try:
            for name in additions:
                os.link(stage/name,apple/name)
                done.append(name)
            for name in changed:
                read(name)
                os.link(apple/name,stage/(name+'.before'))
                os.replace(stage/name,apple/name)
                done.append(name)
        except BaseException:
            for name in reversed(done):
                if name in additions:
                    (apple/name).unlink()
                else:
                    os.replace(stage/(name+'.before'),apple/name)
            raise
    return done


def apply(root:Path,*,r7=False):
    return _fixture(root,'VA',prepare,r7=r7)


def apply_vb(root:Path,*,r7=False):
    return _fixture(root,'VB',lambda read:prepare(read,True),r7=r7)
