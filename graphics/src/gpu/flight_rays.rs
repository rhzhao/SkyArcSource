//! Object-space, threaded BVHs. Rigid groups keep their trees across frames.
//! xyz = box bounds, w = escape index / leaf count. A triangle stores its
//! first point and two edges, with linear RGB in the three remaining lanes.
use super::{Mesh, Model, Vec3};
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

// The shader uses absolute escape links. Place the invariant reef and field
// trees first so the same prefix can be copied without rewriting any link.
const SLOTS: usize = 14;
pub(super) struct SceneTrees(Words);
impl SceneTrees {
    pub(super) fn new(scene: &Mesh) -> Self {
        let mut groups: [Vec<Face>; 2] = Default::default();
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
            groups[group - 6].push(Face {
                p,
                color: Vec3::from_array([v.paint[0], v.paint[1], v.paint[2]]),
            });
        }
        let mut out = vec![[0.; 4]; SLOTS];
        for (id, group) in (6..=7).zip(&mut groups) {
            if !group.is_empty() {
                out[id][0] = out.len() as f32;
                node(&mut out, group);
            }
        }
        Self(out)
    }

    pub(super) fn with_vehicle(&self, model: Model, jet: &Mesh) -> Words {
        if model == Model::Map {
            assert!(jet.vertices.is_empty() && jet.indices.is_empty());
            return self.0.clone();
        }
        assert!(self.0[6][0] > 0. && self.0[7][0] > 0.);
        let mut groups: [Vec<Face>; SLOTS] = Default::default();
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
                if model.arc49() {
                    Vec3::new(0.096, 0.065, 0.032)
                } else {
                    Vec3::new(0.034, 0.096, 0.155)
                }
            } else {
                color.max(Vec3::ZERO).powf(1.78)
            };
            groups[group].push(Face { p, color });
        }
        // Three words per triangle. Median splits leave at least three
        // faces per leaf, except for a single tiny root.
        let faces = jet.indices.len() / 3;
        let mut out = Vec::with_capacity(self.0.len() + 3 * faces + 4 * (faces / 3) + 2 * SLOTS);
        out.extend_from_slice(&self.0);
        for (id, group) in groups.iter_mut().enumerate() {
            // Slots 1/2 hold tail halves or foreplanes and nozzles. Both jets have six
            // gear groups. The quad's spinning blades remain raster-only.
            let active = match id {
                0 => true,
                1 | 2 => matches!(model, Model::Jet { .. }),
                8..=13 => matches!(model, Model::Jet { .. }),
                _ => false,
            };
            assert_eq!(!group.is_empty(), active, "{model:?} BVH slot {id}");
            if active {
                out[id][0] = out.len() as f32;
                node(&mut out, group);
            }
        }
        out
    }
}

#[cfg(test)]
mod tests {
    use super::{Mesh, Model, SceneTrees, SLOTS};
    use crate::world::{self, Vertex};

    fn field() -> SceneTrees {
        let [cx, cz, ..] = sky_world::FIELD[0];
        let mut scene = Mesh::default();
        for (part, origin) in [
            (86., [0., 40., 0.]),
            (1., [cx - sky_world::PARALLEL[0] * 0.5, 30., cz]),
        ] {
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
        SceneTrees::new(&scene)
    }

    #[test]
    fn tail_slots_follow_the_selected_airframe() {
        let scene = field();
        let map = scene.with_vehicle(Model::Map, &Mesh::default());
        for (id, slot) in map[..SLOTS].iter().enumerate() {
            assert_eq!(slot[0] != 0., matches!(id, 6 | 7));
        }
        for &model in Model::available(false) {
            let proxy = match model {
                Model::Jet { arc49 } => world::aircraft_proxy_for(&world::outfit_for(arc49), arc49),
                Model::Quad => world::quad::model(),
                Model::Map => unreachable!(),
            };
            let words = scene.with_vehicle(model, &proxy);
            assert_eq!(&words[SLOTS..map.len()], &map[SLOTS..]);
            assert_eq!(&words[6..8], &map[6..8]);
            assert_eq!(words[0][0] as usize, map.len());
            let rigid = proxy.vertices.iter().any(|v| v.paint[3] >= world::RIGID);
            assert_eq!(rigid, model.arc49());
            for id in [1, 2] {
                assert_eq!(
                    words[id][0] == 0.,
                    model == Model::Quad,
                    "{model:?} tail {id}"
                );
            }
            for id in 8..=13 {
                assert_eq!(
                    words[id][0] == 0.,
                    model == Model::Quad,
                    "{model:?} gear {id}"
                );
            }
            // Each root escapes to the next active tree, or the buffer end.
            let mut end = SLOTS;
            for id in [6, 7, 0, 1, 2, 8, 9, 10, 11, 12, 13] {
                let root = words[id][0] as usize;
                if root != 0 {
                    assert_eq!(root, end);
                    end = words[root][3] as usize;
                    assert!(end > root && end <= words.len());
                }
            }
            assert_eq!(end, words.len());
        }
        assert_eq!(scene.with_vehicle(Model::Map, &Mesh::default()), map);
    }
}
