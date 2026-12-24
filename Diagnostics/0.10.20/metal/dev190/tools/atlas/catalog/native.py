"""Instrument a disposable copy of the native generators. Game sources stay unchanged."""
from pathlib import Path
import shutil
base=Path('.local/catalog/extract')
dest=base/'src'
dest.mkdir(parents=True,exist_ok=True)
for name in ['world','harbour']:
 shutil.copyfile('graphics/src/'+name+'.rs',dest/(name+'.rs'))
 shutil.copytree('graphics/src/'+name,dest/name,dirs_exist_ok=True)
if not (base/'assets').exists():(base/'assets').symlink_to(Path('graphics/assets').resolve())
(base/'Cargo.toml').write_text('''[workspace]
[package]
name="skyarc-catalog"
version="0.1.0"
edition="2021"
[dependencies]
bytemuck="1"
glam="0.29"
flate2="1"
sky-world={path="'''+str(Path('crates/sky-world').resolve())+'"}\n')
def patch(file,old,new):
 p=dest/(file+'.rs')
 s=p.read_text()
 assert old in s,old
 p.write_text(s.replace(old,new,1))
patch('world','derive(Pod, Zeroable, Clone, Copy)','derive(Clone, Copy)')
patch('world','pub struct Tile {','const _: () = assert!(std::mem::size_of::<Vertex>()==44); unsafe impl Zeroable for Vertex {} unsafe impl Pod for Vertex {} pub struct Tile {')
def wrap(file,name,label=None,indent=''):
 p=dest/('world/'+file+'.rs')
 s=p.read_text()
 a=s.index('{',s.index('fn '+name+'('))+1
 b=s.index('\n'+indent+'}',a)
 p.write_text(s[:a]+'let atlas_start=m.indices.len();'+s[a:b]+'\ncrate::save(&format!("'+(label or name)+'"),m,atlas_start);'+s[b:])
# Keep the retired set available in the asset catalogue only.
patch('world','mod fleet;', 'mod fleet;\nmod fishing;')
patch('world/fishing','use sky_world::{FJORD_ELEVATION, FJORD_FIELD, VILLAGE};','''
const VILLAGE: [f32;2] = [3456.,20544.];
const FJORD_ELEVATION: f32 = 12.;
const FJORD_FIELD: [[f32;4];3] = [[4096.,20480.,24.,820.],[88.,12.,145.,840.],[620.,225.,0.,0.]];
''')
for name in 'fish stall drying_rack wayfinding bench planter porter_cart directory'.split():wrap('fishing/market',name)
patch('world/fishing/courtyard','let x = self.tangent;', 'let mark=m.indices.len();let x = self.tangent;')
patch('world/fishing/courtyard','\n    }\n}', '\n        crate::save(&format!("yard-{}",self.style%4),m,mark);\n    }\n}')
for name,key in [('gable','gable-{form}'),('quay','port'),('regional_airport','regional'),('road','lane-{artery}')]:wrap('fishing',name,key)
patch('world/fishing','        return;', '        crate::save(if w>55. {"east-hangar"}else if w<22. {"wharf"}else{"outbuilding"},m,atlas_start);return;')
patch('world/fishing','// Deck surface at 2.88','let heli=m.indices.len();// Deck surface at 2.88')
patch('world/fishing','crate::save(&format!("port")','crate::save("helipad",m,heli);crate::save(&format!("port")')
patch('harbour/marina','let origin = berth.offset();','let start=target.indices.len();let origin=berth.offset();')
patch('harbour/marina','.map(|j| base + (j - first)));','.map(|j| base + (j - first)));crate::save(&format!("marina-{}",berth.vessel),target,start);')
for name in ['tower','station','car']:wrap('lodge/cable',name,'cable-'+name+('-{odd}' if name=='car' else ''))
wrap('skerries','rock','rock-{k}')
wrap('skerries','tussock')
wrap('lodge','hut','hut-{i}')
for before,after,key in [('// A timber church','// Sheltered market','church'),('// Sheltered market','// Small coastal football','plaza'),('// Small coastal football','    (forms, porches)','pitch'),('for i in -2..3 {\n                let j = i as f32;', 'let tower = at(-224.', 'hangars'),('let tower = at(-224.','for s in [-1., 1.] {\n                let terminal','atc')]:
 patch('world/fishing',before,'let ref_'+key+'=m.indices.len();\n'+before)
 patch('world/fishing',after,'crate::save("'+key+'",m,ref_'+key+');\n'+after)
patch('world/fishing','let terminal = at(-227.', 'let start_at=m.indices.len();let terminal = at(-227.')
p=dest/'world/fishing.rs'
s=p.read_text()
i=s.index('\n            }',s.index('let start_at='))
p.write_text(s[:i]+'\n crate::save("annex",m,start_at);'+s[i:])
patch('world/lodge','// A T-shaped landing','let entry=self.indices.len();// A T-shaped landing')
patch('world/lodge','\n    }\n}\n#[cfg(test)]','\n crate::save("jetty",self,entry);\n    }\n}\n#[cfg(test)]')
patch('world/canoes','let mark = |','let start=self.indices.len();let mark = |')
patch('world/canoes','\n        }\n    }\n}', '\n crate::save("canoe",self,start);\n        }\n    }\n}')
patch('world/airfield','let p = Vec3::new(cx + side','let start=self.indices.len();let p = Vec3::new(cx + side')
patch('world/airfield','tint, 4.);','tint, 4.);crate::save("fixture",self,start);')
patch('harbour','m.sector(\n            start,','crate::save(&format!("kit-{id}"),m,start);m.sector(\n            start,')
with (dest/'world.rs').open('a') as f:f.write('''
pub fn catalog(){
 let mut m=Mesh::default();
 m.fishing();m.lodge();m.canoes();m.skerries();m.airfield(&mut Dice(7));
 crate::harbour::populate(&mut m);
 let mut forest=std::io::BufWriter::new(std::fs::File::create(".local/catalog/forest.bin").unwrap());
 use std::io::Write;
 for id in 0..TILE_COUNT{
 let m=detailed(id);
 for t in &m.vertices[m.glass_start as usize..]{
 let [x,_,z]=t.p;
 forest.write_all(&[t.paint[0] as u8]).unwrap();
 for n in [x,z]{forest.write_all(&(n.round() as i16).to_le_bytes()).unwrap();}
 }
 }
}
''')
(dest/'main.rs').write_text('''
#![allow(dead_code)]
mod world;mod harbour;
use std::io::Write;
thread_local!{static FILE:std::cell::RefCell<std::io::BufWriter<std::fs::File>>=std::cell::RefCell::new(std::io::BufWriter::new(std::fs::File::create(".local/catalog/native.bin").unwrap()));}
fn save(k:&str,m:&world::Mesh,start:usize){
 let idx=&m.indices[start..];if idx.is_empty(){return;}
 let a=*idx.iter().min().unwrap();let b=*idx.iter().max().unwrap();
 FILE.with(|f|{
 let mut f=f.borrow_mut();
 writeln!(f,"{} {} {}",k,b-a+1,idx.len()).unwrap();
 f.write_all(bytemuck::cast_slice(&m.vertices[a as usize..=b as usize])).unwrap();
 let u:Vec<u32>=idx.iter().map(|i|i-a).collect();
 f.write_all(bytemuck::cast_slice(&u)).unwrap();
 });
}
fn main(){world::catalog();}
''')


