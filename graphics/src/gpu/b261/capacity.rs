//! Verify the triangle bound using the actual post-load group records. This
//! applies equally to the district decoder and the packed mixed-page run.
use super::Cluster;
use std::collections::HashMap;

fn key(s: [f32; 4], e: f32) -> [u32; 5] {
    let [x, y, z, r] = s.map(f32::to_bits);
    [x, y, z, r, e.to_bits()]
}

/// Maximum number of output *indices*, including unconditionally fixed leaves.
/// Each group decision is shared by every occurrence of its sphere and error.
/// In a nested, monotone cut the all-visible count telescopes to
/// leaves + sum(accepted_group * (replacement - original)).
pub(super) fn capacity(clusters: &[Cluster]) -> Result<u32, String> {
    if !(1..=262_140).contains(&clusters.len()) {
        return Err("invalid cluster count for compact output".into());
    }
    let mut groups: HashMap<[u32; 5], [u32; 2]> = HashMap::with_capacity(clusters.len() / 3);
    let mut leaves = 0u32;
    let mut next = 0u32;
    for c in clusters {
        let root = c.parent_error == 1e30 || c.parent_error == f32::INFINITY;
        let sound = |s: [f32; 4]| s[3] >= 0.0 && s.iter().all(|v| v.abs() <= 1e8);
        if c.first != next
            || !(1..=128).contains(&c.count)
            || !sound(c.own)
            || !sound(c.parent)
            || !(0.0..=1e8).contains(&c.error)
            || !(c.error < c.parent_error && (root || c.parent_error <= 1e8))
        {
            return Err("bad compact cut record".into());
        }
        // Reject near-equal finite thresholds before either CPU or GPU
        // publication. This margin excludes the CE-3 fixture. It is not a
        // universal floating-point proof. Each dispatch also detects inverted
        // group decisions before writing its indirect draw.
        if !root && f64::from(c.parent_error) < 1.0001 * f64::from(c.error) {
            return Err("unsafe compact cut threshold spacing".into());
        }
        next += c.count; // at most 262140 * 128, likewise each group total
        if c.error == 0.0 {
            leaves += c.count;
        } else {
            groups.entry(key(c.own, c.error)).or_default()[1] += c.count;
        }
        if !root {
            // No nesting tolerance tied to the radius. A large sphere can be
            // very close to the camera, particularly with a 0.025 m near plane.
            let delta = |k: usize| f64::from(c.parent[k]) - f64::from(c.own[k]);
            let room = f64::from(c.parent[3]) - f64::from(c.own[3]);
            if room < 0.0 || delta(0).powi(2) + delta(1).powi(2) + delta(2).powi(2) > room * room {
                return Err("non-nested spheres in compact cut".into());
            }
            groups.entry(key(c.parent, c.parent_error)).or_default()[0] += c.count;
        }
    }
    if leaves == 0 || groups.values().any(|&[old, new]| new == 0 || new > old) {
        return Err("unmatched or expanding compact cut group".into());
    }
    Ok(3 * leaves)
}
