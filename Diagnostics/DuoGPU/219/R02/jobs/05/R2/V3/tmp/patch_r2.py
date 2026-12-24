from pathlib import Path
p=Path("patch.py")
s=p.read_text().replace("after C03,", "after G1,").replace("from pathlib import Path","import hashlib\nimport os\nimport tempfile\nfrom pathlib import Path")
s=s.replace('if !v.vp.is_finite() || !v.rays || hardware.is_none() {','''if !v.vp.is_finite() || !v.rays || hardware.is_none() ||
                        geometry::v219::View::new(&u.vp,&u.origin).is_none() {''')
s=s.replace('                    let mut bad_parent = false;', '''                    let mut parents=Vec::new();
                    let mut bad_parent = false;''')
s=s.replace('                        m.visit219(page, &u.vp, &u.origin,','''                        if page==0 && !m.facade {continue;}
                        if !m.facade || m.cuts219().is_none() {
                            return Err(format!("V3 missing cuts on page {page}"));
                        }
                        for (i,tile) in m.scenery.iter().enumerate() {
                            if visible(&clip,tile) && range(tile,1.) {
                                parents.push((page,i,tile.far.clone()));
                            }
                        }
                        if !m.visit219(page, &u.vp, &u.origin,''')
s=s.replace('                            });\n                    }','''                            }) {
                            return Err(format!("V3 invalid visit page {page}"));
                        }
                    }''')
s=s.replace('v.period, slots, &self.city','v.period, slots, &parents, &self.city')
s=s.replace('''                        self.bind(e, &u, t);
                        e.set_fragment_texture(8, Some(&t.mirror));''','''                        // Same VS globals, ridge sampler, block table and lengths.
                        // No fragment execution, acceleration structure or RT lookup.
                        send(e,&u);
                        self.inputs.bind(e);
                        let sizes=hardware.unwrap().1.sizes_for(self.block_count,
                            u.flap[3]>0.5,u.seat[2]< -5.0);
                        e.set_vertex_bytes(20,12,sizes.as_ptr().cast());''')
s=s[:s.index('CANCEL =')]+'''CANCEL = """                if scene.v3_active {
                    scene.v3_close("drawable canceled before submission");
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
                        } else if probe.sealed() {
                            scene.v3_close("sealed");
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
ABORT = """    pub(super) fn abort_v3(&mut self,why:&str) {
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
    src=one(src,field,'    pub v3_depth: Option<(Pipe,Pipe)>,\\n'+field)
    return one(src,init,"""            v3_depth: if rt && super::v3::requested() {
                pipe("facade_vs","").and_then(|facade|
                    pipe("sky_vs","").map(|sky|(facade,sky)))
                    .map_err(|e|eprintln!("V3 depth PSO unavailable: {e}")).ok()
            } else {None},
"""+init)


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
        for fn in ('facade_fs','ridge_fs','terrain_fs','sky_fs'):
            body=src.split(f'fragment {fn}Output {fn}('.encode(),1)[1].split(b'\\n}',1)[0]
            out=src.split(f'struct {fn}Output'.encode(),1)[1].split(b'};',1)[0]
            if any(key in body+out for key in (b'discard_fragment',b'[[depth',b'[[sample_mask')):
                raise ValueError('V3 depth-only equivalence requires opaque coverage: '+fn)


'''+s[s.index('def one('):]
s=s.replace('    field = \'    pub(super) experiment218:', '''    init_lab = '        lab218::init(&args, trial.is_some());'
    mod = one(mod,init_lab,init_lab+'\\n        let trial=if v3::init(&args,trial.is_some()){trial}else{None};')
    bg='        if !on {\\n            if let Some(t) = self.trial.as_mut() {'
    mod=one(mod,bg,'        if !on {\\n            self.gpu.abort_v3("background");\\n            if let Some(t) = self.trial.as_mut() {')
    for old,why in [('            let Some(s) = self.session.as_mut() else {\\n                self.trial = None;', 'lost session'),
                    ('                if t.finished(now) {\\n                    self.trial = None;', 'trial ended before seal')]:
        mod=one(mod,old,old.replace('self.trial = None;',f'self.gpu.abort_v3("{why}"); self.trial = None;'))
    field = '    pub(super) experiment218:''')
s=s.replace('v3_probe: super::v3::Probe::open(d).map(Box::new),','v3_probe: None,')
s=s.replace("    scene = one(scene, MAIN, before+MAIN)","    scene = one(scene, MAIN, before+MAIN) + CLOSE.replace('/* VB release */','p.hiz_depth219=None;' if vb else '')")
s=s[:s.index('    render = one(render,entry,')]+'''    foreground='    pub fn foreground(&mut self, active: bool) {'
    render=one(render,foreground,ABORT+foreground)
    render = one(render,entry,ENTRY+entry)
'''+s[s.index('    render = one(render,cancel,'):]
s=s.replace('    root = Path(root).resolve(strict=True)\n    if WORK not in root.parents:', '''    original = Path(root).absolute()
    root = original.resolve(strict=True)
    if original!=root or WORK not in root.parents or WORK.resolve(strict=True)!=WORK:''')
s=s.replace('    geometry, scene =', '    frozen()\n    geometry, scene =')
s=s.replace('    changed[\'v219.rs\'],', '''    changed['pipeline.rs']=pipeline(read('pipeline.rs'))
    changed['v219.rs'],''')
s=s.replace("if 'fn hiz_query219' not in geometry or 'fn hiz_observe219' not in scene:", "if 'fn hiz_query219' not in geometry or 'fn hiz_observe219' not in scene or 'hiz_depth219' not in changed['pipeline.rs']:")
s=s.replace('''    for name, text in additions.items():
        with (apple/name).open("x") as f:
            f.write(text)
    for name, text in changed.items():
        (apple/name).write_text(text)
    return list(additions)+list(changed)''','''    publish(apple,additions,changed)
    return list(additions)+list(changed)


def publish(apple,additions,changed):
    with tempfile.TemporaryDirectory(prefix=".v3-",dir=apple) as tmp:
        tmp=Path(tmp)
        for name,text in {**additions,**changed}.items():
            (tmp/name).write_text(text)
        done=[]
        try:
            for name in additions:
                os.link(tmp/name,apple/name)
                done.append(name)
            for name in changed:
                dst=apple/name
                if dst.is_symlink() or dst.stat().st_nlink!=1:
                    raise ValueError('changed source link '+name)
                os.link(dst,tmp/(name+'.before'))
                os.replace(tmp/name,dst)
                done.append(name)
        except BaseException:
            for name in reversed(done):
                if name in additions:
                    (apple/name).unlink()
                else:
                    os.replace(tmp/(name+'.before'),apple/name)
            raise''')
s=s.replace("        ('// VB module',", "        ('const HAS_VB: bool = false;', 'const HAS_VB: bool = true;'),\n        ('// VB module',").replace('readonly,&bind,&color,replay','readonly,&bind,replay')
p.write_text(s)
p=Path('v3.rs')
s=p.read_text().replace('pub(super) fn requested() -> bool {','pub(super) fn launched()->bool {RUN.get().is_some()}\npub(super) fn requested() -> bool {')
p.write_text(s)
