# Compute the real 188 packed receiver cap independently for each candidate layer set.
from pathlib import Path
import os
path=Path('check/src')
tr=(Path(os.environ['E'])/'frozen/graphics/src/apple/trace.rs').read_text()
s=tr[tr.index('    pub fn sun_bounds('):tr.index('    fn add_terrain(')]
prefix=Path('falls.rs').read_text()
prefix=prefix[:prefix.index('fn emit(')]+'''
mod period {
    use glam::Vec3;
    use crate::world::lighting::period::{DAY_SUN,LOW_SUN,SUNSET_SUN};
    pub enum TimeOfDay {Day,Dusk,Sunset}
    impl TimeOfDay {
      pub(crate) fn sun(&self)->Vec3 {
        Vec3::from(match self{Self::Day=>DAY_SUN,Self::Dusk=>LOW_SUN,Self::Sunset=>SUNSET_SUN}).normalize()
      }
    }
}
struct Store {points:Vec<[f32;3]>}
struct Probe {classes:Vec<Store>}
impl Probe {
'''
tail='''
}
fn main(){
 let mut m=world::map_settlements(true,Bake::Survey,Some(127));
 world::kovik::districts(&mut m,|_|{});
 let initial=m.reflection_grid();drop(m);
 let mut ctx=Probe{classes:(0..4).map(|_|Store{points:Vec::new()}).collect()};
 let src=std::fs::read("unlimited.bin").unwrap();
 for a in bytemuck::cast_slice::<u8,f32>(&src).chunks_exact(12) {
    ctx.classes[a[11] as usize].points.extend_from_slice(&[[a[0],a[1],a[2]],[a[3],a[4],a[5]],[a[6],a[7],a[8]]]);
 }
 drop(src);
 assert_eq!(ctx.classes[0].points.len()+ctx.classes[1].points.len(),3628816*3);
 for layer in [3,2,1]{
   let mut out=initial[..768*768].to_vec();
   ctx.classes.truncate(layer+1);
   ctx.sun_bounds(&mut out);
   std::fs::write(format!("bounds-{layer}.bin"),bytemuck::cast_slice(&out)).unwrap();
   println!("max_class={layer}, triangles={}",ctx.classes.iter().map(|v|v.points.len()/3).sum::<usize>());
 }
}
'''
(path/'cap.rs').write_text(prefix+s+tail)
manifest=path.parent/'Cargo.toml'
if 'name = "cap"' not in manifest.read_text():
 with manifest.open('a') as f:f.write('\n[[bin]]\nname = "cap"\npath = "src/cap.rs"\n')
