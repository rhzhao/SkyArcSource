//! The reference starts from authored boxes every time. The candidate reads
//! exactly the positions, indices, face keys and transforms of one snapshot.
use super::proxy::{self, Aabb, Class, Mode, Object, Proxy, Source};

pub type V = [f64; 3];
fn add(a: V, b: V) -> V {
    std::array::from_fn(|k| a[k] + b[k])
}
fn sub(a: V, b: V) -> V {
    std::array::from_fn(|k| a[k] - b[k])
}
fn mul(a: V, t: f64) -> V {
    a.map(|x| x * t)
}
fn dot(a: V, b: V) -> f64 {
    a[0] * b[0] + a[1] * b[1] + a[2] * b[2]
}
fn cross([a, b, c]: V, [x, y, z]: V) -> V {
    [b * z - c * y, c * x - a * z, a * y - b * x]
}
pub fn unit(a: V) -> V {
    mul(a, dot(a, a).sqrt().recip())
}

pub const TOWER: u64 = 1;
pub const NEIGHBOUR: u64 = 2;
pub const DISTANT: u64 = 3;
pub const GLASS: u64 = 4;
pub const WATER: u64 = 5;
pub const DIFFUSE: u64 = 6;
pub const BACK: u64 = 7;
pub const CONTROL: u64 = 8;
pub const FAR_WALL: u64 = 9;
pub const FAR_GLASS: u64 = 10;
pub const EYE: V = [1.25, 32.25, 30.];

#[derive(Clone, Copy, Debug)]
pub struct Box3 {
    pub id: u64,
    pub bounds: Aabb,
    pub tint: f64,
}

pub fn blocks() -> [Box3; 10] {
    let block = |id, min, max, tint| Box3 {
        id,
        bounds: Aabb { min, max },
        tint,
    };
    [
        block(TOWER, [-5., 0., -5.], [5., 100., 5.], 0.82),
        block(NEIGHBOUR, [-34., 0., -23.], [-29., 5., -19.], 0.22),
        block(DISTANT, [227., 0., 497.], [233., 5., 503.], 0.23),
        block(GLASS, [-12., 0., 45.], [12., 55., 46.], 0.24),
        block(WATER, [-15., -1., 7.], [15., 0., 24.], 0.25),
        block(DIFFUSE, [-24., 8., -4.], [-22., 16., 4.], 0.26),
        block(BACK, [-12., 0., -44.], [12., 160., -40.], 0.31),
        block(CONTROL, [9000., 0., 9000.], [9010., 6., 9010.], 0.49),
        block(FAR_WALL, [248., 0., 497.], [250., 18., 503.], 0.45),
        block(FAR_GLASS, [224., 0., 4400.], [236., 20., 4401.], 0.39),
    ]
}

#[derive(Default)]
pub struct Mesh {
    positions: Vec<[f32; 3]>,
    indices: Vec<u32>,
    faces: Vec<u32>,
}
impl Mesh {
    pub fn source(&self) -> Source<'_> {
        Source {
            positions: &self.positions,
            indices: &self.indices,
            materials: Some(&self.faces),
            locked: &[],
        }
    }
}

impl Box3 {
    pub fn object(self) -> Object {
        Object {
            id: self.id,
            bounds: self.bounds,
            class: if self.id == WATER {
                Class::Terrain
            } else {
                Class::Building
            },
            reflective: matches!(self.id, GLASS | WATER | FAR_GLASS),
            local_space: true,
            seam_group: None,
        }
    }

    // Four triangles per face before simplification. The per-primitive
    // material key identifies the face. Albedo is in the instance hit table.
    pub fn mesh(self) -> Mesh {
        let mut m = Mesh::default();
        let size: [f32; 3] = std::array::from_fn(|k| self.bounds.max[k] - self.bounds.min[k]);
        for face in 0..6 {
            let axis = face / 2;
            let (mut a, mut b) = ((axis + 1) % 3, (axis + 2) % 3);
            if face % 2 == 0 {
                std::mem::swap(&mut a, &mut b);
            }
            let first = m.positions.len() as u32;
            for (x, y) in [(0., 0.), (1., 0.), (1., 1.), (0., 1.), (0.5, 0.5)] {
                let mut p = [0.; 3];
                p[axis] = (face % 2) as f32 * size[axis];
                p[a] = size[a] * x;
                p[b] = size[b] * y;
                m.positions.push(p);
            }
            for i in 0..4 {
                m.indices
                    .extend([first + i, first + (i + 1) % 4, first + 4]);
                m.faces.push(face as u32 + 1);
            }
        }
        m
    }
    pub fn build(self) -> Proxy {
        let p = proxy::build(&self.mesh().source(), Mode::Exact).unwrap();
        assert_eq!(p.source_triangles, 24);
        assert_eq!(p.indices.len(), 12 * 3);
        p
    }
}

#[derive(Clone, Copy, Debug)]
pub struct Hit {
    pub id: u64,
    pub primitive: usize,
    pub face: u32,
    pub distance: f64,
    pub value: f64,
    normal: V,
}

impl Hit {
    pub fn constant(id: u64, value: f64) -> Self {
        Hit {
            id,
            primitive: 0,
            face: 0,
            distance: 0.,
            value,
            normal: [0.; 3],
        }
    }
    pub fn agrees(self, other: Self) -> bool {
        // Primitive numbering changes on exact re-triangulation. Compare the
        // resolved instance/face, normal, metric distance and shaded value.
        self.id == other.id
            && self.face == other.face
            && (self.distance - other.distance).abs() < 1e-6
            && (self.value - other.value).abs() < 1e-9
            && sub(self.normal, other.normal)
                .iter()
                .all(|d| d.abs() < 1e-9)
    }
}

struct Triangle {
    points: [V; 3],
    hit: Hit,
}

#[derive(Default)]
pub struct Scene(Vec<Triangle>);
impl Scene {
    pub fn append(&mut self, block: Box3, proxy: Option<&Proxy>) {
        let original = block.mesh();
        let (p, i, m) = if let Some(mesh) = proxy {
            assert_eq!(mesh.source_hash, proxy::source_hash(&original.source()));
            (&mesh.positions, &mesh.indices, &mesh.materials)
        } else {
            (&original.positions, &original.indices, &original.faces)
        };
        assert_eq!(i.len(), m.len() * 3);
        let origin = block.bounds.min.map(f64::from);
        for (primitive, tri) in i.chunks_exact(3).enumerate() {
            let points =
                [tri[0], tri[1], tri[2]].map(|k| add(origin, p[k as usize].map(f64::from)));
            let [a, b, c] = points;
            let normal = unit(cross(sub(b, a), sub(c, a)));
            let hit = Hit {
                id: block.id,
                face: m[primitive],
                primitive,
                normal,
                value: block.tint,
                distance: 0.,
            };
            self.0.push(Triangle { points, hit });
        }
    }

    // Single-pixel orthographic projection at EYE.xy along -Z. This path
    // deliberately does not call the ray/triangle code.
    pub fn raster(&self) -> Hit {
        let edge = |a: V, b: V, x: V| (b[0] - a[0]) * (x[1] - a[1]) - (b[1] - a[1]) * (x[0] - a[0]);
        self.0
            .iter()
            .filter_map(|tri| {
                let [a, b, c] = tri.points;
                let area = edge(a, b, c);
                if area.abs() < 1e-10 {
                    return None;
                }
                let u = edge(b, c, EYE) / area;
                let v = edge(c, a, EYE) / area;
                let w = 1. - u - v;
                let distance = EYE[2] - (u * a[2] + v * b[2] + w * c[2]);
                (u.min(v).min(w) >= -1e-10 && distance > 0.).then_some(Hit {
                    distance,
                    ..tri.hit
                })
            })
            .min_by(|a, b| a.distance.total_cmp(&b.distance))
            .expect("background missing")
    }

    // Double-sided Möller–Trumbore with normalized world directions and a
    // positive ray minimum. No box intersection or dependency hints.
    pub fn ray(&self, start: V, direction: V, limit: f64) -> Option<Hit> {
        let d = unit(direction);
        self.0
            .iter()
            .filter_map(|tri| {
                let [a, b, c] = tri.points;
                let (e, f, t) = (sub(b, a), sub(c, a), sub(start, a));
                let p = cross(d, f);
                let det = dot(e, p);
                if det.abs() < 1e-12 {
                    return None;
                }
                let u = dot(t, p) / det;
                let q = cross(t, e);
                let v = dot(d, q) / det;
                let distance = dot(f, q) / det;
                (u.min(v).min(1. - u - v) >= -1e-10 && distance > 1e-6 && distance <= limit)
                    .then_some(Hit {
                        distance,
                        ..tri.hit
                    })
            })
            .min_by(|a, b| a.distance.total_cmp(&b.distance))
    }

    pub fn primary(&self) -> Hit {
        self.ray(EYE, [0., 0., -1.], 1000.).unwrap()
    }

    pub fn shadow(&self, receiver: u64, sun: V) -> Hit {
        if sun[1] <= 0. {
            return Hit::constant(0, -1.);
        } // no direct light, no ray
        let p = match receiver {
            NEIGHBOUR => [-31.5, 5., -21.],
            DISTANT => [230., 5., 500.],
            CONTROL => [9005., 6., 9005.],
            _ => unreachable!(),
        };
        match self.ray(p, sun, 1500.) {
            None => Hit::constant(0, 1.),
            Some(h) => Hit { value: 0., ..h },
        }
    }

    // An analytic diffuse sample at the actual secondary hit. Geometry,
    // material, direct visibility and the sky term are separately observable.
    fn radiance(&self, start: V, d: V, sun: V, limit: f64) -> Hit {
        let Some(h) = self.ray(start, d, limit) else {
            return Hit::constant(0, 0.);
        };
        let p = add(start, mul(unit(d), h.distance));
        let ndl = dot(h.normal, sun);
        let direct = if sun[1] > 0. && ndl > 0. && self.ray(p, sun, 1500.).is_none() {
            ndl
        } else {
            0.
        };
        let sky = 0.05 + 0.15 * sun[1].max(0.);
        Hit {
            value: h.value * (sky + direct),
            ..h
        }
    }

    pub fn mirror(&self, receiver: u64, sun: V, limit: f64) -> Hit {
        let (eye, target) = match receiver {
            GLASS => (EYE, [1.25, 32.25, 45.]),
            WATER => (EYE, [1.25, 0., 15.]),
            // A separate off-camera probe. Its mirror is >4 km from the
            // tower but within 4 km of the roof in the tower's long shadow.
            FAR_GLASS => ([230., 11. + 600. / 3900., 4300.], [230., 11., 4400.]),
            _ => unreachable!(),
        };
        let d = unit(sub(target, eye));
        let m = self.ray(eye, d, 200.).unwrap();
        assert_eq!(m.id, receiver);
        let start = add(eye, mul(d, m.distance));
        let reflected = sub(d, mul(m.normal, 2. * dot(d, m.normal)));
        self.radiance(start, reflected, sun, limit)
    }

    pub fn indirect(&self, receiver: u64, sun: V, limit: f64) -> Hit {
        let (p, d) = match receiver {
            DIFFUSE => ([-22., 12., 1.], [1., 0., 0.]),
            // One bounce from the distant roof. The roof stays put, but
            // its irradiance changes as the long shadow moves off it.
            FAR_WALL => ([248., 12., 500.], [-18., -7., 0.]),
            _ => unreachable!(),
        };
        let h = self.radiance(p, d, sun, limit);
        Hit {
            value: h.value / (1. + (h.distance / 20.).powi(2)),
            ..h
        }
    }

    pub fn texture(&self, id: u64) -> Hit {
        Hit::constant(
            id,
            self.0
                .iter()
                .find(|tri| tri.hit.id == id)
                .unwrap()
                .hit
                .value,
        )
    }
}
