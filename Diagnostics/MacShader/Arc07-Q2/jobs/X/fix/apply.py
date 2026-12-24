"""python3 -B apply.py <fresh copy of work/x1>
R1 metering repair for the X test host. Edits pipeline.rs, scene.rs and review.rs of that copy only.
Shaders, attachments, draw order and the R1 resolve stay byte-identical. Text edit only: builds nothing."""
import difflib, hashlib, json, os, sys
from pathlib import Path
if not __debug__: raise RuntimeError('assertions required')
M = Path('/Volumes/SkyArcStorage/Diagnostics/MacShader/Arc07-Q2')
SRC = 'graphics/src/apple/'
X2 = '67d7530bbdff079d0ca16c2e3417426330bcc2d8aba77bb71e3a6c8ea53078c7'
R1 = '106c504f751823bc27ca6366d18b08b2ad99078260671509cdd4f47fa6991467'
INPUT = {
    SRC+'pipeline.rs': 'd24b8e2e568609e1b6b7a1b6d2dd14f551c7f4f7795f57a3ff5a25c1cfe510c2',
    SRC+'scene.rs': 'a948c9759117940ff7547a61bfb872bacf20a4212551acf249d698e9bb262aa1',
    SRC+'review.rs': '7edea6548a52ac80b226ec84f2666e9b84f7db325c60668ce9332e240261a1e9',
}
KEEP = {
    SRC+'pilot231.metal': X2,
    SRC+'xresolve_r1.metal': R1,
    SRC+'bench219/F/daylight.metal': 'd9148967f64ce605b3cbac2dcfeda91934b2ad2a6ac4b8209141c321d0a47378',
    'graphics/lab219_build.rs': 'a6216efb19ad2b05924df0e775e71c04a4a30590fe323893c1311d8812669498',
}
def sha(b): return hashlib.sha256(b).hexdigest()
def once(s, a, b):
    assert s.count(a) == 1, (s.count(a), a[:100])
    return s.replace(a, b)

def pipeline(s, build):
    s = once(s, '''// Main-pass program variants are built in the test harness once per process.
''', '''#[cfg(all(test,target_os="macos"))]
pub(super) const X2_SHA231:&str="%s";
#[cfg(all(test,target_os="macos"))]
pub(super) const X_R1_SHA231:&str="%s";
/// The resolve that a request really selects. Nothing is implied by a missing variable.
#[cfg(all(test,target_os="macos"))]
pub(super) fn xresolve231(kind:&str,want:Option<&str>)->Result<&'static str,String>{
    match (kind,want) {
        ("D",Some("r1"))=>Ok("r1"),
        ("D"|"N",Some("base"))=>Ok("base"),
        ("F"|"B"|"C",Some("base"))=>Ok("none"),
        _=>Err(format!("SKYARC_X_RESOLVE refused: kind={kind} value={want:?}")),
    }
}
/// What was compiled. Each digest is taken from the text handed to Metal.
#[cfg(all(test,target_os="macos"))]
pub(super) struct XBuild231 {
    pub programs:Programs,
    pub resolve:Option<Pipe>,
    pub arm:&'static str,
    pub resolve_sha:String,
    pub store_sha:String,
}
// Main-pass program variants are built in the test harness once per process.
''' % (X2, R1))
    s = once(s, 'pub(super) fn xfull231(&self,d:&DeviceRef,kind:&str)->Result<(Self,Option<Pipe>),String>{',
                "pub(super) fn xfull231(&self,d:&DeviceRef,kind:&str,arm:&'static str)->Result<XBuild231,String>{")
    s = once(s, '''        assert!(decorate || kind=="B");
''', '''        assert!(decorate || kind=="B");
        assert_eq!(resolve,arm!="none");
        assert!(kind=="D" || arm!="r1");
''')
    s = once(s, '''        let shader=d.new_library_with_source(src,&CompileOptions::new())?;
        let make_in=''', '''        let store_sha=source_digest::sha256_hex(src.as_bytes());
        assert_eq!(store_sha,X2_SHA231);
        let shader=d.new_library_with_source(src,&CompileOptions::new())?;
        let make_in=''')
    a = s.index('        let arm=std::env::var("SKYARC_X_RESOLVE")'); b = s.index('        Ok((p,extra))\n', a)
    old = s[a:b] + '        Ok((p,extra))\n'
    assert sha(old.encode()) == OLD_TAIL, sha(old.encode())
    s = once(s, old, '''        let (extra,resolve_sha)=match arm {
            "none"=>(None,String::from("none")),
            "base"=>(Some(makep("x2_screen","x2_resolve60",false,false)?),store_sha.clone()),
            "r1"=>{
                let text=include_str!("xresolve_r1.metal");
                let digest=source_digest::sha256_hex(text.as_bytes());
                assert_eq!(digest,X_R1_SHA231);
                let lib=d.new_library_with_source(text,&CompileOptions::new())?;
                (Some(make_in(&lib,"x2_screen","x2_resolve60_r1",false,false)?),digest)
            }
            _=>unreachable!(),
        };
        // sha= names the resolve library, or the only compiled library when nothing is resolved.
        eprintln!("xresolve kind={kind} resolve={arm} sha={} store={store_sha}",
            if arm=="none"{&store_sha}else{&resolve_sha});
        Ok(XBuild231{programs:p,resolve:extra,arm,resolve_sha,store_sha})
''')
    digest = build.split('// --- SHA-256')[1].split('\n', 1)[1]
    assert digest.count('pub fn ') == 1 and 'pub fn sha256_hex(data: &[u8]) -> String' in digest
    s += '\n#[cfg(all(test,target_os="macos"))]\nmod source_digest {\n' + digest + '''}
#[cfg(all(test,target_os="macos"))]
mod xresolve231_cases {
    use super::{source_digest::sha256_hex,xresolve231,X2_SHA231,X_R1_SHA231};
    #[test]
    fn request_is_explicit() {
        assert_eq!(xresolve231("D",Some("r1")).unwrap(),"r1");
        assert_eq!(xresolve231("D",Some("base")).unwrap(),"base");
        assert_eq!(xresolve231("N",Some("base")).unwrap(),"base");
        for kind in ["F","B","C"] {assert_eq!(xresolve231(kind,Some("base")).unwrap(),"none");}
        for kind in ["F","B","C","D","N","E",""] {
            for want in [None,Some(""),Some("none"),Some("R1"),Some("r2")] {
                assert!(xresolve231(kind,want).is_err(),"{kind} {want:?}");
            }
            if kind!="D" {assert!(xresolve231(kind,Some("r1")).is_err(),"{kind}");}
        }
        assert!(xresolve231("E",Some("base")).is_err());
    }
    #[test]
    fn digests_are_known() {
        assert_eq!(sha256_hex(b""),"e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855");
        assert_eq!(sha256_hex(b"abc"),"ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad");
        assert_eq!(sha256_hex(include_str!("pilot231.metal").as_bytes()),X2_SHA231);
        assert_eq!(sha256_hex(include_str!("xresolve_r1.metal").as_bytes()),X_R1_SHA231);
        assert_ne!(X2_SHA231,X_R1_SHA231);
    }
}
'''
    return s

def scene(s):
    s = once(s, '''    count:std::cell::Cell<u32>,
}
''', '''    count:std::cell::Cell<u32>,
    resolved:std::cell::Cell<u32>,
    arm:&'static str,
    resolve_sha:String,
    store_sha:String,
}
/// Read back after a completed frame. Every field was checked against the bound pipelines.
#[cfg(all(test,target_os="macos"))]
pub(super) struct XEvidence231<'a> {
    pub applied:u32,
    pub store_sha:&'a str,
    pub arm:&'a str,
    pub resolve_sha:&'a str,
}
''')
    s = once(s, 'pub(super) fn setup_full(&mut self,d:&DeviceRef,s:&Scene,kind:&str){',
                "pub(super) fn setup_full(&mut self,d:&DeviceRef,s:&Scene,kind:&str,arm:&'static str){")
    s = once(s, '''        if kind=="F" {return}
        let (programs,resolve)=s.daylight.as_ref().unwrap().xfull231(d,kind).unwrap();
''', '''        if kind=="F" {assert_eq!(arm,"none");return}
        let super::pipeline::XBuild231{programs,resolve,arm,resolve_sha,store_sha}=
            s.daylight.as_ref().unwrap().xfull231(d,kind,arm).unwrap();
''')
    s = once(s, 'write:ds(false),read:ds(true),count:std::cell::Cell::new(0)});',
                '''write:ds(false),read:ds(true),count:std::cell::Cell::new(0),
            resolved:std::cell::Cell::new(0),arm,resolve_sha,store_sha});''')
    s = once(s, '''    pub(super) fn full_evidence(&self,kind:&str)->u32{
        if kind=="F"{assert!(self.xfull.is_none());return 0}
''', '''    pub(super) fn full_evidence(&self,kind:&str,arm:&str)->XEvidence231<'_>{
        use super::pipeline::{X2_SHA231,X_R1_SHA231};
        if kind=="F"{
            assert!(self.xfull.is_none() && arm=="none");
            return XEvidence231{applied:0,store_sha:"none",arm:"none",resolve_sha:"none"}
        }
''')
    s = once(s, '''        assert_eq!(x.aux.is_some(),kind!="B");
        x.count.get()
''', '''        assert_eq!(x.aux.is_some(),kind!="B");
        assert_eq!(x.arm,arm);
        assert_eq!(x.store_sha,X2_SHA231);
        let facade=match kind {"B"=>"facade_fs","C"=>"x2_facade_fs60",_=>"x2_store60"};
        assert_eq!(x.programs.facade.label(),format!("xfull-{kind}-facade_vs-{facade}"));
        let (entry,digest)=match x.arm {
            "none"=>(None,"none"),
            "base"=>(Some("x2_resolve60"),X2_SHA231),
            "r1"=>(Some("x2_resolve60_r1"),X_R1_SHA231),
            _=>unreachable!(),
        };
        assert_eq!(x.resolve_sha,digest);
        assert_eq!(x.resolve.as_ref().map(|p|p.label().to_string()),
            entry.map(|name|format!("xfull-{kind}-x2_screen-{name}")));
        assert_eq!(x.resolved.get(),if entry.is_some(){x.count.get()}else{0});
        XEvidence231{applied:x.count.get(),store_sha:&x.store_sha,arm:x.arm,resolve_sha:&x.resolve_sha}
''')
    s = once(s, '''                triangle(e,resolve,3);
''', '''                triangle(e,resolve,3);
                a.resolved.set(a.resolved.get()+1);
''')
    return s

def review(s):
    s = once(s, '    assert!(warm >= 1 || capture);\n',
                '    assert!(capture || warm >= 2,"timing needs SKYARC_WARM of at least 2");\n')
    s = once(s, '''    assert!(matches!(kind.as_str(),"F"|"B"|"C"|"D"|"N"));
    assert!(!super::mobile_profile());
''', '''    assert!(matches!(kind.as_str(),"F"|"B"|"C"|"D"|"N"));
    let arm=super::pipeline::xresolve231(&kind,env::var("SKYARC_X_RESOLVE").ok().as_deref())
        .unwrap_or_else(|e|panic!("{e}"));
''')
    s = once(s, 'serial,rep,role,variant,aux,resolve,mask,applied,src"', 'serial,rep,role,variant,aux,resolve,mask,applied,src,resolve_arm,resolve_sha"')
    s = once(s, 'gpu_ms,heat,allocated").unwrap();', 'gpu_ms,heat,allocated,heat_before,read_blits").unwrap();')
    s = once(s, 'targets.setup_full(&d,&s,&kind);', 'targets.setup_full(&d,&s,&kind,arm);')
    s = once(s, '''                    super::scene::arm231(&mode,true);
''', '''                    let heat_before=thermal231();
                    super::scene::arm231(&mode,true);
''')
    s = once(s, '''                    let role=if rep<warm {"warm"} else if capture {"read"} else {"time"};
                    cmd.commit();cmd.wait_until_completed();assert_eq!(cmd.status(),MTLCommandBufferStatus::Completed);
''', '''                    let role=if rep<warm {"warm"} else if capture {"read"} else {"time"};
                    let blits=usize::from(read.is_some())+taps.as_ref().map_or(0,|v|v.len());
                    assert_eq!(role=="read",blits>0);
                    cmd.commit();cmd.wait_until_completed();assert_eq!(cmd.status(),MTLCommandBufferStatus::Completed);
''')
    s = once(s, '                    let applied=targets.full_evidence(&kind);\n',
                '                    let proof=targets.full_evidence(&kind,arm);\n                    let applied=proof.applied;\n')
    s = once(s, '                    let source=if kind=="F"{lab::lib_sha(id)}else{"' + X2 + '"};\n',
                '                    let source:&str=if kind=="F"{lab::lib_sha(id)}else{proof.store_sha};\n')
    s = once(s, '"{serial},{rep},{role},{kind},{},{},{},{applied},{source}",matches!(kind.as_str(),"C"|"D"|"N"),matches!(kind.as_str(),"D"|"N"),matches!(kind.as_str(),"C"|"D"))',
                '"{serial},{rep},{role},{kind},{},{},{},{applied},{source},{},{}",matches!(kind.as_str(),"C"|"D"|"N"),matches!(kind.as_str(),"D"|"N"),matches!(kind.as_str(),"C"|"D"),proof.arm,proof.resolve_sha)')
    i = s.index('fn arc07_research231() {'); head, t = s[:i], s[i:]        # the same words occur in older tests
    t = once(t, '                    for (page,lo,hi,bytes,alt) in state.trace{\n',
                '                    assert!(!state.trace.is_empty());\n                    for (page,lo,hi,bytes,alt) in state.trace{\n')
    t = once(t, '''                    let heat:isize=unsafe{
                        let info:*mut objc::runtime::Object=msg_send![objc::class!(NSProcessInfo), processInfo];
                        msg_send![info, thermalState]
                    };
''', '                    let heat=thermal231();\n')
    t = once(t, '{end:.9},{:.6},{heat},{alloc}"', '{end:.9},{:.6},{heat},{alloc},{heat_before},{blits}"')
    t = once(t, '                    if let Some(r)=read {r.save();}\n', '''                    // The offending row is already on disk when this stops the run.
                    if role=="time" {
                        assert!(uploads==0 && bytes==0 && blits==0,
                            "timed frame not steady: serial={serial} rep={rep} uploads={uploads} bytes={bytes} blits={blits}");
                    }
                    if let Some(r)=read {r.save();}
''')
    s = head + t
    return once(s, '''// Non-shipping macOS integration test only. Calls the engine's own Scene::encode.
''', '''fn thermal231()->isize {
    unsafe{
        let info:*mut objc::runtime::Object=msg_send![objc::class!(NSProcessInfo), processInfo];
        msg_send![info, thermalState]
    }
}

// Non-shipping macOS integration test only. Calls the engine's own Scene::encode.
''')

OLD_TAIL = '236cb36b8129645d495c3cfac757f04304efe8ec47115bdf778e4a5b579fb1e8'
def main():
    assert len(sys.argv) == 2, __doc__
    root = Path(sys.argv[1]).resolve(strict=True)
    assert root.is_relative_to(M/'work') or root.is_relative_to(M/'jobs/X/fix/tmp'), 'isolated Arc07-Q2 copy only'
    assert root not in [M/'work', M/'jobs/X/fix/tmp', *(M/'work'/n for n in ('x1', 'xref', 'host', 'host2'))], 'pass a new copy, not a source tree'
    for name, want in {**INPUT, **KEEP}.items():
        p = root/name
        assert p.is_file() and p.resolve() == p, p
        assert sha(p.read_bytes()) == want, f'{name} is not the prepared x1 version, or the patch is already applied'
        if name in INPUT: assert p.stat().st_nlink == 1, f'{name} is hard-linked'
    old = {n: (root/n).read_text() for n in INPUT}
    new = {SRC+'pipeline.rs': pipeline(old[SRC+'pipeline.rs'], (root/'graphics/lab219_build.rs').read_text()),
           SRC+'scene.rs': scene(old[SRC+'scene.rs']), SRC+'review.rs': review(old[SRC+'review.rs'])}
    for n, text in new.items():                         # all edits succeeded before the first write
        with (root/(n+'.xfix')).open('x') as f: f.write(text)
    for n in new: os.replace(root/(n+'.xfix'), root/n)  # new inode: a shared file is never written through
    assert all(sha((root/n).read_bytes()) == h for n, h in KEEP.items())
    diff = ''.join(l for n in new for l in difflib.unified_diff(old[n].splitlines(True), new[n].splitlines(True), 'a/'+n, 'b/'+n))
    print(json.dumps(dict(root=str(root), input=INPUT, output={n: sha((root/n).read_bytes()) for n in new},
                          unchanged=KEEP, diff_sha=sha(diff.encode())), indent=1))
    return diff
if __name__ == '__main__': main()
