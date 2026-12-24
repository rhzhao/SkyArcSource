//! J05-01 CPU-only feasibility experiment. Never installed in a renderer.
//! A source must be an actual opaque, depth-writing triangle, after all
//! selection/LOD gates, in the stamped snapshot. A heightfield, inset guess
//! or simulated glass target does not by itself certify a source.
use super::math::{Layout, Query};

const W: usize = 160;
const H: usize = 112;
const TRIANGLES: usize = 320;
const TESTS: usize = 2 * W * H;
type Rect = [i64; 4]; // inclusive outer bounds in main pixels
type Stamp = [u32; 4];

#[derive(Clone, Copy)]
pub struct Face {
    pub p: [[f32; 3]; 3],
    pub stamp: Stamp,
    pub generation: u64,
    pub submitted_opaque: bool,
    // None is reserved for original selected terrain. For a facade face
    // pass its constant material, never the class of another triangle.
    pub material: Option<u8>,
}
pub struct Slot<'a> {
    pub stamp: Stamp,
    pub page_generation: u64,
    pub query: Query,
    pub faces: &'a [Face],
}
pub struct Markers {
    pub proposals: Vec<bool>,
    pub triangles: usize,
    pub cell_tests: usize,
    pub terrain_cells: usize,
    pub facade_cells: usize,
    pub exhausted: bool,
}

// Bounds on the orientation over *all* uncertain vertex positions and
// every point inside the inflated cell. Inputs are integral pixels,
// bounded by 2^24 + padding. Products (<2^51) and differences fit i64.
fn spans(a: Rect, b: Rect, p: Rect) -> (i64, i64) {
    fn diff(a: Rect, b: Rect, i: usize) -> [i64; 2] {
        [a[i] - b[i + 2], a[i + 2] - b[i]]
    }
    fn product([x, y]: [i64; 2], [u, v]: [i64; 2]) -> (i64, i64) {
        let values = [x * u, x * v, y * u, y * v];
        (*values.iter().min().unwrap(), *values.iter().max().unwrap())
    }
    let x = product(diff(b, a, 0), diff(p, a, 1));
    let y = product(diff(b, a, 1), diff(p, a, 0));
    (x.0 - y.1, x.1 - y.0)
}
fn interior(v: [Rect; 3], p: Rect) -> bool {
    let mut ccw = true;
    let mut cw = true;
    for i in 0..3 {
        let (lo, hi) = spans(v[i], v[(i + 1) % 3], p);
        ccw &= lo > 0;
        cw &= hi < 0;
        if !ccw && !cw {
            return false;
        }
    }
    true
}
fn footprint(layout: &Layout, vp: &[f32; 16], origin: &[f32; 4], q: Query) -> Option<(Rect, f32)> {
    let [x, y, r, s, _, _, level, depth] = layout.project(vp, origin, q);
    if level == 0 {
        return None;
    }
    // Use the entire projected tile envelope. Extra cells only veto.
    let rect = [x, y, r + 1, s + 1].map(|i| i64::from(i << level));
    Some((rect, f32::from_bits(depth)))
}
// Optional CPU reference only. Intersect the original triangle's half
// planes with the screen, never clamp the vertices. For positive w and
// no near-plane crossing this is the same set as clipping the polygon.
// No intersections or rounded replacement vertices need to be generated.
// Bound uncertainty *before* division and expand in signed pixel space.
fn source_box(layout: &Layout, vp: &[f32; 16], origin: &[f32; 4], p: [f32; 3]) -> Option<Rect> {
    if !vp.iter().chain(origin).chain(&p).all(|v| v.abs() < 65536.) {
        return None;
    }
    let m = vp.map(f64::from);
    let o = origin.map(f64::from);
    let p = p.map(f64::from);
    let interval = |r: usize| {
        let mut c = m[12 + r];
        let mut sum = c.abs();
        for i in 0..3 {
            c += m[4 * i + r] * (p[i] - o[i]);
            sum += m[4 * i + r].abs() * (p[i].abs() + o[i].abs());
        }
        let e = sum * (32. * f64::from(f32::EPSILON)) + 1e-12;
        [c - e, c + e]
    };
    let [w0, w1] = interval(3);
    let [z0, z1] = interval(2);
    if w0 <= 1e-4 || z0 <= 0. || z1 >= w0 {
        return None;
    }
    let mut bounds = [0; 4];
    for axis in 0..2 {
        let [a, b] = interval(axis);
        let (lo, hi) = if axis == 0 { (a, b) } else { (-b, -a) };
        let half = f64::from(layout.size[axis]) * 0.5;
        let x0 = (1. + (lo / w0).min(lo / w1)) * half;
        let x1 = (1. + (hi / w0).max(hi / w1)) * half;
        if !(x0 <= x1 && x0.abs() <= 16777216. && x1.abs() <= 16777216.) {
            return None;
        }
        bounds[axis] = x0.floor() as i64 - 2;
        bounds[axis + 2] = x1.ceil() as i64 + 2;
    }
    Some(bounds)
}

fn viewport(r: Rect, [w, h]: [u32; 2]) -> Option<Rect> {
    let clipped = [
        r[0].max(0),
        r[1].max(0),
        r[2].min(w.into()),
        r[3].min(h.into()),
    ];
    (clipped[0] < clipped[2] && clipped[1] < clipped[3]).then_some(clipped)
}

fn cells(rect: Rect, [w, h]: [u32; 2]) -> [usize; 4] {
    let col = |x: i64| ((x as usize) * W / w as usize).min(W - 1);
    let row = |y: i64| ((y as usize) * H / h as usize).min(H - 1);
    [col(rect[0]), row(rect[1]), col(rect[2]), row(rect[3])]
}
fn inflated(x: usize, y: usize, [w, h]: [u32; 2]) -> Rect {
    let (w, h) = (w as usize, h as usize);
    [
        (x * w / W) as i64 - 2,
        (y * h / H) as i64 - 2,
        ((x + 1) * w).div_ceil(W) as i64 + 2,
        ((y + 1) * h).div_ceil(H) as i64 + 2,
    ]
}
fn hidden(grid: &[f32], rect: [usize; 4], near: f32) -> bool {
    let [x, y, r, s] = rect;
    (y..=s).all(|j| {
        (x..=r).all(|i| {
            let z = grid[j * W + i];
            z > near + (z / 32768.).max(1e-7)
        })
    })
}

// Infinite reverse Z has a constant positive clip numerator. The minimum
// reciprocal depth on the triangle is attained at a vertex. Take the
// maximum absolute-product error across the entire triangle for w.
fn lower_z(vp: &[f32; 16], origin: &[f32; 4], face: &Face) -> Option<f32> {
    let mut w = f64::NEG_INFINITY;
    let mut magnitude = f64::from(vp[15]).abs();
    for i in 0..3 {
        let scale = face.p.iter().map(|p| p[i].abs()).fold(0., f32::max);
        magnitude +=
            f64::from(vp[4 * i + 3]).abs() * (f64::from(scale) + f64::from(origin[i]).abs());
    }
    for p in face.p {
        let mut denom = f64::from(vp[15]);
        for i in 0..3 {
            denom += f64::from(vp[4 * i + 3]) * (f64::from(p[i]) - f64::from(origin[i]));
        }
        w = w.max(denom);
    }
    let eps = 32. * f64::from(f32::EPSILON);
    let z = ((f64::from(vp[14]) * (1. - eps) - 1e-12) / (w + eps * magnitude + 1e-12)) as f32;
    (z > 0. && z < 1.).then(|| z.next_down())
}

pub fn observe(
    layout: &Layout,
    vp: [f32; 16],
    origin: [f32; 4],
    stamp: Stamp,
    terrain_generation: u64,
    terrain: &[Face],
    slots: &[Slot<'_>],
) -> Option<Markers> {
    observe_inner(
        layout,
        vp,
        origin,
        stamp,
        terrain_generation,
        terrain,
        slots,
        false,
    )
}

pub fn observe_clipped(
    layout: &Layout,
    vp: [f32; 16],
    origin: [f32; 4],
    stamp: Stamp,
    terrain_generation: u64,
    terrain: &[Face],
    slots: &[Slot<'_>],
) -> Option<Markers> {
    observe_inner(
        layout,
        vp,
        origin,
        stamp,
        terrain_generation,
        terrain,
        slots,
        true,
    )
}

#[allow(clippy::too_many_arguments)]
fn observe_inner(
    layout: &Layout,
    vp: [f32; 16],
    origin: [f32; 4],
    stamp: Stamp,
    terrain_generation: u64,
    terrain: &[Face],
    slots: &[Slot<'_>],
    clip_sources: bool,
) -> Option<Markers> {
    if stamp.contains(&0)
        || terrain_generation == 0
        || slots.is_empty()
        || slots.len() > super::math::MAX_QUERIES
        || origin[3] != 0.
        || [vp[2], vp[6], vp[10]] != [0.; 3]
        || !(0.01..=16.).contains(&vp[14])
        || !vp.iter().chain(&origin).all(|v| v.is_finite())
    {
        return None;
    }
    let mut grid = vec![0_f32; W * H];
    let mut marks = Markers {
        proposals: Vec::with_capacity(slots.len()),
        triangles: 0,
        cell_tests: 0,
        terrain_cells: 0,
        facade_cells: 0,
        exhausted: false,
    };
    let insert = |faces: &[Face],
                  generation: u64,
                  bounds: Option<[f32; 6]>,
                  grid: &mut [f32],
                  marks: &mut Markers|
     -> Option<()> {
        'face: for f in faces {
            if f.stamp != stamp || f.generation != generation {
                return None;
            }
            if !f.submitted_opaque {
                continue;
            }
            if let Some(b) = bounds {
                if !matches!(f.material, Some(33..=35 | 38..=45 | 60 | 64))
                    || f.p
                        .iter()
                        .any(|p| (0..3).any(|i| !(b[i] <= p[i] && p[i] <= b[i + 3])))
                {
                    continue;
                }
            } else if f.material.is_some() {
                continue;
            }
            if marks.triangles >= TRIANGLES || marks.cell_tests >= TESTS {
                marks.exhausted = true;
                break;
            }
            marks.triangles += 1;
            let mut v = [[0; 4]; 3];
            for (i, [x, y, z]) in f.p.into_iter().enumerate() {
                let q = Query {
                    bounds: [x, y, z, x, y, z],
                    opaque_static: true,
                    generation,
                };
                let projected = if clip_sources {
                    source_box(layout, &vp, &origin, [x, y, z])
                } else {
                    footprint(layout, &vp, &origin, q).map(|(rect, _)| rect)
                };
                let Some(rect) = projected else {
                    continue 'face;
                };
                v[i] = rect;
            }
            let Some(depth) = lower_z(&vp, &origin, f) else {
                continue;
            };
            let outer = std::array::from_fn(|i| {
                if i < 2 {
                    v.iter().map(|r| r[i]).min().unwrap()
                } else {
                    v.iter().map(|r| r[i]).max().unwrap()
                }
            });
            let Some(scan) = viewport(outer, layout.size) else {
                continue;
            };
            let [x, y, r, s] = cells(scan, layout.size);
            for j in y..=s {
                for i in x..=r {
                    if marks.cell_tests >= TESTS {
                        marks.exhausted = true;
                        break 'face;
                    }
                    marks.cell_tests += 1;
                    let cell = &mut grid[j * W + i];
                    let area = inflated(i, j, layout.size);
                    // A full inflated cell must lie inside every viewport
                    // plane as well as inside the original triangle.
                    if clip_sources && viewport(area, layout.size) != Some(area) {
                        continue;
                    }
                    if *cell < depth && interior(v, area) {
                        *cell = depth;
                        if bounds.is_some() {
                            marks.facade_cells += 1;
                        } else {
                            marks.terrain_cells += 1;
                        }
                    }
                }
            }
        }
        Some(())
    };
    insert(terrain, terrain_generation, None, &mut grid, &mut marks)?;
    // Original slot order, with all sources from prior unmarked slots only.
    // Both groups are read-only. No sorting, history or draw path.
    for slot in slots {
        if slot.stamp != stamp
            || slot.page_generation == 0
            || slot.query.generation != slot.page_generation
        {
            return None;
        }
        let hit = footprint(layout, &vp, &origin, slot.query)
            .is_some_and(|(r, near)| hidden(&grid, cells(r, layout.size), near));
        marks.proposals.push(hit);
        if !hit && slot.query.opaque_static {
            insert(
                slot.faces,
                slot.page_generation,
                Some(slot.query.bounds),
                &mut grid,
                &mut marks,
            )?;
        }
    }
    Some(marks)
}
