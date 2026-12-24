//! SkyArc Battle, Mac Dev. Simulation coordinates in metres. Y up, -Z forward.
//! Keep the public snapshot independent of the rendering backend.
#![forbid(unsafe_code)]
use glam::{Quat, Vec3};
pub use sky_world::battle::{BuildingId, BurnCell, Light, Part, Ward};
pub mod ai;
pub mod air;
mod engine;
pub mod radar;
pub mod weapons;
pub mod strike;
pub use engine::Battle;
pub type Id = u32;
pub const PLAYER: Id = 1;
pub const DT: f32 = 1. / 120.;
#[derive(Clone, Copy, Debug)]
pub struct Rules {
    pub fighter_radar: f32,
    pub awacs_radar: f32,
    pub radar_min: f32,
    pub radar_max: f32,
    pub ir_min: f32,
    pub ir_max: f32,
    pub gun_range: f32,
}
impl Default for Rules {
    fn default() -> Self {
        let val = |key: &str| {
            include_str!("rules.txt")
                .lines()
                .filter_map(|l| l.split_once('='))
                .find(|(k, _)| *k == key)
                .unwrap()
                .1
                .parse::<f32>()
                .unwrap()
        };
        Self {
            fighter_radar: val("fighter_radar"),
            awacs_radar: val("awacs_radar"),
            radar_min: val("radar_min"),
            radar_max: val("radar_max"),
            ir_min: val("ir_min"),
            ir_max: val("ir_max"),
            gun_range: val("gun_range"),
        }
    }
}
#[derive(Clone, Copy, Default, PartialEq, Eq, Debug)]
pub enum Team {
    #[default]
    Blue,
    Red,
}
#[derive(Clone, Copy, Default, PartialEq, Eq, Debug)]
pub enum Role {
    #[default]
    Fighter,
    Awacs,
}
#[derive(Clone, Copy, Default, PartialEq, Eq, Debug)]
pub enum Status {
    #[default]
    Flying,
    Falling,
    Gone,
}
#[derive(Clone, Copy, Debug, Default)]
pub struct Pose {
    pub p: Vec3,
    pub q: Quat,
    pub v: Vec3,
}
impl Pose {
    pub fn forward(self) -> Vec3 {
        self.q * Vec3::NEG_Z
    }
}
#[derive(Clone, Copy, Debug)]
pub struct Plane {
    pub id: Id,
    pub team: Team,
    pub role: Role,
    pub pose: Pose,
    pub status: Status,
    pub lost: Part,
    pub hp: f32,
    pub radar: bool,
    pub locked: Option<Id>,
    pub gun: u16,
    pub ir: u8,
    pub fox: u8,
    pub flares: u8,
    pub bombs: u8,
    pub ag: u8,
}
impl Default for Plane {
    fn default() -> Self {
        Self {
            id: PLAYER,
            team: Team::Blue,
            role: Role::Fighter,
            pose: Pose::default(),
            status: Status::Flying,
            lost: Part::Body,
            hp: 1.,
            radar: true,
            locked: None,
            gun: 320,
            ir: 4,
            fox: 4,
            flares: 24,
            bombs: 4,
            ag: 4,
        }
    }
}
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub enum Kind {
    #[default]
    Radar,
    Infrared,
    Gun,
    Flare,
    Ground,
    Bomb,
}
#[derive(Clone, Copy, Debug, Default)]
pub struct Projectile {
    pub id: Id,
    pub owner: Id,
    pub team: Team,
    pub kind: Kind,
    pub p: Vec3,
    pub v: Vec3,
    pub target: Option<Id>,
    pub aim: Option<Vec3>,
    pub age: f32,
    pub ttl: f32,
    pub trail_start: Vec3,
}
#[derive(Clone, Copy, Debug, Default)]
pub struct Track {
    pub id: Id,
    pub role: Role,
    pub p: Vec3,
    pub v: Vec3,
    pub own: bool,
    pub relay: bool,
    pub range: f32,
}
#[derive(Clone, Copy, Debug, Default)]
pub struct Threat {
    pub from: Id,
    pub bearing: Vec3,
    pub missile: bool,
}
#[derive(Clone, Debug, Default)]
pub struct Scope {
    pub owner: Id,
    pub tracks: Vec<Track>,
    pub threats: Vec<Threat>,
}
#[derive(Clone, Copy, Debug, Default)]
pub struct Command {
    pub toggle_radar: bool,
    pub next_target: bool,
    pub select: Option<Id>,
    pub launch: Option<Kind>,
    pub gun: bool,
    pub flare: bool,
    pub aim: Option<Vec3>,
}
#[derive(Clone, Copy, Debug, Default)]
pub struct Order {
    pub id: Id,
    pub direction: Vec3,
    pub speed: f32,
    pub command: Command,
}
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub enum EventKind {
    #[default]
    Launch,
    Hit,
    Breakup,
    Destroyed,
    Explosion,
    BuildingHit,
    Fire,
    Impact,
    Decoy,
}
#[derive(Clone, Copy, Debug, Default)]
pub struct Event {
    pub kind: EventKind,
    pub p: Vec3,
    pub v: Vec3,
    pub source: Id,
    pub target: Id,
    pub building: BuildingId,
    pub weapon: Kind,
    pub part: Part,
    pub energy: f32,
    pub time: f32,
}
#[derive(Clone, Copy, Debug, Default)]
pub struct Fragment {
    pub owner: Id,
    pub part: Part,
    pub pose: Pose,
    pub age: f32,
}
#[derive(Clone, Copy, Debug, Default)]
pub struct Fire {
    pub p: Vec3,
    pub start: f32,
    pub life: f32,
    pub size: f32,
    pub building: BuildingId,
}
#[derive(Clone, Debug, Default)]
pub struct Snapshot {
    /// A fresh id for every match, including a restart on the same thread.
    pub generation: u64,
    pub time: f32,
    pub wind: Vec3,
    pub planes: Vec<Plane>,
    pub shots: Vec<Projectile>,
    pub events: Vec<Event>,
    pub debris: Vec<Fragment>,
    pub fires: Vec<Fire>,
    pub wards: Vec<Ward>,
    pub burn: Vec<BurnCell>,
    pub lights: Vec<Light>,
}
impl Snapshot {
    pub fn player(&self) -> &Plane {
        self.planes
            .iter()
            .find(|p| p.id == PLAYER)
            .expect("player slot retained")
    }
    pub fn plane(&self, id: Id) -> Option<&Plane> {
        self.planes.iter().find(|p| p.id == id)
    }
}
