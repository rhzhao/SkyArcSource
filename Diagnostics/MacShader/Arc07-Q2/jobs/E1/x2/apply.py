#!/usr/bin/env python3
"""E1/x2: add MAC_SEQUENCE=1 to the X R2 test host. Text edit of review.rs only, builds nothing.

apply.py [--check] <M/work/x4, a fresh copy of work/x2>

work/x2 is x1fix after jobs/X/r2/apply.py. Every file that this edit or its evidence relies on is pinned below.
Digests, anchors, order and signatures are checked before the first write. A mismatch leaves the copy untouched.
"""
from pathlib import Path
import difflib, hashlib, json, os, re, sys

M = Path('/Volumes/SkyArcStorage/Diagnostics/MacShader/Arc07-Q2')
HERE = Path(__file__).resolve().parent
SRC = 'graphics/src/'
REVIEW, SCENE, PIPELINE = (SRC + 'apple/' + n for n in ('review.rs', 'scene.rs', 'pipeline.rs'))
SESSION = SRC + 'session.rs'
# From jobs/X/r2/apply-output.json. The libraries are listed by period, then slot: store, r1 resolve, r2 resolve.
LIBS = (('67d7530bbdff079d0ca16c2e3417426330bcc2d8aba77bb71e3a6c8ea53078c7',
         '106c504f751823bc27ca6366d18b08b2ad99078260671509cdd4f47fa6991467',
         '844fd5b6a5796952a77627aed78868f8d753b2ff3d1f3f4573a604eecff7a054'),
        ('860514fe761a92d566cec9a9d9f073e54153a6dd3558f67a1b24080ec43cb174',
         'ae48c95752b02630b6f5eabf811c0b6aa5cd2e8bc7e099f872c5b89dd08e071b',
         'a9dd9a7a022bf893e7b143cc25f267b2602d2f2277b744413f01950d715e9f1d'))
X2 = {REVIEW: '1df725a51666261882648c2131b662a7248dbe0355564cd4664b49e9e8cf8c0c',
      SCENE: '1ac739ee9f6c1d983646111376b36360d9f080c06e688602b4febca1227bfda9',
      PIPELINE: '139ccb3058164410badfef4cf5c3ee1c5684b44543151a1cab3f7d7db0c8deff',
      SESSION: '293dfa2fb42ffc2fab37c91a5e809bf7bfbde35f6c57cd4929f7dcacce354f86',
      SRC + 'apple/bench219/F/daylight.metal': 'd9148967f64ce605b3cbac2dcfeda91934b2ad2a6ac4b8209141c321d0a47378',
      SRC + 'apple/bench219/F/clear_dusk.metal': '01fbce1ec3ab591e1ca28dbb06c6e46411f6638687c8a4c2bae5d0ae5bff2fdc',
      **{f'{SRC}apple/{name}{end}.metal': LIBS[p][k] for p, end in enumerate(('', '_clear_dusk'))
         for k, name in enumerate(('pilot231', 'xresolve_r1', 'xresolve_r2'))}}
OUTPUT = 'c05a6a94e1cc11303853d8f5920a5e36e04057bcec76198007efefc11df2ada2'
OPEN = '\nfn arc07_research231() {\n'

# (name, old, new), in the order in which they occur in the test function.
EDITS = [
 ('gate', '    assert!(capture || warm >= 2,"timing needs SKYARC_WARM of at least 2");\n', '''\
    let sequence=match env::var("MAC_SEQUENCE").as_deref() {
        Err(env::VarError::NotPresent)|Ok("0")=>false,Ok("1")=>true,_=>panic!("sequence flag"),
    };
    assert!(!sequence || sequence_ok(&pts,warm,reps),"sequence: consecutive points, warm=0, reps=1");
    assert!(capture || sequence || warm >= 2,"timing needs SKYARC_WARM of at least 2");
    let head=sequence.then(||pts[0]);
'''),
 ('count', '        let mut count=0u32;\n', '''\
        let mut count=0u32;
        let mut settled=0u32; // X frames of the sequence preheat, always 0 otherwise
'''),
 ('preheat', '            for rep in 0..(warm+reps) {\n', '''\
            // Sequence only: settle the first pose. Reported on stderr, never in the CSV files.
            for pre in 0..(if head==Some(serial) {4} else {0}) {
                objc::rc::autoreleasepool(||{
                    super::scene::arm231(&mode,false);
                    let cmd=q.new_command_buffer();
                    s.encode(&d,cmd,&targets,&v,Some(&flight),true);
                    cmd.commit();cmd.wait_until_completed();assert_eq!(cmd.status(),MTLCommandBufferStatus::Completed);
                    let state=super::scene::retire231();
                    assert_eq!((state.frames,state.pages),(1,22));
                    assert!(s.planar_encoded && !s.streaming());
                    record(0,0,0.); // drain stage samples, a no-op unless counters are enabled
                    let (uploads,bytes)=s.uploaded();
                    eprintln!("MAC_SEQ_WARM,{serial},{pre},{uploads},{bytes}");
                    // The X pass counts these frames too, so they need the same proof.
                    let proof=targets.full_evidence(period,&kind,arm);
                    if kind!="F"{count+=1;} assert_eq!(proof.applied,count);
                    settled=count;
                    eprintln!("MAC_SEQ_X,{serial},{pre},{kind},{count},{},{},{}",proof.arm,proof.store_sha,proof.resolve_sha);
                });
            }
            for rep in 0..(warm+reps) {
'''),
 ('applied', '                    if kind!="F"{count+=1;} assert_eq!(applied,count);\n', '''\
                    if kind!="F"{count+=1;} assert_eq!(applied,count);
                    let applied=applied-settled; // frames in this file, as in a fixed run
'''),
 ('trace', '                    assert!(!state.trace.is_empty());\n', '''\
                    // A continuous route may look away from every facade page. A fixed point may not.
                    assert!(sequence || !state.trace.is_empty());
'''),
 ('steady', '                        assert!(uploads==0 && bytes==0 && blits==0,\n',
           '                        assert!((sequence || uploads==0 && bytes==0) && blits==0,\n'),
 ('evidence', '                    if let Some(r)=read {r.save();}\n', '''\
                    if sequence {
                        let tick=flight.cur().tick as usize;
                        assert_eq!(tick,2+4*(serial-1),"Nora clock");
                        assert!(v.pose.p.distance(pose.p)<0.001,"Nora pose");
                        // Terrain residency has hysteresis, so it can depend on the starting point.
                        let tiles=s.photo_tiles225();
                        let key=tiles.iter().fold(0xcbf29ce484222325u64,|h,&i|(h^i as u64).wrapping_mul(0x100000001b3));
                        eprintln!("MAC_SEQ,{serial},{tick},{},{key:016x}",tiles.len());
                    }
                    if let Some(r)=read {r.save();}
'''),
]
# Not edited, but the inserted code relies on each of them. Exactly once, in this order.
RELIED = [
 'let pts:Vec<usize>=points.split(\',\').map(|x|x.parse().unwrap()).collect();',
 'let capture=match env::var("SKYARC_READ").unwrap().as_str(){"0"=>false,"1"=>true,_=>panic!("read flag")};',
 'let period:u8=match env::var("SKYARC_PERIOD").as_deref(){Ok("0")=>0,Ok("1")=>1,v=>panic!("SKYARC_PERIOD refused: {v:?}")};',
 'assert!((1..=32).contains(&reps) && warm<=8 && period<=1);',
 'let taps=match env::var("SKYARC_TAP").unwrap().as_str() {"yes"=>true,"no"=>false,_=>panic!("tap must be yes or no")};',
 'assert!(!taps || capture);',
 'let kind=env::var("SKYARC_XFULL").expect("explicit diagnostic required");',
 'let arm=super::pipeline::xresolve231(&kind,env::var("SKYARC_X_RESOLVE").ok().as_deref())',
 'writeln!(actual,"serial,rep,role,variant,aux,resolve,mask,applied,src,resolve_arm,resolve_sha").unwrap();',
 'let q=d.new_command_queue();',
 'targets.setup_full(&d,&s,period,&kind,arm);',
 'let mut flight=Session::new(10,true);',
 'for serial in pts {',
 'let pose=nora::fly(&mut flight,t);',
 'let v=View{eye,vp,pose:flight.sample(),camera:0,period,',
 'super::scene::arm231(&mode,true);',
 'let begin=Instant::now();',
 's.encode(&d,cmd,&targets,&v,Some(&flight),true);',
 'let role=if rep<warm {"warm"} else if capture {"read"} else {"time"};',
 'assert_eq!(role=="read",blits>0);',
 'let state=super::scene::retire231();',
 'let proof=targets.full_evidence(period,&kind,arm);',
 'let applied=proof.applied;',
 'assert_eq!(id,2+period);',
 'let (uploads,bytes)=s.uploaded();',
 'if role=="time" {',
 'if let Some(values)=taps',
]
SIGNATURES = {
 SCENE: ['pub(super) fn arm231(mode:&str,capture:bool) {', 'pub(super) fn retire231()->Lab231 {',
         'pub(super) fn uploaded(&self) -> (u32, u64) {', 'pub(super) fn photo_tiles225(&self) -> Vec<usize> {',
         'pub fn streaming(&self) -> bool {', "pub(super) fn full_evidence(&self,period:u8,kind:&str,arm:&str)->XEvidence231<'_>{",
         "pub(super) fn setup_full(&mut self,d:&DeviceRef,s:&Scene,period:u8,kind:&str,arm:&'static str){",
         'assert_eq!(x.period,period);', 'let pins=&X_SHA231[usize::from(period)];',
         'assert!(self.xowner231(x.period).is_some_and(|p|std::ptr::eq(p,pipes)));', '&& v.period==x.period &&',
         'match period {0=>self.daylight.as_ref(),1=>self.clear_dusk.as_ref(),_=>None}',
         "pub(super) struct XEvidence231<'a> {\n    pub applied:u32,\n    pub store_sha:&'a str,\n    pub arm:&'a str,\n    pub resolve_sha:&'a str,\n}",
         '    pub pages: usize,\n    pub frames: usize,\n', 'let x=t.xfull.as_ref().filter(|_|measured);', 'x.count.set(x.count.get()+1);',
         'if measured && r.capture { r.trace.push('],
 REVIEW: ['fn record(n: u8, idx: usize, cpu_ms: f64) {'],
 PIPELINE: ['("D",Some("r2"))=>Ok("r2"),', 'sha={} store={store_sha} period={}",'],
 SESSION: ['    pub fn cur(&self) -> &Frame {\n'],
}
TAIL = '''
fn sequence_ok(points:&[usize],warm:usize,reps:usize)->bool {
    warm==0 && reps==1 && points.len()>=2 && points.windows(2).all(|w|w[0].checked_add(1)==Some(w[1]))
}
#[test]
fn sequence_gate(){
    assert!(sequence_ok(&[211,212,213],0,1) && sequence_ok(&(1..=690).collect::<Vec<_>>(),0,1));
    for bad in [&[][..],&[211],&[211,213],&[212,211],&[211,211],&[211,212,214],&[usize::MAX,0]] {
        assert!(!sequence_ok(bad,0,1),"{bad:?}");
    }
    for (warm,reps) in [(1,1),(4,1),(0,0),(0,2)] {assert!(!sequence_ok(&[211,212],warm,reps));}
}
'''


def sha(b):
    return hashlib.sha256(b).hexdigest()


def body(text):
    """Start and end of the test function. rustfmt or not, it closes at column 0."""
    if text.count(OPEN) != 1: raise SystemExit('arc07_research231 is not unique')
    a = text.index(OPEN) + 1
    return a, text.index('\n}\n', a) + 3


def patch(text):
    for word in ('MAC_SEQUENCE', 'MAC_SEQ', 'sequence_ok', 'sequence_gate'):
        if word in text: raise SystemExit(f'{word} is already there: applied before, or another version of this feature')
    a, b = body(text)
    part = text[a:b]
    if re.search(r'\bsettled\b|\bhead\b|\bsequence\b', part): raise SystemExit('a new name would shadow an existing one')
    for what, items in (('anchor', [old for _, old, _ in EDITS]), ('relied-on line', RELIED)):
        at = -1
        for t in items:
            n = part.count(t)
            if n != 1: raise SystemExit(f'{what} found {n} times, expected 1: {t.strip()}')
            if part.index(t) <= at: raise SystemExit(f'{what} out of order: {t.strip()}')
            at = part.index(t)
    for _, old, new in EDITS: part = part.replace(old, new)
    return text[:a] + part + text[b:].rstrip('\n') + '\n' + TAIL


def signatures(texts):
    for name, items in SIGNATURES.items():
        for t in items:
            n = texts[name].count(t)
            if n != 1: raise SystemExit(f'{name}: signature found {n} times, expected 1: {t.strip()}')


def main():
    args = [x for x in sys.argv[1:] if x != '--check']
    check = len(args) != len(sys.argv) - 1
    if len(args) != 1: raise SystemExit(__doc__)
    root = Path(args[0]).resolve(strict=True)
    if root != (M/'work').resolve()/'x4' and (HERE/'tmp').resolve() not in root.parents:
        raise SystemExit(f'refusing {root}: pass a new copy of work/x2 named work/x4')
    old = {}
    for name, want in X2.items():
        p = root/name
        if p.resolve() != p or not p.is_file() or p.stat().st_nlink != 1: raise SystemExit(f'{name}: not a private regular file')
        old[name] = p.read_bytes()
        if sha(old[name]) != want: raise SystemExit(f'{name}: sha256 is {sha(old[name])}, expected {want}')
    signatures({n: old[n].decode() for n in SIGNATURES})
    text = old[REVIEW].decode()
    new = patch(text).encode()
    if sha(new) != OUTPUT: raise SystemExit(f'the result would be {sha(new)}, expected {OUTPUT}')
    diff = ''.join(difflib.unified_diff(text.splitlines(True), new.decode().splitlines(True), 'a/' + REVIEW, 'b/' + REVIEW))
    if not check:
        path = root/REVIEW
        tmp = path.with_name('.review.rs.e1x2')
        with open(tmp, 'xb') as f: f.write(new)
        os.chmod(tmp, path.stat().st_mode & 0o777)
        os.replace(tmp, path)  # a new inode, so nothing is written through a shared file
        assert sha(path.read_bytes()) == OUTPUT
    print(json.dumps({'base': 'work/x2 = x1fix + jobs/X/r2', 'written': not check, 'input': X2, 'output': {REVIEW: sha(new)},
                      'diff_sha256': sha(diff.encode())}, indent=1))
    return diff


if __name__ == '__main__':
    main()
