#![allow(dead_code)]
use glam::{Mat4, Quat, Vec3};
use std::ops::Range;

// ---- engine-core ----
#[derive(Clone, Copy, PartialEq, Eq, Hash, Debug)]
pub struct ObjectId { pub index: u32, pub generation: u32 }
#[derive(Clone, Copy, PartialEq, Eq, Hash, Debug)]
pub struct AssetId(pub u32);
#[derive(Clone, Copy, PartialEq, Eq, PartialOrd, Ord, Debug)]
pub struct Revision(pub u64);
#[derive(Default)]
pub struct StepClock<const HZ: u32> { remainder: u64 }

// ---- engine-terrain ----
pub struct Extent { pub min: [f32; 2], pub max: [f32; 2] }
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub struct SurfaceTag(pub u16);
pub trait Ground: Send + Sync {
    fn extent(&self) -> Extent;
    fn height(&self, x: f64, z: f64) -> f64;
    fn water(&self, x: f64, z: f64) -> Option<f64>;
    fn surface(&self, x: f64, z: f64) -> SurfaceTag;
}
#[derive(Clone, Copy, PartialEq, Eq, Hash, Debug)]
pub struct TileId(pub u32);
pub struct TileInfo { pub id: TileId, pub center: Vec3, pub radius: f32 }
pub trait TileSource: Send + Sync + 'static {
    fn tiles(&self) -> &[TileInfo];
    fn build(&self, id: TileId) -> MeshPage;
}
pub struct ResidencyBudget { pub slots: usize, pub bytes: u64, pub detail: f32, pub uploads_per_frame: usize }
pub struct Plan<'a> { pub request: &'a [TileId], pub evict: &'a [TileId] }
pub trait Residency {
    fn plan(&mut self, tiles: &[TileInfo], focus: Vec3, velocity: Vec3) -> Plan<'_>;
    fn landed(&mut self, id: TileId, bytes: u64) -> bool;
    fn settled(&self) -> bool;
}

// ---- engine-mesh ----
#[derive(Clone, Copy, PartialEq, Eq, Hash, Debug)]
pub struct MaterialId(pub u16);
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub struct MaterialTraits(pub u16);
impl MaterialTraits {
    pub const STATIC_DRY: Self = Self(1);
    pub const EMISSIVE: Self = Self(2);
    pub const GLASS: Self = Self(4);
    pub const TRACE_KEEP: Self = Self(8);
}
pub struct Material { pub base: [f32; 3], pub roughness: f32, pub emission: f32, pub traits: MaterialTraits }
pub struct Batch { pub indices: Range<u32>, pub center: Vec3, pub radius: f32, pub reach: f32 }
pub struct MeshPage { pub vertices: Vec<u8>, pub layout: VertexLayout, pub indices: Vec<u32>, pub batches: Vec<Batch> }
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum VertexLayout { Full44, Survey28, Facade24 }

// ---- engine-render-api ----
pub struct Camera { pub world_origin: Vec3, pub eye: Vec3, pub view_proj: Mat4, pub velocity: Vec3 }
pub struct Environment { pub sun: Vec3, pub intensity: f32, pub visibility_m: f32, pub wind: Vec3, pub cloud_drift: [f32; 2], pub look: u32 }
pub struct Instance<'a> { pub object: ObjectId, pub asset: AssetId, pub position: Vec3, pub rotation: Quat, pub rig: &'a [[f32; 4]] }
pub struct Effects<'a> { pub spray: &'a [[f32; 12]], pub trails: &'a [[f32; 8]], pub volumes: &'a [[f32; 8]] }
pub struct Overlay<'a> { pub size: [u32; 2], pub bgra: &'a [u8] }
pub struct FrameSnapshot<'a> {
    pub revision: Revision,
    pub camera: Camera,
    pub environment: Environment,
    pub instances: &'a [Instance<'a>],
    pub effects: Effects<'a>,
    pub overlay: Option<Overlay<'a>>,
    /// Bytes of the game's own uniform block. The backend copies, never reads.
    pub game_block: &'a [u8],
}
pub trait SceneSource: Send {
    fn static_pages(&self, emit: &mut dyn FnMut(MeshPage));
    fn terrain(&self) -> std::sync::Arc<dyn TileSource>;
    fn materials(&self) -> &[Material];
    fn shaders(&self) -> &ShaderPackage;
}
pub struct ShaderPackage { pub libraries: Vec<(LibraryId, Vec<u8>)>, pub game_block_bytes: usize }
#[derive(Clone, Copy, PartialEq, Eq, Hash, Debug)]
pub struct LibraryId(pub u16);
pub struct FrameStats { pub gpu_ms: Option<f32>, pub resident_bytes: u64, pub pending_tiles: u32 }
pub trait Backend {
    type Target;
    type Error: std::error::Error;
    fn load(&mut self, scene: Box<dyn SceneSource>) -> Result<(), Self::Error>;
    fn render(&mut self, target: &Self::Target, frame: &FrameSnapshot<'_>) -> Result<FrameStats, Self::Error>;
    fn set_foreground(&mut self, active: bool);
}

// ---- engine-metal, pass list ----
pub struct PassIo { pub reads: &'static [&'static str], pub writes: &'static [&'static str] }
pub trait Pass<Cx> {
    fn name(&self) -> &'static str;
    fn io(&self) -> PassIo;
    fn enabled(&self, frame: &FrameSnapshot<'_>) -> bool;
    fn encode(&mut self, cx: &mut Cx, frame: &FrameSnapshot<'_>);
}

// ---- flight-model ----
pub struct GearSpec { pub mount: Vec3, pub radius: f32, pub travel: f32, pub steer: bool }
pub struct AirframeSpec { pub dry_mass_kg: f64, pub thrust_scale: f32, pub gear: [GearSpec; 3], pub seat: Vec3, pub probes: Vec<Vec3> }
pub struct Controls { pub axes: [f64; 3], pub throttle: f64 }
pub struct AircraftState { pub position: [f64; 3], pub velocity: Vec3, pub attitude: Quat, pub grounded: bool }
pub trait Vehicle {
    type Input;
    type State;
    fn step(&mut self, input: &Self::Input, ground: &dyn Ground) -> Self::State;
}
fn _object_safe(_: &dyn Ground, _: &dyn TileSource, _: &dyn SceneSource, _: &dyn Residency) {}
