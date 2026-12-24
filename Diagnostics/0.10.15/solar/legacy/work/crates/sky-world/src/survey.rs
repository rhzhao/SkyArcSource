//! Rebuild the perimeter elevation tiles using only the original boundary.
//!
//! From the project root, with Rust on PATH:
//! ```text
//! rustc --edition=2021 -O crates/sky-world/src/survey.rs -o .local/make-survey
//! .local/make-survey
//! ```
//! The output is 1/16 metre unsigned little-endian height biased by 256 m.
//! Rows are north-to-south. The centre 1025 x 1025 points are omitted.
//! The runtime directly addresses these bytes without allocating a second grid.
use std::{fs, time::Instant};

const OLD: &[u8] = include_bytes!("../../../fixtures/world/heights.u16");

#[inline]
fn ease(a: f64, b: f64, x: f64) -> f64 {
    let t = ((x - a) / (b - a)).clamp(0., 1.);
    t * t * (3. - 2. * t)
}
#[inline]
fn mix(a: f64, b: f64, t: f64) -> f64 {
    a + t * (b - a)
}
fn hash(i: i32, j: i32) -> f64 {
    let mut h = (i as u32).wrapping_mul(0x76982121) ^ (j as u32).wrapping_mul(0x8642231d);
    h = h.wrapping_mul(0x7feb352d);
    h = (h ^ (h >> 15)).wrapping_mul(0x846ca68b);
    ((h ^ (h >> 16)) as f64 / 2147483648.) - 1.
}
// Smooth value field in metres. Rotate and dephase each octave below.
fn field(x: f64, z: f64, s: f64) -> f64 {
    let (a, b) = (x / s, z / s);
    let (i, j) = (a.floor() as i32, b.floor() as i32);
    let (u, v) = (ease(0., 1., a - i as f64), ease(0., 1., b - j as f64));
    mix(
        mix(hash(i, j), hash(i + 1, j), u),
        mix(hash(i, j + 1), hash(i + 1, j + 1), u),
        v,
    )
}
fn ridge(x: f64, z: f64) -> f64 {
    let mut a = x + field(x + 754., z, 1710.) * 538. + field(x, z + 641., 375.) * 109.;
    let mut b =
        z + field(x - 213., z + 811., 1304.) * 430. + field(x - 132., z + 471., 320.) * 114.;
    // Fold low frequencies into connected ridgelines. Finer scales are
    // weaker in hanging valleys, roughest around the high arêtes.
    let mut h = 0.;
    let mut weight = 1.;
    for (scale, gain) in [
        (2045., 817.),
        (1043., 481.),
        (490., 243.),
        (228., 99.),
        (117., 51.),
        (52., 21.),
    ] {
        let r = (1. - field(a, b, scale).abs()).powi(3);
        h += weight * gain * r;
        weight = 0.37 + 0.63 * r;
        (a, b) = (0.6 * a - 0.8 * b + 7821., 0.8 * a + 0.6 * b - 4259.);
    }
    250. + h + field(x + 1234., z, 3910.) * 458.
}
// South coast. The old map ends on a high ridge, so run the new valley
// east-west. Dry meanders narrow to tidal rivers toward either head.
fn south(x: f64, z: f64, h: f64) -> f64 {
    let grain = field(x, z, 164.) * 46. + field(x - 57., z + 72., 66.) * 16.;
    let bend = field(x, z + 116., 540.) * 196. + grain;
    let axis = 21040. + (x * 0.00064 - 0.81).sin() * 709. + (x * 0.00122).sin() * 402.;
    let depth = (z - axis + bend).abs();
    let w = 395. + field(x, z, 1660.) * 245. + 330. * (x * 0.00052).sin().abs();
    let width = mix(w, 125., ease(12500., 17000., x.abs()));
    let inner = depth - width;
    let flank = (inner * 0.54).clamp(-176., h.max(0.));
    let mut y = mix(flank, h, ease(340., 2120., inner));
    // Folds of the central basin taper to raised cobble and sandy banks.
    let west = -2210. + field(z, 626., 795.) * 442. + grain * 1.6;
    let east = 3270. + (z * 0.0033 + 0.9).cos() * 383. + bend;
    let back = 18400. + field(x + 15., z, 655.) * 390. + grain;
    let rim = (west - x).max(x - east).max(back - z);
    let sand = 0.11 + 0.3 * ease(-0.5, 0.42, field(x + 299., z, 753.));
    let bay = mix((rim * sand).min(510.).max(-185.), h, ease(360., 2220., rim));
    y = y.min(bay);
    // A meandering tributary in a glaciated U-shaped valley. The lower
    // course is tidal so the existing sea mesh covers its bed.
    let river =
        (x + 6100. + (z * 0.00189).sin() * 610. + (z * 0.0061).sin() * 172. + grain * 0.49).abs();
    let bank = river - 103. + (z * 0.0043).sin() * 27.;
    let sides = mix(0.086 * bank, h, ease(168., 1650., bank));
    y = y.min(sides);
    // Subsidiary rocks grade into steep-sided, larger skerries.
    for (cx, cz, rx, rz, peak, skew) in [
        (-1120., 20700., 550., 1300., 435., 0.33),
        (-114., 22050., 352., 608., 177., -0.24),
        (532., 19840., 383., 612., 270., 0.5),
        (1316., 23150., 853., 1350., 694., -0.38),
        (-1252., 23240., 535., 834., 328., 0.6),
        (113., 21385., 136., 166., 30., 0.25),
        (1450., 19391., 180., 372., 71., -0.45),
        (980., 21622., 172., 117., 21., 0.14),
        (240., 20697., 131., 232., 44., -0.38),
        (-135., 19490., 169., 251., 58., -0.28),
        (1656., 23374., 283., 516., 161., 0.7),
        (-108., 20030., 109., 173., 41., 0.51),
    ] {
        let (a, b) = (x - cx, z - cz);
        if b.abs() > rz * 2. || a.abs() > rx * 2. + b.abs() {
            continue;
        }
        let r = ((a + skew * b + grain) / rx).hypot((b + grain * 0.7) / rz);
        let cone = peak * (1. - r) * (0.82 + field(x, z, 174.) * 0.33);
        let rock = mix(cone, cone.min(-190.), ease(1.04, 1.69, r));
        y = y.max(rock);
    }
    // Flight corridor to the east of the village follows a gravel spit.
    let along = (z - 20480.).abs();
    let air = (x - 4096.).abs();
    let approach = ease(1024., 1690., along);
    let spit = x - 3808. - approach * (338. + grain * 1.25);
    let crest = mix(12., -61., ease(1160., 2410., along));
    let edge = spit.min(4384. - x - approach * (211. + 0.6 * bend));
    let coast = 12. + edge.min(0.) * 0.13;
    let apron = mix(coast, crest, ease(1120., 1700., along));
    // Keep both the 32 m near grid and the 64 m far grid level across
    // the terminal. A shallow valley takes over at either approach.
    let cut = ease(320., 902. + approach * (410. + bend), air);
    let along_margin = ease(2440., 2970., z - 20480.);
    let inlet = 3072. + 413. * (z * 0.0031).sin() + 0.47 * bend;
    let drift = (x - inlet).max(0.) * 0.16;
    let shelf = ease(2340., 3550., z - 20480.) * ease(3340., 3980., x);
    let apron = mix(apron, (-61. + drift * 0.16).min(-1.), along_margin);
    let cut = mix(cut, ease(436., 1230. + bend, air), shelf);
    y = mix(apron, y, cut);
    // Low fishing village. Flat reclaimed quay to windward, gentle
    // terraces landward, bed slopes to deep water under the piers.
    let u = x - 3072.;
    let v = z - 20544.;
    let parcel =
        ease(-840., -191., u) * (1. - ease(709., 792., u)) * (1. - ease(678., 1278., v.abs()));
    let terrace = ((u - 32.) / 672.).clamp(0., 1.);
    let harbour = if u < 0. {
        (u * 7. / 32.).max(-128.)
    } else if u < 32. {
        u / 8.
    } else {
        4. + 8. * terrace + terrace * (1. - terrace) * (v * 0.0048).sin() * 3.
    };
    // The quay is engineered. Beyond the last berth the rocks follow
    // glacial folds. Curve the ends of the spit and erode small coves into
    // its outer beach without touching roads or the approach centreline.
    let inside = mix(y, harbour, parcel);
    let rough = field(x + 719., z, 92.) * 42. + field(z, x - 137., 56.) * 17.;
    let tongue = (v.abs() - 655.).max(0.);
    let point = u + 88. + 125. * (z * 0.0067).cos() + rough + 0.28 * grain;
    let arc = point - tongue * (0.29 + 0.17 * (z * 0.011).cos()) + 68. * (v * 0.015).sin();
    let rim = ease(608., 819., v.abs())
        * (1. - ease(955., 1590., v.abs()))
        * ease(-820., -265., u)
        * (1. - ease(485., 737., u));
    let shore = arc * (0.091 + 0.048 * field(z, x, 248.));
    let fringe = 12. + rough * 0.16 + 5.6 * (u * 0.025 + v * 0.009).sin();
    let cliff = (shore.min(fringe)).max(-116.);
    let beach = mix(inside, cliff, rim);
    // Behind the village. Irregular headlands near the eastern airport
    // margin leave the level training field and clear zone intact.
    let outer =
        ease(4384., 4512., x) * (1. - ease(4790., 5100., x)) * (1. - ease(1200., 1750., along));
    let shelf = 4550. + 111. * (z * 0.0092).cos() + 65. * (z * 0.016).sin() + rough;
    let bank = (shelf - x) * 0.116 + grain * 0.17;
    mix(beach, bank.clamp(-77., 28.), outer * 0.91)
}

// Signed distance into the sea. Keep the old landward bank. Extend the
// side channels across their dry southern saddles to meet the tidal sound.
fn ocean(x: f64, z: f64, h: f64) -> f64 {
    let wave = field(x, z, 908.) * 243. + field(x, z, 165.) * 29. + field(x + 97., z, 74.) * 17.;
    let north = -(z + 20000. + wave + 1100. * (x * 0.0004).sin() + 230. * (x * 0.0021).cos());
    let west = -(x + 21800. + 825. * (z * 0.00062).sin() + wave);
    let east = x - 20100. + wave - 722. * (z * 0.0007).sin() - 212. * (z * 0.00194).cos();
    let bend = field(x, z + 116., 540.) * 196.
        + field(x, z, 164.) * 46.
        + field(x - 57., z + 72., 66.) * 16.;
    let axis = 21040. + (x * 0.00064 - 0.81).sin() * 709. + (x * 0.00122).sin() * 402.;
    // The south airstrip projects beyond the main waterway.
    let port = (1. - ease(300., 1590., (x - 3980.).abs())) * (22480. - axis + bend);
    let south = z - axis + bend - port;
    let side = east.max(west);
    let d = north.max(side).max(south);
    let depth =
        (145. + field(x, z, 1410.) * 32. + field(x, z, 470.) * 8.).min(9. + 0.126 * d.max(0.));
    let shelf = -depth + 0.26 * (-d).max(0.);
    // Side channels taper out south of 15 km. Cut a gradual foreshore
    // through the remaining ridges so there is no cliff along the join.
    let inlet = ease(14300., 15800., z) * ease(-1600., -200., side);
    let shore = mix(h, h.min(shelf), inlet);
    let dry_run = ease(-450., -50., south) * ease(600., 1450., (x - 3980.).abs());
    let shore = mix(shore, shore.min(shelf), dry_run);
    shore.min(mix(shore, shelf, ease(-58., 0., d)))
}

fn extension(x: f64, z: f64) -> f64 {
    let h = ridge(x, z);
    if z >= 18048. {
        return south(x, z, h);
    }
    // Northern basin drained to the west. The other two edges have
    // distinct drainage patterns rather than mirrored copies.
    let grain = field(x, z, 165.) * 29. + field(x + 97., z, 74.) * 17.;
    let wave = field(x, z, 908.) * 243. + grain;
    let north = (z + 20000. + wave + 1100. * (x * 0.0004).sin() + 230. * (x * 0.0021).cos()).abs();
    let west = (x + 21800. + 825. * (z * 0.00062).sin() + wave).abs();
    let east = (x - 20100. + wave - 722. * (z * 0.0007).sin() - 212. * (z * 0.00194).cos()).abs();
    let variable = field(x + 2300., z, 2190.);
    let fjord = north - 784. - variable * 570.;
    let ravine = west - 380. - variable * 295.;
    let river = east - 92. - 41. * field(x, z, 491.);
    let basin = fjord.min(ravine).min(river);
    let coast = fjord.min(ravine);
    let grade = mix(
        0.143,
        0.247 + 0.2 * variable,
        ease(-360., 360., river - coast),
    );
    let val = mix(
        (grade * basin).clamp(-205., 483.),
        h,
        ease(92., 1740., basin),
    );
    if z < 14848. {
        return val;
    }
    // The western and eastern inlets continue into the southern fjord.
    // Blend carved valleys continuously even at the old map's corners.
    let next = south(x, z, h);
    let s = ease(14848., 18048., z);
    mix(val, next, s)
}

fn old(x: f64, z: f64) -> f64 {
    let at = |i: usize, j: usize| {
        let off = 2 * ((i.min(1024)) + 1025 * j.min(1024));
        u16::from_le_bytes([OLD[off], OLD[off + 1]]) as f64 / 16. - 256.
    };
    let (a, b) = (x / 32. + 512., z / 32. + 512.);
    let (i, j) = (a as usize, b as usize);
    mix(
        mix(at(i, j), at(i + 1, j), a.fract()),
        mix(at(i, j + 1), at(i + 1, j + 1), a.fract()),
        b.fract(),
    )
}

fn elevation(x: f64, z: f64) -> f64 {
    let xe = x.clamp(-16384., 16384.);
    let ze = z.clamp(-16384., 16384.);
    let d = (x - xe).hypot(z - ze);
    // Vary the blend length to hide the square perimeter, but always
    // preserve the original profile and its first outward trend.
    let end = 1390. + field(x, z, 1036.) * 352.;
    let new = extension(x, z);
    if d >= end {
        return new;
    }
    let jitter = field(x, z, 621.) * d * 0.19;
    let a = (xe + jitter * ((z - ze) / d).abs()).clamp(-16384., 16384.);
    let b = (ze + jitter * ((x - xe) / d).abs()).clamp(-16384., 16384.);
    let slope = (old(a, b) - old(a - (x - xe) / d * 32., b - (z - ze) / d * 32.)).clamp(-29., 29.);
    let foot = old(a, b) + slope * (d / 32.).min(3.) * (1. - ease(96., 413., d));
    let base = mix(foot, new, ease(0., end, d));
    // Hanging gullies on the face above the inner sound. Carve only
    // above the tree line / valley floor, never raise a flight obstacle.
    let wall = ease(4., 475., d)
        * (1. - ease(17344., 18112., z))
        * ease(16384., 16560., z)
        * (1. - ease(3100., 5300., (x - 4064.).abs()))
        * ease(38., 310., base);
    if wall > 0. {
        let plane = x + z * 0.31 + field(x, z, 512.) * 151.;
        let slots = (1. - field(plane, z * 0.32, 168.).abs()).powi(5);
        let facets = (1. - field(plane - 124., z * 0.63, 72.).abs()).powi(3);
        return base - wall * (slots * 132. + facets * 44.);
    }
    base
}

fn main() {
    let t = Instant::now();
    const N: usize = 1537;
    let mut grid = Vec::new();
    let mut high = 0f64;
    let mut low = 0f64;
    let mut topography = vec![0.; N * N];
    for (q, v) in topography.iter_mut().enumerate() {
        let x = (q % N) as f64 * 32. - 24576.;
        let z = (q / N) as f64 * 32. - 24576.;
        *v = if x.abs().max(z.abs()) <= 16384. {
            old(x, z)
        } else {
            ocean(x, z, elevation(x, z))
        };
    }
    // Two conservative thermal erosion passes redistribute the bouldery
    // material on the steepest slopes, preserving flat terrain and coasts.
    let mut changes = vec![0.; N * N];
    for _ in 0..2 {
        changes.fill(0.);
        for j in 0..N {
            for i in 0..N {
                let q = j * N + i;
                if i.abs_diff(768).max(j.abs_diff(768)) <= 512 {
                    continue;
                }
                let v = topography[q];
                if v < 35. {
                    continue;
                }
                for (ii, jj) in [(i + 1, j), (i, j + 1)] {
                    if ii >= N || jj >= N || ii.abs_diff(768).max(jj.abs_diff(768)) <= 512 {
                        continue;
                    }
                    let n = jj * N + ii;
                    if topography[n] < 35. {
                        continue;
                    }
                    let d = v - topography[n];
                    let excess = (d.abs() - 32.).max(0.);
                    let flow = excess.copysign(d) * 0.19;
                    changes[q] -= flow;
                    changes[n] += flow;
                }
            }
        }
        for (v, &d) in topography.iter_mut().zip(&changes) {
            *v += d;
        }
    }
    for j in 0..N {
        for i in 0..N {
            if i.abs_diff(768).max(j.abs_diff(768)) <= 512 {
                continue;
            }
            let y = topography[j * N + i];
            assert!(y.is_finite() && (-256.0..3840.0).contains(&y));
            high = high.max(y);
            low = low.min(y);
            grid.extend_from_slice(&(((y + 256.) * 16.).round() as u16).to_le_bytes());
        }
    }
    println!(
        "perimeter {} bytes, height {:.1}–{:.1} m, {:?}",
        grid.len(),
        low,
        high,
        t.elapsed()
    );
    fs::write("fixtures/world/archipelago.u16", grid).unwrap();
}
