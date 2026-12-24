// W2 contract fixture, replaced by 2-4.
use glam::Vec3;
pub fn advance(p:&mut Vec3,v:&mut Vec3,aim:Option<Vec3>,_age:f32,_wind:Vec3,dt:f32){
    if let Some(a)=aim { *v=(a-*p).normalize_or_zero()*470.; }else{v.y-=9.81*dt;}
    *p+=*v*dt;
}
