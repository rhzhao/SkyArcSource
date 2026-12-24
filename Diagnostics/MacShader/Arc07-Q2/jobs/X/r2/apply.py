"""python3 -B apply.py <fresh copy of work/x1fix>
Adds the R2 resolve and a clear dusk set to the X test host. Edits pipeline.rs, scene.rs and review.rs of that copy
and adds four libraries from host/. The day store, base resolve and R1 resolve stay byte-identical.
Text edit only: builds nothing. Prints the digests as JSON."""
import difflib, hashlib, json, os, sys
from pathlib import Path
if not __debug__: raise RuntimeError('assertions required')
M = Path('/Volumes/SkyArcStorage/Diagnostics/MacShader/Arc07-Q2'); H = Path(__file__).resolve().parent
SRC = 'graphics/src/apple/'
INPUT = {SRC+'pipeline.rs': '7a01146fc16f0b013c0d551e1bbdad0312fdd12db62b0d0e216acb94465b1ab7',
         SRC+'scene.rs': '212a90f341aeae15cf8db22fd296cc96cea9c5e34e5f2af31fa916e6b0bc2cab',
         SRC+'review.rs': '1e6af628de79a2b2cf19fb9ca85c36ccb6eafaa98953b2559d4837a56f5df21e'}
PINS = json.loads((H/'pins.json').read_text())
KEEP = {SRC+k: v for k, v in PINS['input'].items()}
ADD = {SRC+k[5:]: v for k, v in PINS['output'].items() if k.startswith('host/')}
def sha(b): return hashlib.sha256(b).hexdigest()
def once(s, a, b):
    assert s.count(a) == 1, (s.count(a), a[:110])
    return s.replace(a, b)
NAMES = ['pilot231', 'xresolve_r1', 'xresolve_r2']
def digest(period, slot):
    name = SRC + NAMES[slot] + ('_clear_dusk' if period else '') + '.metal'
    return {**KEEP, **ADD}[name]
GATE = '#[cfg(all(test,target_os="macos"))]\n'

def pipeline(s):
    old = ''.join(GATE + f'pub(super) const {n}:&str="{h}";\n' for n, h in (('X2_SHA231', digest(0, 0)), ('X_R1_SHA231', digest(0, 1))))
    table = ',\n'.join('    [' + ',\n     '.join(f'"{digest(p, k)}"' for k in range(3)) + ']' for p in (0, 1))
    arms = ''.join(f'        ({p},{k})=>include_str!("{NAMES[k]}{"_clear_dusk" if p else ""}.metal"),\n' for p in (0, 1) for k in range(3))
    s = once(s, old, GATE + 'pub(super) const X_PERIODS231:[&str;2]=["daylight","clear_dusk"];\n'
        '/// Pinned digests by period, then slot: 0 the B/C/D/N library, 1 the R1 resolve, 2 the R2 resolve.\n' + GATE +
        'pub(super) const X_SHA231:[[&str;3];2]=[\n' + table + '];\n' + GATE + '''fn xsource231(period:u8,slot:usize)->&'static str {
    match (period,slot) {
''' + arms + '''        _=>panic!("no X library for period {period} slot {slot}"),
    }
}
''' + GATE + '''fn xforward231(period:u8)->&'static str {
    match period {
        0=>include_str!("bench219/F/daylight.metal"),
        1=>include_str!("bench219/F/clear_dusk.metal"),
        _=>panic!("no X library for period {period}"),
    }
}
/// Entry point and library slot of a resolve arm.
''' + GATE + '''pub(super) fn xentry231(arm:&str)->Option<(&'static str,usize)> {
    match arm {
        "none"=>None,
        "base"=>Some(("x2_resolve60",0)),
        "r1"=>Some(("x2_resolve60_r1",1)),
        "r2"=>Some(("x2_resolve60_r2",2)),
        _=>panic!("unknown resolve arm {arm}"),
    }
}
''')
    s = once(s, '''        ("D",Some("r1"))=>Ok("r1"),
''', '''        ("D",Some("r1"))=>Ok("r1"),
        ("D",Some("r2"))=>Ok("r2"),
''')
    s = once(s, "pub(super) fn xfull231(&self,d:&DeviceRef,kind:&str,arm:&'static str)->Result<XBuild231,String>{",
                "pub(super) fn xfull231(&self,d:&DeviceRef,period:u8,kind:&str,arm:&'static str)->Result<XBuild231,String>{")
    s = once(s, '''        assert!(kind=="D" || arm!="r1");
''', '''        assert!(kind=="D" || !matches!(arm,"r1"|"r2"));
''')
    s = once(s, '''        let src=include_str!("pilot231.metal");
        assert!(src.starts_with(include_str!("bench219/F/daylight.metal")));
''', '''        let pins=&X_SHA231[usize::from(period)];
        let src=xsource231(period,0);
        assert!(src.starts_with(xforward231(period)));
''')
    s = once(s, '        assert_eq!(store_sha,X2_SHA231);\n', '        assert_eq!(store_sha,pins[0]);\n')
    a = s.index('        // Q2-X R1: D only.'); b = s.index('        // sha= names the resolve library', a)
    assert sha(s[a:b].encode()) == RESOLVE, sha(s[a:b].encode())
    s = s[:a] + '''        // D only: R1 or R2. Same store, attachments and draws; the resolve has no derivatives.
        let (extra,resolve_sha)=match xentry231(arm) {
            None=>(None,String::from("none")),
            Some((entry,0))=>(Some(makep("x2_screen",entry,false,false)?),store_sha.clone()),
            Some((entry,slot))=>{
                let text=xsource231(period,slot);
                let digest=source_digest::sha256_hex(text.as_bytes());
                assert_eq!(digest,pins[slot]);
                let lib=d.new_library_with_source(text,&CompileOptions::new())?;
                (Some(make_in(&lib,"x2_screen",entry,false,false)?),digest)
            }
        };
''' + s[b:]
    s = once(s, '''        eprintln!("xresolve kind={kind} resolve={arm} sha={} store={store_sha}",
            if arm=="none"{&store_sha}else{&resolve_sha});
''', '''        eprintln!("xresolve kind={kind} resolve={arm} sha={} store={store_sha} period={}",
            if arm=="none"{&store_sha}else{&resolve_sha},X_PERIODS231[usize::from(period)]);
''')
    s = once(s, 'use super::{source_digest::sha256_hex,xresolve231,X2_SHA231,X_R1_SHA231};',
                'use super::{source_digest::sha256_hex,xentry231,xforward231,xresolve231,xsource231,X_SHA231};')
    s = once(s, '''        assert_eq!(xresolve231("D",Some("r1")).unwrap(),"r1");
''', '''        assert_eq!(xresolve231("D",Some("r1")).unwrap(),"r1");
        assert_eq!(xresolve231("D",Some("r2")).unwrap(),"r2");
''')
    s = once(s, 'Some("R1"),Some("r2")] {', 'Some("R1"),Some("R2"),Some("r3")] {')
    s = once(s, '''            if kind!="D" {assert!(xresolve231(kind,Some("r1")).is_err(),"{kind}");}
''', '''            if kind!="D" {for want in ["r1","r2"] {assert!(xresolve231(kind,Some(want)).is_err(),"{kind} {want}");}}
''')
    return once(s, '''        assert_eq!(sha256_hex(include_str!("pilot231.metal").as_bytes()),X2_SHA231);
        assert_eq!(sha256_hex(include_str!("xresolve_r1.metal").as_bytes()),X_R1_SHA231);
        assert_ne!(X2_SHA231,X_R1_SHA231);
    }
''', '''        let mut seen=std::collections::HashSet::new();
        for (period,row) in (0u8..).zip(X_SHA231) {
            for (slot,pin) in row.into_iter().enumerate() {
                assert_eq!(sha256_hex(xsource231(period,slot).as_bytes()),pin,"{period} {slot}");
                assert!(seen.insert(pin),"{period} {slot}");
            }
        }
    }
    #[test]
    fn dusk_is_the_frozen_form_of_day() {
        let dusk=|s:&str|s.replace("g.sun.w","0.24f").replace("g.climate.x","0.0f").replace("g.atmosphere.x","0.0f");
        assert_eq!(dusk(xforward231(0)),xforward231(1));
        for slot in 0..3 {
            assert_eq!(dusk(xsource231(0,slot)),xsource231(1,slot),"{slot}");
            assert_ne!(xsource231(0,slot),xsource231(1,slot),"{slot}");
        }
        for period in [0,1] {assert!(xsource231(period,0).starts_with(xforward231(period)));}
        assert!(!xsource231(1,0).starts_with(xforward231(0)));
    }
    #[test]
    fn every_arm_names_one_entry() {
        assert_eq!(xentry231("none"),None);
        for arm in ["base","r1","r2"] {
            let (entry,slot)=xentry231(arm).unwrap();
            for period in [0,1] {
                assert_eq!(xsource231(period,slot).matches(&format!("fragment facade_fsOutput {entry}(")).count(),1,"{arm}");
            }
        }
    }
''')
RESOLVE = '27a54ede156f461c8ee4bec547b8eea8f8cb42111bc9ff5a0b8341714971f015'

def scene(s):
    s = once(s, '''    resolved:std::cell::Cell<u32>,
    arm:&'static str,
''', '''    resolved:std::cell::Cell<u32>,
    period:u8,
    arm:&'static str,
''')
    s = once(s, "pub(super) fn setup_full(&mut self,d:&DeviceRef,s:&Scene,kind:&str,arm:&'static str){",
                "pub(super) fn setup_full(&mut self,d:&DeviceRef,s:&Scene,period:u8,kind:&str,arm:&'static str){")
    s = once(s, '''            s.daylight.as_ref().unwrap().xfull231(d,kind,arm).unwrap();
''', '''            s.xowner231(period).expect("library of the period").xfull231(d,period,kind,arm).unwrap();
''')
    s = once(s, 'resolved:std::cell::Cell::new(0),arm,resolve_sha,store_sha});', 'resolved:std::cell::Cell::new(0),period,arm,resolve_sha,store_sha});')
    s = once(s, '''    pub(super) fn full_evidence(&self,kind:&str,arm:&str)->XEvidence231<'_>{
        use super::pipeline::{X2_SHA231,X_R1_SHA231};
''', '''    pub(super) fn full_evidence(&self,period:u8,kind:&str,arm:&str)->XEvidence231<'_>{
        use super::pipeline::{xentry231,X_SHA231};
''')
    s = once(s, '''        assert_eq!(x.store_sha,X2_SHA231);
''', '''        assert_eq!(x.period,period);
        let pins=&X_SHA231[usize::from(period)];
        assert_eq!(x.store_sha,pins[0]);
''')
    s = once(s, '''        let (entry,digest)=match x.arm {
            "none"=>(None,"none"),
            "base"=>(Some("x2_resolve60"),X2_SHA231),
            "r1"=>(Some("x2_resolve60_r1"),X_R1_SHA231),
            _=>unreachable!(),
        };
''', '''        let (entry,digest)=match xentry231(x.arm) {
            None=>(None,"none"),
            Some((entry,slot))=>(Some(entry),pins[slot]),
        };
''')
    s = once(s, '''            assert!(self.daylight.as_ref().is_some_and(|p|std::ptr::eq(p,pipes)));
            assert!(!map''', '''            assert!(self.xowner231(x.period).is_some_and(|p|std::ptr::eq(p,pipes)));
            assert!(!map''')
    s = once(s, 'v.camera==0 && v.period==0 && v.quality==1 && v.rays && !night && !cabin && hardware.is_some());',
                'v.camera==0 && v.period==x.period && v.quality==1 && v.rays && !night && !cabin && hardware.is_some());')
    return once(s, '''/// Read back after a completed frame. Every field was checked against the bound pipelines.
''', '''impl Scene {
    /// The F program set that encode() selects for a clear period. X variants replace this one only.
    fn xowner231(&self,period:u8)->Option<&Programs> {
        match period {0=>self.daylight.as_ref(),1=>self.clear_dusk.as_ref(),_=>None}
    }
}
/// Read back after a completed frame. Every field was checked against the bound pipelines.
''').replace('impl Scene {\n    /// The F program set', GATE + 'impl Scene {\n    /// The F program set')

def review(s):
    i = s.index('fn arc07_research231() {'); head, t = s[:i], s[i:]
    t = once(t, '    let period:u8=env::var("SKYARC_PERIOD").map_or(0,|v|v.parse().unwrap());\n',
                '    let period:u8=match env::var("SKYARC_PERIOD").as_deref(){Ok("0")=>0,Ok("1")=>1,v=>panic!("SKYARC_PERIOD refused: {v:?}")};\n')
    t = once(t, '    assert!(period==0 && (!taps || capture));\n', '    assert!(!taps || capture);\n')
    t = once(t, 'targets.setup_full(&d,&s,&kind,arm);', 'targets.setup_full(&d,&s,period,&kind,arm);')
    t = once(t, 'targets.full_evidence(&kind,arm);', 'targets.full_evidence(period,&kind,arm);')
    return head + t

def main():
    assert len(sys.argv) == 2, __doc__
    root = Path(sys.argv[1]).resolve(strict=True)
    assert root.is_relative_to(M/'work') or root.is_relative_to(H/'tmp'), 'isolated Arc07-Q2 copy only'
    assert root not in [M/'work', H/'tmp', *(M/'work'/n for n in ('x1', 'x1fix', 'xref', 'host', 'host2', 'host3', 'host4', 'host5'))], 'pass a new copy, not a source tree'
    for name, want in {**INPUT, **KEEP}.items():
        p = root/name
        assert p.is_file() and p.resolve() == p, p
        assert sha(p.read_bytes()) == want, f'{name} is not the x1fix version, or the patch is already applied'
        if name in INPUT: assert p.stat().st_nlink == 1, f'{name} is hard-linked'
    libs = {n: (H/'host'/Path(n).name).read_bytes() for n in ADD}
    for n, b in libs.items(): assert sha(b) == ADD[n] and not (root/n).exists(), n
    old = {n: (root/n).read_text() for n in INPUT}
    new = {n: f(old[n]) for n, f in zip(INPUT, (pipeline, scene, review))}
    for n, text in new.items():                         # all edits succeeded before the first write
        with (root/(n+'.xr2')).open('x') as f: f.write(text)
    for n, b in libs.items():
        with (root/n).open('xb') as f: f.write(b)
    for n in new: os.replace(root/(n+'.xr2'), root/n)   # new inode: a shared file is never written through
    assert all(sha((root/n).read_bytes()) == h for n, h in {**KEEP, **ADD}.items())
    diff = ''.join(l for n in new for l in difflib.unified_diff(old[n].splitlines(True), new[n].splitlines(True), 'a/'+n, 'b/'+n))
    print(json.dumps(dict(input=INPUT, output={n: sha((root/n).read_bytes()) for n in new}, added=ADD, unchanged=KEEP,
                          diff_sha=sha(diff.encode())), indent=1))
    return diff
if __name__ == '__main__': main()
