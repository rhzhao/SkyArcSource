#![allow(dead_code)]
mod world {
    pub struct Vertex { pub p:[f32;3],pub part:f32,pub paint:[f32;4] }
    pub struct Tile { pub center:glam::Vec3,pub radius:f32,pub reach:f32,pub id:usize,pub far:std::ops::Range<u32> }
    pub mod survey {
        use super::Tile;
        use std::ops::Range;
    pub(crate) fn mirror_runs(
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
}

 }
}
mod mirror_parent;
fn main(){mirror_parent::adversarial();}
