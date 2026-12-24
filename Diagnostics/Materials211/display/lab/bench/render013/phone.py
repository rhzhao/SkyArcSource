"""Create the 175 phone experiment in a disposable source copy. No installation."""
from pathlib import Path
import subprocess, sys
root = Path(__file__).resolve().parents[2]
work, lab = [Path(p).resolve() for p in sys.argv[1:]]
assert root not in (work,*work.parents) and not (work/'.git').exists()
apple = work/'graphics/src/apple'
base = root/'reports/isolation172'
patch = (base/'checks/diagnostic.patch').read_text()
for name in ('render','trial'):
    hunk = '--- a/graphics/src/apple/'+name+'.rs\n'
    part = hunk+patch.split(hunk)[1].split('--- a/')[0]
    subprocess.run(['patch','-p1','-F0'],cwd=work,input=part,text=True,check=True)

def edit(file, *pairs):
    s=file.read_text()
    for old,new in pairs:
        assert s.count(old)==1,old
        s=s.replace(old,new)
    file.write_text(s)

edit(work/'platform/Apple/build-native.sh',('CFBundleVersion="172"','CFBundleVersion="175"'))
edit(apple/'trial.rs',('ABCDEFGHKLMNOP','ANTBCZY'),
    ("for (slot, v) in [b'A', x, x, b'A'].into_iter().enumerate() {",
     """let abba = if arg("--reverse").is_some() {[x,b'A',b'A',x]} else {[b'A',x,x,b'A']};
                        for (slot, v) in abba.into_iter().enumerate() {"""),
    ("iso: b'A',","iso: arg(\"--flight-arm\").and_then(|s|s.bytes().next()).unwrap_or(b'A'),"),
    ("unwrap_or((b'A', b'A', 0, 0))","unwrap_or((self.iso, self.iso, 0, 0))"))
codes=[]
for tag in 'NTBCZY':
    for period in (range(4) if tag in 'NT' else [0]):
        file=tag+(str(period) if tag in 'NT' else '')+'.metal'
        src=(lab/file).read_text()
        assert src.count("tracer.intersect(")==5
        (apple/file).write_text(src)
        codes.append(f"""(b'{tag}', {period}) => include_str!("{file}"),""")
edit(apple/'pipeline.rs',('    fn compile(d:', '''
    pub(super) fn diagnostic(d:&DeviceRef, arm:u8, period:u8)->Result<Self,String>{
        let src=match (arm,period){
            '''+'\n'.join(codes)+'''
            _=>return Err("unknown diagnostic pipeline".into()),
        };
        Self::compile(d,true,src)
    }
    fn compile(d:'''))
edit(apple/'scene.rs',
 ('pub(super) struct Scene {','''pub(super) struct Scene {
    pub(super) iso:u8, diagnostic: Vec<(u8,u8,Programs)>,'''),
 ('        let sampler = SamplerDescriptor::new();','''
        let flags=std::env::args().collect::<Vec<_>>();
        let option=|name:&str| flags.windows(2).find(|w| w[0]==name).map_or("",|w|w[1].as_str());
        let mut diagnostic=Vec::new();
        for x in option("--isolate").bytes().chain(option("--flight-arm").bytes()){
            if x==b'A'{continue}
            for period in 0..4u8{
                if !b"NT".contains(&x) && period>0 {continue}
                if b"NT".contains(&x) && !option("--shots").is_empty() && !option("--shots").split(',').filter_map(|n| n.parse::<u8>().ok()).any(|n|n>0&&(n-1)/14==period) {continue}
                if diagnostic.iter().any(|&(a,p,_)|a==x&&p==period){continue}
                let pipes=objc::rc::autoreleasepool(||Programs::diagnostic(d,x,period))?;
                diagnostic.push((x,period,pipes));
                eprintln!("ISO ready {} period={}",x as char,period);
            }
        }
        let sampler = SamplerDescriptor::new();'''),
 ('            mist_test: MistTest::Normal,',"""            iso:b'A',diagnostic, mist_test: MistTest::Normal,"""),
 ('        let pipes = hardware.map_or(&self.raster, |(p, _)| p);','''        let pipes=if self.iso==b'A' {
            hardware.map_or(&self.raster,|(p,_)|p)
        }else{
            assert!(hardware.is_some());
            &self.diagnostic.iter().find(|(x,p,_)|*x==self.iso && (!b"NT".contains(x)||*p==v.period)).unwrap().2
        };'''),
 ('        u.page = [7.3, 0., 0., 1.];','''        u.page = [7.3, 0., 0., 1.];
        if self.iso!=b'A'{
            assert_eq!(u.optics[..2],[1.,1.]);
            assert_eq!(u.sun[3],[1.,0.24,0.12,0.][v.period as usize]);
            assert_eq!(u.canopy_origin[3],if v.period==2 {31.} else {0.});
        }'''))
