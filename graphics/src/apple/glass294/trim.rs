// Frozen gpu/a3t.rs::trim, retaining only Mode::Solid. Offline only.
// Collect original trim and solid faces adjacent to the occupied glazing.
// A small two-axis grid is temporary. Full 3D separation decides membership.
// Bind an independent compact stream so B's remapping and fallback never
// change the interpretation of an index.
use super::{FacadeVertex, Mesh, Tile, Vec3, MAX_VERTICES};
use std::ops::Range;
const MARGIN: f32 = 0.105;
// A broad phase only. Keep original positions, material and depth.
// The larger band is reserved for projecting k48 ledges.
const FRONT: f32 = 0.375;
const X: usize = 48;
const Y: usize = 24;
const MAX_LINKS: usize = 1 << 20;
#[derive(Clone, Copy)]
struct Bounds {
    lo: Vec3,
    hi: Vec3,
}
impl Bounds {
    fn points([a, b, c]: [Vec3; 3]) -> Self {
        Self {
            lo: a.min(b).min(c),
            hi: a.max(b).max(c),
        }
    }
    fn close(self, b: Self, margin: f32) -> bool {
        (self.lo - b.hi)
            .max(b.lo - self.hi)
            .max(Vec3::ZERO)
            .length_squared()
            <= margin * margin
    }
}
struct Grid {
    lo: Vec3,
    scale: Vec3,
    axis: usize,
    whole: Bounds,
    bins: Vec<Vec<Bounds>>,
}
impl Grid {
    fn span(&self, b: Bounds) -> (usize, usize, usize, usize) {
        let lo = (b.lo - self.lo) * self.scale;
        let hi = (b.hi - self.lo) * self.scale;
        (
            (lo[self.axis] as usize).min(X - 1),
            (hi[self.axis] as usize).min(X - 1),
            (lo.y as usize).min(Y - 1),
            (hi.y as usize).min(Y - 1),
        )
    }
    fn new(panes: &[FacadeVertex], distance: f32) -> Option<Self> {
        if panes.is_empty() || panes.len() % 3 != 0 {
            return None;
        }
        let p = panes.iter().map(|v| Vec3::from(v.xyz));
        let lo = p.clone().fold(Vec3::splat(f32::INFINITY), Vec3::min);
        let hi = p.fold(Vec3::splat(f32::NEG_INFINITY), Vec3::max);
        let extent = (hi - lo).max(Vec3::splat(1.));
        let scale = Vec3::new(X as f32, Y as f32, X as f32) / extent;
        let axis = if extent.x >= extent.z { 0 } else { 2 };
        let mut grid = Self {
            lo,
            scale,
            axis,
            whole: Bounds { lo, hi },
            bins: vec![vec![]; X * Y],
        };
        let mut links = 0;
        let margin = Vec3::splat(distance + 0.002);
        for t in panes.chunks_exact(3) {
            let b = Bounds::points([t[0], t[1], t[2]].map(|x| Vec3::from(x.xyz)));
            let (l, r, d, u) = grid.span(Bounds {
                lo: b.lo - margin,
                hi: b.hi + margin,
            });
            links += (r - l + 1) * (u - d + 1);
            if links > MAX_LINKS {
                return None;
            }
            for y in d..=u {
                for x in l..=r {
                    grid.bins[y * X + x].push(b);
                }
            }
        }
        Some(grid)
    }
    fn near(&self, b: Bounds, margin: f32) -> bool {
        if !self.whole.close(b, margin) {
            return false;
        }
        let (l, r, d, u) = self.span(b);
        (d..=u).any(|y| (l..=r).any(|x| self.bins[y * X + x].iter().any(|&a| a.close(b, margin))))
    }
}
#[derive(Default)]
pub(super) struct Source {
    pub(super) v: Vec<FacadeVertex>,
    pub(super) i: Vec<u32>,
    pub(super) ranges: Vec<Range<u32>>,
}
impl Source {
    pub(super) fn add(
        &mut self,
        m: &Mesh,
        t: &Tile,
        panes: &[FacadeVertex],
        map: &mut Vec<u32>,
        used: &mut Vec<bool>,
    ) -> Option<()> {
        let begin = self.i.len();
        let grid = Grid::new(panes, MARGIN)?;
        if map.is_empty() {
            map.resize(m.vertices.len(), u32::MAX);
        }
        for (i, ids) in m
            .indices
            .get(t.far.start as usize..t.far.end as usize)?
            .chunks_exact(3)
            .enumerate()
        {
            let a = m.vertices.get(ids[0] as usize)?;
            if !matches!(a.paint[3], 0. | 33.) {
                continue;
            }
            let raw = [
                a,
                m.vertices.get(ids[1] as usize)?,
                m.vertices.get(ids[2] as usize)?,
            ];
            let pos = raw.map(|v| Vec3::from(v.p));
            if !pos.iter().all(|p| p.is_finite()) {
                return None;
            }
            if !grid.near(Bounds::points(pos), MARGIN) {
                continue;
            }
            if used.is_empty() {
                used.resize(m.indices.len() / 3, false);
            }
            *used.get_mut(t.far.start as usize / 3 + i)? = true;
            if self.i.len() + 3 > MAX_VERTICES {
                return None;
            }
            for (&index, v) in ids.iter().zip(raw) {
                if v.paint[3] != a.paint[3]
                    || !v.n.iter().chain(v.paint.iter()).all(|x| x.is_finite())
                    || Vec3::from(v.p).distance(t.center) > t.radius
                {
                    return None;
                }
                let slot = map.get_mut(index as usize)?;
                if *slot == u32::MAX {
                    *slot = u32::try_from(self.v.len()).ok()?;
                    self.v.push(FacadeVertex::encode(v));
                }
                self.i.push(*slot);
            }
        }
        self.ranges.push(begin as u32..self.i.len() as u32);
        Some(())
    }
    // A pane selects nearby original geometry, never its lifetime. Publish each
    // source slot once under its own validated bounds. This includes the k33
    // faces adjacent to several pane tiles without choosing a first owner.
    pub(super) fn neighbors(
        &mut self,
        sources: &mut Vec<Tile>,
        m: &Mesh,
        target: &[FacadeVertex],
        exterior: &[FacadeVertex],
        used: &[bool],
    ) -> Option<()> {
        let target_grid = Grid::new(target, MARGIN)?;
        let outside = if exterior.is_empty() {
            None
        } else {
            Some(Grid::new(exterior, FRONT)?)
        };
        let mut map = Vec::new();
        for t in &m.scenery {
            let start = self.i.len();
            for (j, ids) in m
                .indices
                .get(t.far.start as usize..t.far.end as usize)?
                .chunks_exact(3)
                .enumerate()
            {
                let slot = t.far.start as usize / 3 + j;
                if !used.is_empty() && *used.get(slot)? {
                    continue;
                }
                let a = m.vertices.get(ids[0] as usize)?;
                let k = a.paint[3];
                let frame = matches!(k, 0. | 33.);
                let occluder = matches!(k, 40. | 42. | 43. | 48. | 60.);
                if !frame && !occluder {
                    continue;
                }
                let raw = [
                    a,
                    m.vertices.get(ids[1] as usize)?,
                    m.vertices.get(ids[2] as usize)?,
                ];
                let pos = raw.map(|v| Vec3::from(v.p));
                if !pos.iter().all(|p| p.is_finite()) {
                    return None;
                }
                let bounds = Bounds::points(pos);
                // Tight exterior bands exclude unrelated facade fittings. The broad
                // distance test (camera to glass) never chooses support material.
                let outer_gap = match k {
                    33. if t.reach == super::REACH => 2. * MARGIN,
                    48. => FRONT,
                    _ => 0.04,
                };
                let inside = if t.reach > super::REACH {
                    (k == 33. && target_grid.near(bounds, MARGIN))
                        || (matches!(k, 43. | 48.) && target_grid.near(bounds, 0.02))
                } else {
                    false
                };
                if !inside && !outside.as_ref().is_some_and(|q| q.near(bounds, outer_gap)) {
                    continue;
                }
                if !(t.reach > 0.)
                    || !t.center.is_finite()
                    || !t.radius.is_finite()
                    || t.radius <= 0.
                    || self.i.len() + 3 > MAX_VERTICES
                {
                    return None;
                }
                if map.is_empty() {
                    map.resize(m.vertices.len(), u32::MAX);
                }
                for (&index, v) in ids.iter().zip(raw) {
                    if v.paint[3] != k
                        || !v.n.iter().chain(v.paint.iter()).all(|f| f.is_finite())
                        || Vec3::from(v.p).distance(t.center) > t.radius
                    {
                        return None;
                    }
                    let key = map.get_mut(index as usize)?;
                    if *key == u32::MAX {
                        *key = u32::try_from(self.v.len()).ok()?;
                        self.v.push(FacadeVertex::encode(v));
                    }
                    self.i.push(*key);
                }
            }
            if start < self.i.len() {
                let far = start as u32..self.i.len() as u32;
                self.ranges.push(far.clone());
                sources.push(Tile {
                    center: t.center,
                    radius: t.radius,
                    reach: t.reach,
                    id: t.id,
                    far,
                });
            }
        }
        Some(())
    }
}
