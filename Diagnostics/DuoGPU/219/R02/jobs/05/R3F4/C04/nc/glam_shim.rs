// Minimal glam::Vec3 shim for the rustc-only C04 self-test.

#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Vec3 { pub x: f32, pub y: f32, pub z: f32 }
impl Vec3 {
    pub const ZERO: Self = Self { x: 0., y: 0., z: 0. };
    pub const X: Self = Self { x: 1., y: 0., z: 0. };
    pub const Y: Self = Self { x: 0., y: 1., z: 0. };
    pub const Z: Self = Self { x: 0., y: 0., z: 1. };
    pub fn new(x: f32, y: f32, z: f32) -> Self { Self { x, y, z } }
    pub fn to_array(self) -> [f32; 3] { [self.x, self.y, self.z] }
}
impl std::ops::Add for Vec3 { type Output = Self; fn add(self, o: Self) -> Self { Self::new(self.x + o.x, self.y + o.y, self.z + o.z) } }
impl std::ops::Sub for Vec3 { type Output = Self; fn sub(self, o: Self) -> Self { Self::new(self.x - o.x, self.y - o.y, self.z - o.z) } }
impl std::ops::Neg for Vec3 { type Output = Self; fn neg(self) -> Self { Self::new(-self.x, -self.y, -self.z) } }
impl std::ops::Mul<f32> for Vec3 { type Output = Self; fn mul(self, k: f32) -> Self { Self::new(self.x * k, self.y * k, self.z * k) } }
