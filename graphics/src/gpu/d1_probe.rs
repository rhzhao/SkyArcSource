//! Optional test-only accounting from the actual uploaded wild tree records.
//! No color, depth buffer, image or texture data. Never use for timing.
use super::{world, Geometry, Mesh, Tile, Vec3, Vertex};
use glam::Mat4;
use std::cell::Cell;
#[path = "d1_leaf_math.rs"]
mod math;
pub(super) use math::Stem;
use math::{Counts, View};

thread_local! {static FRAME:Cell<Option<(usize,usize)>>=const{Cell::new(None)};}
fn enabled() -> bool {
    static ON: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *ON.get_or_init(|| std::env::var("SKY261_D_LEAF").is_ok_and(|v| v.trim() == "1"))
}
pub(super) fn mark(period: usize, frame: usize) {
    if enabled() {
        FRAME.with(|s| s.set(Some((period, frame))));
    }
}
pub(super) fn sites(m: &Mesh) -> Option<Box<[Stem]>> {
    if !enabled() || !m.tiles.is_empty() || !m.scenery.is_empty() || m.glass_start == 0 {
        return None;
    }
    let list = m.vertices.get(m.glass_start as usize..)?;
    if list.iter().any(|v| v.part != 2.) {
        return None;
    }
    Some(
        list.iter()
            .map(|v| Stem {
                p: Vec3::from(v.p),
                height: v.n[0],
                radius: v.n[1],
                variant: v.paint[2],
            })
            .collect(),
    )
}
pub(super) fn avenues(list: &[Vertex]) -> Option<Box<[Stem]>> {
    if !enabled() || list.iter().any(|v| v.part != 2.) {
        return None;
    }
    Some(list.iter().map(|v| Stem {
        p: Vec3::from(v.p),
        height: v.n[0],
        radius: v.n[1],
        variant: v.paint[2],
    }).collect())
}

pub(super) fn report(
    near: &[Option<(&Tile, &Geometry)>],
    origin: Vec3,
    eye: Vec3,
    vp: Mat4,
    clock: f32,
    climate: f32,
    avenues: Option<&[Stem]>,
    street: u32,
    street_bytes: Option<u64>,
) {
    if !enabled() {
        return;
    }
    let Some((period, frame)) = FRAME.with(|s| s.get()) else {
        return;
    };
    let mut bad = 0;
    let mut tiles = 0;
    let mut counts = Counts::default();
    let mut wild12 = 0u64;
    let view = View {
        origin,
        eye,
        vp,
        clock,
        climate,
    };
    let stride = std::mem::size_of::<Vertex>() as u64;
    for entry in near {
        let Some((tile, g)) = *entry else {
            bad += 1;
            continue;
        };
        let Some(bytes) = g.v.size().checked_sub(u64::from(g.glass_start) * stride) else {
            bad += 1;
            continue;
        };
        if bytes == 0 {
            continue;
        }
        let Some(list) = g.d1_sites.as_deref() else {
            bad += 1;
            continue;
        };
        if bytes != list.len() as u64 * stride
            || g.casters.end as usize > list.len()
            || g.casters.start > g.casters.end
        {
            bad += 1;
            continue;
        }
        let (v, s) = world::grove::ranges(
            list.len() as u32,
            g.casters.clone(),
            tile.center - origin - eye,
            tile.radius,
        );
        if v == (0..12) {
            wild12 += u64::from(s.end - s.start);
        }
        if v != (0..24) || s.is_empty() {
            continue;
        }
        tiles += 1;
        for stem in &list[s.start as usize..s.end as usize] {
            counts.add(stem, &view);
        }
    }
    eprintln!("D1_LEAF period={period} frame={frame} wild24_tiles={tiles} submitted={} close={} both_inside={} off_axis={} nearest={:.2} bad={bad}",counts.submitted,counts.close,counts.pair,counts.side,counts.nearest);
    let mut city = Counts::default();
    let mut invalid = 0u32;
    if let Some(list) = avenues {
        if list.len() != street as usize || street_bytes != (street != 0).then_some(u64::from(street) * stride) {
            invalid += 1;
        }
        for stem in list {
            if !stem.p.is_finite() || !stem.variant.is_finite() || !stem.height.is_finite()
                || !stem.radius.is_finite() || stem.height <= 0. || stem.radius <= 0.
            {
                invalid += 1;
                continue;
            }
            city.add(stem, &view);
        }
    } else {
        invalid += 1;
    }
    eprintln!("D1_AVENUE period={period} frame={frame} wild12={wild12} submitted={} close={} both_inside={} off_axis={} nearest={:.2} bad={invalid}",
        city.submitted, city.close, city.pair, city.side, city.nearest);
}
