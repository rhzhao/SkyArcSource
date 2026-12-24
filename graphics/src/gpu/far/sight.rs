//! 简化前后从固定方向各看一遍，按 16 m 方块比较平均颜色和玻璃占比。
//! 细窗框、暗窗小于一个像素时，几何误差很小，整面墙的平均颜色却会变，只能靠比较发现。
//! 颜色模型只有底色、固定朝向的明暗和“是否玻璃”，不含天空、反射、阴影和雾。
use glam::Vec3;
use std::collections::{HashMap, HashSet};

pub(crate) const CELL: f32 = 16.;
/// 每个方向最多这么多采样，页面很大时采样间距相应变大。
const SAMPLES: f32 = 1_000_000.;
const SPACING: f32 = 0.5;
const VIEWS: usize = 6;
const EMPTY: u16 = u16::MAX;

/// 颜色三通道加玻璃占比，0..1。
pub(crate) type Tone = [f32; 4];

struct Sheet {
    right: Vec3,
    up: Vec3,
    toward: Vec3,
    corner: [f32; 2],
    step: f32,
    width: usize,
    height: usize,
    /// 每个采样：所属方块（EMPTY 为空）、外观编号、量化后的颜色。
    first: Vec<(u16, u16, [u8; 4])>,
}
pub(crate) struct Sight {
    sheets: Vec<Sheet>,
    cells: HashMap<[i32; 3], u32>,
}
pub(crate) fn cell(p: Vec3) -> [i32; 3] {
    (p / CELL).floor().to_array().map(|x| x as i32)
}

impl Sight {
    pub(crate) fn new<'a>(pos: &[Vec3], tris: impl Iterator<Item = ([u32; 3], u32, &'a Tone)> + Clone) -> Option<Self> {
        // 编号用 16 位存放，放不下的页不做简化。
        if tris.clone().any(|t| t.1 >= EMPTY as u32) {
            return None;
        }
        let mut cells = HashMap::new();
        let mut sheets = Vec::with_capacity(VIEWS);
        for k in 0..VIEWS {
            // 低角度和俯视交替，方位错开，避开城市的主要街道方向。
            let turn = 0.35 + k as f32 * std::f32::consts::TAU / VIEWS as f32;
            let rise: f32 = if k % 2 == 0 { 0.12 } else { 0.6 };
            let toward = Vec3::new(turn.cos() * rise.cos(), rise.sin(), turn.sin() * rise.cos());
            let right = Vec3::Y.cross(toward).normalize();
            let up = toward.cross(right);
            let (mut lo, mut hi) = ([f32::MAX; 2], [f32::MIN; 2]);
            for &p in pos {
                for (i, x) in [p.dot(right), p.dot(up)].into_iter().enumerate() {
                    lo[i] = lo[i].min(x);
                    hi[i] = hi[i].max(x);
                }
            }
            let (w, h) = (hi[0] - lo[0], hi[1] - lo[1]);
            let step = SPACING.max((w * h / SAMPLES).sqrt());
            let mut sheet = Sheet {
                right, up, toward, corner: lo, step,
                width: (w / step) as usize + 1,
                height: (h / step) as usize + 1,
                first: Vec::new(),
            };
            let seen = sheet.draw(pos, tris.clone());
            sheet.first = seen
                .into_iter()
                .enumerate()
                .map(|(i, (z, look, tone))| {
                    if z == f32::MIN {
                        return (EMPTY, 0, [0; 4]);
                    }
                    let u = lo[0] + (i % sheet.width) as f32 * step;
                    let v = lo[1] + (i / sheet.width) as f32 * step;
                    let key = cell(right * u + up * v + toward * z);
                    let next = cells.len() as u32;
                    (*cells.entry(key).or_insert(next) as u16, look as u16, tone)
                })
                .collect();
            sheets.push(sheet);
        }
        (cells.len() < EMPTY as usize).then_some(Self { sheets, cells })
    }
    /// 任一方向上平均差超过 `limit` 的方块里，露出面积变化明显的（方块，外观）。
    /// 第二项是全部方块里最大的平均差。
    pub(crate) fn compare<'a>(
        &self,
        pos: &[Vec3],
        tris: impl Iterator<Item = ([u32; 3], u32, &'a Tone)> + Clone + Send + Sync,
        limit: f32,
    ) -> (HashSet<(u32, u32)>, f32) {
        // 每两个方向一个线程，结果取并集，与线程先后无关。
        std::thread::scope(|scope| {
            let jobs: Vec<_> = self.sheets.chunks(2).map(|part| {
                let tris = tris.clone();
                scope.spawn(move || self.compare_part(part, pos, tris, limit))
            }).collect();
            jobs.into_iter().map(|j| j.join().unwrap()).fold((HashSet::new(), 0f32), |mut all, one| {
                all.0.extend(one.0);
                (all.0, all.1.max(one.1))
            })
        })
    }
    fn compare_part<'a>(
        &self,
        part: &[Sheet],
        pos: &[Vec3],
        tris: impl Iterator<Item = ([u32; 3], u32, &'a Tone)> + Clone,
        limit: f32,
    ) -> (HashSet<(u32, u32)>, f32) {
        let mut out = HashSet::new();
        let mut worst = 0f32;
        for sheet in part {
            let seen = sheet.draw(pos, tris.clone());
            let mut sum = vec![([0i32; 4], 0i32); self.cells.len()];
            for (&(id, _, tone), (z, _, next)) in sheet.first.iter().zip(&seen) {
                if id == EMPTY {
                    continue;
                }
                let (total, count) = &mut sum[id as usize];
                *count += 1;
                // 露出背景按全差计。
                for k in 0..4 {
                    total[k] += if *z == f32::MIN { 255 } else { next[k] as i32 - tone[k] as i32 };
                }
            }
            // 采样太少的边角方块按 64 个采样折算，单个采样不触发。
            let gap = |id: u32| {
                let (total, count) = sum[id as usize];
                total.iter().map(|x| x.abs()).max().unwrap() as f32 / (255 * count.max(64)) as f32
            };
            let bad: Vec<bool> = (0..sum.len() as u32)
                .map(|id| {
                    worst = worst.max(gap(id));
                    gap(id) > limit
                })
                .collect();
            let mut share: HashMap<(u32, u32), i32> = HashMap::new();
            for (&(id, look, _), (z, next, _)) in sheet.first.iter().zip(&seen) {
                let (id, look) = (id as u32, look as u32);
                if id != EMPTY as u32 && bad[id as usize] && (look != *next || *z == f32::MIN) {
                    *share.entry((id, look)).or_default() -= 1;
                    if *z != f32::MIN {
                        *share.entry((id, *next)).or_default() += 1;
                    }
                }
            }
            out.extend(share.into_iter().filter(|(k, n)| {
                n.unsigned_abs() as f32 > 0.25 * limit * sum[k.0 as usize].1.max(64) as f32
            }).map(|(k, _)| k));
        }
        (out, worst)
    }
    pub(crate) fn id(&self, p: Vec3) -> Option<u32> {
        self.cells.get(&cell(p)).copied()
    }
}

impl Sheet {
    fn draw<'a>(&self, pos: &[Vec3], tris: impl Iterator<Item = ([u32; 3], u32, &'a Tone)>) -> Vec<(f32, u32, [u8; 4])> {
        let mut out = vec![(f32::MIN, 0u32, [0u8; 4]); self.width * self.height];
        for (t, look, tone) in tris {
            let p = t.map(|i| pos[i as usize]);
            let q = p.map(|p| [(p.dot(self.right) - self.corner[0]) / self.step, (p.dot(self.up) - self.corner[1]) / self.step]);
            let area = (q[1][0] - q[0][0]) * (q[2][1] - q[0][1]) - (q[2][0] - q[0][0]) * (q[1][1] - q[0][1]);
            if area.abs() < 1e-6 {
                continue;
            }
            let z = p.map(|p| p.dot(self.toward));
            let span = |k: usize, max: usize| {
                let lo = q[0][k].min(q[1][k]).min(q[2][k]).ceil().max(0.) as usize;
                let hi = (q[0][k].max(q[1][k]).max(q[2][k]).floor() + 1.).clamp(0., max as f32) as usize;
                lo..hi
            };
            let normal = (p[1] - p[0]).cross(p[2] - p[0]).normalize_or_zero();
            let normal = if normal.dot(self.toward) < 0. { -normal } else { normal };
            let light = 0.35 + 0.15 * normal.y + 0.6 * normal.dot(Vec3::new(0.45, 0.62, 0.64)).max(0.);
            let color = [0, 1, 2, 3].map(|k| {
                let v = if k == 3 { tone[3] } else { (tone[k] * light).clamp(0., 1.).sqrt() };
                (v * 255.).round() as u8
            });
            // 三条边函数都是 x 的一次式，每行先求出覆盖区间，深度沿行累加。
            let edge = [(1, 2), (2, 0), (0, 1)].map(|(i, j): (usize, usize)| {
                let (dx, dy) = ((q[j][0] - q[i][0]) / area, (q[j][1] - q[i][1]) / area);
                (-dy, dx, dy * q[i][0] - dx * q[i][1])
            });
            let columns = span(0, self.width);
            let slope = edge[0].0 * z[0] + edge[1].0 * z[1] + edge[2].0 * z[2];
            for y in span(1, self.height) {
                let at = edge.map(|(_, dy, c)| dy * y as f32 + c);
                let (mut from, mut to) = (columns.start as f32, columns.end as f32 - 1.);
                for k in 0..3 {
                    let dx = edge[k].0;
                    if dx > 0. {
                        from = from.max((-at[k] / dx).ceil());
                    } else if dx < 0. {
                        to = to.min((-at[k] / dx).floor());
                    } else if at[k] < 0. {
                        to = f32::MIN;
                    }
                }
                if from > to {
                    continue;
                }
                let base = at[0] * z[0] + at[1] * z[1] + at[2] * z[2];
                let row = &mut out[y * self.width + from as usize..=y * self.width + to as usize];
                for (i, slot) in row.iter_mut().enumerate() {
                    let depth = base + slope * (from + i as f32);
                    if depth >= slot.0 {
                        *slot = (depth, look, color);
                    }
                }
            }
        }
        out
    }
}
