"""Stand-alone lab. Freeze source, packet, capture and compiler inputs before launch."""
import csv, hashlib, json, os, re, subprocess
from pathlib import Path
from candidate import F, transform

here = Path(__file__).resolve().parent
os.chdir(here)
os.environ.update(TMPDIR=str(here), PYTHONDONTWRITEBYTECODE="1")
base = Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU')
host = base / '223/Solar01/work/solar225/graphics'
O = base / '227/OldTown'
tool = Path('/Volumes/SkyArcStorage/Library/SkyArc/Rust')
rust = tool / 'rustup/toolchains/stable-aarch64-apple-darwin/bin/rustc'
bld = tool / 'target/release/build'
libs = {'glam':'a9b74585eb23c0a3','flate2':'21e91b89807056fe','bytemuck':'65172d6a0498580e'}
def req(test,msg):
    if not test: raise ValueError(msg)
def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
def sl(src, a, b):
    start=src.index(a)
    return src[start:src.index(b,start)]
def csvrows(p):
    with p.open() as f: return list(csv.DictReader(f))
def main():
    req(digest(Path('frozen.sha256'))=='00aceb0aa788f46b72b4f0724c1bf11a9e1128ad828e45eec45e89e9c2c72522', 'frozen manifest')
    req('1.100.1' in subprocess.check_output([str(rust),'--version'],text=True),'compiler')
    for line in Path('frozen.sha256').read_text().splitlines():
        h,p = line.split('  ',1)
        req(digest(Path(p)) == h, p)
    pins=json.loads((O/'R2/pins.json').read_text())
    for lib,h in F.items():
        src=(O/f'R2/{lib}.metal').read_text()
        req(pins['arm']=='F' and pins['libs'][lib]['F']==h and transform(src,lib)==src,lib)
        try: transform(src+' ',lib)
        except ValueError: pass
        else: raise ValueError('changed shader accepted')
        req(src.count('fragment facade_fsOutput facade_fs(')==1 and 'metal::float4 paint [[user(loc2), center_perspective]]' in src,lib)
        Path(lib+'.diff').write_text('')
    req(transform('unchanged','other')=='unchanged','other')
    records=[]
    for i,(lib,h) in enumerate(F.items()):
        p=O/'runs'/['r2-F','r2-dusk-F'][i]/'data'
        ns,fs,rs=[csvrows(p/(k+'.csv')) for k in ['nora','flight','route218']]
        req(len(ns)==len(fs)==len(rs)==690,'length')
        curr=[]
        for j,(n,f,r) in enumerate(zip(ns,fs,rs),1):
            req(n['serial']==r['serial']==str(j) and n['aircraft']=='Arc07' and n['t']==f['t'] and n['id']==f['id'],'identity')
            req(all(r[s]=='F' for s in ('arm','requested','actual','library_origin')) and r['library_sha256']==h, 'arm')
            req(f['period']==str(i) and [f[s] for s in ['quality','weather','rt','fx','w','h','out_w','out_h']]==['1','0','1','1','1536','1081','2853','2007'],'quality')
            curr.append(','.join([str(j),f['t'],n['shot'],f['x'],f['y'],f['z'],n['cx'],n['cy'],n['cz']]))
        if i: req(records==curr,'pose inputs differ by period')
        records=curr
    Path('poses.csv').write_text('\n'.join(records)+'\n')
    def read(path): return (host/'src'/(path+'.rs')).read_text()
    k,w,s,u,r,n=map(read,['world/kovik','world','apple/scene','world/survey','apple/route','apple/route/nora'])
    layers=re.findall(r'district!\("(atlas\d+)", "(\d+)"\)',k)
    req(layers==[('atlas'+ver,f'{j:02}') for j,ver in enumerate(['150','150','152','152','150','152','150','154'],1)],'layers')
    paths=[str(host/'assets'/v/(d+'.z')) for v,d in layers]
    # Copy geometry-producing code directly. After flush, consume metadata
    # slabs only to verify their layout and stream checksum. No scene assembly.
    code = '''
use std::{io::{BufRead,BufReader,Read},ops::Range};
use bytemuck::{Pod,Zeroable};
use glam::{Vec3, Vec4, Quat, Mat4};
use flate2::read::ZlibDecoder;
''' + sl(w,'#[repr(C)]\n#[derive(Pod, Zeroable, Clone, Copy)]\npub struct Vertex','#[derive(Default)]\npub struct Mesh') + '''
#[derive(Default)]
struct Mesh {vertices: Vec<Vertex>, indices: Vec<u32>, tiles: Vec<Tile>, scenery:Vec<Tile>, casters:Range<u32>}
impl Mesh {
''' + sl(w,'    fn cluster(&mut self, first: usize)', '    fn landmarks(') + '}\n' + sl(u,'#[repr(C)]','fn static_dry(') + sl(k,"struct Pack<'a>",'pub(super) fn port_clear') + sl(k,'fn flush(batch:', '    let m = scene;') + '''
    let _=city.slab::<[f32;12]>();
    let _=city.slab::<[f32;4]>();
    let _=city.slab::<[f32;9]>();
    assert!(city.done());
}
''' + sl(r,'#[derive(Clone, Copy)]\npub struct Pose','fn smooth(') + sl(n,'pub const LEAD:', '#[test]') + sl(n,'type Knot =','pub fn fly(') + sl(s,'fn planes(', 'fn send(') + 'const PACKS: [&str;8] = ' + json.dumps(paths)+';\n'
    code += """
mod reference {
    use super::{View,Tile,Page,Parent,Span,Identity,Range,Vec4};
    use std::cell::RefCell;
    struct Geometry(Identity);
    type Encoder=RefCell<Vec<Parent>>;
    impl Geometry {
        fn draw(&self,e:&Encoder,r:Range<u32>) {
            if r.is_empty(){return}
            assert_eq!(r.start%3+r.end%3,0);
            e.borrow_mut().push(Parent{id:self.0,ix:Span{lo:r.start/3,hi:r.end/3,k:0}});
        }
    }
""" + sl(s,"fn subset<'a>(", '// Same uniforms, material functions') + """
    pub(super) fn check(s:&View,pages:&[Page],parents:&[Parent]){
        let e=RefCell::new(Vec::new());
        let clip=s.clip;
        let eye=s.eye;
        let absolute=s.p+eye;
        let cutoff=f32::INFINITY;
        let detail=1.0;
""" + sl(s,"        let visible = |sides:",'        let proxy = if quad') + """
        for p in pages {
            subset(&Geometry(p.id),&e,&p.tiles,|t|visible(&clip,t)&&range(t,detail));
        }
        assert_eq!(e.into_inner(),parents);
    }
}
"""
    Path('frozen.rs').write_text(code)
    args=[str(rust),'--edition=2021','-O','-Adead_code','-Aunused_variables','dispatch.rs','-o','dispatch']
    for key,h in libs.items():
        args+=['--extern',f'{key}={bld/key/h/"out"/("lib"+key+"-"+h+".rlib")}']
    for name in ('bytemuck_derive','miniz_oxide','adler2','simd-adler32','crc32fast','cfg-if'):
        for d in sorted((bld/name).glob('*/out')): args+=['-L','dependency='+str(d)]
    subprocess.run(args, check=True)
    subprocess.run(['./dispatch'], check=True)
if __name__=='__main__': main()
