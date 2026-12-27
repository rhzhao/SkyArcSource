//! CPU-only. A short-reach pair on an unmarked eight-corner building makes
//! the supplemental lining distinguishable from the base schedule.
use super::*;
use crate::world::Vertex;

fn page(liner: f32) -> Mesh {
    let mut m = Mesh::default();
    m.atlas = Some(127);
    let mut quad = |lo, hi, z, material| {
        for p in [[lo, lo, z], [hi, lo, z], [hi, hi, z], [lo, hi, z]] {
            m.vertices.push(Vertex {
                p,
                n: [0., 0., 1.],
                paint: [1., 1., 1., material],
                part: 3.5,
            });
        }
    };
    quad(0., 8., 0., 1.);
    quad(0., 8., 6., 1.);
    quad(2.1, 5.9, 0., liner);
    quad(2., 6., 0., 32.);
    m.indices = vec![
        0, 1, 2, 0, 2, 3, 4, 5, 6, 4, 6, 7, 0, 1, 5, 0, 5, 4, 8, 9, 10, 8, 10, 11, 12, 13, 14, 12,
        14, 15,
    ];
    m.casters = 0..30;
    for (id, reach, far) in [(0, 5000., 0..18), (1, SHORT, 18..30)] {
        m.scenery.push(Tile {
            center: Vec3::new(4., 4., 3.),
            radius: 8.,
            id,
            reach,
            far,
        });
    }
    m
}

#[test]
fn paired_liners_keep_their_source_order_and_gate() {
    // 14 cm corner offset is accepted for metal and rejected for type 34.
    for (liner, start) in [(33., 18), (34., 24)] {
        let m = page(liner);
        let payload = bake(&m).unwrap();
        let (s, clip, bytes) = codec::decode(&m, &payload).unwrap();
        assert_eq!(bytes, bytemuck::cast_slice::<u32, u8>(&m.indices[start..]));
        assert_eq!(s.offsets, [0, 0, 1]);
        assert_eq!(s.pieces[0].id, 1);
        assert_eq!(clip.ordinary[0].ix, 18..30);
        let count = (30 - start) as u32;
        assert_eq!(clip.extra[0].ix, 0..count);
        let runs = |offset: Vec3, near: bool| {
            let mut out = Vec::new();
            s.runs(
                &m.scenery,
                &[false, true],
                &s.mask(Vec3::ZERO, offset),
                |_| true,
                |t| t.id == 0 || near,
                |extra, pure, ix| out.push((extra, pure, ix)),
            );
            out
        };
        assert_eq!(runs(Vec3::ZERO, true), [(false, false, 0..30)]);
        assert_eq!(
            runs(Vec3::X * 3000., false),
            [(false, false, 0..18), (true, true, 0..count)]
        );
        assert_eq!(runs(Vec3::X * 6000., false), [(false, false, 0..18)]);
    }
}

#[test]
fn reject_stale_or_damaged_payloads_before_publication() {
    let mut m = page(33.);
    let mut bytes = bake(&m).unwrap();
    for n in 0..bytes.len() {
        assert!(codec::decode(&m, &bytes[..n]).is_err());
    }
    m.scenery[1].center.x += 1.;
    assert!(codec::decode(&m, &bytes).is_err());
    m.scenery[1].center.x -= 1.;
    let last = bytes.len() - 4;
    bytes[last..].fill(0xff);
    assert!(codec::decode(&m, &bytes).is_err());
}

#[test]
fn animated_corner_preserves_whole_ordinary_chunk() {
    let mut m = page(33.);
    m.vertices[8].part = 4.;
    let data = bake(&m).unwrap();
    let (_, clip, bytes) = codec::decode(&m, &data).unwrap();
    assert!(clip.ordinary.is_empty());
    assert_eq!(bytes, bytemuck::cast_slice::<u32, u8>(&m.indices[24..]));
    let outside = ClipView::new(Mat4::IDENTITY, Vec3::X * 100.).unwrap();
    let mut submissions = Vec::new();
    clip.submit(false, 18..30, &outside, |ix| submissions.push(ix));
    clip.submit(true, 0..6, &outside, |ix| submissions.push(ix));
    assert_eq!(submissions, [18..30]);
}
