"""Diagnostic-only enhancements for the signed 225 retest. Keep S and A shaders byte-identical."""
from pathlib import Path
import os,hashlib,json
h=Path(os.environ["H"])
w=Path(os.environ["W"])
assert w==h/'work/solar225'
g=w/'graphics/src/apple'
y=g/'solar219'
fs={}
def edit(p,a,b,n=1):
    p=y/p
    s=fs.setdefault(p,p.read_text())
    assert s.count(a)==n,(p,a[:68],s.count(a))
    fs[p]=s.replace(a,b)
edit(w/'platform/Apple/build-native.sh','CFBundleVersion="224"','CFBundleVersion="225"')
edit(g/'host.rs','SkyArc 224 · Metal check','SkyArc 225 · Metal check')
edit(g/'pipeline.rs','return Err("unregistered solar library".into());','''super::solar219::compile_failed(s07,"unregistered solar library");
            return Self::library(d, rt, lib, a);''')
edit(g/'scene.rs','    pub(super) fn uploaded(&self) -> (u32, u64) { self.stream.uploaded }','''    pub(super) fn uploaded(&self) -> (u32, u64) { self.stream.uploaded }
    pub(super) fn photo_tiles225(&self) -> Vec<usize> {
        let mut ids:Vec<_>=self.stream.active.keys().copied().collect();
        ids.sort_unstable();
        ids
    }''')
edit(g/'trial.rs','    pub photos: bool,','''    pub photos: bool,
    settled_photos225: bool,''')
edit(g/'trial.rs','''            motion219,
            photos,''','''            motion219,
            photos,
            settled_photos225: mode=="nora-photos" && args.iter().any(|a|a=="--settle-photos225"),''')
edit(g/'trial.rs','''        self.nora.is_none() && (self.photos || self.diagnostic)
    }''','''        self.settled_photos225 || (self.nora.is_none() && (self.photos || self.diagnostic))
    }
    pub(super) fn record_tiles225(&self, scene: &super::scene::Scene) {
        if self.photos && (self.capture() || self.motion_index219(self.frames.len()).is_some()) {
            let cold=self.nora.is_none() && self.cursor==0 && self.cold_photo.is_none();
            let (n,b)=scene.uploaded();
            eprintln!("S07Tiles shot={:02} cold={cold} t={:.5} settled={} pending={} uploads={n} charged={b} active={:?}",
                self.id, self.local, self.settle(), scene.streaming(), scene.photo_tiles225());
        }
    }''')
# After the drawable is acquired and before observe() increments the capture cursor.
edit(g/'render.rs','''            t.observe(
''','''            if t.photos {if let Some(scene)=self.scene.as_ref(){t.record_tiles225(scene);}}
            t.observe(
''')
edit('m2.rs','static PROBE: OnceLock<(bool,bool)> = OnceLock::new();','''static PROBE: OnceLock<(bool,bool)> = OnceLock::new();
static PHOTO_CONTROL: OnceLock<u32> = OnceLock::new();
static PHOTO_TRACE: OnceLock<bool> = OnceLock::new();''')
edit('m2.rs','''    let _=PROBE.set((permitted && proof,permitted && negative));''','''    let _=PROBE.set((permitted && proof,permitted && negative));
    let _=PHOTO_TRACE.set(permitted && photos);
    // Do not alter the real visibility. Manipulate ONLY the extra comparison
    // input, or suppress the entire instrumentation block (same probe library).
    let control=if permitted && proof && !negative && photos {
        if args.iter().any(|a|a=="--solar07-canary") {1}
        else if args.iter().any(|a|a=="--solar07-inert") {2}
        else {0}
    } else {0};
    let _=PHOTO_CONTROL.set(control);''')
edit('m2.rs','''    let page = super::super::render::buffer(buf.device(), &[0;256])?;''','''    const N:usize=64;
    let page = super::super::render::buffer(buf.device(), &[0;N*std::mem::size_of::<u32>()])?;
    if page.length() < (N*std::mem::size_of::<u32>()) as u64 {return None;}''')
edit('m2.rs','readback.contents().cast::<u32>(),64','readback.contents().cast::<u32>(),N')
edit('m2.rs','if proof_mode().1 {control.flags=0;}','''if proof_mode().1 {control.flags=0;}
                if proof_mode().0 {control.pad[0]=*PHOTO_CONTROL.get().unwrap_or(&0);}''')
edit('m2.rs','''        s.current = Some(frame);
    }

    /// Same encoder''','''        if *PHOTO_TRACE.get().unwrap_or(&false) {
            eprintln!("S07Bind serial={serial} flags={} variant={} control={} snapshot={} epoch={} dir={} pool={}",
              frame.control.flags, proof_mode().0, frame.control.pad[0],frame.stamp[0],frame.stamp[1],frame.dir.length(),frame.pool.length());
        }
        s.current = Some(frame);
    }

    /// Same encoder''')
manifest=json.loads((y/'libraries223.json').read_text())
for name in ('hardware','daylight','clear_dusk'):
    pf=y/'S07P'/(name+'.metal')
    old=manifest[name]['S07P']
    assert hashlib.sha256(pf.read_bytes()).hexdigest()==old
    for kind in ('S07','S07S'):
        assert hashlib.sha256((y/kind/(name+'.metal')).read_bytes()).hexdigest()==manifest[name][kind]
    edit(pf,'    const uint lane223 = g.origin.w > 0.5f ? 16u : 0u;', '''    // PHOTO PROOF ONLY. 2 = no atomics and no RT oracle. 1 = feed a
    // known wrong answer into the comparator, never into the scene.
    if (k07.pad1 == 2u) return vis223;
    const uint lane223 = g.origin.w > 0.5f ? 16u : 0u;''')
    edit(pf,'if (s4_prepare07(dir07,o07,_e57.xyz,k07.frame,head223,coarse223,work223)==4) {','''if (s4_binding07(dir07,k07.frame,k07.version) &&
                s4_prepare07(dir07,o07,_e57.xyz,k07.frame,head223,coarse223,work223)==4 &&
                head223.columns.y==0u && k07.version==0x07219001u) {''')
    edit(pf,'const int replay223 = stage223==4 ? s4_fine07(pool07,work223,unused223,day223) : stage223;', 'const int replay223 = s4_public07(stage223==4 ? s4_fine07(pool07,work223,unused223,day223) : stage223);')
    edit(pf,'if (as_type<uint>(vis223) != as_type<uint>(a223)) {','''// This is a count of invocations in the instrumented library,
        // including any extra overdraw. It is not a visible-pixel count.
        metal::atomic_fetch_add_explicit(audit07 + lane223 + 13u, 1u, metal::memory_order_relaxed);
        const float compared225 = k07.pad1==1u ? (vis223>0.5f ? 0.0f : 1.0f) : vis223;
        if (as_type<uint>(compared225) != as_type<uint>(a223)) {''')
    edit(pf,'metal::abs(vis223-a223)','metal::abs(compared225-a223)')
    edit(pf,'base223 + 5u, as_type<uint>(vis223)','base223 + 5u, as_type<uint>(compared225)')
    new=hashlib.sha256(fs[pf].encode()).hexdigest()
    assert fs[pf].count('[[buffer(11)]]')==fs[pf].count('device metal::atomic_uint* audit07 [[buffer(11)]]')>0
    assert fs[pf].count('const float compared225')==1
    edit('pin223.rs',old,new)
    manifest[name]['S07P']=new
fs[y/'libraries223.json']=json.dumps(manifest,indent=2)+'\n'
for path,source in fs.items():
    assert path.read_bytes()==(h/'work/solar224'/path.relative_to(w)).read_bytes(),path
    path.write_text(source)
    print(path.relative_to(w),hashlib.sha256(path.read_bytes()).hexdigest()[:16])
