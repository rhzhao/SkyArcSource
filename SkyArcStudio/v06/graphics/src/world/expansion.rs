//! Deterministic plots from the Atlas editor. One batch per culling cell.
use super::{Mesh, Vec3, Vertex};
use sky_world::plan::Plot;

type Finish = [f32; 4];
const IVORY: Finish = [0.82, 0.8, 0.72, 33.];
const SAND: Finish = [0.64, 0.584, 0.46, 0.];
const SLATE: Finish = [0.117, 0.135, 0.15, 6.];
const BRONZE: Finish = [0.086, 0.063, 0.048, 0.];
const GLASS: Finish = [0.062, 0.119, 0.158, 32.];
const VENT: Finish = [0.28, 0.315, 0.309, 14.];
const CLOSE: f32 = 3.51;
const SHELL: f32 = 3.52;

// Dense multi-pane facades use shared corners and the survey's flat-normal
// marker. This preserves the flat glass shader without 24 vertices per box.
const FACET: [f32; 3] = [0.6, -0.8, 0.];
pub(super) fn trim(m: &mut Mesh, center: Vec3, size: Vec3, paint: Finish) {
    let base = m.vertices.len() as u32;
    for i in 0..8 {
        let sign = |bit| if i & bit != 0 { 0.5 } else { -0.5 };
        let p = center + size * Vec3::new(sign(1), sign(2), sign(4));
        m.vertices.push(Vertex {
            p: p.to_array(),
            n: FACET,
            paint,
            part: CLOSE,
        });
    }
    // Small trims are flush mounted. Close visible soffits on projections.
    for [a, b, c, d] in [
        [0, 4, 6, 2],
        [1, 3, 7, 5],
        [2, 6, 7, 3],
        [0, 2, 3, 1],
        [4, 5, 7, 6],
    ] {
        m.indices.extend([a, b, c, a, c, d].map(|n| base + n));
    }
    if size.z > 1. && size.y < 0.4 {
        m.indices.extend([0, 1, 5, 0, 5, 4].map(|n| base + n));
    }
}

fn triangle(m: &mut Mesh, p: [Vec3; 3], paint: Finish) {
    let base = m.vertices.len() as u32;
    let n = (p[1] - p[0]).cross(p[2] - p[0]).normalize().to_array();
    m.vertices.extend(p.map(|v| Vertex {
        p: v.to_array(),
        n,
        paint,
        part: SHELL,
    }));
    m.indices.extend([base, base + 1, base + 2]);
}

fn panel(m: &mut Mesh, p: Vec3, x: Vec3, y: Vec3, paint: Finish) {
    m.face([p - x - y, p + x - y, p + x + y, p - x + y], paint, CLOSE);
}

// Horizontal span and outward normal rotate together, so doors can look
// towards the nearest local lane without changing the footprint or roof yaw.
fn street_side(position: Vec3, deep: Vec3) -> f32 {
    let mut d = 180.0f32.powi(2);
    let mut facing = 1.;
    for path in sky_world::plan::lanes() {
        for seg in path.windows(2) {
            let point = |[x, z]: [f32; 2]| Vec3::new(x, 0., z);
            let from = point(seg[0]) - position;
            let line = point(seg[1]) - point(seg[0]);
            let v = from + line * (-from.dot(line) / line.length_squared()).clamp(0., 1.);
            if v.length_squared() < d {
                d = v.length_squared();
                facing = if v.dot(deep) < 0. { -1. } else { 1. };
            }
        }
    }
    facing
}

#[derive(Clone, Copy)]
struct House {
    plot: Plot,
    floor: Vec3,
    pitch: f32,
    variation: usize,
    finish: Finish,
}

impl House {
    fn pitched(self, m: &mut Mesh, eave: Vec3) {
        let w = self.plot.width;
        let d = self.plot.depth;
        let half = w * 0.5 + 0.46;
        let ends = match self.variation % 4 {
            0 => [0., 0.],
            1 => [0.23, 0.23],
            2 => [0., 0.27],
            _ => [0.145, 0.145],
        };
        let rise = d * [0.24, 0.18, 0.29, 0.22][self.variation % 4];
        let tile = [
            [0.109, 0.14, 0.145, 45.],
            [0.26, 0.103, 0.054, 12.],
            [0.225, 0.25, 0.27, 45.],
            [0.069, 0.076, 0.091, 45.],
        ][self.variation / 4];
        let ridge = ends.map(|inset| half - w * inset);
        let deep = d * 0.5 + 0.46;
        let apex = eave + Vec3::Y * rise;
        for (i, s) in [-1., 1.].into_iter().enumerate() {
            let x = Vec3::X * half * s;
            let z = Vec3::Z * deep * s;
            let a = eave + x + z;
            let crest = apex + Vec3::X * ridge[i] * s;
            m.face(
                [a, crest, apex - Vec3::X * ridge[1 - i] * s, eave - x + z],
                tile,
                SHELL,
            );
            triangle(
                m,
                [a, eave + x - z, crest],
                if ends[i] == 0. { self.finish } else { tile },
            );
            trim(
                m,
                eave + z - Vec3::Y * 0.086,
                Vec3::new(half * 2., 0.17, 0.16),
                SLATE,
            );
        }
        trim(
            m,
            apex + Vec3::X * (ridge[1] - ridge[0]) * 0.5,
            Vec3::new(ridge[0] + ridge[1], 0.16, 0.235),
            tile,
        );
        // Profiled flashing and glazed openings follow the exact roof plane.
        let run = Vec3::new(0., rise, -deep);
        let lift = Vec3::new(0., deep, rise).normalize();
        let module = self.variation & 1 == 1;
        let count = if module { 4 } else { 2 };
        let width = w * if module { 0.069 } else { 0.075 };
        for i in 0..count {
            let offset = (i as f32 - (count - 1) as f32 * 0.5)
                * if module { width * 2. + 0.115 } else { w * 0.34 };
            let p = eave + Vec3::new(offset, 0., deep) + run * 0.49 + lift * 0.075;
            let x = Vec3::X * width;
            let y = run * if module { 0.216 } else { 0.139 };
            panel(m, p, x, y, SLATE);
            panel(
                m,
                p + lift * 0.062,
                x * 0.90,
                y * 0.92,
                if module {
                    [0.024, 0.055, 0.125, 32.]
                } else {
                    GLASS
                },
            );
        }
        let chimney = apex + Vec3::new(-w * 0.153, -rise * 0.21, -deep * 0.43);
        trim(
            m,
            chimney,
            Vec3::new(0.95, rise * 0.88 + 0.8, 0.69),
            [0.34, 0.193, 0.12, 0.],
        );
        trim(
            m,
            chimney + Vec3::Y * (rise * 0.44 + 0.46),
            Vec3::new(1.14, 0.14, 0.88),
            SLATE,
        );
    }
    fn flat(self, m: &mut Mesh, eave: Vec3) {
        let (w, d) = (self.plot.width, self.plot.depth);
        for s in [-1., 1.] {
            trim(
                m,
                eave + Vec3::new(0., 0.25, s * d * 0.5),
                Vec3::new(w + 0.32, 0.50, 0.32),
                SAND,
            );
            trim(
                m,
                eave + Vec3::new(s * w * 0.5, 0.25, 0.),
                Vec3::new(0.32, 0.50, d - 0.32),
                SAND,
            );
        }
        let side = if self.variation & 1 == 0 { -1. } else { 1. };
        let housing = eave + Vec3::new(side * w * 0.262, 0., -d * 0.245);
        trim(
            m,
            housing + Vec3::Y * 0.92,
            Vec3::new(w * 0.26, 1.84, d * 0.246),
            self.finish,
        );
        trim(
            m,
            housing + Vec3::Y * 1.92,
            Vec3::new(w * 0.26 + 0.27, 0.16, d * 0.246 + 0.27),
            SLATE,
        );
        for s in [-1., 1.] {
            trim(
                m,
                eave + Vec3::new(-side * w * 0.25 + s * 1.10, 0.51, -d * 0.25),
                Vec3::new(1.80, 1.02, 1.94),
                VENT,
            );
        }
        trim(
            m,
            eave + Vec3::new(0., 0.162, -d * 0.25),
            Vec3::new(w * 0.51, 0.32, 0.46),
            SLATE,
        );
        // Northlight monitors on large warehouse roofs.
        let count = if self.plot.kind == 6 { 5 } else { 2 };
        for i in 0..count {
            let x = w * (0.70 * (i as f32 / (count - 1) as f32 - 0.5));
            let half = w * if count > 2 { 0.064 } else { 0.086 };
            let p = eave + Vec3::new(x, 0.18, d * 0.185);
            trim(m, p, Vec3::new(2. * half, 0.36, d * 0.288), SLATE);
            panel(
                m,
                p + Vec3::Y * 0.234,
                Vec3::X * (half - 0.11),
                -Vec3::Z * (d * 0.144 - 0.11),
                GLASS,
            );
        }
    }
    fn street_front(self, m: &mut Mesh, low: f32) {
        let (w, d) = (self.plot.width, self.plot.depth);
        let shop = self.plot.kind == 3;
        let industrial = self.plot.kind == 6;
        let residence = matches!(self.plot.kind, 0 | 1 | 4 | 7 | 8);
        let base = self.floor + Vec3::Z * (d * 0.5);
        let tinted = [
            [0.047, 0.093, 0.12, 32.],
            GLASS,
            [0.095, 0.118, 0.125, 32.],
            [0.065, 0.14, 0.137, 32.],
        ][self.variation % 4];
        let timber = self.finish[3] == 43. || self.finish[3] == 44.;
        let front = Vec3::Z * 0.091;
        let span = if residence { 1.36 } else { 2.48 };
        let door = self.pitch * 0.735;
        trim(
            m,
            base + front + Vec3::Y * (door * 0.5),
            Vec3::new(span + 0.31, door, 0.21),
            BRONZE,
        );
        panel(
            m,
            base + Vec3::new(0., door * 0.49, 0.26),
            Vec3::X * (span * 0.5),
            Vec3::Y * (door * 0.46),
            tinted,
        );
        trim(
            m,
            base + Vec3::new(0., 0.05 - (self.floor.y - low) * 0.5, 0.59),
            Vec3::new(span + 0.49, self.floor.y - low + 0.12, 1.14),
            SAND,
        );
        if shop {
            let canvas = [
                [0.067, 0.231, 0.205, 0.],
                [0.49, 0.127, 0.061, 0.],
                [0.085, 0.135, 0.218, 0.],
                SAND,
            ][self.variation / 4];
            let valance = base + Vec3::new(0., door + 0.12, 1.56);
            let up = Vec3::new(0., 0.46, -1.56);
            let edge = Vec3::X * (w * 0.465);
            let stripes = if self.variation & 1 == 0 { 13 } else { 1 };
            for i in 0..stripes {
                let a = valance - edge + edge * (2. * i as f32 / stripes as f32);
                let b = valance - edge + edge * (2. * (i + 1) as f32 / stripes as f32);
                let fabric = if i % 2 == 1 && stripes > 3 {
                    SAND
                } else {
                    canvas
                };
                m.face([a, b, b + up, a + up], fabric, CLOSE);
                m.face(
                    [a - Vec3::Y * 0.21, b - Vec3::Y * 0.21, b, a],
                    fabric,
                    CLOSE,
                );
            }
            trim(
                m,
                base + Vec3::new(0., door + 0.78, 0.11),
                Vec3::new(w * 0.928, 0.36, 0.22),
                canvas,
            );
            let bracket = base + Vec3::new(w * 0.475, door + 0.62, 0.93);
            trim(m, bracket, Vec3::new(0.094, 0.105, 1.86), BRONZE);
            trim(
                m,
                bracket + Vec3::new(0., -0.44, 0.90),
                Vec3::new(0.14, 0.81, 0.44),
                [0.56, 0.34, 0.17, 13.],
            );
        } else {
            let canopy = base + Vec3::new(0., door + 0.16, 0.71);
            trim(m, canopy, Vec3::new(span + 1.15, 0.19, 1.54), SLATE);
            for s in [-1., 1.] {
                trim(
                    m,
                    base + Vec3::new(
                        s * (span * 0.5 + 0.35),
                        (door + low - self.floor.y) * 0.5,
                        1.21,
                    ),
                    Vec3::new(0.135, door + self.floor.y - low + 0.18, 0.135),
                    BRONZE,
                );
            }
        }
        // A tall tower keeps the shader's procedural window grid. Only its
        // lobby, terrace and crown need independent close-range geometry.
        if self.plot.floors > 6 && !industrial {
            let y = base + Vec3::Y * (self.pitch + 0.28);
            trim(m, y + Vec3::Z * 0.72, Vec3::new(w * 0.93, 0.36, 1.48), SAND);
            for side in [-1., 1.] {
                panel(
                    m,
                    base + Vec3::new(side * w * 0.272, self.pitch * 0.5, 0.09),
                    Vec3::X * (0.164 * w),
                    Vec3::Y * (self.pitch * 0.424),
                    tinted,
                );
            }
            return;
        }
        if industrial {
            for s in [-1., 1.] {
                let p = base + Vec3::X * (s * w * 0.267);
                trim(
                    m,
                    p + Vec3::Y * 1.94,
                    Vec3::new(w * 0.228, 3.88, 0.176),
                    [0.215, 0.247, 0.279, 18.],
                );
                trim(
                    m,
                    p + Vec3::new(0., 4.145, 0.64),
                    Vec3::new(w * 0.24, 0.21, 1.34),
                    SAND,
                );
                for side in [-1., 1.] {
                    panel(
                        m,
                        self.floor + Vec3::new(s * w * 0.24, 4.91, side * (d * 0.5 + 0.08)),
                        Vec3::X * (0.217 * w * side),
                        Vec3::Y * 0.36,
                        tinted,
                    );
                }
            }
            return;
        }
        for floor in 0..self.plot.floors {
            let landing = base + Vec3::Y * (self.pitch * floor as f32);
            for direction in [-1., 1.] {
                let display = shop && floor == 0 && direction > 0.;
                let pane_height = if display {
                    door * 0.807
                } else {
                    self.pitch * 0.455
                };
                let width = w * if display { 0.295 } else { 0.195 };
                let y = if display {
                    door * 0.54
                } else {
                    self.pitch * 0.531
                };
                let height = self.floor + Vec3::Y * (self.pitch * floor as f32 + y);
                for s in [-1., 1.] {
                    let p = height + Vec3::new(s * w * 0.288, 0., direction * (d * 0.5 + 0.08));
                    let x = Vec3::X * (width * 0.5 * direction);
                    let up = Vec3::Y * (pane_height * 0.5);
                    if timber {
                        panel(
                            m,
                            p - front * (0.5 * direction),
                            x + Vec3::X * (0.11 * direction),
                            up + Vec3::Y * 0.113,
                            IVORY,
                        );
                        panel(
                            m,
                            p + front * (0.65 * direction) + up * 0.32,
                            x,
                            Vec3::Y * 0.039,
                            IVORY,
                        );
                    }
                    panel(m, p, x, up, tinted);
                    if direction > 0. {
                        panel(
                            m,
                            p + front,
                            Vec3::X * 0.048,
                            up,
                            if timber { IVORY } else { BRONZE },
                        );
                        trim(
                            m,
                            p - up - Vec3::Y * 0.062,
                            Vec3::new(width + 0.28, 0.124, 0.35),
                            SAND,
                        );
                    }
                    // The end walls carry one narrow opening per level.
                    let side = height + Vec3::new(s * (w * 0.5 + 0.067), 0., d * direction * 0.231);
                    if timber {
                        panel(
                            m,
                            side - Vec3::X * (s * 0.036),
                            -Vec3::Z * ((d * 0.086 + 0.11) * s),
                            Vec3::Y * (self.pitch * 0.19 + 0.11),
                            IVORY,
                        );
                    }
                    panel(
                        m,
                        side,
                        -Vec3::Z * (d * 0.086 * s),
                        Vec3::Y * (self.pitch * 0.19),
                        tinted,
                    );
                }
            }
            if floor == 0 {
                continue;
            }
            let balcony_width = (w * 0.299).min(5.75);
            trim(
                m,
                landing + Vec3::Z * 0.722,
                Vec3::new(balcony_width, 0.197, 1.52),
                SAND,
            );
            panel(
                m,
                landing + Vec3::new(0., 1.20, 0.085),
                Vec3::X * (balcony_width * 0.326),
                Vec3::Y * 1.08,
                tinted,
            );
            let rail = landing + Vec3::new(0., 1.102, 1.406);
            trim(m, rail, Vec3::new(balcony_width, 0.106, 0.127), BRONZE);
            let balustrade = if self.variation % 2 == 0 {
                GLASS
            } else {
                [0.356, 0.302, 0.235, 18.]
            };
            let mid = rail - Vec3::Y * 0.522;
            panel(
                m,
                mid,
                Vec3::X * (0.5 * balcony_width),
                Vec3::Y * 0.479,
                balustrade,
            );
            for s in [-1., 1.] {
                panel(
                    m,
                    mid + Vec3::new(s * balcony_width * 0.5, 0., -0.705),
                    Vec3::Z * (-s * 0.705),
                    Vec3::Y * 0.479,
                    balustrade,
                );
            }
        }
    }
}
impl Mesh {
    pub(super) fn expansion(&mut self) {
        self.local_streets();
        super::streets::place_plots(self);
    }
    fn local_streets(&mut self) {
        use glam::Vec2;
        for (i, path) in sky_world::plan::lanes().iter().enumerate() {
            let mut previous: Option<[Vec3; 4]> = None;
            let mut tangent = None;
            for (j, pair) in path.windows(2).enumerate() {
                let (a, b) = (Vec2::from_array(pair[0]), Vec2::from_array(pair[1]));
                let normal = (b - a).normalize().perp();
                let next = path
                    .get(j + 2)
                    .map_or(normal, |p| (Vec2::from_array(*p) - b).normalize().perp());
                let join = (normal + next).normalize();
                let start = tangent.unwrap_or(normal);
                let end = join / join.dot(normal).max(0.6);
                tangent = Some(end);
                let n = (a.distance(b) / 4.).ceil() as usize;
                for sample in 0..=n {
                    if j != 0 && sample == 0 {
                        continue;
                    }
                    let c = a.lerp(b, sample as f32 / n as f32);
                    let t = sample as f32 / n as f32;
                    let side = start.lerp(end, t);
                    let row = [4., 3.05, -3.05, -4.].map(|s| {
                        let v = c + side * s;
                        let h = super::bed(v.x, v.y) + 0.16 + (i % 4) as f32 * 0.028;
                        Vec3::new(v.x, h, v.y)
                    });
                    if let Some(old) = previous {
                        for k in 0..3 {
                            let color = if k == 1 {
                                [0.074, 0.087, 0.093, 0.]
                            } else {
                                [0.37, 0.33, 0.27, 0.]
                            };
                            self.face([old[k], row[k], row[k + 1], old[k + 1]], color, 3.5);
                        }
                    }
                    previous = Some(row);
                }
            }
        }
    }
    pub(super) fn planned_building(&mut self, o: Plot) {
        self.build_plot(o, false);
    }
    pub(super) fn build_plot(&mut self, o: Plot, street_aligned: bool) {
        let owner=if self.rebuilding{0}else{super::buildings::lookup("plot",o.x,o.z)};
        if super::buildings::edit(owner).is_some_and(|c|c.hidden()){return}
        let shells=self.shells.len();
        let first_index = self.indices.len();
        let (sn, cs) = o.yaw.sin_cos();
        let (w, d) = (o.width, o.depth);
        let axis = Vec3::new(cs, 0., sn);
        let deep = Vec3::new(-sn, 0., cs);
        let point = Vec3::new(o.x, 0., o.z);
        let mut floor = f32::NEG_INFINITY;
        let mut low = f32::INFINITY;
        let nx = (w / 6.).ceil().max(2.) as usize;
        let nz = (d / 6.).ceil().max(2.) as usize;
        for i in 0..=nx {
            for j in 0..=nz {
                let u = i as f32 / nx as f32 - 0.5;
                let v = j as f32 / nz as f32 - 0.5;
                let p = point + axis * (u * w) + deep * (v * d);
                let h = super::bed(p.x, p.z);
                if h < sky_world::water(p.x.into(), p.z.into()) as f32 + 0.75 {
                    return;
                }
                floor = floor.max(h);
                low = low.min(h);
            }
        }
        let start = self.vertices.len();
        let seed = (o.x.floor() as i32 as u32).wrapping_mul(0x85eb_ca6b)
            ^ (o.z.floor() as i32 as u32).wrapping_mul(0xc2b2_ae35);
        let variation = ((seed ^ (seed >> 16)) & 15) as usize;
        let walls = [
            [0.67, 0.46, 0.30, 0.],
            [0.54, 0.44, 0.32, 0.],
            [0.68, 0.62, 0.49, 0.],
            [0.44, 0.48, 0.44, 0.],
        ];
        let (mut finish, pitch) = match o.kind {
            0 => (walls[variation % 4], 3.15),
            1 => ([0.49, 0.56, 0.53, 2.], 3.15),
            2 => ([0.19, 0.29, 0.34, 1.], 3.95),
            3 => (
                [
                    [0.54, 0.28, 0.19, 4.],
                    [0.48, 0.42, 0.35, 4.],
                    [0.61, 0.53, 0.39, 4.],
                    [0.38, 0.43, 0.44, 4.],
                ][variation % 4],
                3.7,
            ),
            4 => ([0.71, 0.62, 0.47, 2.], 3.45),
            5 => ([0.64, 0.61, 0.57, 4.], 4.3),
            6 => ([0.30, 0.34, 0.36, 18.], 5.5),
            7 => ([0.49, 0.17, 0.11, 3.], 2.96),
            8 => ([0.36, 0.21, 0.12, 3.], 3.15),
            _ => return,
        };
        // Do not draw an unrelated second procedural window pattern behind
        // custom glass. On tall buildings the shader supplies the upper levels.
        if o.floors <= 6 && o.kind != 6 {
            finish[3] = 0.;
        } else if o.kind == 0 {
            finish[3] = 3.;
        }
        let timber = matches!(o.kind, 0 | 1 | 7 | 8) && o.floors <= 4;
        if timber {
            finish = [
                [0.287, 0.064, 0.044, 44.],
                [0.66, 0.61, 0.52, 43.],
                [0.122, 0.219, 0.174, 43.],
                [0.524, 0.315, 0.116, 44.],
                [0.11, 0.185, 0.218, 44.],
                [0.52, 0.482, 0.411, 43.],
                [0.34, 0.15, 0.075, 43.],
                [0.68, 0.67, 0.59, 44.],
            ][(seed >> 19) as usize % 8];
        }
        // The shop address, frontage and floor count remain unchanged.
        // On selected corner shops reserve the final storey for a turned loft.
        let loft = o.kind == 3
            && (2..=3).contains(&o.floors)
            && w.min(d) >= 9.
            && (variation % 3 == 0 || (o.x - 1226.33).hypot(o.z + 2130.14) < 0.1);
        let floors = o.floors - u32::from(loft);
        let h = pitch * floors as f32;
        let base = Vec3::Y * (floor + 0.24);
        let hillside = floor - low > 2.;
        let sign = if o.kind == 3 || street_aligned {
            1.
        } else if hillside {
            // Give the front door the shorter, uphill approach.
            let edge = deep * (0.5 * d);
            if super::bed(o.x + edge.x, o.z + edge.z) > super::bed(o.x - edge.x, o.z - edge.z) {
                1.
            } else {
                -1.
            }
        } else {
            street_side(point, deep)
        };
        let mut doorstep = low;
        if hillside {
            let terrain = |x: f32, z: f32| {
                let site = point + (axis * x + deep * z) * sign;
                super::bed(site.x, site.z)
            };
            doorstep = terrain(0., d * 0.5).min(floor);
            let deck = floor - 0.42;
            self.block(
                Vec3::Y * deck,
                Vec3::new(w + 0.82, 0.66, d + 0.82),
                SLATE,
                SHELL,
            );
            self.face(
                [
                    Vec3::new(-w * 0.5, deck, -d * 0.5),
                    Vec3::new(w * 0.5, deck, -d * 0.5),
                    Vec3::new(w * 0.5, deck, d * 0.5),
                    Vec3::new(-w * 0.5, deck, d * 0.5),
                ],
                SLATE,
                SHELL,
            );
            // A stepped plinth follows the bank independently in each cell.
            // The lower level sits back from the edge under a continuous deck.
            let stone = if variation % 2 == 0 {
                [0.25, 0.21, 0.17, 38.]
            } else {
                [0.29, 0.28, 0.24, 39.]
            };
            let (sw, sd) = (w - 1.3, d - 1.3);
            for i in 0..3 {
                for j in 0..3 {
                    let x = (i as f32 - 1.) * sw / 3.;
                    let z = (j as f32 - 1.) * sd / 3.;
                    let mut bottom = terrain(x, z);
                    for a in [-1., 1.] {
                        for b in [-1., 1.] {
                            bottom = bottom.min(terrain(x + a * sw / 6., z + b * sd / 6.));
                        }
                    }
                    let bottom = bottom.min(deck) - 0.72;
                    self.block(
                        Vec3::new(x, bottom, z),
                        Vec3::new(sw / 3., deck - bottom + 0.02, sd / 3.),
                        stone,
                        SHELL,
                    );
                }
            }
            // Narrow windows on exposed storeys only. Keep their planes
            // inside the drip edge, clear of the opaque plinth.
            for level in 0..(((deck - low) / 3.).ceil() as usize).min(10) {
                let y = deck - 1.42 - 3. * level as f32;
                for side in [-1., 1.] {
                    for j in -1..=1 {
                        let x = sw * j as f32 * 0.295;
                        let z = sd * j as f32 * 0.295;
                        if terrain(x, side * sd * 0.5) < y - 0.58 {
                            panel(
                                self,
                                Vec3::new(x, y, side * (sd * 0.5 + 0.042)),
                                Vec3::X * side * 0.89,
                                Vec3::Y * 0.44,
                                BRONZE,
                            );
                        }
                        if terrain(side * sw * 0.5, z) < y - 0.58 {
                            panel(
                                self,
                                Vec3::new(side * (sw * 0.5 + 0.042), y, z),
                                -Vec3::Z * side * 0.89,
                                Vec3::Y * 0.44,
                                BRONZE,
                            );
                        }
                    }
                }
                if level > 0 {
                    self.block(
                        Vec3::Y * (y + 1.25),
                        Vec3::new(sw + 0.28, 0.19, sd + 0.28),
                        SLATE,
                        SHELL,
                    );
                }
            }
            // Downhill balcony and planted corners.
            self.block(
                Vec3::new(0., deck, -d * 0.5 - 0.58),
                Vec3::new(w * 0.85, 0.66, 1.99),
                SLATE,
                SHELL,
            );
            for side in [-1., 1.] {
                self.block(
                    Vec3::new(side * w * 0.33, base.y, -d * 0.5 - 1.),
                    Vec3::new(w * 0.16, 0.64, 0.85),
                    stone,
                    SHELL,
                );
                self.block(
                    Vec3::new(side * w * 0.33, base.y + 0.62, -d * 0.5 - 1.),
                    Vec3::new(w * 0.145, 0.58, 0.78),
                    [0.054, 0.135, 0.042, 35.],
                    SHELL,
                );
            }
            for j in -2..=2 {
                trim(
                    self,
                    Vec3::new(j as f32 * w * 0.2, base.y + 0.54, -d * 0.5 - 1.46),
                    Vec3::new(0.095, 1.1, 0.095),
                    BRONZE,
                );
            }
            trim(
                self,
                Vec3::new(0., base.y + 1.09, -d * 0.5 - 1.46),
                Vec3::new(w * 0.84, 0.12, 0.13),
                SAND,
            );
        } else {
            self.block(
                Vec3::Y * (low - 0.65),
                Vec3::new(w + 0.5, floor - low + 0.89, d + 0.5),
                SLATE,
                SHELL,
            );
        }
        self.reflector(
            point + base + Vec3::Y * (h * 0.5),
            Vec3::new(w, h, d),
            axis,
            finish,
        );
        self.block(base, Vec3::new(w, h, d), finish, SHELL);
        if self.rebuilding && crate::studio::launch().is_none() && floors>6 {
            let tint=[0.065,0.114,0.162,32.];
            for level in 0..floors {
                let center=base+Vec3::Y*(pitch*(level as f32+0.55));
                for side in [-1.,1.] {
                    panel(self,center+Vec3::Z*(side*(d*0.5+0.05)),Vec3::X*(w*0.465),Vec3::Y*(pitch*0.295),tint);
                    panel(self,center+Vec3::X*(side*(w*0.5+0.05)),Vec3::Z*(d*0.465),Vec3::Y*(pitch*0.295),tint);
                }
            }
        }
        let top = base + Vec3::Y * h;
        self.block(top, Vec3::new(w + 0.86, 0.29, d + 0.86), SLATE, SHELL);
        let house = House {
            plot: Plot { floors, ..o },
            floor: base,
            pitch,
            variation,
            finish,
        };
        let eave = top + Vec3::Y * 0.29;
        if timber {
            for end in [-1., 1.] {
                for sign in [-1., 1.] {
                    trim(
                        self,
                        base + Vec3::new(
                            sign * (w * 0.5 - 0.046),
                            h * 0.5,
                            end * (d * 0.5 - 0.046),
                        ),
                        Vec3::new(0.225, h, 0.225),
                        IVORY,
                    );
                }
            }
        }
        if loft {
            // Rotate about the top-floor centre, then place the whole
            // assembly in the lot frame. Fit its roof, including eaves.
            let angle = (if seed & 1 == 0 { 1. } else { -1. })
                * (8. + (variation % 4) as f32 * 3.).to_radians();
            let (sin, cos) = angle.sin_cos();
            let u = Vec3::new(cos, 0., sin);
            let v = Vec3::new(-sin, 0., cos);
            let side = if variation & 2 == 0 { 1. } else { -1. };
            let off = Vec3::new(w * 0.093 * side, 0., -0.058 * d);
            let fit = ((w - 2. * off.x.abs() - 0.8) / (cos * w + sin.abs() * d))
                .min((d - 2. * off.z.abs() - 0.8) / (sin.abs() * w + cos * d));
            let size = Vec3::new(w * fit, pitch - 0.29, d * fit);
            let root = eave + off;
            let from = self.vertices.len();
            let tint = if variation & 4 == 0 {
                SAND
            } else {
                [0.21, 0.29, 0.28, 0.]
            };
            self.block(Vec3::ZERO, size, tint, SHELL);
            self.block(
                Vec3::Y * size.y,
                Vec3::new(size.x + 0.55, 0.27, size.z + 0.55),
                SLATE,
                SHELL,
            );
            for (x, z, width, depth, n) in [
                (Vec3::X, Vec3::Z, size.x, size.z, 4),
                (-Vec3::Z, Vec3::X, size.z, size.x, 2),
            ] {
                for sign in [-1., 1.] {
                    for j in 0..n {
                        let bay = width / n as f32;
                        let center = x * ((j as f32 + 0.5) * bay - width * 0.5)
                            + z * (sign * (depth * 0.5 + 0.04))
                            + Vec3::Y * 1.76;
                        panel(
                            self,
                            center,
                            x * sign * (bay * 0.386),
                            Vec3::Y * 1.09,
                            GLASS,
                        );
                        trim(
                            self,
                            center - Vec3::Y * 1.11,
                            x.abs() * (bay * 0.84) + z * 0.19 + Vec3::Y * 0.12,
                            SAND,
                        );
                    }
                }
            }
            for vert in &mut self.vertices[from..] {
                let rotate = |[x, y, z]: [f32; 3]| u * x + Vec3::Y * y + v * z;
                vert.p = (root + rotate(vert.p)).to_array();
                if vert.n != FACET {
                    vert.n = rotate(vert.n).to_array();
                }
            }
            for k in [-1., 1.] {
                trim(
                    self,
                    eave + Vec3::new(k * w * 0.49, 0.31, 0.),
                    Vec3::new(0.16, 0.62, d),
                    SAND,
                );
                trim(
                    self,
                    eave + Vec3::new(0., 0.31, k * d * 0.49),
                    Vec3::new(w, 0.62, 0.16),
                    SAND,
                );
            }
            let world = |p: Vec3| sign * (axis * p.x + deep * p.z) + Vec3::Y * p.y;
            self.reflector(
                point + world(root + Vec3::Y * (size.y * 0.5)),
                size,
                world(u),
                tint,
            );
        } else if matches!(o.kind, 0 | 7 | 8) && !(timber && o.floors >= 3 && variation % 3 == 0) {
            house.pitched(self, eave)
        } else {
            house.flat(self, eave)
        }
        if matches!(o.kind, 0 | 1 | 4 | 7 | 8) {
            self.entries
                .push(super::streets::Entry::new(point, axis * sign, w, d, "plan"));
        }
        if o.kind == 3 {
            self.shops
                .push(super::streets::Entry::new(point, axis * sign, w, d, "shop"));
        }
        house.street_front(self, doorstep);
        for v in &mut self.vertices[start..] {
            let transform =
                |[a, b, c]: [f32; 3]| axis * (sign * a) + Vec3::Y * b + deep * (sign * c);
            v.p = (point + transform(v.p)).to_array();
            if v.n != FACET {
                v.n = transform(v.n).to_array();
            }
            if (matches!(o.kind, 0 | 1 | 4 | 7 | 8) || h > 44.)
                && (v.paint[3] == 32. || (1.0..=5.0).contains(&v.paint[3])) {
                v.paint[3] += super::district::ORDINARY;
            }
            if h > 44. && v.part == SHELL {
                v.part = 3.53;
            }
        }
        self.mark(start,owner);self.adjust_shells(shells,owner);
        if o.kind==3 {if let Some(c)=super::buildings::edit(owner){self.shops.last_mut().unwrap().adjust(c);}}
        else if matches!(o.kind,0|1|4|7|8){self.adjust_entry(owner);}
        self.day_site(first_index, "plot", point + base, o.kind);
    }
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn south_sites_are_buildable() {
        let mut m = Mesh::default();
        m.local_streets();
        for v in &m.vertices {
            assert!(v.p[1] > 0. && v.n[1] > 0., "road {:?} {:?}", v.p, v.n);
        }
        for p in sky_world::plan::plots() {
            let start = m.vertices.len();
            m.planned_building(p);
            assert!(
                m.vertices.len() > start && !sky_world::plan::on_lane(p.x, p.z),
                "{p:?}"
            );
        }
    }
    #[test]
    fn assets_for_all_zoning_classes() {
        for kind in 0..9 {
            let mut m = Mesh::default();
            m.planned_building(Plot {
                x: 1160.,
                z: 6200.,
                width: 18.,
                depth: 15.,
                yaw: 0.62,
                kind,
                floors: 3,
            });
            assert!(m.vertices.len() >= 80);
            assert!(m.vertices.iter().all(
                |v| Vec3::from_array(v.n).is_normalized() && Vec3::from_array(v.p).is_finite()
            ));
        }
    }
    #[test]
    fn rotated_lofts_stay_in_their_original_parcel() {
        let mut count = 0;
        for p in sky_world::plan::plots().filter(|p| p.kind == 3) {
            let mut m = Mesh::default();
            m.planned_building(p);
            if m.shells.len() != 2 {
                continue;
            }
            count += 1;
            let (base, loft) = (m.shells[0], m.shells[1]);
            assert!(loft.axis.dot(base.axis).abs() < 0.995);
            for a in [-1., 1.] {
                for b in [-1., 1.] {
                    let q = glam::Vec2::new(loft.center.x - p.x, loft.center.z - p.z)
                        + loft.axis * (a * (loft.extent.x + 0.275))
                        + loft.axis.perp() * (b * (loft.extent.z + 0.275));
                    assert!(
                        q.dot(base.axis).abs() < p.width * 0.5
                            && q.perp_dot(base.axis).abs() < p.depth * 0.5
                    );
                }
            }
        }
        eprintln!("{count} turned lofts");
        assert!(count > 20);
    }
    #[test]
    fn peninsula_budget() {
        let mut m = Mesh::default();
        for p in sky_world::plan::plots() {
            m.planned_building(p);
        }
        let resident = m.vertices.len() * 28 + m.indices.len() * 4;
        eprintln!(
            "Atlas plots: {} vertices {} triangles, {} bytes after GPU packing",
            m.vertices.len(),
            m.indices.len() / 3,
            resident
        );
        let count = sky_world::plan::plots().count();
        // A map edit can include up to 80 floors per property. The glass
        // grid for tall towers stays procedural to bound geometry per lot.
        assert!(resident <= count * 32_768);
    }
    #[test]
    fn entrances_point_to_nearby_lanes() {
        let road = &sky_world::plan::lanes()[0];
        let (a, b) = (road[0], road[1]);
        let mid = Vec3::new((a[0] + b[0]) * 0.5, 0., (a[1] + b[1]) * 0.5);
        let cross = Vec3::new(b[1] - a[1], 0., a[0] - b[0]).normalize();
        for side in [-1., 1.] {
            assert_eq!(street_side(mid + cross * side * 10., cross), -side);
        }
    }
    #[test]
    fn houses_have_usable_geometry() {
        for kind in 0..9 {
            for floors in [1, 2, 3, 7, 80] {
                let mut m = Mesh::default();
                let p = Plot {
                    x: 1160.,
                    z: 6200.,
                    width: 15.,
                    depth: 10.,
                    floors,
                    kind,
                    yaw: -0.52,
                };
                m.planned_building(p);
                if matches!(kind, 0 | 1 | 7 | 8) && floors <= 4 {
                    assert!(m
                        .vertices
                        .iter()
                        .any(|v| v.paint[3] == 43. || v.paint[3] == 44.));
                    assert!(m.vertices.iter().any(|v| v.paint == IVORY));
                }
                assert!(m.vertices.iter().any(|v| v.paint[3].round() == 32.));
                assert!(m.vertices.iter().any(|v| v.part == CLOSE));
                assert!(m.vertices.iter().any(|v| v.part == SHELL || v.part == 3.53));
                for tri in m.indices.chunks_exact(3) {
                    let [a, b, c] =
                        [0, 1, 2].map(|i| Vec3::from_array(m.vertices[tri[i] as usize].p));
                    assert!((b - a).cross(c - a).length_squared() > 1e-10);
                }
            }
        }
    }
}
