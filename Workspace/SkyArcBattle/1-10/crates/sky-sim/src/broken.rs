use glam::{Quat, Vec3};
#[derive(Clone, Copy, Debug, Default)]
pub struct Falling {
    pub p: Vec3,
    pub q: Quat,
    pub v: Vec3,
    pub spin: Vec3,
    pub age: f32,
}
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Body {
    LeftMissing,
    RightMissing,
    TailMissing,
    Burning,
    Fragment,
}
/// Advance to first contact with ground/water. Return true for contact.
pub fn step(_state: &mut Falling, _body: Body, _wind: Vec3, _dt: f32) -> bool {
    false
}
