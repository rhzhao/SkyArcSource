from pathlib import Path
import hashlib,difflib,os
if not __debug__:raise RuntimeError('assertions required')
D=Path(__file__).resolve().parents[2];S=Path('graphics/src/apple')
L=D/'work/labmac';T=D/'work/labtap';diff=''
assert T.resolve()==T and L.resolve()==L and T!=L
def once(t,a,b):
 assert t.count(a)==1,(a,t.count(a))
 return t.replace(a,b,1)
def put(f,data):
 global diff
 p=T/S/f;old=(L/S/f).read_text()
 assert p.resolve()==p and p.stat().st_nlink==1 and not p.samefile(L/S/f)and p.read_text()in [old,data]
 diff+=''.join(difflib.unified_diff(old.splitlines(True),data.splitlines(True),fromfile=str('a/'+str(S/f)),tofile=str('b/'+str(S/f))))
 p.write_text(data)
a=(L/S/'scene.rs').read_text()
a+="""
#[cfg(all(test,target_os="macos"))]
impl Targets {
    pub(super) fn inputs231(&self)->[(&'static str,&TextureRef);2] {
        [("main",&self.image),("planar",&self.mirror)]
    }
}
"""
r=(L/S/'review.rs').read_text()
fn=r[r.index("    fn take(",r.index('impl SampledFrame {')):r.index('    fn save(self)',r.index('impl SampledFrame {'))]
fn=once(fn,'fn take(','fn pre231(')
fn=once(fn,'targets: &Targets,','target: &TextureRef, tag:&str,')
fn=once(fn,'let [w, h] = targets.size.map(u64::from);','''let (w,h)=(target.width(),target.height());
        assert_eq!(target.pixel_format(),COLOR);
        assert_eq!((w,h), if tag=="main" {(1536,1081)} else {(768,541)});''')
fn=once(fn,'&targets.color,','target,')
fn=once(fn,'"{id:02}', '"{tag}/{id:02}')
r+='\nimpl SampledFrame {\n'+fn+'}\n'
r=once(r,'let mut log=fs::File::create(dir.join("observed.csv")).unwrap();','''let taps=match env::var("SKYARC_TAP").unwrap().as_str() {"yes"=>true,"no"=>false,_=>panic!("tap must be yes or no")};
    assert!(period==0 && capture && reps==1 && warm==0);
    if taps {for name in ["main","planar"]{fs::create_dir(dir.join(name)).unwrap();}}
    let mut log=fs::File::create(dir.join("observed.csv")).unwrap();''')
r=once(r,'let role=if rep<warm','''assert_eq!(mode,"F");
                    assert!(s.planar_encoded);
                    let taps=taps.then(|| targets.inputs231().map(|(tag,t)| SampledFrame::pre231(&d,cmd,t,tag,&dir,serial as u32,rep as u32)));
                    let role=if rep<warm''')
r=once(r,'if let Some(r)=read {r.save();}','if let Some(r)=read {r.save();}\n                    if let Some(values)=taps { for tap in values {tap.save();} }')
put('scene.rs',a);put('review.rs',r)
(D/'tools/metalstage/patch.diff').write_text(diff)
print(hashlib.sha256(diff.encode()).hexdigest())
