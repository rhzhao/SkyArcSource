//! Reconstruct only complete, checked Kovik shell/roof pairs from the submitted
//! mesh. No mesh, view, physics or visibility edits. Unmatched items keep 259.
use super::super::{Mesh, Vertex};
use super::Shell;
use super::{e1_sun, CELLS};
use glam::Vec3;
use std::collections::HashMap;

// Covariant source order for each closed rectangular solid in fused.z.
// Every face must occur exactly once. Source triangles may span clusters.
const FACES: [u32; 36] = [
    0, 1, 2, 1, 3, 2, 4, 5, 6, 5, 7, 6, 4, 6, 2, 6, 0, 2, 7, 5, 1, 5, 3, 1, 6, 7, 0, 7, 1, 0, 2, 3,
    4, 3, 5, 4,
];
const EPS: f32 = 0.003;
const TAGS: [f32; 5] = [1.25, 2.25, 3.25, 4.25, 5.25];
fn solid(v: &[Vertex], faces: &HashMap<[u32; 3], bool>, id: usize) -> bool {
    v.len() == 8
        && FACES.chunks_exact(3).all(|t| {
            faces.get(&[t[0] + id as u32, t[1] + id as u32, t[2] + id as u32]) == Some(&true)
        })
        && v[0].paint[..3].iter().all(|rgb| (0.0..=1.0).contains(rgb))
        && v.iter()
            .all(|a| a.part == 3.5 && a.paint == v[0].paint && a.p.iter().all(|x| x.is_finite()))
}
fn check_shape(b: Shell, v: &[Vertex]) -> bool {
    let signs = [
        (1., 1., 1.),
        (1., -1., 1.),
        (1., 1., -1.),
        (1., -1., -1.),
        (-1., 1., -1.),
        (-1., -1., -1.),
        (-1., 1., 1.),
        (-1., -1., 1.),
    ];
    let u = Vec3::new(b.axis.x, 0., b.axis.y);
    let w = Vec3::new(-b.axis.y, 0., b.axis.x);
    if !u.is_finite()
        || !b.center.is_finite()
        || (u.length_squared() - 1.).abs() > 1e-5
        || !b.extent.is_finite()
        || b.extent.min_element() <= 0.
        || b.extent.max_element() > 300.
    {
        return false;
    }
    let p = Vec3::from_array(v[0].p) - b.center;
    let (du, dw) = (p.dot(u).signum(), p.dot(w).signum());
    v.len() == 8
        && v.iter().zip(signs).all(|(a, (x, y, z))| {
            let q = Vec3::from_array(a.p) - b.center;
            (Vec3::new(q.dot(u), q.y, q.dot(w)) - b.extent * Vec3::new(x * du, y, z * dw))
                .abs()
                .max_element()
                <= EPS
        })
}

fn roof(b: Shell, v: &[Vertex], plain: bool) -> Option<Shell> {
    let p = Vec3::from_array(v[0].p);
    let q = Vec3::from_array(v[5].p);
    let center = (p + q) * 0.5;
    let rel = p - center;
    let w = (rel.x * b.axis.x + rel.z * b.axis.y).abs();
    let d = (rel.z * b.axis.x - rel.x * b.axis.y).abs();
    let top = b.center.y + b.extent.y;
    // Require the source cap to cover its parent, straddle its top, and
    // never fill an unmodelled gap to a distinct floating object.
    if v[0].paint[3] != 6.
        || (center.x - b.center.x).abs() > EPS
        || (center.z - b.center.z).abs() > EPS
        || !(0.02..=1.).contains(&(w - b.extent.x))
        || !(0.02..=1.).contains(&(d - b.extent.z))
        || !(0.02..=1.5).contains(&(p.y - top))
        || !(-1.5..=EPS).contains(&(q.y - top))
    {
        return None;
    }
    // Reserved roof tag keeps the screen no-lot/no-window rules.
    // The paired E1 shader treats -6 as a roof and applies haze.
    let mut tint = if plain { b.tint } else { v[0].paint };
    tint[3] = -6.;
    let cap = Shell {
        center,
        extent: Vec3::new(w, rel.y, d),
        axis: b.axis,
        tint,
    };
    check_shape(cap, v).then_some(cap)
}

fn key(p: Vec3) -> (i32, i32, i32) {
    (p.x.floor() as i32, p.y.floor() as i32, p.z.floor() as i32)
}

fn match_source(
    mesh: &Mesh,
    (fused_count, index_count): (usize, usize),
    roof_mode: Option<bool>,
) -> Vec<(usize, Option<Shell>)> {
    // District metadata is appended after its draw stream has been released.
    // Bind fused triangles only to the pre-stream range from this snapshot.
    let mut by_center = HashMap::new();
    for (i, b) in mesh.shells.iter().take(fused_count).enumerate() {
        if TAGS.contains(&(b.tint[3] + 0.25)) && b.center.is_finite() {
            by_center
                .entry(key(b.center))
                .or_insert_with(Vec::new)
                .push(i);
        }
    }
    let mut result = Vec::new();
    if by_center.is_empty() || index_count % 3 != 0 {
        return result;
    }
    // A seam can distribute the twelve source triangles over multiple bins.
    // Recover face membership by source vertex index, never by draw order.
    let mut faces = HashMap::new();
    let mut candidates = Vec::new();
    for tri in mesh.indices[..index_count].chunks_exact(3) {
        let id = tri[0] as usize;
        let Some(first) = mesh.vertices.get(id) else {
            return Vec::new();
        };
        let wall = TAGS.contains(&first.paint[3]);
        if !wall && !(roof_mode.is_some() && first.paint[3] == 6.) {
            continue;
        }
        faces
            .entry([tri[0], tri[1], tri[2]])
            .and_modify(|valid| *valid = false)
            .or_insert(true);
        if wall && tri[1] as usize == id + 1 && tri[2] as usize == id + 2 {
            candidates.push(id);
        }
    }
    for id in candidates {
        let Some(v) = mesh.vertices.get(id..id + 8) else {
            continue;
        };
        if !solid(v, &faces, id) {
            continue;
        }
        let first = &v[0];
        let center = (Vec3::from_array(v[0].p) + Vec3::from_array(v[5].p)) * 0.5;
        if !center.is_finite() || center.abs().max_element() > 24576. {
            continue;
        }
        let (x, y, z) = key(center);
        let mut matches = Vec::new();
        // The key is an accelerator only. A 3-mm match can straddle any
        // integer boundary. Two bodies in one bucket are distinct until the
        // complete shape and material checks have demonstrated ambiguity.
        for ix in x - 1..=x + 1 {
            for iy in y - 1..=y + 1 {
                for iz in z - 1..=z + 1 {
                    let Some(ids) = by_center.get(&(ix, iy, iz)) else {
                        continue;
                    };
                    for &i in ids {
                        let b = mesh.shells[i];
                        if b.tint[..3] == first.paint[..3]
                            && b.tint[3] + 0.25 == first.paint[3]
                            && check_shape(b, v)
                        {
                            matches.push(i);
                        }
                    }
                }
            }
        }
        let [i] = matches[..] else {
            continue;
        };
        let cap = roof_mode.and_then(|plain| {
            let rv = mesh.vertices.get(id + 8..id + 16)?;
            if !solid(rv, &faces, id + 8) {
                return None;
            }
            roof(mesh.shells[i], rv, plain)
        });
        result.push((i, cap));
    }
    result.sort_unstable_by_key(|e| e.0);
    // More than one plausible source for one body: decline this body only.
    result
        .chunk_by(|a, b| a.0 == b.0)
        .filter_map(|g| if g.len() == 1 { Some(g[0]) } else { None })
        .collect()
}

fn obb(s: &Shell) -> e1_sun::Obb {
    [
        s.center.x, s.center.y, s.center.z, s.extent.x, s.extent.y, s.extent.z, s.axis.x, s.axis.y,
    ]
}
impl Mesh {
    pub(crate) fn e1_directions(&self) -> [Option<[f32; 3]>; 2] {
        [true, false].map(|d| {
            self.bake
                .needs(d)
                .then(|| self.bake.direction(d).to_array())
        })
    }
    pub(crate) fn e1_has_sun(&self) -> bool {
        self.bake.needs(true) || self.bake.needs(false)
    }

    // Extra draw-only index ranges may be appended by another pass after
    // this point. They are not additional evidence for or against ownership.
    pub(crate) fn e1_base_range(&self) -> (usize, usize) {
        (self.shells.len(), self.indices.len())
    }

    // Called on the immutable city once per upload. The old mesh and its
    // grids remain available for an unconditional Dev fallback.
    pub(crate) fn e1_grid(
        &self,
        base: (usize, usize),
        solar: bool,
        fine: bool,
        material: bool,
        roof_mode: Option<bool>,
    ) -> Option<Vec<[f32; 4]>> {
        let (fused_count, index_count) = base;
        if self.atlas.is_none()
            || fused_count > self.shells.len()
            || index_count > self.indices.len()
            || self.shells.is_empty()
        {
            return None;
        }
        if self.shells.iter().chain(&self.screens).any(|b| {
            (roof_mode.is_some() && b.tint[3] == -6.)
                || (material && TAGS.contains(&b.tint[3]))
                || !b.tint.iter().all(|v| v.is_finite())
                || !e1_sun::trusted(&obb(b))
        }) {
            return None;
        }
        let mut shells = std::borrow::Cow::Borrowed(self.shells.as_slice());
        let mut screens = std::borrow::Cow::Borrowed(self.screens.as_slice());
        if material || roof_mode.is_some() {
            let found = match_source(self, base, roof_mode);
            let count = found.iter().filter(|(_, r)| r.is_some()).count();
            if found.is_empty() || (roof_mode.is_some() && count == 0) {
                return None;
            }
            #[cfg(all(test, target_os = "macos"))]
            eprintln!("SKY261_E R3 base={fused_count} district={} ordinary={} caps={count} material={material}", self.shells.len()-fused_count,found.len());
            for (i, cap) in found {
                if material {
                    shells.to_mut()[i].tint[3] += 0.25;
                }
                if let Some(b) = cap {
                    screens.to_mut().push(b);
                }
            }
        }
        let mut data = self.e1_grid_for(&shells, &screens, solar)?;
        let boxes = shells.iter().chain(screens.iter()).map(obb);
        if fine {
            if !solar || !e1_sun::fine(&mut data, boxes, self.e1_directions()) {
                return None;
            }
        } else if solar {
            for day in [true, false] {
                if self.bake.needs(day)
                    && !e1_sun::sweep(
                        &mut data[..CELLS],
                        boxes.clone(),
                        self.bake.direction(day).to_array(),
                    )
                {
                    return None;
                }
            }
        }
        Some(data)
    }
}
