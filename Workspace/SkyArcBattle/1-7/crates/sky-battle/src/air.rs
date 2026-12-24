use super::*;
/// 1..=4 blue 5..=8 red, 9 blue and 10 red AWACS. Always retain slots.
pub fn formation(player: Pose) -> Vec<Plane> {
    vec![Plane {
        pose: player,
        ..Plane::default()
    }]
}
/// Advance only flying NPCs (including AWACS). Zero direction / no order = formation.
pub fn advance(_planes: &mut [Plane], _orders: &[Order], _time: f32, _dt: f32) {}
