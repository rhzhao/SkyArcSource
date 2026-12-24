// W2 contract fixture, replaced by 2-8.
use super::*;
#[derive(Default)]
pub struct Wildfire;
impl Wildfire {
    pub fn ignite(&mut self,_burn:&mut Vec<BurnCell>,_point:Vec3,_now:f32){}
    pub fn advance(&mut self,_burn:&mut Vec<BurnCell>,_now:f32,_wind:Vec3){}
}
