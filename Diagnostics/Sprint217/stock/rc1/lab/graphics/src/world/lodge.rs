//! Halfmoon Point, west lake. Positions use the crest of the peninsula as
//! origin. North-facing balconies look across the lake over the landing.
use super::{bed, Mesh, Vec3};
mod cable;
type Tint = [f32; 4];
const X: f32 = -7936.;
const Z: f32 = 4992.;
const LAKE: f32 = 738.;
const PINE: Tint = [0.43, 0.214, 0.094, 0.];
const CHAR: Tint = [0.068, 0.045, 0.032, 0.];
const ROCK: Tint = [0.271, 0.261, 0.243, 0.];
const BRASS: Tint = [1., 0.66, 0.23, 1.];
const CREAM: Tint = [0.86, 0.74, 0.53, 0.];
const GLASS: Tint = [0.042, 0.138, 0.195, 0.];
const HUTS: [(f32, f32, f32, f32, f32); 7] = [
    (0., 28., 33., 17., 8.4),
    (-32., 23., 14., 13., 5.9),
    (30., 25., 16., 14., 6.2),
    (-56., 30., 12., 10., 4.2),
    (54., 31., 13., 12., 4.8),
    (-78., 40., 11., 10., 4.6),
    (75., 44., 14., 10., 4.1),
];
pub(super) fn reserve(x: f32, z: f32) -> bool {
    let u = (x - X).abs();
    let v = z - Z;
    (u < 96. && (-18.0..58.).contains(&v))
        || (u < 22. && (-91.0..-16.).contains(&v))
        || cable::reserve(x, z)
}
fn at(x: f32, y: f32, z: f32) -> Vec3 {
    Vec3::new(X + x, y, Z + z)
}
fn sill(x: f32, z: f32, w: f32, d: f32) -> (f32, f32) {
    let mut lo = f32::MAX;
    let mut hi = LAKE;
    for i in -2..=2 {
        for j in -2..=2 {
            let y = bed(X + x + w * i as f32 * 0.25, Z + z + d * j as f32 * 0.25);
            lo = lo.min(y);
            hi = hi.max(y);
        }
    }
    (lo - 0.42, hi + 0.48)
}
fn pile(m: &mut Mesh, x: f32, z: f32, top: f32, r: f32) {
    let bottom = bed(X + x, Z + z) - 0.35;
    m.block(at(x, bottom, z), Vec3::new(r, top - bottom, r), CHAR, 85.);
}
fn hut(m: &mut Mesh, i: usize) {
    let (x, z, w, d, h) = HUTS[i];
    let (low, y) = sill(x, z, w, d);
    let p = at(x, y, z);
    let log = [
        PINE,
        [0.48, 0.069, 0.036, 0.],
        CREAM,
        [0.295, 0.123, 0.044, 0.],
    ][i % 4];
    let tile = [
        [0.073, 0.113, 0.114, 0.],
        [0.432, 0.106, 0.05, 0.],
        [0.117, 0.142, 0.189, 0.],
    ][i % 3];
    m.block(at(x, low, z), Vec3::new(w, y - low, d), ROCK, 3.);
    m.block(p, Vec3::new(w, h, d), log, 85.);
    let front = z - d * 0.5;
    let rise = d * 0.32;
    // Overhanging slate gables, cedar fascia and a raised stone chimney.
    let roof = p + Vec3::Y * h;
    for side in [-1., 1.] {
        let a = Vec3::X * side * (w * 0.5 + 0.82);
        let b = Vec3::Z * side * (d * 0.5 + 0.85);
        let crest = roof + Vec3::Y * rise;
        m.face([crest - a, roof - a + b, roof + a + b, crest + a], tile, 9.);
        m.block(
            roof + b - Vec3::Y * 0.25,
            Vec3::new(w + 1.65, 0.25, 0.2),
            CHAR,
            85.,
        );
        let end = Vec3::X * side * w * 0.5;
        // Two trapezoids with a thin cap at the ridge.
        let e = Vec3::Z * side * (d * 0.5 + 0.85);
        m.face(
            [
                roof + end + e,
                roof + end - e,
                crest + end - e * 0.009,
                crest + end + e * 0.009,
            ],
            log,
            85.,
        );
        m.block(
            p + end + Vec3::Y * 1.35,
            Vec3::new(0.14, 1.7, d * 0.53),
            GLASS,
            8.,
        );
    }
    let stack = roof + Vec3::new(w * 0.28, 0., 1.3);
    m.block(stack, Vec3::new(1.1, rise + 0.68, 1.26), ROCK, 3.);
    m.block(
        stack + Vec3::Y * (rise + 0.68),
        Vec3::new(1.36, 0.21, 1.54),
        CHAR,
        3.,
    );
    let bays = (w / 3.).round() as i32;
    for k in 0..bays {
        let u = x + w * ((k as f32 + 0.5) / bays as f32 - 0.5);
        let width = w / bays as f32 - 0.35;
        for level in 0..if i == 0 { 2 } else { 1 } {
            let py = y + level as f32 * 4.;
            let door = level == 0 && k == bays / 2;
            m.block(
                at(u, py + if door { 0. } else { 0.55 }, front),
                Vec3::new(width, 2.85, 0.18),
                GLASS,
                8.,
            );
            m.block(
                at(u, py + 3.4, front),
                Vec3::new(width + 0.2, 0.14, 0.42),
                CREAM,
                85.,
            );
        }
        m.block(
            at(u - width * 0.5, y, front - 0.12),
            Vec3::new(0.15, h, 0.24),
            CHAR,
            85.,
        );
    }
    // Lakeside terraces on individually surveyed piles.
    m.block(
        at(x, y - 0.33, front - 1.9),
        Vec3::new(w + 0.4, 0.33, 3.8),
        PINE,
        85.,
    );
    for t in [-0.46, -0.155, 0.155, 0.46] {
        let u = x + w * t;
        pile(m, u, front - 3.55, y + 1.06, 0.32);
        m.block(at(u, y + 1.06, front - 3.55), Vec3::splat(0.34), BRASS, 4.);
    }
    if i != 0 {
        // A flight of steps joins each outlying house and the waterfront.
        let start = 8. + x * x * 0.0023 + 1.5;
        let len = front - 3.8 - start;
        let base = sill(x, start - 1.5, 2., 3.).1;
        let count = ((y - base) / 0.24).ceil().max(1.) as usize;
        for step in 0..count {
            let z = start + len * (step as f32 + 0.5) / count as f32;
            let foot = bed(X + x, Z + z) - 0.78;
            let top = base + (y - base) * (step + 1) as f32 / count as f32;
            m.block(
                at(x, foot, z),
                Vec3::new(2.2, top - foot, len / count as f32),
                PINE,
                85.,
            );
        }
    }
    for s in [-1., 1.] {
        m.block(
            at(x + w * 0.31 * s, y + 0.94, front - 3.55),
            Vec3::new(w * 0.31, 0.12, 0.13),
            CHAR,
            85.,
        );
        m.block(
            at(x + w * 0.31 * s, y, front - 2.4),
            Vec3::new(w * 0.19, 0.56, 0.6),
            CREAM,
            85.,
        );
    }
}
impl Mesh {
    pub(super) fn lodge(&mut self) {
        cable::build(self);
        for i in 0..HUTS.len() {
            let first = self.indices.len();
            hut(self, i);
            self.day_site(first, "lodge", at(HUTS[i].0, LAKE, HUTS[i].1), i as u32);
        }
        // A T-shaped landing, mooring posts and amber safety lamps.
        let level = LAKE + 1.16;
        for (x, z, w, d) in [
            (0., -43.25, 5., 65.5),
            (0., -80., 36., 8.),
            (0., -7., 20., 7.),
        ] {
            self.block(at(x, level - 0.48, z), Vec3::new(w, 0.48, d), PINE, 85.);
            let count = (d / 5.).ceil() as usize;
            for k in 0..=count {
                for s in [-1., 1.] {
                    let u = x + s * (w * 0.5 - 0.32);
                    let v = z + (d - 0.65) * (k as f32 / count as f32 - 0.5);
                    pile(self, u, v, level + 0.81, 0.43);
                    self.block(
                        at(u, level + 0.81, v),
                        Vec3::splat(0.38),
                        if k % 2 == 0 { BRASS } else { CREAM },
                        if k % 2 == 0 { 4. } else { 3. },
                    );
                }
            }
        }
        for k in -3..=3 {
            let x = k as f32 * 4.7;
            pile(self, x, -80., level - 0.1, 0.52);
        }
        // Timber steps follow the spine to the great hall. Each foundation
        // penetrates local rock, not an assumed flat lake datum.
        let y = sill(0., 28., 33., 17.).1;
        for k in 0..37 {
            let z = -3.5 + (k as f32 + 0.5) * 0.52;
            let foot = bed(X, Z + z) - 0.95;
            let top = level + (y - level) * (k + 1) as f32 / 37.;
            self.block(
                at(0., foot, z),
                Vec3::new(4.1, top - foot, 0.52),
                if k % 2 == 0 { PINE } else { ROCK },
                85.,
            );
        }
        // Staggered shoreline walk connecting each terrace.
        for side in [-1., 1.] {
            for i in 1..41 {
                let x = (i as f32 + 0.5) * 2. * side;
                let z = 8. + x * x * 0.0023;
                let (foot, top) = sill(x, z, 2., 3.);
                self.block(at(x, foot, z), Vec3::new(2., top - foot, 3.), ROCK, 3.);
                if i % 5 == 4 {
                    pile(self, x, z - 1.3, top + 1.9, 0.19);
                    self.block(
                        at(x, top + 1.9, z - 1.3),
                        Vec3::new(0.4, 0.65, 0.4),
                        BRASS,
                        4.,
                    );
                }
            }
        }
    }
}
#[cfg(test)]
pub(super) fn survey(out: &mut impl std::io::Write) {
    for (x, z, w, d, h) in HUTS {
        writeln!(out, "hut {} {} {w} {d} 0 {}", X + x, Z + z, h + d * 0.32).unwrap();
    }
    cable::survey(out);
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn landing_huts_and_flyby_match_the_lake() {
        for (x, z, w, d, _) in HUTS {
            let (lo, hi) = sill(x, z, w, d);
            assert!(lo > LAKE && hi - lo < 6.5, "{x} {z} {lo} {hi}");
            assert!(reserve(X + x, Z + z));
        }
        for x in (-8550..=-6600).step_by(8) {
            assert_eq!(sky_world::floor(x as f64, 4850.), 738., "x={x}");
        }
        for z in -84..=-12 {
            assert!(bed(X, Z + z as f32) < LAKE);
        }
        let mut mesh = Mesh::default();
        mesh.lodge();
        eprintln!(
            "Halfmoon Point: {} triangles, {} vertices",
            mesh.indices.len() / 3,
            mesh.vertices.len()
        );
        // Every base sits below the surveyed ground. Check all sides,
        // including the high back corners facing up the slope.
        for (x, z, w, d, _) in HUTS {
            let (bottom, top) = sill(x, z, w, d);
            for a in -8..=8 {
                for b in -8..=8 {
                    let ground = bed(X + x + a as f32 * w / 16., Z + z + b as f32 * d / 16.);
                    assert!((bottom..=top).contains(&ground));
                }
            }
        }
        assert!(
            (6356..25000).contains(&(mesh.indices.len() / 3)),
            "{}",
            mesh.indices.len() / 3
        );
        assert!(mesh.vertices.iter().all(|v| reserve(v.p[0], v.p[2])
            && Vec3::from(v.n).is_normalized()
            && v.p[1].is_finite()));
    }
}
