//! 纯 CPU 测试，不需要显卡。
use super::*;
use crate::world::Vertex;

const WALL: f32 = 0.;
const PANE_MATERIAL: f32 = 37.;

fn quad(m: &mut Mesh, p: [Vec3; 4], tone: f32, material: f32) {
    let i = m.vertices.len() as u32;
    m.vertices.extend(p.map(|p| Vertex {
        p: p.to_array(),
        n: [0.6, -0.8, 0.],
        paint: [tone, tone, tone, material],
        part: 3.5,
    }));
    m.indices.extend([i, i + 1, i + 2, i, i + 2, i + 3]);
}
/// 四个朝外的侧面加顶面，与城市资产的顺序一致。
fn block(m: &mut Mesh, at: Vec3, size: Vec3) {
    let c = |x: f32, y: f32, z: f32| at + size * Vec3::new(x, y, z);
    let foot = [[0., 0.], [1., 0.], [1., 1.], [0., 1.]];
    for k in 0..4 {
        let ([x, z], [u, w]) = (foot[k], foot[(k + 1) % 4]);
        quad(m, [c(x, 0., z), c(x, 1., z), c(u, 1., w), c(u, 0., w)], 0.4, WALL);
    }
    quad(m, foot.map(|[x, z]| c(x, 1., z)), 0.4, WALL);
}
/// 朝 +z 的窗洞：四个侧壁加凹进 `depth` 的玻璃。
fn opening(m: &mut Mesh, at: Vec3, depth: f32, tone: f32) {
    let rim = [[0., 0.], [1.2, 0.], [1.2, 1.8], [0., 1.8]].map(|[x, y]| at + Vec3::new(x, y, 0.));
    let back = rim.map(|p| p - Vec3::Z * depth);
    for k in 0..4 {
        let j = (k + 1) % 4;
        quad(m, [rim[k], rim[j], back[j], back[k]], tone, WALL);
    }
    quad(m, back, 0.1, PANE_MATERIAL);
}
fn tile(m: &mut Mesh, start: usize, reach: f32) {
    m.scenery.push(Tile {
        center: Vec3::new(30., 10., 0.),
        radius: 60.,
        reach,
        id: m.scenery.len(),
        far: start as u32..m.indices.len() as u32,
    });
}
/// 两块完整显示距离的墙和一块 2.5 km 的窗棂，都在同一格。
fn sample(tone: f32) -> Mesh {
    let mut m = Mesh::default();
    for _ in 0..2 {
        let start = m.indices.len();
        for k in 0..60 {
            let at = Vec3::new((k % 10) as f32 * 3., 2. + (k / 10) as f32 * 3., 0.);
            opening(&mut m, at, 0.3, tone);
            // 横条、立柱和方块：分别删两端、删顶面、全留。
            block(&mut m, at + Vec3::new(0., 2., 0.2), Vec3::new(1.6, 0.08, 0.1));
            block(&mut m, at + Vec3::new(1.6, 0., 0.2), Vec3::new(0.4, 2.4, 0.4));
            block(&mut m, at + Vec3::new(0., 0., 2.), Vec3::splat(0.4));
        }
        tile(&mut m, start, f32::INFINITY);
    }
    let start = m.indices.len();
    block(&mut m, Vec3::new(0.5, 2., 0.05), Vec3::new(0.05, 1.8, 0.05));
    tile(&mut m, start, 2500.);
    m.casters = 0..m.indices.len() as u32;
    m
}
/// 区间里的三角形，按顶点位置和材质排序，便于忽略次序比较。
fn faces(m: &Mesh, r: &Range<u32>) -> Vec<[u32; 12]> {
    let mut all: Vec<[u32; 12]> = m.indices[r.start as usize..r.end as usize]
        .chunks_exact(3)
        .map(|t| {
            let mut key = [0; 12];
            for k in 0..3 {
                let v = &m.vertices[t[k] as usize];
                for (slot, x) in key[k * 4..k * 4 + 4].iter_mut().zip([v.p[0], v.p[1], v.p[2], v.paint[3]]) {
                    *slot = x.to_bits();
                }
            }
            key
        })
        .collect();
    all.sort_unstable();
    all
}
fn camera(distance: f32) -> (Mat4, Vec3) {
    let eye = Vec3::new(30., 10., distance);
    (Mat4::perspective_infinite_reverse_rh(1.05, 1.42, 0.55) * Mat4::from_translation(-eye), eye)
}
fn view(distance: f32, tolerance: f32) -> Option<View> {
    let (vp, eye) = camera(distance);
    View::new(vp, eye, [1536, 1081], tolerance)
}

#[test]
fn every_original_face_is_still_drawn_up_close() {
    let base = sample(0.12);
    let mut m = sample(0.12);
    let levels = build(&mut m, true);
    assert_eq!(levels.0.len(), base.scenery.len());
    assert_eq!(bytemuck::cast_slice::<_, u8>(&m.vertices[..base.vertices.len()]), bytemuck::cast_slice::<_, u8>(&base.vertices));
    for (a, b) in m.scenery.iter().zip(&base.scenery) {
        assert_eq!((a.center, a.radius, a.reach, a.id), (b.center, b.radius, b.reach, b.id));
        assert_eq!(faces(&m, &a.far), faces(&base, &b.far));
    }
    // 阴影按 casters 判断，重排后必须仍覆盖每个地块。
    assert!(m.scenery.iter().all(|t| m.casters.contains(&t.far.start)));
}

#[test]
fn only_narrow_ends_and_recesses_are_left_out() {
    let mut m = sample(0.12);
    let levels = build(&mut m, true);
    for (t, plan) in m.scenery[..2].iter().zip(&levels.0) {
        let [fine, coarse, glass] = &plan.cuts[..] else { panic!("{:?}", plan.cuts) };
        // 每组：横条删两端 4 个三角形，立柱删顶面 2 个，窗洞 10 个换成 2 个。
        assert_eq!(t.far.len() - fine.range.len(), 60 * 4 * 3);
        assert_eq!(fine.range.len() - coarse.range.len(), 60 * 2 * 3);
        assert_eq!(coarse.range.len() - glass.range.len(), 60 * 8 * 3);
        assert!((fine.error - 0.1).abs() < 1e-3 && (coarse.error - 0.4).abs() < 1e-3 && (glass.error - 0.4).abs() < 1e-3);
        assert!(!fine.glass && !coarse.glass && glass.glass);
        // 玻璃移到墙面，数量和材质不变。
        let panes: Vec<_> = m.indices[glass.range.start as usize..glass.range.end as usize]
            .iter()
            .map(|&i| &m.vertices[i as usize])
            .filter(|v| v.paint[3] == PANE_MATERIAL)
            .collect();
        assert_eq!(panes.len(), 60 * 6);
        assert!(panes.iter().all(|v| v.p[2] == 0.));
        // 立柱、方块的侧面全部保留。
        let kept = faces(&m, &glass.range).len();
        assert_eq!(kept, 60 * (2 + 6 + 8 + 10));
    }
    assert_eq!(levels.0[0].bars, vec![2]);
}

#[test]
fn bright_recesses_stay_whole() {
    // 侧壁很亮，换掉会让墙面变暗；整组保留，也不会被当成盒子拆开。
    let mut m = sample(0.9);
    let levels = build(&mut m, true);
    assert!(levels.0[0].cuts.iter().all(|c| !c.glass) && levels.0[0].cuts.len() == 2);
    let coarse = &levels.0[0].cuts[1].range;
    let walls = |r: &Range<u32>| {
        m.indices[r.start as usize..r.end as usize].iter().filter(|&&i| m.vertices[i as usize].paint[0] == 0.9).count()
    };
    assert_eq!(walls(coarse), 60 * 4 * 6);
    // 不准备窗洞时没有新增顶点。
    let mut plain = sample(0.12);
    let count = plain.vertices.len();
    build(&mut plain, false);
    assert_eq!(plain.vertices.len(), count);
}

#[test]
fn glass_waits_until_its_bars_are_hidden() {
    let mut m = sample(0.12);
    let levels = build(&mut m, true);
    let pick = |v: View| levels.select(&m.scenery, Some(&v), Vec3::ZERO).unwrap()[0].far.clone();
    let cuts = &levels.0[0].cuts;
    // 2 km 处允许 0.4 m，但窗棂还在显示。
    assert_eq!(pick(view(2000., 0.5).unwrap()), cuts[1].range);
    assert_eq!(pick(view(2700., 0.5).unwrap()), cuts[2].range);
    // 倒影里窗棂 450 m 就不再显示。
    assert_eq!(pick(View { reach: MIRROR_REACH, ..view(2000., 0.5).unwrap() }), cuts[2].range);
    // 主画面默认不换窗洞。
    assert_eq!(pick(View { glass: false, ..view(9000., 0.5).unwrap() }), cuts[1].range);
}

#[test]
fn closed_switches_and_near_views_use_the_original_table() {
    let mut m = sample(0.12);
    let levels = build(&mut m, true);
    assert!(view(5000., 0.).is_none());
    assert!(levels.select(&m.scenery, None, Vec3::ZERO).is_none());
    assert!(Levels::default().select(&m.scenery, view(5000., 0.5).as_ref(), Vec3::ZERO).is_none());
    assert!(levels.select(&m.scenery, view(70., 0.5).as_ref(), Vec3::ZERO).is_none());
    let far = levels.select(&m.scenery, view(5000., 0.5).as_ref(), Vec3::ZERO).unwrap();
    assert_eq!(far.len(), m.scenery.len());
    for (a, b) in far.iter().zip(&m.scenery) {
        assert_eq!((a.center, a.radius, a.reach, a.id), (b.center, b.radius, b.reach, b.id));
    }
}

#[test]
fn moved_points_stay_within_the_allowed_pixels() {
    let size = [1536, 1081];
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
        // 只看画面以内的点。画面外的位移不可见。
        let (a, b) = (screen(p), screen(q));
        let inside = a.x.abs() <= size[0] as f32 * 0.5 && a.y.abs() <= size[1] as f32 * 0.5;
        if inside && q.distance(center) <= radius {
            worst = worst.max(a.distance(b));
        }
    }
    assert!(worst <= 0.505, "{worst}");
    assert!(worst > 0.2, "bound should not be vacuous: {worst}");
    assert_eq!(view.allowance(eye + Vec3::Z * 5., 40.), 0.);
}

#[test]
fn a_rebuild_gives_the_same_bytes() {
    let (mut a, mut b) = (sample(0.12), sample(0.12));
    let (x, y) = (build(&mut a, true), build(&mut b, true));
    assert!(x.0.iter().zip(&y.0).all(|(x, y)| x.cuts == y.cuts && x.bars == y.bars));
    assert_eq!(a.indices, b.indices);
    assert_eq!(bytemuck::cast_slice::<_, u8>(&a.vertices), bytemuck::cast_slice::<_, u8>(&b.vertices));
}
