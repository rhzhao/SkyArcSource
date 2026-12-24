// Standalone synthetic V1 adapter fixture. Uses the actual Draw and Upload types.
use super::audit::{Run, Snapshot};
use super::v1::Ledger;
use crate::mirror_parent::{Draw, Upload};
use crate::world::Tile;

#[test]
fn full_observe_pair_and_binding_drift() {
    let u = Upload {
        page: 1,
        generation: 8,
        vertices: 24,
        indices: 96,
        vertex_bytes: 72,
        index_bytes: 24,
        width: 4,
    };
    let tiles: Vec<_> = (0..2)
        .map(|i| Tile {
            far: 3 * i..3 * i + 3,
            id: i as usize,
            center: glam::Vec3::ZERO,
            reach: 1.,
            radius: 1.,
        })
        .collect();
    let draw = |i: usize| Draw {
        dry: i == 0,
        ix: tiles[i].far.clone(),
        parents: i..i + 1,
        proposal: i == 0,
        submit: true,
        covered: 0,
    };
    let rows: Vec<_> = (0..2)
        .map(|i| Run {
            page: 1,
            upload: 8,
            dry: i == 0,
            ix: tiles[i].far.clone(),
        })
        .collect();
    let stamp = Snapshot {
        serial: 247,
        content: 1,
        lighting: 1,
        material: 1,
        cover_generation: 2,
        water: 3,
        eye: [0; 3],
        origin: [0; 4],
        cutoff: f32::INFINITY.to_bits(),
        size: [2, 1],
        reflected_vp: [1f32.to_bits(); 16],
        rects: vec![[-1., -1., 0., 1.].map(f32::to_bits)],
        mask_active: true,
    };
    let build = |second: Upload| {
        let mut ledger = Ledger::default();
        ledger.observe(u, &tiles, &[true, false], draw(0)).unwrap();
        let accepted = ledger
            .observe(second, &tiles, &[true, false], draw(1))
            .is_ok();
        assert_eq!(accepted, second == u);
        ledger
    };
    let ok = build(u).join(&rows, &rows, stamp.clone(), &stamp).unwrap();
    assert_eq!(
        ok.proof.verify(&stamp, &[1, 0, 1, 1, 2], &[0; 8], &[0; 8]),
        Ok(1)
    );
    assert!(build(u)
        .join(&rows, &rows[1..], stamp.clone(), &stamp)
        .is_err());
    for bad in [
        Upload { indices: 4, ..u },
        Upload { vertices: 8, ..u },
        Upload { generation: 9, ..u },
        Upload { width: 2, ..u },
        Upload {
            vertex_bytes: 48,
            ..u
        },
        Upload {
            index_bytes: 32,
            ..u
        },
    ] {
        let mut stale = build(bad);
        assert!(stale.observe(u, &tiles, &[true, false], draw(1)).is_err());
        assert!(stale.join(&rows, &rows, stamp.clone(), &stamp).is_err());
    }
}
