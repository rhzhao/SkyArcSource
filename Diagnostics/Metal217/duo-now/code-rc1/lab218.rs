//! Read once before renderer construction. No preferences, assets or session data are changed.
//! Trials run one arm per process. The normal application always uses A.
use crate::world::{Tile, Vertex};
use glam::{Mat4, Vec3, Vec4};
use std::sync::OnceLock;

#[derive(Debug, PartialEq, Eq, Clone, Copy, Default)]
pub(super) enum Arm {
    #[default]
    A,
    M03,
    SEA,
    B,
    C,
    BC,
}
impl Arm {
    pub(super) fn terrain(self) -> bool { matches!(self, Self::M03 | Self::B | Self::BC) }
    pub(super) fn sea(self) -> bool { matches!(self, Self::SEA | Self::B | Self::BC) }
    pub(super) fn city(self) -> bool { matches!(self, Self::C | Self::BC) }
    fn from_args(args: &[String], trial: bool) -> Self {
        let mut a=args.iter().enumerate().filter(|(_,v)| v.as_str()=="--experiment218");
        let Some((i,_))=a.next() else{return Self::A};
        if !trial || a.next().is_some(){return Self::A}
        match args.get(i+1).map(String::as_str) {
            Some("M03") => Self::M03, Some("SEA") => Self::SEA,
            Some("B") => Self::B, Some("C") => Self::C, Some("BC") => Self::BC,
            _ => Self::A
        }
    }
}
static ACTIVE: OnceLock<Arm> = OnceLock::new();
pub(super) fn init(args:&[String], trial:bool) {
    let arm=*ACTIVE.get_or_init(||Arm::from_args(args,trial));
    if trial { eprintln!("Duo218 arm={arm:?} terrain={} sea={} city={}",arm.terrain(),arm.sea(),arm.city()); }
}
pub(super) fn arm()->Arm { ACTIVE.get().copied().unwrap_or_default() }

#[derive(Debug,Default,Clone,Copy)]
pub(super) struct Stats {
    pub library: u8,
    pub hidden_sea: bool,
    pub batches: u32,
    pub rejected: u32,
    pub triangles: u64,
    pub selected: u64,
}

pub(super) fn reject(b:&[f32;6], origin:Vec3, planes:&[Vec4;6])->bool {
    let lo=Vec3::new(b[0],b[1],b[2]);
    let hi=Vec3::new(b[3],b[4],b[5]);
    // The range restriction also bounds loss of precision in the world -> view subtraction.
    lo.is_finite() && hi.is_finite() && origin.is_finite() && !lo.cmpgt(hi).any()
        && lo.abs().max(hi.abs()).max(origin.abs()).max_element() < 65536.
        && outside(planes,lo-origin,hi-origin,PLANE_MARGIN).is_some()
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn normal_launch_cannot_override() {
        let args = |name:&str| vec!["--experiment218".into(),name.into()];
        for (name,t,s,c) in [("A",false,false,false),("M03",true,false,false),
            ("SEA",false,true,false),("B",true,true,false),("C",false,false,true),
            ("BC",true,true,true),("??",false,false,false)] {
            let a=args(name);
            assert_eq!(Arm::from_args(&a,false),Arm::A);
            let x=Arm::from_args(&a,true);
            assert_eq!((x.terrain(),x.sea(),x.city()),(t,s,c));
            assert_eq!(Arm::from_args(&[a.clone(),a].concat(),true),Arm::A);
        }
        assert_eq!(Arm::from_args(&["--experiment218".into()],true),Arm::A);
    }
    #[test]
    fn reject_only_the_separated_static_box() {
        let p=[Vec4::new(1.,0.,0.,0.);6];
        assert!(reject(&[-11.,0.,0.,-1.,1.,1.],Vec3::ZERO,&p));
        assert!(!reject(&[-11.,0.,0.,-0.3,1.,1.],Vec3::ZERO,&p));
        assert!(!reject(&[-11.,0.,0.,-1.,1.,1.],Vec3::new(-5.,0.,0.),&p));
        assert!(!reject(&UNKNOWN,Vec3::ZERO,&p));
        assert!(!reject(&[-600000.,0.,0.,-592000.,1.,1.],Vec3::ZERO,&p));
    }
}
