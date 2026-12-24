//! 纯 CPU 测试，不需要显卡。
use super::*;
use crate::world::Vertex;

fn quad(m: &mut Mesh, p: [[f32; 3]; 4], material: f32) {
    let i = m.vertices.len() as u32;
    m.vertices.extend(p.map(|p| Vertex { p, n: [0.6, -0.8, 0.], paint: [0.5, 0.4, 0.3, material], part: 3.5 }));
    m.indices.extend([i, i + 1, i + 2, i, i + 2, i + 3]);
}
fn tile(m: &mut Mesh, start: usize, reach: f32) {
    m.scenery.push(Tile { center: Vec3::ZERO, radius: 40., reach, id: m.scenery.len(), far: start as u32..m.indices.len() as u32 });
}
/// 20 × 20 m 的墙，1 m 一格，旁边立着一根 0.1 m 的细条；第二块是有限距离的细部；第三块是铺地。
fn sample() -> Mesh {
    let mut m = Mesh::default();
    for x in 0..20 {
        for y in 0..20 {
            let (x, y) = (x as f32, y as f32 + 2.);
            quad(&mut m, [[x, y, 0.], [x + 1., y, 0.], [x + 1., y + 1., 0.], [x, y + 1., 0.]], 0.);
        }
    }
    quad(&mut m, [[30., 2., 0.], [30.1, 2., 0.], [30.1, 12., 0.], [30., 12., 0.]], 0.);
    tile(&mut m, 0, f32::INFINITY);
    let start = m.indices.len();
    quad(&mut m, [[0., 2., 1.], [0.1, 2., 1.], [0.1, 3., 1.], [0., 3., 1.]], 0.);
    tile(&mut m, start, 2500.);
    let start = m.indices.len();
    for x in 0..20 {
        let x = x as f32;
        quad(&mut m, [[x, 2., 5.], [x + 1., 2., 5.], [x + 1., 2., 6.], [x, 2., 6.]], if x < 10. { 46. } else { 48. });
    }
    tile(&mut m, start, f32::INFINITY);
    m
}
fn area(m: &Mesh, r: &Range<u32>) -> f32 {
    m.indices[r.start as usize..r.end as usize]
        .chunks_exact(3)
        .map(|t| {
            let [a, b, c] = [0, 1, 2].map(|k| Vec3::from(m.vertices[t[k] as usize].p));
            (b - a).cross(c - a).length() * 0.5
        })
        .sum()
}

#[test]
fn original_data_stays_and_flat_walls_keep_their_area() {
    let base = sample();
    let mut m = sample();
    let levels = build(&mut m, 1.);
    assert_eq!(m.indices[..base.indices.len()], base.indices[..]);
    assert_eq!(bytemuck::cast_slice::<_, u8>(&m.vertices[..base.vertices.len()]), bytemuck::cast_slice::<_, u8>(&base.vertices));
    // 平墙只减少三角形，面积和材质不变。细条（1 平方米）可以留下，也可以消失。
    let wall = &levels.0[0];
    assert!(wall[0].len() < 60, "{}", wall[0].len());
    for r in wall {
        assert!((399.99..401.01).contains(&area(&m, r)), "{}", area(&m, r));
        assert!(m.indices[r.start as usize..r.end as usize].iter().all(|&i| m.vertices[i as usize].paint[3] == 0.));
    }
    // 有限距离的细部没有层级，铺地逐点不变。
    assert!(levels.0[1].iter().all(|r| r.is_empty()));
    for r in &levels.0[2] {
        assert_eq!(m.indices[r.start as usize..r.end as usize], base.indices[base.scenery[2].far.start as usize..base.scenery[2].far.end as usize]);
    }
}

fn camera(distance: f32) -> (Mat4, Vec3) {
    let eye = Vec3::new(3., 5., distance);
    (Mat4::perspective_infinite_reverse_rh(1.05, 1.6, 0.15) * Mat4::from_translation(-eye), eye)
}
#[test]
fn moved_points_stay_within_the_allowed_pixels() {
    let size = [1536, 960];
    let (vp, eye) = camera(900.);
    let view = View::new(vp, eye, size, 0.5).unwrap();
    let mut state = 7u32;
    let mut next = || {
        state = state.wrapping_mul(1664525).wrapping_add(1013904223);
        (state >> 8) as f32 / 8388608. - 1.
    };
    let screen = |p: Vec3| {
        let c = vp * p.extend(1.);
        glam::Vec2::new(c.x / c.w * size[0] as f32, c.y / c.w * size[1] as f32) * 0.5
    };
    let mut worst = 0f32;
    for _ in 0..200_000 {
        let center = Vec3::new(next() * 800., next() * 300., next() * 400.);
        let radius = 20. + 150. * next().abs();
        let r = view.allowance(center, radius);
        let mut unit = || Vec3::new(next(), next(), next()).normalize_or(Vec3::X);
        let p = center + unit() * radius * 0.9;
        let q = p + unit() * r;
        if q.distance(center) <= radius {
            worst = worst.max(screen(p).distance(screen(q)));
        }
    }
    assert!(worst <= 0.502, "{worst}");
    assert!(worst > 0.2, "bound should not be vacuous: {worst}");
    // 紧贴或跨过镜头平面的地块一律用原模型。
    assert_eq!(view.allowance(eye + Vec3::Z * 5., 40.), 0.);
}

#[test]
fn closed_switches_and_near_views_use_the_original_table() {
    let mut m = sample();
    let levels = build(&mut m, 1.);
    let view = |distance| {
        let (vp, eye) = camera(distance);
        View::new(vp, eye, [1536, 960], 0.5)
    };
    assert!(levels.select(&m.scenery, None, Vec3::ZERO).is_none());
    assert!(View::new(camera(5000.).0, Vec3::ZERO, [1536, 960], 0.).is_none());
    assert!(Levels::default().select(&m.scenery, view(5000.).as_ref(), Vec3::ZERO).is_none());
    assert!(levels.select(&m.scenery, view(60.).as_ref(), Vec3::ZERO).is_none());
    // 远处只换索引区间，地块数量、顺序、包围球、显示距离都不变，有限距离的细部不换。
    let far = levels.select(&m.scenery, view(5000.).as_ref(), Vec3::ZERO).unwrap();
    assert_eq!(far.len(), m.scenery.len());
    for (a, b) in far.iter().zip(&m.scenery) {
        assert_eq!((a.center, a.radius, a.reach, a.id), (b.center, b.radius, b.reach, b.id));
    }
    assert!(far[0].far.len() < m.scenery[0].far.len());
    assert_eq!(far[1].far, m.scenery[1].far);
    assert_eq!(far[2].far.len(), m.scenery[2].far.len());
}

#[test]
fn reduced_faces_stay_inside_their_own_tile() {
    // 同一面墙横跨两个地块。
    let mut m = Mesh::default();
    for half in 0..2 {
        let start = m.indices.len();
        for x in 0..10 {
            for y in 0..10 {
                let (x, y) = ((x + half * 10) as f32, y as f32 + 2.);
                quad(&mut m, [[x, y, 0.], [x + 1., y, 0.], [x + 1., y + 1., 0.], [x, y + 1., 0.]], 0.);
            }
        }
        tile(&mut m, start, f32::INFINITY);
    }
    let levels = build(&mut m, 1.);
    for (half, tile) in levels.0.iter().enumerate() {
        for r in tile {
            assert!((area(&m, r) - 100.).abs() < 0.01 && r.len() < 600);
            for &i in &m.indices[r.start as usize..r.end as usize] {
                let x = m.vertices[i as usize].p[0];
                assert!((half as f32 * 10. ..=half as f32 * 10. + 10.).contains(&x));
            }
        }
    }
}

#[test]
fn a_rebuild_gives_the_same_bytes() {
    let (mut a, mut b) = (sample(), sample());
    let (x, y) = (build(&mut a, 1.), build(&mut b, 1.));
    assert_eq!(x.0, y.0);
    assert_eq!(a.indices, b.indices);
    assert_eq!(bytemuck::cast_slice::<_, u8>(&a.vertices), bytemuck::cast_slice::<_, u8>(&b.vertices));
}
