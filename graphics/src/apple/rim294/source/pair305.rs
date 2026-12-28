//! A1 bake only. The old, source-ordered Rim remains the complete near list.
//! Certify only intact window pairs over one convex, static, long-range wall.
//! Unproven faces, odd triangles and partial trims stay at the old reach.
use super::*;
use glam::DVec3;

const BIN: f64 = 16.;
const GAP: f64 = 0.30;
const EDGE: f64 = 0.001;
const BUDGET: usize = 4_000_000;

type Quad = [DVec3; 4];
type Cell = (i32, i32);

#[derive(Clone, Copy)]
struct Face {
    p: Quad,
    normal: DVec3,
}

fn corners(m: &Mesh, j: usize, wall: bool) -> Option<(f32, Quad)> {
    let a = m.indices.get(j..j + 6)?;
    let ids = if a[0] == a[3] && a[2] == a[4] && a[1] != a[5] {
        [a[0], a[1], a[2], a[5]]
    } else if wall && a[1] == a[3] && a[2] == a[5] && a[0] != a[4] {
        [a[0], a[1], a[4], a[2]]
    } else {
        return None;
    };
    let k = m.vertices.get(ids[0] as usize)?.paint[3];
    if !k.is_finite()
        || !ids.iter().all(|&id| {
            m.vertices
                .get(id as usize)
                .is_some_and(|v| v.paint[3] == k && v.part == 3.5 && finite(Vec3::from(v.p)))
        })
    {
        return None;
    }
    Some((
        k,
        ids.map(|id| Vec3::from(m.vertices[id as usize].p).as_dvec3()),
    ))
}

impl Face {
    fn new(p: Quad) -> Option<Self> {
        let a = (p[1] - p[0]).cross(p[2] - p[0]);
        let b = (p[2] - p[0]).cross(p[3] - p[0]);
        if a.length() < 0.01 || b.length() < 0.01 {
            return None;
        }
        let normal = a.try_normalize()?;
        if normal.y.abs() > 0.35
            || normal.dot(b.try_normalize()?) < 0.999
            || normal.dot(p[3] - p[0]).abs() > EDGE
        {
            return None;
        }
        let f = Self { p, normal };
        for j in 0..4 {
            let n = f.inward(j)?;
            for a in [2, 3] {
                if n.dot(p[(j + a) % 4] - p[j]) <= EDGE {
                    return None;
                }
            }
        }
        Some(f)
    }

    fn inward(&self, j: usize) -> Option<DVec3> {
        self.normal
            .cross(self.p[(j + 1) % 4] - self.p[j])
            .try_normalize()
    }

    // Orthogonal projection into the supporting plane. All four corners must
    // lie strictly inside all four edges. Projected convexity then covers
    // the whole source pair, including either diagonal. Keep the wall behind
    // the pane even at the allowed 1 mm nonplanarity of the fourth corner.
    fn covers(&self, q: &Quad) -> bool {
        if q.iter()
            .any(|&v| !(0.002..=GAP).contains(&self.normal.dot(v - self.p[0])))
        {
            return false;
        }
        (0..4).all(|j| {
            self.inward(j)
                .is_some_and(|n| q.iter().all(|&v| n.dot(v - self.p[j]) > EDGE))
        })
    }
}

// Require an independently drawable, facade-sized surface. The sphere
// containment test makes shared visibility conservative at cell seams:
// every point of the approved pair lies in the support tile's sphere too.
struct Wall {
    face: Face,
    center: DVec3,
    radius: f64,
}
impl Wall {
    fn covers(&self, q: &Quad) -> bool {
        q.iter()
            .all(|p| p.distance(self.center) + 0.025 <= self.radius)
            && self.face.covers(q)
    }
}
fn intact(q: &Quad) -> bool {
    let a = (q[1] - q[0]).cross(q[2] - q[0]);
    let b = (q[2] - q[0]).cross(q[3] - q[0]);
    a.length_squared() > 1e-10 && b.length_squared() > 1e-10 && a.dot(b) > 0.
}

fn cell(v: DVec3) -> Cell {
    ((v.x / BIN).floor() as i32, (v.z / BIN).floor() as i32)
}

fn cells(q: &Quad, pad: f64) -> Option<impl Iterator<Item = Cell>> {
    let lo = q.iter().copied().reduce(DVec3::min)? - DVec3::splat(pad);
    let hi = q.iter().copied().reduce(DVec3::max)? + DVec3::splat(pad);
    let ((x, z), (u, v)) = (cell(lo), cell(hi));
    if u - x > 16 || v - z > 16 {
        return None;
    }
    Some((x..=u).flat_map(move |i| (z..=v).map(move |j| (i, j))))
}

fn edge(q: &Quad, p: &Quad, radius: f64) -> bool {
    (0..4).any(|i| {
        (0..4).any(|j| {
            q[i].distance_squared(p[j]) <= radius * radius
                && [1, 3]
                    .iter()
                    .any(|&d| q[(i + 1) % 4].distance_squared(p[(j + d) % 4]) <= radius * radius)
        })
    })
}

fn push(map: &mut HashMap<Cell, Vec<usize>>, k: Cell, id: usize, budget: &mut usize) -> Option<()> {
    *budget = budget.checked_sub(1)?;
    map.try_reserve(1).ok()?;
    let list = map.entry(k).or_default();
    list.try_reserve(1).ok()?;
    list.push(id);
    Some(())
}

// The original five-kilometre list can contain only one triangle of a
// trim quad, or keep a neighbour on another source tile or gate. Audit
// both ends of each original span before considering any window. Never
// manufacture missing indices or move a trim between independent tiles.
struct Trims {
    grid: HashMap<Cell, Vec<usize>>,
    items: Vec<(usize, usize, u32, bool)>,
}
impl Trims {
    fn new(m: &Mesh, s: &Schedule, budget: &mut usize) -> Option<Self> {
        let mut out = Self {
            grid: HashMap::new(),
            items: Vec::new(),
        };
        for (tile, span) in s.offsets.windows(2).enumerate() {
            let far = &m.scenery[tile].far;
            for item in &s.pieces[span[0]..span[1]] {
                let start = item.ix.start.saturating_sub(3).max(far.start);
                let end = item.ix.end.min(far.end.saturating_sub(3));
                for j in (start..end).step_by(3) {
                    let Some((k, q)) = corners(m, j as usize, false) else {
                        continue;
                    };
                    if !matches!(k, 0. | 33. | 34.) {
                        continue;
                    }
                    for key in cells(&q, 0.24)? {
                        push(&mut out.grid, key, out.items.len(), budget)?;
                    }
                    let complete = j >= item.ix.start && j + 6 <= item.ix.end;
                    out.items.try_reserve(1).ok()?;
                    out.items.push((tile, item.id, j, complete));
                }
            }
        }
        Some(out)
    }
    fn split(
        &self,
        m: &Mesh,
        tile: usize,
        gate: usize,
        window: &Quad,
        visits: &mut usize,
    ) -> Option<bool> {
        for &v in window {
            let Some(group) = self.grid.get(&cell(v)) else {
                continue;
            };
            for &i in group {
                *visits = visits.checked_sub(1)?;
                let (t, id, j, whole) = self.items[i];
                if whole && t == tile && id == gate {
                    continue;
                }
                let (k, q) = corners(m, j as usize, false)?;
                if edge(&q, window, if k == 34. { 0.03 } else { 0.24 }) {
                    return Some(true);
                }
            }
        }
        Some(false)
    }
}

// A failed budget check discards the extension as one unit. The calling
// schedule and the original 5 km pieces are unchanged until the last swap.
pub(super) fn tag(m: &Mesh, s: &mut Schedule) -> Option<()> {
    let mut walls = Vec::new();
    let mut grid = HashMap::new();
    let mut budget = BUDGET;
    let mut visits = 64_000_000usize;
    for tile in &m.scenery {
        if !matches!(tile.reach, 5000. | 10000.) && tile.reach != f32::INFINITY {
            continue;
        }
        if tile.far.start < m.casters.start || tile.far.end > m.casters.end {
            continue;
        }
        for j in (tile.far.start..tile.far.end.saturating_sub(3)).step_by(3) {
            let Some((k, p)) = corners(m, j as usize, true) else {
                continue;
            };
            if !Mode::Town.shell(k) {
                continue;
            }
            let Some(wall) = Face::new(p) else { continue };
            let Some(keys) = cells(&p, GAP) else { continue };
            let y = p.map(|v| v.y);
            if y.into_iter().fold(f64::NEG_INFINITY, f64::max)
                - y.into_iter().fold(f64::INFINITY, f64::min)
                < 2.8
                || !p
                    .iter()
                    .any(|a| p.iter().any(|b| (a.x - b.x).hypot(a.z - b.z) >= 3.))
            {
                continue;
            }
            for key in keys {
                push(&mut grid, key, walls.len(), &mut budget)?;
            }
            walls.try_reserve(1).ok()?;
            walls.push(Wall {
                face: wall,
                center: tile.center.as_dvec3(),
                radius: f64::from(tile.radius),
            });
        }
    }
    let trims = Trims::new(m, s, &mut budget)?;
    let mut next = Vec::new();
    let mut offsets = Vec::new();
    offsets.try_reserve_exact(s.offsets.len()).ok()?;
    for span in s.offsets.windows(2) {
        let start = next.len();
        offsets.push(start);
        let parts = &s.pieces[span[0]..span[1]];
        if parts.is_empty() {
            continue;
        }
        let mut approved = Vec::new();
        let mut links = HashMap::new();
        let mut quads = Vec::new();
        for item in parts {
            let mut j = item.ix.start;
            while item.ix.end - j >= 6 {
                let Some((k, q)) = corners(m, j as usize, false) else {
                    j += 3;
                    continue;
                };
                if pane(k) {
                    if let (Some(window), Some(list)) = (Face::new(q), grid.get(&cell(q[0]))) {
                        if let Some(&wall) = list.iter().find(|&&w| {
                            walls[w].face.normal.dot(window.normal) >= 0.995 && walls[w].covers(&q)
                        }) {
                            if let Some(keys) = cells(&q, 0.24) {
                                for key in keys {
                                    push(&mut links, key, approved.len(), &mut budget)?;
                                }
                                approved.try_reserve(1).ok()?;
                                let split =
                                    trims.split(m, offsets.len() - 1, item.id, &q, &mut visits)?;
                                approved.push((item.id, q, wall, split));
                                quads.try_reserve(1).ok()?;
                                quads.push(j);
                            }
                        }
                    }
                }
                j += 6;
            }
        }
        if !approved.is_empty() {
            // An incomplete trim would introduce a new split at the old
            // gate. Keep all edge-connected trim and panes on that gate if
            // any complete source trim cannot use its pane's supporting wall.
            let n = approved.len();
            let mut parents = Vec::new();
            parents.try_reserve_exact(n).ok()?;
            parents.extend(0..n);
            let mut seen = Vec::new();
            seen.try_reserve_exact(n).ok()?;
            seen.resize(n, u32::MAX);
            let mut trim = Vec::new();
            for item in parts {
                let mut j = item.ix.start;
                while item.ix.end - j >= 6 {
                    let Some((k, q)) = corners(m, j as usize, false) else {
                        j += 3;
                        continue;
                    };
                    if matches!(k, 0. | 33. | 34.) {
                        let r = if k == 34. { 0.03 } else { 0.24 };
                        let mut contact = None;
                        let mut clear = intact(&q);
                        for vertex in q {
                            let Some(group) = links.get(&cell(vertex)) else {
                                continue;
                            };
                            for &w in group {
                                visits = visits.checked_sub(1)?;
                                if seen[w] == j {
                                    continue;
                                }
                                seen[w] = j;
                                let (id, ref p, wall, _) = approved[w];
                                if id != item.id || !edge(&q, p, r) {
                                    continue;
                                }
                                if let Some(first) = contact {
                                    join(&mut parents, first, w);
                                } else {
                                    contact = Some(w);
                                }
                                clear &= walls[wall].covers(&q);
                            }
                        }
                        if let Some(w) = contact {
                            trim.try_reserve(1).ok()?;
                            trim.push((j, w, clear));
                        }
                    }
                    j += 6;
                }
            }
            let mut blocked = Vec::new();
            blocked.try_reserve_exact(n).ok()?;
            blocked.resize(n, false);
            for (w, a) in approved.iter().enumerate() {
                if a.3 {
                    blocked[root(&mut parents, w)] = true;
                }
            }
            for &(_, w, clear) in &trim {
                if !clear {
                    blocked[root(&mut parents, w)] = true;
                }
            }
            let mut w = 0;
            quads.retain(|_| {
                let keep = !blocked[root(&mut parents, w)];
                w += 1;
                keep
            });
            quads.try_reserve(trim.len()).ok()?;
            for (j, w, _) in trim {
                if !blocked[root(&mut parents, w)] {
                    quads.push(j);
                }
            }
        }
        quads.sort_unstable();
        let mut marks = quads.into_iter().peekable();
        for item in parts {
            let mut j = item.ix.start;
            while let Some(&a) = marks.peek() {
                if a >= item.ix.end {
                    break;
                }
                if a < j || item.ix.end - a < 6 {
                    return None;
                }
                if j < a {
                    next.try_reserve(1).ok()?;
                    append(&mut next, start, item.id, j..a);
                }
                next.try_reserve(1).ok()?;
                append(&mut next, start, item.id | PAIRED, a..a + 6);
                marks.next();
                j = a + 6;
            }
            if j < item.ix.end {
                next.try_reserve(1).ok()?;
                append(&mut next, start, item.id, j..item.ix.end);
            }
        }
        if marks.next().is_some() {
            return None;
        }
    }
    offsets.push(next.len());
    s.pieces = next;
    s.offsets = offsets;
    Some(())
}
