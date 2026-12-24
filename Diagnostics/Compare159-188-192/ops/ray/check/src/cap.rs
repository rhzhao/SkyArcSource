#![allow(dead_code,unused_imports,unexpected_cfgs)]
mod gpu { #[derive(Copy,Clone,Debug,PartialEq,Eq)] pub enum TimeOfDay {Day,Dusk,Sunset,Night} }
mod world; mod harbour; mod traffic;
mod studio { pub fn lake_mesh(_: &mut crate::world::Mesh){} pub fn append(_: &mut crate::world::Mesh){} }
use world::{Mesh,Vertex,lighting::Bake};use glam::Vec3;
use std::io::{BufWriter, Write};
include!("filter.rs");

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
    pub fn sun_bounds(&self, blocks: &mut [[f32; 4]]) {
        use crate::period::TimeOfDay;
        const N: i32 = 768;
        const CELL: f32 = 64.;
        let idx = |x: i32, z: i32| (x + z * N) as usize;
        let cell = |x: f32| ((x + 24576.) / CELL).floor() as i32;
        let mut tops = vec![f32::NEG_INFINITY; (N * N) as usize];
        for store in &self.classes {
            for t in store.points.chunks_exact(3) {
                let [a, b, c] = [Vec3::from(t[0]), Vec3::from(t[1]), Vec3::from(t[2])];
                let lo = a.min(b).min(c) - Vec3::splat(0.125);
                let hi = a.max(b).max(c) + Vec3::splat(0.125);
                for z in cell(lo.z).max(0)..=cell(hi.z).min(N - 1) {
                    for x in cell(lo.x).max(0)..=cell(hi.x).min(N - 1) {
                        let h = &mut tops[idx(x, z)];
                        *h = h.max(hi.y);
                    }
                }
            }
        }
        let project = |sun: Vec3| {
            let mut bounds = vec![0u16; tops.len()];
            for (i, top) in tops.iter().copied().enumerate() {
                if top <= -8. {
                    continue;
                }
                // Nearest sample on [0,1150] is within 32 m, and rounding
                // the horizontal offset moves it by at most another 32 m.
                for step in 0..=18 {
                    let offset = sun * (step as f32);
                    let h = top + 8. - sun.y * ((step as f32 - 0.5) * CELL).max(0.);
                    if h <= 0. {
                        break;
                    }
                    let h = h.ceil().min(4095.) as u16;
                    let x = i as i32 % N - offset.x.round() as i32;
                    let z = i as i32 / N - offset.z.round() as i32;
                    for j in (z - 1).max(0)..=(z + 1).min(N - 1) {
                        for k in (x - 1).max(0)..=(x + 1).min(N - 1) {
                            let b = &mut bounds[idx(k, j)];
                            *b = (*b).max(h);
                        }
                    }
                }
            }
            bounds
        };
        let day = project(TimeOfDay::Day.sun());
        let dusk = project(TimeOfDay::Dusk.sun());
        let bounds = project(TimeOfDay::Sunset.sun());
        for (i, (block, high)) in blocks.iter_mut().zip(bounds).enumerate() {
            let x = i as i32 % N;
            let z = i as i32 / N;
            // Geometry beyond the survey boundary may still occlude a receiver.
            let high = if x.min(z).min(N - 1 - x).min(N - 1 - z) < 20 {
                4095
            } else {
                high
            };
            // The native backend has no oriented-box traversal. Header.z
            // is free after reflection_grid finishes. Keep x/y (lamp and
            // contact ranges), and both 12-bit values in w, unchanged.
            let original = block[3] as u32;
            let guard = x.min(z).min(N - 1 - x).min(N - 1 - z) < 20;
            let cap = |h: u16| {
                if guard {
                    original
                } else {
                    original.min(h as u32)
                }
            };
            block[2] = (cap(day[i]) | (cap(dusk[i]) << 12)) as f32;
            debug_assert!((0.0..=4095.).contains(&block[3]) && block[3].fract() == 0.);
            block[3] += high as f32 * 4096.;
        }
    }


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
