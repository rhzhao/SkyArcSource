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

#[allow(private_interfaces)]mod cpu{
include!("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs/D1/r3/scan.rs");
use crate as sky_world;
pub const SPAN: f32 = sky_world::HALF_EXTENT as f32;
pub const SIDE: usize = 2 * sky_world::HALF_EXTENT as usize / 1024;
pub const NODES: usize = sky_world::relief::NODES;
mod lighting {use crate as sky_world;use super::NODES;
#[cfg(test)]
use super::SPAN;
use glam::Vec3;
/// Build157 per-period look table (sun vectors, late-light switches, mirror fades).
mod period{pub(crate) const DAY_SUN: [f32; 3] = [0.63, 0.92, 0.42];
/// Low sun of the dusk channel. Night keeps this vector with zero intensity.
pub(crate) const LOW_SUN: [f32; 3] = [-0.46, 0.162, -1.];
/// Same azimuth as slot 2 in Build 190. The sun is below the horizon.
/// This direction is for scattering, never a ray to a direct light.
pub(crate) const TWILIGHT_SUN: [f32; 3] = [-0.285, -0.038128457, -1.];
/// Historical +4.73° reference. No current period selects this bake.
pub(crate) const SUNSET_SUN: [f32; 3] = [-0.285, 0.086, -1.];

}
const RADIUS: f32 = (NODES / 2) as f32;

pub fn light(day: bool) -> Vec3 {
    Vec3::from_array(if day { period::DAY_SUN } else { period::LOW_SUN }).normalize()
}

pub fn heights() -> &'static [f32] {
    sky_world::relief::grid()
}

fn sample(h: &[f32], x: f32, z: f32) -> f32 {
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

pub fn eclipse(p: Vec3, sun: Vec3) -> f32 {
    // Also applies to coastal spray. A below-horizon direction describes
    // the sky only and must never be marched into the ground.
    if sun.y <= 0. { return 0.; }
    let h = heights();
    let mut t = 16.;
    let mut occ = 0f32;
    for _ in 0..20 {
        let v = p + sun * t;
        if v.y > 4150. || v.x.abs().max(v.z.abs()) > super::SPAN {
            break;
        }
        let slope = (sample(h, v.x, v.z) - v.y - 1.55) / (1.6 + 0.013 * t);
        occ = occ.max(0.5 + 0.5 * slope);
        if occ >= 1. {
            return 1.;
        }
        t = 1.37 * t + 6.;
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
        let channel = |day| if self.needs(day) { eclipse(p, self.direction(day)) } else { 0. };
        [channel(true), channel(false), 0., 0.]
    }
}
}
fn terrain_vertex(_:(), x: f32, z: f32) -> Vertex {
    let coast = x as i32 % 16 != 0 || z as i32 % 16 != 0;
    let y = if coast {
        sky_world::relief::coast_post(x, z)
    } else {
        sky_world::relief::post(x, z)
    };
    let r = if (y - sky_world::water(x.into(), z.into()) as f32).abs() < 6. {
        2.
    } else {
        16.
    };
    let get = |a: f32, b: f32| {
        let (a, b) = (a.clamp(-SPAN, SPAN), b.clamp(-SPAN, SPAN));
        if r == 2. {
            sky_world::relief::coast_post(a, b)
        } else if coast {
            sky_world::relief::coarse(a.into(), b.into())
        } else {
            sky_world::relief::post(a, b)
        }
    };
    let n = Vec3::new(
        get(x - r, z) - get(x + r, z),
        r * 2.,
        get(x, z - r) - get(x, z + r),
    )
    .normalize();
    Vertex {
        p: [x, y, z],
        n: n.to_array(),
        paint: lighting::Bake::Survey.mask(Vec3::new(x, y, z)),
        part: 0.,
    }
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
mod cov{pub(super) fn port_clear(x: f32, z: f32) -> bool {
    if (560. ..1360.).contains(&x) && (-3880. ..-2680.).contains(&z) {
        const PORT: &[u8; 30000] = include_bytes!("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/work/f230/graphics/assets/atlas154/port.bin");
        let cell = (z + 3880.) as usize / 2 * 400 + (x - 560.) as usize / 2;
        return PORT[cell/8] & (1 << (cell%8)) != 0;
    }
    false
}
fn atlas_cell(x: f32, z: f32) -> Option<usize> {
    if !(-512. ..4608.).contains(&x) || !(-5632. ..-512.).contains(&z) {
        return None;
    }
    let row = (z.floor() as i32 + 5632) as usize / 4;
    let col = (x.floor() as i32 + 512) as usize / 4;
    Some(row * 1280 + col)
}

pub(crate) fn zone(x: f32, z: f32) -> u8 {
    let zones: &[u8; 1280 * 1280] = include_bytes!("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/work/f230/graphics/assets/atlas152/zones.bin");
    atlas_cell(x, z).map_or(0, |i| zones[i])
}

}
mod lodge{mod cable{use glam::Vec3;const START: Vec3 = Vec3::new(-7968., 0., 5088.);
const FORWARD: Vec3 = Vec3::new(-0.36, 0., 0.9329523);
const SIDE: Vec3 = Vec3::new(0.9329523, 0., 0.36);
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
}const X: f32 = -7936.;
const Z: f32 = 4992.;
pub(super) fn reserve(x: f32, z: f32) -> bool {
    let u = (x - X).abs();
    let v = z - Z;
    (u < 96. && (-18.0..58.).contains(&v))
        || (u < 22. && (-91.0..-16.).contains(&v))
        || cable::reserve(x, z)
}
}
struct Dice(u32);
impl Dice {
    fn next(&mut self) -> f32 {
        self.0 = self.0.wrapping_mul(1664525).wrapping_add(1013904223);
        (self.0 >> 8) as f32 / 16777216.
    }
}

pub(crate) fn ranges(
    count: u32,
    tiers: Range<u32>,
    delta: Vec3,
    radius: f32,
) -> (Range<u32>, Range<u32>) {
    // Conservatively subtract the entire tile extent. Trees fade before
    // reaching the edge of the range, so crossing a boundary never changes
    // the silhouette of a visible stand.
    let near = delta.length() - radius;
    let end = if near >= 5400. {
        0
    } else if near >= 2300. {
        tiers.start
    } else if near >= 940. {
        tiers.end
    } else {
        count
    };
    let layers = if near < 330. { 24 } else { 12 };
    (0..layers, 0..end)
}

fn partition(stems: &mut [Vertex], low: f32) -> usize {
    let mut limit = 0;
    for i in 0..stems.len() {
        if stems[i].n[0] >= low {
            stems.swap(limit, i);
            limit += 1;
        }
    }
    limit
}

// Radius / height for each model in Grove.blend, in atlas order.
const RADII: [f32; 36] = [
    0.21, 0.30, 0.125, 0.48, 0.265, 0.22, 0.36, 0.52, 0.18, 0.102, 0.39, 0.235, 0.38, 0.27, 0.52,
    0.40, 0.26, 0.445, 0.49, 0.38, 0.53, 0.34, 0.22, 0.46, 0.64, 1.21, 0.87, 0.83, 0.53, 1.0,
    0.345, 0.97, 0.92, 0.48, 1.4, 0.81,
];
fn ramp(a: f32) -> f32 {
    let u = a.clamp(0., 1.);
    u * u * (3. - 2. * u)
}
fn protected(x: f32, z: f32,atlas:Option<u8>) -> bool {
    #[cfg(not(feature = "survey143"))]
    if cov::zone(x,z)&atlas.unwrap()!=0 { return true; }
    if atlas.is_some() {
        #[cfg(not(feature = "survey143"))]
        if cov::port_clear(x,z) { return true; }
        if (-800. ..800.).contains(&x) && (-2400. ..-800.).contains(&z) {
            const CLEAR: &[u8; 20000] = include_bytes!("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/work/f230/graphics/assets/atlas154/grove.bin");
            let bit = ((z + 2400.) as usize / 4).min(399)*400 + ((x+800.) as usize / 4).min(399);
            if CLEAR[bit/8] & (1 << (bit%8)) != 0 { return true; }
        }
        if (1904. ..2400.).contains(&x) && (3216. ..3904.).contains(&z) { return true; }
    }
    sky_world::airfield_reserve(x, z)
        || lodge::reserve(x, z)
        || district::reserve(x, z)
        || sky_world::plan::studio_cleared(x, z)
        || sky_world::plan::on_plot(x, z)
        || sky_world::plan::on_lane(x, z)
        
}

// Indexing by ground cell keeps stands stable during tile eviction, map
// expansion and changes to roads or airport clearances elsewhere.
fn patch(a: f32, b: f32) -> Dice {
    let ix = (a / 32.) as i32 as u32;
    let iz = (b / 32.) as i32 as u32;
    let seed = ix.wrapping_mul(0x9e3779b1) ^ iz.wrapping_mul(0x85ebca6b);
    Dice((seed ^ (seed >> 16)).wrapping_mul(0x7feb352d))
}

fn canopy(atlas:Option<u8>,bake: lighting::Bake, vertices: &mut [Vertex], first: usize, x: f32, z: f32) {
    if bake == lighting::Bake::Night {
        return;
    }
    let (terrain, plants) = vertices.split_at_mut(first);
    let sun = [true, false].map(|day| {
        let s = bake.direction(day);
        // A low sun is cut off by neighbouring crowns. Use a shorter
        // effective path for the understorey in the combined mask.
        s * (-0.46 / s.y.max(0.45))
    });
    for tree in plants {
        let [height, radius, _] = tree.n;
        if height < 4. {
            continue;
        }
        let area = (2.25 / 256.) * radius * radius;
        for (channel, light) in sun.iter().enumerate() {
            if !bake.needs(channel == 0) {
                continue;
            }
            let u = (tree.p[0] - x + light.x * height).clamp(0., 1024.) / 16.;
            let v = (tree.p[2] - z + light.z * height).clamp(0., 1024.) / 16.;
            let (i, j) = ((u as usize).min(63), (v as usize).min(63));
            let a = j * 65 + i;
            let (b, c) = (u - i as f32, v - j as f32);
            let k = 2 + channel;
            terrain[a].paint[k] += area * (1. - b) * (1. - c);
            terrain[a + 1].paint[k] += area * b * (1. - c);
            terrain[a + 65].paint[k] += area * (1. - b) * c;
            terrain[a + 66].paint[k] += area * b * c;
        }
    }
    for (i, v) in terrain[..4225].iter_mut().enumerate() {
        let (col, row) = (i % 65, i / 65);
        if col == 0 || row == 0 || col == 64 || row == 64 {
            // Avoid a seam between two independently streamed sets of
            // plants. Shared edge nodes use a common biome estimate.
            let [a, h, b] = v.p;
            let density = 0.22 + 0.14 * (0.013 * a - 0.0108 * b + 1.6 * (0.009 * b).sin()).sin();
            let shade = if protected(a,b,atlas) {
                0.
            } else {
                density
                    * ramp((h - 10.) / 35.)
                    * ramp((1160. - h) / 260.)
                    * ramp((v.n[1] - 0.68) * 4.)
            };
            if bake.needs(true) {
                v.paint[2] = shade;
            }
            if bake.needs(false) {
                v.paint[3] = shade;
            }
        } else {
            for k in 2..4 {
                let strength = v.paint[k];
                v.paint[k] = strength / (1. + strength);
            }
        }
    }
    // Coastal refinements duplicate the corner nodes. Sample the same
    // mask so that the denser beach mesh shares the inland light level.
    let (grid, coast) = terrain.split_at_mut(4225);
    for v in coast {
        let u = (v.p[0] - x) / 16.;
        let w = (v.p[2] - z) / 16.;
        let (col, row) = ((u as usize).min(63), (w as usize).min(63));
        let at = col + 65 * row;
        let (b, c) = (u - col as f32, w - row as f32);
        for k in 2..4 {
            let [q, r, t, s] = [at, at + 1, at + 65, at + 66].map(|j| grid[j].paint[k]);
            v.paint[k] = (q + (r - q) * b) * (1. - c) + (t + (s - t) * b) * c;
        }
    }
}
// At a 16 m / 2 m join, the coastal triangle fan is not the
// interpolation plane of either grid. Use the exact emitted triangles.
fn fan_height(m: &Mesh, span: Range<u32>, x: f32, z: f32) -> Option<f32> {
    for tri in m.indices[span.start as usize..span.end as usize].chunks_exact(3) {
        let [a, b, c] = [tri[0], tri[1], tri[2]].map(|k| Vec3::from(m.vertices[k as usize].p));
        let q = Vec3::new(x, 0., z) - a;
        let area = |u: Vec3, v: Vec3| u.x * v.z - u.z * v.x;
        let r = area(b - a, c - a);
        let (u, v) = (area(q, c - a) / r, area(b - a, q) / r);
        if u >= 0. && v >= 0. && u + v <= 1. {
            return Some(a.y + u * (b.y - a.y) + v * (c.y - a.y));
        }
    }
    None
}

impl Mesh {
    pub(super) fn decorate(&mut self, x: f32, z: f32, fans: &[Range<u32>]) {
        let first_stem=self.vertices.len();
        // Reuse the vertices already sampled by detailed(). Each patch has
        // two independent planar slopes and four-by-four stratified sites.
        for j in 0..32 {
            for i in 0..32 {
                // Preserve the original density and stable seeding per 32 m stand.
                let at = 2 * i + j * 130;
                let [a, b, c, d] = [at, at + 2, at + 130, at + 132].map(|q| self.vertices[q].p[1]);
                let h = 0.5 * (b + c);
                if !(2.0..=1420.).contains(&h) {
                    continue;
                }
                let dx = (b + d - a - c) / 64.;
                let dz = (c + d - a - b) / 64.;
                let grade = dx * dx + dz * dz;
                if grade > 1.2 {
                    continue;
                }
                let ox = x + 32. * i as f32;
                let oz = z + 32. * j as f32;
                let lake = sky_world::water((ox + 16.).into(), (oz + 16.).into()) as f32;
                if h < lake - 14. || (h > 1190. && lake < 1000.) {
                    continue;
                }
                let mut dice = patch(ox, oz);
                let wind = (0.013 * ox - 0.0108 * oz + (oz * 0.009).sin() * 1.6).sin();
                let copse = (0.005 * ox + 0.023 * oz).cos() * 0.18 + wind * 0.29;
                let moisture = (0.51 + copse + 0.13 * dx + 0.14 * dz).clamp(0., 1.);
                // Blend the treeline into gullies beside the high lake.
                // A binary altitude cutoff made a straight strip at the old water mask.
                let upland = ramp((lake - 980.) / 284.);
                let line = (992. + 178. * moisture) * (1. - upland)
                    + (1360. + wind * 21. + copse * 29.) * upland;
                let growth = ramp((line - h) / 141.) * (1. - 0.84 * ramp((grade - 0.41) * 1.27));
                let richness = ramp((moisture - 0.17) * 1.75);
                // Branching gullies collect a darker, tighter canopy. Keep
                // clearings at convex brows and shift the tree line by aspect.
                let valley = ((a + d - b - c).abs() * 0.061).min(1.);
                let lee = ramp((0.5 + 0.67 * dx - 0.38 * dz).clamp(0., 1.));
                // Link open meadows through the foothills. Retain sheltered
                // copses and leave high protected forests at full density.
                let clearing = if h < 590. && sky_world::regions::alpine(ox, oz) < 0.1 {
                    let curl = (oz * 0.0031 + (ox * 0.006).cos()).sin();
                    let bands = (ox * 0.0049 + 1.4 * curl).sin() + (oz * 0.007 + wind * 0.23).sin();
                    ramp((bands + 0.42) * 0.91)
                        * ramp((h - 38.) / 52.)
                        * ramp((515. - h) / 170.)
                        * (1. - ramp(grade * 12.))
                } else {
                    0.
                };
                let density = (1. - 0.992 * clearing)
                    * ((0.35 + 0.57 * richness + 0.12 * lee + 0.076 * valley) * growth).min(0.99);
                if density < 0.005 {
                    continue;
                }
                let terrain = self.vertices[at].paint;
                let family = dice.next();
                let tint = 0.54 * dice.next() + 0.46 * moisture;
                let cold = h > 590. || lake > 1000.;
                for site in 0..16 {
                    if dice.next() > density {
                        continue;
                    }
                    let u = ((site % 4) as f32 + 0.10 + dice.next() * 0.8) * 0.25;
                    let v = ((site / 4) as f32 + 0.10 + dice.next() * 0.8) * 0.25;
                    let px = ox + u * 32.;
                    let pz = oz + v * 32.;
                    let (sx, sz) = ((u * 2.) as usize, (v * 2.) as usize);
                    let q = at + sx + 65 * sz;
                    let [sw, se, nw, ne] =
                        [q, q + 1, q + 65, q + 66].map(|p| self.vertices[p].p[1]);
                    let (fu, fv) = (u * 2. - sx as f32, v * 2. - sz as f32);
                    let py = if let Some(span) = fans
                        .get(2 * i + sx + 64 * (j * 2 + sz))
                        .filter(|s| !s.is_empty())
                    {
                        fan_height(self, span.clone(), px, pz).unwrap_or_else(|| crate::relief::surface(px as f64,pz as f64)as f32)
                    } else if fu + fv <= 1. {
                        sw + fu * (se - sw) + fv * (nw - sw)
                    } else {
                        ne + (1. - fu) * (nw - ne) + (1. - fv) * (se - ne)
                    };
                    let bank = py - sky_world::water(px.into(), pz.into()) as f32;
                    if bank < 3.8 || py > line || protected(px,pz,Some(127u8)) {
                        continue;
                    }
                    let cohort = if dice.next() < 0.63 {
                        family
                    } else {
                        dice.next()
                    };
                    let age = dice.next();
                    let roll = dice.next();
                    let pick = (cohort * 12.) as usize;
                    let (k, height) = if bank < 8. || roll < 0.16 {
                        let k = if bank < 25. {
                            [27, 30, 32, 28][pick % 4]
                        } else {
                            24 + pick
                        };
                        (k, 0.75 + age * 2.6)
                    } else if roll < 0.35 || bank < 14. {
                        (12 + pick, 4.6 + 7.3 * age)
                    } else {
                        // Fir, larch, cedar and hemlock dominate the high
                        // valleys. Willow and birch loosely follow the water.
                        let k = if cold {
                            [0, 4, 5, 6, 8, 1, 4, 0, 0, 8, 1, 5][pick]
                        } else if bank < 48. && roll < 0.53 {
                            [7, 11, 2][pick % 3]
                        } else {
                            pick
                        };
                        (k, 12. + (7. + 9. * growth + 4. * moisture) * age)
                    };
                    let radius = height * RADII[k] * (0.81 + 0.39 * dice.next());
                    let tone = 0.48 * tint + 0.32 * dice.next() + 0.11 * lee + 0.09 * valley;
                    // Keep shades separated in one scalar; the fraction is
                    // the exposure to the low sun, the integer the high sun.
                    let occlusion = (terrain[0] * 255.).round() + 0.5 * terrain[1];
                    // Consume both draws before filtering. Adjacent parcels
                    // outside the plan must retain their exact species and poses.
                    let angle = dice.next() * std::f32::consts::TAU;
                    let variant = dice.next();
                    if district::downtown(px, pz) || district::island(px, pz) {
                        continue;
                    }
                    self.vertices.push(Vertex {
                        // The two transparent gutter pixels and first bark
                        // pixels must be below the surface even on steep faces.
                        p: [px, py - height * 0.06 - 0.11, pz],
                        n: [height, radius, tone],
                        paint: [k as f32, angle, variant, occlusion],
                        part: 2.,
                    });
                }
            }
        }

        canopy(Some(127),lighting::Bake::Survey,&mut self.vertices,first_stem,x,z);let stems = &mut self.vertices[first_stem..];
        let tall = partition(stems, 12.);
        let mid = tall + partition(&mut stems[tall..], 4.);
        self.casters = tall as u32..mid as u32;
    }
}

// Byte-for-byte CPU reconstruction of the inputs in immutable terrain buffers.
// Uses the OS SHA-256 routine only for comparing completed byte streams.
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

pub fn run(){
    let mut meta=csv_file("stands.csv","tile,k,vertex,raw_le");
    let mut pin=csv_file("stands_buffer.csv","label,vbytes,vsha,ibytes,isha");
    let mut requested=BTreeMap::<usize,Vec<usize>>::new();
    for row in std::fs::read_to_string("trees.csv").unwrap().lines().skip(1){
        let v:Vec<usize>=row.split(',').map(|d|d.parse().unwrap()).collect();
        requested.entry(v[0]).or_default().push(v[1]);
    }
    for (id,seq)in requested{
        let m=detailed(id);writeln!(pin,"{},{},{}",id,stamp(&m.vertices),index_stamp(&m)).unwrap();
        for (k,(j,v))in m.vertices.iter().enumerate().filter(|(_,x)|x.part==2.).enumerate(){
            if seq.contains(&k){
                let payload=bytemuck::bytes_of(v).iter().map(|b|format!("{b:02x}")).collect::<String>();
                writeln!(meta,"{id},{k},{j},{payload}").unwrap();
            }
        }
    }
}
}
fn main(){cpu::run()}
