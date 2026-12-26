//! Ground masks for the fixed sun positions. Terrain and the plane do
//! not move relative to the survey when the eye rotates. Compute once
//! per vertex, reusing the exact triangular sampling rule from common.wgsl.
use super::NODES;
#[cfg(test)]
use super::SPAN;
use glam::Vec3;
pub(crate) mod horizon;
/// Build157 per-period look table (sun vectors, late-light switches, mirror fades).
pub(crate) mod period;
const RADIUS: f32 = (NODES / 2) as f32;

pub fn light(day: bool) -> Vec3 {
    Vec3::from_array(if day {
        period::DAY_SUN
    } else {
        period::LOW_SUN
    })
    .normalize()
}

pub fn heights() -> &'static [f32] {
    sky_world::relief::grid()
}

fn cell(x: f32) -> f32 {
    (x * (1. / 16.) + RADIUS).clamp(0., (NODES - 1) as f32 - 0.001)
}
fn sample(h: &[f32], x: f32, z: f32) -> f32 {
    let (u, v) = (cell(x), cell(z));
    blend(h, (v as usize) * NODES + u as usize, u.fract(), v.fract())
}
fn blend(h: &[f32], i: usize, dx: f32, dz: f32) -> f32 {
    let h = &h[i..i + NODES + 2];
    let (a, b, c, d) = (h[0], h[1], h[NODES], h[NODES + 1]);
    if dx + dz > 1. {
        d + (c - d) * (1. - dx) + (b - d) * (1. - dz)
    } else {
        a + (b - a) * dx + (c - a) * dz
    }
}

// One march for `eclipse` and `Shade`: ray length and penumbra width per step.
const STEPS: usize = 36;
const CEILING: f32 = 4150.;
fn steps() -> impl Iterator<Item = (f32, f32)> {
    let mut next = 5f32;
    (0..STEPS).map(move |_| {
        let t = next;
        next = 1.24 * t + 4.;
        (t, 0.74 + 0.0075 * t)
    })
}
fn cover(ground: f32, y: f32, width: f32) -> f32 {
    0.5 + 0.5 * ((ground - y - 0.85) / width)
}
pub fn eclipse(p: Vec3, sun: Vec3) -> f32 {
    // Also applies to coastal spray. A below-horizon direction describes
    // the sky only and must never be marched into the ground.
    if sun.y <= 0. {
        return 0.;
    }
    let h = heights();
    let mut occ = 0f32;
    for (t, width) in steps() {
        let v = p + sun * t;
        if v.y > CEILING || v.x.abs().max(v.z.abs()) > super::SPAN {
            break;
        }
        occ = occ.max(cover(sample(h, v.x, v.z), v.y, width));
        if occ >= 1. {
            return 1.;
        }
    }
    occ * occ * (3. - 2. * occ)
}
// Immutable per renderer, including all background tile jobs. Only the
// offline comparison renderer and editor need both channels in one survey.
#[derive(Clone, Copy, Default, Debug, PartialEq, Eq)]
pub(crate) enum Bake {
    #[default]
    Survey,
    Sun(bool),
    Sunset,
    Night,
}
impl Bake {
    pub fn needs(self, day: bool) -> bool {
        self == Self::Survey || self == Self::Sun(day) || (self == Self::Sunset && !day)
    }
    // Sunset reuses the low-sun channel in its own renderer. The same
    // vector drives terrain, skyline bounds, canopy bins and visible sun.
    pub fn direction(self, day: bool) -> Vec3 {
        if self == Self::Sunset && !day {
            Vec3::from_array(period::SUNSET_SUN).normalize()
        } else {
            light(day)
        }
    }
    pub fn mask(self, p: Vec3) -> [f32; 4] {
        let channel = |day| {
            if self.needs(day) {
                eclipse(p, self.direction(day))
            } else {
                0.
            }
        };
        [channel(true), channel(false), 0., 0.]
    }
}
/// `Bake::mask` for lattice vertices. A step's offset depends only on the sun,
/// and its grid column (row) only on the vertex x (z), so vertices share them.
/// Same operations on the same operands as `eclipse`: the result is identical
/// to the bit for any point. Scattered points gain nothing, use `Bake::mask`.
/// Keep one per thread and mesh. `eclipse` has the same loop and exit order.
pub(crate) struct Shade {
    heights: &'static [f32],
    /// Ray rise and penumbra width at each step. Empty for an unused sun.
    rise: [Vec<(f32, f32)>; 2],
    x: Axis,
    z: Axis,
}
struct Axis {
    stride: usize,
    way: [Vec<f32>; 2],
    // One-based index into `lines`. A 1024 m tile has at most 513 coordinates.
    slots: [u16; 1024],
    lines: Vec<Line>,
}
/// Grid offset and fraction under each step, up to the edge of the survey.
struct Line {
    at: f32,
    end: [usize; 2],
    cells: [[(u32, f32); STEPS]; 2],
}
impl Line {
    fn new(at: f32, stride: usize, way: &[Vec<f32>; 2]) -> Self {
        let mut line = Self {
            at,
            end: [0; 2],
            cells: [[(0, 0.); STEPS]; 2],
        };
        for (s, way) in way.iter().enumerate() {
            for (k, d) in way.iter().enumerate() {
                let v = at + d;
                if v.abs() > super::SPAN {
                    break;
                }
                let u = cell(v);
                line.cells[s][k] = ((u as usize * stride) as u32, u.fract());
                line.end[s] = k + 1;
            }
        }
        line
    }
}
impl Axis {
    fn new(stride: usize, way: [Vec<f32>; 2]) -> Self {
        Self {
            stride,
            way,
            slots: [0; 1024],
            lines: vec![],
        }
    }
    fn line(&mut self, at: f32) -> &Line {
        let slot = &mut self.slots[(at * 0.5) as i32 as usize % 1024];
        if *slot == 0 {
            // The far edge is a tile's 513th coordinate. Do not double for it.
            if self.lines.len() == 512 {
                self.lines.reserve_exact(1);
            }
            self.lines.push(Line::new(at, self.stride, &self.way));
            *slot = self.lines.len() as u16;
        }
        let line = &mut self.lines[*slot as usize - 1];
        if line.at.to_bits() != at.to_bits() {
            *line = Line::new(at, self.stride, &self.way);
        }
        line
    }
}
impl Shade {
    pub fn new(bake: Bake) -> Self {
        let mut rise = [vec![], vec![]];
        let (mut x, mut z) = ([vec![], vec![]], [vec![], vec![]]);
        for (s, day) in [true, false].into_iter().enumerate() {
            let sun = bake.direction(day);
            if !bake.needs(day) || sun.y <= 0. {
                continue;
            }
            for (t, width) in steps() {
                let d = sun * t;
                rise[s].push((d.y, width));
                x[s].push(d.x);
                z[s].push(d.z);
            }
        }
        Self {
            heights: heights(),
            rise,
            x: Axis::new(1, x),
            z: Axis::new(NODES, z),
        }
    }
    pub fn mask(&mut self, p: Vec3) -> [f32; 4] {
        if self.rise.iter().all(Vec::is_empty) {
            return [0.; 4];
        }
        let (x, z) = (self.x.line(p.x), self.z.line(p.z));
        let channel = |s: usize| {
            let mut occ = 0f32;
            let columns = x.cells[s][..x.end[s]].iter();
            let rows = z.cells[s][..z.end[s]].iter();
            for ((&(rise, width), &(i, dx)), &(j, dz)) in self.rise[s].iter().zip(columns).zip(rows)
            {
                let y = p.y + rise;
                if y > CEILING {
                    break;
                }
                occ = occ.max(cover(
                    blend(self.heights, (i + j) as usize, dx, dz),
                    y,
                    width,
                ));
                if occ >= 1. {
                    return 1.;
                }
            }
            occ * occ * (3. - 2. * occ)
        };
        [channel(0), channel(1), 0., 0.]
    }
}
#[test]
fn single_period_has_no_other_horizon() {
    let p = Vec3::new(200., -500., 100.);
    assert_eq!(Bake::Night.mask(p), [0.; 4]);
    assert_eq!(Bake::Sun(true).mask(p), [1., 0., 0., 0.]);
    assert_eq!(Bake::Sun(false).mask(p), [0., 1., 0., 0.]);
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn baked_masks_keep_the_survey_and_both_suns() {
        let h = heights();
        let mut changes = 0;
        for i in (0..NODES - 1).step_by(15) {
            for j in (0..NODES - 1).step_by(15) {
                let p = Vec3::new(
                    i as f32 * 16. - SPAN,
                    h[j * NODES + i],
                    j as f32 * 16. - SPAN,
                );
                assert_eq!(sample(h, p.x, p.z), p.y);
                let m = Bake::Survey.mask(p);
                assert!(m.into_iter().all(|x| (0.0..=1.).contains(&x)));
                changes += usize::from((m[0] - m[1]).abs() > 0.01);
            }
        }
        assert!(changes > 10);
    }
    // Build 254 march, kept verbatim as the reference for both current paths.
    fn sample254(h: &[f32], x: f32, z: f32) -> f32 {
        let u = (x * (1. / 16.) + RADIUS).clamp(0., (NODES - 1) as f32 - 0.001);
        let v = (z * (1. / 16.) + RADIUS).clamp(0., (NODES - 1) as f32 - 0.001);
        let i = (v as usize) * NODES + u as usize;
        let (a, b, c, d) = (h[i], h[i + 1], h[i + NODES], h[i + NODES + 1]);
        let (dx, dz) = (u.fract(), v.fract());
        if dx + dz > 1. {
            d + (c - d) * (1. - dx) + (b - d) * (1. - dz)
        } else {
            a + (b - a) * dx + (c - a) * dz
        }
    }
    fn eclipse254(p: Vec3, sun: Vec3) -> f32 {
        if sun.y <= 0. {
            return 0.;
        }
        let h = heights();
        let mut t = 5.;
        let mut occ = 0f32;
        for _ in 0..36 {
            let v = p + sun * t;
            if v.y > 4150. || v.x.abs().max(v.z.abs()) > SPAN {
                break;
            }
            let slope = (sample254(h, v.x, v.z) - v.y - 0.85) / (0.74 + 0.0075 * t);
            occ = occ.max(0.5 + 0.5 * slope);
            if occ >= 1. {
                return 1.;
            }
            t = 1.24 * t + 4.;
        }
        occ * occ * (3. - 2. * occ)
    }
    const BAKES: [Bake; 5] = [
        Bake::Survey,
        Bake::Sun(true),
        Bake::Sun(false),
        Bake::Sunset,
        Bake::Night,
    ];
    fn same(shade: &mut Shade, bake: Bake, p: Vec3) {
        let old = [true, false].map(|day| {
            if bake.needs(day) {
                eclipse254(p, bake.direction(day))
            } else {
                0.
            }
        });
        let old = [old[0], old[1], 0., 0.].map(f32::to_bits);
        assert_eq!(shade.mask(p).map(f32::to_bits), old, "{bake:?} {p}");
        assert_eq!(bake.mask(p).map(f32::to_bits), old, "{bake:?} {p}");
    }
    #[test]
    fn shared_lattice_is_bit_identical_to_254() {
        let h = heights();
        for bake in BAKES {
            // One table for the whole run also covers slot reuse across tiles.
            let mut shade = Shade::new(bake);
            for row in (0..NODES).step_by(7) {
                for col in (0..NODES).step_by(5) {
                    let (x, z) = (col as f32 * 16. - SPAN, row as f32 * 16. - SPAN);
                    same(&mut shade, bake, Vec3::new(x, h[row * NODES + col], z));
                }
            }
            // 2 m lattice over whole tiles: corners, centre, and far edges.
            for (x0, z0) in [
                (-24576., -24576.),
                (23552., 23552.),
                (0., 0.),
                (3072., -6144.),
                (-7168., 4096.),
            ] {
                for j in (0..=512).step_by(5) {
                    for i in 0..=512 {
                        let (x, z) = (x0 + i as f32 * 2., z0 + j as f32 * 2.);
                        same(&mut shade, bake, Vec3::new(x, sample254(h, x, z), z));
                    }
                }
            }
            // Slot collisions, signed zero, off-lattice, outside, above the cut-off.
            for x in [
                0.,
                -0.,
                2048.,
                0.37,
                -1.9,
                SPAN,
                -SPAN,
                SPAN + 2.,
                24575.998,
            ] {
                for z in [-0., 0., 1., -2048., 777.77, SPAN, -SPAN, -SPAN - 1.] {
                    for y in [-500., 0., 60., 1264., 4149.99, 4150., 5000.] {
                        same(&mut shade, bake, Vec3::new(x, y, z));
                    }
                }
            }
        }
    }
    #[test]
    fn shade_tables_stay_within_a_tile() {
        let mut night = Shade::new(Bake::Night);
        let mut survey = Shade::new(Bake::Survey);
        for k in 0..=512 {
            let p = Vec3::new(k as f32 * 2., 0., k as f32 * 2. - 1024.);
            assert_eq!(night.mask(p), [0.; 4]);
            survey.mask(p);
        }
        for axis in [&night.x, &night.z] {
            assert_eq!(axis.lines.capacity(), 0);
        }
        for axis in [&survey.x, &survey.z] {
            assert_eq!(axis.lines.len(), 513);
            assert!(axis.lines.capacity() < 1024);
        }
    }
    // The real call sites: streamed tiles, base survey and western backdrop.
    #[test]
    fn terrain_meshes_carry_the_254_masks() {
        let check = |v: &super::super::Vertex, bake: Bake, p: Vec3| {
            let old = [true, false].map(|day| {
                if bake.needs(day) {
                    eclipse254(p, bake.direction(day))
                } else {
                    0.
                }
            });
            assert_eq!(
                [v.paint[0], v.paint[1]].map(f32::to_bits),
                old.map(f32::to_bits),
                "{bake:?} {p}"
            );
        };
        for bake in BAKES {
            for id in (0..super::super::TILE_COUNT).step_by(97) {
                let m = super::super::detailed_map(id, bake, None);
                // Trees follow the ground and shade its channels 2 and 3 only.
                for v in &m.vertices[..m.glass_start as usize] {
                    check(v, bake, v.p.into());
                }
            }
        }
        let (m, _) = super::super::terrain_for(Bake::Survey);
        let mut post = Vec3::ZERO;
        for v in &m.vertices {
            // Backdrop vertices keep the mask of their post on the west edge.
            if v.p[0] >= -SPAN {
                post = v.p.into();
            }
            check(v, Bake::Survey, post);
        }
    }
    // cargo test --release -- --ignored --nocapture eclipse_cost
    #[test]
    #[ignore]
    fn eclipse_cost() {
        let h = heights();
        let points: Vec<_> = (0..64 * 64)
            .flat_map(|k| (0..81).map(move |n| (k, n)))
            .map(|(k, n)| {
                let x = (k % 64 * 8 + n % 9) as f32 * 2.;
                let z = (k / 64 * 8 + n / 9) as f32 * 2.;
                Vec3::new(x, sample(h, x, z), z)
            })
            .collect();
        for round in 0..6 {
            let start = std::time::Instant::now();
            for &p in &points {
                std::hint::black_box(Bake::Survey.mask(p));
            }
            let old = start.elapsed();
            let start = std::time::Instant::now();
            let mut shade = Shade::new(Bake::Survey);
            for &p in &points {
                std::hint::black_box(shade.mask(p));
            }
            eprintln!(
                "{round}: mask {old:?}, shade {:?}, {} points",
                start.elapsed(),
                points.len()
            );
        }
    }
}

/// Baked scalar cover, never directional illumination. Both shaders sample the
/// same world texels. The descriptor list and map revision are in OUT_DIR.
pub(crate) const CLOUD_SIDE: u32 = 3072;
pub(crate) const CLOUDS: &[u8; CLOUD_SIDE as usize * CLOUD_SIDE as usize * 2] =
    include_bytes!(concat!(env!("OUT_DIR"), "/twilight.rg8"));
#[test]
fn sky_catalog_and_shader_agree() {
    let table = include_str!(concat!(env!("OUT_DIR"), "/twilight.csv"));
    let mut seen = std::collections::HashSet::new();
    let mut counts = [0; 2];
    for row in table.lines().skip(1) {
        let cell: Vec<_> = row.split(',').collect();
        let high = cell[3] == "1";
        assert_eq!(cell[2], "2");
        assert!(seen.insert(cell[4]));
        assert_eq!(cell[6], if high { "8500" } else { "3000" });
        counts[usize::from(!high)] += 1;
    }
    assert!(counts.iter().all(|&n| n > 200));
    for channel in 0..2 {
        let n = CLOUDS
            .iter()
            .skip(channel)
            .step_by(2)
            .filter(|v| **v > 0)
            .count();
        assert!((10000..3000000).contains(&n));
    }
    assert!(include_str!("../../shaders/common.wgsl").contains("w/245760."));
}
