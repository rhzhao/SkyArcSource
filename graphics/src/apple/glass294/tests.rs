//! CPU-only source, ownership, decoding and draw-order checks.
use super::*;
use crate::world::{Mesh, Vertex};
use glam::Vec3;

fn page() -> Mesh {
    let mut m = Mesh::default();
    // Target glass + its frame, exterior glass + its frame, and a cold
    // target at the exact boundary. Keep the exterior in its own tile.
    for (z, u, k) in [
        (0., 0.13, 37.),
        (0.03, 0., 33.),
        (1., 0.11, 37.),
        (1.1, 0., 48.),
        (2., 0.103, 37.),
    ] {
        for p in [[0., 0., z], [1., 0., z], [0., 1., z]] {
            m.indices.push(m.vertices.len() as u32);
            m.vertices.push(Vertex {
                p,
                n: [0., 0., 1.],
                paint: [u, 0.1, 0.1, k],
                part: 3.5,
            });
        }
    }
    for (id, reach, far) in [
        (0, REACH, 0..6),
        (1, f32::INFINITY, 6..12),
        (2, REACH, 12..15),
    ] {
        m.scenery.push(Tile {
            center: Vec3::ZERO,
            radius: 4.,
            reach,
            id,
            far,
        });
    }
    m
}

fn add(b: &mut Bake, page: usize, m: &Mesh, valid: bool) -> Result<(), String> {
    let owner = if page < 12 { 1 } else { 12 };
    let mut v = m
        .vertices
        .iter()
        .map(FacadeVertex::encode)
        .collect::<Vec<_>>();
    // A simplified pane has no vertex at the original location. Only its
    // root transition proves ownership. A different sphere must be refused.
    for i in 0..3 {
        let mut row = v[i];
        row.xyz[2] = 0.2;
        v.push(row);
    }
    let mut ix = m.indices.clone();
    ix.extend_from_slice(&[15, 16, 17]);
    let root = [0., 0., 0., 4.];
    let parent = if valid { root } else { [0., 0., 0., 3.] };
    b.page(
        page,
        owner,
        (page - owner) * v.len(),
        m,
        bytemuck::cast_slice(&v),
        &ix,
        &m.indices,
        [(0, 5, root, 0., parent, 1.), (5, 1, root, 1., root, 1e30)].into_iter(),
    )
}

#[test]
fn complete_dag_and_both_batches() {
    let mut b = Bake::default();
    let m = page();
    for page in 1..=PAGES {
        add(&mut b, page, &m, true).unwrap();
    }
    let raw = b.finish().unwrap();
    let data = Decoded::read(&raw).unwrap();
    assert_eq!(data.target.len(), PAGES);
    assert_eq!(data.exterior.len(), PAGES);
    assert_eq!(data.target[21].far, 63..66);
    assert_eq!(data.exterior[0].far, 66..69);
    assert_eq!(data.trim.i.len(), PAGES * 3 * 4);
    assert_eq!(data.neighbors.i.len(), PAGES * 3 * 4);
    assert_eq!(data.masks.len(), 2);
    for ((owner, bytes), wanted) in data.masks.iter().zip(OWNERS) {
        assert_eq!(*owner, wanted);
        let word = |i: usize| u32::from_le_bytes(bytes[i * 4..i * 4 + 4].try_into().unwrap());
        assert_eq!(word(1), 0);
        assert_eq!(word(0), 7);
        for i in 0..198 {
            let owned = (word(2 + i / 32) & (1 << (i % 32))) != 0;
            assert_eq!(owned, matches!(i%18,0..=2|6..=8|15..=17));
        }
    }
    for n in [0, 7, 11, 20, raw.len() / 2, raw.len() - 1] {
        assert!(Decoded::read(&raw[..n]).is_err());
    }
    let mut bad = raw.clone();
    bad[8..12].copy_from_slice(&197u32.to_le_bytes());
    assert!(Decoded::read(&bad).is_err());
    let offset = data.neighbors.i.as_ptr() as usize - raw.as_ptr() as usize;
    let mut bad = raw.clone();
    bad[offset..offset + 4].copy_from_slice(&u32::MAX.to_le_bytes());
    assert!(Decoded::read(&bad).is_err());
}

#[test]
fn refuse_unproven_owners() {
    assert!(add(&mut Bake::default(), 1, &page(), false).is_err());
    assert!(add(&mut Bake::default(), 2, &page(), true).is_err());
    let mut b = Bake::default();
    add(&mut b, 1, &page(), true).unwrap();
    assert!(b.finish().is_err());
    let mut mixed = page();
    mixed.vertices[1].paint[0] = 0.103;
    assert!(add(&mut Bake::default(), 1, &mixed, true).is_err());
}

#[test]
fn retained_shell_and_fallback_extension() {
    let spans = [2400., 2500., 2501., 4000., 4001., 2400., 2400., 2400.]
        .into_iter()
        .enumerate()
        .map(|(id, x)| {
            let at = id as u32 * 3;
            Tile {
                center: Vec3::new(x + 1., 0., 0.),
                radius: 1.,
                id,
                reach: REACH,
                far: at..at + 3,
            }
        })
        .collect::<Vec<_>>();
    let run = |pooled| {
        let mut draws = Vec::new();
        pane_runs(
            &spans,
            pooled,
            |t| t.id != 6,
            |t, r| t.center.length_squared() <= (t.reach * r + t.radius).powi(2),
            |solid, ix| draws.push((solid, ix)),
        );
        draws
    };
    assert_eq!(
        run(true),
        [
            (false, 0..6),
            (true, 6..15),
            (false, 15..18),
            (false, 21..24)
        ]
    );
    assert_eq!(run(false), [(true, 6..12)]);
}

#[test]
fn sparse_masks_keep_their_batch_relative_offset() {
    let mut cold = page();
    for v in &mut cold.vertices[..3] {
        v.paint[0] = 0.103;
    }
    let mut b = Bake::default();
    let warm = page();
    for p in 1..=PAGES {
        add(&mut b, p, if p < 15 { &cold } else { &warm }, true).unwrap();
    }
    let mut package = vec![0u8];
    package.extend(b.finish().unwrap());
    let data = Decoded::read(&package[1..]).unwrap();
    assert_eq!(data.target.len(), 8);
    assert_eq!(data.exterior.len(), 8);
    assert_eq!(data.masks.len(), 1);
    let (owner, bytes) = data.masks[0];
    assert_eq!(owner, 12);
    let header = bytemuck::pod_read_unaligned::<[u32; 3]>(&bytes[..12]);
    // Page 15 starts at 3*18 vertices from owner 12, bit 22 of word 1.
    assert_eq!(header, [6, 1, (7 << 22) | (7 << 28)]);
}
