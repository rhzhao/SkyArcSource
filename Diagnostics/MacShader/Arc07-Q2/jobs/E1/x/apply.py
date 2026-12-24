#!/usr/bin/env python3
"""E1/x: add MAC_SEQUENCE=1 to an X test host. Text edit of review.rs only, builds nothing.

apply.py <copy of work/x1fix>                                     the frozen input, digests pinned
apply.py <copy of work/x2> --x2 <review.rs sha256> <scene.rs sha256>  a later X host, digests given by the main thread
Add --check to verify without writing. The copy must be M/work/x3 .. x9, or a name starting with one of them.
Every anchor, order and signature is checked before the first write. A mismatch leaves the copy untouched.
"""
from pathlib import Path
import difflib, hashlib, json, os, re, sys

M = Path('/Volumes/SkyArcStorage/Diagnostics/MacShader/Arc07-Q2')
HERE = Path(__file__).resolve().parent
SRC = 'graphics/src/'
REVIEW, SCENE = SRC + 'apple/review.rs', SRC + 'apple/scene.rs'
X1FIX = {REVIEW: '1e6af628de79a2b2cf19fb9ca85c36ccb6eafaa98953b2559d4837a56f5df21e',
         SCENE: '212a90f341aeae15cf8db22fd296cc96cea9c5e34e5f2af31fa916e6b0bc2cab'}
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
                    let proof=targets.full_evidence(&kind,arm);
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
 'let taps=match env::var("SKYARC_TAP").unwrap().as_str() {"yes"=>true,"no"=>false,_=>panic!("tap must be yes or no")};',
 'let kind=env::var("SKYARC_XFULL").expect("explicit diagnostic required");',
 'let arm=super::pipeline::xresolve231(&kind,env::var("SKYARC_X_RESOLVE").ok().as_deref())',
 'writeln!(actual,"serial,rep,role,variant,aux,resolve,mask,applied,src,resolve_arm,resolve_sha").unwrap();',
 'let q=d.new_command_queue();',
 'targets.setup_full(&d,&s,&kind,arm);',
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
 'let proof=targets.full_evidence(&kind,arm);',
 'let applied=proof.applied;',
 'let (uploads,bytes)=s.uploaded();',
 'if role=="time" {',
 'if let Some(values)=taps',
]
SIGNATURES = {
 SCENE: ['pub(super) fn arm231(mode:&str,capture:bool) {', 'pub(super) fn retire231()->Lab231 {',
         'pub(super) fn uploaded(&self) -> (u32, u64) {', 'pub(super) fn photo_tiles225(&self) -> Vec<usize> {',
         'pub fn streaming(&self) -> bool {', "pub(super) fn full_evidence(&self,kind:&str,arm:&str)->XEvidence231<'_>{",
         "pub(super) struct XEvidence231<'a> {\n    pub applied:u32,\n    pub store_sha:&'a str,\n    pub arm:&'a str,\n    pub resolve_sha:&'a str,\n}",
         '    pub pages: usize,\n    pub frames: usize,\n', 'let x=t.xfull.as_ref().filter(|_|measured);', 'x.count.set(x.count.get()+1);',
         'if measured && r.capture { r.trace.push('],
 REVIEW: ['fn record(n: u8, idx: usize, cpu_ms: f64) {'],
 SRC + 'session.rs': ['    pub fn cur(&self) -> &Frame {\n'],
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


def main():
    args = [x for x in sys.argv[1:] if x != '--check']
    check = len(args) != len(sys.argv) - 1
    want = dict(X1FIX)
    if len(args) == 4 and args[1] == '--x2':
        if not all(re.fullmatch('[0-9a-f]{64}', x) for x in args[2:]): raise SystemExit('--x2 needs two sha256 values')
        want = {REVIEW: args[2], SCENE: args[3]}
    elif len(args) != 1: raise SystemExit(__doc__)
    root = Path(args[0]).resolve(strict=True)
    mine = (HERE/'tmp').resolve() in root.parents
    if not mine and not (root.parent == (M/'work').resolve() and re.match('x[3-9]', root.name)):
        raise SystemExit(f'refusing {root}: pass a new copy named work/x3 to x9')
    old = {}
    for name in {**want, **SIGNATURES}:
        p = root/name
        if p.resolve() != p or not p.is_file() or p.stat().st_nlink != 1: raise SystemExit(f'{name}: not a private regular file')
        old[name] = p.read_bytes()
    for name, h in want.items():
        if sha(old[name]) != h: raise SystemExit(f'{name}: sha256 is {sha(old[name])}, expected {h}')
    for name, items in SIGNATURES.items():
        for t in items:
            n = old[name].decode().count(t)
            if n != 1: raise SystemExit(f'{name}: signature found {n} times, expected 1: {t.strip()}')
    text = old[REVIEW].decode()
    new = patch(text).encode()
    diff = ''.join(difflib.unified_diff(text.splitlines(True), new.decode().splitlines(True), 'a/' + REVIEW, 'b/' + REVIEW))
    if not check:
        path = root/REVIEW
        tmp = path.with_name('.review.rs.e1x')
        with open(tmp, 'xb') as f: f.write(new)
        os.chmod(tmp, path.stat().st_mode & 0o777)
        os.replace(tmp, path)  # a new inode, so nothing is written through a shared file
        assert sha(path.read_bytes()) == sha(new)
    print(json.dumps({'root': str(root), 'written': not check, 'base': 'x1fix' if want == X1FIX else 'x2, digests supplied',
        'input': {n: sha(b) for n, b in old.items()}, 'output': {REVIEW: sha(new)}, 'diff_sha256': sha(diff.encode())}, indent=1))
    return diff


if __name__ == '__main__':
    main()
