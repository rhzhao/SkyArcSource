//! World-space maximum height reached by a ray coming from the sun.
//! Two big-endian heights in four channels. Decode each neighbour before
//! filtering to avoid hardware rounding of the high byte at a carry.
//!
//! All positions are relative to the immutable terrain snapshot given to
//! build(). No implicit global cache and no surviving previous sun channel.
//! Sampling the incoming plane before adding the current row prevents the
//! receiving face from always shadowing itself.
use super::{Bake, NODES};
use glam::Vec3;
type Pixel = [u8; 4];

const EMPTY: f32 = -512.;
fn encode(y: f32) -> [u8; 2] {
    (((y - EMPTY) * 12.).round() as u16).to_be_bytes()
}

pub(crate) fn build(terrain: &[f32], bake: Bake) -> Vec<Pixel> {
    assert_eq!(terrain.len(), NODES * NODES);
    if bake == Bake::Night {
        return vec![[0; 4]];
    }
    let mut data = vec![[0; 4]; terrain.len()];
    for (day, slot) in [(true, 0), (false, 2)] {
        if bake.needs(day) {
            sweep(terrain, NODES, bake.direction(day), &mut data, slot);
        }
    }
    data
}

// An adjacent ray already 8 m below the sea cannot shade any
// exposed water or land. It must not pull a valid ray below the
// coastline. Keep the ray heights intact in the propagation array.
fn incoming_height(a: f32, b: f32, f: f32) -> f32 {
    if a.min(b) <= -8. {
        a.max(b)
    } else {
        a + f * (b - a)
    }
}

// Sweep the dominant axis sunward to leeward. Maintaining a maximum on
// fixed parallel rays, rather than propagating a filtered image, prevents
// narrow peaks smearing or fading over kilometres. The transverse pitch is
// 8 m (half a survey interval). Only the final lookup is interpolated.
fn sweep(h: &[f32], n: usize, sun: Vec3, data: &mut [Pixel], slot: usize) {
    let sideways = sun.x.abs() > sun.z.abs();
    let (major, minor) = if sideways {
        (sun.x, sun.z)
    } else {
        (sun.z, sun.x)
    };
    if sun.y <= 0. || major.abs() < 1e-6 {
        return;
    }
    let fall = 16. * sun.y / major.abs();
    let skew = minor / major.abs();
    let mut rays = vec![EMPTY; 6 * n + 6];
    let mut row = vec![0.; n];
    for step in 0..n {
        let r = if major > 0. { n - 1 - step } else { step };
        let index = |c: usize| if sideways { c * n + r } else { r * n + c };
        let offset = 2. * (n as f32 + skew * step as f32);
        let first = offset.floor() as usize;
        let f = offset - first as f32;
        for (c, sample) in row.iter_mut().enumerate() {
            let i = index(c);
            *sample = h[i];
            let k = first + 2 * c;
            // A missing ray has no geometric height. At the edge of the
            // domain keep the valid sample, and never propagate an
            // interpolated receiver value back into the sweep.
            let (a, b) = (rays[k], rays[k + 1]);
            let incoming = incoming_height(a, b, f);
            data[i][slot..slot + 2].copy_from_slice(&encode(incoming));
        }
        for c in 0..n {
            let k = first + 2 * c;
            let here = row[c];
            let prev = row[c.saturating_sub(1)];
            let next = row[(c + 1).min(n - 1)];
            let mut a = here + (prev - here) * (0.5 * f);
            let mut b = here + (next - here) * (0.5 - 0.5 * f);
            // Preserve an isolated summit in the closest ray. The second
            // ray still samples its flank. Do not widen ordinary slopes.
            if here > prev.max(next) {
                // Equal-distance ties must not depend on the sign of
                // the transverse sun component.
                if f <= 0.5 {
                    a = here;
                }
                if f >= 0.5 {
                    b = here;
                }
            }
            rays[k] = (rays[k].max(a) - fall).max(EMPTY);
            rays[k + 1] = (rays[k + 1].max(b) - fall).max(EMPTY);
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    fn decode(p: Pixel, slot: usize) -> f32 {
        u16::from_be_bytes([p[slot], p[slot + 1]]) as f32 / 12. + EMPTY
    }
    #[test]
    fn long_narrow_ridge_removal_water_and_clock() {
        let n = 333;
        let mut h = vec![-10.; n * n];
        let mut out = vec![[0; 4]; h.len()];
        for k in 0..n {
            h[k + 12 * n] = 625.;
        }
        for (day, slot) in [(true, 0), (false, 2)] {
            let sun = super::super::light(day);
            sweep(&h, n, sun, &mut out, slot);
        }
        let receiver = 225 + 232 * n;
        // A 16 m-wide ridge at z=12 casts a 3.52 km shadow at low
        // elevation, but not at noon or on an elevated downstream lake.
        assert!(decode(out[receiver], 0) < 0.);
        assert!((decode(out[receiver], 2) - (625. - 220. * 16. * 0.162)).abs() < 0.1);
        assert!(decode(out[receiver], 2) > 0. && decode(out[receiver], 2) < 150.);
        h.fill(-10.);
        sweep(&h, n, super::super::light(false), &mut out, 2);
        assert!(decode(out[receiver], 2) < 0.);
        let old = out.clone();
        sweep(&h, n, Vec3::NEG_Y, &mut out, 0);
        assert_eq!(old, out);
    }
    #[test]
    fn fixed_suns_follow_the_same_terrain_and_ignore_the_camera() {
        let h = super::super::heights();
        let data = build(h, Bake::Survey);
        assert_eq!(build(h, Bake::Night), [[0; 4]]);
        let mut count = [[0usize; 3]; 2];
        for i in (0..data.len()).step_by(11) {
            let x = (i % NODES) as f32 * 16. - super::super::SPAN;
            let z = (i / NODES) as f32 * 16. - super::super::SPAN;
            for (j, day) in [true, false].into_iter().enumerate() {
                let y = decode(data[i], j * 2);
                let above = y - h[i].max(0.);
                if above > 1. {
                    let kind = if h[i] < 0. {
                        0
                    } else if h[i] > 500. {
                        1
                    } else {
                        2
                    };
                    count[j][kind] += 1;
                    if count[j][kind] <= 3 {
                        eprintln!(
                            "sun={day} kind={kind} x={x} z={z} bed={:.1} horizon={y:.1}",
                            h[i]
                        );
                    }
                }
            }
        }
        eprintln!("sampled sea / mountain / land shadows {count:?}");
        assert!(count[0][1] > 0 && count[1][0] > 0 && count[1][1] > 0);
    }
    #[test]
    fn single_post_and_flat_water() {
        let n = 65;
        for sign in [-1., 1.] {
            let mut out = vec![[0; 4]; n * n];
            let mut h = vec![-8.; n * n];
            let sun = Vec3::new(sign * 0.25, 0.15, -1.).normalize();
            sweep(&h, n, sun, &mut out, 2);
            assert!(out.iter().all(|&p| decode(p, 2) < 0.));
            // Halfway between two rays, 80 m above sea, on an otherwise
            // submerged post grid. At least one of the two flanking
            // receivers must catch its shadow 400 m down-sun.
            h[32 + n] = 80.;
            sweep(&h, n, sun, &mut out, 2);
            let z = 26;
            let x = (32.0 - sign * 6.25) as usize;
            let top = (x..=x + 1)
                .map(|c| decode(out[c + z * n], 2))
                .fold(EMPTY, f32::max);
            assert!((top - 20.).abs() < 0.05, "top={top}");
        }
    }

    #[test]
    fn empty_and_submerged_rays_do_not_erode_a_shore() {
        for h in [EMPTY, -218., -8.] {
            for f in [0.01, 0.37, 0.96] {
                assert_eq!(incoming_height(6., h, f), 6.);
                assert_eq!(incoming_height(h, 6., f), 6.);
                assert!(incoming_height(h, -5., f)<0.);
            }
        }
        assert_eq!(incoming_height(25., 5., 0.25), 20.);
    }

    #[test]
    fn byte_carries_are_linear() {
        for v in [-300., -0.15, 0., 0.6, 2.7, 80.3, 738., 4100.] {
            let [a, b] = encode(v);
            assert!((decode([a, b, 0, 0], 0) - v).abs() < 0.043);
        }
    }
}

/// The real sweep, for gpu/horizon_oracle.rs.
#[cfg(all(test, target_os = "macos"))]
pub(crate) fn sweep_into(h: &[f32], n: usize, sun: Vec3, data: &mut [Pixel], slot: usize) {
    sweep(h, n, sun, data, slot);
}
