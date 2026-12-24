"""Make a device/Mac lab checkout from the same hash-locked 020 source.
Usage: python3 -B lab.py phone191 | src191. Never touch the delivery build.
"""
from pathlib import Path
import sys,os,shutil,subprocess,hashlib
from phone import stream,entrance,grove
base=Path('/Volumes/SkyArcStorage/Diagnostics')
root=Path(os.environ['Y']).resolve()
assert root==base/'0.10.20/metal' and __debug__
mode=sys.argv[1]
assert mode in ('phone191','src191')
lab=root/mode
phone=mode=='phone191'
mirror=root/'frozen'
assert not (root/'Build191').exists()
if not lab.exists():
    subprocess.run(['cp','-cR',mirror,lab],check=True)
a=lab/'graphics/src/apple'
x=base/'0.10.19/metal/phone189/graphics/src/apple'
def write(p,s):
    assert p.resolve().is_relative_to(lab)
    p.write_text(s)
def text(name):
    return (mirror/'graphics/src/apple'/name).read_text()
def sub(s,q,b):
    assert s.count(q)==1,(q,s.count(q))
    return s.replace(q,b)
# Replaying injection always starts at a clean source file in the lab.
def source(name):
    return x.joinpath(name).read_text()
b=Path('platform/Apple/build-native.sh')
write(lab/b,sub((mirror/b).read_text(),'CFBundleVersion="192"','CFBundleVersion="191"'))
variants='DZBNTVRWUIOPFXSK78'
arms='A'+variants+'CGHJLMEQY'
for p in 'scene.rs pipeline.rs review.rs geometry.rs'.split():write(a/p,text(p))
s=text('pipeline.rs')
s=sub(s,'    fn compile(d: &DeviceRef, rt: bool, src: &str)','    pub(super) fn compile(d: &DeviceRef, rt: bool, src: &str)')
q='fn make(d: &DeviceRef, lib: &LibraryRef, vs: &str, fs: &str, alpha: bool) -> Result<Pipe, String> {'
s=sub(s,q,q+'\n    make_mixed(d,lib,lib,vs,fs,alpha)\n}\n'+q.replace('fn make(','fn make_mixed(').replace('vs: &str','frag: &LibraryRef, vs: &str'))
s=sub(s,'lib.get_function(fs, None)','frag.get_function(fs, None)')
q='let shader = d.new_library_with_source(src, &opt)?;'
s=sub(s,q,q+"""
        if src.starts_with("// split_") {
            let mut base=Self::new(d,true)?;
            let orig=d.new_library_with_source(include_str!(concat!(env!("OUT_DIR"),"/hardware.metal")),&opt)?;
            base.land=make_mixed(d,&orig,&shader,"land_vs","terrain_fs",false)?;
            return Ok(base)
        }""")
write(a/'pipeline.rs',s)
s=text('scene.rs').replace('#[cfg(target_os = "ios")]','#[cfg(any(target_os = "ios", test))]')
s=s[:s.index('        let daylight = rt.as_ref()')]+'        let daylight = None;\n'+s[s.index('        let sampler = SamplerDescriptor::new();'):]
s=sub(s,'pub(super) mist_test: MistTest,','pub(super) isolation:u8,\n    pub(super) mist_test: MistTest,')
s=sub(s,'mist_test: MistTest::Normal,',"isolation:b'A',\n            mist_test: MistTest::Normal,")
s=sub(s,'struct LeafKey {','struct LeafKey {\n    isolation:u8,')
s=sub(s,'let mut key = LeafKey {','let mut key = LeafKey {\n                isolation:arm,')
s=sub(s,'if use_night_town(time,',"""if !b"NXO".contains(&arm) && use_night_town(time,""")
checks="""
        let arm=self.isolation;
        if arm!=b'A' {
            assert!(hardware.is_some() && !map && !v.map && !v.preview && v.quality==1 && u.optics[..2]==[1.,1.]);
            if b"D78TPSK".contains(&arm) {assert!(v.period<2 && u.sun[3]>0. && u.canopy_origin[3]==0.);}
            if b"BF".contains(&arm) {assert!(v.period==2 && u.sun[3]==0. && u.canopy_origin[3]==23.);}
            if b"NXO".contains(&arm) {assert!(v.period==3 && u.sun[3]==0. && u.canopy_origin[3]==0.);}
        }
        if arm==b'Q' {u.aero[0]=0.;u.pulse=[0.;4];}
        if arm==b'M' {u.atmosphere[3]=0.;}
"""
if phone:
    for p in ['trial.rs','render.rs']:write(a/p,source(p))
    entrance.apply(a)
    t=(a/'trial.rs').read_text()
    t=sub(t,'ASGWIHBDFCVPUOZJLMQRTKYEX',arms)
    t=sub(t,'if self.epoch.is_some() {','if self.epoch.is_some() || self.entrance.is_some() {')
    t=sub(t,'pub(super) struct Trial {','pub(super) struct Trial {\n    pub tele:[u64;6],')
    t=sub(t,'Some(Self {','Some(Self {\n            tele:[0;6],')
    t=sub(t,'struct EntryCol {','struct EntryCol {\n    tele:[u64;6],')
    t=sub(t,'            EntryCol {','            EntryCol {\n                tele:self.tele,')
    t=sub(t,',phase_s,zero_s"',',phase_s,zero_s,uploads,upload_bytes,build_us,upload_us,evictions,todo"')
    t=sub(t,',{},{:.6},{:.8}",',',{},{:.6},{:.8},{},{},{},{},{},{}",')
    t=sub(t,'g.map_or(-1., |g| g.zero_s)','g.map_or(-1., |g| g.zero_s),c.tele[0],c.tele[1],c.tele[2],c.tele[3],c.tele[4],c.tele[5]')
    t=sub(t,'if stream {\n                e.calm = 0;','if stream {\n                e.ready = false;\n                e.calm = 0;')
    write(a/'trial.rs',t)
    r=(a/'render.rs').read_text()
    r=sub(r,'            t.observe(','            t.tele=self.scene.as_ref().map_or([0;6],Scene::telemetry);\n            t.observe(')
    write(a/'render.rs',r)
    s=sub(s,'    pub fn streaming(&self) -> bool {','    pub fn telemetry(&self) -> [u64;6] {self.stream.telemetry()}\n    pub fn streaming(&self) -> bool {')
    s=sub(s,'pub(super) isolation:u8,','pub(super) isolation:u8,\n    labs:std::collections::BTreeMap<u8,Programs>,')
    s=sub(s,"isolation:b'A',","isolation:b'A',labs,")
    folder=a/'lab020'
    folder.mkdir(exist_ok=True)
    match=[]
    for arm in variants:
        data=(root/'variants'/f'{arm}.metal').read_text()
        write(folder/f'{arm}.metal',data)
        match.append(f"""                b'{arm}' => include_str!("lab020/{arm}.metal"),""")
    q='        let sampler = SamplerDescriptor::new();'
    s=sub(s,q,"""
        let mut labs=std::collections::BTreeMap::new();
        let args:Vec<_>=std::env::args().collect();
        let selection=args.windows(2).find(|p|p[0]=="--isolate"||p[0]=="--flight-arm").map(|p|p[1].as_str()).unwrap_or("A");
        for id in selection.bytes() {
            if labs.contains_key(&id) {continue;}
            let src=match id {
"""+'\n'.join(match)+"""
                _ => continue,
            };
            let tic=Instant::now();
            let item=objc::rc::autoreleasepool(|| Programs::compile(d,true,src))?;
            eprintln!("SkyArc 020 pipeline={} GPU={} compile={:?} memory={}",id as char,d.name(),tic.elapsed(),d.current_allocated_size());
            labs.insert(id,item);
        }
"""+q)
    checks+='        let pipes=if b"'+variants+'".contains(&arm) {&self.labs[&arm]} else {pipes};\n'
s=sub(s,"        let clip = planes(v.vp);",checks+"        let clip = planes(v.vp);")
s=sub(s,'                for group in self.rects.chunks(200) {',"""                if arm!=b'C' {cull=None;}
                for group in self.rects.chunks(200) {""")
s=sub(s,'for m in &self.city {\n            e.set_render_pipeline_state(if m.facade',"""for m in self.city.iter().filter(|_| arm!=b'J') {
            e.set_render_pipeline_state(if m.facade""")
s=sub(s,'        e.set_render_pipeline_state(&pipes.grove);',"""        if arm!=b'L' {
        e.set_render_pipeline_state(&pipes.grove);""")
s=sub(s,'            m.grove(e, tile, absolute);\n        }','            m.grove(e, tile, absolute);\n        }}')
s=sub(s,'if self.leaves.as_ref() != Some(&key) {',"""if arm==b'E' || self.leaves.as_ref() != Some(&key) {""")
write(a/'scene.rs',s)
stream.apply(a)
grove.apply(a)
# Y is a bounded four-upload test, never a different surface/LOD budget.
s=(a/'geometry.rs').read_text()
s=sub(s,'let takes = if settle { self.jobs.len() } else { 2 };','let takes = if settle { self.jobs.len() } else if self.upload_four {4} else {2};')
s=sub(s,'pub(super) struct Stream {','pub(super) struct Stream {\n    pub upload_four:bool,')
i=s.index('Self {\n            bake,',s.index('pub fn new(bake:'))
s=s[:i]+s[i:].replace('Self {\n','Self {\n            upload_four:false,\n',1)
write(a/'geometry.rs',s)
s=(a/'scene.rs').read_text()
i=s.index('self.stream',s.index('    pub fn encode('))
i=s.rfind('\n',0,i)+1
s=s[:i]+"        self.stream.upload_four=self.isolation==b'Y';\n"+s[i:]
write(a/'scene.rs',s)
r=text('review.rs')
r=sub(r,'if mode != "time" {\n        assert_eq!','if counters {\n        assert_eq!')
r=sub(r,'assert!("ANTCBHXZY".contains(candidate));',f'assert!("{arms}".contains(candidate));')
r=sub(r,'if "NT".contains(candidate)','if false')
q="let tag = if use_other { candidate } else { 'A' };"
r=sub(r,q,q+'\n                                scene.isolation = tag as u8;\n                                scene.invalidate_shadows();')
r=sub(r,"let warm: usize = if frames == 1 { 0 } else { 3 };","let warm: usize = 3;")
r=sub(r,"let read = (frames == 1).then", "let read = (frames == 1 && idx == warm).then")
write(a/'review.rs',r)
print(mode,arms)
