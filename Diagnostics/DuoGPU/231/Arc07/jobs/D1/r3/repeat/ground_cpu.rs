pub const HALF_EXTENT: f64 = 24576.;

static HEIGHTS: &[u8; 1025 * 1025 * 2] = include_bytes!("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/work/f230/fixtures/world/heights.u16");
static SHORE: &[u8] = include_bytes!("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/work/f230/fixtures/world/littoral.rg8");
fn node(i: i32, j: i32) -> f64 {
    let k = 2 * (i.clamp(0, 1024) as usize + 1025 * j.clamp(0, 1024) as usize);
    u16::from_le_bytes([HEIGHTS[k], HEIGHTS[k + 1]]) as f64 / 16. - 256.
}
fn word(k: usize) -> u16 {
    // k is an RG8 texel, not a byte offset.
    let at = k * 2;
    match SHORE.get(at..at + 2) {
        Some(bytes) => u16::from_be_bytes([bytes[0], bytes[1]]),
        None => 0,
    }
}
fn delta(k: usize) -> f64 {
    (word(k) as f64 - 32768.) / 512.
}
pub fn ground(x: f64, z: f64) -> f64 {
    if !x.is_finite() || !z.is_finite() {
        return 0.;
    }
    if x.abs().max(z.abs()) > 16384. {
        return archipelago::height(
            x.clamp(-HALF_EXTENT, HALF_EXTENT),
            z.clamp(-HALF_EXTENT, HALF_EXTENT),
        );
    }
    let (u, v) = (x / 32. + 512., z / 32. + 512.);
    let (i, j) = (u.floor() as i32, v.floor() as i32);
    let (a, b) = (u - i as f64, v - j as f64);
    let h = if a + b < 1. {
        node(i + 1, j) * a + node(i, j + 1) * b + (1. - a - b) * node(i, j)
    } else {
        node(i + 1, j) * (1. - b) + node(i, j + 1) * (1. - a) + (a + b - 1.) * node(i + 1, j + 1)
    };
    if i >= 1024 || j >= 1024 {
        return h;
    }
    let tile = word((j * 1024 + i) as usize);
    if tile == 0 {
        return h;
    }
    let page = tile as usize - 1;
    let s = ((x / 32.).rem_euclid(1.) * 8.).min(8. - 1e-12);
    let t = ((z / 32.).rem_euclid(1.) * 8.).min(8. - 1e-12);
    let k =
        (512 + page / 227 * 9 + t.floor() as usize) * 2048 + page % 227 * 9 + s.floor() as usize;
    let (a, b) = (s.fract(), t.fract());
    h + if a + b < 1. {
        delta(k) * (1. - a - b) + delta(k + 1) * a + delta(k + 2048) * b
    } else {
        delta(k + 2049) * (a + b - 1.) + (1. - b) * delta(k + 1) + (1. - a) * delta(k + 2048)
    }
}
pub fn lake_radius(x: f64, z: f64) -> Option<(f64, f64)> {
    let (cx, cz, level, angle, rx, rz) = if x < 0. {
        (-6800., 4340., 738., 0.27_f64, 2870., 1690.)
    } else {
        (
            8920.,
            -7930.,
            1264.,
            std::f64::consts::FRAC_PI_2 + 0.55,
            2660.,
            1440.,
        )
    };
    let (u, v) = (x - cx, z - cz);
    if u.abs() >= 1.24 * rx || v.abs() >= 1.24 * rx {
        return None;
    }
    let (s, c) = angle.sin_cos();
    let r2 = ((u * c - v * s) / rx).powi(2) + ((u * s + v * c) / rz).powi(2);
    Some((r2.sqrt(), level))
}
pub fn water(x: f64, z: f64) -> f64 {
    if let Some(h) = plan::lake(x, z) {
        return h;
    }
    if let Some(h) = kovik::stage(x, z) { return h; }
    if x >= 0. {
        return eastern::stage(x, z);
    }
    original_water(x, z)
}
pub(crate) fn original_water(x: f64, z: f64) -> f64 {
    lake_radius(x, z).map_or(0., |(r, level)| if r < 1. { level } else { 0. })
}

#[path="/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/work/f230/crates/sky-world/src/archipelago.rs"] mod archipelago;
#[path="/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/work/f230/crates/sky-world/src/eastern.rs"] mod eastern;
#[path="/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/work/f230/crates/sky-world/src/kovik.rs"] mod kovik;
#[path="/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/work/f230/crates/sky-world/src/regions.rs"] mod regions;
#[path="/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/work/f230/crates/sky-world/src/plan.rs"] mod plan;
mod relief {
//! Shared rendered/contact surface. The 32 m authoring survey remains available
//! as ground() for Web parity and procedural layout. This layer evaluates
//! world-anchored, slope-aware rock ridges and beach ripples on two lattices.
use super::{ground, water, HALF_EXTENT};
use std::sync::OnceLock;
pub const STEP: usize = 16;
pub const NODES: usize = 2 * HALF_EXTENT as usize / STEP + 1;
const MASK: &[u8; 98304] = include_bytes!("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/work/f230/graphics/assets/district.mask");
pub fn reserved(x: f32, z: f32) -> bool {
    let i = (x * 0.125).floor() as i32;
    let j = ((z + 5440.) * 0.125).floor() as i32;
    if !(0..512).contains(&i) || !(0..1536).contains(&j) {
        return false;
    }
    let bit = i as usize + j as usize * 512;
    MASK[bit / 8] & (1 << (bit % 8)) != 0
}
fn smooth(t: f64) -> f64 {
    let a = t.clamp(0., 1.);
    a * a * (3. - 2. * a)
}
fn clearance(x: f64, z: f64) -> f64 {
    let rect =
        |u: f64, v: f64, w: f64, d: f64| smooth(((x - u).abs() - w).max((z - v).abs() - d) / 96.);
    let mut f = rect(1160., 6200., 430., 2150.)
        * rect(-8172., 5650., 450., 806.);
    if (-64. ..4160.).contains(&x) && (-5504. ..6912.).contains(&z) {
        // Dilate the authoring exclusion mask to cover the complete
        // interpolation footprint of roads, courts and building pads.
        for i in -3..=3 {
            for j in -3..=3 {
                if reserved(x as f32 + 8. * i as f32, z as f32 + 8. * j as f32) {
                    return 0.;
                }
            }
        }
        // The seafront runs outside the road mask.
        f *= rect(1650., -1850., 1160., 2310.);
    }
    f
}
fn value(x: f64, z: f64, seed: u32) -> f64 {
    let a = x.floor();
    let b = z.floor();
    let u = smooth(x - a);
    let v = smooth(z - b);
    let hash = |i: i32, j: i32| {
        let mut h = ((a as i32 + i) as u32).wrapping_mul(0x8da6b343)
            ^ ((b as i32 + j) as u32).wrapping_mul(0xd8163841)
            ^ seed;
        h = (h ^ (h >> 16)).wrapping_mul(0x7feb352d);
        h = (h ^ (h >> 15)).wrapping_mul(0x846ca68b);
        (h ^ (h >> 16)) as f64 * (2. / 4294967295.) - 1.
    };
    let row = |j| hash(0, j) * (1. - u) + hash(1, j) * u;
    row(0) * (1. - v) + row(1) * v
}
/// Only the west lake still uses a static mesh with a dry collar.
/// This coordinate is also used by the elevation editor to flag fixed pads.
pub fn locked(x: f64, z: f64) -> bool {
    clearance(x, z) < 0.01
        || x.abs() >= HALF_EXTENT
        || z.abs() >= HALF_EXTENT
        || x < 0. && super::lake_radius(x, z).is_some_and(|(r, _)| (0.92..1.05).contains(&r))
}

// A glacial arête has opposing planes with a sharp change of slope at the
// divide. Layer oriented asymmetric planes and notches over the broad survey.
fn summit(x: f64, z: f64, h: f64, rugged: f64) -> f64 {
    let bend = 53. * value(x / 468., z / 408., 1381) + 12. * value(x / 154., z / 132., 131);
    let u = x * 0.825 + z * 0.565 + bend;
    let v = z * 0.825 - x * 0.565 - 0.52 * bend;
    let fold = value(u / 262., v / 529., 592);
    let joint = value((v - 0.42 * u) / 177., (u + v * 0.42) / 292., 321);
    let fault = value((u + 0.28 * v) / 87., (v - 0.28 * u) / 203., 641);
    let spine = (1. - (fold + 0.24 * joint + 0.065 * fault).abs()).max(0.);
    let crest = spine.powi(3) * 0.83 + 0.17 * (1. - (joint - 0.18).abs());
    let gouge = (1. - (joint + 0.18 * fold).abs()).max(0.).powi(5);
    let blade = (0.29 - fault.abs()) * (16. + 25. * spine);
    let strata = (crest - 0.39) * 125. - (gouge - 0.28) * 45. + blade;
    let mut crown = 0.0f64;
    // Selected watershed high points. Rotate and shear the facets differently
    // for each massif. Each cusp tapers to zero well before the next saddle.
    for &(cx, cz, rx, rz, skew, height) in &[
        (-7136., -3872., 194., 385., -0.31, 172.),
        (-7360., -2080., 255., 136., 0.85, 126.),
        (6848., -4704., 216., 301., 0.48, 159.),
        (-4768., -2784., 274., 151., 0.79, 126.),
        (6624., -6368., 185., 373., -0.55, 138.),
        (-5632., -256., 153., 263., 0.28, 99.),
        (13696., -13344., 270., 151., -0.47, 107.),
        (-6816., -5488., 234., 196., 0.91, 136.),
        (-13504., 864., 148., 369., -0.22, 149.),
        (14528., 8000., 306., 183., 0.4, 158.),
        (16480., -4768., 221., 152., -0.75, 144.),
        (8512., -3744., 176., 282., 0.16, 125.),
        (-4032., 224., 253., 162., 0.69, 113.),
        (-8368., 8064., 148., 283., -0.47, 134.),
    ] {
        let (dx, dz) = (x - cx, z - cz);
        if dx.abs().max(dz.abs()) > 530. {
            continue;
        }
        let a = (dx + skew * dz) / rx;
        let b = (dz - skew * dx) / rz;
        let edge = (a.abs() + 0.34 * b.abs()).max((b + 0.22 * a).abs() + 0.48 * a.abs());
        crown = crown.max((1. - edge).max(0.) * height);
    }
    let weight = smooth((h - 430.) / 1140.) * (0.51 + 0.49 * rugged);
    (strata * weight + crown) * smooth((h - 375.) / 270.)
}

// Displace the survey in the horizontal plane, keeping water levels fixed.
// Broad coves, secondary spurs and fine shingle have separate length scales.
fn water_margin(x: f64, z: f64, h: f64, level: f64, f: f64) -> f64 {
    let lake = level > 0.;
    let band = if lake { 82. } else { 53. };
    let height = h - level;
    if height.abs() >= band {
        return h;
    }
    let seal = if lake {
        1. - smooth((super::lake_radius(x, z).unwrap().0 - 0.80) / 0.115)
    } else {
        1.
    };
    // Preserve the existing rock garden and the clearance corridor of the
    // regional field. Its shore is only a few metres from the approach.
    let apron = smooth(((x - 3780.).abs() - 154.).max((z - 21594.).abs() - 264.) / 215.);
    let weight = f * seal * apron * (1. - smooth((height.abs() - 3.) / (band - 3.)));
    if weight == 0. {
        return h;
    }
    let a = x * 0.86 + z * 0.51;
    let b = z * 0.86 - x * 0.51;
    let warp = value(a / 322., b / 265., 8345) * 61.;
    let bend = value((a + warp) / 185., (b - 0.6 * warp) / 235., 156);
    let barb = value((b + 0.38 * warp) / 78., (a + 0.82 * warp) / 104., 5004);
    let cove = value((a + barb * 16.) / 43., (b - bend * 15.) / 54., 1851);
    let spur = value((b + 7. * cove) / 24., (a - 7. * barb) / 31., 1693);
    let scale = if lake { 1.12 } else { 0.96 };
    let dx = (61. * bend + 17. * barb + 9. * cove - 4. * spur) * scale;
    let dz = (57. * value((a + warp) / 225., b / 217., 504) + 20. * cove - 8. * barb + 5. * spur)
        * scale;
    let displaced = ground(x + dx, z + dz);
    let limit = if lake { 25. } else { 16. };
    let shingle = value((x + 0.39 * z) / 10.1, (z - 0.39 * x) / 6.3, 191);
    let sand = value(a / 4.7, b / 5.7, 7103);
    let granules = (if lake { 0.51 } else { 0.29 }) * shingle + 0.096 * sand;
    h + weight
        * ((displaced - h).clamp(-limit, limit)
            + 0.82 * barb
            + 0.57 * cove
            + 0.3 * spur
            + granules * (1. - smooth((height.abs() - 2.) / 6.)))
}

fn sculpt(x: f64, z: f64) -> f64 {
    let original = ground(x, z);
    if original < -53. {
        return original;
    }
    let f = clearance(x, z);
    if f == 0. {
        return original;
    }
    let level = super::original_water(x, z);
    let h = water_margin(x, z, original, level, f);
    let land = smooth((h - level - 8.) / 42.);
    if land == 0. {
        return h;
    }
    let dx = (ground(x + 16., z) - ground(x - 16., z)) / 32.;
    let dz = (ground(x, z + 16.) - ground(x, z - 16.)) / 32.;
    let grade = (dx * dx + dz * dz).sqrt();
    let rugged = smooth((grade - 0.035) / 0.58);
    let warp = value(x / 138., z / 138., 3217) * 34.;
    let u = x * 0.82 + z * 0.572 + warp;
    let v = z * 0.82 - x * 0.572 - warp * 0.47;
    let ribs = value(u / 48., v / 103., 2183);
    let seams = value((u + v) / 41., (v - u) / 83., 379);
    let channels = (1. - (ribs + 0.24 * seams).abs()).max(0.).powi(4);
    let scree = value((x + 0.32 * z) / 22., (z - 0.32 * x) / 26., 827);
    let relief = (0.19 + 3.2 * rugged) * scree
        + (0.34 + 6.7 * rugged) * seams
        + (1.3 + 12.8 * rugged) * (0.32 - channels);
    let alpine = if h > 375. {
        summit(x, z, h, rugged)
    } else {
        0.
    };
    // The elliptical lake polygons are hidden below high banks. Keep the
    // geology continuous beyond their edges even in a very steep cirque.
    let shore_guard = super::lake_radius(x, z).map_or(1., |(r, y)| {
        1. - (1. - smooth((h - y - 24.) / 112.)) * (1. - smooth((r - 1.) / 0.22))
    });
    h + f * land * shore_guard * (alpine + relief * smooth(grade / 0.09))
}
fn node(x: f64, z: f64) -> f64 {
    let h = crate::plan::height(x, z).unwrap_or_else(|| sculpt(x, z));
    if (1200. ..2600.).contains(&x) && (-2200. ..-300.).contains(&z)
        && crate::kovik::height(x,z).is_none() {
        for site in crate::plan::CENTRES {
            let d = site.distance(x as f32, z as f32);
            if d < 32. {
                let [u, v] = site.local(x as f32, z as f32);
                let deck = site.elevation + site.slope[0] * u + site.slope[1] * v;
                return h + (deck as f64 - h) * smooth((32. - d as f64) / 18.);
            }
        }
    }
    // Reclaimed pads with chamfered seawalls. Preserve the bridge touchdown
    // and the existing terminal foundations on the east side.
    let u = x - 1010.;
    let v = z - 6200.;
    if u.abs() < 715. && v.abs() < 2220. {
        let end = v.abs();
        let west = 572. - ((end - 1220.) * 0.82).clamp(0., 185.);
        let east = 573. - ((end - 1335.) * 1.2).clamp(0., 208.);
        let edge = (-u - west)
            .max(u - east)
            .max(end - 1792.)
            .max((u.abs() + end - 2050.) * 0.7071);
        if edge <= 0. {
            // The primary runway retains its surveyed longitudinal profile.
            // Regrade new aprons only, keeping the original touchdown surface.
            if (u > 360. && v.abs() < 500.) || ((x - 1160.).abs() < 96. && end < 1760.) {
                return h;
            }
            return 24.0703125;
        }
        if u < 645. || end > 480. {
            let bank = 24.0703125 - 1.42 * edge;
            return if edge < 29. { bank } else { h.min(-16.) };
        }
    }
    h
}

static FIELD: OnceLock<Vec<f32>> = OnceLock::new();
pub(crate) fn grid_loaded() -> bool {
    FIELD.get().is_some()
}
pub fn grid() -> &'static [f32] {
    FIELD.get_or_init(|| {
        let mut result = vec![0.; NODES * NODES];
        let lines = NODES.div_ceil(
            std::thread::available_parallelism()
                .map_or(2, usize::from)
                .min(1),
        );
        std::thread::scope(|s| {
            for (k, chunk) in result.chunks_mut(lines * NODES).enumerate() {
                s.spawn(move || {
                    for (j, row) in chunk.chunks_mut(NODES).enumerate() {
                        let z = ((k * lines + j) * STEP) as f64 - HALF_EXTENT;
                        for (i, h) in row.iter_mut().enumerate() {
                            *h = node((i * STEP) as f64 - HALF_EXTENT, z) as f32;
                        }
                    }
                });
            }
        });
        result
    })
}
#[inline]
pub fn post(x: f32, z: f32) -> f32 {
    let u = (x + HALF_EXTENT as f32) as usize / STEP;
    let v = (z + HALF_EXTENT as f32) as usize / STEP;
    grid()[v * NODES + u]
}
#[inline]
pub fn coast_post(x: f32, z: f32) -> f32 {
    if x as i32 % 16 == 0 && z as i32 % 16 == 0 {
        return sample_post(x, z);
    }
    let (u, v) = (x as f64, z as f64);
    let base = coarse(u, v) as f64;
    if crate::kovik::zone(u,v) && (crate::kovik::stage(u,v).is_some() ||
        crate::kovik::height((u/16.).floor()*16.,(v/16.).floor()*16.).is_some()) {
        return base as f32;
    }
    let level = water(u, v);
    let d = (base - level).abs();
    if d >= 10. || ((x - 1010.).abs() < 714. && (z - 6200.).abs() < 2180.) {
        return base as f32;
    }
    if crate::eastern::contains(u, v) {
        // Do not reintroduce the old elliptical rim in the 2 m shoreline.
        let ripple = 0.22 * value(u / 9., v / 6., 191) + 0.08 * value(u / 4., v / 5., 7103);
        let fade = (u / 16. * std::f64::consts::PI).sin().abs()
            + (v / 16. * std::f64::consts::PI).sin().abs();
        return (base + ripple * fade * (1. - smooth((d - 3.) / 7.))) as f32;
    }
    let reference = if crate::plan::has_edits() {
        interp(u, v, 16., |x, z| sculpt(x.into(), z.into()) as f32) as f64
    } else {
        base
    };
    let residual = sculpt(u, v) - reference;
    (base + residual * (1. - smooth((d - 3.) / 7.))) as f32
}
fn interp(x: f64, z: f64, step: f64, get: impl Fn(f32, f32) -> f32) -> f32 {
    let ix = (x / step).floor() * step;
    let iz = (z / step).floor() * step;
    let (u, v) = (((x - ix) / step) as f32, ((z - iz) / step) as f32);
    let h = |a: f64, b: f64| get((ix + a * step) as f32, (iz + b * step) as f32);
    let (b, c) = (h(1., 0.), h(0., 1.));
    if u + v <= 1. {
        h(0., 0.) * (1. - u - v) + b * u + c * v
    } else {
        h(1., 1.) * (u + v - 1.) + b * (1. - v) + c * (1. - u)
    }
}
pub fn coarse(x: f64, z: f64) -> f32 {
    let limit = HALF_EXTENT - 0.001;
    interp(
        x.clamp(-HALF_EXTENT, limit),
        z.clamp(-HALF_EXTENT, limit),
        16.,
        sample_post,
    )
}
// The 2 m patch meets either another patch or an unsplit 16 m edge.
// Work inward from each edge, preserving exactly the endpoints used across
// LOD boundaries. A transition fan uses no skirts and never changes the survey.
fn littoral_indices(mask: usize) -> Vec<u32> {
    let mut result = Vec::with_capacity(384);
    for z in 1..7 {
        for x in 1..7 {
            let a = z * 9 + x;
            result.extend([a, a + 9, a + 1, a + 1, a + 9, a + 10]);
        }
    }
    for edge in 0..4 {
        let at = |x: u32, z: u32| match edge {
            0 => z * 9 + x,
            1 => x * 9 + 8 - z,
            2 => (8 - z) * 9 + 8 - x,
            _ => (8 - x) * 9 + z,
        };
        let outer = |i| at(i, 0);
        let inner = |i| at(i, 1);
        if mask & (1 << edge) != 0 {
            for i in 1..7 {
                result.extend([outer(if i < 4 { 0 } else { 8 }), inner(i), inner(i + 1)]);
            }
            result.extend([outer(0), inner(4), outer(8)]);
        } else {
            result.extend([outer(0), inner(1), outer(1)]);
            for i in 1..7 {
                result.extend([
                    outer(i),
                    inner(i),
                    outer(i + 1),
                    outer(i + 1),
                    inner(i),
                    inner(i + 1),
                ]);
            }
            result.extend([outer(7), inner(7), outer(8)]);
        }
    }
    result
}

/// The same 16 transition meshes drive coast rendering, survey exports and contact.
pub fn patch(mask: usize) -> &'static [u32] {
    static PATCHES: OnceLock<[Vec<u32>; 16]> = OnceLock::new();
    &PATCHES.get_or_init(|| std::array::from_fn(littoral_indices))[mask]
}

fn sample_post(x: f32, z: f32) -> f32 {
    if let Some(h) = FIELD.get() {
        let i = (x + HALF_EXTENT as f32) as usize / STEP;
        let j = (z + HALF_EXTENT as f32) as usize / STEP;
        h[j * NODES + i]
    } else {
        node(x.into(), z.into()) as f32
    }
}

fn near_water(x: f32, z: f32) -> bool {
    let h = [
        sample_post(x, z),
        sample_post(x + 16., z),
        sample_post(x, z + 16.),
        sample_post(x + 16., z + 16.),
    ];
    refine(x, z, h)
}
pub fn refine(x: f32, z: f32, h: [f32; 4]) -> bool {
    if crate::eastern::contains(x.into(), z.into()) {
        let d = std::array::from_fn::<_, 4, _>(|i| {
            h[i] - water(
                (x + (i % 2) as f32 * 16.).into(),
                (z + (i / 2) as f32 * 16.).into(),
            ) as f32
        });
        return d.iter().any(|&v| v < 5.) && d.iter().any(|&v| v > -5.);
    }
    let y = water(x as f64 + 8., z as f64 + 8.) as f32;
    h.iter().any(|&v| v < y + 5.) && h.iter().any(|&v| v > y - 5.)
}

// On the outer ring, the corner fans need their own barycentric lookup.
// Only evaluate the three heights of the intersected triangle.
fn border(x: f32, z: f32, u: f32, v: f32) -> f32 {
    let col = (x as i32).rem_euclid(1024);
    let row = (z as i32).rem_euclid(1024);
    let mask = usize::from(row == 0 || !near_water(x, z - 16.))
        + 2 * usize::from(col == 1008 || !near_water(x + 16., z))
        + 4 * usize::from(row == 1008 || !near_water(x, z + 16.))
        + 8 * usize::from(col == 0 || !near_water(x - 16., z));
    let at = |i: u32| [(i % 9) as f32 * 2., (i / 9) as f32 * 2.];
    for t in patch(mask).chunks_exact(3).skip(72) {
        let [[a, b], [c, d], [e, f]] = [at(t[0]), at(t[1]), at(t[2])];
        let det = (c - a) * (f - b) - (e - a) * (d - b);
        let s = ((u - a) * (f - b) - (v - b) * (e - a)) / det;
        let r = ((c - a) * (v - b) - (d - b) * (u - a)) / det;
        if s >= -1e-6 && r >= -1e-6 && r + s <= 1.000001 {
            return coast_post(x + a, z + b) * (1. - s - r)
                + coast_post(x + c, z + d) * s
                + coast_post(x + e, z + f) * r;
        }
    }
    interp((x + u) as f64, (z + v) as f64, 16., sample_post)
}

/// Physics-only callers evaluate nodes on demand without allocating a survey.
pub fn surface(x: f64, z: f64) -> f64 {
    if !x.is_finite() || !z.is_finite() {
        return 0.;
    }
    let limit = HALF_EXTENT - 0.001;
    let (x, z) = (x.clamp(-HALF_EXTENT, limit), z.clamp(-HALF_EXTENT, limit));
    let (a, b) = (
        (x / 16.).floor() as f32 * 16.,
        (z / 16.).floor() as f32 * 16.,
    );
    if !near_water(a, b) {
        return interp(x, z, 16., sample_post) as f64;
    }
    let (u, v) = ((x - a as f64) as f32, (z - b as f64) as f32);
    if !(2. ..=14.).contains(&u) || !(2. ..=14.).contains(&v) {
        border(a, b, u, v) as f64
    } else {
        interp(x, z, 2., coast_post) as f64
    }
}
pub fn floor(x: f64, z: f64) -> f64 {
    surface(x, z).max(water(x, z))
}

}

#[allow(private_interfaces)]mod cpu{
include!("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs/D1/r3/scan.rs");
use crate as sky_world;
pub const SPAN: f32 = sky_world::HALF_EXTENT as f32;
pub const SIDE: usize = 2 * sky_world::HALF_EXTENT as usize / 1024;
pub const NODES: usize = sky_world::relief::NODES;
fn terrain_vertex(bake:(),x:f32,z:f32)->Vertex {
    let coast = x as i32 % 16 != 0 || z as i32 % 16 != 0;
    let y = if coast {
        sky_world::relief::coast_post(x, z)
    } else {
        sky_world::relief::post(x, z)
    };
Vertex{p:[x,y,z],..Vertex::zeroed()}
}
fn detailed(id:usize)->Mesh { let bake=();
    let (i, j) = (id % SIDE, id / SIDE);
    let mut m = Mesh::default();
    let x = i as f32 * 1024. - SPAN;
    let z = j as f32 * 1024. - SPAN;
    for a in 0..=64 {
        for b in 0..=64 {
            m.vertices
                .push(terrain_vertex(bake, x + b as f32 * 16., z + a as f32 * 16.));
        }
    }
    let height: Vec<_> = m.vertices.iter().map(|p| p.p[1]).collect();
    let refine = |a: usize| {
        sky_world::relief::refine(
            x + (a % 65) as f32 * 16.,
            z + (a / 65) as f32 * 16.,
            [height[a], height[a + 1], height[a + 65], height[a + 66]],
        )
    };
    let mut fans = vec![];
    for n in 0..64 {
        for k in 0..64 {
            let a = n * 65 + k;
            let h = [height[a], height[a + 1], height[a + 65], height[a + 66]];
            let max = h.into_iter().fold(f32::MIN, f32::max);

            if max < -9. {
                continue;
            }
            if refine(a) {
                let first = m.vertices.len() as u32;
                for v in 0..=8 {
                    for u in 0..=8 {
                        m.vertices.push(terrain_vertex(
                            bake,
                            x + k as f32 * 16. + u as f32 * 2.,
                            z + n as f32 * 16. + v as f32 * 2.,
                        ));
                    }
                }
                let m0 = usize::from(n == 0 || !refine(a - 65));
                let m1 = usize::from(k == 63 || !refine(a + 1));
                let m2 = usize::from(n == 63 || !refine(a + 65));
                let m3 = usize::from(k == 0 || !refine(a - 1));
                let mask = m0 + 2 * m1 + 4 * m2 + 8 * m3;
                let from = m.indices.len() as u32;
                m.indices
                    .extend(sky_world::relief::patch(mask).iter().map(|i| first + i));
                if fans.is_empty() {
                    fans.resize(64 * 64, 0..0);
                }
                fans[k + 64 * n] = from..m.indices.len() as u32;
            } else {
                let q = a as u32;
                m.indices.extend([q, q + 65, q + 1, q + 1, q + 65, q + 66]);
            }
        }
    }

m
}
fn coarse()->Mesh{
    let mut m = Mesh::default();
    let height = crate::relief::grid();
    for j in 0..SIDE {
        for i in 0..SIDE {
            let x = i as f32 * 1024. - SPAN;
            let z = j as f32 * 1024. - SPAN;
            let mut high = -300.0_f32;
            let mut low = 5000.0_f32;
            let start = m.indices.len() as u32;

            for row in 0..=64 {
                let t = (j * 64 + row) * NODES + i * 64;
                for &h in &height[t..=t + 64] {
                    low = low.min(h);
                    high = high.max(h);
                }
            }
            if high < -9. {
                continue;
            }
            // Keep the steep cascade on the same 16 m diagonals as the water
            // even while its detailed tile is waiting to stream in.
            let cascade = x == 3072. && (z == -5120. || z == -6144.);
            // Keep boundary midpoints in the exterior tiles to prevent 16/32 m T-junctions.
            for v in 0..32 {
                for u in 0..32 {
                    let q = (j * 64 + 2 * v) * NODES + i * 64 + u * 2;
                    let q = q as u32;
                    if cascade {
                        let stride = NODES as u32;
                        for a in [q, q + 1, q + stride, q + stride + 1] {
                            m.indices.extend([a, a + stride, a + 1, a + 1, a + stride, a + stride + 1]);
                        }
                    } else if u == 0 || v == 0 || u == 31 || v == 31 {
                        for (a, b, outside) in [
                            (q, q + 2 * NODES as u32, u == 0),
                            (q + 2 * NODES as u32, q + 2 * NODES as u32 + 2, v == 31),
                            (q + 2 * NODES as u32 + 2, q + 2, u == 31),
                            (q + 2, q, v == 0),
                        ] {
                            if outside {
                                let mid = (a + b) / 2;
                                m.indices.extend([
                                    a,
                                    mid,
                                    q + NODES as u32 + 1,
                                    mid,
                                    b,
                                    q + NODES as u32 + 1,
                                ]);
                            } else {
                                m.indices.extend([a, b, q + NODES as u32 + 1]);
                            }
                        }
                    } else {
                        m.indices.extend([
                            q,
                            q + 2 * NODES as u32,
                            q + 2,
                            q + 2,
                            q + 2 * NODES as u32,
                            q + 2 * NODES as u32 + 2,
                        ]);
                    }
                }
            }
            let mid = (high + low) * 0.5;
            m.tiles.push(Tile {
                center: Vec3::new(x + 512., mid, z + 512.),
                radius: 790. + (high - low) * 0.5,
                reach: f32::INFINITY,
                id: j * SIDE + i,
                far: start..m.indices.len() as u32,
            });
        }
    }

    let mut compact = vec![u32::MAX; NODES * NODES];
    let mut nodes = Vec::with_capacity(NODES * NODES / 3);
    for index in &mut m.indices {
        let q = *index as usize;
        if compact[q] == u32::MAX {
            compact[q] = nodes.len() as u32;
            nodes.push(q as u32);
        }
        *index = compact[q];
    }

    for i in nodes {
        let q=i as usize;
        m.vertices.push(terrain_vertex((),(q % NODES) as f32 * 16. - SPAN,(q / NODES) as f32 * 16. - SPAN));
    }
    assert!(m.vertices.iter().all(|v|SurveyVertex::quantize(v).xyz==v.p));
    m
}
fn eastern_water(m: &mut Mesh) {
    use sky_world::eastern::{stage, H, W, X, Z};
    let mut ids = vec![u32::MAX; W * H];
    let point = |i: usize| {
        let x = (i % W) as f32 * 16. + X as f32;
        let z = (i / W) as f32 * 16. + Z as f32;
        Vec3::new(x, stage(x.into(), z.into()) as f32, z)
    };
    let levels: Vec<_> = (0..W * H).map(point).collect();
    for col in (0..W - 1).step_by(64) {
        let start = m.indices.len();
        for row in 0..H - 1 {
            for k in col..(col + 64).min(W - 1) {
                let a = k + row * W;
                let corners = [a, a + 1, a + W, a + W + 1];
                if corners.iter().all(|&i| levels[i].y <= 0.) {
                    continue;
                }
                if corners.iter().all(|&i| {
                    let p = levels[i];
                    sky_world::relief::post(p.x, p.z) > p.y + 5.
                }) {
                    continue;
                }
                for i in corners {
                    if ids[i] != u32::MAX {
                        continue;
                    }
                    let p = levels[i];
                    let dx = (stage(p.x as f64 - 16., p.z.into())
                        - stage(p.x as f64 + 16., p.z.into())) as f32
                        / 32.;
                    let dz = (stage(p.x.into(), p.z as f64 - 16.)
                        - stage(p.x.into(), p.z as f64 + 16.)) as f32
                        / 32.;
                    let t = (p.x - 10336.) / 240.;
                    let paint =
                        if let Some([u, v, speed, impact]) = sky_world::regions::flow(p.x, p.z) {
                            [speed, dx.hypot(dz), v.atan2(u), 1. + impact]
                        } else {
                            let strength = t.clamp(0., 1.) * (p.y / 18.).min(1.);
                            [
                                strength,
                                dx.abs(),
                                sky_world::eastern::tangent(p.x).atan(),
                                0.,
                            ]
                        };
                    let axis = Vec3::new(dx, 1., dz).normalize();
                    ids[i] = m.vertices.len() as u32;
                    m.vertices.push(Vertex {
                        p: p.to_array(),
                        n: axis.to_array(),
                        paint,
                        part: 7.,
                    });
                }
                let [a, b, c, d] = corners.map(|i| ids[i]);
                m.indices.extend([a, c, b, b, c, d]);
            }
        }
        m.sector(start, None, 0.);
    }
}

fn kovik_water(m: &mut Mesh) {
    use sky_world::kovik::{stage, H, W, X, Z};
    let first = m.vertices.len();
    let mut ids = vec![u32::MAX; W * H];
    let levels: Vec<_> = (0..W * H)
        .map(|i| {
            let x = (i % W * 16) as f32 + X as f32;
            let z = (i / W * 16) as f32 + Z as f32;
            stage(x as f64, z as f64)
                .filter(|y| Some(127u8).is_none_or(|mask| mask & 8 != 0) || (*y - 19.6).abs() > 0.001)
                .map(|y| Vec3::new(x, y as f32, z))
        })
        .collect();
    for row in (0..H - 1).step_by(16) {
        for column in (0..W - 1).step_by(16) {
            let start = m.indices.len();
            for j in row..(row + 16).min(H - 1) {
                for k in column..(column + 16).min(W - 1) {
                    let a = j * W + k;
                    let corners = [a, a + 1, a + W, a + W + 1];
                    if corners.iter().all(|&i| {
                        levels[i].map_or(true, |p| {
                            p.y <= 0. || sky_world::relief::post(p.x, p.z) > p.y + 0.4
                        })
                    }) {
                        continue;
                    }
                    for idx in [[a, a + W, a + 1], [a + 1, a + W, a + W + 1]] {
                        if idx.iter().any(|&i| levels[i].is_none()) {
                            continue;
                        }
                        // Share the graded surface normal across sector boundaries.
                        let [u, v, w] = idx.map(|i| levels[i].unwrap());
                        let face = (v - u).cross(w - u);
                        for i in idx {
                            if ids[i] == u32::MAX {
                                let p = levels[i].unwrap();
                                let river =
                                    (p.y - 19.6).abs() > 0.001 && (p.y - 20.8).abs() > 0.001;
                                let paint = if (3150. ..3420.).contains(&p.x)
                                    && (-5260. ..-4816.).contains(&p.z)
                                    && p.y > 20.51
                                {
                                    let fall = ((p.z + 5032.) / 32.).clamp(0., 1.)
                                        * ((-4890. - p.z) / 54.).clamp(0., 1.);
                                    [1., 0.35 + fall * 2.65, 2.03, 1. + fall * 0.66]
                                } else if river {
                                    [0.32, 0., std::f32::consts::PI, 0.]
                                } else {
                                    [0.; 4]
                                };
                                ids[i] = m.vertices.len() as u32;
                                m.vertices.push(Vertex {
                                    p: p.to_array(),
                                    n: [0.; 3],
                                    paint,
                                    part: 7.,
                                });
                            }
                            let vertex = &mut m.vertices[ids[i] as usize];
                            vertex.n = (Vec3::from(vertex.n) + face).to_array();
                            m.indices.push(ids[i]);
                        }
                    }
                }
            }
            m.sector(start, None, 0.);
        }
    }
    for vertex in &mut m.vertices[first..] {
        vertex.n = Vec3::from(vertex.n).normalize_or(Vec3::Y).to_array();
    }
}

const DISTANCES: [f32; 19] = [
    0., 64., 144., 256., 400., 600., 850., 1200., 1650., 2200., 3000., 4000., 5300., 7000., 9500.,
    13000., 18000., 25000., 38000.,
];

fn backdrop(m:&mut Mesh){let bake=();
    let heights = crate::relief::grid();
    let first = m.vertices.len() as u32;
    let stride = DISTANCES.len() as u32;
    let mut start = m.indices.len();
    for row in 0..NODES {
        let z = row as f32 * 16. - SPAN;
        let border = heights[row * NODES];
        let mut v = terrain_vertex(bake, -SPAN, z);
        let base = first + row as u32 * stride;
        m.vertices.push(v);
        for (col, &d) in DISTANCES.iter().enumerate().skip(1) {
            // Sample the adjacent uplands at a shallow angle. Reduce relief
            // towards the horizon while preserving the northern/southern inlets.
            let t = d / (d + 1600.);
            let sample = heights[row * NODES + ((d / 32.) as usize).min(280)];
            let fold = (z * 0.0017 + d * 0.0014).sin() + (z * 0.0007 - d * 0.0008).cos();
            let hills = 280. + 115. * fold;
            let land = ((border + 50.) / 60.).clamp(0., 1.);
            let y =
                border + t * (land * (sample.max(10.) * (1. - t) + hills * t + 60.) - 60. - border);
            v.p = [-SPAN - d, y, z];
            v.n = Vec3::from(v.n).lerp(Vec3::Y, t).normalize().to_array();
            m.vertices.push(v);
            if row > 0 {
                let a = base + col as u32;
                m.indices
                    .extend([a, a - 1, a - stride, a - stride, a - 1, a - stride - 1]);
            }
        }
        if row > 0 && row % 128 == 0 {
            m.sector(start, None, 0.);
            start = m.indices.len();
        }
    }
}

fn lake(m:&mut Mesh){
        let (cx, cz, y, rx, rz, angle) = (-6800., 4340., 738., 2870., 1690., 0.27f32);
        let (s, c) = angle.sin_cos();
        let center = Vec3::new(cx, y, cz);
        let edge = |n: u32| {
            let (sin, cos) = (n as f32 * std::f32::consts::TAU / 128.).sin_cos();
            Vec3::new(c * rx * cos + s * rz * sin, 0., c * rz * sin - s * rx * cos)
        };
            const RINGS: u32 = 80;
            const SECTORS: u32 = 256;
            let first = m.vertices.len() as u32;
            
            let vertex = |point: Vec3| Vertex {
                p: point.to_array(),
                n: Vec3::NEG_Y.to_array(),
                // Negative w encodes a fixed mountain mask. Positive w is
                // reserved for rapids. This avoids a ray per vertex per frame.
                paint: [0., 0., 0., -1. - 0.],
                part: 7.,
            };
            m.vertices.push(vertex(center));
            for ring in 1..=RINGS {
                let radius = ring as f32 / RINGS as f32;
                let row = m.vertices.len() as u32;
                for k in 0..SECTORS {
                    let e = edge(k / 2);
                    let offset = if k % 2 == 0 { e } else { e.lerp(edge(k / 2 + 1), 0.5) };
                    m.vertices.push(vertex(center + radius * offset));
                    let a = row + k;
                    let b = row + (k + 1) % SECTORS;
                    if ring == 1 {
                        m.indices.extend([first, a, b]);
                    } else {
                        m.indices.extend([a - SECTORS, a, b, a - SECTORS, b, b - SECTORS]);
                    }
                }
            }
}

include!("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs/D1/r3/terrain.rs");
}
fn main(){cpu::run()}
