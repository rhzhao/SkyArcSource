//! 远处建筑少画看不清的小面（第二轮）。原顶点、材质、法线都不改。
//!
//! 城市页里成批出现两种固定结构：
//! - 盒子：四个侧面首尾相接，后面可能跟一两个盖面。窄端面和窄盖面在远处小于一个像素，
//!   可以不画。两个长面总是保留，细杆、栏杆、桥索不会消失，也不会断开。
//! - 窗洞：四个侧壁加一块凹进墙里的玻璃。远处改画一块平移到墙面的玻璃，侧壁不画。
//!   洞口形状和玻璃面积不变。洞里的窗棂还在显示时不换，否则玻璃会盖住窗棂。
//!   侧壁比玻璃亮，斜看时整面墙会略变暗，所以反差大的窗不换，默认也只用于倒影。
//!
//! 每个地块只重排一次索引，把可以不画的面排到末尾：
//! `[移到墙面的玻璃][保留][窗洞][宽条][窄条]`，相邻地块方向相反。
//! 原样、少画窄条、少画全部条、再换窗洞，都只是其中一段连续区间，不需要第二份网格。
use crate::world::{Mesh, Tile};
use glam::{Mat4, Vec3, Vec4, Vec4Swizzles};
use std::{
    ops::Range,
    sync::{
        atomic::{AtomicU32, Ordering::Relaxed},
        OnceLock,
    },
};

/// 未设置环境变量时的允许像素（倒影，主画面）。0 为关闭。
const DEFAULT: [f32; 2] = [0., 0.];
/// 条宽上限（米）：窄条、宽条。
const FINE: f32 = 0.15;
const COARSE: f32 = 0.45;
/// 条宽不超过相邻长面的这个比例才算窄。
const THIN: f32 = 0.25;
/// 窗洞深度上限（米）。
const DEEP: f32 = 0.6;
/// 换窗洞允许的偏色估计：侧壁与玻璃的亮度差 × 深度 / 玻璃短边。
const SHIFT: f32 = 0.06;
/// 估计偏色时玻璃的底色（线性）。
const PANE: Vec3 = Vec3::new(0.05, 0.08, 0.1);
/// 一个地块至少省下这么多三角形，且不少于 1/20，才重排。
const WORTH: usize = 200;
/// 窗棂只出现在 2.5 km 和 5 km 两档细部里。
const BARS: f32 = 5000.;
/// 倒影里有限距离细部的显示比例，与 gpu.rs 一致。
const MIRROR_REACH: f32 = 0.18;

static MIRROR: AtomicU32 = AtomicU32::new(0);
static MAIN: AtomicU32 = AtomicU32::new(0);
/// 换窗洞用在哪里：0 不用，1 只用于倒影，2 倒影和主画面。
static GLASS: AtomicU32 = AtomicU32::new(1);

fn read(name: &str) -> Option<f32> {
    let value = std::env::var(name).ok()?.parse::<f32>().ok()?;
    (value.is_finite() && value >= 0.).then_some(value)
}
fn prepare() -> bool {
    static ON: OnceLock<bool> = OnceLock::new();
    *ON.get_or_init(|| {
        let mirror = read("SKYARC_CITY_FAR_MIRROR").unwrap_or(DEFAULT[0]);
        let main = read("SKYARC_CITY_FAR_MAIN").unwrap_or(DEFAULT[1]);
        set(mirror, main);
        glass(read("SKYARC_CITY_FAR_GLASS").unwrap_or(1.) as u32);
        mirror > 0. || main > 0. || read("SKYARC_CITY_FAR_PREPARE").unwrap_or(0.) > 0.
    })
}
/// 运行中切换，单位像素，0 为关闭。只对启动时已准备的场景有效。
#[allow(dead_code)]
pub(crate) fn set(mirror: f32, main: f32) {
    MIRROR.store(mirror.to_bits(), Relaxed);
    MAIN.store(main.to_bits(), Relaxed);
}

/// 运行中切换换窗洞的范围，取值见 GLASS。启动时为 0 则没有准备，之后调用无效。
#[allow(dead_code)]
pub(crate) fn glass(mode: u32) {
    GLASS.store(mode, Relaxed);
}

/// 一段可以代替原区间的索引。
#[derive(Clone, Debug, PartialEq)]
struct Cut {
    range: Range<u32>,
    /// 不画的条的最大宽度，或玻璃的最大位移（米）。
    error: f32,
    /// 换了窗洞，要等窗棂不再显示。
    glass: bool,
}
#[derive(Default)]
struct Plan {
    /// 由细到粗，区间依次变短。
    cuts: Vec<Cut>,
    /// 同一格里可能含窗棂的地块。
    bars: Vec<usize>,
}
/// 与 scenery 同序。空表示整页保持原样。
#[derive(Default)]
pub(super) struct Levels(Vec<Plan>);

/// 发光、道路、铺地等特殊材质保持原样。
fn special(material: f32) -> bool {
    !(0. ..=127.).contains(&material)
        || material.fract() != 0.
        || matches!(material as u32, 13 | 20 | 21 | 24..=31 | 46 | 47 | 49..=53 | 65..=67)
}
fn glazing(material: f32) -> bool {
    material == 32. || material == 37.
}
fn point(m: &Mesh, i: u32) -> Vec3 {
    Vec3::from(m.vertices[i as usize].p)
}

/// 从 `ix` 开头起连续 `n` 个四边形，顶点也连续编号时，返回第一个顶点。
fn quads(ix: &[u32], n: usize) -> Option<u32> {
    let first = *ix.first()?;
    let same = ix.len() >= n * 6
        && ix.chunks_exact(6).take(n).enumerate().all(|(k, q)| {
            let i = first + 4 * k as u32;
            q[..] == [i, i + 1, i + 2, i, i + 2, i + 3]
        });
    same.then_some(first)
}
fn plain(m: &Mesh, first: u32, n: u32) -> bool {
    m.vertices[first as usize..(first + 4 * n) as usize]
        .iter()
        .all(|v| v.part == 3.5 && !special(v.paint[3]))
}

struct Window {
    /// 玻璃四角在墙面上的位置。
    outer: [Vec3; 4],
    depth: f32,
    /// 够浅、偏色够小，可以换。不可换的窗整组保留。
    fits: bool,
}
/// 四个侧壁加一块玻璃。
fn window(m: &Mesh, first: u32) -> Option<Window> {
    let cap = [16, 17, 18, 19].map(|k| point(m, first + k));
    if !glazing(m.vertices[first as usize + 16].paint[3]) {
        return None;
    }
    let mut outer: [Option<Vec3>; 4] = [None; 4];
    let mut covered = [false; 4];
    for side in 0..4 {
        let p = [0, 1, 2, 3].map(|k| point(m, first + 4 * side + k));
        // 侧壁与玻璃恰好共一条边 a-b，另外两点是墙面一侧的对应角。
        let on = p.map(|p| cap.iter().position(|&c| c == p));
        let x = (0..4).find(|&x| on[x].is_some() && on[(x + 1) % 4].is_some())?;
        let y = (x + 1) % 4;
        if on.iter().flatten().count() != 2 {
            return None;
        }
        let (a, b) = (on[x]?, on[y]?);
        let edge = if (a + 1) % 4 == b {
            a
        } else if (b + 1) % 4 == a {
            b
        } else {
            return None;
        };
        if std::mem::replace(&mut covered[edge], true) {
            return None;
        }
        for (corner, far) in [(a, p[(x + 3) % 4]), (b, p[(x + 2) % 4])] {
            if *outer[corner].get_or_insert(far) != far {
                return None;
            }
        }
    }
    let outer = [outer[0]?, outer[1]?, outer[2]?, outer[3]?];
    let shift = [0, 1, 2, 3].map(|k| outer[k] - cap[k]);
    let mean = (shift[0] + shift[1] + shift[2] + shift[3]) * 0.25;
    let depth = shift.iter().fold(0f32, |d, s| d.max(s.length()));
    let normal = (cap[1] - cap[0]).cross(cap[3] - cap[0]).normalize_or_zero();
    let short = (0..4).fold(f32::MAX, |s, k| s.min(cap[k].distance(cap[(k + 1) % 4])));
    // 四角同向平移，朝玻璃正面，深度小于玻璃短边。
    let even = shift.iter().all(|s| (*s - mean).abs().max_element() < 0.03);
    let sides = [0, 4, 8, 12].map(|k| Vec4::from(m.vertices[(first + k) as usize].paint).xyz());
    let bright = (sides[0] + sides[1] + sides[2] + sides[3]) * 0.25;
    let tone = |c: Vec3| (c * 0.7).max(Vec3::ZERO).map(f32::sqrt);
    let shift = (tone(bright) - tone(PANE)).abs().max_element() * depth / short.max(1e-6);
    let fits = even
        && depth <= DEEP
        && depth < short
        && normal.dot(mean) > 0.9 * mean.length()
        && shift <= SHIFT
        && plain(m, first, 5);
    Some(Window { outer, depth, fits })
}

/// 四个侧面首尾相接、全部朝外的盒子。朝内的是凹洞，不算。返回每对侧面和盖面能否不画（条宽，米；0 为保留）。
fn tube(m: &Mesh, first: u32) -> Option<[f32; 3]> {
    let p = |side: u32, k: u32| point(m, first + 4 * (side % 4) + k);
    if !(0..4).all(|k| p(k, 2) == p(k + 1, 1) && p(k, 3) == p(k + 1, 0)) || !plain(m, first, 4) {
        return None;
    }
    let middle = |side: u32| (p(side, 0) + p(side, 1) + p(side, 2) + p(side, 3)) * 0.25;
    let axis = (middle(0) + middle(1) + middle(2) + middle(3)) * 0.25;
    let outward = |side: u32| {
        let normal = (p(side, 1) - p(side, 0)).cross(p(side, 2) - p(side, 0));
        normal.dot(middle(side) - axis) > 0.
    };
    if !(0..4).all(outward) {
        return None;
    }
    let span = |side: u32| {
        let (a, b) = (p(side, 0).distance(p(side, 3)), p(side, 1).distance(p(side, 2)));
        (a.min(b), a.max(b))
    };
    let pair = |side: u32| {
        let (a, b) = (span(side), span(side + 2));
        (a.0.min(b.0), a.1.max(b.1))
    };
    let (a, b) = (pair(0), pair(1));
    let tall = (0..4).fold(f32::MAX, |h, k| h.min(p(k, 0).distance(p(k, 1))));
    let strip = |wide: f32, long: f32| if wide <= COARSE && wide <= THIN * long { wide } else { 0. };
    Some([strip(a.1, b.0), strip(b.1, a.0), strip(a.1.min(b.1), tall)])
}
/// 盖面的四角都取自侧面的同一端。
fn lid(m: &Mesh, first: u32, cap: u32) -> bool {
    [0, 1].iter().any(|&end| {
        (0..4).all(|c| (0..4).any(|side| point(m, cap + c) == point(m, first + 4 * side + end)))
    })
}

/// 地块按 448 m 分格，第一个顶点决定归属，与 world.rs 的 cluster 一致。
fn cell(m: &Mesh, t: &Tile) -> [i32; 2] {
    let p = m.vertices[m.indices[t.far.start as usize] as usize].p;
    [p[0], p[2]].map(|x| (x / 448.).floor() as i32)
}

/// 重排每个地块的索引，返回可用的区间。地块的数量、顺序、包围球不变，
/// 原样绘制的区间仍含原来的全部三角形，只是前后次序不同。
pub(super) fn build(m: &mut Mesh, holes: bool) -> Levels {
    // 只处理地块首尾相接、整页投影的城市页。
    let mut cursor = 0;
    for t in &m.scenery {
        if t.far.start != cursor || t.far.is_empty() {
            return Levels::default();
        }
        cursor = t.far.end;
    }
    let len = m.indices.len() as u32;
    if cursor != len || m.casters != (0..len) || m.cut != 0 || m.glass_start != 0 || !m.tiles.is_empty() {
        return Levels::default();
    }
    let cells: Vec<[i32; 2]> = m.scenery.iter().map(|t| cell(m, t)).collect();
    let mut plans = Vec::with_capacity(cells.len());
    let mut next: Vec<u32> = Vec::with_capacity(m.indices.len() + m.indices.len() / 64);
    let mut added = Vec::new();
    let base = m.vertices.len() as u32;
    let mut flip = false;
    for tile in 0..m.scenery.len() {
        let near = m.scenery[tile].far.clone();
        let source = &m.indices[near.start as usize..near.end as usize];
        // 保留、窗洞、宽条、窄条。
        let mut parts: [Vec<u32>; 4] = Default::default();
        let mut panes: Vec<(u32, [Vec3; 4])> = Vec::new();
        // 各类的最大误差。
        let mut error = [0f32; 4];
        let mut at = 0;
        while at < source.len() {
            let rest = &source[at..];
            if let Some((first, w)) = quads(rest, 5).and_then(|first| Some((first, window(m, first)?))) {
                if holes && w.fits {
                    parts[1].extend_from_slice(&rest[..30]);
                    panes.push((first + 16, w.outer));
                    error[1] = error[1].max(w.depth);
                } else {
                    parts[0].extend_from_slice(&rest[..30]);
                }
                at += 30;
            } else if let Some((first, strips)) =
                quads(rest, 4).and_then(|first| Some((first, tube(m, first)?)))
            {
                let mut put = |quad: usize, width: f32| {
                    let class = if width == 0. {
                        0
                    } else if width > FINE {
                        2
                    } else {
                        3
                    };
                    parts[class].extend_from_slice(&rest[quad * 6..quad * 6 + 6]);
                    error[class] = error[class].max(width);
                };
                for side in 0..4 {
                    put(side, strips[side % 2]);
                }
                at += 24;
                for cap in 4..6u32 {
                    let whole = quads(rest, cap as usize + 1).is_some();
                    if !whole || !plain(m, first + 4 * cap, 1) || !lid(m, first, first + 4 * cap) {
                        break;
                    }
                    put(cap as usize, strips[2]);
                    at += 6;
                }
            } else {
                let step = if quads(rest, 1).is_some() { 6 } else { 3 };
                parts[0].extend_from_slice(&rest[..step]);
                at += step;
            }
        }
        let start = next.len() as u32;
        // 换窗洞后每扇还剩两个三角形。
        let saved = (parts[1].len() + parts[2].len() + parts[3].len() - panes.len() * 6) / 3;
        if saved < WORTH || saved * 60 < source.len() {
            next.extend_from_slice(source);
            m.scenery[tile].far = start..next.len() as u32;
            plans.push(Plan::default());
            continue;
        }
        let mut moved = Vec::with_capacity(panes.len() * 6);
        for (first, outer) in panes {
            let i = base + added.len() as u32;
            for (k, p) in outer.into_iter().enumerate() {
                let mut v = m.vertices[first as usize + k];
                v.p = p.to_array();
                added.push(v);
            }
            moved.extend([i, i + 1, i + 2, i, i + 2, i + 3]);
        }
        let [keep, sunk, wide, thin] = &parts;
        let mut order: [&[u32]; 5] = [&moved, keep, sunk, wide, thin];
        if flip {
            order.reverse();
        }
        let mut span: [Range<u32>; 5] = Default::default();
        for (k, part) in order.into_iter().enumerate() {
            let from = next.len() as u32;
            next.extend_from_slice(part);
            span[if flip { 4 - k } else { k }] = from..next.len() as u32;
        }
        flip = !flip;
        // 第 a 到第 b 类在两种方向下都相连。
        let join = |a: usize, b: usize| span[a].start.min(span[b].start)..span[a].end.max(span[b].end);
        m.scenery[tile].far = join(1, 4);
        let mut cuts = Vec::new();
        if !thin.is_empty() {
            cuts.push(Cut { range: join(1, 3), error: error[3], glass: false });
        }
        if !wide.is_empty() {
            cuts.push(Cut { range: join(1, 2), error: error[2].max(error[3]), glass: false });
        }
        let mut bars = Vec::new();
        if !sunk.is_empty() {
            let error = error[1].max(error[2]).max(error[3]);
            cuts.push(Cut { range: join(0, 1), error, glass: true });
            bars = (0..cells.len())
                .filter(|&i| cells[i] == cells[tile] && m.scenery[i].reach <= BARS)
                .collect();
        }
        plans.push(Plan { cuts, bars });
    }
    m.vertices.reserve_exact(added.len());
    m.vertices.extend(added);
    m.indices = next;
    m.casters = 0..m.indices.len() as u32;
    Levels(plans)
}

/// 逐页接收并按原顺序交出。关闭时原样交出。
pub(super) fn pages(feed: impl FnOnce(&mut dyn FnMut(Mesh)), mut done: impl FnMut(Mesh, Levels)) {
    if !prepare() {
        feed(&mut |m| done(m, Levels::default()));
        return;
    }
    let mut spent = std::time::Duration::ZERO;
    let mut extra = [0usize; 2];
    feed(&mut |mut m| {
        let started = std::time::Instant::now();
        let before = [m.vertices.len(), m.indices.len()];
        let levels = build(&mut m, GLASS.load(Relaxed) > 0);
        extra[0] += m.vertices.len() - before[0];
        extra[1] += m.indices.len() - before[1];
        spent += started.elapsed();
        done(m, levels);
    });
    eprintln!(
        "city far cuts: {:.1} ms, +{} vertices, +{} indices",
        spent.as_secs_f64() * 1e3,
        extra[0],
        extra[1],
    );
}

/// 一个视图的选择条件。所有量取自本帧矩阵，不保留上一帧状态。
pub(super) struct View {
    /// 投影用的镜头。倒影里是翻到水面下的镜头。
    eye: Vec3,
    /// 判断细部显示距离用的镜头，与 gpu.rs 的 near_enough 一致。
    seen_from: Vec3,
    reach: f32,
    depth: Vec4,
    /// 正对镜头、相距 1 m 处每米对应的像素。
    focal: f32,
    /// 画面角落的视线长度与深度之比。
    slant: f32,
    tolerance: f32,
    glass: bool,
}
impl View {
    /// `vp` 作用于以飞机为原点的坐标，`eye` 与之同系，`size` 是该视图的像素尺寸。
    fn new(vp: Mat4, eye: Vec3, size: [u32; 2], tolerance: f32) -> Option<Self> {
        if tolerance <= 0. {
            return None;
        }
        let row = vp.transpose();
        let scale = row.w_axis.xyz().length().max(1e-6);
        let zoom = [row.x_axis, row.y_axis].map(|r| (r.xyz().length() / scale).max(1e-6));
        Some(Self {
            eye,
            seen_from: eye,
            reach: 1.,
            depth: row.w_axis / scale,
            focal: (zoom[0] * size[0] as f32).max(zoom[1] * size[1] as f32) * 0.5,
            slant: (1. + zoom[0].powi(-2) + zoom[1].powi(-2)).sqrt() * 1.02,
            tolerance,
            glass: true,
        })
    }
    /// `reach` 是主画面细部显示距离的比例。
    pub(super) fn main(vp: Mat4, eye: Vec3, size: [u32; 2], reach: f32) -> Option<Self> {
        let view = Self::new(vp, eye, size, f32::from_bits(MAIN.load(Relaxed)))?;
        Some(Self { reach, glass: GLASS.load(Relaxed) > 1, ..view })
    }
    /// `reflected` 是 vp × 水面翻转，`eye` 和 `height` 是翻转前的镜头和飞机海拔，
    /// `main` 是主画面尺寸。倒影贴图的缩小比例与 gpu.rs 的 mirrored() 一致。
    pub(super) fn mirror(reflected: Mat4, eye: Vec3, height: f32, main: [u32; 2]) -> Option<Self> {
        let size = main.map(|v| v.div_ceil(if main[0] > 2000 { 3 } else { 2 }));
        let below = Vec3::new(eye.x, -2. * height - eye.y, eye.z);
        let view = Self::new(reflected, below, size, f32::from_bits(MIRROR.load(Relaxed)))?;
        Some(Self { seen_from: eye, reach: MIRROR_REACH, glass: GLASS.load(Relaxed) > 0, ..view })
    }
    /// 位移 r 米在视线长 ρ、深度 z 处最多移动 r·focal·ρ/z² 像素。包围球给出 ρ ≤ d+R，
    /// 画面范围给出 ρ/z ≤ slant，取较松的一个仍是上界。包围球碰到镜头平面时返回 0。
    fn allowance(&self, center: Vec3, radius: f32) -> f32 {
        let z = self.depth.dot(center.extend(1.)) - radius;
        if z <= 1. {
            return 0.;
        }
        let d = center.distance(self.eye) + radius;
        self.tolerance / self.focal * (z * z / d).max(z / self.slant)
    }
    /// 这个细部地块是否可能在显示。只会多算，不会漏算。
    fn shows(&self, t: &Tile, origin: Vec3) -> bool {
        (t.center - origin).distance(self.seen_from) <= t.reach * self.reach + t.radius + 1.
    }
}

impl Levels {
    /// 换上所选区间的地块表，其余字段和顺序不变。返回 None 时直接用原表。
    pub(super) fn select(&self, tiles: &[Tile], view: Option<&View>, origin: Vec3) -> Option<Vec<Tile>> {
        let view = view.filter(|_| !self.0.is_empty())?;
        let mut changed = false;
        let next = tiles
            .iter()
            .zip(&self.0)
            .map(|(t, plan)| {
                let mut far = t.far.clone();
                if !plan.cuts.is_empty() {
                    let allow = view.allowance(t.center - origin, t.radius);
                    let cut = plan.cuts.iter().rev().find(|c| {
                        c.error <= allow
                            && (!c.glass
                                || (view.glass && !plan.bars.iter().any(|&i| view.shows(&tiles[i], origin))))
                    });
                    if let Some(cut) = cut {
                        far = cut.range.clone();
                        changed = true;
                    }
                }
                Tile { center: t.center, radius: t.radius, reach: t.reach, id: t.id, far }
            })
            .collect();
        changed.then_some(next)
    }
}

#[cfg(test)]
mod tests;
