use super::*;
/// Local mesh coordinates after transformation into flight frame (+X right, -Z nose).
pub fn classify(_local: Vec3) -> Part {
    Part::Body
}
pub fn split(_local: Vec3, _energy: f32) -> Option<Part> {
    None
}
/// Local centre of mass for the separated part.
pub fn pivot(_part: Part) -> Vec3 {
    Vec3::ZERO
}
