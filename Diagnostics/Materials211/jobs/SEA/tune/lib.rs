mod scene { include!("../harness/sea_proof.rs"); pub fn f(r:&sea_proof::Relief)->bool{r.hidden(glam::Mat4::IDENTITY,glam::Vec3::ZERO,glam::Vec3::ZERO,1.)} pub fn g()->sea_proof::Relief{sea_proof::Relief::new(&[])} }
pub use scene::*;
