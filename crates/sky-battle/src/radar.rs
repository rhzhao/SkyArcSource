use super::*;
/// Include same-team AWACS data, terrain occlusion and threats. One scope per observer.
pub fn scan(observer: &Plane, _planes: &[Plane], _shots: &[Projectile], _rules: &Rules) -> Scope {
    Scope {
        owner: observer.id,
        ..Scope::default()
    }
}
