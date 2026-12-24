//! Arc 07 breakup in the rest frame of graphics/assets/arc09*.mesh.
//! Use the undeformed triangle centroid for each draw pass. Keep a triangle
//! on exactly one side of the cut, including on the mirror and shadow proxy.
use super::{Part, Vec3};

fn wing(x: f32) -> Part {
    if x < 0.0 {
        Part::Port
    } else {
        Part::Starboard
    }
}

/// Local metres, +X right, +Y up, -Z nose. This partitions a hit or a mesh
/// sample already on the aircraft. It does not test for an aircraft hit.
pub fn classify(local: Vec3) -> Part {
    if !local.is_finite() {
        return Part::Body;
    }

    // The main wheels reach |x| = 2.363. Inside the wing roots the stabilators
    // begin at z = 3.75. Outboard the swept main wing extends to z = 4.40.
    let span = local.x.abs();
    let outboard = span >= 2.40;
    let aft_cut = if outboard { 4.45 } else { 3.70 };

    // The twin fins lean outward along the rudder centreline in air.wgsl.
    // Leave the roots on the airframe. Below 0.8 m they overlap the dorsal
    // skin. Above that height the leading edges start just aft of z = 1.2.
    let fin =
        local.y >= 0.80 && local.z >= 1.20 && (span - (1.415 + 0.521 * local.y)).abs() <= 0.18;
    if fin || local.z >= aft_cut {
        Part::Tail
    } else if outboard {
        wing(local.x)
    } else {
        Part::Body
    }
}

/// The engine passes normalized damage, raised to at least one on a lethal
/// hit. Body is the intact sentinel, never a detached fragment.
pub fn split(local: Vec3, energy: f32) -> Option<Part> {
    if !local.is_finite() || !energy.is_finite() || energy < 1.0 {
        return None;
    }
    Some(match classify(local) {
        // A lethal fuselage hit tears the nearest side free. A centreline
        // hit consistently takes the right wing, or the tail aft of the spar.
        Part::Body if local.z >= 2.0 => Part::Tail,
        Part::Body => wing(local.x),
        part => part,
    })
}

/// Area-weighted skin centres from the full Arc 07 and outfit triangles,
/// mirrored for the wings. Keep these fixed across levels of detail. Pose
/// translation is the world pivot, so rotate (local - pivot) on the fragment.
pub fn pivot(part: Part) -> Vec3 {
    match part {
        Part::Body => Vec3::ZERO,
        Part::Port => Vec3::new(-4.61, -0.05, 1.37),
        Part::Starboard => Vec3::new(4.61, -0.05, 1.37),
        Part::Tail => Vec3::new(0.0, 0.62, 5.18),
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn arc07_breakup() {
        for part in [Part::Port, Part::Starboard, Part::Tail] {
            let p = pivot(part);
            assert_eq!(classify(p), part);
            assert_eq!(split(p, 0.2), None);
            assert_eq!(split(p, 1.0), Some(part));
        }
        assert_eq!(split(Vec3::ZERO, 1.0), Some(Part::Starboard));
        assert_eq!(split(Vec3::new(-0.3, 0.0, 0.0), 1.0), Some(Part::Port));
        assert_eq!(split(Vec3::new(0.0, 0.1, 2.8), 1.0), Some(Part::Tail));
        assert_eq!(split(Vec3::NAN, 1.0), None);
        assert_eq!(split(Vec3::ZERO, f32::NAN), None);
    }

    #[test]
    fn arc07_mesh_cuts() {
        // Check the actual export, independent of the graphics crate. Its
        // ARC09M01 groups store 44-byte vertices and local u32 indices.
        let assets = std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("../../graphics/assets");
        for name in [
            "arc09.mesh",
            "arc09-lod1.mesh",
            "arc09-lod2.mesh",
            "outfit.mesh",
        ] {
            let bytes = std::fs::read(assets.join(name)).unwrap();
            assert_eq!(&bytes[..8], b"ARC09M01");
            let word = |i: usize| u32::from_le_bytes(bytes[i..i + 4].try_into().unwrap());
            let mut cursor = 12;
            let mut tips = [false; 2];
            let mut deck = [false; 2];
            let mut rear = false;
            for _ in 0..word(8) {
                let nv = word(cursor + 4) as usize;
                let ni = word(cursor + 8) as usize;
                let start = cursor + 12;
                let indices = start + nv * 44;
                cursor = indices + ni * 4;
                for i in (indices..cursor).step_by(12) {
                    let vertex = |j| start + word(j) as usize * 44;
                    let [a, b, c] = [i, i + 4, i + 8].map(vertex);
                    let float = |j| f32::from_bits(word(j));
                    let [p, q, r] =
                        [a, b, c].map(|j| Vec3::new(float(j), float(j + 4), float(j + 8)));
                    let centre = (p + q + r) / 3.0;
                    let part = classify(centre);
                    // Both windings occur on the back of the aircraft. The
                    // skin immediately forward of either fin must stay on.
                    if (1.2..=2.2).contains(&centre.x.abs())
                        && (0.4..1.2).contains(&centre.z)
                        && centre.y >= 0.2
                    {
                        let normal = (q - p).cross(r - p);
                        if normal.y.abs() > 0.7 * normal.length() {
                            assert_eq!(part, Part::Body, "{name} deck {centre:?}");
                            deck[usize::from(centre.x > 0.0)] = true;
                        }
                    }
                    match float(a + 40) as u8 {
                        2..=8 | 10..=13 => assert_eq!(part, Part::Body, "{name} {centre:?}"),
                        9 | 14 | 15 => {
                            assert_eq!(part, Part::Tail, "{name} {centre:?}");
                            rear = true;
                        }
                        _ if centre.x.abs() > 7.8 => {
                            assert_eq!(part, wing(centre.x), "{name} {centre:?}");
                            tips[usize::from(centre.x > 0.0)] = true;
                        }
                        _ if centre.y >= 1.0 && centre.x.abs() > 1.7 && centre.z >= 1.4 => {
                            assert_eq!(part, Part::Tail, "{name} fin {centre:?}");
                        }
                        _ => {}
                    }
                }
            }
            assert!(rear, "{name} has no rear shell");
            if name != "outfit.mesh" {
                assert_eq!(tips, [true; 2], "{name} wing tips");
                assert_eq!(deck, [true; 2], "{name} skin ahead of fins");
            }
        }
    }
}
