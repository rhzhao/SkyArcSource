//! Recorded and authored quality routes for the Mac Dev (wgpu + WGSL) harness.
//! lib.rs compiles this module for macOS `dev` test builds only. The native
//! A1 trial keeps its own copy of `Pose` in `apple/route.rs`.
//! Metres, +X east, -Z north. Use a new `Session` for every pass and route.
#![allow(dead_code)]
use glam::{Quat, Vec3};

/// The unmodified A1 route. It flies the live physics, never the puppet.
#[path = "apple/route/nora.rs"]
pub mod nora;
pub mod tour258;

#[derive(Clone, Copy)]
pub struct Pose {
    pub p: Vec3,
    pub v: Vec3,
    pub q: Quat,
    pub bank: f32,
    pub pitch: f32,
    pub yaw: f32,
}
impl Pose {
    pub fn mach(self) -> f32 {
        self.v.length() / (1.4 * 287.05 * (288.15 - 0.0065 * self.p.y)).sqrt()
    }
    pub fn agl(self) -> f32 {
        self.p.y - sky_world::relief::floor(self.p.x as f64, self.p.z as f64) as f32
    }
}
