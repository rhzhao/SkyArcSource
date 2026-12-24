#![allow(unused)]
extern crate self as sky_world;
pub mod kovik {pub fn stage(_:f64,_:f64)->Option<f64>{None}}
mod world {pub mod survey {use super::Tile;use std::ops::Range;pub(crate) fn mirror_runs(
    tiles: &[Tile],
    flags: &[bool],
    mut visible: impl FnMut(&Tile) -> bool,
    mut draw: impl FnMut(bool, Range<u32>),
) {
    assert_eq!(tiles.len(), flags.len());
    let mut pending: Option<(bool, Range<u32>)> = None;
    for (tile, &dry) in tiles.iter().zip(flags) {
        if tile.far.is_empty() || !visible(tile) {
            continue;
        }
        if let Some((mode, ix)) = &mut pending {
            if *mode == dry && ix.end == tile.far.start {
                ix.end = tile.far.end;
                continue;
            }
        }
        if let Some((prev, ix)) = pending.replace((dry, tile.far.clone())) {
            draw(prev, ix);
        }
    }
    if let Some((mode, ix)) = pending {
        draw(mode, ix);
    }
}}pub struct Tile{pub far:std::ops::Range<u32>,pub id:usize,pub center:glam::Vec3,pub reach:f32,pub radius:f32} #[derive(Clone,Copy)] pub struct Vertex {pub n:[f32;3],pub paint:[f32;4],pub part:f32,pub p:[f32;3]}}

#[path="/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/reviews/R6/05/input/V1/mirror/mirror_parent.rs"] mod mirror_parent;
mod mirror {
#[path="/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/jobs/05/R7/V3/mirror/audit.rs"] mod audit;
#[path="/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/jobs/05/R7/V3/mirror/v1.rs"] mod v1;
#[path="/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/jobs/05/R7/V3/mirror/ledger_test.rs"] mod ledger_test;
}
