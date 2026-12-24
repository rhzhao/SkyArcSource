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
pub fn airfield_reserve(x: f32, z: f32) -> bool {
    (x - 1010.).abs() < 703. && (z - 6200.).abs() < 2180.
}

pub const FIELD: [[f32; 4]; 3] = [
    [1160., 6200., 47., 1620.], // center and half extents
    [116., 17., 174., 1640.],   // taxi centerline, half-width and shoulder extents
    [1190., 370., 0., 0.],      // crossways
];
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Pavement {
    Strip,
    Taxi,
    Outside,
}
// Shared with runway() in scene.wgsl: runway separation, end crossover,
// intermediate crossover and radius for the taxiway fillets (metres).
pub const PARALLEL: [f32; 4] = [300., 1538., 780., 32.];

/// West hangar centres in draw order (x,z). Ground contact uses the
/// same placements as the buildings and their attached plant rooms.
pub const MAINTENANCE_HANGARS: [[f32; 2]; 6] = [
    [574., 5020.],
    [548., 5180.],
    [548., 6640.],
    [548., 6800.],
    [548., 6960.],
    [548., 7120.],
];

pub fn pavement(x: f32, z: f32) -> Pavement {
    let [cx, cz, w, d] = FIELD[0];
    let [t, r, ..] = FIELD[1];
    let [c, e, ..] = FIELD[2];
    let [span, end, mid, turn] = PARALLEL;
    let v = (z - cz).abs();
    let u = (x - cx).abs().min((x - cx + span).abs());
    if u < w && v < d {
        return Pavement::Strip;
    }
    let mut dz = (v - c).abs().min((v - e).abs());
    let dx = (u - t).abs();
    if u > span * 0.5 || v > end + r {
        return Pavement::Outside;
    }
    dz = dz.min((v - end).abs()).min((v - mid).abs()).min(v);
    let inner = (x - cx + 0.5 * span).abs() < 0.5 * span;
    // The outside lanes lead to the aprons. Keep the grass safety bays at both ends.
    let link = inner
        || (v - c).abs() < turn
        || (v - e).abs() < turn
        || (x < cx - span && (v - mid).abs() < turn);
    let side = dx.min((u - w + r).max(0.));
    let corner = (turn - side).max(0.).hypot((turn - dz).max(0.));
    let exit = ((v - 920.) - 1.75 * (u - w)).abs() * 0.49614;
    let end_cap = (u - t).max(0.).hypot((v - end).max(0.)) < r;
    if (dx < r && end_cap) || (u <= t || link) && corner > turn - r || u < t && exit < r {
        Pavement::Taxi
    } else {
        Pavement::Outside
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

let start=m.vertices.len(); m.decorate(x,z,&fans); let _=start;m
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
mod district{use crate as sky_world;mod studio06{pub(super) const DOWNTOWN: &[[f32; 2]] = &[
    [1549.0308_f32, -2576.4966_f32],
    [1542.3702_f32, -2589.615_f32],
    [1536.5366_f32, -2601.1047_f32],
    [1529.9163_f32, -2614.1443_f32],
    [1523.0795_f32, -2627.6099_f32],
    [1514.696_f32, -2644.1223_f32],
    [1507.3887_f32, -2658.5151_f32],
    [1502.1652_f32, -2668.8035_f32],
    [1495.9716_f32, -2681.0024_f32],
    [1490.5602_f32, -2691.6606_f32],
    [1483.2499_f32, -2708.7542_f32],
    [1480.0901_f32, -2720.7178_f32],
    [1477.6254_f32, -2733.5085_f32],
    [1474.7257_f32, -2748.7185_f32],
    [1471.8441_f32, -2764.2188_f32],
    [1468.9777_f32, -2776.7969_f32],
    [1465.5669_f32, -2793.6467_f32],
    [1462.8584_f32, -2809.156_f32],
    [1461.0978_f32, -2825.406_f32],
    [1459.5331_f32, -2837.6367_f32],
    [1457.6343_f32, -2854.8662_f32],
    [1457.1226_f32, -2870.3267_f32],
    [1456.523_f32, -2882.6414_f32],
    [1455.8191_f32, -2897.0405_f32],
    [1455.5757_f32, -2909.9856_f32],
    [1454.8124_f32, -2921.7266_f32],
    [1454.3307_f32, -2934.9285_f32],
    [1453.3654_f32, -2947.3145_f32],
    [1452.7784_f32, -2958.8723_f32],
    [1451.9558_f32, -2974.587_f32],
    [1450.9856_f32, -2989.7927_f32],
    [1450.9855_f32, -3007.0469_f32],
    [1452.1748_f32, -3025.6758_f32],
    [1452.2716_f32, -3040.343_f32],
    [1452.203_f32, -3053.5435_f32],
    [1451.1726_f32, -3066.0105_f32],
    [1451.0447_f32, -3078.638_f32],
    [1450.9303_f32, -3094.782_f32],
    [1449.693_f32, -3114.5898_f32],
    [1447.423_f32, -3129.2168_f32],
    [1446.2926_f32, -3141.3313_f32],
    [1445.2699_f32, -3153.3337_f32],
    [1445.4896_f32, -3165.2048_f32],
    [1446.042_f32, -3177.6008_f32],
    [1445.97_f32, -3191.8813_f32],
    [1446.4552_f32, -3203.4504_f32],
    [1448.7644_f32, -3220.4072_f32],
    [1452.0107_f32, -3231.5996_f32],
    [1455.2328_f32, -3246.6033_f32],
    [1460.3883_f32, -3261.8918_f32],
    [1469.3883_f32, -3283.7969_f32],
    [1476.9073_f32, -3301.7659_f32],
    [1484.451_f32, -3317.387_f32],
    [1491.6923_f32, -3333.2212_f32],
    [1496.9359_f32, -3345.5608_f32],
    [1502.3027_f32, -3358.6013_f32],
    [1506.7489_f32, -3372.7004_f32],
    [1510.11_f32, -3383.9995_f32],
    [1512.5968_f32, -3395.6545_f32],
    [1515.0536_f32, -3410.2654_f32],
    [1514.5925_f32, -3423.624_f32],
    [1514.4928_f32, -3436.5835_f32],
    [1512.3376_f32, -3450.0046_f32],
    [1510.5067_f32, -3461.6658_f32],
    [1508.2548_f32, -3476.4404_f32],
    [1506.7117_f32, -3491.9802_f32],
    [1505.4172_f32, -3507.2385_f32],
    [1505.1459_f32, -3521.4824_f32],
    [1505.573_f32, -3534.6238_f32],
    [1506.08_f32, -3549.345_f32],
    [1507.3258_f32, -3562.8994_f32],
    [1508.8307_f32, -3574.9143_f32],
    [1512.329_f32, -3590.541_f32],
    [1517.0793_f32, -3605.5889_f32],
    [1524.4507_f32, -3616.6672_f32],
    [1533.1003_f32, -3627.2056_f32],
    [1541.339_f32, -3637.2307_f32],
    [1548.2771_f32, -3647.2393_f32],
    [1554.9246_f32, -3658.4211_f32],
    [1558.8557_f32, -3669.215_f32],
    [1556.0629_f32, -3657.7402_f32],
    [1544.4569_f32, -3658.5786_f32],
    [1539.2046_f32, -3671.0535_f32],
    [1540.3856_f32, -3689.779_f32],
    [1542.3319_f32, -3712.4539_f32],
    [1543.7546_f32, -3732.1907_f32],
    [1545.5458_f32, -3751.1992_f32],
    [1546.7328_f32, -3764.9688_f32],
    [1549.4375_f32, -3779.205_f32],
    [1561.438_f32, -3778.899_f32],
    [1570.7512_f32, -3785.6714_f32],
    [1578.5027_f32, -3794.142_f32],
    [1592.6603_f32, -3802.2756_f32],
    [1606.3866_f32, -3806.1365_f32],
    [1619.0564_f32, -3809.3486_f32],
    [1630.6526_f32, -3812.2769_f32],
    [1641.649_f32, -3815.5388_f32],
    [1653.3043_f32, -3821.3706_f32],
    [1664.5414_f32, -3824.1758_f32],
    [1678.2164_f32, -3823.1655_f32],
    [1690.0402_f32, -3824.8835_f32],
    [1696.6113_f32, -3835.5417_f32],
    [1708.2788_f32, -3842.9746_f32],
    [1719.9346_f32, -3850.4465_f32],
    [1732.0581_f32, -3858.9854_f32],
    [1744.8762_f32, -3869.109_f32],
    [1754.9905_f32, -3877.9338_f32],
    [1765.523_f32, -3884.3694_f32],
    [1777.027_f32, -3887.2585_f32],
    [1788.6547_f32, -3887.5544_f32],
    [1799.9879_f32, -3885.3804_f32],
    [1811.7557_f32, -3883.9148_f32],
    [1823.0015_f32, -3886.6042_f32],
    [1834.549_f32, -3889.4868_f32],
    [1826.5305_f32, -3881.0203_f32],
    [1814.6177_f32, -3879.0894_f32],
    [1803.9241_f32, -3874.4023_f32],
    [1784.2286_f32, -3862.6206_f32],
    [1762.1558_f32, -3855.586_f32],
    [1748.417_f32, -3852.1565_f32],
    [1760.0696_f32, -3855.0654_f32],
    [1775.2461_f32, -3858.8538_f32],
    [1794.2706_f32, -3863.603_f32],
    [1814.1385_f32, -3868.5625_f32],
    [1836.6007_f32, -3874.1697_f32],
    [1850.1133_f32, -3877.9944_f32],
    [1868.6106_f32, -3885.5293_f32],
    [1909.6516_f32, -3892.4048_f32],
    [1925.7668_f32, -3888.6152_f32],
    [1938.2915_f32, -3885.7031_f32],
    [1950.2487_f32, -3882.38_f32],
    [1972.1451_f32, -3873.6733_f32],
    [2088.0212_f32, -3806.8894_f32],
    [2111.0117_f32, -3790.2815_f32],
    [2124.2598_f32, -3782.129_f32],
    [2139.8755_f32, -3755.3386_f32],
    [2153.2751_f32, -3727.451_f32],
    [2159.5393_f32, -3713.5295_f32],
    [2163.4304_f32, -3702.0796_f32],
    [2166.2632_f32, -3690.7908_f32],
    [2168.9507_f32, -3679.7776_f32],
    [2171.7668_f32, -3668.5544_f32],
    [2173.6304_f32, -3657.0774_f32],
    [2170.3645_f32, -3646.2268_f32],
    [2169.706_f32, -3633.138_f32],
    [2167.6536_f32, -3619.0242_f32],
    [2179.4192_f32, -3614.0146_f32],
    [2198.151_f32, -3610.6973_f32],
    [2214.429_f32, -3608.6638_f32],
    [2225.764_f32, -3608.6243_f32],
    [2238.668_f32, -3608.8208_f32],
    [2252.1926_f32, -3610.9102_f32],
    [2264.1528_f32, -3613.7512_f32],
    [2278.6414_f32, -3617.3677_f32],
    [2292.1157_f32, -3620.7314_f32],
    [2311.3733_f32, -3625.5386_f32],
    [2326.2751_f32, -3628.6226_f32],
    [2338.1191_f32, -3626.0225_f32],
    [2347.0479_f32, -3617.8652_f32],
    [2356.7139_f32, -3606.9941_f32],
    [2366.4824_f32, -3595.3003_f32],
    [2376.2908_f32, -3586.24_f32],
    [2388.4727_f32, -3584.5269_f32],
    [2400.0725_f32, -3584.2678_f32],
    [2409.089_f32, -3574.8945_f32],
    [2406.4636_f32, -3563.5493_f32],
    [2400.8494_f32, -3551.7563_f32],
    [2413.8298_f32, -3560.3325_f32],
    [2423.3254_f32, -3566.5735_f32],
    [2437.71_f32, -3576.3037_f32],
    [2447.7449_f32, -3583.465_f32],
    [2461.1155_f32, -3590.2073_f32],
    [2475.9358_f32, -3596.4033_f32],
    [2489.1782_f32, -3600.7476_f32],
    [2500.4888_f32, -3603.6272_f32],
    [2514.5166_f32, -3602.5283_f32],
    [2524.4365_f32, -3596.514_f32],
    [2535.296_f32, -3590.765_f32],
    [2543.917_f32, -3598.628_f32],
    [2557.649_f32, -3597.8474_f32],
    [2576.1191_f32, -3595.8547_f32],
    [2587.323_f32, -3593.2717_f32],
    [2590.953_f32, -3582.393_f32],
    [2588.7644_f32, -3564.0955_f32],
    [2584.1555_f32, -3545.2327_f32],
    [2580.0625_f32, -3534.4053_f32],
    [2580.2053_f32, -3546.6233_f32],
    [2582.3582_f32, -3559.3528_f32],
    [2583.0793_f32, -3570.828_f32],
    [2584.5012_f32, -3584.272_f32],
    [2585.8447_f32, -3601.8389_f32],
    [2587.2498_f32, -3618.583_f32],
    [2587.8457_f32, -3634.126_f32],
    [2587.074_f32, -3649.2302_f32],
    [2584.4585_f32, -3665.473_f32],
    [2581.978_f32, -3680.8772_f32],
    [2577.7915_f32, -3693.576_f32],
    [2572.6238_f32, -3704.4946_f32],
    [2567.2283_f32, -3715.6096_f32],
    [2576.6628_f32, -3723.0254_f32],
    [2591.3718_f32, -3728.1328_f32],
    [2614.241_f32, -3734.0322_f32],
    [2637.416_f32, -3736.654_f32],
    [2652.914_f32, -3731.0732_f32],
    [2669.9253_f32, -3726.6914_f32],
    [2687.9453_f32, -3725.981_f32],
    [2705.4956_f32, -3730.159_f32],
    [2721.27_f32, -3734.0967_f32],
    [2735.1738_f32, -3737.5674_f32],
    [2748.822_f32, -3739.1633_f32],
    [2761.1472_f32, -3736.2815_f32],
    [2772.769_f32, -3739.717_f32],
    [2770.5781_f32, -3726.231_f32],
    [2765.8416_f32, -3712.7078_f32],
    [2760.7236_f32, -3701.7434_f32],
    [2769.159_f32, -3711.1067_f32],
    [2799.0679_f32, -3734.4639_f32],
    [2855.1042_f32, -3760.2698_f32],
    [2914.0913_f32, -3777.2207_f32],
    [2984.3828_f32, -3790.9233_f32],
    [3030.0073_f32, -3786.1528_f32],
    [3045.7395_f32, -3784.2075_f32],
    [3047.5872_f32, -3767.3933_f32],
    [3044.1147_f32, -3753.7783_f32],
    [3038.9084_f32, -3734.5361_f32],
    [3033.0818_f32, -3723.9307_f32],
    [3044.879_f32, -3726.9873_f32],
    [3062.3281_f32, -3734.5715_f32],
    [3099.4717_f32, -3750.1453_f32],
    [3130.3538_f32, -3764.2566_f32],
    [3158.6235_f32, -3777.4238_f32],
    [3170.4824_f32, -3780.384_f32],
    [3183.9834_f32, -3782.5417_f32],
    [3207.4138_f32, -3763.7505_f32],
    [3221.4734_f32, -3760.952_f32],
    [3238.913_f32, -3764.8467_f32],
    [3255.4177_f32, -3768.216_f32],
    [3270.6614_f32, -3770.0483_f32],
    [3256.893_f32, -3765.182_f32],
    [3253.746_f32, -3754.1758_f32],
    [3263.723_f32, -3747.8257_f32],
    [3278.883_f32, -3734.5613_f32],
    [3289.1702_f32, -3723.8428_f32],
    [3297.7605_f32, -3714.141_f32],
    [3307.178_f32, -3704.9082_f32],
    [3316.2769_f32, -3696.8716_f32],
    [3323.9849_f32, -3687.6675_f32],
    [3327.7673_f32, -3675.124_f32],
    [3328.3171_f32, -3662.5774_f32],
    [3321.324_f32, -3633.4583_f32],
    [3299.4285_f32, -3574.8396_f32],
    [3273.0044_f32, -3522.8638_f32],
    [3230.1606_f32, -3458.9924_f32],
    [3201.1638_f32, -3409.6316_f32],
    [3191.2498_f32, -3383.515_f32],
    [3185.2505_f32, -3366.9143_f32],
    [3180.8784_f32, -3356.314_f32],
    [3179.5212_f32, -3344.1387_f32],
    [3179.9893_f32, -3330.1658_f32],
    [3180.5654_f32, -3312.9578_f32],
    [3187.7505_f32, -3288.1445_f32],
    [3196.5203_f32, -3261.7825_f32],
    [3203.0588_f32, -3245.5173_f32],
    [3210.768_f32, -3233.8743_f32],
    [3218.66_f32, -3224.9504_f32],
    [3224.4773_f32, -3212.0815_f32],
    [3228.6936_f32, -3200.8828_f32],
    [3229.763_f32, -3179.401_f32],
    [3230.6106_f32, -3141.4473_f32],
    [3231.0396_f32, -3122.0564_f32],
    [3231.3142_f32, -3109.882_f32],
    [3229.399_f32, -3098.66_f32],
    [3225.6975_f32, -3086.6814_f32],
    [3217.5789_f32, -3073.8533_f32],
    [3205.4927_f32, -3061.859_f32],
    [3193.169_f32, -3054.727_f32],
    [3179.5603_f32, -3047.615_f32],
    [3166.057_f32, -3039.3413_f32],
    [3151.5977_f32, -3029.9304_f32],
    [3140.702_f32, -3022.863_f32],
    [3130.8335_f32, -3015.4739_f32],
    [3123.7688_f32, -3006.3145_f32],
    [3119.6145_f32, -2992.9827_f32],
    [3119.9082_f32, -2970.555_f32],
    [3115.7031_f32, -2957.589_f32],
    [3104.563_f32, -2949.6309_f32],
    [3091.2783_f32, -2941.3152_f32],
    [3069.7122_f32, -2929.3489_f32],
    [3049.3638_f32, -2916.5225_f32],
    [3038.152_f32, -2908.4963_f32],
    [3029.6062_f32, -2899.2563_f32],
    [3028.1182_f32, -2884.3718_f32],
    [3034.1624_f32, -2870.885_f32],
    [3042.2468_f32, -2858.9902_f32],
    [3047.0972_f32, -2847.9395_f32],
    [3048.852_f32, -2832.6172_f32],
    [3056.0017_f32, -2819.398_f32],
    [3064.4143_f32, -2802.3945_f32],
    [3071.443_f32, -2786.5203_f32],
    [3069.7134_f32, -2774.0552_f32],
    [3060.9277_f32, -2761.2437_f32],
    [3051.388_f32, -2744.1914_f32],
    [3043.6843_f32, -2733.375_f32],
    [3035.6382_f32, -2722.896_f32],
    [3024.3354_f32, -2715.379_f32],
    [3013.0286_f32, -2709.5618_f32],
    [3000.4766_f32, -2701.2188_f32],
    [2990.4094_f32, -2693.271_f32],
    [2982.3093_f32, -2685.3345_f32],
    [2982.075_f32, -2673.9617_f32],
    [2972.9463_f32, -2666.509_f32],
    [2961.6516_f32, -2663.4187_f32],
    [2949.6064_f32, -2668.6274_f32],
    [2937.2798_f32, -2669.7747_f32],
    [2928.0886_f32, -2658.0576_f32],
    [2919.745_f32, -2645.5964_f32],
    [2911.4548_f32, -2632.7456_f32],
    [2901.8203_f32, -2615.1853_f32],
    [2896.0356_f32, -2604.51_f32],
    [2884.5718_f32, -2593.7397_f32],
    [2873.6519_f32, -2583.2463_f32],
    [2863.1228_f32, -2573.4963_f32],
    [2854.2751_f32, -2564.0398_f32],
    [2847.531_f32, -2552.6914_f32],
    [2843.2917_f32, -2541.8267_f32],
    [2832.822_f32, -2534.8_f32],
    [2820.9712_f32, -2531.7693_f32],
    [2809.3274_f32, -2528.8628_f32],
    [2797.1072_f32, -2523.5737_f32],
    [2784.4253_f32, -2515.8354_f32],
    [2772.3184_f32, -2508.699_f32],
    [2761.0984_f32, -2505.8982_f32],
    [2749.2288_f32, -2502.935_f32],
    [2736.3076_f32, -2499.7097_f32],
    [2720.8723_f32, -2495.8567_f32],
    [2702.035_f32, -2491.1545_f32],
    [2689.1653_f32, -2487.232_f32],
    [2677.6765_f32, -2483.4707_f32],
    [2665.6567_f32, -2481.962_f32],
    [2650.1948_f32, -2482.6404_f32],
    [2638.8936_f32, -2479.819_f32],
    [2609.4976_f32, -2467.8315_f32],
    [2599.5789_f32, -2461.0442_f32],
    [2584.5427_f32, -2451.7678_f32],
    [2572.2502_f32, -2445.227_f32],
    [2559.7173_f32, -2438.76_f32],
    [2547.004_f32, -2435.0173_f32],
    [2531.8088_f32, -2428.9895_f32],
    [2520.1174_f32, -2423.6106_f32],
    [2503.9778_f32, -2413.7515_f32],
    [2492.3884_f32, -2405.7837_f32],
    [2478.6924_f32, -2397.6716_f32],
    [2465.03_f32, -2393.137_f32],
    [2453.1243_f32, -2393.564_f32],
    [2442.3137_f32, -2399.7573_f32],
    [2432.435_f32, -2406.7341_f32],
    [2423.6902_f32, -2415.094_f32],
    [2415.1313_f32, -2422.715_f32],
    [2406.7463_f32, -2430.739_f32],
    [2397.5808_f32, -2437.4214_f32],
    [2386.592_f32, -2440.578_f32],
    [2375.9985_f32, -2444.6746_f32],
    [2364.6821_f32, -2441.9392_f32],
    [2358.529_f32, -2431.588_f32],
    [2360.5078_f32, -2420.0571_f32],
];
pub(super) const ISLAND: &[[f32; 2]] = &[
    [372.27066_f32, -2170.9656_f32],
    [391.8795_f32, -2184.9436_f32],
    [405.87744_f32, -2189.1858_f32],
    [421.96365_f32, -2193.9292_f32],
    [440.63992_f32, -2197.086_f32],
    [463.7615_f32, -2196.4526_f32],
    [485.41425_f32, -2194.583_f32],
    [507.56964_f32, -2190.6257_f32],
    [530.34454_f32, -2185.9336_f32],
    [553.00385_f32, -2179.8882_f32],
    [572.95734_f32, -2174.0764_f32],
    [592.4098_f32, -2170.352_f32],
    [609.039_f32, -2165.5085_f32],
    [626.4041_f32, -2161.283_f32],
    [640.44354_f32, -2158.026_f32],
    [653.01337_f32, -2153.5327_f32],
    [665.0812_f32, -2151.1272_f32],
    [677.0329_f32, -2147.369_f32],
    [687.63104_f32, -2143.7268_f32],
    [707.47437_f32, -2136.5603_f32],
    [719.19476_f32, -2130.095_f32],
    [726.62067_f32, -2121.2742_f32],
    [731.5301_f32, -2099.0374_f32],
    [732.2237_f32, -2083.2986_f32],
    [732.72345_f32, -2066.2075_f32],
    [729.69293_f32, -2050.69_f32],
    [728.6665_f32, -2034.4911_f32],
    [728.03033_f32, -2018.9054_f32],
    [726.7084_f32, -2003.3306_f32],
    [724.9333_f32, -1990.5295_f32],
    [724.5053_f32, -1977.6123_f32],
    [722.7604_f32, -1957.308_f32],
    [718.054_f32, -1936.7155_f32],
    [712.309_f32, -1920.876_f32],
    [708.17725_f32, -1905.8461_f32],
    [704.9393_f32, -1885.558_f32],
    [701.82947_f32, -1867.5183_f32],
    [698.4393_f32, -1848.9424_f32],
    [690.03845_f32, -1830.5745_f32],
    [679.27795_f32, -1816.5026_f32],
    [669.1364_f32, -1801.6948_f32],
    [659.497_f32, -1784.7975_f32],
    [649.006_f32, -1765.9271_f32],
    [641.8055_f32, -1753.5919_f32],
    [636.9639_f32, -1736.9595_f32],
    [632.1225_f32, -1720.3263_f32],
    [627.78326_f32, -1701.6029_f32],
    [625.03125_f32, -1685.4697_f32],
    [621.7768_f32, -1671.4263_f32],
    [619.87646_f32, -1657.2649_f32],
    [618.7116_f32, -1643.7218_f32],
    [619.0176_f32, -1631.4147_f32],
    [617.3503_f32, -1619.961_f32],
    [614.5977_f32, -1603.8257_f32],
    [609.9886_f32, -1589.8978_f32],
    [604.41046_f32, -1572.6427_f32],
    [600.7695_f32, -1562.0417_f32],
    [597.0118_f32, -1550.0863_f32],
    [590.42865_f32, -1537.0115_f32],
    [583.7289_f32, -1522.5818_f32],
    [576.2933_f32, -1507.5337_f32],
    [568.23865_f32, -1493.2212_f32],
    [560.3007_f32, -1480.2634_f32],
    [551.6271_f32, -1466.6868_f32],
    [542.9531_f32, -1453.1102_f32],
    [534.39594_f32, -1440.8882_f32],
    [525.955_f32, -1430.0208_f32],
    [516.1596_f32, -1419.2717_f32],
    [509.07318_f32, -1408.2863_f32],
    [500.63217_f32, -1397.4186_f32],
    [491.5722_f32, -1387.2874_f32],
    [483.36444_f32, -1379.1293_f32],
    [473.06686_f32, -1370.4707_f32],
    [462.0335_f32, -1361.1942_f32],
    [451.73578_f32, -1352.5355_f32],
    [439.23123_f32, -1342.0219_f32],
    [428.19797_f32, -1332.7449_f32],
    [416.4291_f32, -1322.8496_f32],
    [403.18912_f32, -1311.7173_f32],
    [389.9492_f32, -1300.5853_f32],
    [377.44473_f32, -1290.0714_f32],
    [364.86044_f32, -1279.8545_f32],
    [350.75424_f32, -1272.2244_f32],
    [337.00247_f32, -1267.4252_f32],
    [322.77042_f32, -1261.8416_f32],
    [311.70078_f32, -1254.3993_f32],
    [302.4276_f32, -1243.5273_f32],
    [296.01306_f32, -1231.6357_f32],
    [290.7091_f32, -1219.186_f32],
    [284.56335_f32, -1205.382_f32],
    [281.07007_f32, -1191.4569_f32],
    [280.92343_f32, -1175.7235_f32],
    [282.91953_f32, -1157.4288_f32],
    [286.83008_f32, -1140.8767_f32],
    [287.92728_f32, -1128.9851_f32],
    [286.16058_f32, -1113.0494_f32],
    [278.0103_f32, -1099.1083_f32],
    [270.0707_f32, -1087.7003_f32],
    [259.48083_f32, -1074.5468_f32],
    [245.60374_f32, -1060.4211_f32],
    [231.0991_f32, -1043.803_f32],
    [224.35178_f32, -1033.0009_f32],
    [216.59283_f32, -991.4172_f32],
    [201.46146_f32, -990.0095_f32],
    [181.76624_f32, -991.04974_f32],
    [162.423_f32, -996.1565_f32],
    [142.46211_f32, -1002.00024_f32],
    [125.44451_f32, -1010.31775_f32],
    [107.69209_f32, -1018.01624_f32],
    [90.44142_f32, -1032.3682_f32],
    [72.280075_f32, -1068.2651_f32],
    [51.506596_f32, -1089.9575_f32],
    [32.025887_f32, -1103.939_f32],
    [13.388702_f32, -1119.8962_f32],
    [-4.9903955_f32, -1138.1299_f32],
    [-22.77973_f32, -1156.847_f32],
    [-38.58497_f32, -1171.5541_f32],
    [-52.837646_f32, -1183.494_f32],
    [-67.08814_f32, -1196.0636_f32],
    [-81.66084_f32, -1210.9601_f32],
    [-98.4001_f32, -1230.0481_f32],
    [-117.74936_f32, -1250.703_f32],
    [-140.28275_f32, -1267.2683_f32],
    [-160.9086_f32, -1281.9625_f32],
    [-180.06291_f32, -1295.8582_f32],
    [-197.04692_f32, -1309.3599_f32],
    [-213.31801_f32, -1323.3784_f32],
    [-228.59256_f32, -1334.3162_f32],
    [-245.34776_f32, -1343.9777_f32],
    [-262.87305_f32, -1352.9481_f32],
    [-284.29416_f32, -1363.6532_f32],
    [-307.56644_f32, -1376.5345_f32],
    [-331.1203_f32, -1394.1572_f32],
    [-353.67093_f32, -1415.1372_f32],
    [-375.38528_f32, -1438.0569_f32],
    [-393.79834_f32, -1460.0042_f32],
    [-410.9823_f32, -1480.4869_f32],
    [-426.32446_f32, -1498.7739_f32],
    [-441.43143_f32, -1519.7512_f32],
    [-455.4553_f32, -1545.3787_f32],
    [-470.44305_f32, -1567.6986_f32],
    [-485.42966_f32, -1590.0167_f32],
    [-500.03598_f32, -1608.9114_f32],
    [-512.91815_f32, -1624.266_f32],
    [-522.11945_f32, -1635.2329_f32],
    [-533.016_f32, -1642.2802_f32],
    [-546.5996_f32, -1649.5612_f32],
    [-560.79614_f32, -1657.5729_f32],
    [-574.8748_f32, -1666.9292_f32],
    [-589.5661_f32, -1677.0165_f32],
    [-604.2232_f32, -1686.5485_f32],
    [-621.0187_f32, -1698.234_f32],
    [-635.32007_f32, -1713.788_f32],
    [-648.8861_f32, -1729.959_f32],
    [-661.83484_f32, -1745.3942_f32],
    [-669.02454_f32, -1764.4165_f32],
    [-669.9572_f32, -1784.9388_f32],
    [-671.0076_f32, -1804.108_f32],
    [-667.3885_f32, -1822.1898_f32],
    [-662.3001_f32, -1841.5062_f32],
    [-652.1888_f32, -1863.7927_f32],
    [-641.22534_f32, -1888.0481_f32],
    [-630.26215_f32, -1912.303_f32],
    [-617.9483_f32, -1936.4398_f32],
    [-605.6348_f32, -1960.576_f32],
    [-596.02356_f32, -1984.9459_f32],
    [-586.5308_f32, -2007.9628_f32],
    [-577.0381_f32, -2030.9788_f32],
    [-565.696_f32, -2051.791_f32],
    [-554.35425_f32, -2072.6025_f32],
    [-542.39594_f32, -2092.6797_f32],
    [-531.0544_f32, -2113.4905_f32],
    [-520.44775_f32, -2133.6833_f32],
    [-507.75595_f32, -2154.3765_f32],
    [-495.91647_f32, -2173.0999_f32],
    [-484.07697_f32, -2191.8232_f32],
    [-472.2381_f32, -2210.546_f32],
    [-460.39926_f32, -2229.2686_f32],
    [-446.47516_f32, -2248.4915_f32],
    [-429.23294_f32, -2266.7468_f32],
    [-410.63974_f32, -2284.8853_f32],
    [-392.16388_f32, -2301.672_f32],
    [-373.80606_f32, -2317.1074_f32],
    [-356.91675_f32, -2331.308_f32],
    [-343.6989_f32, -2342.4216_f32],
    [-332.684_f32, -2351.683_f32],
    [-311.35934_f32, -2362.0974_f32],
    [-297.49512_f32, -2364.986_f32],
    [-282.77896_f32, -2369.8438_f32],
    [-267.94522_f32, -2376.0532_f32],
    [-256.4304_f32, -2383.2292_f32],
    [-245.53265_f32, -2391.1396_f32],
    [-235.2519_f32, -2399.7837_f32],
    [-225.08833_f32, -2407.0764_f32],
    [-214.80746_f32, -2415.7207_f32],
    [-199.7685_f32, -2432.1235_f32],
    [-186.81535_f32, -2448.0251_f32],
    [-172.01117_f32, -2461.725_f32],
    [-158.79306_f32, -2472.8389_f32],
    [-148.51224_f32, -2481.483_f32],
    [-137.49722_f32, -2490.7444_f32],
    [-128.68521_f32, -2498.1536_f32],
    [-119.87315_f32, -2505.5627_f32],
];
}mod commons{fn north(x: f32) -> f32 {
    (-3421. - (x - 2288.) * 0.24).max(-3437.) - 0.33 * (x - 2450.).max(0.)
}
fn south(x: f32) -> f32 {
    let v = (x - 2284.).max(0.);
    -3229. + v * 0.26 + 0.29 * (v - 55.).max(0.) - 0.33 * (v - 222.).max(0.)
}
pub(super) fn clear(x: f32, z: f32) -> bool {
    (2103.0..2259.).contains(&x) && (-3197.0..-3083.).contains(&z)
        || (2285.0..2623.).contains(&x) && z > north(x) && z < south(x)
}
}
fn inside(poly: &[[f32; 2]], x: f32, z: f32) -> bool {
    let mut hit = false;
    let mut prev = poly[poly.len() - 1];
    for &[u, v] in poly {
        if (v > z) != (prev[1] > z) && x < u + (prev[0] - u) * (z - v) / (prev[1] - v) {
            hit = !hit;
        }
        prev = [u, v];
    }
    hit
}
pub(crate) fn downtown(x: f32, z: f32) -> bool {
    (1440. ..=3330.).contains(&x)
        && (-3900. ..=-2390.).contains(&z)
        && inside(studio06::DOWNTOWN, x, z)
}
pub(super) fn island(x: f32, z: f32) -> bool {
    // The hand-drawn boundary cuts across the western shore and the
    // southern hills. Extend to open water around the connected landmass,
    // leaving the islet beside the bridge and the mainland untouched.
    ((-660.0..=640.0).contains(&x) && (-1760.0..=-850.0).contains(&z))
        || ((640.0..=800.0).contains(&x) && (-1960.0..=-1800.0).contains(&z))
        || ((-675.0..=735.0).contains(&x)
            && (-2510.0..=-985.0).contains(&z)
            && (x < 675.0 || z > -1980.0)
            && inside(studio06::ISLAND, x, z))
}

pub(super) fn reserve(x: f32, z: f32) -> bool {
    commons::clear(x, z) || sky_world::relief::reserved(x, z)
}

}
struct Dice(u32);
impl Dice {
    fn next(&mut self) -> f32 {
        self.0 = self.0.wrapping_mul(1664525).wrapping_add(1013904223);
        (self.0 >> 8) as f32 / 16777216.
    }
}

fn bed(x: f32, z: f32) -> f32 {
    sky_world::relief::surface(x.into(), z.into()) as f32
}
const APRON_CONCRETE: [f32; 4] = [0.36, 0.338, 0.308, 46.];
impl Mesh {
    pub(crate) fn face(&mut self, p: [Vec3; 4], col: [f32; 4], kind: f32) {
        let i = self.vertices.len() as u32;
        let n = (p[1] - p[0])
            .cross(p[2] - p[0])
            .normalize_or_zero()
            .to_array();
        self.vertices.extend(p.map(|v| Vertex {
            p: v.to_array(),
            n,
            paint: col,
            part: kind,
        }));
        self.indices.extend([i, i + 1, i + 2, i, i + 2, i + 3]);
    }
    fn block(&mut self, p: Vec3, d: Vec3, c: [f32; 4], kind: f32) {
        let (x, y, z) = (Vec3::X * d.x * 0.5, Vec3::Y * d.y, Vec3::Z * d.z * 0.5);
        for (a, b) in [(x, z), (-z, x), (-x, -z), (z, -x)] {
            self.face(
                [p + a + b, p + a - b, p + a - b + y, p + a + b + y],
                c,
                kind,
            );
        }
        self.face(
            [p + y - x - z, p + y - x + z, p + y + x + z, p + y + x - z],
            c,
            kind,
        );
    }
}
fn extra_lenses(m:&mut Mesh){
    for side in [-1., 1.] {
        let lens = if side < 0. { [1., 0.004, 0.001, 11.] } else { [0.002, 1., 0.045, 11.] };
        let base = Vec3::new(side * 7.956, -0.192, 1.94);
        m.block(base, Vec3::new(0.242, 0.174, 0.52), lens, 0.);
        let x = Vec3::X * 0.121;
        let z = Vec3::Z * 0.26;
        m.face([base-x-z, base+x-z, base+x+z, base-x+z], lens, 0.);
        let skin = |x: f32, z: f32| {
            Vec3::new(side*x, 0.080-0.051*(x-4.5)-0.05*(z-1.7), z)
        };
        for i in 0..3 {
            let a = 4.45 + 0.94 * i as f32;
            let b = a + 0.83;
            let mut strip = [skin(a,1.654),skin(a,1.746),skin(b,1.746),skin(b,1.654)];
            if side<0. {strip.reverse();}
            m.face(strip, [0.29,0.79,0.88,10.], 0.);
        }
    }
}
const JET:&str="/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/work/f230/graphics/assets/arc09.mesh";
const OUTFIT:&str="/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/work/f230/graphics/assets/outfit.mesh";
const FUSED:&str="/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/work/f230/graphics/assets/atlas152/fused.z";

fn body(frame: &Frame) -> Mat4 {
    let k = ((frame_time(frame.s - 1) + LEAD) * 120.).round() as u32;
    let qa = at((k - 1) as f32 / 120. - LEAD).q.normalize();
    let qb = at(k as f32 / 120. - LEAD).q.normalize();
    let q = qa
        .slerp(if qa.dot(qb) < 0. { -qb } else { qb }, 1.)
        .normalize();
    Mat4::from_quat(q)
}
pub fn decode(data: &[u8]) -> Mesh {
    decode_parts(data, 0..u32::MAX)
}
fn decode_parts(data: &[u8], parts: Range<u32>) -> Mesh {
    assert_eq!(&data[..8], b"ARC09M01");
    let u = |i| u32::from_le_bytes(data[i..i + 4].try_into().unwrap());
    let mut m = Mesh::default();
    let mut cursor = 12;
    for part in 0..u(8) {
        assert_eq!(u(cursor), part);
        let nv = u(cursor + 4) as usize;
        let ni = u(cursor + 8) as usize;
        cursor += 12;
        if !parts.contains(&part) {
            cursor += nv * 44 + ni * 4;
            continue;
        }
        let base = m.vertices.len() as u32;
        for _ in 0..nv {
            m.vertices
                .push(bytemuck::pod_read_unaligned(&data[cursor..cursor + 44]));
            cursor += 44;
        }
        for _ in 0..ni {
            let i = u(cursor);
            assert!((i as usize) < nv);
            m.indices.push(base + i);
            cursor += 4;
        }
    }
    assert_eq!(cursor, data.len());
    m
}

impl Mesh{fn day_site(&mut self,_a:usize,_b:&str,_c:Vec3,_d:u32){}}
mod expansion{use super::{Mesh,Vec3,Vertex};type Finish = [f32; 4];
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

}
mod fleet{use crate as sky_world;// Local Blender frames are +Y up, -Z forward. Only the parked exhibits
// enter the static shadow map.
use super::{decode, Mesh};
use glam::{Quat, Vec3};

pub(super) const BAYS: [f32; 5] = [5500., 5564., 5628., 5692., 5756.];
pub(super) const GATES: [f32; 11] = [
    4920., 4984., 5048., 5112., 5176., 7050., 7114., 7178., 7242., 7306., 7370.,
];
const RESCUE: &[u8] = include_bytes!("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/work/f230/graphics/assets/fleet-rescue.mesh");
const LINER: &[u8] = include_bytes!("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/work/f230/graphics/assets/fleet-liner.mesh");
const WING: &[u8] = include_bytes!("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/work/f230/graphics/assets/fleet-wing.mesh");

impl Mesh {
    fn exhibit(&mut self, bytes: &[u8], position: [f32; 3], yaw: f32) {
        let mut model = decode(bytes);
        let first = self.indices.len();
        let root = self.vertices.len() as u32;
        let turn = Quat::from_rotation_y(yaw);
        for v in &mut model.vertices {
            v.p = (turn * Vec3::from(v.p) + Vec3::from(position)).to_array();
            v.n = (turn * Vec3::from(v.n)).to_array();
            v.part = 90.;
        }
        self.vertices.extend(model.vertices);
        self.indices
            .extend(model.indices.into_iter().map(|i| i + root));
        self.day_site(first, "parked-aircraft", Vec3::from(position), 0);
    }
    pub(super) fn fleet(&mut self) {
        self.exhibit(LINER, [1314.5, 24.10, 6425.], -std::f32::consts::FRAC_PI_2);
        for (gate, z) in GATES.into_iter().enumerate() {
            let first = self.vertices.len();
            self.exhibit(LINER, [1348., 24.18, z], -std::f32::consts::FRAC_PI_2);
            // Reuse the liner's baked panel variation. Identify just the
            // enamel ribbons by palette ratio (tools/fleet.py), leaving
            // cabin glass, engines' metallic rims and lights unchanged.
            let (dark, bright) = match gate % 5 {
                0 | 3 => continue,
                1 => ([0.63, 0.085, 0.025], [0.98, 0.4, 0.045]),
                2 => ([0.107, 0.074, 0.33], [0.56, 0.39, 0.86]),
                _ => ([0.033, 0.38, 0.21], [0.39, 0.78, 0.25]),
            };
            for v in &mut self.vertices[first..] {
                let [r, g, b, k] = v.paint;
                if k != 1. || b <= 0. || r >= 0.03 * b {
                    continue;
                }
                let ratio = g / b;
                let (tint, level) = if (ratio - 0.255 / 0.382).abs() < 0.001 {
                    (dark, b / 0.382)
                } else if (ratio - 0.56 / 0.675).abs() < 0.001 {
                    (bright, b / 0.675)
                } else {
                    continue;
                };
                v.paint = [tint[0] * level, tint[1] * level, tint[2] * level, k];
            }
        }
        for (i, z) in BAYS.into_iter().enumerate() {
            self.exhibit(
                if i == 0 || i == 4 { RESCUE } else { LINER },
                [630., 24.10, z],
                -std::f32::consts::FRAC_PI_2,
            );
        }
        self.exhibit(RESCUE, [660., 24.10, 6070.], 0.);
        if true {
            for z in [5135., 5163.] {
                self.exhibit(RESCUE, [638., 24.10, z], -1.35);
            }
            // Open freight hall faces west. Keep the noses just inside the sill.
            for z in [5451., 5489.] {
                self.exhibit(WING, [1331., 24.10, z], std::f32::consts::FRAC_PI_2);
            }
        } else {
            self.exhibit(WING, [660., 24.10, 6190.], 0.);
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn packed_models_have_contact_at_the_main_airport() {
        for data in [LINER, RESCUE, WING] {
            let mesh = decode(data);
            let lowest = mesh
                .vertices
                .iter()
                .map(|v| v.p[1])
                .fold(f32::INFINITY, f32::min);
            assert!(lowest.abs() < 0.12, "contact {lowest}");
            assert!(mesh
                .vertices
                .iter()
                .all(|v| Vec3::from(v.n).is_normalized()));
        }
        let mut m = Mesh::default();
        m.fleet();
        assert!(m
            .vertices
            .iter()
            .all(|v| v.part == 90. && (v.p[2] - 6200.).abs() < 1800.));
    }
}
}
mod lodge{use crate as sky_world;// Halfmoon Point, west lake. Positions use the crest of the peninsula as
// origin. North-facing balconies look across the lake over the landing.
use super::{bed, Mesh, Vec3};
mod cable{// Halfmoon summit line. Chainage follows the plan view in metres.
// The surveyed heights are at the cable, not at the tower foot.
use super::{bed, Mesh, Tint, Vec3, BRASS, CHAR, CREAM, GLASS, PINE, ROCK};
use std::f32::consts::{PI, TAU};
const STEEL: Tint = [0.12, 0.157, 0.162, 0.];
const RED: Tint = [0.71, 0.084, 0.029, 0.];
const START: Vec3 = Vec3::new(-7968., 0., 5088.);
const FORWARD: Vec3 = Vec3::new(-0.36, 0., 0.9329523);
const SIDE: Vec3 = Vec3::new(0.9329523, 0., 0.36);
const UP: Vec3 = Vec3::Y;
const ROUTE: [(f32, f32); 10] = [
    (0., 770.),
    (188., 797.),
    (345., 844.),
    (444., 870.),
    (670., 874.),
    (940., 851.),
    (1095., 837.),
    (1220., 838.),
    (1340., 844.),
    (1380., 845.),
];
const LANE: f32 = 4.6;
fn at(s: f32, w: f32, y: f32) -> Vec3 {
    START + FORWARD * s + SIDE * w + UP * y
}
pub(super) fn reserve(x: f32, z: f32) -> bool {
    let v = Vec3::new(x, 0., z) - START;
    if !(-62.0..=1325.).contains(&v.z) {
        return false;
    }
    let s = v.dot(FORWARD);
    let w = v.dot(SIDE).abs();
    ((-22.0..=1403.).contains(&s)
        && w < if !(28.0..1350.).contains(&s) {
            23.
        } else {
            14.
        })
        || ((-7982.0..=-7931.).contains(&x) && (5027.0..=5090.).contains(&z))
}
fn ground(p: Vec3) -> f32 {
    bed(p.x, p.z)
}
// Face order follows the same basis as Mesh::block, including the
// underside as the lift is visible from below.
fn prism(m: &mut Mesh, p: Vec3, x: Vec3, y: Vec3, z: Vec3, c: Tint, k: f32) {
    for (a, b, d) in [(x, z, y), (z, y, x), (y, x, z)] {
        for side in [-1., 1.] {
            let q = p + d * side;
            let a = a * side;
            m.face([q - a - b, q - a + b, q + a + b, q + a - b], c, k);
        }
    }
}
fn slab(m: &mut Mesh, p: Vec3, d: [f32; 3], c: Tint, k: f32) {
    prism(
        m,
        p,
        SIDE * (d[0] * 0.5),
        UP * (d[1] * 0.5),
        FORWARD * (d[2] * 0.5),
        c,
        k,
    )
}
fn beam(m: &mut Mesh, a: Vec3, b: Vec3, r: f32, c: Tint) {
    let dir = (b - a).normalize();
    let x = dir
        .cross(if dir.y.abs() > 0.97 { SIDE } else { UP })
        .normalize();
    let z = x.cross(dir);
    prism(m, (a + b) * 0.5, x * r, (b - a) * 0.5, z * r, c, 3.);
}
fn footing(m: &mut Mesh, p: Vec3, r: f32) {
    let mut min = ground(p);
    for a in [-r, r] {
        for b in [-r, r] {
            min = min.min(ground(p + SIDE * a + FORWARD * b));
        }
    }
    let h = p.y - min + 0.62;
    debug_assert!(h > 0.);
    slab(m, p - UP * h * 0.5, [r * 2., h, r * 2.], ROCK, 3.);
}
fn tower(m: &mut Mesh, s: f32, y: f32) {
    let crest = at(s, 0., y - 1.43);
    let base = ground(crest) + 4.;
    let foot = at(s, 0., base);
    footing(m, foot, 1.95);
    beam(m, foot, crest, 0.65, STEEL);
    for t in [-1., 1.] {
        let head = crest + SIDE * (t * LANE);
        beam(m, crest - UP * 4.2, head, 0.19, STEEL);
        let axle = head + UP * 0.98;
        beam(m, head, axle, 0.2, STEEL);
        beam(m, axle - SIDE * 0.53, axle + SIDE * 0.53, 0.11, CREAM);
        // Flanged sheave turns about the transverse axle.
        let rim = |i: usize| {
            let (sn, cs) = (i as f32 * TAU / 8.).sin_cos();
            axle + (FORWARD * cs + UP * sn) * 0.45
        };
        for i in 0..8 {
            beam(m, rim(i), rim(i + 1), 0.087, CHAR);
            if i % 2 == 0 {
                beam(m, axle, rim(i), 0.05, RED);
            }
        }
    }
    slab(m, crest, [11.6, 0.51, 0.84], STEEL, 3.);
    slab(m, crest + UP * 0.57, [0.56, 0.76, 0.56], BRASS, 4.);
    // Maintenance ladder and spaced safety bands.
    let n = ((crest.y - base) / 1.32) as usize;
    for i in 0..n {
        let p = foot + UP * (0.6 + i as f32 * 1.32);
        slab(m, p + FORWARD * 0.72, [0.92, 0.084, 0.22], CREAM, 3.);
    }
}
fn station(m: &mut Mesh, s: f32, y: f32, d: f32) {
    let p = at(s, 0., y);
    let deck = p - UP * 8.;
    for w in [-8., 0., 8.] {
        for v in [-6., 0., 6.] {
            let top = deck + SIDE * w + FORWARD * v;
            footing(m, top, 1.08);
            if w.abs() > 1. && v.abs() > 1. {
                beam(m, top, p + SIDE * w + FORWARD * v + UP * 1.4, 0.29, STEEL);
            }
        }
    }
    slab(m, deck, [19., 0.68, 16.], ROCK, 3.);
    // A glazed ticket pavilion and open boarding aisles straddle the
    // bullwheel. Positive d points out of each station along the route.
    let lobby = deck + UP * 2.5 + FORWARD * (d * 1.5);
    slab(m, lobby, [4.3, 4.6, 11.7], PINE, 85.);
    slab(m, lobby + UP * 0.5, [4.5, 1.8, 11.9], GLASS, 8.);
    slab(m, lobby + UP * 2.45, [5.25, 0.35, 12.4], RED, 9.);
    for t in [-1., 1.] {
        let edge = p + SIDE * (7.9 * t);
        slab(m, edge - UP * 6.2, [0.28, 3., 12.], CREAM, 3.);
        slab(m, edge + UP * 1.41, [1.4, 0.36, 16.3], PINE, 85.);
        for v in [-5., 0., 5.] {
            let drop = edge + FORWARD * v;
            beam(m, drop + UP * 1.4, drop - UP * 2.3, 0.09, STEEL);
            slab(
                m,
                edge + FORWARD * v - UP * 2.3,
                [0.62, 0.52, 0.51],
                BRASS,
                4.,
            );
        }
    }
    if d < 0. {
        // Timber viewing deck on the downhill side of the upper terminal.
        let ledge = deck + SIDE * 13.;
        slab(m, ledge, [7., 0.62, 12.8], PINE, 85.);
        for t in [-1., 1.] {
            let root = deck + SIDE * 8. + FORWARD * (5. * t);
            footing(m, root + SIDE * 6.8, 0.6);
            beam(m, root - UP * 8., root + SIDE * 7.6, 0.26, STEEL);
            beam(
                m,
                ledge + SIDE * 3.32 + UP * 1.6 + FORWARD * (6. * t),
                ledge - SIDE * 3.48 + UP * 1.6 + FORWARD * (6. * t),
                0.084,
                CREAM,
            );
        }
        for i in -4..=4 {
            let p = ledge + SIDE * 3.32 + FORWARD * (i as f32 * 1.5);
            beam(m, p, p + UP * 1.6, 0.07, STEEL);
        }
        beam(
            m,
            ledge + SIDE * 3.32 + UP * 1.6 + FORWARD * 6.,
            ledge + SIDE * 3.32 + UP * 1.6 - FORWARD * 6.,
            0.084,
            CREAM,
        );
        for z in [-2.65, 2.65] {
            let stand = ledge + FORWARD * z;
            slab(m, stand + UP * 0.94, [0.24, 1.5, 0.24], STEEL, 3.);
            for s in [-1., 1.] {
                let tube = stand + FORWARD * (s * 0.135) + UP * 1.8;
                beam(
                    m,
                    tube - SIDE * 0.27,
                    tube + SIDE * 0.47 - UP * 0.21,
                    0.115,
                    CREAM,
                );
            }
        }
    }
    slab(m, p + UP * 1.76, [20., 0.59, 17.6], STEEL, 9.);
    slab(m, p + UP * 2.15, [19.9, 0.2, 17.5], RED, 9.);
    beam(m, p - UP * 1.7, p + UP * 1.65, 0.39, STEEL);
    let rim = |i: usize| {
        let (sn, cs) = (i as f32 * PI / 12.).sin_cos();
        p + (SIDE * cs - FORWARD * (d * sn)) * LANE
    };
    for i in 0..24 {
        beam(m, rim(i), rim(i + 1), 0.19, STEEL);
        if i % 3 == 0 {
            beam(m, p, rim(i), 0.14, CREAM);
        }
    }
}
fn car(m: &mut Mesh, p: Vec3, odd: bool) {
    let base = p - UP * 3.32;
    let paint = if odd { RED } else { [0.95, 0.52, 0.049, 0.] };
    // The clip stays on the cable, with a short overlap into the swaying roof.
    beam(m, p, base + UP * 1.42, 0.12, STEEL);
    slab(m, p, [0.46, 0.44, 0.78], CHAR, 3.);
    slab(m, base + UP * 1.48, [3.34, 0.34, 3.83], CREAM, 88.);
    slab(m, base + UP * 0.42, [3.08, 1.64, 3.52], GLASS, 88.);
    slab(m, base - UP * 0.91, [3.21, 1.07, 3.68], paint, 88.);
    slab(m, base - UP * 1.54, [2.88, 0.24, 3.3], CHAR, 88.);
    for w in [-1.50, 1.50] {
        for v in [-1.71, 0., 1.71] {
            slab(
                m,
                base + SIDE * w + FORWARD * v + UP * 0.46,
                [0.165, 1.8, 0.16],
                paint,
                88.,
            );
        }
    }
}
fn cable(a: (f32, f32), b: (f32, f32), t: f32, w: f32) -> Vec3 {
    let sag = (b.0 - a.0) * 0.034 * 4. * t * (1. - t);
    at(a.0 + (b.0 - a.0) * t, w, a.1 + (b.1 - a.1) * t - sag)
}
pub(super) fn build(m: &mut Mesh) {
    for &(s, y) in &ROUTE[1..ROUTE.len() - 1] {
        tower(m, s, y)
    }
    station(m, ROUTE[0].0, ROUTE[0].1, 1.);
    station(m, ROUTE[9].0, ROUTE[9].1, -1.);
    for (i, span) in ROUTE.windows(2).enumerate() {
        let (a, b) = (span[0], span[1]);
        for sign in [-1., 1.] {
            let point = |k: usize| cable(a, b, k as f32 / 12., sign * LANE);
            for j in 0..12 {
                beam(m, point(j), point(j + 1), 0.079, CHAR);
            }
            if b.0 - a.0 >= 80. {
                // Keep the complete cabin inside one 32 m shader phase bin.
                let j = if sign > 0. { 4 } else { 8 };
                let q = point(j);
                let d = (q - START).dot(FORWARD);
                let q = if (d.rem_euclid(32.) - 16.).abs() < 2.4 {
                    q.lerp(point(j + 1), 3.6 * 12. / (b.0 - a.0))
                } else {
                    q
                };
                car(m, q, i % 2 == 0);
            }
        }
    }
    // Stone stairs bridge the height difference between the path and
    // the lower boarding deck on the lake side.
    for j in 0..21 {
        let t = (j as f32 + 0.5) / 21.;
        let top = at(-15.35 + 7.35 * t, 0., 756.1 + 6.24 * t);
        let height = top.y - ground(top) + 1.2;
        slab(m, top - UP * height * 0.5, [3.5, height, 0.351], ROCK, 3.);
    }
    // Path begins behind the main hall and winds past the firs to the station.
    for i in 0..44 {
        let t = (i as f32 + 0.5) / 44.;
        let mut p = Vec3::new(
            -7943. - 19.5 * t - 2.6 * (t * TAU).sin(),
            0.,
            5029. + 44.76 * t,
        );
        p.y = ground(p) + 0.33;
        m.block(p - UP * 1.24, Vec3::new(2.94, 1.24, 1.018), ROCK, 3.);
        if i % 7 == 3 {
            m.block(p + Vec3::X * 1.18, Vec3::new(0.17, 1.3, 0.17), CHAR, 85.);
            m.block(p + Vec3::X * 1.18 + UP * 1.3, Vec3::splat(0.36), BRASS, 4.);
        }
    }
}
#[cfg(test)]
pub(super) fn survey(out: &mut impl std::io::Write) {
    for (s, h) in ROUTE {
        let p = at(s, 0., h);
        writeln!(out, "cable {} {} {}", p.x, p.z, p.y).unwrap();
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn platforms_clear_rock_and_pile_tips_reach_ground() {
        for &(s, y) in &[ROUTE[0], ROUTE[9]] {
            for w in -9..=9 {
                for v in -8..=8 {
                    let p = at(s + v as f32, w as f32, y - 8.34);
                    assert!(p.y > ground(p), "deck cuts into slope {p}");
                }
            }
        }
        for &(s, y) in &ROUTE {
            let mut m = Mesh::default();
            let p = at(s, 0., y);
            footing(&mut m, p, 1.95);
            let mut count = 0;
            for v in m.vertices {
                let q = Vec3::from(v.p);
                if q.y < y - 1. {
                    assert!(q.y < ground(q), "floating pier {q}");
                    count += 1;
                }
            }
            assert!(count >= 4);
        }
    }
    #[test]
    fn route_has_lateral_and_vertical_clearance() {
        let mut mesh = Mesh::default();
        build(&mut mesh);
        assert!(mesh.indices.len() / 3 < 18_640);
        let mut cars = 0;
        for v in &mesh.vertices {
            let p = Vec3::from(v.p);
            assert!(reserve(p.x, p.z), "tree exclusion {p}");
            assert!(Vec3::from(v.n).is_normalized(), "bad normal {p}");
            assert!(p.z > 5028., "building {p}");
            if v.part == 88. {
                cars += 1;
                let q = p - START;
                assert!(p.y - ground(p) > 2.5, "car {p}");
                assert!(q.dot(SIDE).abs() > 2.7, "tower axis {p}");
                for &(s, _) in &ROUTE {
                    assert!(
                        (q.dot(FORWARD) - s).abs() > 18.,
                        "station / tower overlap {p}"
                    );
                }
            }
        }
        assert_eq!(cars, 16 * 10 * 24);
        let phase = |v: &super::super::super::Vertex| {
            ((Vec3::from(v.p) - START).dot(FORWARD) / 32.).round()
        };
        let panels: Vec<_> = mesh.vertices.iter().filter(|v| v.part == 88.).collect();
        for car in panels.chunks_exact(240) {
            assert!(
                car.iter().all(|v| phase(v) == phase(car[0])),
                "split sway phase"
            );
        }
        for span in ROUTE.windows(2) {
            for i in 0..=320 {
                for side in [-6.6, -4.6, -2.6, 2.6, 4.6, 6.6] {
                    let p = cable(span[0], span[1], i as f32 / 320., side);
                    assert!(p.y - ground(p) > 8., "terrain too close to cable {p}");
                }
            }
        }
    }
}
}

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
}
mod airfield{use crate as sky_world;// Airport seen in SkyArcWeb, refitted for the wider native taxiways in
// graphics/Airport.blend. Runway distances and luminaire spacing are native.
use super::{Dice, Mesh, Vec3, Vertex};
use sky_world::FIELD;
mod concourse{// Satellite terminal and apron furniture. Gate numbers, airliner axes
// and jet bridges follow the same surveyed stand spacing.
use super::super::{expansion::trim, fleet::GATES};
use super::{Mesh, Vec3, FIXTURE};

type Paint = [f32; 4];
const ROOF: Paint = [0.72, 0.75, 0.77, 33.];
const TIN: Paint = [0.33, 0.392, 0.435, 0.];
const PANE: Paint = [0.034, 0.083, 0.11, 34.];
const RUBBER: Paint = [0.024, 0.028, 0.037, 0.];
const SIGNAL: Paint = [0.92, 0.29, 0.019, 0.];
const LIGHT: Paint = [1., 0.694, 0.36, 47.];
const WHITE: Paint = [0.918, 0.918, 0.85, 0.];
const YELLOW: Paint = [0.969, 0.564, 0.035, 0.];
const RED: Paint = [0.72, 0.049, 0.023, 0.];
use super::super::APRON_CONCRETE;

fn stripe(m: &mut Mesh, p: Vec3, dx: f32, dz: f32, color: Paint) {
    let x = Vec3::X * dx * 0.5;
    let z = Vec3::Z * dz * 0.5;
    m.face([p - x - z, p - x + z, p + x + z, p + x - z], color, 3.52);
}

// Landside transfer hall. A continuous gallery links the staggered gates,
// with folded, standing-seam roof shells over each central check-in bay.
fn hall(m: &mut Mesh, z: f32, length: f32) {
    let base = Vec3::new(1454., 24.07, z);
    let first = m.vertices.len();
    let mut piece = |x, y, t, w, h, l, c| trim(m, base + Vec3::new(x, y, t), Vec3::new(w, h, l), c);
    piece(-21., 4., 0., 20., 8., length, TIN);
    piece(-21., 10.2, 0., 20., 4.4, length, PANE);
    piece(-21., 12.7, 0., 21., 0.6, length + 1., ROOF);
    piece(0., 6., 0., 48., 12., length - 36., TIN);
    piece(0., 15., 0., 48., 6., length - 36., PANE);
    piece(0., 18., 0., 53., 0.84, length - 30., ROOF);
    piece(27., 6., 0., 10., 0.8, length - 38., ROOF);
    piece(25., 5.55, 0., 4., 0.32, length - 40., LIGHT);
    for sign in [-1., 1.] {
        piece(0., 18.6, sign * (length * 0.5 - 63.), 32., 0.66, 51., PANE);
        for i in 0..6 {
            let p = sign * (length * 0.5 - 42. - i as f32 * 8.);
            piece(0., 19., p, 33., 0.55, 0.46, TIN);
        }
    }
    for k in -9..=9 {
        let t = k as f32 * (length - 46.) / 18.;
        piece(29., 3., t, 0.68, 6., 0.68, TIN);
        piece(24., 12., t, 0.9, 12., 0.8, ROOF);
    }
    piece(-5., 22., 0., 57., 8., 158., PANE);
    for i in -8..=8 {
        let t = i as f32 * 9.;
        piece(-33.7, 22., t, 1., 8., 0.84, TIN);
        piece(-34., 19., t, 0.9, 0.52, 7.9, LIGHT);
    }
    for v in &mut m.vertices[first..] {
        v.part = 3.53;
    }
    // Three crowned bays, separated by translucent roof lights.
    for bay in [-1., 0., 1.] {
        for k in 0..12 {
            let profile = |i: i32| {
                let t = i as f32 / 6. - 1.;
                let y = 26.1 + (1. - t * t) * (if bay == 0. { 12. } else { 8. });
                base + Vec3::new(-8., y, 52. * bay + 26. * t)
            };
            let a = profile(k);
            let b = profile(k + 1);
            let x = Vec3::X * 39.;
            let tone = if (4..8).contains(&k) { PANE } else { ROOF };
            m.face([a - x, b - x, b + x, a + x], tone, 3.53);
            for s in [-1., 1.] {
                let x = x * s;
                let wall = [
                    a + x,
                    b + x,
                    (b + x).with_y(base.y + 25.),
                    (a + x).with_y(base.y + 25.),
                ];
                m.face(
                    if s > 0. {
                        wall
                    } else {
                        [wall[3], wall[2], wall[1], wall[0]]
                    },
                    TIN,
                    3.53,
                );
            }
            if k % 2 == 0 {
                trim(m, a + Vec3::Y * 0.16, Vec3::new(79., 0.48, 0.46), ROOF);
            }
        }
    }
    // A loop curb for cabs and shuttle buses, flanked by covered stops.
    for s in [-1., 1.] {
        stripe(
            m,
            base + Vec3::new(47. + s * 7., 0.126, 0.),
            0.38,
            length - 40.,
            WHITE,
        );
        for i in -4..=4 {
            let t = i as f32 * (length - 68.) / 8.;
            let p = base + Vec3::new(61., 0., t);
            trim(
                m,
                p + Vec3::new(s * 2., 2.1, 0.),
                Vec3::new(0.44, 4.2, 0.44),
                TIN,
            );
            if s > 0. {
                trim(m, p + Vec3::Y * 4.4, Vec3::new(7., 0.52, 21.), ROOF);
                if i % 3 != 0 {
                    shuttle(m, p - Vec3::X * 6., i % 2 == 0);
                }
            }
        }
    }
    stripe(
        m,
        base + Vec3::new(47., 0.09, 0.),
        21.,
        length - 34.,
        [0.095, 0.109, 0.122, 48.],
    );
}

// Two axle airside bus or catering van. Local direction +Z.
fn shuttle(m: &mut Mesh, p: Vec3, bus: bool) {
    let l = if bus { 11. } else { 6.2 };
    let mut piece = |x, y, z, w, h, d, c| trim(m, p + Vec3::new(x, y, z), Vec3::new(w, h, d), c);
    for s in [-1., 1.] {
        piece(0., 0.46, s * l * 0.32, 2.54, 0.84, 0.91, RUBBER);
    }
    piece(0., 1.02, 0., 2.42, 1.1, l, ROOF);
    piece(
        0.,
        1.45,
        0.,
        2.46,
        0.32,
        l + 0.03,
        if bus { SIGNAL } else { TIN },
    );
    piece(0., 2.18, 0., 2.42, 1.20, l, PANE);
    piece(0., 2.94, 0., 2.46, 0.32, l, ROOF);
    piece(0., 3.26, -0.78, 1.64, 0.39, 2.6, TIN);
    if bus {
        for i in -3..=3 {
            piece(0., 2.2, i as f32 * 1.36, 2.46, 1.19, 0.09, FIXTURE);
        }
    } else {
        piece(0., 2.22, -0.94, 2.49, 2.36, 4.42, WHITE);
    }
}

fn stand(m: &mut Mesh, i: usize, z: f32) {
    let p = Vec3::new(1348., 24.07, z);
    let end = if i % 2 == 0 { 1384. } else { 1395. };
    // Numbered lead-in line, clearance edges and crossing for ground crew.
    let mark = |m: &mut Mesh, x, y, t, w, d, c| stripe(m, p + Vec3::new(x, y, t), w, d, c);
    for s in [-1., 1.] {
        mark(m, -3., 0.135, s * 24., 66., 0.42, RED);
        mark(m, -3., 0.137, s * 24.58, 66., 0.29, WHITE);
        mark(m, 29., 0.142, s * 13., 0.36, 22., RED);
        for j in 0..6 {
            mark(m, 25., 0.135, s * (8. + j as f32 * 2.7), 7., 0.36, YELLOW);
        }
    }
    for j in 0..5 {
        mark(
            m,
            8. + j as f32 * 1.45,
            0.175,
            0.,
            0.22,
            5. - j as f32 * 0.46,
            YELLOW,
        );
    }
    mark(m, -26., 0.13, 0., 7., 7., [0.067, 0.072, 0.083, 48.]);
    // Seven-segment stand numbers, read from a cockpit facing the terminal.
    let n = i + 1;
    for (j, digit) in [n / 10, n % 10].into_iter().enumerate() {
        let mask = [63, 6, 91, 79, 102, 109, 125, 7, 127, 111][digit];
        for (k, (dx, dz)) in [
            (2., 0.),
            (1., 1.),
            (-1., 1.),
            (-2., 0.),
            (-1., -1.),
            (1., -1.),
            (0., 0.),
        ]
        .into_iter()
        .enumerate()
        {
            if mask & (1 << k) != 0 {
                let (w, d) = if dz == 0. { (0.39, 2.36) } else { (1.77, 0.39) };
                mark(
                    m,
                    -26. + dx,
                    0.188,
                    (j as f32 - 0.5) * 3.1 + dz,
                    w,
                    d,
                    YELLOW,
                );
            }
        }
    }
    for j in -3..=3 {
        mark(m, 31. + 0.82 * j as f32, 0.14, 5., 0.51, 6., WHITE);
    }
    let first = m.vertices.len();
    let mut part = |x, y, t, w, h, d, c| trim(m, p + Vec3::new(x, y, t), Vec3::new(w, h, d), c);
    let span = end - 1361.;
    part(13. + span * 0.5, 5.02, -7., span, 1.65, 4.06, PANE);
    for j in 0..9 {
        part(
            13. + span * (j as f32 / 9.),
            5.04,
            -7.,
            0.28,
            2.,
            4.22,
            ROOF,
        );
    }
    part(13., 4.8, -2.21, 3.06, 3.24, 0.61, RUBBER);
    part(13., 6.83, -4.9, 3.92, 0.41, 6.12, ROOF);
    part(12.11, 1.85, -7., 0.41, 3.7, 0.62, TIN);
    part(12.11, 0.47, -7., 1.14, 0.93, 1.55, RUBBER);
    part(16., 6.08, -9.185, 3.6, 1.45, 0.22, YELLOW);
    // Baggage tractor with a short train of linked carts on the clear side.
    // Half-span is 18.79 m. Each train has a half-width of 0.97 m;
    // reserve 1.74 m to the tip and 1.50 m to the red boundary at 24 m.
    let t = if i % 2 == 0 { 21.5 } else { -21.5 };
    part(7.8, 0.52, t, 17., 0.18, 0.27, TIN);
    for k in 0..5 {
        let x = k as f32 * 3.9;
        for s in [-1., 1.] {
            part(x + s * 1.06, 0.35, t, 0.55, 0.62, 1.94, RUBBER);
        }
        part(x, 0.77, t, 3.47, 0.39, 1.79, FIXTURE);
        part(
            x,
            1.36,
            t,
            3.19,
            0.99,
            1.69,
            if k == 4 { SIGNAL } else { TIN },
        );
        if k == 4 {
            part(x + 0.38, 2.23, t, 1.38, 1.06, 1.67, PANE);
            part(x + 0.38, 2.79, t, 1.58, 0.15, 1.83, WHITE);
        } else if (k + i) % 3 != 0 {
            part(x, 2.06, t, 2.65, 0.52, 1.48, ROOF);
        }
    }
    // At day and night, the mast is easy to pick out from across the strip.
    part(26., 10., -22., 0.57, 20., 0.57, TIN);
    part(26., 20.2, -22., 1.2, 0.7, 6.3, FIXTURE);
    for k in -2..=2 {
        part(25.32, 20.12, -22. + k as f32 * 1.25, 0.32, 0.7, 1.07, LIGHT);
    }
    for v in &mut m.vertices[first..] {
        v.part = 3.52;
    }
    shuttle(m, p + Vec3::new(21., 0.07, 12.), i % 3 == 1);
    if i % 2 == 0 {
        shuttle(m, p + Vec3::new(9., 0.07, -14.), false);
    }
}

pub(super) fn build(m: &mut Mesh) {
    for (x, z, color) in [
        // Offset along the first stand to clear the south cross-taxi fillet.
        (1324.8, 5855., SIGNAL),
        (1325., 5917., [0.019, 0.28, 0.51, 0.]),
        (1328., 5979., RED),
        (1322., 6055., [0.04, 0.33, 0.29, 0.]),
        (1325., 6335., SIGNAL),
        (1322., 6515., [0.022, 0.13, 0.37, 0.]),
    ] {
        let first = m.indices.len();
        regional(m, x, z, color);
        m.day_site(first, "airport-regional", Vec3::new(x, 24.1, z), 0);
    }
    for (z, length) in [(5048., 320.), (7210., 384.)] {
        let first = m.indices.len();
        hall(m, z, length);
        m.day_site(first, "airport-hall", Vec3::new(1454., 24.07, z), 0);
        // Continuous apron over the service grid. Stop beyond the taxiway fillet.
        m.block(
            Vec3::new(1348., 23.96, z),
            Vec3::new(78., 0.22, length),
            APRON_CONCRETE,
            3.53,
        );
        for i in 0..(length as i32 / 8) {
            stripe(
                m,
                Vec3::new(1312., 24.21, z - length * 0.5 + 4. + i as f32 * 8.),
                0.3,
                4.,
                WHITE,
            );
        }
    }
    for (i, z) in GATES.into_iter().enumerate() {
        let first = m.indices.len();
        stand(m, i, z);
        m.day_site(first, "airport-stand", Vec3::new(1348., 24.1, z), 0);
    }
}

// Regional stands along the original halls have only 42 m of apron depth.
// A separate short regional jet fits the jetway while the larger 42 remains
// at the deeper satellite berths. All dimensions here are in metres.
fn regional(m: &mut Mesh, gate_x: f32, z: f32, accent: Paint) {
    let p = Vec3::new(gate_x - 9., 24.1, z);
    let fin = [accent[0], accent[1], accent[2], 0.];
    let far = 3.53;
    let fuselage = |x: f32, h: f32, r: f32, i: i32| {
        let (s, c) = (i as f32 * std::f32::consts::TAU / 12.).sin_cos();
        p + Vec3::new(x, h + r * c, r * s)
    };
    let sections = [
        (-13.2, 3.4, 0.12),
        (-10., 3., 0.81),
        (-7., 2.68, 1.26),
        (8.7, 2.68, 1.26),
        (10., 2.58, 1.09),
        (11.35, 2.26, 0.58),
        (12., 2.22, 0.034),
    ];
    for (j, ab) in sections.windows(2).enumerate() {
        let [(x, h, r), (a, b, c)] = [ab[0], ab[1]];
        for i in 0..12 {
            let paint = if j == 0 {
                fin
            } else if j == 4 && (i < 2 || i >= 10) {
                PANE
            } else if i == 4 || i == 7 {
                fin
            } else if (5..=6).contains(&i) {
                TIN
            } else {
                WHITE
            };
            m.face(
                [
                    fuselage(x, h, r, i),
                    fuselage(x, h, r, i + 1),
                    fuselage(a, b, c, i + 1),
                    fuselage(a, b, c, i),
                ],
                paint,
                far,
            );
        }
    }
    for s in [-1., 1.] {
        let q = |x, y, t| p + Vec3::new(x, y, s * t);
        // Shell on both sides of each lifting surface keeps the silhouette
        // intact when approaching the stand from either direction.
        let mut panel = |v: [Vec3; 4], paint| {
            m.face(v, paint, far);
            m.face([v[3], v[2], v[1], v[0]], paint, far);
        };
        panel(
            [
                q(-2.9, 1.96, 0.77),
                q(1.9, 1.93, 0.77),
                q(-3.33, 2.66, 11.5),
                q(-4.93, 2.72, 11.5),
            ],
            ROOF,
        );
        panel(
            [
                q(-4.93, 2.72, 11.5),
                q(-3.33, 2.66, 11.5),
                q(-4., 3.8, 11.9),
                q(-4.75, 3.85, 11.9),
            ],
            fin,
        );
        panel(
            [
                q(-12.5, 6.8, 0.),
                q(-10., 6.8, 0.),
                q(-12.38, 6.95, 4.4),
                q(-13.62, 6.95, 4.4),
            ],
            ROOF,
        );
        panel(
            [
                q(-11.95, 3.4, 0.09),
                q(-7.2, 3.43, 0.09),
                q(-10.68, 6.84, 0.09),
                q(-12.57, 6.84, 0.09),
            ],
            fin,
        );
        for j in 0..19 {
            let x = -5.6 + j as f32 * 0.73;
            panel(
                [
                    q(x, 2.75, 1.255),
                    q(x + 0.34, 2.75, 1.255),
                    q(x + 0.34, 3.16, 1.15),
                    q(x, 3.16, 1.15),
                ],
                PANE,
            );
        }
        trim(m, q(-1.25, 0.53, 1.7), Vec3::new(0.21, 1.43, 0.21), FIXTURE);
        trim(m, q(-1.25, 0.36, 1.7), Vec3::new(0.82, 0.72, 0.63), RUBBER);
        trim(m, q(-7.6, 3.12, 1.4), Vec3::new(1.7, 0.31, 1.4), ROOF);
        let fan = |x: f32, i: i32, r: f32| {
            let (sn, cs) = (i as f32 * std::f32::consts::TAU / 10.).sin_cos();
            q(x, 3.12 + r * cs, 2.02 + r * sn)
        };
        for i in 0..10 {
            for (x, r, u, t, paint) in [
                (-9.7, 0.43, -8.7, 0.64, TIN),
                (-8.7, 0.64, -5.98, 0.66, fin),
                (-5.98, 0.66, -5.99, 0.03, RUBBER),
            ] {
                let a = [
                    fan(x, i, r),
                    fan(x, i + 1, r),
                    fan(u, i + 1, t),
                    fan(u, i, t),
                ];
                m.face(
                    if s > 0. { a } else { [a[3], a[2], a[1], a[0]] },
                    paint,
                    far,
                );
            }
        }
    }
    trim(
        m,
        p + Vec3::new(8.6, 0.77, 0.),
        Vec3::new(0.2, 1.48, 0.21),
        TIN,
    );
    trim(
        m,
        p + Vec3::new(8.6, 0.25, 0.),
        Vec3::new(0.52, 0.5, 0.47),
        RUBBER,
    );
    trim(
        m,
        p + Vec3::new(9., 3.25, 2.34),
        Vec3::new(2.12, 2.13, 2.55),
        FIXTURE,
    );
}
}


const FIXTURE: [f32; 4] = [0.085, 0.114, 0.148, 0.];
const WHITE: [f32; 4] = [1., 0.94, 0.79, 1.];
const AMBER: [f32; 4] = [1., 0.66, 0.08, 1.];
const BLUE: [f32; 4] = [0.08, 0.38, 1., 1.];

impl Mesh {
    /// Single startup expansion from local panels into existing scenery
    /// tiles. The packed RGB channels are square roots of linear albedo.
    fn terminal(&mut self) {
        let [cx, cz, ..] = FIELD[0];
        let origin = Vec3::new(cx, 24., cz);
        let bytes = include_bytes!("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/work/f230/graphics/assets/apron.bin");
        let mut panels = bytes.strip_prefix(b"APRON095").expect("apron format");
        self.vertices.reserve(panels.len() / 12);
        self.indices.reserve(panels.len() / 8);
        // Object boundaries from Airport.blend, in apron.py export order.
        let mut objects = [
            (3477, "airport-north"), (7083, "airport-south"), (3330, "airport-tower"),
            (1932, "airport-fire"), (3517, "airport-freight"), (2691, "airport-west"),
            (462, ""), (986, "airport-bridges"), (422, "airport-entry"),
        ].into_iter();
        let mut current = objects.next();
        let mut start = self.indices.len();
        while !panels.is_empty() {
            let [flags, r, g, b] = panels[..4].try_into().unwrap();
            let part = (flags & 127) as f32;
            let len = 3 + (flags >> 7) as usize;
            let rgb = [r, g, b].map(|v| (v as f32 / 255.).powi(2));
            let paint = [rgb[0], rgb[1], rgb[2], 0.];
            panels = &panels[4..];
            let mut pts = [Vec3::ZERO; 4];
            for p in &mut pts[..len] {
                let data: [f32; 3] = bytemuck::pod_read_unaligned(&panels[..12]);
                *p = Vec3::from_array(data) + origin;
                panels = &panels[12..];
            }
            if pts[0].x < cx {
                for p in &mut pts[..len] {
                    p.x -= sky_world::PARALLEL[0];
                }
            }
            let n = (pts[1] - pts[0])
                .cross(pts[2] - pts[0])
                .normalize()
                .to_array();
            let i = self.vertices.len() as u32;
            self.vertices.extend(pts[..len].iter().map(|p| Vertex {
                p: p.to_array(),
                n,
                paint,
                part,
            }));
            self.indices.extend([i, i + 1, i + 2]);
            if len == 4 {
                self.indices.extend([i, i + 2, i + 3]);
            }
            if let Some((remaining, name)) = current.as_mut() {
                *remaining -= 1;
                if *remaining == 0 {
                    if !name.is_empty() {
                        self.day_site(start, name, origin, 0);
                    }
                    current = objects.next();
                    start = self.indices.len();
                }
            }
        }
    }

    fn apron_services(&mut self) {
        use super::expansion::trim;
        let zinc = [0.29, 0.32, 0.34, 0.];
        let apron = [0.29, 0.28, 0.26, 46.];
        // Gate openings on both approaches to the terminal and west service road.
        for side in [-1., 1.] {
            // Keep the security rails inland of the cut-back ends.
            for i in -88i32..88 {
                let point = |i: i32| {
                    let v = i as f32 * 20.;
                    let offset = if side < 0. {
                        572. - ((v.abs() - 1220.) * 0.82).clamp(0., 185.)
                    } else {
                        573. - ((v.abs() - 1335.) * 1.2).clamp(0., 208.)
                    };
                    let x = 1010. + side * (offset.min(2050. - v.abs()) - 33.);
                    Vec3::new(x, super::bed(x, 6200. + v), 6200. + v)
                };
                if side > 0. && i.abs() < 15 {
                    continue;
                }
                let (a, b) = (point(i), point(i + 1));
                trim(self, a + Vec3::Y, Vec3::new(0.18, 2.35, 0.18), FIXTURE);
                for h in [0.64, 1.95] {
                    let start = self.vertices.len();
                    trim(
                        self,
                        (a + b) * 0.5 + Vec3::Y * h,
                        Vec3::new(0.14, 0.15, 20.),
                        zinc,
                    );
                    for v in &mut self.vertices[start..] {
                        let t = (v.p[2] - a.z) / 20. - 0.5;
                        v.p[0] += (b.x - a.x) * t;
                        v.p[1] += (b.y - a.y) * t;
                    }
                }
            }
        }
        // East satellite. The alternating concourse bays share one
        // continuous glazed gallery, with a clear taxilane behind the tails.
        let concourse = self.vertices.len();
        for (i, z) in super::fleet::GATES.into_iter().enumerate() {
            let first = self.indices.len();
            let x = 1405. + if i % 2 == 0 { 0. } else { 11. };
            let p = Vec3::new(x, 24.07, z);
            let glass = [0.07, 0.165, 0.212, 32.];
            let roof = [0.62, 0.65, 0.64, 0.];
            let mut piece = |dx, y, dz, w, h, l, color| {
                trim(self, p + Vec3::new(dx, y, dz), Vec3::new(w, h, l), color)
            };
            piece(0., 4., 0., 42., 10., 64., zinc);
            piece(0., 10.3, 0., 43., 4., 64., glass);
            piece(0., 12.8, 0., 46., 1.3, 64., roof);
            for k in -3..=3 {
                piece(-21.7, 6., k as f32 * 9., 0.55, 13., 0.58, roof);
                piece(1., 13.6, k as f32 * 9., 28., 0.5, 3.9, glass);
            }
            let span = x - 21. - 1361.;
            piece(-21. - span * 0.5, 5., -7., span, 3.2, 3.9, zinc);
            piece(-21. - span * 0.5, 6.7, -7., span, 0.35, 4.2, roof);
            piece(1361. - x, 5., -5.2, 3.3, 3.4, 6.5, zinc);
            piece(1361. - x, 2., -7., 1., 4., 1., FIXTURE);
            // Interrupt the lead-in at the 7 m stand number panel.
            piece(1308.5 - x, 0.148, 0., 19., 0.025, 0.37, AMBER);
            piece(1343.5 - x, 0.148, 0., 35., 0.025, 0.37, AMBER);
            for side in [-1., 1.] {
                piece(1345. - x, 0.148, side * 26., 66., 0.025, 0.36, WHITE);
            }
            self.day_site(first, "airport-satellite", p, i as u32);
        }
        for v in &mut self.vertices[concourse..] {
            v.part = 3.53;
        }
        let west = self.vertices.len();
        // West service apron. Each marked bay serves one parked aircraft.
        for z in super::fleet::BAYS {
            let p = Vec3::new(930., 24.085, z);
            self.block(p - Vec3::Y * 0.32, Vec3::new(80., 0.32, 52.), apron, 3.);
            for side in [-1., 1.] {
                trim(
                    self,
                    p + Vec3::new(0., 0.009, side * 23.),
                    Vec3::new(79., 0.016, 0.3),
                    WHITE,
                );
            }
            trim(
                self,
                p + Vec3::new(18., 0.009, 0.),
                Vec3::new(43., 0.016, 0.27),
                AMBER,
            );
            trim(
                self,
                p + Vec3::new(-3., 0.009, 0.),
                Vec3::new(0.25, 0.016, 9.),
                AMBER,
            );
        }
        // Tugs, luggage dollies and floodlighting on the service side.
        for z in super::fleet::BAYS {
            let mast = Vec3::new(883., 24.08, z + 17.);
            trim(self, mast + Vec3::Y * 7., Vec3::new(0.28, 14., 0.28), zinc);
            trim(
                self,
                mast + Vec3::Y * 14.,
                Vec3::new(0.55, 0.62, 5.4),
                FIXTURE,
            );
            for k in -2..=2 {
                self.block(
                    mast + Vec3::new(0.32, 13.85, k as f32 * 1.1),
                    Vec3::new(0.21, 0.32, 0.81),
                    WHITE,
                    4.,
                );
            }
            for j in 0..4 {
                let car = Vec3::new(898., 24.105, z - 9. + 4.1 * j as f32);
                trim(
                    self,
                    car + Vec3::Y * 0.48,
                    Vec3::new(1.84, 0.41, 3.58),
                    FIXTURE,
                );
                trim(
                    self,
                    car + Vec3::Y * 1.04,
                    Vec3::new(1.71, 0.8, 3.05),
                    if j == 0 { [0.88, 0.42, 0.04, 0.] } else { zinc },
                );
                if j == 0 {
                    trim(
                        self,
                        car + Vec3::new(0., 1.74, -0.73),
                        Vec3::new(1.62, 0.74, 1.46),
                        [0.03, 0.082, 0.112, 32.],
                    );
                    trim(
                        self,
                        car + Vec3::new(0., 2.15, -0.73),
                        Vec3::new(1.76, 0.13, 1.60),
                        apron,
                    );
                }
                for k in [-1., 1.] {
                    trim(
                        self,
                        car + Vec3::new(0., 0.24, k * 1.1),
                        Vec3::new(1.96, 0.48, 0.52),
                        FIXTURE,
                    );
                }
            }
        }
        // Bulk storage, ring stiffeners, roof, vents and manifold.
        for row in 0..2 {
            for j in 0..3 {
                let start = self.indices.len();
                let p = Vec3::new(892. + row as f32 * 24., 24., 5360. + j as f32 * 25.);
                let at = |i: i32, r: f32, h: f32| {
                    let (s, c) = (i as f32 * std::f32::consts::TAU / 24.).sin_cos();
                    p + Vec3::new(r * c, h, r * s)
                };
                let chalk = [0.74, 0.72, 0.66, 0.];
                for i in 0..24 {
                    for (r, y, top, c) in [
                        (8., 0., 10., chalk),
                        (8.12, 0.15, 0.5, zinc),
                        (8.08, 7., 7.6, [0.46, 0.084, 0.035, 0.]),
                        (8.18, 9.7, 10., zinc),
                    ] {
                        self.face(
                            [
                                at(i, r, y),
                                at(i, r, top),
                                at(i + 1, r, top),
                                at(i + 1, r, y),
                            ],
                            c,
                            3.,
                        );
                    }
                    self.face(
                        [
                            at(i, 8.18, 10.),
                            at(i, 0.49, 10.8),
                            at(i + 1, 0.49, 10.8),
                            at(i + 1, 8.18, 10.),
                        ],
                        chalk,
                        3.,
                    );
                }
                self.block(p + Vec3::Y * 10., Vec3::new(1.2, 1.4, 1.2), zinc, 3.);
                trim(
                    self,
                    p + Vec3::new(10., 1.1, 0.),
                    Vec3::new(5., 0.41, 0.41),
                    zinc,
                );
                self.day_site(start, "airport-storage", p - Vec3::X * sky_world::PARALLEL[0], 0);
            }
            trim(
                self,
                Vec3::new(904. + row as f32 * 24., 25.1, 5385.),
                Vec3::new(0.56, 0.56, 51.),
                FIXTURE,
            );
        }
        for v in &mut self.vertices[west..] {
            v.p[0] -= sky_world::PARALLEL[0];
        }
    }

    fn maintenance_apron(&mut self) {
        let first = self.vertices.len();
        use super::expansion::trim;
        let metal = [0.41, 0.49, 0.56, 0.];
        let wall = [0.665, 0.69, 0.68, 0.];
        let blue = [0.031, 0.124, 0.213, 0.];
        let glass = [0.048, 0.088, 0.112, 0.];
        // Clear-span sheds, clerestory glazing, independently tracked doors,
        // attached plant rooms and marked aprons. Doors face the taxiway.
        for (i, [x, z]) in sky_world::MAINTENANCE_HANGARS.into_iter().enumerate() {
            let start = self.indices.len();
            let p = Vec3::new(x, 24.07, z);
            let tint = if i % 3 == 1 {
                [0.48, 0.136, 0.045, 0.]
            } else {
                blue
            };
            self.block(p, Vec3::new(86., 24., 124.), wall, 3.);
            self.block(
                p + Vec3::new(-13., 0., 66.),
                Vec3::new(52., 10., 11.),
                metal,
                3.,
            );
            let mut piece =
                |x, y, z, a, b, d, c| trim(self, p + Vec3::new(x, y, z), Vec3::new(a, b, d), c);
            piece(0., 24., 0., 91., 1.6, 128., tint);
            piece(43.35, 11., 0., 1., 22., 113., glass);
            piece(44., 22., 0., 2., 2.5, 122., tint);
            for k in 0..12 {
                let u = k as f32 * 9.28 - 51.;
                piece(44., 10., u, 1.1, 19.94, 8.96, metal);
                piece(44.7, 14., u, 0.4, 3.5, 8.85, glass);
                piece(44.7, 4., u, 0.4, 0.72, 9.15, tint);
                piece(44.8, 10., u - 4.48, 0.45, 20., 0.38, wall);
            }
            for sign in [-1., 1.] {
                for k in 0..6 {
                    let x = sign * (3.8 + k as f32 * 7.5);
                    let y = 25. + (45. - x.abs()) * 0.123;
                    piece(x, y, 0., 7.55, 1.35, 127., metal);
                    piece(
                        x,
                        y + 0.8,
                        0.,
                        2.2,
                        0.3,
                        102.,
                        if k % 2 == 0 { glass } else { wall },
                    );
                }
                piece(1., 16., sign * 62.2, 79., 3., 0.8, glass);
                piece(94., 0.08, sign * 58., 98., 0.065, 0.57, WHITE);
                piece(42., 25.6, sign * 60., 0.96, 1.37, 0.96, [1., 0.09, 0., 1.]);
            }
            piece(95., 0.08, 0., 99., 0.056, 0.53, AMBER);
            piece(70., 0.08, 0., 0.48, 0.06, 13., AMBER);
            self.day_site(start, "airport-hangar", p, i as u32);
        }
        // Bunded fuel court on the west apron.
        for z in [7292., 7356., 7420.] {
            for x in [574., 637.] {
                let start = self.indices.len();
                let center = Vec3::new(x, 24.07, z);
                let pt = |i: i32, r: f32, h: f32| {
                    let (sn, cs) = (i as f32 * std::f32::consts::TAU / 32.).sin_cos();
                    center + Vec3::new(r * cs, h, r * sn)
                };
                for i in 0..32 {
                    for (r, a, b, h, c) in [
                        (24., 0., 24., 19., wall),
                        (24.18, 14., 24.18, 15.3, [0.62, 0.13, 0.046, 0.]),
                        (24.45, 18.55, 24.45, 19.3, metal),
                        (24.45, 19.3, 1.4, 21.3, wall),
                    ] {
                        self.face(
                            [pt(i, r, a), pt(i, b, h), pt(i + 1, b, h), pt(i + 1, r, a)],
                            c,
                            3.,
                        );
                    }
                }
                self.block(center + Vec3::Y * 20., Vec3::new(3., 2.4, 3.), metal, 3.);
                trim(
                    self,
                    center + Vec3::new(27., 1.2, 0.),
                    Vec3::new(7., 1., 1.),
                    metal,
                );
                self.day_site(start, "airport-tank", center, 0);
            }
        }
        for x in [542., 605., 668.] {
            trim(
                self,
                Vec3::new(x, 25.25, 7356.),
                Vec3::new(1.25, 2.5, 216.),
                metal,
            );
        }
        for z in [7248., 7464.] {
            trim(
                self,
                Vec3::new(605., 25.25, z),
                Vec3::new(132., 2.5, 1.25),
                metal,
            );
        }
        for v in &mut self.vertices[first..] {
            if v.part == 3.51 {
                v.part = 3.53;
            }
        }
    }

    // Five-lamp bars, a transverse station and outward sequenced flashers.
    // Keep the light plane level while the embankment drops into the bay.
    fn approaches(&mut self) {
        let [cx, cz, _, extent] = FIELD[0];
        let orange = [0.72,0.164,0.038,0.];
        let steel = [0.32,0.34,0.32,0.];
        for x in [cx, cx-sky_world::PARALLEL[0]] {
            for side in [-1.,1.] {
                for i in 1..=12 {
                    let z = cz + side*(extent + i as f32*61.);
                    let bed = super::bed(x,z);
                    let deck = 24.32;
                    let p = Vec3::new(x,deck,z);
                    if bed < 22. {
                        // The first span overlaps the sea wall, the following
                        // spans share their supports. Extend feet below the tide.
                        for dx in [-1.05,1.05] {
                            let bottom = bed.max(-4.) - 1.;
                            self.block(Vec3::new(x+dx,bottom,z),Vec3::new(0.64,deck-bottom,0.64),FIXTURE,3.);
                            self.block(p+Vec3::new(dx,-2.,0.),Vec3::new(0.76,1.65,0.76),orange,3.);
                            self.block(p+Vec3::new(dx,-0.8,-side*30.5),Vec3::new(0.34,0.55,61.),FIXTURE,3.);
                            self.block(p+Vec3::new(dx,0.33,-side*30.5),Vec3::new(0.09,0.1,61.),steel,3.);
                        }
                        self.block(p-Vec3::new(0.,0.31,side*30.5),Vec3::new(2.45,0.31,61.),steel,3.);
                        self.block(p-Vec3::Y*0.9,Vec3::new(5.,0.6,1.45),orange,3.);
                    }
                    let span = if i==5 {10} else if i<=7 {2} else {0};
                    self.block(p,Vec3::new(0.52,0.87,0.54),orange,3.);
                    self.block(p+Vec3::Y*0.73,Vec3::new(2.*span as f32+0.97,0.23,0.65),steel,3.);
                    for offset in -span..=span {
                        let socket = p+Vec3::new(offset as f32,0.96,0.);
                        self.block(socket,Vec3::new(0.59,0.45,0.54),FIXTURE,3.);
                        let lamp = socket+Vec3::new(0.,0.04,side*0.19);
                        self.block(lamp,Vec3::new(0.49,0.43,0.31),[1.,0.922,0.76,2.],4.);
                    }
                }
            }
        }
    }

    pub(super) fn airfield(&mut self, _rand: &mut Dice) {
        self.approaches();
        self.terminal();
        self.apron_services();
        concourse::build(self);
        self.maintenance_apron();
        let [cx, cz, half, extent] = FIELD[0];
        let [taxi, radius, ..] = FIELD[1];
        for center in [cx, cx - sky_world::PARALLEL[0]] {
            for side in [-1., 1.] {
                for i in -53..=53 {
                    let t = i as f32 * 30.;
                    if sky_world::pavement(center + side * (taxi - radius - 1.), cz + t)
                        != sky_world::Pavement::Outside
                    {
                        continue;
                    }
                    for (dx, tint) in [
                        (
                            half - 2.,
                            if extent - t.abs() < 600. {
                                AMBER
                            } else {
                                WHITE
                            },
                        ),
                        (taxi - radius - 0.5, BLUE),
                    ] {
                        if dx > half && t.abs() > sky_world::PARALLEL[1] {
                            continue;
                        }
                        let p = Vec3::new(center + side * dx, 24.02, cz + t);
                        self.block(p, Vec3::new(0.58, 0.105, 0.58), FIXTURE, 3.);
                        self.block(p + Vec3::Y * 0.105, Vec3::new(0.4, 0.145, 0.4), tint, 4.);
                    }
                }
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use sky_world::{pavement, Pavement};

    #[test]
    fn each_runway_end_has_a_continuous_light_axis_over_water() {
        let mut mesh = Mesh::default();
        mesh.approaches();
        let [cx,cz,_,extent] = FIELD[0];
        for x in [cx,cx-sky_world::PARALLEL[0]] {
            for side in [-1.,1.] {
                for i in 1..=12 {
                    let z = cz+side*(extent+61.*i as f32);
                    assert!(mesh.vertices.iter().any(|v| v.part==4. &&
                        (v.p[0]-x).abs()<0.5 && (v.p[2]-z).abs()<0.5 && v.p[1]>25.));
                    if i==12 { assert!(super::super::bed(x,z)<0.); }
                }
            }
        }
    }

    #[test]
    fn maintenance_stands_on_reclaimed_ground() {
        let mut mesh = Mesh::default();
        mesh.maintenance_apron();
        for v in &mesh.vertices {
            let [x, _, z] = v.p;
            let h = sky_world::relief::surface(x as f64, z as f64);
            assert!((h - 24.07).abs() < 0.15, "{x} {z} {h}");
        }
    }

    #[test]
    fn aprons_keep_the_surveyed_taxiways_and_exhibition_stands_clear() {
        let mut mesh = Mesh::default();
        mesh.airfield(&mut Dice(7));
        mesh.fleet();
        for z in super::super::fleet::GATES {
            for x in [1314., 1348., 1376., 1410.] {
                assert!(
                    (sky_world::relief::surface(x, z.into()) - 24.07).abs() < 0.15,
                    "stand {x} {z} has height {}",
                    sky_world::relief::surface(x, z.into())
                );
            }
        }
        let tris = mesh.indices.len() / 3;
        assert!((335_000..392_000).contains(&tris), "{tris}");
        assert!(mesh
            .indices
            .iter()
            .all(|&i| (i as usize) < mesh.vertices.len()));
        for v in &mesh.vertices {
            assert!(Vec3::from_array(v.n).is_normalized());
            let [x, y, z] = v.p;
            if y < 24.4 || z > 16000. {
                continue;
            }
            assert_eq!(pavement(x, z), Pavement::Outside, "{:?}", v.p);
            if v.part == 90. {
                continue;
            }
            for (sx, sz, dx, dz, h) in [
                (660., 6070., 7., 9., 5.),
                (660., 6190., 18., 10., 6.),
                (1314.5, 6425., 19., 19., 11.),
            ] {
                assert!(
                    y > 24.1 + h || (x - sx).abs() > dx || (z - sz).abs() > dz,
                    "{:?}",
                    v.p
                );
            }
        }
        // The public shuttle and tug trains stay in their own two bays,
        // outside both static displays. Each must have tyres on the slab
        // and nonempty bodywork above the height of the guide markings.
        for (x, z, dx, dz, h) in [
            (664., 6159., 7., 3., 3.),
            (1311., 6397., 7., 2., 3.),
            (690., 6190., 2.3, 9., 1.5),
            (1316., 6452., 11., 2., 1.5),
        ] {
            let mut contacts = 0;
            let mut highest = 0.0_f32;
            for v in &mesh.vertices {
                let [a, b, c] = v.p;
                if (a - x).abs() <= dx && (c - z).abs() <= dz {
                    highest = highest.max(b - 24.1);
                    if (b - 24.1).abs() < 0.005 && v.paint[0] < 0.05 {
                        contacts += 1;
                    }
                }
            }
            assert!(highest >= h && contacts >= 8, "empty stand at {x}, {z}");
        }
        // Same west curb coordinates used by the city's Airport Parkway.
        for (x, y, z) in [
            (1415.638, 26.916, 6013.392),
            (1415.747, 26.810, 6027.417),
            (1415.886, 26.709, 6041.438),
            (1418.6, 25.622, 6335.12),
            (1418.6, 25.477, 6349.113),
            (1418.6, 25.384, 6363.106),
        ] {
            let curb = Vec3::new(x, y, z);
            assert!(mesh
                .vertices
                .iter()
                .any(|v| Vec3::from_array(v.p).distance(curb) < 0.01));
        }
    }
}
}
mod skerries{use crate as sky_world;// Original intertidal formations. Each transect crosses an unoccupied
// beach, away from the breakwaters, harbours and runway approaches.
use super::{bed, district, Dice, Mesh, Vertex};
use glam::{Vec2, Vec3};
use std::f32::consts::TAU;

const ROCK: f32 = 86.;
const GRASS: f32 = 3.;

// Sides, plan aspect, relief, wave-cut waist, upper ledge, crown lean,
// dry albedo. A narrow waist leaves a projecting shelf above high water.
type Outcrop = (usize, f32, f32, f32, f32, f32, [f32; 3]);
const PROFILES: [Outcrop; 12] = [
    (7, 0.61, 0.84, 0.68, 0.54, 0.17, [0.181, 0.167, 0.147]), // layered gneiss
    (6, 0.84, 1.25, 0.83, 0.83, -0.07, [0.105, 0.113, 0.128]), // basalt pillar
    (8, 0.97, 0.69, 0.96, 0.42, 0.03, [0.238, 0.212, 0.192]), // rounded granite
    (5, 0.46, 1.16, 0.65, 0.32, 0.22, [0.117, 0.130, 0.141]), // split slate
    (7, 0.69, 0.38, 0.84, 0.85, -0.09, [0.280, 0.242, 0.184]), // worn sandstone
    (6, 0.50, 0.72, 0.58, 0.79, 0.12, [0.162, 0.143, 0.124]), // undercut bench
    (8, 0.72, 1.06, 0.81, 0.63, -0.25, [0.197, 0.183, 0.171]), // tilted scarp
    (5, 0.42, 0.52, 0.91, 0.49, 0.14, [0.127, 0.121, 0.127]), // shale flake
    (7, 0.85, 0.52, 0.78, 0.68, 0.13, [0.209, 0.186, 0.161]), // granite pavement
    (8, 0.95, 0.90, 0.92, 0.30, -0.12, [0.155, 0.166, 0.161]), // glacial erratic
    (6, 0.49, 0.87, 0.71, 0.55, -0.17, [0.190, 0.137, 0.103]), // iron-stained sill
    (7, 0.55, 1.32, 0.76, 0.24, 0.21, [0.090, 0.101, 0.107]), // dark pinnacle
];

// Water and land ends of the search and a short range along the beach.
// Ordering the search from water to land also handles west-facing spits.
const BEACHES: [(f32, f32, f32, f32, usize); 6] = [
    (3655., 3890., 21415., 21828., 71),
    (1420., 1950., 11165., 11254., 14),
    (2780., 3320., 9142., 9250., 17),
    (-1860., -2470., -4096., -3910., 19),
    (1890., 2460., -8450., -8310., 18),
    (2010., 2370., -8072., -7930., 15),
];

fn surface(p: Vec2) -> f32 {
    bed(p.x, p.y)
}
fn point(p: Vec2, h: f32) -> Vec3 {
    Vec3::new(p.x, h, p.y)
}
fn crossing(mut sea: f32, mut land: f32, z: f32) -> Option<Vec2> {
    if bed(sea, z) >= 0. || bed(land, z) <= 0. {
        return None;
    }
    for _ in 0..15 {
        let x = (sea + land) * 0.5;
        if bed(x, z) < 0. {
            sea = x;
        } else {
            land = x;
        }
    }
    Some(Vec2::new((sea + land) * 0.5, z))
}

fn vertex(m: &mut Mesh, p: Vec3, n: Vec3, c: [f32; 4], part: f32) {
    m.vertices.push(Vertex {
        p: p.to_array(),
        n: n.to_array(),
        paint: c,
        part,
    });
}

fn rock(m: &mut Mesh, r: &mut Dice, p: Vec2, axis: Vec2, size: f32, k: usize) {
    let (sides, width, height, waist, table, lean, col) = PROFILES[k];
    let bottom = surface(p);
    let rise = size * height * (0.83 + 0.38 * r.next());
    if bottom + rise < 0.09
        || bottom > 3.65 && sky_world::water(p.x.into(), p.y.into()) <= 0.
        || district::reserve(p.x, p.y)
    {
        return;
    }
    let cross = axis.perp();
    let theta = r.next() * TAU;
    let start = m.vertices.len() as u32;
    let tone = 0.79 + r.next() * 0.34;
    let tint = (k as f32 + 0.5) / 12.;
    let top = point(p + axis * (size * lean), bottom + rise);
    vertex(
        m,
        top,
        Vec3::Y,
        [col[0] * tone, col[1] * tone, col[2] * tone, tint],
        ROCK,
    );
    for i in 0..sides {
        let angle = theta + TAU * (i as f32 + 0.29 * r.next()) / sides as f32;
        let (s, c) = angle.sin_cos();
        let radial = (axis * c + cross * (s * width)) * (size * (0.8 + 0.34 * r.next()));
        let normal = point(axis * (width * c) + cross * s, 0.).normalize();
        let split = (0.86 + 0.12 * r.next()) - c * lean * 0.34;
        let strength = tone * (0.91 + 0.12 * r.next());
        for (level, (scale, up, ny)) in [
            (1.03, 0., 0.08),
            (waist, 0.24, -0.12),
            (0.93, 0.54, 0.26),
            (table, split, 0.74),
        ]
        .into_iter()
        .enumerate()
        {
            let q = p + radial * scale + axis * (size * lean * up);
            // Each foot cuts into its own point on the sloping bed.
            let y = if level == 0 {
                surface(q).min(bottom) - 0.33 - size * 0.18
            } else {
                bottom + up * rise
            };
            let n = (normal + Vec3::Y * ny).normalize();
            let a = strength * [0.51, 0.74, 0.95, 1.][level];
            vertex(
                m,
                point(q, y),
                n,
                [col[0] * a, col[1] * a, col[2] * a, tint],
                ROCK,
            );
        }
    }
    for i in 0..sides as u32 {
        let a = start + 1 + i * 4;
        let b = start + 1 + ((i + 1) % sides as u32) * 4;
        for j in 0..3 {
            let (a, b) = (a + j, b + j);
            m.indices.extend([a, a + 1, b, a + 1, b + 1, b]);
        }
        m.indices.extend([a + 3, start, b + 3]);
    }
}

fn tussock(m: &mut Mesh, r: &mut Dice, p: Vec2) {
    if !(0.78..=3.72).contains(&surface(p)) || district::reserve(p.x, p.y) {
        return;
    }
    let h = 0.49 + 0.81 * r.next();
    let dry = r.next();
    let color = [0.092 + 0.24 * dry, 0.162 + 0.132 * dry, 0.047 + 0.046 * dry];
    let wind = Vec2::new(0.22, 0.09);
    for i in 0..10 {
        let dir = Vec2::from_angle(TAU * (i as f32 + r.next()) * 0.1);
        let q = p + dir * (r.next() * 0.34);
        let base = surface(q);
        let tip = (wind + dir * (r.next() * 0.41)) * h;
        let half = dir.perp() * (0.026 + r.next() * 0.038);
        let length = h * (0.5 + 0.59 * r.next());
        let a = m.vertices.len() as u32;
        for (offset, height, w, lum) in [
            (0., -0.55, -1., 0.36),
            (0., -0.55, 1., 0.36),
            (0.36, length * 0.60, -0.68, 0.86),
            (0.36, length * 0.60, 0.68, 0.86),
            (1., length, 0., 1.30),
        ] {
            let n = point(dir, 0.78 + offset).normalize();
            vertex(
                m,
                point(q + tip * offset + half * w, base + height),
                n,
                [color[0] * lum, color[1] * lum, color[2] * lum, 0.],
                GRASS,
            );
        }
        m.indices
            .extend([a, a + 2, a + 1, a + 1, a + 2, a + 3, a + 2, a + 4, a + 3]);
    }
}

impl Mesh {
    pub(super) fn skerries(&mut self) {
        for (j, (water, land, a, b, count)) in BEACHES.into_iter().enumerate() {
            let mut r = Dice(0x99413344 + j as u32);
            for i in 0..count {
                // Moisture bands and the breaking surf leave sandy gaps.
                let z = a + (b - a) * (i as f32 + r.next() * 0.81) / count as f32;
                let close = j == 0 && (z - 21572.).abs() < 55.;
                if !close && (z * 0.064).sin() + r.next() < 0.03 {
                    continue;
                }
                let Some(p) = crossing(water, land, z) else {
                    continue;
                };
                let slope = Vec2::new(
                    bed(p.x + 5., z) - bed(p.x - 5., z),
                    bed(p.x, z + 5.) - bed(p.x, z - 5.),
                );
                // Steep headland on the outer bend of the eastern fjord.
                // Reduce rock span on its near-vertical faces.
                let steep = j == 2 && slope.length() > 8.3;
                if !(0.24..=17.5).contains(&slope.length()) || (j != 2 && slope.length() > 8.3) {
                    continue;
                }
                let normal = slope.normalize();
                let along = normal.perp();
                let dir = Vec2::from_angle(0.72 * r.next() - 0.36).rotate(along);
                let k = (i + j * 3) % 12;
                let width = if steep {
                    0.96 + 0.69 * r.next()
                } else if close {
                    1.95 + 1.92 * r.next()
                } else {
                    1.28 + 2.8 * r.next()
                };
                let centre = p + normal * ((r.next() - 0.31) * width);
                rock(self, &mut r, centre, dir, width, k);
                for s in 0..if close { 13 } else { 7 } {
                    let offset = Vec2::from_angle(TAU * r.next());
                    let pos = centre
                        + (along * offset.x + normal * offset.y)
                            * (width * (0.83 + r.next() * 1.36));
                    let scale = width * (0.10 + 0.47 * r.next().powi(2));
                    rock(self, &mut r, pos, dir, scale, (k + 1 + s) % 12);
                }
                for _ in 0..if close { 8 } else { 3 } {
                    let t = p + normal * (2.6 + r.next() * 13.5) + along * (r.next() * 6. - 3.);
                    tussock(self, &mut r, t);
                }
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::super::{detailed, SIDE};
    use super::*;
    use std::collections::HashMap;
    fn patch(p: Vec3) -> (i32, i32) {
        ((p.x / 32.).floor() as i32, (p.z / 32.).floor() as i32)
    }
    #[test]
    fn rock_and_grass_roots_intersect_beach_triangles() {
        let mut m = Mesh::default();
        m.skerries();
        assert!(m.vertices.len() < 36000 && m.indices.len() < 44000 * 3);
        let mut strips = [0; 6];
        let mut groups = [0; 12];
        let mut grass = 0;
        let mut foreground = [0; 2];
        let mut coast = HashMap::<(i32, i32), Vec<[Vec3; 3]>>::new();
        let mut roots = Vec::new();
        let mut at = 0;
        while at < m.vertices.len() {
            let v = m.vertices[at];
            // Camera 20 looks from open water to the east bank of the
            // inlet. A strand on the opposite bank would be out of shot.
            if (v.p[0] - 3701.).abs() < 22. && (v.p[2] - 21572.).abs() < 19. {
                foreground[usize::from(v.part == GRASS)] += 1;
            }
            if v.part == ROCK {
                let i = (v.paint[3] * 12.) as usize;
                let sides = PROFILES[i].0;
                groups[i] += 1;
                let strip = BEACHES
                    .iter()
                    .position(|&(_, _, a, b, _)| (a - 22. ..b + 22.).contains(&v.p[2]))
                    .unwrap();
                strips[strip] += 1;
                for j in 0..sides {
                    roots.push(Vec3::from(m.vertices[at + 1 + j * 4].p));
                }
                at += 1 + sides * 4;
            } else {
                assert_eq!(v.part, GRASS);
                grass += 1;
                for j in 0..10 {
                    roots.push(Vec3::from(m.vertices[at + j * 5].p));
                    roots.push(Vec3::from(m.vertices[at + j * 5 + 1].p));
                }
                at += 50;
            }
        }
        for v in &m.vertices {
            let [x, y, z] = v.p;
            assert!(y <= 7. && y.is_finite() && (Vec3::from(v.n).length() - 1.).abs() < 1e-4);
            assert!(
                !district::reserve(x, z)
                    && sky_world::pavement(x, z) == sky_world::Pavement::Outside
            );
            if z > 16000. {
                assert!(x < 3880. && z > 21380.);
            }
        }
        for tri in m.indices.chunks_exact(3) {
            let [a, b, c] = [tri[0], tri[1], tri[2]].map(|i| Vec3::from(m.vertices[i as usize].p));
            assert!((c - a).cross(b - a).length_squared() > 1e-12);
        }
        let tiles = roots
            .iter()
            .map(|p| {
                let (i, j) = patch(*p);
                (j.div_euclid(32) + SIDE as i32 / 2) as usize * SIDE
                    + (i.div_euclid(32) + SIDE as i32 / 2) as usize
            })
            .collect::<std::collections::BTreeSet<_>>();
        for tile in tiles {
            let terrain = detailed(tile);
            for tri in terrain.indices.chunks_exact(3) {
                let [a, b, c] =
                    [tri[0], tri[1], tri[2]].map(|i| Vec3::from(terrain.vertices[i as usize].p));
                coast
                    .entry(patch((a + b + c) / 3.))
                    .or_default()
                    .push([a, b, c]);
            }
        }
        let mut bad = vec![];
        for &p in &roots {
            let h = coast[&patch(p)]
                .iter()
                .find_map(|&[a, b, c]| {
                    let cross = |v: Vec3, w: Vec3| v.x * w.z - v.z * w.x;
                    let denom = cross(b - a, c - a);
                    let (u, v) = (cross(p - a, c - a) / denom, cross(b - a, p - a) / denom);
                    (u >= 0. && v >= 0. && u + v <= 1.)
                        .then_some(a.y + (b.y - a.y) * u + (c.y - a.y) * v)
                })
                .unwrap();
            if p.y > h {
                bad.push((p, p.y - h));
            }
        }
        println!("{} rocks, {grass} tufts, {strips:?} strips, {groups:?} profiles, {} triangles, {} vertices, {} roots, {} floating",groups.iter().sum::<i32>(),m.indices.len()/3,m.vertices.len(),roots.len(),bad.len());
        assert!(bad.is_empty(), "{:?}", &bad[..bad.len().min(6)]);
        println!("camera 20 {} rocks, {} tufts", foreground[0], foreground[1]);
        assert!(foreground[0] > 30 && foreground[1] > 8);
        assert!(
            groups.iter().all(|count| *count > 10)
                && strips.iter().all(|count| *count > 0)
                && grass > 100
        );
    }
}

// Discontinuous fans of scree, with larger split blocks close to the plunge.
// Search from the channel outward instead of assuming a constant bank width.
pub(super) fn canyon(m: &mut Mesh) {
    let mut rng = Dice(242509);
    for line in sky_world::regions::routes() {
        let mut start = m.indices.len();
        for (i, [x, z]) in line.step_by(13).enumerate() {
            if i % 24 == 0 {
                m.sector(start, None, 0.);
                start = m.indices.len();
            }
            let Some([u, v, rate, _]) = sky_world::regions::flow(x.round(), z.round()) else {
                continue;
            };
            let tangent = Vec2::new(u, v).normalize();
            let level = sky_world::water(x.into(), z.into()) as f32;
            if level < 4. {
                continue;
            }
            let axis = tangent.rotate(Vec2::from_angle(0.61 * rng.next() - 0.31));
            let mut bank = Vec2::new(x, z);
            let side = if rng.next() < 0.5 { -1. } else { 1. };
            let across = tangent.perp() * side;
            for _ in 0..60 {
                if surface(bank) >= level - 2. {
                    break;
                }
                bank += across * 4.;
            }
            if (surface(bank) - level).abs() > 13. {
                continue;
            }
            let scale = 1.7 + (4. + 9. * rate) * rng.next().powi(2);
            for j in 0..5 {
                let q = bank
                    + (tangent * (rng.next() - 0.5) + across * (rng.next() - 0.32)) * scale * 3.;
                let radius = scale * (0.65 + rng.next() * 0.63) / (1. + j as f32 * 0.65);
                let k = (rng.next() * 12.) as usize;
                if surface(q) + radius > level
                    && (surface(q + tangent * radius) - surface(q - tangent * radius)).abs()
                        < radius * 2.8
                {
                    rock(m, &mut rng, q, axis, radius, k);
                }
            }
        }
        m.sector(start, None, 0.);
    }
}
}
mod coral{use crate as sky_world;// Small cold-water colonies on shallow, rocky transects. A fan consists
// of tapered forks in a current-aligned plane, anchored to the actual bed.
// The water shader traces the submerged triangles through refraction.
use super::{bed, Dice, Mesh};
use glam::{Vec2, Vec3};
fn branch(m: &mut Mesh, a: Vec3, b: Vec3, r: f32, color: [f32; 4]) {
    let v = (b - a).normalize();
    let x = v.cross(Vec3::Z).normalize_or_zero();
    let z = v.cross(x);
    let ring = |i: usize| {
        let (s, c) = (i as f32 * std::f32::consts::TAU / 5.).sin_cos();
        (x * c + z * s) * r
    };
    for i in 0..5 {
        let (p, q) = (ring(i), ring(i + 1));
        m.face([a + p, a + q, b + q * 0.54, b + p * 0.54], color, 89.);
    }
}
pub(super) fn shoal(m: &mut Mesh) {
    let mut rand = Dice(223415);
    for j in 0..36 {
        let z = 21536. + j as f32 * 2.7;
        let mut x = 3720.;
        while x > 3655. && bed(x, z) > -1.2 {
            x -= 0.5;
        }
        for _ in 0..3 {
            let u = x - 0.3 - rand.next() * 4.;
            let w = z + rand.next() * 2.;
            let h = bed(u, w);
            if !(-4.8..-1.1).contains(&h) {
                continue;
            }
            let origin = Vec3::new(u, h - 0.12, w);
            let height = (0.57 + 0.76 * rand.next()).min(-h - 0.12);
            let tint = [
                [0.68, 0.235, 0.115, 0.],
                [0.65, 0.441, 0.257, 0.],
                [0.36, 0.198, 0.182, 0.],
            ][j % 3];
            let axis = Vec2::from_angle(1.36 + 1.2 * rand.next());
            let side = Vec3::new(axis.x, 0., axis.y);
            let fork = origin + Vec3::Y * height * 0.34;
            branch(m, origin, fork, 0.115 * height, tint);
            for k in -2i32..=2 {
                let dir = side * (k as f32 * 0.22) + Vec3::Y * (0.52 - 0.046 * k.abs() as f32);
                let joint = fork + height * dir * 0.64;
                branch(m, fork, joint, 0.061 * height, tint);
                for s in [-1., 1.] {
                    branch(
                        m,
                        joint,
                        joint + height * (dir * 0.42 + side * s * 0.059),
                        0.032 * height,
                        tint,
                    );
                }
            }
        }
    }
}
#[test]
fn colonies_are_below_the_surface() {
    let mut m = Mesh::default();
    shoal(&mut m);
    assert!(m.vertices.len() > 1000);
    assert!(m
        .vertices
        .iter()
        .all(|v| v.part == 89. && v.p[1] < 0. && Vec3::from(v.n).is_finite()));
}
}
mod canoes{use crate as sky_world;// Lake rentals tethered to the north face of the west lake jetty.
use super::{Mesh, Vec3};
const WATER: f32 = 738.;
const COLORS: [[f32; 3]; 6] = [
    [0.82, 0.172, 0.028],
    [0.037, 0.315, 0.37],
    [0.801, 0.46, 0.062],
    [0.44, 0.033, 0.045],
    [0.069, 0.213, 0.434],
    [0.68, 0.754, 0.763],
];
impl Mesh {
    pub(super) fn canoes(&mut self) {
        for (id, rgb) in COLORS.into_iter().enumerate() {
            let mark = |c: [f32; 3]| [c[0], c[1], c[2], id as f32];
            let shade = mark([0.035, 0.048, 0.059]);
            let rim = mark([0.722, 0.626, 0.427]);
            let x = -7936. + (id as f32 - 2.5) * 4.8;
            let z = 4905.2;
            let angle = (id as f32 * 1.762).sin() * 0.195;
            let (s, c) = angle.sin_cos();
            let loc =
                |w: f32, h: f32, t: f32| Vec3::new(x + w * c + s * t, WATER + h, z + c * t - s * w);
            let radius = |t: f32| (0.72 - 0.59 * (t * 0.5).powi(2)).max(0.06);
            let ring = |t: f32, k: f32| {
                let w = k * radius(t);
                let rise = 0.024 * t * t;
                [
                    loc(0., -0.18 + rise, t),
                    loc(w * 0.82, -0.042 + rise, t),
                    loc(w, 0.36 + rise, t),
                    loc(w * 0.84, 0.42 + rise, t),
                    loc(w * 0.8, 0.116 + rise, t),
                    loc(0., 0.115 + rise, t),
                ]
            };
            for k in [-1., 1.] {
                for i in -5..5 {
                    let a = ring(i as f32 * 0.42, k);
                    let b = ring((i + 1) as f32 * 0.42, k);
                    for j in 0..5 {
                        let mut panel = [a[j], a[j + 1], b[j + 1], b[j]];
                        if k < 0. {
                            panel.reverse();
                        }
                        self.face(
                            panel,
                            match j {
                                2 => rim,
                                3 | 4 => shade,
                                _ => mark(rgb),
                            },
                            87.,
                        );
                    }
                }
                let a = ring(2.1 * k, -1.);
                let b = ring(2.1 * k, 1.);
                let mut cap = [a[1], b[1], b[3], a[3]];
                if k < 0. {
                    cap.reverse();
                }
                self.face(cap, mark(rgb), 87.);
            }
            // A paddle resting on its two thwarts. Its blade is flattened
            // into six chamfered panels and follows the boat's bob and roll.
            for (a, b, wa, wb) in [
                (-1.49, -1.34, 0.023, 0.107),
                (-1.34, -0.98, 0.107, 0.114),
                (-0.98, -0.78, 0.114, 0.019),
                (-0.78, 1.21, 0.019, 0.019),
                (1.21, 1.28, 0.019, 0.075),
                (1.28, 1.37, 0.075, 0.052),
            ] {
                let oar = |t: f32, w: f32, y: f32| loc(0.13 * t + w, 0.37 + y, t);
                let wood = if b < 0. {
                    rim
                } else {
                    mark([0.331, 0.119, 0.042])
                };
                self.face(
                    [
                        oar(a, -wa, 0.02),
                        oar(b, -wb, 0.02),
                        oar(b, wb, 0.02),
                        oar(a, wa, 0.02),
                    ],
                    wood,
                    87.,
                );
                for side in [-1., 1.] {
                    self.face(
                        [
                            oar(a, side * wa, 0.),
                            oar(b, side * wb, 0.),
                            oar(b, side * wb, 0.02),
                            oar(a, side * wa, 0.02),
                        ],
                        wood,
                        87.,
                    );
                }
            }
            for v in [-0.92, 0., 0.92] {
                let w = 0.85 * radius(v);
                self.face(
                    [
                        loc(-w, 0.32, v - 0.13),
                        loc(-w, 0.32, v + 0.13),
                        loc(w, 0.32, v + 0.13),
                        loc(w, 0.32, v - 0.13),
                    ],
                    rim,
                    87.,
                );
            }
            // Ivory rub rails with a dark contrasting waterline.
            for sign in [-1., 1.] {
                for i in -5..5 {
                    let rail = |n: i32, h: f32| {
                        let t = n as f32 * 0.42;
                        loc(sign * radius(t) * 1.005, h + 0.024 * t * t, t)
                    };
                    self.face(
                        [
                            rail(i, 0.32),
                            rail(i + 1, 0.32),
                            rail(i + 1, 0.361),
                            rail(i, 0.361),
                        ],
                        rim,
                        87.,
                    );
                }
            }
        }
    }
}
#[test]
fn rentals_fit_the_open_water() {
    let mut m = Mesh::default();
    m.canoes();
    assert!(m.vertices.iter().all(|v| v.p[2] < 4907.7
        && super::bed(v.p[0], v.p[2]) < 737.7
        && Vec3::from(v.n).is_normalized()));
}
}
mod harbour{use crate as sky_world;// Seven legacy Web assets with the Blender fishing and passenger fleet.
// Blade positions stay local to the hub. The shader advances them in simulation time.
mod marina{// Waterborne scenery shared by the Metal phone and desktop renderers.
// Author the library in Marina.blend with graphics/tools/marina.py.
// Every child uses the hull's waterline centre, including rigging and cargo.
use super::super::{decode, Mesh, Vertex};
use glam::{Quat, Vec3};
use std::ops::Range;

const CATALOGUE: &[u8] = include_bytes!("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/work/f230/graphics/assets/marina.mesh");
const FIRST: f32 = 70.;
const TYPES: usize = 14;

#[derive(Clone, Copy)]
struct Berth {
    vessel: usize,
    x: i32,
    z: i32,
    yaw: f32,
    scale: f32,
}
impl Berth {
    const fn new(vessel: usize, x: i32, z: i32, yaw: f32, scale: f32) -> Self {
        Self {
            vessel,
            x,
            z,
            yaw,
            scale,
        }
    }

    fn offset(self) -> Vec3 {
        Vec3::new(self.x as f32, 0., self.z as f32)
    }
}

// Primary coast moorings follow quayFleet.js and maritime.js in SkyArcWeb 0.7.4.
const OUTER: &[Berth] = &[
    Berth::new(3, -1548, 3861, 1.203, 1.07),
    Berth::new(2, -1477, 3905, -2.23, 1.36),
    Berth::new(6, -1414, 3862, -1.96, 0.98),
    Berth::new(2, -1311, 3817, 2.68, 1.16),
    Berth::new(3, -1179, 3855, 0.58, 1.37),
    Berth::new(2, -1116, 3907, -1.16, 1.12),
    Berth::new(3, -1327, 3945, -1.88, 1.21),
    Berth::new(2, -1247, 3793, 2.56, 0.86),
    Berth::new(10, -3110, 5970, 0.63, 1.),
    Berth::new(13, 2698, 8270, 1.21, 1.04),
    Berth::new(9, -1516, 5360, 0.48, 1.),
    Berth::new(4, 1850, 7350, 2.87, 1.01),
    Berth::new(12, -420, 9980, 1.13, 1.),
    Berth::new(5, 930, 8765, -0.14, 1.1),
    Berth::new(1, -1004, 8927, 1.8, 1.24),
    Berth::new(1, -1130, 6650, 1.0, 1.07),
    Berth::new(11, -2457, 9320, 0.36, 1.02),
    Berth::new(8, 225, 8227, -1.2, 1.1),
];

struct Library {
    mesh: Mesh,
    ranges: [(Range<usize>, Range<usize>); TYPES],
}
impl Library {
    fn new() -> Self {
        let mesh = decode(CATALOGUE);
        let (mut v, mut i) = (0, 0);
        let ranges = std::array::from_fn(|id| {
            let first = (v, i);
            while v < mesh.vertices.len() && mesh.vertices[v].part == id as f32 {
                v += 1;
            }
            while i < mesh.indices.len() && (mesh.indices[i] as usize) < v {
                i += 1;
            }
            (first.0..v, first.1..i)
        });
        assert_eq!((v, i), (mesh.vertices.len(), mesh.indices.len()));
        Self { mesh, ranges }
    }

    fn add(&self, target: &mut Mesh, berth: Berth) {
        let (v, i) = self.ranges[berth.vessel].clone();
        let origin = berth.offset();
        let q = Quat::from_rotation_y(berth.yaw);
        let base = target.vertices.len() as u32;
        let first = v.start as u32;
        let variant = (berth.x + 3 * berth.z).rem_euclid(7) as f32;
        let grade = [0.87 + 0.035 * variant, 1., 1.08 - 0.025 * variant];
        target
            .vertices
            .extend(self.mesh.vertices[v].iter().map(|raw| {
                let d = berth.scale * (q * Vec3::from(raw.p));
                let mut paint = raw.paint;
                // 12+12 bits in a float. This recovers the waterline pivot to 1/16 m
                // even at map edges, preserving one rigid wave phase for all faces.
                let p = origin + d;
                let pack = |p: f32| ((p * 16.).round_ties_even() + 2048.).clamp(0., 4095.) as u32;
                paint[3] = (pack(p.x - origin.x) | (pack(p.z - origin.z) << 12)) as f32;
                for (ch, tint) in paint[..3].iter_mut().zip(grade) {
                    *ch *= tint;
                }
                Vertex {
                    p: p.to_array(),
                    n: (q * Vec3::from(raw.n)).to_array(),
                    paint,
                    part: FIRST + berth.vessel as f32,
                }
            }));
        target
            .indices
            .extend(self.mesh.indices[i].iter().map(|j| base + (j - first)));
    }
}

pub(super) fn place(target: &mut Mesh) {
    let kit = Library::new();
    // Group nearby anchorages using a
    // stable order so order of vertices is identical on phone and desktop.
    let mut anchorages = std::collections::BTreeMap::new();
    for boat in OUTER {
        let cell = (boat.x.div_euclid(512), boat.z.div_euclid(512));
        anchorages.entry(cell).or_insert_with(Vec::new).push(*boat);
    }
    for group in anchorages.values() {
        let first = target.indices.len();
        for &boat in group {
            kit.add(target, boat);
        }
        target.sector(first, None, 4.);
    }
}

#[cfg(test)]
pub(crate) fn survey(out: &mut impl std::io::Write) {
    for b in OUTER.iter().copied() {
        writeln!(
            out,
            "boat {} {} {} {} {}",
            b.x, b.z, b.yaw, b.scale, b.vessel
        )
        .unwrap();
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn boats_clear_the_bank_and_south_sound() {
        let kit = Library::new();
        let mut tmp = Mesh::default();
        let mut occupied: Vec<(Vec3, Vec3)> = Vec::new();
        for (number, boat) in OUTER.iter().copied().enumerate() {
            tmp.vertices.clear();
            tmp.indices.clear();
            kit.add(&mut tmp, boat);
            assert!(tmp.indices.len() > 400 && tmp.indices.len() % 3 == 0);
            let mut high = -1000.0_f64;
            let mut lo = Vec3::splat(f32::MAX);
            let mut hi = Vec3::splat(f32::MIN);
            for v in &tmp.vertices {
                lo = lo.min(Vec3::from(v.p));
                hi = hi.max(Vec3::from(v.p));
                assert!(Vec3::from(v.n).is_normalized());
                assert!(v.p.iter().chain(v.paint.iter()).all(|x| x.is_finite()));
                let word = v.paint[3] as u32;
                let a = ((word & 4095) as f32 - 2048.) / 16.;
                let b = ((word >> 12) as f32 - 2048.) / 16.;
                assert!((a - v.p[0] + boat.x as f32).abs() < 0.035);
                assert!((b - v.p[2] + boat.z as f32).abs() < 0.035);
                assert_eq!(((v.p[0] * 16.).round_ties_even() / 16. - a), boat.x as f32);
                assert_eq!(((v.p[2] * 16.).round_ties_even() / 16. - b), boat.z as f32);
                high = high.max(sky_world::ground(v.p[0] as f64, v.p[2] as f64));
                assert!(v.p[2] < 19000.);
            }
            for (earlier, (a, b)) in occupied.iter().enumerate() {
                assert!(
                    hi.x + 1. < a.x || lo.x > b.x + 1. || hi.z + 1. < a.z || lo.z > b.z + 1.,
                    "Berths {number} and {earlier} overlap"
                );
            }
            occupied.push((lo, hi));
            assert!(
                high < lo.y as f64 - 0.25,
                "Stranded {number}, type {}, x {} z {}: {high}",
                boat.vessel,
                boat.x,
                boat.z
            );
        }
    }

    #[test]
    fn remaining_anchors_are_drawn_with_a_bounded_cost() {
        let mut m = Mesh::default();
        place(&mut m);
        let mut seen = [0; TYPES];
        for v in &m.vertices {
            seen[v.part as usize - FIRST as usize] += 1;
        }
        assert!(OUTER.iter().all(|b| seen[b.vessel] > 100));
        assert_eq!(m.scenery.last().unwrap().far.end, m.indices.len() as u32);
        assert!(m.scenery.len() <= 32);
        println!(
            "{} hulls / {} sectors / {} vertices / {} triangles",
            OUTER.len(),
            m.scenery.len(),
            m.vertices.len(),
            m.indices.len() / 3
        );
        assert!(m.vertices.len() <= 110000);
        assert!(m.indices.len() <= 3 * 50000);
    }
}
}

use super::{Mesh, Vertex};
use glam::{Quat, Vec3};
#[cfg(test)]
pub(crate) use marina::survey;
pub fn populate(m: &mut Mesh) {
    let bytes = include_bytes!("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/work/f230/graphics/assets/harbour.mesh");
    let mut data = bytes.as_slice();
    let mut take = |n| {
        let (a, b) = data.split_at(n);
        data = b;
        a
    };
    let mut kit = Vec::new();
    for _ in 0..7 {
        let nv = u32::from_le_bytes(take(4).try_into().unwrap());
        let ni = u32::from_le_bytes(take(4).try_into().unwrap());
        let v: Vec<Vertex> = take(nv as usize * 44)
            .chunks_exact(44)
            .map(bytemuck::pod_read_unaligned)
            .collect();
        let i: Vec<u32> = take(ni as usize * 4)
            .chunks_exact(4)
            .map(|a| u32::from_le_bytes(a.try_into().unwrap()))
            .collect();
        kit.push((v, i));
    }
    let mut add = |id: usize, offset: Vec3, angle: f32, kind: f32| {
        let start = m.indices.len();
        let q = Quat::from_rotation_y(angle);
        let base = m.vertices.len() as u32;
        let (v, i) = &kit[id];
        m.vertices.extend(v.iter().map(|a| {
            let p = q * Vec3::from_array(a.p) + if id == 1 { Vec3::ZERO } else { offset };
            let n = q * Vec3::from_array(a.n);
            let mut paint = a.paint;
            for channel in &mut paint[..3] {
                *channel = channel.powf(1.68);
            }
            Vertex {
                p: p.to_array(),
                n: n.to_array(),
                part: kind,
                paint,
            }
        }));
        m.indices.extend(i.iter().map(|j| base + j));
        m.sector(
            start,
            (id == 1).then_some(offset + Vec3::Y * 128.),
            if id == 1 { 9. } else { 4. },
        );
    };
    for (park, (x, z, n, k, dx, dz)) in [
        (-855, 8490, 3, 4, -448, -475),
        (1820, 9360, 3, 3, 421, 453),
        (-2690, 5280, 2, 3, 457, 480),
    ]
    .into_iter()
    .enumerate()
    {
        for i in 0..n {
            for j in 0..k {
                let u = x + i * dx + j * 31;
                let v = z + j * dz - i * 79;
                if sky_world::ground(u as f64, v as f64) > -18. {
                    continue;
                }
                add(0, Vec3::new(u as f32, 0., v as f32), 0.486, 5.);
                add(
                    1,
                    Vec3::new(u as f32, 0., v as f32),
                    0.,
                    10. + (park * 16 + i as usize * 4 + j as usize) as f32,
                );
            }
        }
    }
    for (id, sites) in [
        (
            2,
            [
                (-160, 8498),
                (-284, 7930),
                (-297, 7380),
                (-309, 6730),
                (-284, 6090),
                (-178, 5320),
                (-280, 4610),
            ],
        ),
        (
            3,
            [
                (70, 8522),
                (94, 7910),
                (105, 7370),
                (193, 6703),
                (226, 6077),
                (215, 5316),
                (254, 4610),
            ],
        ),
    ] {
        for (x, z) in sites {
            add(id, Vec3::new(x as f32, 0., z as f32), 0., 6.);
        }
    }
    for (id, x, z, a) in [
        (4, -410, 7620, 0.57),
        (4, 450, 5780, 1.31),
        (4, 648, 8700, -1.32),
        (4, -139, 2711, 0.89),
        (5, -815, 5160, 1.1),
        (5, -944, 9623, 1.33),
        (6, -328, 6850, 1.74),
        (6, 717, 2531, 1.88),
    ] {
        if sky_world::ground(x as f64, z as f64) < -5. {
            add(id, Vec3::new(x as f32, 0., z as f32), a, 5.);
        }
    }
    marina::place(m);
}
}
const DATA:&str="/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/maclab/i02/data";const CARS:&str="/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/work/f230/graphics/assets/traffic.bin";
#[link(name="System")]
extern "C" {
    fn CC_SHA256(data:*const u8,n:u32,out:*mut u8)->*mut u8;
}
fn stamp<T: bytemuck::Pod>(v:&[T])->String {
    let n:u32=std::mem::size_of_val(v).try_into().unwrap();
    assert!(n>0);
    let mut h=[0u8;32];
    // SAFETY: Pod has no uninitialized padding. The slice is live for the whole call.
    let p=unsafe{CC_SHA256(v.as_ptr().cast::<u8>(),n,h.as_mut_ptr())};
    assert_eq!(p,h.as_mut_ptr());
    let s:String=h.into_iter().map(|b|format!("{b:02x}")).collect();
    format!("{n},{s}")
}
fn index_stamp(m:&Mesh)->String {
    if m.vertices.len()<=65536 {
        stamp(&m.indices.iter().map(|&i|u16::try_from(i).unwrap()).collect::<Vec<_>>())
    } else {stamp(&m.indices)}
}
include!("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs/D1/r4/surfaces4.rs");}
fn main(){cpu::run()}
