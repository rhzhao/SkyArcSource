// W2 contract fixture, replaced by 2-6.
use super::*;
pub fn hit_live(a:Vec3,b:Vec3,_wards:&[Ward])->Option<BuildingHit>{hit(a,b)}
pub fn strike(_wards:&mut Vec<Ward>,_id:u32,_p:Vec3,_energy:f32){}
pub fn advance(_wards:&mut [Ward],_dt:f32){}
