//! World-space translucent visuals. Emitted once per view at the snapshot time.
//! Camera axes and metres. Colour RGB linear and opacity straight, independent of blend.
use glam::{Vec3, Vec4};
#[derive(Clone, Copy, Debug)]
pub struct Sprite {
    pub p: Vec3,
    pub radius: f32,
    pub color: Vec4,
    pub glow: bool,
}
#[derive(Clone, Copy, Debug)]
pub struct Streak {
    pub a: Vec3,
    pub b: Vec3,
    pub width: f32,
    pub color: Vec4,
    pub glow: bool,
}
#[derive(Default)]
pub struct Batch {
    pub sprites: Vec<Sprite>,
    pub lines: Vec<Streak>,
}
