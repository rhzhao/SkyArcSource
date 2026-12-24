use std::ops::*;
#[derive(Clone, Copy, Debug, Default, PartialEq)] pub struct Vec3 { pub x: f32, pub y: f32, pub z: f32 }
impl Vec3 {
    pub const ZERO: Vec3 = Vec3 { x: 0., y: 0., z: 0. };
    pub const X: Vec3 = Vec3 { x: 1., y: 0., z: 0. };
    pub const fn new(x: f32, y: f32, z: f32) -> Self { Vec3 { x, y, z } }
    pub fn length_squared(self) -> f32 { self.x * self.x + self.y * self.y + self.z * self.z }
    pub fn length(self) -> f32 { self.length_squared().sqrt() }
    pub fn clamp_length_max(self, m: f32) -> Self { let l = self.length(); if l > m { self * (m / l) } else { self } }
}
impl Add for Vec3 { type Output = Vec3; fn add(self, o: Vec3) -> Vec3 { Vec3::new(self.x + o.x, self.y + o.y, self.z + o.z) } }
impl Sub for Vec3 { type Output = Vec3; fn sub(self, o: Vec3) -> Vec3 { Vec3::new(self.x - o.x, self.y - o.y, self.z - o.z) } }
impl Mul<f32> for Vec3 { type Output = Vec3; fn mul(self, s: f32) -> Vec3 { Vec3::new(self.x * s, self.y * s, self.z * s) } }
