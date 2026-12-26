//! Dev experiment. Complete an already submitted, indexed masonry shell
//! across distance cuts. Only the base settlement page has this topology.
//! No welding by proximity, promotion of neighbours, or change of tile bounds.
use crate::world::{Mesh, Tile};
use glam::Vec3;
use std::ops::Range;

// Lexicographic order of the twelve original, oriented triangles. Four
// columns of paired top/base vertices around the footprint. Two triangles
// each for the roof and underside, eight for the walls.
const FACES: [[u32; 3]; 12] = [
    [0, 1, 2],
    [1, 3, 2],
    [2, 3, 4],
    [3, 5, 4],
    [4, 5, 6],
    [4, 6, 2],
    [5, 3, 1],
    [5, 7, 6],
    [6, 0, 2],
    [6, 7, 0],
    [7, 1, 0],
    [7, 5, 1],
];
#[derive(Clone, Copy)]
struct Triangle {
    vertex: [u32; 3],
    tile: usize,
    offset: u32,
}
struct Shell {
    bounds: Tile,
    parts: Box<[(usize, u32)]>,
}
// The fused packet stores a separate k6 membrane above some k1..5
// buildings. Validate the footprint, material, height and one-to-one
// assignment. A nearby rooftop by itself is never ownership evidence.
struct Cap {
    top: [Vec3; 4],
    parts: [(usize, u32); 2],
    claimed: bool,
}
impl Cap {
    fn read(m: &Mesh, pair: &[Triangle]) -> Option<Self> {
        let b = pair[0].vertex[0];
        if b > u32::MAX - 3
            || pair[0].vertex != [b, b + 1, b + 2]
            || pair[1].vertex != [b + 1, b + 3, b + 2]
        {
            return None;
        }
        let vv = m.vertices.get(b as usize..b as usize + 4)?;
        if vv.iter().any(|v| v.part != 3.5 || v.paint[3] != 6.) {
            return None;
        }
        Some(Self {
            top: [2, 3, 1, 0].map(|i| Vec3::from(vv[i].p)),
            parts: std::array::from_fn(|j| (pair[j].tile, pair[j].offset)),
            claimed: false,
        })
    }
    fn attach(caps: &mut [Self], p: [Vec3; 4]) -> Result<Option<&Self>, ()> {
        let u = (p[1] - p[0]).normalize();
        let v = (p[3] - p[0]).normalize();
        if u.y.abs() > 0.001 || v.y.abs() > 0.001 || u.dot(v).abs() > 0.001 {
            return Ok(None);
        }
        let (x, z) = (u * 0.44, v * 0.33);
        let hood = [-x - z, x - z, x + z, -x + z];
        let expect: [Vec3; 4] = std::array::from_fn(|i| p[i] + hood[i] + Vec3::Y * 0.21);
        let mut found = None;
        for cap in caps {
            if cap
                .top
                .iter()
                .zip(expect)
                .all(|(a, b)| a.distance_squared(b) < 0.01 * 0.01)
            {
                if cap.claimed || found.is_some() {
                    return Err(());
                }
                cap.claimed = true;
                found = Some(&*cap);
            }
        }
        Ok(found)
    }
}
pub(super) struct Guard {
    shells: Vec<Shell>,
    #[cfg(all(test, target_os = "macos"))]
    trace: bool,
}

impl Guard {
    pub(super) fn prepare(m: &Mesh) -> Option<Self> {
        if !cfg!(all(target_os = "macos", not(feature = "survey143"))) {
            return None;
        }
        let (min_corner, roofs) = match std::env::var("SKY261_D2").as_deref() {
            Ok("1") => (3., false),
            Ok("roof") => (3., true),
            // Separate experiment for narrow columns and small brickwork.
            Ok("small") => (1., false),
            _ => return None,
        };
        Self::build(m, min_corner, roofs)
    }

    fn build(m: &Mesh, min_corner: f32, roofs: bool) -> Option<Self> {
        // This data lives inside one renderer, alongside the immutable index
        // buffer it describes. Never reuse it for a different scene or page.
        let mut tri = Vec::new();
        let mut end = m.casters.start;
        for (id, tile) in m.scenery.iter().enumerate() {
            let r = &tile.far;
            if !m.casters.contains(&r.start) {
                continue;
            }
            if r.start != end || r.end > m.casters.end || r.is_empty() || r.len() % 3 != 0 {
                return None;
            }
            end = r.end;
            let slice = m.indices.get(r.start as usize..r.end as usize)?;
            for (j, ix) in slice.chunks_exact(3).enumerate() {
                let v = m.vertices.get(ix[0] as usize)?;
                let k = v.paint[3];
                if v.part != 3.5 || !matches!(k as i32, 1..=7 | 38..=45) || k.fract() != 0. {
                    continue;
                }
                tri.push(Triangle {
                    vertex: [ix[0], ix[1], ix[2]],
                    tile: id,
                    offset: r.start + (j * 3) as u32,
                });
            }
        }
        if end != m.casters.end {
            return None;
        }
        tri.sort_unstable_by_key(|t| t.vertex);
        let mut caps: Vec<_> = if roofs {
            tri.windows(2)
                .filter_map(|pair| Cap::read(m, pair))
                .collect()
        } else {
            Vec::new()
        };
        let mut shells = Vec::new();
        let mut i = 0;
        while let Some(window) = tri.get(i..i + 12) {
            i += 1;
            let base = window[0].vertex[0];
            if base > u32::MAX - 7
                || !FACES
                    .iter()
                    .zip(window)
                    .all(|(f, t)| f.map(|n| base + n) == t.vertex)
            {
                continue;
            }
            let vv = m.vertices.get(base as usize..base as usize + 8)?;
            i += 11;
            if (!roofs && window.iter().all(|t| t.tile == window[0].tile))
                || vv.iter().any(|v| {
                    v.part != 3.5 || v.paint[3] != vv[0].paint[3] || !Vec3::from(v.p).is_finite()
                })
            {
                continue;
            }
            let p: [Vec3; 4] = std::array::from_fn(|j| Vec3::from(vv[2 * j].p));
            let mut lo = Vec3::splat(f32::MAX);
            let mut hi = Vec3::splat(f32::MIN);
            // Check actual columns and convex, consistently wound footprint.
            // Decline sheets, trim, non-vertical walls and degenerate boxes.
            let mut sign = 0.;
            let valid = (0..4).all(|j| {
                let a = p[j];
                let b = Vec3::from(vv[2 * j + 1].p);
                lo = lo.min(b);
                hi = hi.max(a);
                let cross = (p[(j + 1) % 4] - a).cross(p[(j + 2) % 4] - a).y;
                if j == 0 {
                    sign = cross.signum();
                }
                a.x == b.x && a.z == b.z && a.y - b.y >= 2. && cross * sign >= min_corner
            });
            if !valid {
                continue;
            }
            let cap = if roofs && (1.0..=5.0).contains(&vv[0].paint[3]) {
                Cap::attach(&mut caps, p).ok()?
            } else {
                None
            };
            if window.iter().all(|t| t.tile == window[0].tile)
                && cap.is_none_or(|c| c.parts.iter().all(|&(t, _)| t == window[0].tile))
            {
                continue;
            }
            let mut parts: Vec<_> = window.iter().map(|t| (t.tile, t.offset)).collect();
            if let Some(c) = cap {
                for corner in c.top {
                    lo = lo.min(corner);
                    hi = hi.max(corner);
                }
                parts.extend(c.parts);
            }
            let bounds = Tile {
                center: (lo + hi) * 0.5,
                radius: (hi - lo).length() * 0.5 + 0.05,
                id: 0,
                far: 0..0,
                reach: f32::INFINITY,
            };
            if !bounds.center.is_finite() || !bounds.radius.is_finite() {
                continue;
            }
            shells.push(Shell {
                bounds,
                parts: parts.into_boxed_slice(),
            });
        }
        if shells.is_empty() {
            return None;
        }
        #[cfg(all(test, target_os = "macos"))]
        let trace = std::env::var("SKY261_D2_TRACE").as_deref() == Ok("1");
        #[cfg(all(test, target_os = "macos"))]
        if trace {
            eprintln!("D2 tracked_shells={}", shells.len());
        }
        Some(Self {
            shells,
            #[cfg(all(test, target_os = "macos"))]
            trace,
        })
    }

    pub(super) fn patches(
        &self,
        tiles: &[Tile],
        in_view: impl Fn(&Tile) -> bool,
        in_range: impl Fn(&Tile) -> bool,
    ) -> Vec<Range<u32>> {
        let mut added = Vec::new();
        for s in &self.shells {
            if !in_view(&s.bounds) {
                continue;
            }
            let mut live = false;
            let start = added.len();
            for &(id, offset) in &s.parts {
                let t = &tiles[id];
                if !in_view(t) {
                    continue;
                }
                if in_range(t) {
                    live = true;
                } else {
                    added.push(offset..offset + 3);
                }
            }
            if !live {
                added.truncate(start);
            }
        }
        // Each source triangle appears in at most one proven shell. Preserve
        // source order and only coalesce touching missing spans.
        added.sort_unstable_by_key(|r| r.start);
        added.dedup_by(|b, a| {
            if a.end == b.start {
                a.end = b.end;
                true
            } else {
                false
            }
        });
        #[cfg(all(test, target_os = "macos"))]
        if self.trace {
            eprintln!(
                "D2 added_triangles={} added_draws={}",
                added.iter().map(|r| r.len() / 3).sum::<usize>(),
                added.len()
            );
        }
        added
    }
}
