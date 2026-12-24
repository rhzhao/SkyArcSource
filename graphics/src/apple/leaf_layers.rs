//! Experiment: redraw only the plants below 4 m when only they changed.
//!
//! Flight thins low plants from a hub that moves every 20 m, while all other
//! crowns follow the 120 m map centre. A private copy keeps the depth of the
//! crowns alone, for the part of the map that low plants can reach. A new hub
//! restores that part and draws the low plants over it. Depth tests keep the
//! nearest card in any order, so the map equals the one drawn in a single pass.
//! Receivers, shaders and bindings know nothing of this.
use super::{Encoder, LeafKey};
use crate::world::Vertex;
use glam::Vec3;
use metal::*;
use std::ops::Range;

/// Half extent of the copied square in texels, hence metres.
const HALF: u32 = 1056;
pub(super) const SIDE: u32 = 2 * HALF;
const EDGE: u64 = (super::leaf_hold::SIDE as u32 / 2 - HALF) as u64;
/// Low plants stand within 940 m of the hub, it within 10.39 m of the camera,
/// and that within 64 m of the map centre on each axis. Two texels stay clear.
const ROOM: f32 = HALF as f32 - 940. - 10.39 - 64. - 2.;

pub(super) struct Layers {
    pub map: Texture,
    /// What `map` holds, and the foliage texture outside the square. Any other
    /// writer of the foliage texture, and any failed submission, clears it.
    pub base: Option<LeafKey>,
}

/// May this tile be drawn in two parts? Checked on the plants themselves:
/// those of 4 m and more come first, and no low one can leave the square.
pub(crate) fn fits(plants: &[Vertex], tall: usize) -> bool {
    tall <= plants.len()
        && plants[..tall].iter().all(|v| v.n[0] >= 4.)
        && plants[tall..].iter().all(|v| {
            v.n[0] < 4. && v.paint[2] <= 1. && v.n[0] + v.n[1] * std::f32::consts::SQRT_2 <= ROOM
        })
}
/// Can any of the plants in these bounds be drawn when thinned from `hub`?
pub(super) fn reaches(b: &[Vec3; 2], hub: Vec3) -> bool {
    hub.clamp(b[0], b[1]).distance(hub) <= 941.
}
pub(crate) fn tier(tall: u32, count: u32, low: bool) -> Range<u32> {
    let tall = tall.min(count);
    if low {
        tall..count
    } else {
        0..tall
    }
}

fn copy(cmd: &CommandBufferRef, from: (&TextureRef, u64), to: (&TextureRef, u64)) {
    let at = |n| MTLOrigin { x: n, y: n, z: 0 };
    let side = u64::from(SIDE);
    let size = MTLSize { width: side, height: side, depth: 1 };
    let e = cmd.new_blit_command_encoder();
    e.set_label("Crown layer");
    e.copy_from_texture(from.0, 0, 0, at(from.1), size, to.0, 0, 0, at(to.1));
    e.end_encoding();
}
pub(super) fn save(cmd: &CommandBufferRef, foliage: &TextureRef, map: &TextureRef) {
    copy(cmd, (foliage, EDGE), (map, 0));
}
pub(super) fn restore(cmd: &CommandBufferRef, map: &TextureRef, foliage: &TextureRef) {
    copy(cmd, (map, 0), (foliage, EDGE));
}
/// A pass that adds to the foliage texture instead of clearing it.
pub(super) fn over<'a>(cmd: &'a CommandBufferRef, foliage: &TextureRef, measured: bool) -> &'a Encoder {
    let name = "Low foliage sunlight";
    let pass = RenderPassDescriptor::new();
    let z = pass.depth_attachment().unwrap();
    z.set_texture(Some(foliage));
    z.set_load_action(MTLLoadAction::Load);
    z.set_store_action(MTLStoreAction::Store);
    if measured {
        #[cfg(all(test, target_os = "macos"))]
        super::super::review::observe(pass, name);
        super::super::stages::attach(pass, name);
    }
    let e = cmd.new_render_command_encoder(pass);
    e.set_label(name);
    e
}
/// The square, as a scissor: low plants can never mark texels that a later
/// restore would leave behind.
pub(super) fn square() -> MTLScissorRect {
    let side = u64::from(SIDE);
    MTLScissorRect { x: EDGE, y: EDGE, width: side, height: side }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::world;

    #[test]
    fn the_square_lies_inside_the_drawn_part() {
        assert!(HALF <= u32::from(super::super::leaf_hold::HALF));
        assert_eq!(2 * EDGE + u64::from(SIDE), 3072);
        // The distances behind ROOM, where they are defined.
        let hold = include_str!("leaf_hold.rs");
        assert!(hold.contains("const HOLD: f32 = 64.;") && hold.contains("const LOW: f32 = 10.39;"));
        let grove = include_str!("../../shaders/grove.wgsl");
        assert!(grove.contains("select(select(2300.,940.,h<4.),5400.,h>=12.)*(.68+.32*variant)"));
    }
    #[test]
    fn surveyed_tiles_can_be_split() {
        let mut low = 0;
        let side = world::SIDE;
        for k in 0..49 {
            // Every other tile of the 13 x 13 around the middle of the map.
            let id = (side / 2 - 6 + 2 * (k / 7)) * side + side / 2 - 6 + 2 * (k % 7);
            let m = world::detailed_map(id, world::lighting::Bake::Sun(true), Some(127));
            let plants = m.vertices.get(m.glass_start as usize..).unwrap_or(&[]);
            assert!(fits(plants, m.casters.end as usize), "tile {id}");
            low += plants.len() - m.casters.end as usize;
        }
        assert!(low > 100, "{low}");
    }
    #[test]
    fn unsorted_oversized_or_invalid_plants_are_refused() {
        let plant = |h: f32, r: f32| {
            let mut v: Vertex = bytemuck::Zeroable::zeroed();
            v.n = [h, r, 0.];
            v
        };
        assert!(fits(&[], 0) && !fits(&[], 1));
        assert!(fits(&[plant(4., 2.), plant(3.9, 5.7)], 1));
        assert!(!fits(&[plant(4., 2.), plant(3.9, 5.7)], 0));
        assert!(!fits(&[plant(3.9, 2.), plant(4., 5.7)], 1));
        assert!(!fits(&[plant(3.9, 27.)], 0));
        assert!(!fits(&[plant(f32::NAN, 1.)], 0) && !fits(&[plant(3., f32::NAN)], 0));
    }
    #[test]
    fn every_instance_is_in_exactly_one_part() {
        for (tall, count) in [(0, 0), (0, 7), (7, 7), (3, 9), (12, 9)] {
            let (a, b) = (tier(tall, count, false), tier(tall, count, true));
            assert_eq!((a.start, a.end, b.end), (0, b.start, count));
        }
    }
}
