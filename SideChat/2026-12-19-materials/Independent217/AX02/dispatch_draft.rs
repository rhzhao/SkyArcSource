//! AX02 草案 · 保序材质提示分派（未编译、未运行、未接入任何工作树）。
//!
//! 依据（216 Arc49 冻结树，D=/Volumes/SkyArcStorage/Diagnostics/Sprint217/frozen）：
//!   graphics/src/world/survey.rs   FacadeVertex / MirrorFlags / mirror_runs（保序两态切分的先例）
//!   graphics/src/apple/scene.rs    subset()（312–328）、reflected_runs()（332–349）、主通道 1189–1192
//!   graphics/src/world.rs          Tile{far}、340–358 的 448 m 分箱（箱内保持源三角形顺序）
//!   graphics/shaders/scene.wgsl    landscape() 878–928 的 part==3.5 材质链
//!
//! 设计约束：
//!   1. 不改顶点、索引、三角形顺序和图块顺序。只在原索引区间上切段并换片元程序。
//!   2. 每个族入口都是全函数：对任何三角形都给出与通用入口相同的结果（见 report.md §3.2）。
//!      因此本表只是性能提示。表过期或分类错误只会变慢，不会改变画面。
//!   3. 段的并集必须恰好等于原区间，顺序不变。emit() 在调试构建里逐次断言。
//!
//! 仅依赖 std，便于独立放进测试夹具。

use std::ops::Range;

/// 立面页（part==3.5）材质族。数值即 PSO 槽位。0 永远是现有 facade_fs。
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
#[repr(u8)]
pub enum Family {
    Generic = 0,
    /// 47 49 51 52 53：非夜间不消费 light*vis（scene.wgsl 879–893）。唯一确定省功的族。
    Unshadowed = 1,
    /// 54..=60：kovik_surface。
    Kovik = 2,
    /// 32 37 63：facade_glass。MA 手写模块的挂接点。
    Glass = 3,
    /// 38..=45 64：wall_finish + land_radiance。
    Wall = 4,
    /// 33 34 35：金属与影箱衬板。
    Metal = 5,
    /// 其余：district_paving 及公共尾段。
    Paving = 6,
}
pub const FAMILIES: usize = 7;

/// 规则版本。族划分、阈值或族入口的着色器文本任一变化都要加一。
pub const RULE_VERSION: u32 = 1;

pub fn family_of_material(k: i8) -> Family {
    match k {
        47 | 49 | 51 | 52 | 53 => Family::Unshadowed,
        54..=60 => Family::Kovik,
        32 | 37 | 63 => Family::Glass,
        38..=45 | 64 => Family::Wall,
        33..=35 => Family::Metal,
        _ => Family::Paving,
    }
}

/// 三个顶点材质一致才归族。paint.w 是透视插值而非 flat（common.wgsl:21），
/// 混合材质三角形在片元里会跨族，只能走通用入口。
pub fn family_of_triangle(k: [i8; 3]) -> Family {
    if k[0] == k[1] && k[1] == k[2] {
        family_of_material(k[0])
    } else {
        Family::Generic
    }
}

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub struct Run {
    /// 段尾（不含），单位是索引而不是三角形。段首为上一段的 end 或图块 far.start。
    pub end: u32,
    pub family: Family,
}

/// 一页的派生数据。与页的顶点、索引缓冲同生命周期，同一快照发布。
pub struct RunTable {
    /// 来源键。任一不符就整表弃用，退回逐图块单段 Generic（即现行为）。
    pub mesh_version: u64,
    pub material_version: u64,
    pub rule_version: u32,
    /// 与 Geometry.scenery 一一对应：该图块的段在 runs 中的下标区间。
    pub per_tile: Vec<Range<u32>>,
    pub runs: Vec<Run>,
}

pub struct BuildOptions {
    /// 短于此长度（三角形数）的段并入 Generic。限制绘制调用增长。
    pub min_triangles: u32,
    /// 位掩码：哪些族已有可用 PSO。未启用的族一律记为 Generic。
    pub enabled: u8,
}

impl RunTable {
    /// `tiles` 为各图块的 far 区间（原顺序）。`material(i)` 返回顶点 i 的材质字节。
    pub fn build(
        indices: &[u32],
        tiles: &[Range<u32>],
        material: impl Fn(u32) -> i8,
        opt: &BuildOptions,
        mesh_version: u64,
        material_version: u64,
    ) -> Self {
        let mut runs: Vec<Run> = Vec::new();
        let mut per_tile = Vec::with_capacity(tiles.len());
        for far in tiles {
            let first = runs.len() as u32;
            assert!(far.start <= far.end && (far.end - far.start) % 3 == 0);
            // 1. 极大同族段，严格按原索引顺序。
            let mut local: Vec<Run> = Vec::new();
            let mut at = far.start;
            while at < far.end {
                let tri = &indices[at as usize..at as usize + 3];
                let mut f = family_of_triangle([material(tri[0]), material(tri[1]), material(tri[2])]);
                if opt.enabled & (1 << f as u8) == 0 {
                    f = Family::Generic;
                }
                at += 3;
                match local.last_mut() {
                    Some(r) if r.family == f => r.end = at,
                    _ => local.push(Run { end: at, family: f }),
                }
            }
            // 2. 短段降为 Generic。族入口是全函数，降级只损失性能。
            let mut start = far.start;
            for r in &mut local {
                if (r.end - start) / 3 < opt.min_triangles {
                    r.family = Family::Generic;
                }
                start = r.end;
            }
            // 3. 合并相邻同族段，只在本图块内合并。跨图块的合并留给 emit()，
            //    因为相邻图块是否同时可见要到当帧才知道。
            for r in local {
                let in_tile = runs.len() as u32 > first;
                match runs.last_mut() {
                    Some(prev) if in_tile && prev.family == r.family => prev.end = r.end,
                    _ => runs.push(r),
                }
            }
            per_tile.push(first..runs.len() as u32);
        }
        Self { mesh_version, material_version, rule_version: RULE_VERSION, per_tile, runs }
    }

    pub fn valid_for(&self, mesh_version: u64, material_version: u64) -> bool {
        self.rule_version == RULE_VERSION
            && self.mesh_version == mesh_version
            && self.material_version == material_version
    }
}

/// 按原顺序发出 (族, 索引区间)。等价于 scene.rs 的 subset()，只是多了一个切段维度。
///
/// 不变式：把所有发出的区间按发出顺序拼接，结果与 subset() 在同一可见集上
/// 发出的区间拼接逐索引相同。
pub fn emit(
    table: Option<&RunTable>,
    tiles: &[Range<u32>],
    mut visible: impl FnMut(usize) -> bool,
    mut draw: impl FnMut(Family, Range<u32>),
) {
    let mut pending: Option<(Family, Range<u32>)> = None;
    let mut push = |f: Family, ix: Range<u32>, draw: &mut dyn FnMut(Family, Range<u32>)| {
        if ix.is_empty() {
            return;
        }
        match &mut pending {
            Some((pf, p)) if *pf == f && p.end == ix.start => p.end = ix.end,
            _ => {
                if let Some((pf, p)) = pending.replace((f, ix)) {
                    draw(pf, p);
                }
            }
        }
    };
    for (t, far) in tiles.iter().enumerate() {
        if !visible(t) {
            continue;
        }
        match table {
            Some(tab) => {
                let mut start = far.start;
                for r in &tab.runs[tab.per_tile[t].start as usize..tab.per_tile[t].end as usize] {
                    push(r.family, start..r.end, &mut draw);
                    start = r.end;
                }
                debug_assert_eq!(start, far.end, "段未覆盖整个图块");
            }
            // 表缺失或过期：整块走通用入口，与 216 行为一致。
            None => push(Family::Generic, far.clone(), &mut draw),
        }
    }
    if let Some((f, p)) = pending {
        draw(f, p);
    }
}

#[cfg(test)]
mod counterexamples {
    use super::*;

    fn all() -> BuildOptions {
        BuildOptions { min_triangles: 1, enabled: 0xff }
    }

    /// 反例 R-3：混合材质三角形必须落到 Generic，不能按首顶点归族。
    #[test]
    fn mixed_material_triangle_is_generic() {
        assert_eq!(family_of_triangle([32, 32, 38]), Family::Generic);
        assert_eq!(family_of_triangle([49, 49, 49]), Family::Unshadowed);
    }

    /// 保序不变式：拼接结果与原区间逐索引相同，族切换不改变顺序。
    #[test]
    fn concatenation_equals_source_order() {
        let idx: Vec<u32> = (0..36).collect();
        // 每个三角形一种材质，玻璃和墙交错，模拟逐栋楼写入的源顺序。
        let mat = |i: u32| [32i8, 38, 32, 49][(i / 3 % 4) as usize];
        let tiles = [0..18, 18..36];
        let tab = RunTable::build(&idx, &tiles, mat, &all(), 1, 1);
        let mut out = Vec::new();
        emit(Some(&tab), &tiles, |_| true, |_, r| out.extend(r));
        assert_eq!(out, idx);
        let mut base = Vec::new();
        emit(None, &tiles, |_| true, |_, r| base.extend(r));
        assert_eq!(out, base);
    }

    /// 反例 R-6：最坏情况下每个三角形一段，绘制调用数等于三角形数。
    /// min_triangles 必须把它压回 1 段。
    #[test]
    fn interleaved_materials_collapse_under_threshold() {
        let idx: Vec<u32> = (0..36).collect();
        let mat = |i: u32| [32i8, 38][(i / 3 % 2) as usize];
        let tiles = [0..36];
        let worst = RunTable::build(&idx, &tiles, mat, &all(), 1, 1);
        assert_eq!(worst.runs.len(), 12);
        let opt = BuildOptions { min_triangles: 2, enabled: 0xff };
        assert_eq!(RunTable::build(&idx, &tiles, mat, &opt, 1, 1).runs.len(), 1);
    }

    /// 反例 R-5：白墙改玻璃后旧表仍在。版本键不符必须整表弃用。
    #[test]
    fn stale_table_is_rejected() {
        let idx: Vec<u32> = (0..6).collect();
        let tab = RunTable::build(&idx, &[0..6], |_| 38, &all(), 7, 3);
        assert!(tab.valid_for(7, 3));
        assert!(!tab.valid_for(7, 4));
        assert!(!tab.valid_for(8, 3));
    }
}
