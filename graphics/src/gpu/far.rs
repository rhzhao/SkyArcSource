//! 远处城市的几何简化（仅 Dev wgpu 的城市页，places[1..]）。
//!
//! 只替换主画面和平面倒影提交的索引。原索引、原顶点、阴影、光追、碰撞都不动，
//! 每个地块始终有东西可画：没有合适的层级就画原来的索引。
//! 两个开关默认关闭；关闭时不构建、不占内存，绘制区间与原来逐条相同。
//!
//!   SKYARC_CITY_FAR_MIRROR=0.5   倒影允许误差（倒影贴图的像素）
//!   SKYARC_CITY_FAR_MAIN=0.5     主画面允许误差（渲染分辨率的像素）
//!   SKYARC_CITY_FAR_PREPARE=1    先构建，两个开关留到运行中用 set() 切换
//!   SKYARC_CITY_FAR_TONE=1       颜色门限倍数（0.5..4），只在构建时读取，越大越省、偏色越多
use super::{Mesh, Tile, Vec3};
use glam::{Mat4, Vec4, Vec4Swizzles};
use std::collections::HashMap;
use std::ops::Range;
use std::sync::atomic::{AtomicU32, Ordering::Relaxed};
use std::sync::OnceLock;

mod reduce;
mod sight;
use reduce::{weld, Reducer, Tri};
use sight::{Sight, Tone};

/// 各层级的折叠上限（米）。
pub(super) const RADII: [f32; 4] = [0.5, 1., 2., 4.];
/// 每 16 m 方块、每个方向的平均颜色或玻璃占比最多变化这么多才算合格（0..1，显示亮度）。
/// 与 RADII 对应。三次收紧后仍不合格的方块只再做共面合并。
const TONE: [f32; RADII.len()] = [0.06, 0.06, 0.08, 0.1];
/// 后台同时处理的城市页。每多一页，构建期峰值约多 70 MB，时间相应缩短。
const WORKERS: usize = 1;
/// 外观超限后收紧重做的次数。
const TRIES: usize = 3;

static MIRROR: AtomicU32 = AtomicU32::new(0);
static MAIN: AtomicU32 = AtomicU32::new(0);

fn read(name: &str) -> f32 {
    std::env::var(name).ok().and_then(|v| v.parse::<f32>().ok()).filter(|v| v.is_finite() && *v > 0.).unwrap_or(0.)
}
fn prepare() -> bool {
    static ON: OnceLock<bool> = OnceLock::new();
    *ON.get_or_init(|| {
        let (mirror, main) = (read("SKYARC_CITY_FAR_MIRROR"), read("SKYARC_CITY_FAR_MAIN"));
        set(mirror, main);
        mirror > 0. || main > 0. || read("SKYARC_CITY_FAR_PREPARE") > 0.
    })
}
/// 运行中切换，单位像素，0 为关闭。只对启动时已构建层级的场景有效。
#[allow(dead_code)]
pub(crate) fn set(mirror: f32, main: f32) {
    MIRROR.store(mirror.to_bits(), Relaxed);
    MAIN.store(main.to_bits(), Relaxed);
}
/// 每个 scenery 地块在各层级的索引区间，与 scenery 同序。空表示没有层级。
#[derive(Default)]
pub(super) struct Levels(pub(super) Vec<[Range<u32>; RADII.len()]>);

/// 只动这些：完整显示距离的地块里，外观均一、不贴地、不发光的三角形。
/// 道路带坐标插值，铺地和草坪只比地形或水面高几厘米，灯具面积小而亮，都保持原样。
fn keep(material: f32, level: bool) -> bool {
    !(0. ..=127.).contains(&material)
        || material.fract() != 0.
        || matches!(material as u32, 13 | 20 | 21 | 24..=31 | 46 | 47 | 49..=53 | 65..=67)
        || (level && material == 48.)
}

/// 外观比较用的底色。玻璃统一取暗色，占比另计。
fn tone(v: &crate::world::Vertex) -> Tone {
    match v.paint[3] as u32 {
        24..=28 => [0.03, 0.03, 0.03, 0.],
        1..=5 | 32 | 37 | 49 | 54..=60 | 63 => [0.05, 0.08, 0.1, 1.],
        _ => [v.paint[0], v.paint[1], v.paint[2], 0.],
    }
}

/// 在网格末尾追加各层级的索引和少量顶点。原有区间与顶点不变。
pub(super) fn build(m: &mut Mesh, loose: f32) -> Levels {
    let tiles: Vec<usize> = (0..m.scenery.len()).filter(|&i| m.scenery[i].reach == f32::INFINITY).collect();
    let mut source = Vec::new();
    let mut owner = Vec::new();
    for &i in &tiles {
        let far = &m.scenery[i].far;
        source.extend_from_slice(&m.indices[far.start as usize..far.end as usize]);
        owner.resize(source.len() / 3, i as u32);
    }
    if source.is_empty() {
        return Levels::default();
    }
    let (at, pos) = weld(source.iter().map(|&i| m.vertices[i as usize].p));
    let mut locked = vec![false; pos.len()];
    // 两个地块共用的位置不动：简化后的面不会伸出原地块的包围盒，
    // 相邻地块选了不同层级时，共用的边界点也仍然对得上。
    let mut home = vec![u32::MAX; pos.len()];
    for (q, &v) in at.iter().enumerate() {
        let (home, owner) = (&mut home[v as usize], owner[q / 3]);
        locked[v as usize] |= *home != u32::MAX && *home != owner;
        *home = owner;
    }
    let mut looks = HashMap::new();
    let mut tris = Vec::with_capacity(at.len() / 3);
    // 已有顶点按（位置，外观）登记，折叠后优先复用。
    let mut known: HashMap<(u32, u32), u32> = HashMap::with_capacity(at.len());
    for (q, corner) in at.chunks_exact(3).enumerate() {
        let from = &source[q * 3..q * 3 + 3];
        let key = |i: u32| {
            let v = &m.vertices[i as usize];
            (v.paint.map(f32::to_bits), v.n.map(f32::to_bits), v.part.to_bits())
        };
        let first = key(from[0]);
        let next = looks.len() as u32;
        let look = *looks.entry(first).or_insert(next);
        let v = &m.vertices[from[0] as usize];
        let [a, b, c] = [0, 1, 2].map(|k| pos[corner[k] as usize]);
        let normal = (b - a).cross(c - a);
        let level = normal.y.abs() > 0.7 * normal.length();
        if keep(v.paint[3], level) || v.part != 3.5 || from[1..].iter().any(|&i| key(i) != first) {
            corner.iter().for_each(|&c| locked[c as usize] = true);
        } else {
            for k in 0..3 {
                known.entry((corner[k], look)).or_insert(from[k]);
            }
        }
        let at = [corner[0], corner[1], corner[2]];
        if at[0] != at[1] && at[1] != at[2] && at[0] != at[2] {
            tris.push(Tri { at, look, source: q as u32 });
        }
    }
    let mut out = vec![std::array::from_fn(|_| 0..0); m.scenery.len()];
    // 先单独存放，最后一次性并入，避免大数组翻倍扩容。
    let (corners, first) = (m.vertices.len() as u32, m.indices.len() as u32);
    let mut vertices = Vec::new();
    let mut indices: Vec<u32> = Vec::new();
    let mut reducer = Reducer::new(pos, tris, locked);
    let tones: Vec<Tone> = source.chunks_exact(3).map(|t| tone(&m.vertices[t[0] as usize])).collect();
    let faces = |r: &Reducer| r.tris.iter().map(|t| (t.at, t.look, &tones[t.source as usize])).collect::<Vec<_>>();
    let Some(sight) = Sight::new(&reducer.pos, faces(&reducer).iter().copied()) else {
        return Levels::default();
    };
    // 每个位置用到的（方块，外观）。一个位置可能同时属于几种外观。
    let mut used: Vec<(u32, u32, u32)> = Vec::with_capacity(at.len() * 2);
    for t in &reducer.tris {
        let middle = t.at.map(|v| reducer.pos[v as usize]).into_iter().sum::<Vec3>() / 3.;
        for v in t.at {
            for home in [sight.id(reducer.pos[v as usize]), sight.id(middle)].into_iter().flatten() {
                used.push((home, t.look, v));
            }
        }
    }
    used.sort_unstable();
    used.dedup();
    for (level, radius) in RADII.into_iter().enumerate() {
        let start = reducer.state();
        for attempt in 0..=TRIES {
            reducer.run(radius);
            if attempt == TRIES {
                break;
            }
            let (bad, _) = sight.compare(&reducer.pos, faces(&reducer).iter().copied(), TONE[level] * loose);
            if bad.is_empty() {
                break;
            }
            for &(home, look, v) in &used {
                if bad.contains(&(home, look)) {
                    // 逐次减半，最后一次只留共面合并。
                    let cap = &mut reducer.cap[v as usize];
                    *cap = if attempt + 1 == TRIES { 0. } else { cap.min(radius) * 0.5 };
                }
            }
            reducer.restore(start.clone());
        }
        let mut cursor = 0;
        for &tile in &tiles {
            let start = first + indices.len() as u32;
            while cursor < reducer.tris.len() && owner[reducer.tris[cursor].source as usize] == tile as u32 {
                let t = reducer.tris[cursor];
                cursor += 1;
                for k in 0..3 {
                    let q = t.source as usize * 3 + k;
                    let index = if t.at[k] == at[q] {
                        source[q]
                    } else {
                        *known.entry((t.at[k], t.look)).or_insert_with(|| {
                            let mut v = m.vertices[source[q] as usize];
                            v.p = reducer.pos[t.at[k] as usize].to_array();
                            vertices.push(v);
                            corners + vertices.len() as u32 - 1
                        })
                    };
                    indices.push(index);
                }
            }
            out[tile][level] = start..first + indices.len() as u32;
        }
        assert_eq!(cursor, reducer.tris.len(), "far levels keep the tile order");
    }
    drop((sight, reducer, known, used, home));
    m.vertices.reserve_exact(vertices.len());
    m.vertices.append(&mut vertices);
    m.indices.reserve_exact(indices.len());
    m.indices.append(&mut indices);
    Levels(out)
}

/// 逐页接收、后台构建、按原顺序交出。关闭时直接在当前线程交出原网格。
pub(super) fn pages(feed: impl FnOnce(&mut dyn FnMut(Mesh)), mut done: impl FnMut(Mesh, Levels)) {
    if !prepare() {
        feed(&mut |m| done(m, Levels::default()));
        return;
    }
    let started = std::time::Instant::now();
    let mut extra = [0usize; 2];
    let mut done = |m: Mesh, levels: Levels, before: [usize; 2]| {
        extra[0] += m.vertices.len() - before[0];
        extra[1] += m.indices.len() - before[1];
        done(m, levels);
    };
    let loose = Some(read("SKYARC_CITY_FAR_TONE")).filter(|v| *v > 0.).unwrap_or(1.).clamp(0.5, 4.);
    std::thread::scope(|scope| {
        let mut queue = std::collections::VecDeque::new();
        feed(&mut |mut m| {
            if queue.len() >= WORKERS {
                let job: std::thread::ScopedJoinHandle<(Mesh, Levels, [usize; 2])> = queue.pop_front().unwrap();
                let (m, levels, before) = job.join().unwrap();
                done(m, levels, before);
            }
            queue.push_back(scope.spawn(move || {
                let before = [m.vertices.len(), m.indices.len()];
                let levels = build(&mut m, loose);
                (m, levels, before)
            }));
        });
        for job in queue {
            let (m, levels, before) = job.join().unwrap();
            done(m, levels, before);
        }
    });
    eprintln!(
        "city far levels: {:.2} s with decoding, +{} vertices, +{} indices",
        started.elapsed().as_secs_f32(), extra[0], extra[1],
    );
}

/// 一个视图的选级条件。所有量取自本帧矩阵，不保留上一帧状态。
pub(super) struct View {
    eye: Vec3,
    depth: Vec4,
    /// 正对镜头、相距 1 m 处每米对应的像素。
    focal: f32,
    tolerance: f32,
}
impl View {
    /// `vp` 作用于以飞机为原点的坐标，`eye` 与之同系，`size` 是该视图的像素尺寸。
    fn new(vp: Mat4, eye: Vec3, size: [u32; 2], tolerance: f32) -> Option<Self> {
        if tolerance <= 0. {
            return None;
        }
        let row = vp.transpose();
        let scale = row.w_axis.xyz().length().max(1e-6);
        let focal = (row.x_axis.xyz().length() * size[0] as f32).max(row.y_axis.xyz().length() * size[1] as f32) * 0.5 / scale;
        Some(Self { eye, depth: row.w_axis / scale, focal, tolerance })
    }
    pub(super) fn main(vp: Mat4, eye: Vec3, size: [u32; 2]) -> Option<Self> {
        Self::new(vp, eye, size, f32::from_bits(MAIN.load(Relaxed)))
    }
    /// `reflected` 是 vp × 水面翻转，`eye` 和 `height` 是翻转前的镜头和飞机海拔，
    /// `main` 是主画面尺寸。倒影贴图的缩小比例与 gpu.rs 的 mirrored() 一致。
    pub(super) fn mirror(reflected: Mat4, eye: Vec3, height: f32, main: [u32; 2]) -> Option<Self> {
        let size = main.map(|v| v.div_ceil(if main[0] > 2000 { 3 } else { 2 }));
        let eye = Vec3::new(eye.x, -2. * height - eye.y, eye.z);
        Self::new(reflected, eye, size, f32::from_bits(MIRROR.load(Relaxed)))
    }
    /// 包围球内任一点位移 r 米，投影最多移动 r·focal·(d+R)/(z-R)² 像素。
    /// 返回不超过允许像素的 r。包围球碰到镜头平面时返回 0。
    fn allowance(&self, center: Vec3, radius: f32) -> f32 {
        let z = self.depth.dot(center.extend(1.)) - radius;
        if z <= 1. {
            return 0.;
        }
        let d = center.distance(self.eye) + radius;
        self.tolerance * z * z / (self.focal * d)
    }
}

impl Levels {
    /// 换上所选层级索引区间的地块表，其余字段和顺序不变。返回 None 时直接用原表：
    /// 开关关闭、该页没有层级，或者没有任何地块可以换。
    pub(super) fn select(&self, tiles: &[Tile], view: Option<&View>, origin: Vec3) -> Option<Vec<Tile>> {
        let view = view.filter(|_| !self.0.is_empty())?;
        let mut changed = false;
        let next = tiles
            .iter()
            .zip(&self.0)
            .map(|(t, levels)| {
                let mut far = t.far.clone();
                if t.reach == f32::INFINITY {
                    let allow = view.allowance(t.center - origin, t.radius);
                    if let Some(level) = RADII.iter().rposition(|&r| r <= allow) {
                        far = levels[level].clone();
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
