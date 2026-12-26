//! C5: Partition-local 16-bit indexing with `base_vertex` for Dev Arc07.
//!
//! Enables large meshes (> 65,535 vertices, e.g. Kovik district pages, city base,
//! terrain, aircraft) to use `wgpu::IndexFormat::Uint16` (2 B/index instead of
//! 4 B/index = 50% index memory and fetch bandwidth reduction) while staying
//! compatible with:
//! - D04 exact vertex sharing (partition-local or pre-shared input),
//! - D04-P tile-isolated vertex sharing (zero cross-tile sharing for dynamic edits),
//! - C4 local-window vertex sharing (`window` mode or pre-shared input -> `reindex`),
//! - C1 vertex compression (returns `source: Vec<u32>` so any vertex encoder reads
//!   source vertices directly without altering attributes, materials, or shaders),
//! - `runs()` / `mixsets::runs()` / `mirror_runs()` draw coalescing (multiple
//!   contiguous `Tile`s pack into one `<= 65,535`-vertex partition sharing a single
//!   `base_vertex`, splitting draws only at partition boundaries).
//!
//! Hard invariants:
//! - Maximum local index is `65_534` (`MAX_LOCAL_INDEX = u16::MAX - 1`), strictly
//!   forbidding `65_535` (`0xFFFF`, Metal 16-bit primitive restart sentinel).
//! - Maximum distinct vertices per partition is `MAX_PART_VERTS = 65_535`.
//! - `base_vertex` is checked via `i32::try_from` (never wraps negative).
//! - Oversized tiles (`> 65,535` unique vertices) are split at quad-atomic
//!   boundaries so original quad diagonals are never broken.
//! - Original `Tile` ranges, triangle order, corner winding, first corner,
//!   `MirrorFlags`, `pure35`, `casters`, `vessels`, `cut`, and tree tail are
//!   preserved intact. Any validation failure falls back cleanly to original Dev 259.
//!
//! Environment switch (default OFF):
//!   SKY261_C5=off | reindex | tile | part | window | window:<N>
//!            | reindex_all | tile_all | part_all | window_all | window_all:<N>
//!   - Default scope (`reindex`/`tile`/`part`/`window`): Kovik facade pages (`places[1..]`).
//!   - `_all` scope: Kovik facade pages + city base (`places[0]`) + terrain (`land`) +
//!     non-tree meshes (`aircraft`), while still skipping streamed near-terrain tiles
//!     that carry instanced tree tails so residency budgets stay identical.
//!
//! Standalone CPU self-test (no cargo / no GPU):
//!   rustc --edition=2021 -O --cfg c5_standalone --test c5_local_index.rs -o /tmp/c5_test && /tmp/c5_test

#![forbid(unsafe_code)]
#![allow(dead_code)]

use std::collections::HashMap;
use std::ops::Range;

/// Metal reserves `0xFFFF` (65535) in 16-bit index buffers for primitive restart.
pub const PRIMITIVE_RESTART_U16: u16 = u16::MAX;
/// Highest valid local 16-bit vertex index (`0..=65534`).
pub const MAX_LOCAL_INDEX: u16 = u16::MAX - 1;
/// Maximum distinct vertices per `u16` partition (`65,535`, indices `0..=65534`).
pub const MAX_PART_VERTS: usize = PRIMITIVE_RESTART_U16 as usize;
/// Default local sharing window (in corners), aligned with D04 rigor20 (`NEAR = 96`).
pub const DEFAULT_WINDOW_CORNERS: usize = 96;
/// Format version included in cache/content stamps.
pub const FORMAT_VERSION: u32 = 1;

/// Raw 44-byte `Vertex` bit representation (11 x `u32`).
/// Using raw bits ensures exact lossless identity (`+0.0 != -0.0`, `NaN == NaN`,
/// zero attribute or material loss before quantization/compression).
pub type RawVertexBits = [u32; 11];

/// One contiguous index sub-range sharing a single `base_vertex` in the vertex buffer.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct IndexPartition {
    pub indices: Range<u32>,
    pub base_vertex: i32,
    pub vertex_count: u32,
}

/// Vertex sharing policy applied while partitioning into local `u16` + `base_vertex`.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum ShareMode {
    /// Pure index partitioner: never merges vertices that had distinct source IDs.
    /// Ideal standalone index-only control AND downstream stage after C4/D04.
    Reindex,
    /// D04-P compatible: exact 44 B vertex dedup strictly within each tile/group
    /// (zero cross-tile sharing), while still packing consecutive tiles into shared
    /// `base_vertex` partitions to preserve `runs()` draw coalescing.
    TileDedup,
    /// D04 partition-local: exact 44 B vertex dedup across tiles that share the
    /// same `<= 65,535`-vertex partition; reset at every partition boundary.
    PartDedup,
    /// C4-compatible bounded local-window exact dedup (within `window` corners,
    /// never crossing partition boundaries; original shared vertices always kept).
    WindowDedup { window: usize, isolate_tiles: bool },
}

/// Mesh scope enabled by `SKY261_C5`.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Scope {
    /// Kovik `FacadeVertex` district pages (`places[1..]`).
    Facades,
    /// All static/vehicle meshes (`places`, `land`, `aircraft`), excluding streamed
    /// near-terrain tree-tail meshes so streaming residency stays invariant.
    AllStatic,
}

/// Parsed runtime configuration for `SKY261_C5`.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Config {
    pub mode: ShareMode,
    pub scope: Scope,
    /// When true, oversized tiles continue filling the current partition before
    /// rolling over, reducing total partitions and draw splits.
    pub continuous_oversized: bool,
    /// Explicit experimental toggle for CPU diagnostic logging on stderr.
    pub verbose: bool,
}

impl Config {
    pub fn new(mode: ShareMode, scope: Scope) -> Self {
        Self {
            mode,
            scope,
            continuous_oversized: true,
            verbose: false,
        }
    }
}

/// Parse `SKY261_C5` string into `Option<Config>`.
/// Returns `Ok(None)` when unset or explicitly `off`/`0`/`false`.
/// Returns `Err(reason)` on unknown syntax (callers must log and fall back to off).
pub fn parse_config(raw: Option<&str>) -> Result<Option<Config>, String> {
    let Some(s) = raw else {
        return Ok(None);
    };
    let trimmed = s.trim();
    if trimmed.is_empty()
        || trimmed.eq_ignore_ascii_case("off")
        || trimmed == "0"
        || trimmed.eq_ignore_ascii_case("false")
    {
        return Ok(None);
    }
    let lower = trimmed.to_ascii_lowercase();
    let (head, arg) = match lower.split_once(':') {
        Some((h, a)) => (h, Some(a)),
        None => (lower.as_str(), None),
    };
    let parse_window = |a: Option<&str>| -> Result<usize, String> {
        match a {
            None => Ok(DEFAULT_WINDOW_CORNERS),
            Some(v) => {
                let w: usize = v
                    .parse()
                    .map_err(|_| format!("invalid SKY261_C5 window size '{v}'"))?;
                if !(3..=65_535).contains(&w) {
                    return Err(format!("SKY261_C5 window {w} out of range 3..=65535"));
                }
                Ok(w)
            }
        }
    };
    let (mode, scope) = match head {
        "reindex" if arg.is_none() => (ShareMode::Reindex, Scope::Facades),
        "reindex_all" if arg.is_none() => (ShareMode::Reindex, Scope::AllStatic),
        "tile" if arg.is_none() => (ShareMode::TileDedup, Scope::Facades),
        "tile_all" if arg.is_none() => (ShareMode::TileDedup, Scope::AllStatic),
        "part" if arg.is_none() => (ShareMode::PartDedup, Scope::Facades),
        "part_all" if arg.is_none() => (ShareMode::PartDedup, Scope::AllStatic),
        "window" => (
            ShareMode::WindowDedup {
                window: parse_window(arg)?,
                isolate_tiles: false,
            },
            Scope::Facades,
        ),
        "window_tile" => (
            ShareMode::WindowDedup {
                window: parse_window(arg)?,
                isolate_tiles: true,
            },
            Scope::Facades,
        ),
        "window_all" => (
            ShareMode::WindowDedup {
                window: parse_window(arg)?,
                isolate_tiles: false,
            },
            Scope::AllStatic,
        ),
        "window_tile_all" => (
            ShareMode::WindowDedup {
                window: parse_window(arg)?,
                isolate_tiles: true,
            },
            Scope::AllStatic,
        ),
        _ => return Err(format!("unknown SKY261_C5 value '{trimmed}'")),
    };
    Ok(Some(Config::new(mode, scope)))
}

/// Output of C5 partitioning, ready for upload with `IndexFormat::Uint16` and
/// `base_vertex` draws.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct PartitionedPlan {
    /// Source vertex index in the input mesh for each emitted vertex
    /// (ground/mesh vertices first, followed verbatim by any declared tree tail).
    pub source: Vec<u32>,
    /// Partition-local 16-bit indices, strictly `< 65535` (`!= 0xFFFF`).
    pub indices: Vec<u16>,
    /// Sorted, contiguous, non-overlapping partitions covering `0..indices.len()`.
    pub partitions: Vec<IndexPartition>,
    /// Updated `glass_start`: unchanged if `tail_vertex_start` was `None`,
    /// otherwise set to the new start offset of the verbatim tree tail.
    pub glass_start: u32,
    /// Number of indexed mesh vertices (excluding any appended tree tail).
    pub mesh_vertex_count: u32,
    /// FNV-1a 64-bit content stamp over source vertices, indices, and format version
    /// for dynamic-world cache validation.
    pub content_stamp: u64,
    /// Number of oversized tiles/groups that required intra-tile splitting.
    pub split_tiles: usize,
    /// Number of atomic quad pairs detected and kept intact.
    pub atomic_quads: usize,
}

impl PartitionedPlan {
    /// True if the entire mesh fits in a single partition with `base_vertex == 0`.
    pub fn is_single_zero_base(&self) -> bool {
        self.partitions.len() == 1
            && self.partitions[0].base_vertex == 0
            && self.partitions[0].indices == (0..self.indices.len() as u32)
    }

    /// Runtime partition slice to store on `Geometry`: empty when a single
    /// `base_vertex == 0` partition covers the entire mesh (zero dispatch overhead).
    pub fn runtime_partitions(&self) -> Vec<IndexPartition> {
        if self.is_single_zero_base() {
            Vec::new()
        } else {
            self.partitions.clone()
        }
    }
}

/// Verification error returned by `verify_plan`.
#[derive(Clone, Debug, PartialEq, Eq)]
pub enum VerifyError {
    EmptyOrLengthMismatch,
    NonTriangleCount,
    BadPartitionCoverage { part: usize, expected_start: u32, got: Range<u32> },
    NegativeBaseVertex { part: usize, base_vertex: i32 },
    PrimitiveRestartSentinel { corner: usize },
    VertexOutOfBounds { corner: usize, resolved: usize, len: usize },
    SourceOutOfBounds { vertex: usize, src: u32, orig_len: usize },
    CornerMismatch { triangle: usize, kind: CornerDiff },
    TailCorrupted,
    StampMismatch { expected: u64, got: u64 },
}

/// Specific reason a triangle corner differed from the source mesh.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum CornerDiff {
    Winding,
    RotatedFirstCorner,
    VertexData,
}

/// FNV-1a 64-bit content stamp binding a `PartitionedPlan` to exact source content.
/// Any change to vertex bytes, index order, or tail invalidates the stamp.
pub fn content_stamp(vertices: &[RawVertexBits], indices: &[u32], tail: Option<u32>) -> u64 {
    let mut h: u64 = 0xcbf2_9ce4_8422_2325;
    let mix = |h: &mut u64, w: u32| {
        *h ^= u64::from(w);
        *h = h.wrapping_mul(0x0100_0000_01b3);
    };
    mix(&mut h, FORMAT_VERSION);
    mix(&mut h, vertices.len() as u32);
    mix(&mut h, indices.len() as u32);
    mix(&mut h, tail.unwrap_or(u32::MAX));
    for v in vertices {
        for &w in v {
            mix(&mut h, w);
        }
    }
    for &i in indices {
        mix(&mut h, i);
    }
    h
}

/// Normalize caller tile/section ranges into sorted, disjoint, contiguous
/// triangle-aligned ranges covering `0..index_len`.
pub fn normalize_ranges(index_len: usize, tiles: &[Range<u32>]) -> Result<Vec<Range<usize>>, String> {
    if index_len % 3 != 0 {
        return Err(format!("index count {index_len} is not a multiple of 3"));
    }
    if index_len == 0 {
        return Ok(Vec::new());
    }
    let mut list: Vec<Range<usize>> = tiles
        .iter()
        .filter(|r| !r.is_empty())
        .map(|r| r.start as usize..r.end as usize)
        .collect();
    list.sort_unstable_by_key(|r| (r.start, r.end));
    let mut out = Vec::with_capacity(list.len() + 1);
    let mut at = 0usize;
    for r in list {
        if r.start < at || r.end > index_len || r.start % 3 != 0 || r.end % 3 != 0 {
            return Err(format!(
                "tile range {r:?} overlaps earlier range (at={at}) or is not triangle-aligned within 0..{index_len}"
            ));
        }
        if r.start > at {
            out.push(at..r.start);
        }
        at = r.end;
        out.push(r);
    }
    if at < index_len {
        out.push(at..index_len);
    }
    Ok(out)
}

/// Detect whether two consecutive triangles share an edge (>= 2 distinct original
/// vertex indices), e.g. Kovik quads `[i, i+1, i+2, i, i+2, i+3]`, terrain quads,
/// or water quads `[a, c, b, b, c, d]`.
#[inline]
pub fn is_quad_pair(t1: [u32; 3], t2: [u32; 3]) -> bool {
    // Reject degenerate triangles that collapse to a single vertex.
    if t1[0] == t1[1] && t1[1] == t1[2] {
        return false;
    }
    let mut shared = 0u32;
    let mut seen = [u32::MAX; 3];
    let mut n_seen = 0usize;
    for &a in &t1 {
        if seen[..n_seen].contains(&a) {
            continue;
        }
        seen[n_seen] = a;
        n_seen += 1;
        if t2.contains(&a) {
            shared += 1;
        }
    }
    shared >= 2
}

/// O(1)-reset generation table mapping original vertex indices to local `u16` indices.
struct GenMap {
    gen_arr: Vec<u32>,
    val_arr: Vec<u16>,
    cur_gen: u32,
}

impl GenMap {
    fn new(len: usize) -> Self {
        Self {
            gen_arr: vec![0; len],
            val_arr: vec![0; len],
            cur_gen: 1,
        }
    }

    #[inline]
    fn clear(&mut self) {
        self.cur_gen = self.cur_gen.wrapping_add(1);
        if self.cur_gen == 0 {
            self.gen_arr.fill(0);
            self.cur_gen = 1;
        }
    }

    #[inline]
    fn get(&self, idx: usize) -> Option<u16> {
        if self.gen_arr[idx] == self.cur_gen {
            Some(self.val_arr[idx])
        } else {
            None
        }
    }

    #[inline]
    fn insert(&mut self, idx: usize, val: u16) {
        self.gen_arr[idx] = self.cur_gen;
        self.val_arr[idx] = val;
    }
}

/// Partition an indexed mesh into local `u16` indices (`0..=65534`, never `0xFFFF`)
/// and `base_vertex` segments while preserving exact triangle order, winding,
/// first corner, quad diagonals, and tile ranges.
///
/// - `vertices`: raw 44-byte vertex bit keys (`len == vertex_count`).
/// - `indices`: source `u32` triangle indices (`len % 3 == 0`).
/// - `tiles`: disjoint tile/section index ranges (e.g. `m.tiles` + `m.scenery`,
///   or aircraft `[0..glass_start, glass_start..cut, cut..len]`).
/// - `tail_vertex_start`: `Some(m.glass_start)` ONLY for streamed terrain tiles
///   whose `vertices[tail..]` are instanced tree stems read by vertex number;
///   `None` for all other meshes (city, land, aircraft).
/// - `orig_glass_start`: passed through unchanged when `tail_vertex_start` is `None`.
pub fn build_partitions(
    vertices: &[RawVertexBits],
    indices: &[u32],
    tiles: &[Range<u32>],
    mode: ShareMode,
    continuous_oversized: bool,
    tail_vertex_start: Option<u32>,
    orig_glass_start: u32,
) -> Result<PartitionedPlan, String> {
    build_partitions_with_limit(
        vertices,
        indices,
        tiles,
        mode,
        continuous_oversized,
        tail_vertex_start,
        orig_glass_start,
        MAX_PART_VERTS,
    )
}

/// Configurable-limit entry point (allows unit tests to stress small partition limits
/// as well as the real `MAX_PART_VERTS = 65_535` limit).
#[allow(clippy::too_many_arguments)]
pub fn build_partitions_with_limit(
    vertices: &[RawVertexBits],
    indices: &[u32],
    tiles: &[Range<u32>],
    mode: ShareMode,
    continuous_oversized: bool,
    tail_vertex_start: Option<u32>,
    orig_glass_start: u32,
    max_part_verts: usize,
) -> Result<PartitionedPlan, String> {
    if max_part_verts < 4 || max_part_verts > MAX_PART_VERTS {
        return Err(format!(
            "max_part_verts={max_part_verts} must be within 4..={MAX_PART_VERTS}"
        ));
    }
    if indices.is_empty() {
        return Err("empty index buffer".into());
    }
    let ground_limit = match tail_vertex_start {
        Some(t) => {
            if (t as usize) > vertices.len() {
                return Err(format!("tail_vertex_start {t} > vertices.len() {}", vertices.len()));
            }
            t as usize
        }
        None => vertices.len(),
    };
    for (k, &idx) in indices.iter().enumerate() {
        if (idx as usize) >= ground_limit {
            return Err(format!(
                "index[{k}]={idx} out of bounds (ground_limit={ground_limit})"
            ));
        }
    }

    let groups = normalize_ranges(indices.len(), tiles)?;
    let stamp = content_stamp(vertices, indices, tail_vertex_start);

    let mut source: Vec<u32> = Vec::with_capacity(vertices.len().min(indices.len()));
    let mut out_indices: Vec<u16> = Vec::with_capacity(indices.len());
    let mut partitions: Vec<IndexPartition> = Vec::new();

    // Current partition state
    let mut part_index_start: u32 = 0;
    let mut part_base_vertex: usize = 0;
    let mut part_vert_count: usize = 0;

    // Active dedup / remap state within the current scope (partition or tile)
    let mut old_map = GenMap::new(ground_limit);
    let mut key_map: HashMap<RawVertexBits, (u16, usize)> = match mode {
        ShareMode::Reindex => HashMap::new(),
        _ => HashMap::with_capacity(max_part_verts.min(65_535).min(vertices.len())),
    };

    // Scratch buffers for tile-fit precheck (avoids splitting normal tiles!)
    let mut probe_old = GenMap::new(ground_limit);
    let mut probe_keys: HashMap<RawVertexBits, ()> = HashMap::new();

    let mut split_tiles = 0usize;
    let mut atomic_quads = 0usize;

    // Flush the active partition into `partitions` and reset partition-scoped maps.
    let flush_partition = |part_index_start: &mut u32,
                           part_base_vertex: &mut usize,
                           part_vert_count: &mut usize,
                           out_indices: &Vec<u16>,
                           source: &Vec<u32>,
                           partitions: &mut Vec<IndexPartition>,
                           old_map: &mut GenMap,
                           key_map: &mut HashMap<RawVertexBits, (u16, usize)>|
     -> Result<(), String> {
        let end = out_indices.len() as u32;
        if end > *part_index_start {
            let bv = i32::try_from(*part_base_vertex).map_err(|_| {
                format!("base_vertex {} exceeds i32::MAX", *part_base_vertex)
            })?;
            debug_assert!(*part_vert_count <= max_part_verts);
            partitions.push(IndexPartition {
                indices: *part_index_start..end,
                base_vertex: bv,
                vertex_count: *part_vert_count as u32,
            });
            *part_index_start = end;
            *part_base_vertex = source.len();
            *part_vert_count = 0;
        }
        old_map.clear();
        key_map.clear();
        Ok(())
    };

    // Estimate how many NEW vertices a tile would add to the active partition AND
    // how many unique vertices the tile needs on its own in a fresh partition.
    let mut count_tile_verts = |range: Range<usize>,
                                old_map: &GenMap,
                                key_map: &HashMap<RawVertexBits, (u16, usize)>|
     -> (usize, usize) {
        probe_old.clear();
        probe_keys.clear();
        let mut needed_in_current = 0usize;
        let mut needed_fresh = 0usize;
        let isolated = matches!(
            mode,
            ShareMode::TileDedup
                | ShareMode::WindowDedup {
                    isolate_tiles: true,
                    ..
                }
        );
        match mode {
            ShareMode::Reindex => {
                for &idx in &indices[range] {
                    let u = idx as usize;
                    if probe_old.get(u).is_none() {
                        probe_old.insert(u, 0);
                        needed_fresh += 1;
                        if old_map.get(u).is_none() {
                            needed_in_current += 1;
                        }
                    }
                }
            }
            ShareMode::TileDedup | ShareMode::PartDedup => {
                for &idx in &indices[range] {
                    let u = idx as usize;
                    if probe_old.get(u).is_none() {
                        probe_old.insert(u, 0);
                        let k = vertices[u];
                        if probe_keys.insert(k, ()).is_none() {
                            needed_fresh += 1;
                            if isolated || key_map.get(&k).is_none() {
                                needed_in_current += 1;
                            }
                        }
                    }
                }
            }
            ShareMode::WindowDedup { window, .. } => {
                // Exact simulation for WindowDedup within a tile would require tracking
                // timestamps; compute a tight upper bound (distinct original vertices)
                // when deciding whether a tile trivially fits, or run exact count when
                // close to the boundary.
                let mut sim_last: HashMap<RawVertexBits, usize> = HashMap::new();
                for (pos, &idx) in indices[range.clone()].iter().enumerate() {
                    let corner = range.start + pos;
                    let u = idx as usize;
                    if probe_old.get(u).is_none() {
                        probe_old.insert(u, 0);
                        let k = vertices[u];
                        let hit_fresh = sim_last
                            .get(&k)
                            .is_some_and(|&prev| corner.saturating_sub(prev) <= window);
                        if !hit_fresh {
                            needed_fresh += 1;
                            let hit_cur = !isolated
                                && key_map
                                    .get(&k)
                                    .is_some_and(|&(_, prev)| corner.saturating_sub(prev) <= window);
                            if !hit_cur {
                                needed_in_current += 1;
                            }
                        }
                        sim_last.insert(k, corner);
                    } else {
                        sim_last.insert(vertices[u], corner);
                    }
                }
            }
        }
        (needed_in_current, needed_fresh)
    };

    for range in groups {
        let (needed_cur, needed_fresh) = count_tile_verts(range.clone(), &old_map, &key_map);

        let tile_isolated = matches!(
            mode,
            ShareMode::TileDedup
                | ShareMode::WindowDedup {
                    isolate_tiles: true,
                    ..
                }
        );

        let is_oversized = needed_fresh > max_part_verts;
        if is_oversized {
            split_tiles += 1;
            if !continuous_oversized && part_vert_count > 0 {
                flush_partition(
                    &mut part_index_start,
                    &mut part_base_vertex,
                    &mut part_vert_count,
                    &out_indices,
                    &source,
                    &mut partitions,
                    &mut old_map,
                    &mut key_map,
                )?;
            } else if tile_isolated {
                // Keep zero cross-tile sharing while sharing the current partition's base_vertex!
                old_map.clear();
                key_map.clear();
            }
        } else {
            // Normal tile fits in a single partition: NEVER split it!
            if part_vert_count + needed_cur > max_part_verts {
                flush_partition(
                    &mut part_index_start,
                    &mut part_base_vertex,
                    &mut part_vert_count,
                    &out_indices,
                    &source,
                    &mut partitions,
                    &mut old_map,
                    &mut key_map,
                )?;
            } else if tile_isolated {
                // Tile fits into the remaining vertex slots of the CURRENT partition!
                // Clear dedup maps so zero vertices are shared with earlier tiles,
                // while keeping the SAME `base_vertex` so `runs()` still coalesces draws!
                old_map.clear();
                key_map.clear();
            }
        }

        // Emit tile triangles using quad-atomic units so no original quad diagonal
        // is ever split across a partition boundary.
        let mut k = range.start;
        while k < range.end {
            let unit_len = if k + 6 <= range.end
                && is_quad_pair(
                    [indices[k], indices[k + 1], indices[k + 2]],
                    [indices[k + 3], indices[k + 4], indices[k + 5]],
                ) {
                atomic_quads += 1;
                6
            } else {
                3
            };
            let unit = &indices[k..k + unit_len];

            // Count how many brand-new vertices this atomic unit (<= 4 verts) needs.
            let mut new_needed = 0usize;
            let mut unit_new_old = [u32::MAX; 6];
            let mut unit_new_old_len = 0usize;
            let mut unit_new_keys: [RawVertexBits; 6] = [[0; 11]; 6];
            let mut unit_new_keys_len = 0usize;

            for (offset, &idx) in unit.iter().enumerate() {
                let u = idx as usize;
                if old_map.get(u).is_some() || unit_new_old[..unit_new_old_len].contains(&idx) {
                    continue;
                }
                unit_new_old[unit_new_old_len] = idx;
                unit_new_old_len += 1;

                match mode {
                    ShareMode::Reindex => {
                        new_needed += 1;
                    }
                    ShareMode::TileDedup | ShareMode::PartDedup => {
                        let key = vertices[u];
                        if !key_map.contains_key(&key)
                            && !unit_new_keys[..unit_new_keys_len].contains(&key)
                        {
                            unit_new_keys[unit_new_keys_len] = key;
                            unit_new_keys_len += 1;
                            new_needed += 1;
                        }
                    }
                    ShareMode::WindowDedup { window, .. } => {
                        let corner = k + offset;
                        let key = vertices[u];
                        let hit_map = key_map
                            .get(&key)
                            .is_some_and(|&(_, prev)| corner.saturating_sub(prev) <= window);
                        let hit_unit = unit_new_keys[..unit_new_keys_len].contains(&key);
                        if !hit_map && !hit_unit {
                            unit_new_keys[unit_new_keys_len] = key;
                            unit_new_keys_len += 1;
                            new_needed += 1;
                        }
                    }
                }
            }

            if part_vert_count + new_needed > max_part_verts {
                flush_partition(
                    &mut part_index_start,
                    &mut part_base_vertex,
                    &mut part_vert_count,
                    &out_indices,
                    &source,
                    &mut partitions,
                    &mut old_map,
                    &mut key_map,
                )?;
            }

            // Materialize the atomic unit inside the active partition.
            for (offset, &idx) in unit.iter().enumerate() {
                let corner = k + offset;
                let u = idx as usize;
                let local = if let Some(existing) = old_map.get(u) {
                    if let ShareMode::WindowDedup { .. } = mode {
                        key_map.insert(vertices[u], (existing, corner));
                    }
                    existing
                } else {
                    let reused = match mode {
                        ShareMode::Reindex => None,
                        ShareMode::TileDedup | ShareMode::PartDedup => {
                            key_map.get(&vertices[u]).map(|&(l, _)| l)
                        }
                        ShareMode::WindowDedup { window, .. } => key_map
                            .get(&vertices[u])
                            .and_then(|&(l, prev)| (corner.saturating_sub(prev) <= window).then_some(l)),
                    };
                    let l = match reused {
                        Some(existing) => existing,
                        None => {
                            if part_vert_count >= max_part_verts {
                                return Err(format!(
                                    "internal error: partition vertex overflow ({part_vert_count} >= {max_part_verts})"
                                ));
                            }
                            let fresh = part_vert_count as u16;
                            debug_assert!(fresh < PRIMITIVE_RESTART_U16);
                            part_vert_count += 1;
                            source.push(idx);
                            fresh
                        }
                    };
                    old_map.insert(u, l);
                    if !matches!(mode, ShareMode::Reindex) {
                        key_map.insert(vertices[u], (l, corner));
                    }
                    l
                };
                out_indices.push(local);
            }

            k += unit_len;
        }
    }

    flush_partition(
        &mut part_index_start,
        &mut part_base_vertex,
        &mut part_vert_count,
        &out_indices,
        &source,
        &mut partitions,
        &mut old_map,
        &mut key_map,
    )?;

    let mesh_vertex_count = u32::try_from(source.len())
        .map_err(|_| format!("emitted vertex count {} exceeds u32::MAX", source.len()))?;

    let new_glass_start = match tail_vertex_start {
        Some(tail) => {
            for idx in (tail as usize)..vertices.len() {
                source.push(idx as u32);
            }
            mesh_vertex_count
        }
        None => orig_glass_start,
    };

    let plan = PartitionedPlan {
        source,
        indices: out_indices,
        partitions,
        glass_start: new_glass_start,
        mesh_vertex_count,
        content_stamp: stamp,
        split_tiles,
        atomic_quads,
    };

    verify_plan(vertices, indices, tail_vertex_start, &plan)
        .map_err(|e| format!("C5 verification failed: {e:?}"))?;

    Ok(plan)
}

/// Full CPU equivalence and safety verifier for a `PartitionedPlan`.
/// Checks:
/// 1. Content stamp matches source vertices, indices, and tail declaration.
/// 2. Partition list is non-empty, sorted, contiguous, triangle-aligned, and covers `0..indices.len()`.
/// 3. Every `base_vertex >= 0`, every `u16` index strictly `< 0xFFFF`, and every
///    `base_vertex + local_idx < mesh_vertex_count`.
/// 4. Every triangle corner resolves to the EXACT bit-identical 44-byte `RawVertexBits`
///    in the exact same triangle order, winding, and first-corner slot.
/// 5. Declared tree tail (if any) is preserved verbatim at `plan.glass_start..`.
pub fn verify_plan(
    orig_vertices: &[RawVertexBits],
    orig_indices: &[u32],
    tail_vertex_start: Option<u32>,
    plan: &PartitionedPlan,
) -> Result<(), VerifyError> {
    let expected_stamp = content_stamp(orig_vertices, orig_indices, tail_vertex_start);
    if plan.content_stamp != expected_stamp {
        return Err(VerifyError::StampMismatch {
            expected: expected_stamp,
            got: plan.content_stamp,
        });
    }
    if orig_indices.is_empty() || plan.indices.len() != orig_indices.len() {
        return Err(VerifyError::EmptyOrLengthMismatch);
    }
    if orig_indices.len() % 3 != 0 {
        return Err(VerifyError::NonTriangleCount);
    }

    // Verify source bounds.
    for (vi, &src) in plan.source.iter().enumerate() {
        if (src as usize) >= orig_vertices.len() {
            return Err(VerifyError::SourceOutOfBounds {
                vertex: vi,
                src,
                orig_len: orig_vertices.len(),
            });
        }
    }

    // Verify tree tail if declared.
    if let Some(tail) = tail_vertex_start {
        let orig_tail_len = orig_vertices.len().saturating_sub(tail as usize);
        let new_start = plan.glass_start as usize;
        if new_start != plan.mesh_vertex_count as usize
            || plan.source.len().saturating_sub(new_start) != orig_tail_len
        {
            return Err(VerifyError::TailCorrupted);
        }
        for k in 0..orig_tail_len {
            let src = plan.source[new_start + k] as usize;
            if orig_vertices[src] != orig_vertices[tail as usize + k] {
                return Err(VerifyError::TailCorrupted);
            }
        }
    }

    // Verify partition coverage and corner-by-corner exact bit identity.
    let mesh_verts = plan.mesh_vertex_count as usize;
    if mesh_verts > plan.source.len() {
        return Err(VerifyError::TailCorrupted);
    }

    let mut expected_start = 0u32;
    for (pi, part) in plan.partitions.iter().enumerate() {
        if part.indices.start != expected_start
            || part.indices.is_empty()
            || part.indices.end as usize > plan.indices.len()
            || part.indices.start % 3 != 0
            || part.indices.end % 3 != 0
        {
            return Err(VerifyError::BadPartitionCoverage {
                part: pi,
                expected_start,
                got: part.indices.clone(),
            });
        }
        if part.base_vertex < 0 {
            return Err(VerifyError::NegativeBaseVertex {
                part: pi,
                base_vertex: part.base_vertex,
            });
        }
        let bv = part.base_vertex as usize;
        let s = part.indices.start as usize;
        let e = part.indices.end as usize;

        for tri_start in (s..e).step_by(3) {
            let mut got_tri = [[0u32; 11]; 3];
            let mut exp_tri = [[0u32; 11]; 3];
            for c in 0..3 {
                let corner = tri_start + c;
                let local = plan.indices[corner];
                if local == PRIMITIVE_RESTART_U16 {
                    return Err(VerifyError::PrimitiveRestartSentinel { corner });
                }
                let resolved = bv.checked_add(local as usize).unwrap_or(usize::MAX);
                if resolved >= mesh_verts {
                    return Err(VerifyError::VertexOutOfBounds {
                        corner,
                        resolved,
                        len: mesh_verts,
                    });
                }
                let src = plan.source[resolved] as usize;
                got_tri[c] = orig_vertices[src];
                exp_tri[c] = orig_vertices[orig_indices[corner] as usize];
            }
            if got_tri != exp_tri {
                let kind = if got_tri == [exp_tri[1], exp_tri[2], exp_tri[0]]
                    || got_tri == [exp_tri[2], exp_tri[0], exp_tri[1]]
                {
                    CornerDiff::RotatedFirstCorner
                } else if got_tri == [exp_tri[0], exp_tri[2], exp_tri[1]]
                    || got_tri == [exp_tri[2], exp_tri[1], exp_tri[0]]
                    || got_tri == [exp_tri[1], exp_tri[0], exp_tri[2]]
                {
                    CornerDiff::Winding
                } else {
                    CornerDiff::VertexData
                };
                return Err(VerifyError::CornerMismatch {
                    triangle: tri_start / 3,
                    kind,
                });
            }
        }
        expected_start = part.indices.end;
    }

    if expected_start as usize != plan.indices.len() {
        return Err(VerifyError::BadPartitionCoverage {
            part: plan.partitions.len(),
            expected_start,
            got: expected_start..plan.indices.len() as u32,
        });
    }

    Ok(())
}

/// Emit partitioned draw commands for any coalesced index range `ix`
/// (from `runs()`, `mixsets::runs()`, `mirror_runs()`, `mixsets::mirror_runs()`,
/// `boat.indices`, `0..glass_start`, `cut..end`, etc.).
///
/// - When `partitions` is empty (C5 off, fallback `Uint32`, or single zero-base
///   `Uint16`), emits a single `(ix, 0)` call with zero overhead.
/// - When `ix` lies within one partition, emits a single `(ix, base_vertex)` call
///   — preserving 100% of tile draw coalescing!
/// - Only splits when `ix` crosses a partition boundary (`base_vertex` change),
///   strictly preserving ascending index order.
#[inline]
pub fn emit_draws(
    partitions: &[IndexPartition],
    ix: Range<u32>,
    mut emit: impl FnMut(Range<u32>, i32),
) {
    if ix.is_empty() {
        return;
    }
    if partitions.is_empty() {
        emit(ix, 0);
        return;
    }
    let first = partitions.partition_point(|part| part.indices.end <= ix.start);
    for part in &partitions[first..] {
        if part.indices.start >= ix.end {
            break;
        }
        let s = ix.start.max(part.indices.start);
        let e = ix.end.min(part.indices.end);
        if s < e {
            emit(s..e, part.base_vertex);
        }
    }
}

/// Analyze shared-edge preservation and cross-tile vertex isolation on a
/// `PartitionedPlan` (CPU audit helper matching D04 `final21`/`finish22` metrics).
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub struct EdgeAudit {
    /// Original shared edges whose two triangles no longer share the exact same
    /// resolved vertex pair `(base_vertex + u16_a, base_vertex + u16_b)`.
    pub lost_edges: usize,
    /// Original consecutive quad diagonals (`is_quad_pair`) broken by partitioning.
    pub lost_quad_diagonals: usize,
    /// New shared edges created between triangles that did not share them originally.
    pub gained_edges: usize,
    /// Distinct resolved vertices referenced by more than one tile range.
    pub cross_tile_shared_vertices: usize,
}

pub fn audit_edges(
    orig_indices: &[u32],
    tiles: &[Range<u32>],
    plan: &PartitionedPlan,
) -> EdgeAudit {
    // Expand resolved global vertex IDs (`base_vertex + local_u16`) for every corner.
    let mut resolved = vec![0u32; plan.indices.len()];
    for part in &plan.partitions {
        let bv = part.base_vertex as u32;
        for k in part.indices.start as usize..part.indices.end as usize {
            resolved[k] = bv + u32::from(plan.indices[k]);
        }
    }

    let edge_key = |ix: &[u32], t: usize, e: usize| -> u64 {
        let a = ix[3 * t + e];
        let b = ix[3 * t + (e + 1) % 3];
        (u64::from(a.min(b)) << 32) | u64::from(a.max(b))
    };

    let n = orig_indices.len();
    let mut pairs: Vec<(u64, u64)> = Vec::with_capacity(n);
    for k in 0..n {
        let oe = edge_key(orig_indices, k / 3, k % 3);
        let ne = edge_key(&resolved, k / 3, k % 3);
        pairs.push((oe, ne));
    }

    // Count lost original shared edges (same orig edge, different resolved edge).
    pairs.sort_unstable_by_key(|&(oe, ne)| (oe, ne));
    let mut lost_edges = 0usize;
    let mut i = 0usize;
    while i < pairs.len() {
        let oe = pairs[i].0;
        let mut j = i + 1;
        while j < pairs.len() && pairs[j].0 == oe {
            j += 1;
        }
        if j - i > 1 && (oe >> 32) != (oe & 0xffff_ffff) {
            // Distinct resolved edge classes within this original shared edge.
            let mut classes = 1usize;
            for m in i + 1..j {
                if pairs[m].1 != pairs[m - 1].1 {
                    classes += 1;
                }
            }
            if classes > 1 {
                lost_edges += classes - 1;
            }
        }
        i = j;
    }

    // Count newly gained shared edges (same resolved edge, different original edge).
    pairs.sort_unstable_by_key(|&(oe, ne)| (ne, oe));
    let mut gained_edges = 0usize;
    i = 0;
    while i < pairs.len() {
        let ne = pairs[i].1;
        let mut j = i + 1;
        while j < pairs.len() && pairs[j].1 == ne {
            j += 1;
        }
        if j - i > 1 && (ne >> 32) != (ne & 0xffff_ffff) {
            let mut classes = 1usize;
            for m in i + 1..j {
                if pairs[m].0 != pairs[m - 1].0 {
                    classes += 1;
                }
            }
            if classes > 1 {
                gained_edges += classes - 1;
            }
        }
        i = j;
    }

    // Count broken consecutive quad diagonals specifically.
    let mut lost_quad_diagonals = 0usize;
    if let Ok(groups) = normalize_ranges(n, tiles) {
        for r in groups {
            let mut k = r.start;
            while k < r.end {
                if k + 6 <= r.end
                    && is_quad_pair(
                        [orig_indices[k], orig_indices[k + 1], orig_indices[k + 2]],
                        [orig_indices[k + 3], orig_indices[k + 4], orig_indices[k + 5]],
                    )
                {
                    if !is_quad_pair(
                        [resolved[k], resolved[k + 1], resolved[k + 2]],
                        [resolved[k + 3], resolved[k + 4], resolved[k + 5]],
                    ) {
                        lost_quad_diagonals += 1;
                    }
                    k += 6;
                } else {
                    k += 3;
                }
            }
        }
    }

    // Count resolved vertices shared across different tile ranges.
    let mut owner = vec![u32::MAX; plan.mesh_vertex_count as usize];
    let mut shared_flag = vec![false; plan.mesh_vertex_count as usize];
    if let Ok(groups) = normalize_ranges(n, tiles) {
        for (tid, r) in groups.into_iter().enumerate() {
            let tid = tid as u32;
            for &rv in &resolved[r] {
                let slot = &mut owner[rv as usize];
                if *slot == u32::MAX {
                    *slot = tid;
                } else if *slot != tid {
                    shared_flag[rv as usize] = true;
                }
            }
        }
    }
    let cross_tile_shared_vertices = shared_flag.into_iter().filter(|&b| b).count();

    EdgeAudit {
        lost_edges,
        lost_quad_diagonals,
        gained_edges,
        cross_tile_shared_vertices,
    }
}

/// Dynamic-world cache guard: validates that a cached `PartitionedPlan` still matches
/// the current scene version / mesh content before reuse (DynamicWorldCache.md).
pub fn is_plan_valid_for(
    plan: &PartitionedPlan,
    vertices: &[RawVertexBits],
    indices: &[u32],
    tail_vertex_start: Option<u32>,
) -> bool {
    plan.content_stamp == content_stamp(vertices, indices, tail_vertex_start)
}

// -----------------------------------------------------------------------------
// Engine integration adapter (compiled inside `sky-graphics`, excluded in
// `--cfg c5_standalone` CPU unit tests).
// -----------------------------------------------------------------------------
#[cfg(not(c5_standalone))]
mod engine_adapter {
    use super::*;
    use crate::world::{self, Mesh};
    use std::sync::OnceLock;

    pub(in crate::gpu) fn active_config() -> Option<Config> {
        static CFG: OnceLock<Option<Config>> = OnceLock::new();
        *CFG.get_or_init(|| {
            let raw = std::env::var_os("SKY261_C5").map(|v| v.to_string_lossy().into_owned());
            match parse_config(raw.as_deref()) {
                Ok(Some(mut cfg)) => {
                    cfg.verbose = std::env::var_os("SKY261_C5_LOG").is_some();
                    Some(cfg)
                }
                Ok(None) => None,
                Err(why) => {
                    eprintln!("SKY261_C5 disabled (fallback to Dev 259): {why}");
                    None
                }
            }
        })
    }

    /// Build a verified C5 `PartitionedPlan` for `Geometry::page` when `SKY261_C5`
    /// is enabled and the mesh falls within the configured scope. Returns `None`
    /// (clean Dev 259 fallback) if disabled, out of scope, already optimal, or on
    /// any invariant violation.
    pub(in crate::gpu) fn try_build_for_mesh(m: &Mesh, facade: bool) -> Option<PartitionedPlan> {
        let cfg = active_config()?;
        if m.indices.is_empty() || m.vertices.is_empty() {
            return None;
        }
        // Detect streamed near-terrain tile with instanced tree tail.
        let has_tree_tail = m.cut as usize == m.indices.len()
            && m.glass_start > 0
            && m.tiles.is_empty()
            && m.scenery.is_empty();
        if has_tree_tail {
            // Preserve streamed terrain residency & tree-tail layout untouched.
            return None;
        }
        match cfg.scope {
            Scope::Facades => {
                if !facade {
                    return None;
                }
            }
            Scope::AllStatic => {}
        }
        // In pure `Reindex` mode, meshes that already fit in 16-bit indices need no work.
        if cfg.mode == ShareMode::Reindex && world::stream::small_indices(m) {
            return None;
        }

        // Collect tile/section boundaries in ascending order.
        let mut ranges: Vec<Range<u32>> = Vec::with_capacity(m.tiles.len() + m.scenery.len() + 3);
        if !m.tiles.is_empty() || !m.scenery.is_empty() {
            ranges.extend(m.tiles.iter().map(|t| t.far.clone()));
            ranges.extend(m.scenery.iter().map(|t| t.far.clone()));
        } else {
            // Non-tiled mesh (e.g. Arc07 aircraft): preserve opaque / glass / gear marks.
            let len = m.indices.len() as u32;
            let mut cuts = [0u32, m.glass_start.min(len), m.cut.min(len), len];
            cuts.sort_unstable();
            for w in cuts.windows(2) {
                if w[0] < w[1] {
                    ranges.push(w[0]..w[1]);
                }
            }
        }

        let raw_verts: &[RawVertexBits] = bytemuck::cast_slice(&m.vertices);
        match build_partitions(
            raw_verts,
            &m.indices,
            &ranges,
            cfg.mode,
            cfg.continuous_oversized,
            None,
            m.glass_start,
        ) {
            Ok(plan) => {
                if cfg.verbose {
                    eprintln!(
                        "SKY261_C5({:?}): facade={} verts {} -> {} indices={} parts={} splits={}",
                        cfg.mode,
                        facade,
                        m.vertices.len(),
                        plan.source.len(),
                        plan.indices.len(),
                        plan.partitions.len(),
                        plan.split_tiles
                    );
                }
                Some(plan)
            }
            Err(why) => {
                eprintln!("SKY261_C5 fallback to Dev 259: {why}");
                None
            }
        }
    }
}

#[cfg(not(c5_standalone))]
pub(super) use engine_adapter::try_build_for_mesh;

// -----------------------------------------------------------------------------
// Standalone CPU unit tests & counterexample suite
// -----------------------------------------------------------------------------
#[cfg(test)]
mod tests {
    use super::*;

    fn mk_vert(x: f32, y: f32, z: f32, mat: f32) -> RawVertexBits {
        [
            x.to_bits(),
            y.to_bits(),
            z.to_bits(),
            0.6f32.to_bits(),
            (-0.8f32).to_bits(),
            0.0f32.to_bits(),
            0.5f32.to_bits(),
            0.5f32.to_bits(),
            0.5f32.to_bits(),
            mat.to_bits(),
            3.5f32.to_bits(),
        ]
    }

    fn mk_unique_quad_mesh(num_quads: usize, quads_per_tile: usize) -> (Vec<RawVertexBits>, Vec<u32>, Vec<Range<u32>>) {
        let mut verts = Vec::with_capacity(num_quads * 4);
        let mut indices = Vec::with_capacity(num_quads * 6);
        let mut tiles = Vec::new();
        for q in 0..num_quads {
            if q % quads_per_tile == 0 {
                let s = (q * 6) as u32;
                let e = ((q + quads_per_tile).min(num_quads) * 6) as u32;
                tiles.push(s..e);
            }
            let base = verts.len() as u32;
            let fx = q as f32;
            verts.push(mk_vert(fx, 10.0, 0.0, 1.0));
            verts.push(mk_vert(fx + 1.0, 10.0, 0.0, 1.0));
            verts.push(mk_vert(fx + 1.0, 11.0, 0.0, 1.0));
            verts.push(mk_vert(fx, 11.0, 0.0, 1.0));
            indices.extend_from_slice(&[base, base + 1, base + 2, base, base + 2, base + 3]);
        }
        (verts, indices, tiles)
    }

    #[test]
    fn env_config_parser_handles_all_modes_and_safe_fallbacks() {
        assert_eq!(parse_config(None).unwrap(), None);
        assert_eq!(parse_config(Some("")).unwrap(), None);
        assert_eq!(parse_config(Some("off")).unwrap(), None);
        assert_eq!(parse_config(Some("0")).unwrap(), None);
        assert_eq!(parse_config(Some("FALSE")).unwrap(), None);

        assert_eq!(
            parse_config(Some("reindex")).unwrap(),
            Some(Config::new(ShareMode::Reindex, Scope::Facades))
        );
        assert_eq!(
            parse_config(Some("tile")).unwrap(),
            Some(Config::new(ShareMode::TileDedup, Scope::Facades))
        );
        assert_eq!(
            parse_config(Some("part_all")).unwrap(),
            Some(Config::new(ShareMode::PartDedup, Scope::AllStatic))
        );
        assert_eq!(
            parse_config(Some("window")).unwrap(),
            Some(Config::new(
                ShareMode::WindowDedup {
                    window: DEFAULT_WINDOW_CORNERS,
                    isolate_tiles: false,
                },
                Scope::Facades
            ))
        );
        assert_eq!(
            parse_config(Some("window_tile_all:256")).unwrap(),
            Some(Config::new(
                ShareMode::WindowDedup {
                    window: 256,
                    isolate_tiles: true,
                },
                Scope::AllStatic
            ))
        );

        // Counterexamples: malformed inputs must error (triggering safe Dev 259 fallback).
        assert!(parse_config(Some("bogus")).is_err());
        assert!(parse_config(Some("window:2")).is_err());
        assert!(parse_config(Some("window:70000")).is_err());
        assert!(parse_config(Some("tile:96")).is_err());
    }

    #[test]
    fn metal_65535_primitive_restart_boundary_is_exact() {
        // Test exact boundary: 65,535 unique verts (fits 1 partition, max index 65,534),
        // 65,536 unique verts (MUST split into 2 partitions so 0xFFFF is NEVER emitted!),
        // and 65,537 unique verts.
        for (n_verts, expect_parts) in [(65_535usize, 1usize), (65_536, 2), (65_537, 2)] {
            let mut verts = Vec::with_capacity(n_verts);
            for i in 0..n_verts {
                verts.push(mk_vert(i as f32, 2.0, (i % 97) as f32, 1.0));
            }
            // Build triangles touching every vertex 0..n_verts.
            let mut indices = Vec::new();
            let mut i = 0usize;
            while i + 3 <= n_verts {
                indices.extend_from_slice(&[i as u32, (i + 1) as u32, (i + 2) as u32]);
                i += 3;
            }
            if i < n_verts {
                let a = i as u32;
                let b = (i + 1).min(n_verts - 1) as u32;
                let c = 0u32;
                indices.extend_from_slice(&[a, b, c]);
            }
            let tiles = vec![0..indices.len() as u32];
            for mode in [ShareMode::Reindex, ShareMode::TileDedup, ShareMode::PartDedup] {
                let plan = build_partitions(&verts, &indices, &tiles, mode, true, None, 0).unwrap();
                assert_eq!(
                    plan.partitions.len(),
                    expect_parts,
                    "n_verts={n_verts} mode={mode:?}"
                );
                assert!(
                    plan.indices.iter().all(|&x| x < PRIMITIVE_RESTART_U16),
                    "0xFFFF primitive restart sentinel MUST NEVER appear!"
                );
                if n_verts == 65_535 {
                    assert_eq!(*plan.indices.iter().max().unwrap(), MAX_LOCAL_INDEX);
                    assert!(plan.is_single_zero_base());
                }
            }
        }
    }

    #[test]
    fn quad_atomic_split_prevents_broken_diagonal_at_exact_65532_cliff() {
        // Exact counterexample: 16,383 quads = 65,532 vertices, followed by quad #16,383
        // (vertices 65,532..65,536). A naive per-triangle splitter puts triangle 1 of
        // quad #16,383 into partition 0 (reaching 65,535) and triangle 2 into partition 1,
        // breaking the quad's diagonal! Our quad-atomic splitter flushes BEFORE quad #16,383.
        let (verts, indices, tiles) = mk_unique_quad_mesh(16_384, 16_384);
        assert_eq!(verts.len(), 65_536);

        let plan =
            build_partitions(&verts, &indices, &tiles, ShareMode::Reindex, true, None, 0).unwrap();
        assert_eq!(plan.partitions.len(), 2);
        // Partition 0 stops cleanly at 16,383 quads (98,298 indices, 65,532 verts).
        assert_eq!(plan.partitions[0].indices, 0..(16_383 * 6));
        assert_eq!(plan.partitions[0].vertex_count, 65_532);
        assert_eq!(plan.partitions[1].indices, (16_383 * 6)..(16_384 * 6));
        assert_eq!(plan.partitions[1].base_vertex, 65_532);
        assert_eq!(plan.partitions[1].vertex_count, 4);

        let audit = audit_edges(&indices, &tiles, &plan);
        assert_eq!(audit.lost_quad_diagonals, 0);
        assert_eq!(audit.lost_edges, 0);
        assert_eq!(audit.gained_edges, 0);
    }

    #[test]
    fn multi_tile_packing_preserves_runs_draw_coalescing_vs_naive_per_tile_counterexample() {
        // 20 tiles x 400 quads. Adjacent quads share an edge (x = q+1), so each tile has
        // 1,600 raw vertices and 802 exact-deduped vertices.
        // With small limit = 10,000 verts:
        // - Reindex packs 6 tiles/partition (9,600 verts) -> 4 partitions instead of 20.
        // - TileDedup packs 12 + 8 tiles (9,624 + 6,416 verts) -> 2 partitions instead of 20!
        let (verts, indices, tiles) = mk_unique_quad_mesh(20 * 400, 400);

        let plan_re = build_partitions_with_limit(
            &verts,
            &indices,
            &tiles,
            ShareMode::Reindex,
            true,
            None,
            0,
            10_000,
        )
        .unwrap();
        assert_eq!(plan_re.partitions.len(), 4);
        assert_eq!(plan_re.split_tiles, 0);
        let mut draws_re = Vec::new();
        emit_draws(&plan_re.partitions, 0..indices.len() as u32, |r, bv| {
            draws_re.push((r, bv));
        });
        assert_eq!(draws_re.len(), 4);
        assert_eq!(
            draws_re.iter().map(|d| d.1).collect::<Vec<_>>(),
            vec![0, 9_600, 19_200, 28_800]
        );

        let plan_tile = build_partitions_with_limit(
            &verts,
            &indices,
            &tiles,
            ShareMode::TileDedup,
            true,
            None,
            0,
            10_000,
        )
        .unwrap();
        assert_eq!(plan_tile.partitions.len(), 2);
        assert_eq!(plan_tile.split_tiles, 0);

        // Simulate `runs()` accepting all 20 tiles -> 1 coalesced range `0..indices.len()`.
        let mut draws = Vec::new();
        emit_draws(&plan_tile.partitions, 0..indices.len() as u32, |r, bv| {
            draws.push((r, bv));
        });
        // Only 2 draws instead of 20 (10x fewer draws than naive per-tile base_vertex!).
        assert_eq!(draws.len(), 2);
        assert_eq!(draws[0].1, 0);
        assert_eq!(draws[1].1, 12 * 802);

        // Simulate partial visibility (tiles 1,2,3 visible inside partition 0 -> 1 single draw!).
        let run = tiles[1].start..tiles[3].end;
        let mut sub_draws = Vec::new();
        emit_draws(&plan_tile.partitions, run.clone(), |r, bv| {
            sub_draws.push((r, bv))
        });
        assert_eq!(sub_draws, vec![(run, 0)]);

        // Confirm zero cross-tile sharing in TileDedup mode even though tiles share base_vertex!
        let audit = audit_edges(&indices, &tiles, &plan_tile);
        assert_eq!(audit.cross_tile_shared_vertices, 0);
        assert_eq!(audit.lost_quad_diagonals, 0);
    }

    #[test]
    fn tile_dedup_isolates_identical_vertices_across_tiles_while_part_dedup_shares_them() {
        // Two tiles containing exact copies of the same quad.
        let mut verts = Vec::new();
        let mut indices = Vec::new();
        let mut tiles = Vec::new();
        for t in 0..2 {
            let start = indices.len() as u32;
            let base = verts.len() as u32;
            verts.push(mk_vert(0.0, 5.0, 0.0, 7.0));
            verts.push(mk_vert(1.0, 5.0, 0.0, 7.0));
            verts.push(mk_vert(1.0, 6.0, 0.0, 7.0));
            verts.push(mk_vert(0.0, 6.0, 0.0, 7.0));
            indices.extend_from_slice(&[base, base + 1, base + 2, base, base + 2, base + 3]);
            // Duplicate the same quad again inside the SAME tile.
            let base2 = verts.len() as u32;
            verts.push(mk_vert(0.0, 5.0, 0.0, 7.0));
            verts.push(mk_vert(1.0, 5.0, 0.0, 7.0));
            verts.push(mk_vert(1.0, 6.0, 0.0, 7.0));
            verts.push(mk_vert(0.0, 6.0, 0.0, 7.0));
            indices.extend_from_slice(&[base2, base2 + 1, base2 + 2, base2, base2 + 2, base2 + 3]);
            tiles.push(start..indices.len() as u32);
            let _ = t;
        }

        // TileDedup (D04-P): merges inside each tile (8 -> 4 per tile = 8 total),
        // ZERO cross-tile sharing, yet packs BOTH tiles into 1 base_vertex=0 partition!
        let p_tile =
            build_partitions(&verts, &indices, &tiles, ShareMode::TileDedup, true, None, 0)
                .unwrap();
        assert_eq!(p_tile.mesh_vertex_count, 8);
        assert_eq!(p_tile.partitions.len(), 1);
        assert_eq!(audit_edges(&indices, &tiles, &p_tile).cross_tile_shared_vertices, 0);

        // PartDedup (D04): merges across both tiles in the same partition (16 -> 4 total).
        let p_part =
            build_partitions(&verts, &indices, &tiles, ShareMode::PartDedup, true, None, 0)
                .unwrap();
        assert_eq!(p_part.mesh_vertex_count, 4);
        assert_eq!(p_part.partitions.len(), 1);
        assert_eq!(audit_edges(&indices, &tiles, &p_part).cross_tile_shared_vertices, 4);

        // Reindex (pure index-only): merges nothing (16 -> 16), 0 gained edges, 0 lost edges.
        let p_re =
            build_partitions(&verts, &indices, &tiles, ShareMode::Reindex, true, None, 0).unwrap();
        assert_eq!(p_re.mesh_vertex_count, 16);
        let a_re = audit_edges(&indices, &tiles, &p_re);
        assert_eq!(a_re.gained_edges, 0);
        assert_eq!(a_re.lost_edges, 0);
    }

    #[test]
    fn window_dedup_respects_corner_distance_and_keeps_original_shared_edges() {
        // 3 quads: quad 0 and quad 2 have identical geometry, quad 1 differs.
        // Distance between quad 0's corners and quad 2's corners is 12 corners.
        let mut verts = Vec::new();
        let mut indices = Vec::new();
        for f in [0u32, 1, 0] {
            let b = verts.len() as u32;
            let x = f as f32 * 10.0;
            verts.push(mk_vert(x, 2.0, 0.0, 1.0));
            verts.push(mk_vert(x + 1.0, 2.0, 0.0, 1.0));
            verts.push(mk_vert(x + 1.0, 3.0, 0.0, 1.0));
            verts.push(mk_vert(x, 3.0, 0.0, 1.0));
            indices.extend_from_slice(&[b, b + 1, b + 2, b, b + 2, b + 3]);
        }
        let tiles = vec![0..indices.len() as u32];

        // Window 6: quad 2 is 12 corners after quad 0 -> NOT merged (12 verts),
        // yet each quad's own diagonal stays intact!
        let p6 = build_partitions(
            &verts,
            &indices,
            &tiles,
            ShareMode::WindowDedup {
                window: 6,
                isolate_tiles: false,
            },
            true,
            None,
            0,
        )
        .unwrap();
        assert_eq!(p6.mesh_vertex_count, 12);
        assert_eq!(audit_edges(&indices, &tiles, &p6).lost_quad_diagonals, 0);

        // Window 12: quad 2 IS within 12 corners of quad 0 -> merged (8 verts)!
        let p12 = build_partitions(
            &verts,
            &indices,
            &tiles,
            ShareMode::WindowDedup {
                window: 12,
                isolate_tiles: false,
            },
            true,
            None,
            0,
        )
        .unwrap();
        assert_eq!(p12.mesh_vertex_count, 8);
        assert_eq!(audit_edges(&indices, &tiles, &p12).lost_quad_diagonals, 0);
    }

    #[test]
    fn tree_tail_preserved_verbatim_and_index_into_tail_rejected() {
        let (mut verts, indices, tiles) = mk_unique_quad_mesh(4, 4);
        let tail_start = verts.len() as u32;
        // Append 3 instanced tree stem records after ground vertices.
        for t in 0..3 {
            verts.push(mk_vert(100.0 + t as f32, 0.0, -50.0, 2.0));
        }

        let plan = build_partitions(
            &verts,
            &indices,
            &tiles,
            ShareMode::Reindex,
            true,
            Some(tail_start),
            tail_start,
        )
        .unwrap();
        assert_eq!(plan.glass_start, plan.mesh_vertex_count);
        assert_eq!(plan.source.len(), plan.mesh_vertex_count as usize + 3);

        // Counterexample: an index referencing a tree-tail vertex must be rejected!
        let mut bad_ix = indices.clone();
        bad_ix[2] = tail_start;
        assert!(build_partitions(
            &verts,
            &bad_ix,
            &tiles,
            ShareMode::Reindex,
            true,
            Some(tail_start),
            tail_start,
        )
        .is_err());
    }

    #[test]
    fn deliberate_fault_injection_is_caught_by_verifier() {
        let (verts, indices, tiles) = mk_unique_quad_mesh(8, 4);
        let plan = build_partitions_with_limit(
            &verts,
            &indices,
            &tiles,
            ShareMode::Reindex,
            true,
            None,
            0,
            16,
        )
        .unwrap();
        assert_eq!(plan.partitions.len(), 2);

        // 1. Inject 0xFFFF Metal primitive restart sentinel.
        let mut f1 = plan.clone();
        f1.indices[0] = PRIMITIVE_RESTART_U16;
        assert_eq!(
            verify_plan(&verts, &indices, None, &f1),
            Err(VerifyError::PrimitiveRestartSentinel { corner: 0 })
        );

        // 2. Inject negative base_vertex.
        let mut f2 = plan.clone();
        f2.partitions[1].base_vertex = -1;
        assert_eq!(
            verify_plan(&verts, &indices, None, &f2),
            Err(VerifyError::NegativeBaseVertex {
                part: 1,
                base_vertex: -1
            })
        );

        // 3. Inject winding flip (swap corners 1 and 2).
        let mut f3 = plan.clone();
        f3.indices.swap(1, 2);
        assert_eq!(
            verify_plan(&verts, &indices, None, &f3),
            Err(VerifyError::CornerMismatch {
                triangle: 0,
                kind: CornerDiff::Winding
            })
        );

        // 4. Inject first-corner rotation (breaks flat interpolation!).
        let mut f4 = plan.clone();
        let tri = [f4.indices[0], f4.indices[1], f4.indices[2]];
        f4.indices[0] = tri[1];
        f4.indices[1] = tri[2];
        f4.indices[2] = tri[0];
        assert_eq!(
            verify_plan(&verts, &indices, None, &f4),
            Err(VerifyError::CornerMismatch {
                triangle: 0,
                kind: CornerDiff::RotatedFirstCorner
            })
        );

        // 5. Inject base_vertex shift causing out-of-bounds vertex lookup.
        let mut f5 = plan.clone();
        f5.partitions[1].base_vertex = 1000;
        assert!(matches!(
            verify_plan(&verts, &indices, None, &f5),
            Err(VerifyError::VertexOutOfBounds { .. })
        ));

        // 6. Inject partition gap.
        let mut f6 = plan.clone();
        f6.partitions[1].indices.start += 3;
        assert!(matches!(
            verify_plan(&verts, &indices, None, &f6),
            Err(VerifyError::BadPartitionCoverage { part: 1, .. })
        ));

        // 7. Dynamic-world mutation: modify 1 vertex bit -> stale plan MUST be rejected!
        let mut mutated = verts.clone();
        mutated[12][0] ^= 1;
        assert!(!is_plan_valid_for(&plan, &mutated, &indices, None));
        assert!(matches!(
            verify_plan(&mutated, &indices, None, &plan),
            Err(VerifyError::StampMismatch { .. })
        ));
    }

    #[test]
    fn overlapping_or_unaligned_tiles_rejected_for_clean_fallback() {
        let (verts, indices, _) = mk_unique_quad_mesh(4, 4);
        // Overlapping tile ranges.
        assert!(build_partitions(
            &verts,
            &indices,
            &[0..12, 6..24],
            ShareMode::Reindex,
            true,
            None,
            0,
        )
        .is_err());
        // Non-triangle-aligned tile boundary.
        assert!(build_partitions(
            &verts,
            &indices,
            &[0..5, 5..24],
            ShareMode::Reindex,
            true,
            None,
            0,
        )
        .is_err());
    }
}
