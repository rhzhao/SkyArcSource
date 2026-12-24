//! 静态建筑的半边折叠简化。只保留原有顶点位置，材质和法线取自原三角形。
//! 不依赖 wgpu，离线小工具直接引用同一文件。
use glam::Vec3;
use std::collections::HashMap;

/// 一个待简化的三角形：三个焊接后的位置编号和外观编号。
#[derive(Clone, Copy)]
pub(crate) struct Tri {
    pub(crate) at: [u32; 3],
    pub(crate) look: u32,
    pub(crate) source: u32,
}

pub(crate) struct Reducer {
    pub(crate) pos: Vec<Vec3>,
    pub(crate) tris: Vec<Tri>,
    locked: Vec<bool>,
    drift: Vec<f32>,
    /// 每个位置允许的折叠上限（米），由外观比较收紧。
    pub(crate) cap: Vec<f32>,
}

/// 大面允许的离面位移（米）。墙面大面保持原位，避免盖住贴近墙面的小构件。
const FLAT: f32 = 0.02;
/// 大面允许的转角余弦，约 2.6 度。
const TILT: f32 = 0.999;
const PASSES: usize = 24;

fn raw(p: &[Vec3], t: [u32; 3]) -> Vec3 {
    let [a, b, c] = t.map(|i| p[i as usize]);
    (b - a).cross(c - a)
}
/// 三角形最小高（米）。
fn height(p: &[Vec3], t: [u32; 3], double_area: f32) -> f32 {
    let [a, b, c] = t.map(|i| p[i as usize]);
    let long = a.distance_squared(b).max(b.distance_squared(c)).max(c.distance_squared(a));
    double_area / long.sqrt().max(1e-9)
}
fn from_line(p: Vec3, a: Vec3, b: Vec3) -> f32 {
    let d = b - a;
    let t = ((p - a).dot(d) / d.length_squared().max(1e-12)).clamp(0., 1.);
    p.distance(a + d * t)
}

impl Reducer {
    pub(crate) fn new(pos: Vec<Vec3>, tris: Vec<Tri>, locked: Vec<bool>) -> Self {
        let drift = vec![0.; pos.len()];
        let cap = vec![f32::INFINITY; pos.len()];
        Self { pos, tris, locked, drift, cap }
    }
    pub(crate) fn state(&self) -> (Vec<Tri>, Vec<f32>) {
        (self.tris.clone(), self.drift.clone())
    }
    pub(crate) fn restore(&mut self, (tris, drift): (Vec<Tri>, Vec<f32>)) {
        (self.tris, self.drift) = (tris, drift);
    }
    /// 继续折叠到半径 r。单步代价累加，累加值超过 r 的折叠不做。
    pub(crate) fn run(&mut self, r: f32) {
        // 先做完几乎无代价的共面合并，再逐步放宽，避免提前切掉大面的角。
        for limit in [FLAT.min(r), r * 0.25, r * 0.5, r] {
            // 每个位置当前最便宜的折叠；邻域变过才重算。
            let mut plan = vec![(0f32, u32::MAX); self.pos.len()];
            let mut stale = vec![true; self.pos.len()];
            for _ in 0..PASSES {
                if self.pass(limit, r, &mut plan, &mut stale) * 200 < self.tris.len().max(200) {
                    break;
                }
            }
        }
    }
    fn pass(&mut self, limit: f32, r: f32, plan: &mut [(f32, u32)], stale: &mut [bool]) -> usize {
        let n = self.pos.len();
        let mut start = vec![0u32; n + 1];
        for t in &self.tris {
            for v in t.at {
                start[v as usize + 1] += 1;
            }
        }
        for i in 0..n {
            start[i + 1] += start[i];
        }
        let mut fill = start.clone();
        let mut fan = vec![0u32; self.tris.len() * 3];
        for (i, t) in self.tris.iter().enumerate() {
            for v in t.at {
                fan[fill[v as usize] as usize] = i as u32;
                fill[v as usize] += 1;
            }
        }
        let ring = |v: u32| &fan[start[v as usize] as usize..start[v as usize + 1] as usize];
        let mut moves: Vec<(f32, u32, u32)> = Vec::new();
        let mut near: Vec<(u32, u32, u32, bool)> = Vec::new();
        for v in 0..n as u32 {
            let faces = ring(v);
            if self.locked[v as usize] || faces.is_empty() {
                continue;
            }
            if !std::mem::take(&mut stale[v as usize]) {
                let (cost, w) = plan[v as usize];
                if w != u32::MAX {
                    moves.push((cost, v, w));
                }
                continue;
            }
            // 邻点、相接面数、外观编号、是否为边界或换材质的边。
            near.clear();
            for &f in faces {
                let t = &self.tris[f as usize];
                for w in t.at {
                    if w == v {
                        continue;
                    }
                    if let Some(e) = near.iter_mut().find(|e| e.0 == w) {
                        e.1 += 1;
                        e.3 |= e.2 != t.look;
                    } else {
                        near.push((w, 1, t.look, false));
                    }
                }
            }
            let r = r.min(self.cap[v as usize]).max(FLAT);
            let mut best = (limit.min(r - self.drift[v as usize]), u32::MAX);
            for &(w, ..) in &near {
                if let Some(cost) = self.cost(v, w, faces, &near, r, best.0) {
                    if cost < best.0 || (cost == best.0 && w < best.1) {
                        best = (cost, w);
                    }
                }
            }
            plan[v as usize] = (best.0 + self.drift[v as usize], best.1);
            if best.1 != u32::MAX {
                moves.push((best.0 + self.drift[v as usize], v, best.1));
            }
        }
        moves.sort_unstable_by(|a, b| a.0.total_cmp(&b.0).then(a.1.cmp(&b.1)));
        // 同一轮只做互不相邻的折叠，前面算出的代价才仍然成立。
        let mut busy = vec![false; n];
        let mut to: Vec<u32> = (0..n as u32).collect();
        let mut done = 0;
        for (cost, v, w) in moves {
            let faces = ring(v);
            if faces.iter().any(|&f| self.tris[f as usize].at.iter().any(|&q| busy[q as usize])) {
                continue;
            }
            for &f in faces {
                for q in self.tris[f as usize].at {
                    busy[q as usize] = true;
                    stale[q as usize] = true;
                }
            }
            to[v as usize] = w;
            self.drift[w as usize] = self.drift[w as usize].max(cost);
            done += 1;
        }
        self.tris.retain_mut(|t| {
            t.at = t.at.map(|v| to[v as usize]);
            t.at[0] != t.at[1] && t.at[1] != t.at[2] && t.at[0] != t.at[2]
        });
        done
    }
    fn cost(&self, v: u32, w: u32, faces: &[u32], near: &[(u32, u32, u32, bool)], r: f32, limit: f32) -> Option<f32> {
        let (from, dest) = (self.pos[v as usize], self.pos[w as usize]);
        let mut worst = 0f32;
        for &(x, count, _, seam) in near {
            // 轮廓边、换材质边必须贴着原来的线走。
            if x != w && (count != 2 || seam) {
                worst = worst.max(from_line(from, dest, self.pos[x as usize]));
                if worst > limit {
                    return None;
                }
            }
        }
        for &f in faces {
            let t = self.tris[f as usize].at;
            if t.contains(&w) {
                continue;
            }
            let before = raw(&self.pos, t);
            let area = before.length();
            if area < 1e-9 {
                continue;
            }
            let normal = before / area;
            let off = normal.dot(dest - from).abs();
            worst = worst.max(off);
            if worst > limit {
                return None;
            }
            let next = t.map(|q| if q == v { w } else { q });
            let after = raw(&self.pos, next);
            let size = after.length();
            let big = height(&self.pos, t, area).max(height(&self.pos, next, size)) >= 2. * r;
            let turn = normal.dot(after) / size.max(1e-9);
            if (big && (off > FLAT || turn < TILT)) || (size > 1e-6 && turn < 0.2) {
                return None;
            }
        }
        Some(worst)
    }
}

/// 按位的位置焊接。返回每个输入角对应的位置编号。
pub(crate) fn weld(points: impl Iterator<Item = [f32; 3]>) -> (Vec<u32>, Vec<Vec3>) {
    let mut ids = HashMap::new();
    let mut pos = Vec::new();
    let at = points
        .map(|p| {
            *ids.entry(p.map(f32::to_bits)).or_insert_with(|| {
                pos.push(Vec3::from(p));
                pos.len() as u32 - 1
            })
        })
        .collect();
    (at, pos)
}
