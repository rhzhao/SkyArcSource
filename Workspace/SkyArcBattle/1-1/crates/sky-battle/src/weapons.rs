use super::*;
#[derive(Default)]
pub struct Arsenal {/* cooldowns, id counter */}
impl Arsenal {
    /// Caller validates selection via Scope and sets locked. No direct writes to plane status or hp.
    /// Decrement ammo, move shots, append timestamped Launch, Hit, BuildingHit, Explosion and Decoy events.
    /// Hit energy in hp (health 1). For terrain collision append Impact. BuildingHit carries stable id.
    pub fn advance(&mut self, _s: &mut Snapshot, _orders: &[Order], _rules: &Rules, _dt: f32) {}
}
