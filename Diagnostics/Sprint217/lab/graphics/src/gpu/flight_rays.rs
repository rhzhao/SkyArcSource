//! Object-space, threaded BVHs. Rigid groups keep their trees across frames.
//! xyz = box bounds, w = escape index / leaf count. A triangle stores its
//! first point and two edges, with linear RGB in the three remaining lanes.
use super::{Mesh, Vec3};
type Words = Vec<[f32; 4]>;

struct Face {
    p: [Vec3; 3],
    color: Vec3,
}
impl Face {
    fn center(&self, axis: usize) -> f32 {
        self.p[0][axis] + self.p[1][axis] + self.p[2][axis]
    }
}
fn node(out: &mut Words, faces: &mut [Face]) {
    let mut low = Vec3::splat(f32::INFINITY);
    let mut high = -low;
    for tri in faces.iter() {
        for p in tri.p {
            low = low.min(p);
            high = high.max(p);
        }
    }
    let start = out.len();
    out.push((low - Vec3::splat(0.0002)).extend(0.).to_array());
    out.push((high + Vec3::splat(0.0002)).extend(0.).to_array());
    if faces.len() <= 6 {
        out[start + 1][3] = faces.len() as f32;
        for f in faces {
            let [a, b, c] = f.p;
            out.push(a.extend(f.color.x).to_array());
            out.push((b - a).extend(f.color.y).to_array());
            out.push((c - a).extend(f.color.z).to_array());
        }
    } else {
        let span = high - low;
        let axis = if span.x >= span.y && span.x >= span.z {
            0
        } else if span.y >= span.z {
            1
        } else {
            2
        };
        let mid = faces.len() / 2;
        faces.select_nth_unstable_by(mid, |a, b| a.center(axis).total_cmp(&b.center(axis)));
        let (l, r) = faces.split_at_mut(mid);
        node(out, l);
        node(out, r);
    }
    out[start][3] = out.len() as f32;
}

pub(super) fn trees(jet: &Mesh, scene: &Mesh) -> Words {
    let mut groups: [Vec<Face>; 14] = Default::default();
    for tri in jet.indices.chunks_exact(3) {
        let v = [0, 1, 2].map(|i| jet.vertices[tri[i] as usize]);
        let part = v[0].part as usize;
        let group = match part {
            15 => 1 + usize::from(v[0].p[0] > 0.),
            0..=2 | 9 | 14 | 20 => 0,
            3..=8 => 8 + part - 3,
            _ => continue,
        };
        let p = v.map(|a| Vec3::from(a.p));
        if (p[1] - p[0]).cross(p[2] - p[0]).length_squared() < 1e-14 {
            continue;
        }
        let mut color = Vec3::ZERO;
        for a in v {
            let [r, g, b, _] = a.paint;
            color += Vec3::new(r, g, b) / 3.;
        }
        color = if part == 2 {
            Vec3::new(0.034, 0.096, 0.155)
        } else {
            color.max(Vec3::ZERO).powf(1.78)
        };
        groups[group].push(Face { p, color });
    }
    for tri in scene.indices.chunks_exact(3) {
        let v = scene.vertices[tri[0] as usize];
        let [cx, cz, ..] = sky_world::FIELD[0];
        let group = if v.part == 86. || v.part == 89. {
            6
        } else if matches!(v.part, 1. | 3. | 8. | 9. | 90.)
            && (v.p[0] - cx + sky_world::PARALLEL[0] * 0.5).abs() < 540.
            && (v.p[2] - cz).abs() < 2210.
            && v.p[1] > 24.18
        {
            7
        } else {
            continue;
        };
        let p = [0, 1, 2].map(|i| Vec3::from(scene.vertices[tri[i] as usize].p));
        groups[group].push(Face {
            p,
            color: Vec3::from_array([v.paint[0], v.paint[1], v.paint[2]]),
        });
    }
    let mut out = vec![[0.; 4]; groups.len()];
    for (id, group) in groups.iter_mut().enumerate() {
        // Keep the existing shader indices for reefs, the main field and gear.
        if (3..=5).contains(&id) {
            continue;
        }
        // A quad has no movable tail or retractable gear. Zero entries
        // are skipped by flight_hit. Thin spinning blades use raster only.
        if jet.vertices.is_empty() && group.is_empty(){continue;}
        if group.is_empty() && matches!(id, 1 | 2 | 8..=13) && jet.vertices[0].part == 20. {
            continue;
        }
        // Arc49 has a rigid tail. Its empty shell slots stay zero, which
        // flight_hit skips, so the inverse tail pivot is never applied.
        if cfg!(any()) && group.is_empty() && matches!(id, 1 | 2) {
            continue;
        }
        assert!(!group.is_empty());
        out[id][0] = out.len() as f32;
        node(&mut out, group);
    }
    out
}

#[cfg(test)]
mod tests {
    use crate::world::{self, Vertex};

    /// Default: both tail shells get trees. Arc49: the tail is rigid, so
    /// slots 1 and 2 stay zero and every rigid face lands in group 0.
    #[test]
    fn tail_slots_follow_the_selected_airframe() {
        let jet = world::aircraft_proxy(&world::outfit());
        let [cx, cz, ..] = sky_world::FIELD[0];
        let mut scene = super::Mesh::default();
        for (part, origin) in [(86., [0., 40., 0.]), (1., [cx - sky_world::PARALLEL[0] * 0.5, 30., cz])] {
            let first = scene.vertices.len() as u32;
            for d in [[0., 0., 0.], [4., 0., 0.], [0., 4., 0.]] {
                scene.vertices.push(Vertex {
                    p: [origin[0] + d[0], origin[1] + d[1], origin[2] + d[2]],
                    n: [0., 0., 1.],
                    paint: [0.5, 0.5, 0.5, 1.],
                    part,
                });
            }
            scene.indices.extend(first..first + 3);
        }
        let words = super::trees(&jet, &scene);
        let rigid = jet.vertices.iter().any(|v| v.paint[3] >= world::RIGID);
        assert_eq!(rigid, cfg!(any()));
        for id in [1, 2] {
            assert_eq!(words[id][0] == 0., cfg!(any()), "tail slot {id}");
        }
        assert!(words[0][0] > 0.);
        assert!((8..=13).all(|id| words[id][0] > 0.));
    }
}
