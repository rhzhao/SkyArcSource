//! Dev and A1 share the worker, priority order, budget and admission logic.
use super::{w, world, Geometry, Mesh};
pub(super) use world::stream::{DETAIL, SLOTS};
pub(super) type Stream = world::stream::Stream<Geometry>;

impl world::stream::Page for Geometry {
    type Device = w::Device;
    fn load(d: &w::Device, m: Mesh) -> Result<Self, String> {
        Ok(Self::upload(d, m))
    }
    fn bytes(&self) -> u64 {
        self.i.size() + self.v.size() + (self.stems.len() * 16) as u64
    }
}
