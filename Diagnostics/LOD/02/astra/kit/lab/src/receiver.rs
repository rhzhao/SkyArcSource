//! Offline daylight profile, 1536x1081, vertical FOV 39°, tau=1.
//! Detect repeated sunward intersections with the receiver's L0 skin.
//! Rebuild if the sun, ray offsets, page or quality profile changes.
use crate::page::Input;
use sky_lod::{
    dag::Dag,
    simplify::Tri,
    vec::{on_triangle, V3},
};

pub fn protect(d: &mut Dag, page: &Input) {
    let sun = V3(0.63, 0.92, 0.42);
    let sun = sun * (1. / sun.len());
    let points = |t: Tri| t.v.map(|i| V3::of(page.positions[i as usize]));
    let face = |t: Tri| {
        if (t.face as usize) < page.faces.len() {
            t.face
        } else {
            d.base[t.face as usize - page.faces.len()]
        }
    };
    let mut adj = vec![Vec::new(); page.positions.len()];
    for c in d.clusters.iter().filter(|c| c.level == 0) {
        for &t in d.triangles(c) {
            if page.faces[t.face as usize].fixed {
                continue;
            }
            let [a, b, c] = points(t);
            let n = (b - a).cross(c - a);
            // Cross product length is twice the area. Ignore trim below 4 m².
            if n.len2() >= 64. && n.1.abs() < 0.01 * n.len() && n.dot(sun) > 0. {
                for v in t.v {
                    adj[v as usize].push(t);
                }
            }
        }
    }
    let risk = |t: Tri| {
        let [x, y, z] = points(t);
        let n = (y - x).cross(z - x);
        if n.len2() < 64. || n.1.abs() > 0.25 * n.len() {
            return false;
        }
        t.v.iter().flat_map(|&v| &adj[v as usize]).any(|&old| {
            if old.face != face(t) {
                return false;
            }
            let [a, b, c] = points(old);
            let u = (b - a).cross(c - a);
            let u = u * (1. / u.len());
            if u.dot(n) < 0.96 * n.len() {
                return false;
            }
            let depth = [x, y, z]
                .into_iter()
                .map(|p| (a - p).dot(u))
                .fold(0f64, f64::max);
            if !(0.02..=1.).contains(&depth) {
                return false;
            }
            const SAMPLES: [(f64, f64); 7] = [
                (1. / 3., 1. / 3.),
                (0.8, 0.1),
                (0.1, 0.8),
                (0.1, 0.1),
                (0.45, 0.45),
                (0.45, 0.1),
                (0.1, 0.45),
            ];
            SAMPLES.iter().any(|&(s, v)| {
                let q = x * s + y * v + z * (1. - s - v) + V3(0., 0.12, 0.);
                let ray = (a - q).dot(u) / sun.dot(u);
                let hit = q + sun * ray;
                ray >= 0.58 && (hit - on_triangle(hit, a, b, c)).len() < 0.001
            })
        })
    };
    // Refine a whole group only for repeated failures. Keep changing cuts
    // coherent by propagating the price through the original DAG in order.
    let mut counts = vec![0usize; d.groups as usize];
    for c in d.clusters.iter().filter(|c| c.level != 0) {
        counts[c.down as usize] += d.triangles(c).iter().filter(|&&t| risk(t)).count();
    }
    // 2.2 m * 1526 px focal length exceeds the 3250 m shadow range.
    let mut floor: Vec<f32> = counts
        .iter()
        .map(|&n| if n >= 8 { 2.2 } else { 0. })
        .collect();
    for c in &mut d.clusters {
        if c.down == u32::MAX {
            continue;
        }
        c.error = c.error.max(floor[c.down as usize]);
        if c.up != u32::MAX && c.parent_error <= c.error {
            let p = &mut floor[c.up as usize];
            *p = p.max(c.error + 0.001);
        }
    }
    for c in &mut d.clusters {
        if c.up != u32::MAX {
            c.parent_error = c.parent_error.max(floor[c.up as usize]);
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use sky_lod::{dag::Cluster, simplify::Face};

    #[test]
    fn repeated_inward_folds_refine_the_whole_chain() {
        let run = |z, count| {
            let page = Input {
                positions: vec![[0., 0., 0.], [8., 0., 0.], [0., 8., 0.], [0., 8., z]],
                corners: vec![],
                face: vec![],
                sample: vec![],
                faces: vec![Face {
                    rgb: [0.3; 3],
                    material: 0,
                    normal: [0; 3],
                    gloss: false,
                    fixed: false,
                }],
            };
            let mut d = Dag {
                groups: 2,
                ..Dag::default()
            };
            d.tris.push(Tri {
                v: [0, 1, 2],
                face: 0,
            });
            d.tris.extend(vec![
                Tri {
                    v: [0, 1, 3],
                    face: 0
                };
                count
            ]);
            let cluster = |level, down, up, first, count, error, parent_error| Cluster {
                level,
                down,
                up,
                first,
                count,
                error,
                parent_error,
                ..Cluster::default()
            };
            d.clusters = vec![
                cluster(0, u32::MAX, 0, 0, 1, 0., 0.6),
                cluster(1, 0, 1, 1, count as u32, 0.6, 1.),
                cluster(2, 1, u32::MAX, 0, 1, 1., f32::INFINITY),
            ];
            protect(&mut d, &page);
            d.check().unwrap();
            d.clusters[1].error
        };
        assert_eq!(run(-0.6, 8), 2.2);
        assert_eq!(run(-0.6, 7), 0.6);
        assert_eq!(run(0.6, 8), 0.6);
    }
}
