//! Shadow casters which do not belong to a streamed terrain tile.
//!
//! The receiver and every point on the ray to the sun have the same two
//! coordinates in the light plane. Bin *whole* tree cards there, not their
//! ground contacts. This also works across a district edge and on a high
//! terrace. This index contains instances only, never cached light answers.
//! The city buffer owns both index and instances, so their lifetime and the
//! switch to another survey are the same as the corresponding draw data.
use super::{lighting::Bake, Vertex};
use glam::{IVec2, Vec2, Vec3};
use std::collections::BTreeMap;

type Word = [f32; 4];
const CELL: f32 = 12.;
const PAGE: i32 = 16;
const PAGE_LEN: usize = (PAGE * PAGE) as usize;
const HEADER: usize = 4;
const PAD: f32 = 0.0625;
const DOWNTOWN: usize = 128 * 128;

// Keep the sun basis itself in the header. Using these floats on both sides
// avoids normalizing two slightly different axes near a cell boundary.
fn project(t: &Vertex, right: Vec3, up: Vec3) -> (IVec2, IVec2) {
    let root = Vec3::from(t.p);
    let [h, r, _] = t.n;
    let mid = root + Vec3::Y * (0.5 * h);
    let center = Vec2::new(right.dot(mid), up.dot(mid));
    // A plan-view card is a rotated square. Its corners can extend sqrt(2)
    // radii in either horizontal direction, even when its alpha is tiny.
    let half = Vec2::new(
        r * std::f32::consts::SQRT_2,
        0.5 * h * up.y + std::f32::consts::SQRT_2 * r * Vec2::new(up.x, up.z).length(),
    );
    (
        ((center - half - PAD) / CELL).floor().as_ivec2(),
        ((center + half + PAD) / CELL).floor().as_ivec2(),
    )
}

fn index(data: &mut Vec<Word>, trees: &[Vertex], sun: Vec3) -> [Word; HEADER] {
    if trees.is_empty() {
        return [[0.; 4]; HEADER];
    }
    let right = sun.cross(Vec3::Y).normalize();
    let up = right.cross(sun);
    let mut low = IVec2::splat(i32::MAX);
    let mut high = IVec2::splat(i32::MIN);
    let mut ceiling = f32::NEG_INFINITY;
    let mut bins: BTreeMap<(i32, i32), Vec<usize>> = BTreeMap::new();
    let mut count = 0usize;
    for (id, t) in trees.iter().enumerate() {
        let [h, r, _] = t.n;
        assert!(
            t.part == 2.
                && h > 0.
                && r > 0.
                && h.is_finite()
                && r.is_finite()
                && (0. ..36.).contains(&t.paint[0])
                && t.paint[0].fract() == 0.
                && Vec3::from(t.p).is_finite()
        );
        ceiling = ceiling.max(t.p[1] + h);
        let (a, b) = project(t, right, up);
        low = low.min(a);
        high = high.max(b);
        for y in a.y..=b.y {
            for x in a.x..=b.x {
                bins.entry((x, y)).or_default().push(id);
                count += 1;
            }
        }
    }
    let size = (high - low) / PAGE + IVec2::ONE;
    let start = data.len();
    let n = (size.x * size.y) as usize;
    data.resize(start + n, [0.; 4]);
    // There is no top-N truncation. Even the smallest tree behind a dense
    // row has a record in every cell its shadow can touch.
    data.reserve(2 * count);
    for ((x, y), ids) in bins {
        let cell = IVec2::new(x, y) - low;
        let slot = start + (cell.x / PAGE + (cell.y / PAGE) * size.x) as usize;
        if data[slot][0] == 0. {
            let page = data.len();
            data[slot][0] = page as f32;
            data.resize(page + PAGE_LEN, [0.; 4]);
        }
        let row = data[slot][0] as usize + (cell.x % PAGE + (cell.y % PAGE) * PAGE) as usize;
        let first = data.len();
        let mut top = f32::NEG_INFINITY;
        for id in ids {
            let t = &trees[id];
            let [h, r, _] = t.n;
            top = top.max(t.p[1] + h);
            let [x, y, z] = t.p;
            data.push([x, y, z, h]);
            data.push([r, t.paint[0], t.paint[2], 0.]);
        }
        data[row] = [first as f32, data.len() as f32, top, 0.];
    }
    [
        [low.x as f32, low.y as f32, size.x as f32, size.y as f32],
        right.extend(start as f32).to_array(),
        up.extend(ceiling).to_array(),
        sun.extend(CELL.recip()).to_array(),
    ]
}

pub(super) fn append(data: &mut Vec<Word>, trees: &[Vertex], bake: Bake) {
    let headers = [true, false].map(|day| {
        if bake.needs(day) {
            index(data, trees, bake.direction(day))
        } else {
            [[0.; 4]; HEADER]
        }
    });
    for h in headers {
        data.extend_from_slice(&h);
    }
    // Native passes the final block count as an exact float to the shader.
    assert!(data.len() + DOWNTOWN < 1 << 24);
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::world;
    fn records(data: &[Word], p: Vec3, day: bool) -> &[[f32; 4]] {
        let end = data.len() - 2 * HEADER + if day { 0 } else { HEADER };
        let [ox, oy, w, h] = data[end];
        let right = Vec3::from_slice(&data[end + 1]);
        let up = Vec3::from_slice(&data[end + 2]);
        let s = data[end + 3][3];
        let cell =
            ((Vec2::new(right.dot(p), up.dot(p)) * s).floor() - Vec2::new(ox, oy)).as_ivec2();
        if p.y >= data[end + 2][3]
            || cell.x < 0
            || cell.y < 0
            || cell.x >= w as i32 * PAGE
            || cell.y >= h as i32 * PAGE
        {
            return &[];
        }
        let slot = data[end + 1][3] as usize + (cell.x / PAGE + cell.y / PAGE * w as i32) as usize;
        let page = data[slot][0] as usize;
        if page == 0 {
            return &[];
        }
        let row = page + (cell.x % PAGE + cell.y % PAGE * PAGE) as usize;
        let span = data[row];
        if p.y >= span[2] {
            return &[];
        }
        &data[span[0] as usize..span[1] as usize]
    }
    fn hit(data: &[Word], p: Vec3, day: bool, tree: &Vertex) -> bool {
        records(data, p, day).chunks_exact(2).any(|r| {
            r[0][..3] == tree.p
                && r[0][3] == tree.n[0]
                && r[1][0] == tree.n[1]
                && r[1][1] == tree.paint[0]
        })
    }
    fn pack(trees: &[Vertex], b: Bake) -> Vec<Word> {
        let mut v = vec![[3.; 4]; 7];
        append(&mut v, trees, b);
        assert_eq!(&v[..7], &[[3.; 4]; 7]);
        v
    }
    fn tree(x: f32, z: f32) -> Vertex {
        Vertex {
            p: [x, 21., z],
            n: [14., 5., 0.6],
            paint: [3., 0., 0.8, 0.],
            part: 2.,
        }
    }
    #[test]
    fn moves_deletes_and_periods_rebuild_their_own_silhouettes() {
        let mut a = tree(-4., -20.);
        for day in [true, false] {
            let p = Vec3::from(a.p) + Vec3::Y * 7. - Bake::Survey.direction(day) * 12.;
            let data = pack(&[a], Bake::Sun(day));
            assert!(hit(&data, p, day, &a));
            assert!(!hit(&data, p, !day, &a));
            assert!(records(&data, p + Vec3::Y * 40., day).is_empty());
            assert!(records(&pack(&[a], Bake::Night), p, day).is_empty());
            assert!(records(&pack(&[], Bake::Survey), p, day).is_empty());
            let old = a;
            a.p[0] += 900.;
            let new = pack(&[a], Bake::Survey);
            assert!(!hit(&new, p, day, &old));
            assert!(hit(&new, p + Vec3::X * 900., day, &a));
            assert!(hit(&data, p, day, &old));
        }
    }
    #[test]
    fn long_low_sun_crosses_boundaries_without_a_density_cap() {
        let trees = (0..64)
            .map(|i| tree(1023. + 0.01 * i as f32, -1025.))
            .collect::<Vec<_>>();
        let data = pack(&trees, Bake::Survey);
        let sun = Bake::Survey.direction(false);
        let at = Vec3::from(trees[0].p) + Vec3::Y * 11.;
        let p = at - sun * (11. / sun.y);
        assert!(p.x > 1024. && p.z > -1024.);
        assert_eq!(records(&data, p, false).len(), 128);
        for t in &trees {
            assert!(hit(&data, p, false, t));
        }
    }
    #[cfg(not(feature = "survey143"))]
    #[test]
    fn actual_city_includes_both_card_tips_and_park_shadow_receivers() {
        let mut city = world::map_settlements(true, Bake::Night, Some(127));
        world::kovik::districts(&mut city, drop);
        let trees = &city.street_trees;
        let data = pack(trees, Bake::Survey);
        let mut probes = 0;
        assert_eq!(trees.len(), 5248, "Kovik Atlas 154 after port clearing");
        for day in [true, false] {
            let sun = Bake::Survey.direction(day);
            let partial = pack(trees, Bake::Sun(day));
            for tree in trees {
                let h = tree.n[0];
                let r = tree.n[1];
                let root = Vec3::from(tree.p);
                for v in [
                    Vec3::Y * h * 0.01,
                    Vec3::Y * h * 0.995,
                    Vec3::new(1.40 * r, h * 0.625, 0.),
                    Vec3::new(0., h * 0.625, -1.40 * r),
                    Vec3::new(-r, h * 0.99, 0.),
                    Vec3::new(0., h * 0.01, r),
                ] {
                    let p = root + v - sun * (v.y / sun.y + 2.);
                    assert!(
                        hit(&data, p, day, tree) && hit(&partial, p, day, tree),
                        "{p:?}"
                    );
                    probes += 1;
                }
            }
            eprintln!(
                "street shadow domain day={day} trees={} bytes={} probes={probes}",
                trees.len(),
                (partial.len() - 7) * 16
            );
        }
        eprintln!(
            "street shadow survey paired bytes={}",
            (data.len() - 7) * 16
        );
        if let Some(file) = std::env::var_os("SKYARC_PARK_WITNESSES") {
            let mut rows = 0;
            for row in std::fs::read_to_string(file).unwrap().lines().skip(1) {
                let xyz: Vec<f32> = row
                    .split(',')
                    .skip(1)
                    .take(4)
                    .map(|p| p.parse().unwrap())
                    .collect();
                let t = trees
                    .iter()
                    .find(|t| {
                        Vec3::from_slice(&xyz).distance(Vec3::from(t.p)) < 0.002
                            && (t.n[0] - xyz[3]).abs() < 0.002
                    })
                    .expect("park tree absent");
                for day in [true, false] {
                    let sun = Bake::Survey.direction(day);
                    let p = Vec3::from(t.p) + (Vec3::Y - sun / sun.y) * (0.61 * t.n[0]);
                    assert!(hit(&data, p, day, t));
                }
                rows += 1;
            }
            assert_eq!(rows, 236);
            eprintln!("park trees matched {rows}, both suns");
        }
    }
}
