"""Offline CPU geometry replay for base (page zero) only, no GPU or application."""
from cpu232 import *
import zlib
def build(out):
    scene=(A/'scene.rs').read_text()
    prefix=(out/'camera_cpu.rs').read_text().split('fn main(){')[0]
    src='''#![allow(dead_code,unused_imports)]
#[path="@SRC@"]
mod pure {

    pub mod period;
    pub mod harbour;
    pub mod traffic;
}
pub(crate) use pure::{period,harbour,traffic};
#[path="@SRC@/world"]
mod world {
@WORLD@
}
// iOS does not call the macOS-only editor hooks.
mod studio {
    pub fn lake_mesh(_: &mut crate::world::Mesh) {}
    pub fn append(_: &mut crate::world::Mesh) {}
}
use glam::Vec4;
use world::{Mesh,Tile};
use world::survey::{MirrorFlags,mirror_runs,SurveyVertex};
use std::ops::Range;
'''.replace('@SRC@',str(B/'graphics/src')).replace('@WORLD@',(B/'graphics/src/world.rs').read_text().replace('../assets/',str(B/'graphics/assets')+'/'))+prefix+extract(scene,'fn planes(vp:', 'fn send(')
    # Reconstruct main intervals independently of the instrumented coalescer.
    src+='''fn subset_ranges232(tiles:&[Tile],mut visible:impl FnMut(&Tile)->bool,mut emit:impl FnMut(Range<u32>)) {
        let mut ranges:Vec<Range<u32>>=vec![];
        for t in tiles {
            if !visible(t) { continue; }
            if let Some(last)=ranges.last_mut().filter(|r|r.end==t.far.start) {last.end=t.far.end;}
            else {ranges.push(t.far.clone());}
        }
        for run in ranges {emit(run);}
    }
    '''
    geometry=(A/'geometry.rs').read_text()
    src+='use world::{Vertex,TILE_COUNT};\n'
    src+=extract(geometry,'pub(super) const SLOTS:', 'use crate::world::survey').replace('pub(super) ','')
    src+=extract(geometry,'fn cost(m:', 'pub(super) struct Stream')
    src+=(HERE/'terrain_cpu.inc').read_text()
    src+='''
fn main(){
    let city=world::map_settlements(true,world::lighting::Bake::Survey,Some(127));
    let flags=MirrorFlags::new(&city,false);
    let packed=city.vertices.iter().map(SurveyVertex::quantize).collect::<Vec<_>>();
    let mut vertices=flate2::Crc::new();
    vertices.update(bytemuck::cast_slice(&packed));
    let mut indices=flate2::Crc::new();
    indices.update(bytemuck::cast_slice(&city.indices));
    println!("{:?}",[packed.len()*28,vertices.sum() as usize,city.indices.len()*4,indices.sum() as usize]);
    drop(packed);
    let tiles=terrain_tiles();
    let mut active=std::collections::BTreeSet::new();
    let mut costs=[None;TILE_COUNT];
    for j in 0..690 {
        let ticks=(4*j) as f32;
        let s=at(ticks/120.-LEAD);
        let (eye,vp)=camera(s,2853./2007.);
        let absolute=s.p+eye;
        let clip=planes(vp);
        let reflect=Mat4::from_translation(Vec3::Y*(-2.*s.p.y))*Mat4::from_scale(Vec3::new(1.,-1.,1.));
        let sides=planes(vp*reflect);
        let cutoff=f32::INFINITY;
'''+extract(scene,'        let visible = |sides:','        let proxy = if quad')+'''
        let mut main=Vec::new();
        let mut mirror=Vec::new();
        subset_ranges232(&city.scenery,|t|visible(&clip,t)&&range(t,1.),|ix|{
            if ix.end>ix.start { main.push([ix.start,ix.end]); }
        });
        mirror_runs(&city.scenery,&flags.scenery,|t|visible(&sides,t)&&range(t,0.18),|dry,ix|{
            if ix.end>ix.start { mirror.push([ix.start,ix.end,dry as u32]); }
        });
        let (uploads,charged)=residency(&tiles,s.p,s.v,&mut active,&mut costs);
        let ids=active.iter().copied().collect::<Vec<_>>();
        let fine=tiles.iter().filter(|t|visible(&clip,t) && t.center.distance_squared(s.p)<DETAIL.powi(2)
            && active.contains(&t.id)).map(|t| t.id).collect::<Vec<_>>();
        println!("[{:?},{:?},{:?},{:?},{},{}]",main,mirror,ids,fine,uploads,charged);
    }
}
'''
    dest=out/'base_cpu.rs'
    dest.write_text(src)
    libs={'glam':'a9b74585eb23c0a3','flate2':'21e91b89807056fe','bytemuck':'65172d6a0498580e',
          'sky-world':'e95172daf69d0bab'}
    cmd=[TOOLS/'rustc','--edition=2021','-C','opt-level=2','-C','embed-bitcode=yes','-C','lto=thin',
         '--cfg','feature="apple-native"',dest,'-o',out/'base_cpu']
    for key,h in libs.items():
        name=key.replace('-','_')
        cmd+=['--extern',name+'='+str(DEPS/key/h/'out'/f'lib{name}-{h}.rlib')]
    for path in sorted(DEPS.glob('*/*/out')):
        if path.parent.parent.name.startswith('sky-arc'):continue
        cmd+=['-L','dependency='+str(path)]
    subprocess.run(cmd,check=True,env=dict(os.environ,OUT_DIR=str(DEPS/'sky-arc/99f54b605ee843ef/out')))
    data=subprocess.check_output([out/'base_cpu'],text=True)
    (out/'base_cpu.jsonl').write_text(data)
    rows=[json.loads(x) for x in data.splitlines()]
    print('CPU packed base page',rows[0],len(rows)-1)
    assert len(rows)==691 and rows[0]==[140194460,3664489262,51513336,2818784430]
if __name__=='__main__':
    assert sys.argv[1].isalnum()
    build(HERE/'samples'/sys.argv[1])
