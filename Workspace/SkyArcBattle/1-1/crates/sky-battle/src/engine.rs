use super::*;
pub struct Battle {
    pub snap: Snapshot,
    pub scope: Scope,
    pub rules: Rules,
    pub input: Command,
    pub ai_enabled: bool,
}
impl Battle {
    pub fn new(player: Pose) -> Self {
        let snap = Snapshot {
            planes: air::formation(player),
            ..Snapshot::default()
        };
        Self {
            snap,
            scope: Scope::default(),
            rules: Rules::default(),
            input: Command::default(),
            ai_enabled: true,
        }
    }
    pub fn step(&mut self, _player: Pose, _wind: Vec3, _dt: f32) {}
}
