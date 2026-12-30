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
                &s.mask(Vec3::ZERO, offset, false),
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
    let mut stale = bytes.clone();
    stale[7] = 1; // pre-certification payload
    assert!(codec::decode(&m, &stale).is_err());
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

#[test]
fn extended_pairs_keep_original_order_and_skip_unbacked_geometry() {
    let mut m = page(33.);
    // The test uses +Z-facing shell and glazing, with a complete adjacent
    // trim and a deliberate 3 cm physical separation from the wall.
    for v in &mut m.vertices[8..] {
        v.p[2] = 0.03;
    }
    for (reach, expected) in [(5000., true), (10000., true), (2500., false)] {
        m.scenery[0].reach = reach;
        let payload = bake(&m).unwrap();
        let (mut s, _, bytes) = codec::decode(&m, &payload).unwrap();
        let combined = s.compact(bytes).unwrap();
        assert_eq!(combined.is_some(), expected);
        let count = (bytes.len() / 4) as u32;
        let mut selected = Vec::new();
        s.runs(
            &m.scenery,
            &[true; 2],
            &s.mask(Vec3::ZERO, Vec3::X * 12000., true),
            |_| true,
            |t| t.id == 0,
            |extra, _, ix| {
                if extra {
                    selected.push(ix)
                }
            },
        );
        assert_eq!(
            selected,
            if expected {
                vec![count..count + 12]
            } else {
                vec![]
            }
        );
        let mut close = Vec::new();
        s.runs(
            &m.scenery,
            &[true; 2],
            &s.mask(Vec3::ZERO, Vec3::ZERO, true),
            |_| true,
            |_| true,
            |extra, _, ix| close.push((extra, ix)),
        );
        assert_eq!(close, [(false, 0..30)]);
    }
    m.scenery[0].reach = 10000.;
    // The center still lies inside the wall. One corner overhangs.
    m.vertices[14].p[0] = 8.1;
    let payload = bake(&m).unwrap();
    let (mut s, _, bytes) = codec::decode(&m, &payload).unwrap();
    assert!(s.compact(bytes).unwrap().is_none());
}

#[test]
fn window_and_trim_fall_back_together_if_the_trim_is_behind_the_wall() {
    let mut m = page(33.);
    for v in &mut m.vertices[8..12] {
        v.p[2] = -0.03;
    }
    for v in &mut m.vertices[12..16] {
        v.p[2] = 0.03;
    }
    let payload = bake(&m).unwrap();
    let (mut s, _, bytes) = codec::decode(&m, &payload).unwrap();
    assert_eq!(bytes.len(), 12 * 4);
    assert!(s.compact(bytes).unwrap().is_none());
}
