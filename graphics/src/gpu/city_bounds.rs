//! Ends a software city ray once no later cell can hold a hit. Dev renderer.
//!
//! `city_query` walks up to 27 cells of 64 m. For every start area (12 x 12
//! cells) and walk quadrant this table holds two heights that cover all cells
//! such a walk can reach:
//! - top: highest roof + 0.05 m. If the rest of the ray stays above it, every
//!   later cell fails the height test that the walk makes anyway.
//! - base: lowest underside - 1 m. A falling ray below it has left every box
//!   behind, in a cell that listed it. This needs every box to be listed at
//!   least 1 m beyond its walls. `gap` looks at the lists themselves, cell by
//!   cell. One gap anywhere and the whole table holds roofs only.
//! Rays, order of cells and boxes, box test and distances are the original.
//!
//! Life cycle. The table belongs to one grid and travels in the same buffer, in
//! .xy of the last 128 x 128 records (.zw is the paving mask). `rewrite` runs
//! once per grid upload, never per frame, and uses no heap. It clears the old
//! table first, so a grid that is used again cannot keep stale heights. The
//! buffer has no COPY_DST: a changed city means a new grid, a new table and a
//! new buffer. Code that ever updates cells in place must write zeros here in
//! the same submission before it does, and the new table afterwards. `reserve`
//! is for the first table of a grid only. If in-place edits are added,
//! recheck the eight neighbours for gaps, rebuild all entries that could
//! reach an edited cell (26 moves), and refresh the whole table if the
//! grid changes between gap-free and roofs-only.
//!
//! Only use reserved space in a newly created grid. A future producer that
//! populates .xy keeps those values and gets the original shader for that
//! renderer. A malformed box or header also disables the optimization.
use std::{borrow::Cow, sync::OnceLock};
#[cfg(all(feature = "dev", target_os = "macos", not(any(feature = "apple-native", feature = "survey143"))))]
#[path = "e1_upload.rs"]
mod e1_upload;
#[cfg(all(feature = "dev", target_os = "macos", not(any(feature = "apple-native", feature = "survey143"))))]
pub(super) use e1_upload::prepare_e1;

/// Mac Dev only. SKY_CITY_BOUNDS=0 restores the original walk.
const DEFAULT: bool = true;

const SIDE: usize = 768;
const AREA: usize = 12;
const AREAS: usize = SIDE / AREA;
const TAIL: usize = 4 * AREAS * AREAS;
/// Cell changes after the first of the 27 cells.
const MOVES: usize = 26;
const NONE: f32 = 1e9;
/// Largest height or position in metres that the bounds accept.
const LIMIT: f32 = 100_000.;
const OFF_LINE: &str = "const CITY_BOUNDS:bool=false;\n";
const ON_LINE: &str = "const CITY_BOUNDS:bool=true;\n";

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
enum Mode {
    /// The compiler drops the added shader code. The grid is not touched.
    Off,
    On,
    /// Null control: shader code on, table empty.
    #[cfg(test)]
    Empty,
    /// Faults, test builds only: roofs 40 m too low, undersides 40 m too high,
    /// every walk ends at once.
    #[cfg(test)]
    Low,
    #[cfg(test)]
    High,
    #[cfg(test)]
    Miss,
}

/// None: not a valid value.
fn parse(value: Option<&str>, faults: bool) -> Option<Mode> {
    #[cfg(not(test))]
    let _ = faults;
    Some(match value {
        None if DEFAULT => Mode::On,
        None | Some("0") => Mode::Off,
        Some("1") => Mode::On,
        #[cfg(test)]
        Some("empty") if faults => Mode::Empty,
        #[cfg(test)]
        Some("low") if faults => Mode::Low,
        #[cfg(test)]
        Some("high") if faults => Mode::High,
        #[cfg(test)]
        Some("miss") if faults => Mode::Miss,
        Some(_) => return None,
    })
}
/// Only the requested policy is shared. Grid validation is per renderer.
fn mode() -> Mode {
    static MODE: OnceLock<Mode> = OnceLock::new();
    *MODE.get_or_init(|| {
        if !cfg!(target_os = "macos") {
            return Mode::Off;
        }
        let value = std::env::var_os("SKY_CITY_BOUNDS").map(|v| v.to_string_lossy().into_owned());
        parse(value.as_deref(), cfg!(test)).unwrap_or_else(|| {
            eprintln!("SKY_CITY_BOUNDS={value:?} is not 0 or 1, city bounds stay off");
            Mode::Off
        })
    })
}

/// The two channels are spare only in the built-in layouts. Check the actual
/// source *before* modifying the grid. A custom reader (including an indirect
/// or differently spaced index) must see the unchanged records. Keep this at
/// upload time, never on the frame path.
fn can_enable(scene: &str) -> bool {
    // Pin the public Arc07 WGSL source. Counting tokens alone would miss a
    // new read paired with removal of a comment. Recheck both readers and
    // pages before changing these revision tags. This runs once at upload.
    const PLAIN: u64 = 0x82c11e381e3e5062;
    #[cfg(any())]
    const PAINT: u64 = 0x24ae9f78a5221c38;
    let revision = scene.bytes().fold(0xcbf2_9ce4_8422_2325_u64, |h, b| {
        (h ^ u64::from(b)).wrapping_mul(0x0000_0100_0000_01b3)
    });
    match revision {
        PLAIN => scene == super::SCENE,
        #[cfg(any())]
        PAINT => true,
        _ => false,
    }
}

#[cfg(test)]
fn enable(scene: Cow<'static, str>) -> Cow<'static, str> {
    if can_enable(&scene) {
        scene.replacen(OFF_LINE, ON_LINE, 1).into()
    } else {
        scene
    }
}

pub(super) struct Prepared {
    records: Vec<[f32; 4]>,
    #[cfg(test)]
    active: bool,
}

impl Prepared {
    #[cfg(all(feature = "dev", target_os = "macos", not(any(feature = "apple-native", feature = "survey143"))))]
    pub(super) fn f261_records(&mut self) -> &mut [[f32;4]] { &mut self.records }

    pub(super) fn records(&self) -> &[[f32; 4]] {
        &self.records
    }

    fn new(
        mut records: Vec<[f32; 4]>,
        scene: Cow<'static, str>,
        requested: Mode,
    ) -> (Self, Cow<'static, str>) {
        let active = if requested == Mode::Off {
            false
        } else if !can_enable(&scene) {
            eprintln!("city bounds: unrecognized shader, keeping original grid and walk");
            false
        } else {
            match reserve(&mut records, requested) {
                Ok(()) => true,
                Err(why) => {
                    eprintln!("city bounds: {why}, original walk");
                    false
                }
            }
        };
        let scene = if active {
            scene.replacen(OFF_LINE, ON_LINE, 1).into()
        } else {
            scene
        };
        (Self { records, #[cfg(test)] active }, scene)
    }
}

/// One decision for both shader modules and their shared buffer.
pub(super) fn prepare(
    grid: Vec<[f32; 4]>,
    scene: Cow<'static, str>,
) -> (Prepared, Cow<'static, str>) {
    Prepared::new(grid, scene, mode())
}

fn reserve(grid: &mut [[f32; 4]], mode: Mode) -> Result<(), &'static str> {
    if grid.len() < SIDE * SIDE + TAIL || grid.len() >= 1 << 24 {
        return Err("unsupported grid length");
    }
    if grid[grid.len() - TAIL..]
        .iter()
        .any(|r| r[0].to_bits() != 0 || r[1].to_bits() != 0)
    {
        return Err("grid tail already in use");
    }
    let clock = std::time::Instant::now();
    let gaps = rewrite(grid, mode)?;
    eprintln!(
        "city bounds: {mode:?}, {} records, {gaps} cells with a gap, {:.2} ms",
        grid.len(),
        clock.elapsed().as_secs_f64() * 1e3
    );
    Ok(())
}

/// Replaces the table by that of the current boxes. After an error it is empty.
/// Returns the number of cells with a gap. More than zero: roofs only.
fn rewrite(grid: &mut [[f32; 4]], mode: Mode) -> Result<usize, &'static str> {
    let cut = grid
        .len()
        .checked_sub(TAIL)
        .filter(|&n| n >= SIDE * SIDE)
        .ok_or("grid is too short")?;
    let (city, tail) = grid.split_at_mut(cut);
    for v in &mut *tail {
        [v[0], v[1]] = [0.; 2];
    }

    // Highest roof and lowest underside of each area.
    let mut own = [[-NONE, NONE]; AREAS * AREAS];
    for i in 0..SIDE * SIDE {
        if let Some([top, base]) = check(city, i)? {
            let area = &mut own[i / SIDE / AREA * AREAS + i % SIDE / AREA];
            *area = [area[0].max(top), area[1].min(base)];
        }
    }
    let gaps = (0..SIDE * SIDE).filter(|&i| gap(city, i)).count();
    #[cfg(test)]
    if mode == Mode::Empty {
        return Ok(gaps);
    }
    for (i, slot) in tail.iter_mut().enumerate() {
        [slot[0], slot[1]] = entry(&own, i, mode, gaps == 0);
    }
    Ok(gaps)
}

/// The two heights of table slot `i`. `listed`: no cell of the grid has a gap.
fn entry(own: &[[f32; 2]; AREAS * AREAS], i: usize, mode: Mode, listed: bool) -> [f32; 2] {
    let (area, quadrant) = (i / 4, i % 4);
    let [top, base] = reach(own, area % AREAS, area / AREAS, quadrant);
    // No box in reach ends the walk at once. Always top > base, equal zeros
    // mean "no table" to the shader.
    let (top, base) = if base == NONE {
        (-NONE, -2. * NONE)
    } else if listed {
        (top + 0.05, base - 1.)
    } else {
        (top + 0.05, -2. * NONE)
    };
    match mode {
        #[cfg(test)]
        Mode::Low => [(top - 40.).max(-NONE), -2. * NONE],
        #[cfg(test)]
        Mode::High => [NONE, (base + 40.).max(-2. * NONE)],
        #[cfg(test)]
        Mode::Miss => [-NONE, -2. * NONE],
        _ => [top, base],
    }
}

/// Records of the boxes of one cell, three each. The cell has passed `check`.
fn boxes(city: &[[f32; 4]], i: usize) -> std::slice::ChunksExact<'_, [f32; 4]> {
    let (first, count) = (city[i][0] as usize, city[i][1] as usize);
    let list = if count == 0 { &[][..] } else { &city[first..first + 3 * count] };
    list.chunks_exact(3)
}

/// Is a box of cell `i` missing from a neighbour that needs it? A box is needed
/// in all cells within 1 m of its footprint: under 2 cm for rounding, 0.5 m for
/// the axes that `check` lets pass, the rest is spare. Those cells form a
/// rectangle. If each of them that lists the box finds it in its neighbours
/// inside the rectangle, all of them list it. So the answer depends on the cell
/// and the eight around it only, and after a change just those need a new look.
fn gap(city: &[[f32; 4]], i: usize) -> bool {
    let half = SIDE as i64 / 2;
    let bin = |v: f64| ((v / 64.).floor() as i64 + half).clamp(0, 2 * half - 1);
    let (x, z) = ((i % SIDE) as i64, (i / SIDE) as i64);
    boxes(city, i).any(|b| {
        let ([cx, _, cz, u], [w, _, d, v]) = (b[0].map(f64::from), b[1].map(f64::from));
        let ex = u.abs() * w + v.abs() * d + 1.;
        let ez = v.abs() * w + u.abs() * d + 1.;
        let (cols, rows) = (bin(cx - ex)..=bin(cx + ex), bin(cz - ez)..=bin(cz + ez));
        let listed = |x: i64, z: i64| {
            boxes(city, z as usize * SIDE + x as usize).any(|o| o[0] == b[0] && o[1] == b[1])
        };
        // Listed outside of the rectangle, as the wider padding does. The way
        // in must be one step, or this cell would hang on a distant one.
        let (nx, nz) = (x.clamp(*cols.start(), *cols.end()), z.clamp(*rows.start(), *rows.end()));
        if (nx, nz) != (x, z) {
            return (nx - x).abs() > 1 || (nz - z).abs() > 1 || !listed(nx, nz);
        }
        [(x - 1, z), (x + 1, z), (x, z - 1), (x, z + 1)]
            .into_iter()
            .any(|(x, z)| cols.contains(&x) && rows.contains(&z) && !listed(x, z))
    })
}

/// Header height and lowest underside of one cell, None without boxes. Refuses
/// what the two bounds take for granted.
fn check(city: &[[f32; 4]], i: usize) -> Result<Option<[f32; 2]>, &'static str> {
    let [first, count, top, _] = city[i];
    if !(first >= 0.
        && first.fract() == 0.
        && first < (1u32 << 24) as f32
        && count >= 0.
        && count.is_finite()
        && top.abs() <= LIMIT)
    {
        return Err("a cell header is not valid");
    }
    // lamp_irradiance reads one record per lamp after the three per box.
    // The producer stores an exact multiple of 1/256. Reject other fractions
    // rather than rounding them differently from a particular GPU.
    if count == 0. {
        return Ok(None);
    }
    let lamps = count.fract() * 256.;
    if lamps.fract() != 0. {
        return Err("a lamp count is not valid");
    }
    let (first, count) = (first as usize, count as usize);
    if first < SIDE * SIDE
        || count
            .checked_mul(3)
            .and_then(|n| n.checked_add(first))
            .and_then(|n| n.checked_add(lamps as usize))
            .is_none_or(|end| end > city.len())
    {
        return Err("a cell points outside the records");
    }
    if count == 0 {
        return Ok(None);
    }
    let mut base = NONE;
    for record in boxes(city, i) {
        let [roof, under] = heights(record)?;
        if roof > top {
            return Err("a roof is above its cell header");
        }
        base = base.min(under);
    }
    // The header, not the roof: it is what the shader compares.
    Ok(Some([top, base]))
}

/// Roof and underside of one box, if it is one that the bounds can trust.
fn heights(record: &[[f32; 4]]) -> Result<[f32; 2], &'static str> {
    let ([x, y, z, u], [w, h, d, v]) = (record[0], record[1]);
    if ![x, y, z, u, w, h, d, v, y - h, y + h]
        .iter()
        .all(|f| f.abs() <= LIMIT)
        || w < 0.
        || h < 0.
        || d < 0.
    {
        return Err("a box is not valid");
    }
    // Boxes are listed by |axis| * extent. A short axis would list too few.
    // The intersection projects on the two axes, whereas binning
    // multiplies by them. Bound the extra reach of non-unit axes in
    // metres, reserving >=1 m plus rounding margin at the grid edge.
    let len2 = u * u + v * v;
    if (len2 - 1.).abs() >= 1e-3 || (1. / len2 - 1.).abs() * (w + d) > 0.5 {
        return Err("a box axis is not of unit length");
    }
    Ok([y + h, y - h])
}

/// Joins all areas that a walk of 26 cell changes can enter from (x, z).
fn reach(own: &[[f32; 2]; AREAS * AREAS], x: usize, z: usize, quadrant: usize) -> [f32; 2] {
    // Fewest changes from anywhere in an area to one `n` areas further on.
    let moves = |n: usize| (n * AREA).saturating_sub(AREA - 1);
    let ahead = |a: usize, n: usize, up: bool| {
        if up {
            Some(a + n).filter(|&b| b < AREAS)
        } else {
            a.checked_sub(n)
        }
    };
    let mut out = [-NONE, NONE];
    for dz in (0..AREAS).take_while(|&n| moves(n) <= MOVES) {
        let Some(v) = ahead(z, dz, quadrant & 2 != 0) else {
            break;
        };
        for dx in (0..AREAS).take_while(|&n| moves(n) + moves(dz) <= MOVES) {
            let Some(u) = ahead(x, dx, quadrant & 1 != 0) else {
                break;
            };
            let area = own[v * AREAS + u];
            out = [out[0].max(area[0]), out[1].min(area[1])];
        }
    }
    out
}

#[cfg(all(test, not(feature = "survey143")))]
#[path = "city_bounds_tests.rs"]
mod tests;
