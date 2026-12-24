// CPU-only adaptation of glam and bytemuck for the frozen world code.
// Only exact part, paint.w, cut, glass_start, and index topology are asserted.
use std::ops::{Add, Mul, Neg, Range, Sub};
#[derive(Clone, Copy)]
pub(crate) struct Vec3 {
    x: f32,
    y: f32,
    z: f32,
}
const fn v(x: f32, y: f32, z: f32) -> Vec3 {
    Vec3 { x, y, z }
}
impl Vec3 {
    const X: Self = v(1., 0., 0.);
    const Y: Self = v(0., 1., 0.);
    const Z: Self = v(0., 0., 1.);
    const NEG_Z: Self = v(0., 0., -1.);
    fn new(x: f32, y: f32, z: f32) -> Self {
        v(x, y, z)
    }
    fn cross(self, r: Self) -> Self {
        v(
            self.y * r.z - self.z * r.y,
            self.z * r.x - self.x * r.z,
            self.x * r.y - self.y * r.x,
        )
    }
    fn normalize(self) -> Self {
        self * (self.x * self.x + self.y * self.y + self.z * self.z)
            .sqrt()
            .recip()
    }
    fn normalize_or_zero(self) -> Self {
        let n = self.normalize();
        if n.to_array().into_iter().all(f32::is_finite) {
            n
        } else {
            v(0., 0., 0.)
        }
    }
    fn lerp(self, b: Self, u: f32) -> Self {
        self + (b - self) * u
    }
    fn to_array(self) -> [f32; 3] {
        [self.x, self.y, self.z]
    }
}
impl Add for Vec3 {
    type Output = Self;
    fn add(self, b: Self) -> Self {
        v(self.x + b.x, self.y + b.y, self.z + b.z)
    }
}
impl Sub for Vec3 {
    type Output = Self;
    fn sub(self, b: Self) -> Self {
        v(self.x - b.x, self.y - b.y, self.z - b.z)
    }
}
impl Neg for Vec3 {
    type Output = Self;
    fn neg(self) -> Self {
        self * -1.
    }
}
impl Mul<f32> for Vec3 {
    type Output = Self;
    fn mul(self, b: f32) -> Self {
        v(self.x * b, self.y * b, self.z * b)
    }
}

struct Vertex {
    p: [f32; 3],
    n: [f32; 3],
    paint: [f32; 4],
    part: f32,
}
#[derive(Default)]
pub(crate) struct Mesh {
    vertices: Vec<Vertex>,
    indices: Vec<u32>,
    cut: u32,
    glass_start: u32,
}
mod bytemuck {
    use super::Vertex;
    pub fn pod_read_unaligned(bytes: &[u8]) -> Vertex {
        let f = |i: usize| f32::from_le_bytes(bytes[4 * i..4 * i + 4].try_into().unwrap());
        Vertex {
            p: [f(0), f(1), f(2)],
            n: [f(3), f(4), f(5)],
            paint: [f(6), f(7), f(8), f(9)],
            part: f(10),
        }
    }
}
fn load(name: &str) -> Mesh {
    let folder = std::path::PathBuf::from(std::env::var_os("F6_MESH").unwrap());
    decode(&std::fs::read(folder.join(format!("{name}.mesh"))).unwrap())
}
fn nozzle(mesh: &Mesh, indices: &[u32]) -> [usize; 3] {
    let mut counts = [0; 3];
    for tri in indices.chunks_exact(3) {
        let vertices = tri.iter().map(|&i| &mesh.vertices[i as usize]);
        if vertices.clone().all(|v| v.part == 9.) {
            counts[0] += 1;
            for (j, tag) in [(1, 9.), (2, 12.)] {
                if vertices.clone().all(|v| v.paint[3] == tag) {
                    counts[j] += 1;
                }
            }
        }
    }
    counts
}

#[test]
fn asset_switch() {
    use Aircraft::*;
    let mut facts = Vec::new();
    let mut plans = Vec::new();
    for (index, (model, lod, name)) in [
        (Arc07, Lod::Jet, "arc09"),
        (Arc49, Lod::Jet, "arc49"),
        (Quad, Lod::Quad, "Q4"),
        (Arc07, Lod::Mid, "arc09-lod1"),
        (Arc49, Lod::Mid, "arc49-lod1"),
    ]
    .into_iter()
    .enumerate()
    {
        let m = if model == Quad {
            quad::model()
        } else {
            load(name)
        };
        let mut f = frame(model, 1);
        f = f.with(
            320,
            if lod == Lod::Mid {
                37_f32.next_up()
            } else {
                37.
            },
        );
        f.body.lod = lod;
        f.body.slice.vertices.id = 100 + index as u64;
        f.body.slice.indices.id = 200 + index as u64;
        f.len = m.indices.len();
        f.glass_start = m.glass_start as usize;
        f.cut = m.cut as usize;
        f.body.index_count = if model == Quad { f.cut } else { f.glass_start };
        let raw: Vec<_> = m
            .vertices
            .iter()
            .map(|v| {
                assert!(v.p.iter().chain(&v.n).all(|v| v.is_finite()));
                (v.part, v.paint[3])
            })
            .collect();
        let class = certify(f.body, &m.indices, &raw).expect("full real draw range");
        assert!(f.body.index_count > 0 && f.body.index_count <= f.cut && f.cut <= f.len);
        println!(
            "{name} vertices={} indices={} cut={} certified={}",
            raw.len(),
            f.len,
            f.cut,
            f.body.index_count
        );
        if model == Quad {
            assert!(f.len > f.cut);
            assert!(m.indices[f.cut..].iter().all(|&i| raw[i as usize].0 == 21.));
            assert!(certify(
                RangeKey {
                    index_count: f.len,
                    ..f.body
                },
                &m.indices,
                &raw
            )
            .is_none());
        } else {
            let outfit = if model == Arc07 {
                outfit07()
            } else {
                load("arc49-outfit")
            };
            println!(
                "{name} triangles [part9, pure9, pure12] body={:?} gear={:?} outfit={:?}",
                nozzle(&m, &m.indices[..f.glass_start]),
                nozzle(&m, &m.indices[f.cut..]),
                nozzle(&outfit, &outfit.indices)
            );
        }
        // Keep the original immutable asset intact. Mutate only a local copy.
        let mut bad_idx = m.indices.clone();
        bad_idx[0] = raw.len() as u32;
        let mut replacement = f;
        replacement.body.slice.indices.revision += 1;
        assert!(certify(replacement.body, &bad_idx, &raw).is_none());
        assert!(issue(
            &verify_frame(Mode::On, &replacement).unwrap(),
            replacement.body,
            Some(class)
        )
        .is_none());
        let mut bad_v = raw.clone();
        bad_v[m.indices[0] as usize].1 = if model == Arc49 { 0. } else { 100. };
        replacement = f;
        replacement.body.slice.vertices.revision += 1;
        assert!(certify(replacement.body, &m.indices, &bad_v).is_none());
        assert!(issue(
            &verify_frame(Mode::On, &replacement).unwrap(),
            replacement.body,
            Some(class)
        )
        .is_none());
        facts.push(class);
        plans.push(f);
    }
    // Keep all submitted plans alive. Each frame has its own generation.
    let mut sequence = Vec::new();
    for (i, id) in [0, 1, 2, 0, 3, 4, 2, 3].into_iter().enumerate() {
        let geo = plans[id];
        let mut f = frame(geo.raster.model, 100 + i as u64);
        f = f.with(
            320,
            geo.globals.unwrap().decode(geo.generation).unwrap().eye_len,
        );
        f.body = RangeKey {
            key: f.raster,
            ..geo.body
        };
        f.glass_start = geo.glass_start;
        f.cut = geo.cut;
        f.len = geo.len;
        sequence.push((id, f));
    }
    let manifests: Vec<_> = sequence
        .iter()
        .map(|(_, f)| [paint_draw(PaintPass::Main, f.body, 23)])
        .collect();
    for ((_, f), manifest) in sequence.iter_mut().zip(&manifests) {
        if f.raster.model == Arc49 {
            let k = paint(f.generation);
            let mut audit = PaintAudit::new(Some(k), manifest);
            audit.record(paint_draw(PaintPass::Main, f.body, 23), Some(k));
            f.paint12 = audit.seal();
        }
    }
    let verified: Vec<_> = sequence
        .iter()
        .map(|(_, f)| verify_frame(Mode::On, f).unwrap())
        .collect();
    let mut previous = Vec::new();
    let mut previous_routes: Vec<Route> = Vec::new();
    for ((id, f), vf) in sequence.iter().zip(&verified) {
        let (draw, profile) = match f.raster.model {
            Arc07 => (Draw::Body, Profile::Arc07Skin),
            Arc49 => (Draw::Body, Profile::Arc49Skin),
            Quad => (Draw::QuadBody, Profile::QuadBody),
        };
        let token = issue(vf, f.body, Some(facts[*id])).unwrap();
        for saved in &previous_routes {
            assert_eq!(
                saved.lookup(vf, approval(Mode::On, f.generation), draw, f.body, f),
                Err(Replan)
            );
        }
        let saved = route(vf, draw, f.body, Some(token));
        assert_eq!(
            saved.lookup(vf, approval(Mode::On, f.generation), draw, f.body, f),
            Ok(Lookup::ProfileAir {
                uint_at_index_zero: profile as u32
            })
        );
        previous_routes.push(saved);
        for old in &previous {
            assert_eq!(resolved(vf, draw, f.body, Some(*old)), Choice::Original);
        }
        for (i, fact) in facts.iter().enumerate() {
            assert_eq!(issue(vf, f.body, Some(*fact)).is_some(), i == *id);
        }
        assert_eq!(
            resolved(vf, draw, f.body, Some(token)),
            Choice::Specialize(profile)
        );
        for excluded in [
            Draw::Shadow,
            Draw::Mirror,
            Draw::Gear,
            Draw::Cockpit,
            Draw::Rotor,
            Draw::Outfit,
        ] {
            assert_eq!(
                resolved(vf, excluded, f.body, Some(token)),
                Choice::Original
            );
        }
        println!(
            "generation {} {:?} {:?} {:?} rejected {} earlier permits and routes",
            f.generation,
            f.raster.model,
            f.body.lod,
            profile,
            previous.len()
        );
        previous.push(token);
    }
    assert_eq!(previous.len(), 8);
    // Additional policy matrix. These are independent routing inputs, not
    // evidence that all corresponding device passes are drawn.
    let mut cases = 0;
    for (period, w) in [
        ("day", 1.),
        ("dusk", 0.24),
        ("afterglow", 0.),
        ("night", 0.),
    ] {
        for (id, f) in &sequence {
            for (view, shock) in [("main", false), ("main", true), ("mirror", false)] {
                let mut s = frame(f.raster.model, 200 + cases as u64);
                s = s.with(
                    320,
                    f.globals.unwrap().decode(f.generation).unwrap().eye_len,
                );
                s.body = RangeKey {
                    key: s.raster,
                    ..f.body
                };
                s.glass_start = f.glass_start;
                s.cut = f.cut;
                s.len = f.len;
                s = s.with(364, w);
                let draw = if s.session_quad {
                    Draw::QuadBody
                } else {
                    Draw::Body
                };
                s = s.with(348, if view == "mirror" { 1. } else { 0. });
                s = s.with(640, if shock { 0.007_f32.next_up() } else { 0.007 });
                let pass = match (view, shock) {
                    ("mirror", _) => PaintPass::Mirror,
                    (_, true) => PaintPass::Shock,
                    _ => PaintPass::Main,
                };
                let planned = [paint_draw(pass, s.body, 17)];
                if s.raster.model == Arc49 {
                    let k = paint(s.generation);
                    let mut audit = PaintAudit::new(Some(k), &planned);
                    audit.record(paint_draw(pass, s.body, 17), Some(k));
                    s.paint12 = audit.seal();
                }
                let plan = verify_frame(Mode::On, &s).unwrap();
                let token = issue(&plan, s.body, Some(facts[*id])).unwrap();
                let expected = match (view, shock, s.raster.model) {
                    ("mirror", _, _) => Choice::Original,
                    (_, _, Quad) => Choice::Specialize(Profile::QuadBody),
                    (_, true, _) => Choice::Original,
                    (_, _, Arc07) => Choice::Specialize(Profile::Arc07Skin),
                    (_, _, Arc49) => Choice::Specialize(Profile::Arc49Skin),
                };
                let entry = if view == "mirror" {
                    "original proxy"
                } else if shock && !s.session_quad {
                    "skin_fs"
                } else {
                    "air_fs"
                };
                let role = if view == "mirror" { Draw::Mirror } else { draw };
                assert_eq!(resolved(&plan, role, s.body, Some(token)), expected);
                assert_eq!(s.raster.generation, s.generation);
                println!(
                    "matrix {period} {view} gen={} model={:?} entry={entry} route={expected:?}",
                    s.generation, s.raster.model
                );
                cases += 1;
            }
        }
    }
    assert_eq!(cases, 96);
}
