#!/usr/bin/env python3
"""E2: add the optional MAC_SEQUENCE=1 mode to the isolated Mac test host.

usage: apply.py <copy of M/work/host, optionally already carrying E1>
Writes graphics/src/apple/review.rs in that copy only. All anchors are checked
before anything is written, so a mismatch leaves the copy untouched.
"""
from pathlib import Path
import hashlib, json, os, sys

M = Path('/Volumes/SkyArcStorage/Diagnostics/MacShader/Arc07-Q2')
FROZEN = [M/'work/host', M/'work/x1', M/'work/xref', Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU')]
FILE = 'graphics/src/apple/review.rs'
OPEN = 'fn arc07_research231() {'
CLOSE = 'pub(super) fn valid_pair4('

EDITS = [
 ('gate', '    assert!(warm >= 1 || capture);\n', '''\
    let sequence=match env::var("MAC_SEQUENCE").as_deref() {
        Err(env::VarError::NotPresent)|Ok("0")=>false,Ok("1")=>true,_=>panic!("sequence flag"),
    };
    assert!(!sequence || sequence_ok(&pts,warm,reps),"sequence: consecutive points, warm=0, reps=1");
    assert!(warm >= 1 || capture || sequence);
    let head=sequence.then(||pts[0]);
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
                    assert_eq!((state.frames,state.pages,state.bindings),(1,22,22));
                    assert!(!s.streaming());
                    record(0,0,0.); // drain stage samples, a no-op unless counters are enabled
                    let (uploads,bytes)=s.uploaded();
                    eprintln!("MAC_SEQ_WARM,{serial},{pre},{uploads},{bytes}");
                });
            }
            for rep in 0..(warm+reps) {
'''),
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

def patch(text):
    if 'MAC_SEQUENCE' in text or 'fn sequence_ok' in text:
        raise SystemExit('already applied')
    if text.count(OPEN) != 1 or text.count(CLOSE) != 1:
        raise SystemExit('test function markers not unique')
    a = text.index(OPEN); b = text.index(CLOSE)
    if a > b:
        raise SystemExit('test function markers out of order')
    body = text[a:b]
    for name, old, new in EDITS:
        if body.count(old) != 1:
            raise SystemExit(f'anchor {name}: {body.count(old)} matches')
        body = body.replace(old, new)
    return text[:a] + body + text[b:].rstrip('\n') + '\n' + TAIL

def main():
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    root = Path(sys.argv[1]).resolve(strict=True)
    if any(root == f or f in root.parents for f in FROZEN):
        raise SystemExit(f'refusing read-only tree {root}')
    path = root/FILE
    if path.resolve() != path or path.stat().st_nlink != 1:
        raise SystemExit('review.rs is linked to another file')
    raw = path.read_bytes()
    out = patch(raw.decode()).encode()
    tmp = path.with_name('.review.rs.e2')
    with open(tmp, 'xb') as f:
        f.write(out)
    os.chmod(tmp, path.stat().st_mode & 0o777)
    os.replace(tmp, path)
    sha = lambda x: hashlib.sha256(x).hexdigest()
    print(json.dumps({'file': str(path), 'before': sha(raw), 'after': sha(out)}))

if __name__ == '__main__':
    main()
