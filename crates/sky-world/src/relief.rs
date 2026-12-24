//! Shared rendered/contact surface. The 32 m authoring survey remains available
//! as ground() for Web parity and procedural layout. This layer evaluates
//! world-anchored, slope-aware rock ridges and beach ripples on two lattices.
use super::{ground, water, HALF_EXTENT};
use std::sync::OnceLock;
pub const STEP: usize = 16;
pub const NODES: usize = 2 * HALF_EXTENT as usize / STEP + 1;
const MASK: &[u8; 98304] = include_bytes!("../../../graphics/assets/district.mask");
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
                .min(6),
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
