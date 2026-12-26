//! A reviewed Atlas patch is compiled offline. No file uploads or JSON parsing
//! in the flight loop. Empty plans add no allocations or placement work.
use crate::{
    relief::{NODES, STEP},
    HALF_EXTENT,
};
// Accepted terrain is part of the new survey. Later editor exports only
// contain changes relative to it, including when clearing draft changes.
const BED: &[u8] = include_bytes!("../../../fixtures/world/ocean-bed.bin");
const DATA: &[u8] = include_bytes!("../../../fixtures/world/plan.bin");
fn word(d: &[u8], i: usize) -> u32 {
    u32::from_le_bytes(d[i..i + 4].try_into().unwrap())
}
pub fn has_edits() -> bool {
    word(DATA, 8) != 0 || word(BED, 8) != 0 || STUDIO.get().is_some()
}
pub(crate) fn height(x: f64, z: f64) -> Option<f64> {
    if !has_edits() {
        return None;
    }
    let i = ((x + HALF_EXTENT) as usize / STEP) + NODES * ((z + HALF_EXTENT) as usize / STEP);
    if let Some(edit) = STUDIO.get() {
        if let Some(&h) = edit.nodes.get(&i) {
            return Some(h as f64);
        }
    }
    if let Some(y) = crate::kovik::height(x,z) { return Some(y); }
    if let Some(y) = crate::regions::height(i) {
        return Some(y);
    }
    lookup(DATA, i as u32)
        .or_else(|| crate::eastern::bed(x, z))
        .or_else(|| lookup(BED, i as u32))
}
fn lookup(d: &[u8], key: u32) -> Option<f64> {
    let (mut lo, mut hi) = (0, word(d, 8) as usize);
    if hi == 0 || key < word(d, 16) || key > word(d, 16 + 8 * (hi - 1)) {
        return None;
    }
    while lo < hi {
        let mid = (lo + hi) / 2;
        let at = 16 + mid * 8;
        match word(d, at).cmp(&key) {
            std::cmp::Ordering::Less => lo = mid + 1,
            std::cmp::Ordering::Greater => hi = mid,
            std::cmp::Ordering::Equal => return Some(word(d, at + 4) as f64 / 8. - 512.),
        }
    }
    None
}
#[derive(Clone, Copy, Debug)]
pub struct Plot {
    pub x: f32,
    pub z: f32,
    pub width: f32,
    pub depth: f32,
    pub yaw: f32,
    pub floors: u32,
    pub kind: u32,
}
pub fn plots() -> impl Iterator<Item = Plot> {
    assert_eq!(&DATA[..8], b"SKYPLAN1");
    let records = &DATA[16 + word(DATA, 8) as usize * 8..];
    assert_eq!(records.len(), 28 * word(DATA, 12) as usize);
    records.chunks_exact(28).map(|r| {
        let f = |i| f32::from_bits(word(r, i));
        // Move the rear cottage to the vacant Cape Lane frontage. Keep
        // the same plot in the forest mask, address index and renderer.
        let (x, z) =
            if word(r, 24) == 0 && (f(0) - 1331.29).abs() < 0.01 && (f(4) + 2144.27).abs() < 0.01 {
                (1305., -2155.)
            } else {
                (f(0), f(4))
            };
        Plot {
            x,
            z,
            width: f(8),
            depth: f(12),
            yaw: f(16),
            floors: word(r, 20),
            kind: word(r, 24),
        }
    })
}
#[cfg(test)]
mod tests {
    #[test]
    fn sparse_indices_and_signed_heights() {
        let mut d = b"SKYPLAN1".to_vec();
        for i in [3u32, 0, 0, 4000, 117, 4800, 4_720_183, 6000] {
            d.extend(i.to_le_bytes());
        }
        for (key, h) in [
            (0, Some(-12.)),
            (116, None),
            (117, Some(88.)),
            (4_720_183, Some(238.)),
            (4_720_184, None),
        ] {
            assert_eq!(super::lookup(&d, key), h);
        }
    }
}

// Local +Z points from storefronts toward the street. These centres
// follow the street survey, independently of the 16 m terrain grid.
#[derive(Clone, Copy)]
pub struct Centre {
    pub pos: [f32; 2],
    pub half: [f32; 2],
    pub axis: [f32; 2],
    pub elevation: f32,
    pub slope: [f32; 2],
}
pub const CENTRES: [Centre; 3] = [
    Centre {
        pos: [1407.6, -1916.9],
        half: [70., 54.],
        axis: [-0.62469506, 0.7808688],
        elevation: 28.4,
        slope: [0.058, 0.027],
    },
    Centre {
        pos: [2396.3, -990.2],
        half: [63., 47.],
        axis: [-0.9805807, 0.19611613],
        elevation: 26.3,
        slope: [0.008, -0.043],
    },
    Centre {
        pos: [1864.2, -503.4],
        half: [70., 54.],
        axis: [0.9858559, 0.16759549],
        elevation: 30.,
        slope: [-0.02, -0.052],
    },
];
impl Centre {
    pub fn local(self, x: f32, z: f32) -> [f32; 2] {
        let (a, b) = (x - self.pos[0], z - self.pos[1]);
        let [c, s] = self.axis;
        [a * c + b * s, b * c - a * s]
    }
    pub fn distance(self, x: f32, z: f32) -> f32 {
        let [u, v] = self.local(x, z);
        (u.abs() - self.half[0]).max(v.abs() - self.half[1])
    }
}
pub fn in_centre(x: f32, z: f32, margin: f32) -> bool {
    (1260.0..2530.).contains(&x)
        && (-2100.0..-350.).contains(&z)
        && CENTRES.iter().any(|p| p.distance(x, z) < margin)
}

// Retail block boundaries in each storefront's frame. The long diagonal
// returns follow the surveyed curb offsets (including both changes in
// direction of Cape Lane). Geometry and streamed vegetation use one outline.
pub const CORNER_SHOP: Centre = Centre {
    pos: [1316.6487, -2113.1866],
    axis: [0.96152395, 0.27472112],
    half: [15., 14.],
    elevation: 28.3,
    slope: [-0.08, 0.048],
};
pub fn front_kerb(id: usize, u: f32) -> f32 {
    match id {
        0 => 57.63 + (-u).max(0.) * 0.3985,
        1 => 50.62 + (-35. - u).max(0.) * 0.0167,
        2 => 57.58 + (u - 33.3).max(0.) * 1.493,
        _ => 16.6,
    }
}
pub fn side_kerb(id: usize, v: f32) -> f32 {
    match id {
        0 => 102.75 + 0.3554 * v,
        1 => (95.32 - 0.595 * v).min(96.),
        2 => 70.,
        _ => -18. - (20. - v) * 0.6407,
    }
}

fn retail_verge(x: f32, z: f32) -> bool {
    if !(1240. ..2550.).contains(&x) || !(-2160. ..-320.).contains(&z) {
        return false;
    }
    let [u, v] = CORNER_SHOP.local(x, z);
    if (-19. ..22.).contains(&v) && (side_kerb(3, v) - 5. ..20.).contains(&u) {
        return true;
    }
    CENTRES.iter().enumerate().any(|(i, &b)| {
        let [u, v] = b.local(x, z);
        u >= -b.half[0] - 8.
            && v >= -b.half[1] - 8.
            && u <= side_kerb(i, v) + 8.
            && v <= front_kerb(i, u) + 8.
    })
}

// Map plots to nearby 64 m cells once. Avoid scanning a whole city per tree.
pub fn on_plot(x: f32, z: f32) -> bool {
    if retail_verge(x, z) {
        return true;
    }
    use std::{collections::HashMap, sync::OnceLock};
    type Index = HashMap<(i32, i32), Vec<Plot>>;
    static INDEX: OnceLock<Index> = OnceLock::new();
    if word(DATA, 12) == 0 {
        return false;
    }
    let key = |n: f32| (n / 64.).floor() as i32;
    let cells = INDEX.get_or_init(|| {
        let mut map = Index::new();
        for p in plots() {
            let r = 0.5 * p.width.hypot(p.depth) + if p.kind == 3 { 32. } else { 7. };
            for i in key(p.x - r)..=key(p.x + r) {
                for j in key(p.z - r)..=key(p.z + r) {
                    map.entry((i, j)).or_default().push(p);
                }
            }
        }
        map
    });
    cells.get(&(key(x), key(z))).is_some_and(|plots| {
        plots.iter().any(|p| {
            let (dx, dz) = (x - p.x, z - p.z);
            let (s, c) = p.yaw.sin_cos();
            let margin = if p.kind == 3 { 21. } else { 4. };
            (dx * c + dz * s).abs() < p.width * 0.5 + margin
                && (dz * c - dx * s).abs() < p.depth * 0.5 + margin
        })
    })
}

// Shared with Atlas. Each centreline is a named row of metre pairs.
// Exclude these streets from vegetation, without changing the terrain mask.
pub fn lanes() -> &'static [Vec<[f32; 2]>] {
    static LANES: std::sync::OnceLock<Vec<Vec<[f32; 2]>>> = std::sync::OnceLock::new();
    LANES.get_or_init(|| {
        include_str!("../../../fixtures/world/peninsula.txt")
            .lines()
            .map(|line| {
                let mut xy = line.split_whitespace().skip(1);
                let mut path = Vec::new();
                while let Some(x) = xy.next() {
                    path.push([x.parse().unwrap(), xy.next().unwrap().parse().unwrap()]);
                }
                assert!(path.len() >= 2);
                path
            })
            .collect()
    })
}
pub fn on_lane(x: f32, z: f32) -> bool {
    if !(850.0..=3100.0).contains(&x) || !(-2350.0..=100.0).contains(&z) {
        return false;
    }
    lanes().iter().any(|path| {
        path.windows(2).any(|pair| {
            let ([a, b], [u, v]) = (pair[0], pair[1]);
            let (dx, dz) = (u - a, v - b);
            let t = (((x - a) * dx + (z - b) * dz) / (dx * dx + dz * dz)).clamp(0., 1.);
            (x - a - t * dx).powi(2) + (z - b - t * dz).powi(2) < 49.
        })
    })
}

// A flight imports its own immutable Studio layer before terrain workers start.
// The editor never writes the packaged survey or modifies a running flight.
struct Overlay {
    nodes: std::collections::HashMap<usize, f32>,
    lakes: std::collections::HashMap<usize, f32>,
    cleared: std::collections::HashSet<(i32, i32)>,
}
static STUDIO: std::sync::OnceLock<Overlay> = std::sync::OnceLock::new();
/// A live Studio overlay is distinct from the packaged survey patches.
pub fn studio_attached() -> bool {
    STUDIO.get().is_some()
}
pub fn attach_studio(
    nodes: std::collections::HashMap<usize, f32>,
    lakes: std::collections::HashMap<usize, f32>,
    cleared: std::collections::HashSet<(i32, i32)>,
) -> bool {
    nodes
        .iter()
        .all(|(&i, &h)| i < NODES * NODES && h.is_finite())
        && !crate::relief::grid_loaded()
        && STUDIO
            .set(Overlay {
                nodes,
                lakes,
                cleared,
            })
            .is_ok()
}
pub fn studio_cleared(x: f32, z: f32) -> bool {
    STUDIO.get().is_some_and(|s| {
        s.cleared
            .contains(&((x / 4.).round() as i32, (z / 4.).round() as i32))
    })
}

pub(crate) fn lake(x: f64, z: f64) -> Option<f64> {
    let map = &STUDIO.get()?.lakes;
    if map.is_empty()
        || !(-HALF_EXTENT..HALF_EXTENT).contains(&x)
        || !(-HALF_EXTENT..HALF_EXTENT).contains(&z)
    {
        return None;
    }
    let k = ((x + HALF_EXTENT) as usize / STEP) + NODES * ((z + HALF_EXTENT) as usize / STEP);
    map.get(&k).map(|&v| v as f64)
}
