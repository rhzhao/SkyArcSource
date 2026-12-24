//! Persistent identities in the Arc 07 sandbox. Distances are metres, Y up.
use glam::{Vec2, Vec3};
pub mod parts;
pub mod damage;
pub mod save;
pub mod wildfire;
pub mod fuel;
pub use damage::hit_live;
pub mod registry;
pub mod rubble;
pub use registry::{buildings, hit};
pub type BuildingId = u32; // 0 means no match. Stable inventory keys, never recycled.
#[derive(Clone, Copy, Debug)]
pub struct Building {
    pub id: BuildingId,
    pub key: &'static str,
    pub district: u8,
    pub center: Vec3,
    pub half: Vec3,
    pub axis: Vec2, // horizontal unit local X in world XZ. Local Z=(-axis.y,axis.x)
    pub material: u8,
}
#[derive(Clone, Copy, Debug)]
pub struct BuildingHit {
    pub id: BuildingId,
    pub point: Vec3,
    pub normal: Vec3,
    pub t: f32, // segment fraction 0..=1
}
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub enum Part {
    #[default]
    Body,
    Port,
    Starboard,
    Tail,
}
#[derive(Clone, Copy, Debug)]
pub struct Block {
    pub center: Vec3,
    pub half: Vec3,
    pub rotation: glam::Quat,
    pub rgb: Vec3,
}
#[derive(Clone, Copy, Debug, Default)]
pub struct Ward {
    pub id: BuildingId,
    pub damage: f32,
    pub collapse: f32,
    pub seed: u32,
}
#[derive(Clone, Copy, Debug, Default)]
pub struct BurnCell {
    pub x: i32,
    pub z: i32,
    pub start: f32,
    pub flame: f32,
    pub charred: f32,
}
#[derive(Clone, Copy, Debug, Default)]
pub struct Light {
    pub p: Vec3,
    pub rgb: Vec3,
    pub radius: f32,
    pub intensity: f32,
    pub shadow: bool,
}
