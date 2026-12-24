"""Build 218. Only a validated --duo request enables opt-in comparisons.
The ordinary client still uses the 217 shaders and all original airframes."""
import sys,os,json,hashlib,re,shutil,runpy
from pathlib import Path
D=Path(os.environ['D']); K=Path(os.environ['K']); O=Path(os.environ['O'])
P=D/'duo-now'; root=P/'src218'
a=root/'graphics/src/apple'
assert P.is_dir() and not (P/'prepared').exists()
assert all(json.loads((D/'nora'/f'A-{p}-1-time-occpositive2'/'independent-check.json').read_text())['verdict']=='PASS' for p in (0,1))
assert not (D/'NO_OCC_SKIP').exists()
def edit(p,old,new):
 s=p.read_text()
 assert s.count(old)==1,(p,s.count(old),old[:45])
 p.write_text(s.replace(old,new))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
for sub in ['graphics/Cargo.toml','Cargo.lock']:
 edit(root/sub,'version = "0.10.30"','version = "0.10.31"')
edit(root/'platform/Apple/build-native.sh','CFBundleVersion="217"','CFBundleVersion="218"')
oc=runpy.run_path(str(K/'OCC05/patch.py'))
oc['check_wgsl'](root)
for name in ('AA','M03stable'):
 assert len(oc['check_msl'](D/'proof'/name))==6
for old,new in oc['GEOMETRY_EDITS']:
 edit(a/'geometry.rs',old,new.replace('super::occ05::','super::lab218::').replace('OCC05: world bounds per scenery tile, empty unless SKYARC_OCC05 is set.','Bounds of this immutable page, allocated only for a city experiment.'))
f=(K/'OCC05/occ05.rs').read_text()
f=f[f.index('pub(super) const UNKNOWN'):f.index('// Tier 2 · terrain horizon')]
f=f.replace('config().mode == Mode::Off','!arm().city()')
(a/'lab218.rs').write_text((K/'DUO218/lab218.rs').read_text()+'\n'+f)
edit(a/'mod.rs','mod notes;','mod notes;\nmod lab218;')
edit(a/'mod.rs','        let trial = trial::Trial::new(&args);','        let trial = trial::Trial::new(&args);\n        lab218::init(&args, trial.is_some());')
src=(D/'template/graphics/src/apple/scene.rs').read_text()
extra=src[src.index('// SEA-sea_proof-v1'):]
assert 'fn hidden' in extra and 'self.relief.hidden' in src
sc=a/'scene.rs'
sc.write_text(sc.read_text()+'\n'+extra)
edit(sc,'    pub(super) full_mirror: bool,','''    pub(super) full_mirror: bool,
    proof218: Option<sea_proof::Relief>,
    pub(super) experiment218: super::lab218::Stats,''')
edit(sc,'            full_mirror: false,','''            full_mirror: false,
            proof218: super::lab218::arm().sea().then(||sea_proof::Relief::new(heights)),
            experiment218: Default::default(),''')
lo=src.index('            && !self.full_mirror\n',src.index('        self.sea_hidden = self.sea_proof'))
hi=src.index('\n\n        if self.nora_dark',lo)
cond=src[lo:hi].replace('self.relief.hidden(v.vp, eye, absolute, cutoff);','self.proof218.as_ref().is_some_and(|r|r.hidden(v.vp, eye, absolute, cutoff));')
assert 'matches!(t.size,' in cond and 'self.proof218.as_ref()'in cond
anchor='        self.planar_encoded = u.atmosphere[3] > 0. && sea.peek().is_some();'
edit(sc,anchor,'''        // Match the tested 217 SEA guard. Never infer lake visibility from the planar pass.
        self.experiment218 = super::lab218::Stats::default();
        self.experiment218.library = if self.rt.as_ref().is_some_and(|(p,_)|std::ptr::eq(p,pipes)) {1}
            else if self.daylight.as_ref().is_some_and(|p|std::ptr::eq(p,pipes)) {2}
            else if self.clear_dusk.as_ref().is_some_and(|p|std::ptr::eq(p,pipes)) {3} else {0};
        #[cfg(any(target_os = "ios", test))]
        if self.nocturnal.as_ref().is_some_and(|p|std::ptr::eq(p,pipes)) { self.experiment218.library=4; }
        self.experiment218.hidden_sea = self.proof218.is_some()
'''+cond+'\n'+anchor[:-1]+' && !self.experiment218.hidden_sea;')
anchor='''        for m in &self.city {
            e.set_render_pipeline_state(if m.facade { &pipes.facade } else { town });
            subset(m, e, &m.scenery, |t| visible(&clip, t) && range(t, detail));
        }'''
edit(sc,anchor,'''        if super::lab218::arm().city() && !v.preview && !v.map && !map && v.vp.is_finite() {
            let [near,far]=super::lab218::depth_planes(v.vp);
            let p6=[clip[0],clip[1],clip[2],clip[3],near,far];
            let stats=&mut self.experiment218;
            for m in &self.city {
                e.set_render_pipeline_state(if m.facade { &pipes.facade } else { town });
                let mut ix=0..0;
                for (i,tile) in m.scenery.iter().enumerate() {
                    if !visible(&clip,tile) || !range(tile,detail) { continue; }
                    stats.batches+=1;
                    stats.selected+=tile.far.len() as u64 / 3;
                    if m.occ.len()==m.scenery.len() && super::lab218::reject(&m.occ[i],s.p,&p6) {
                        stats.rejected+=1;
                        stats.triangles+=tile.far.len() as u64 / 3;
                        continue;
                    }
                    if ix.end!=tile.far.start { m.draw(e,ix); ix=tile.far.clone() }
                    else {ix.end=tile.far.end;}
                }
                m.draw(e,ix);
            }
        } else {
'''+anchor+'''
        }''')
p=a/'pipeline.rs'
# No runtime source injection. Pin all five hardware programs and compare
# every generated reference to the frozen baseline in the packaging check.
(a/'bench218').mkdir()
for name in ['hardware','clear_dusk','daylight','night','nocturnal']:
 anchor='include_str!(concat!(env!("OUT_DIR"), "/'+name+'.metal"))'
 t=p.read_text();assert t.count(anchor)==2,(name,t.count(anchor))
 shutil.copyfile(D/'proof/M03stable'/(name+'.metal'),a/'bench218'/(name+'.metal'))
 p.write_text(t.replace(anchor,'if super::lab218::arm().terrain() { include_str!("bench218/'+name+'.metal") } else { '+anchor+' }',1))
t=a/'trial.rs'
edit(t,'    prefix: String,','''    prefix: String,
    sample218: (super::lab218::Stats, (u32,u64,bool)),''')
edit(t,'    pub nora_stats: (u32, u64, bool),','    pub nora_stats: (u32, u64, bool),\n    pub sample218: super::lab218::Stats,')
edit(t,'            nora_stats: (0, 0, false),','            nora_stats: (0, 0, false),\n            sample218: Default::default(),')
edit(t,'        if self.nora.is_some() {\n            if self.frames.is_empty() {','''        let traffic=std::mem::take(&mut self.nora_stats);
        if self.nora.is_some() {
            if self.frames.is_empty() {''')
edit(t,'            let (tiles, bytes, planar) = std::mem::take(&mut self.nora_stats);','            let (tiles, bytes, planar) = traffic;')
edit(t,'self.frames.push(Row { prefix, stamp });','self.frames.push(Row { prefix, stamp, sample218: (self.sample218,traffic) });')
edit(t,'        self.write_rows(self.path.join("flight.csv"), &self.frames)','''        let mut ext = io::BufWriter::new(fs::File::create(self.path.join("route218.csv"))?);
        writeln!(ext,"serial,arm,library,uploads,charged,planar,hidden_sea,batches,rejected,tris,rejected_tris")?;
        let arm=super::lab218::arm();
        for (i,r) in self.frames.iter().enumerate() {
            let (s,(n,b,m))=r.sample218;
            writeln!(ext,"{},{arm:?},{},{n},{b},{},{},{},{},{},{}",i+1,s.library,m as u8,
                s.hidden_sea as u8,s.batches,s.rejected,s.selected,s.triangles)?;
        }
        ext.flush()?;
        self.write_rows(self.path.join("flight.csv"), &self.frames)''')
edit(a/'render.rs','                t.nora_stats.2 = scene.planar_encoded;','                t.nora_stats.2 = scene.planar_encoded;\n                t.sample218=scene.experiment218;')
# Keep helper templates isolated and verify previous release structure.
for old,new in [('mac.py','maccheck.py'),('check-package.py','check-package.py')]:
 s=(O/'phone217'/old).read_text().replace('217','218').replace('0.10.30','0.10.31')
 if old=='mac.py':
  s=s.replace(' mode,period,label=',' mode,period,label,arm=').replace("'--run',label]","'--run',label,'--experiment218',arm]").replace('time.monotonic()+150','time.monotonic()+240')
 else:s=s.replace("b'Nora-04'","b'Nora-04', b'Duo218 arm=', b'route218.csv'")
 (P/new).write_text(s)
(P/'prepared').write_text('218 0.10.31\n')
# The old default Mac test window is 2560 x 1600 and cannot exercise SEA's
# calibrated domain. Match the Duo output for private Mac --duo validation.
edit(a/'host.rs','    use winit::dpi::LogicalSize;\n    Window::default_attributes()', '''    use winit::dpi::LogicalSize;
    if std::env::args().any(|x|x=="--duo") && std::env::args().any(|x|x=="--experiment218") {
        return Window::default_attributes()
            .with_title("SkyArc 218 · Metal check")
            .with_resizable(false)
            .with_inner_size(winit::dpi::PhysicalSize::new(2853u32,2007u32));
    }
    Window::default_attributes()''')

edit(a/'mod.rs','        let out = [w, h].map(|x| (x * scale).round().clamp(1., 8192.) as u32);','        let out = [w, h].map(|x| (x * scale).round().clamp(1., 8192.) as u32);\n        // Cocoa rounds odd dimensions to whole backing points. Keep the test\n        // drawable at the requested phone size even if NSView adds a pixel.\n        #[cfg(target_os = "macos")]\n        let out = if self.trial.is_some() && std::env::var_os("SKYARC_CHECK218_EXACT").is_some() {\n            [2853, 2007]\n        } else { out };')

m=P/'maccheck.py'
m.write_text(m.read_text().replace("SKYARC_MOBILE_BUDGET='1'","SKYARC_MOBILE_BUDGET='1',SKYARC_CHECK218_EXACT='1'"))
