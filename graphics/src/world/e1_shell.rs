//! Reconstruct only complete, checked Kovik shell/roof pairs from the submitted
//! mesh. No mesh, view, physics or visibility edits. Unmatched items keep 259.
use super::super::{Mesh, Vertex};
use super::Shell;
use glam::Vec3;
use std::borrow::Cow;
use std::collections::HashMap;

// Covariant source order for each closed rectangular solid in fused.z.
// Every face must occur exactly once. Source triangles may span clusters.
const FACES: [u32; 36] = [
    0, 1, 2, 1, 3, 2, 4, 5, 6, 5, 7, 6, 4, 6, 2, 6, 0, 2, 7, 5, 1, 5, 3, 1, 6, 7, 0, 7, 1, 0, 2, 3,
    4, 3, 5, 4,
];
const EPS: f32 = 0.003;
const TAGS: [f32; 5] = [1.25, 2.25, 3.25, 4.25, 5.25];
const MATERIAL_RULES: [(&str, &str); 2] = [
    (
        "if hit.color.w>=1. && hit.color.w<=5. {",
        "if hit.color.w>=1. && (hit.color.w<=5. || hit.color.w==5.25) {",
    ),
    (
        "hit.color.w==3.);",
        "(hit.color.w==3. || hit.color.w==3.25));",
    ),
];

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
enum Study {
    Material,
    Roof,
    Plain,
}
fn study(value: Option<&str>) -> Option<Study> {
    match value {
        Some("material") => Some(Study::Material),
        Some("roof") => Some(Study::Roof),
        Some("roof_plain") => Some(Study::Plain),
        _ => None,
    }
}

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
    if (u.length_squared() - 1.).abs() > 1e-5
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
    // Existing screen semantics: opaque occluder, no generated windows or lot.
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
    (p.x.round() as i32, p.y.round() as i32, p.z.round() as i32)
}

fn match_source(mesh: &Mesh, mode: Study) -> Vec<(usize, Option<Shell>)> {
    let mut by_center = HashMap::new();
    for (i, b) in mesh.shells.iter().enumerate() {
        if TAGS.contains(&(b.tint[3] + 0.25)) && b.center.is_finite() {
            by_center
                .entry(key(b.center))
                .and_modify(|x| *x = None)
                .or_insert(Some(i));
        }
    }
    let mut result = Vec::new();
    if by_center.is_empty() || mesh.indices.len() % 3 != 0 {
        return result;
    }
    // A seam can distribute the twelve source triangles over multiple bins.
    // Recover face membership by source vertex index, never by draw order.
    let mut faces = HashMap::new();
    let mut candidates = Vec::new();
    for tri in mesh.indices.chunks_exact(3) {
        let id = tri[0] as usize;
        let Some(first) = mesh.vertices.get(id) else {
            return Vec::new();
        };
        let wall = TAGS.contains(&first.paint[3]);
        if !wall && !(mode != Study::Material && first.paint[3] == 6.) {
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
        let Some(&Some(i)) = by_center.get(&key(center)) else {
            continue;
        };
        let b = mesh.shells[i];
        if b.tint[..3] != first.paint[..3]
            || b.tint[3] + 0.25 != first.paint[3]
            || !check_shape(b, v)
        {
            continue;
        }
        let cap = if mode == Study::Material {
            None
        } else {
            let Some(rv) = mesh.vertices.get(id + 8..id + 16) else {
                continue;
            };
            if !solid(rv, &faces, id + 8) {
                continue;
            }
            let Some(r) = roof(b, rv, mode == Study::Plain) else {
                continue;
            };
            Some(r)
        };
        result.push((i, cap));
    }
    result.sort_unstable_by_key(|(i, _)| *i);
    // Ambiguous ownership fails closed, independently of iteration order.
    if result.windows(2).any(|w| w[0].0 == w[1].0) {
        return Vec::new();
    }
    result
}

impl Mesh {
    // Called once immediately before reflection_grid() in the Dev renderer,
    // after the source scene and independent aircraft tree have been captured.
    pub(crate) fn e1_install(&mut self, source: &str) -> bool {
        let Some(mode) = study(std::env::var("SKY261_E").ok().as_deref()) else {
            return false;
        };
        if self.atlas.is_none()
            || (mode == Study::Material
                && self
                    .shells
                    .iter()
                    .chain(&self.screens)
                    .any(|b| matches!(b.tint[3], 3.25 | 5.25)))
            || self.shells.is_empty()
            || !MATERIAL_RULES
                .iter()
                .all(|(key, _)| source.matches(key).count() == 1)
            || !source.contains("let ordinary=hit.color.w==49. || fract(hit.color.w)>.125;")
            || !source.contains("if blocks[index+2u].w<0. {continue;}")
        {
            eprintln!("SKY261_E source layout not recognized, using Dev");
            return false;
        }
        let found = match_source(self, mode);
        #[cfg(all(test, target_os = "macos"))]
        eprintln!(
            "SKY261_E study={mode:?} matched={} original_boxes={}",
            found.len(),
            self.shells.len()
        );
        if found.is_empty() {
            return false;
        }
        for (i, cap) in found {
            if let Some(b) = cap {
                self.screens.push(b);
            } else {
                self.shells[i].tint[3] += 0.25;
            }
        }
        mode == Study::Material
    }

    pub(crate) fn e1_scene(scene: Cow<'static, str>, material: bool) -> Cow<'static, str> {
        if !material {
            return scene;
        }
        // The occupancy suffix belongs to night_air_reflection. Preserve the
        // original daytime finish for classes 3 and 5 on *both* shader variants.
        let mut source = scene.into_owned();
        for (from, to) in MATERIAL_RULES {
            assert_eq!(
                source.matches(from).count(),
                1,
                "E1 conflicting shader edits"
            );
            source = source.replacen(from, to, 1);
        }
        Cow::Owned(source)
    }
}
