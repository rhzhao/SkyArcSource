use super::*;
#[derive(Default)]
pub struct Brain {/* private per fighter */}
impl Brain {
    pub fn decide(
        &mut self,
        me: &Plane,
        _scope: &Scope,
        _rules: &Rules,
        _time: f32,
        _dt: f32,
    ) -> Order {
        Order {
            id: me.id,
            ..Order::default()
        }
    }
}
