//! Lit windows across a cluster switch (B6/r18). No geometry moves and no cut
//! changes. When a group is replaced:
//! 1. A face that is on both sides, corner for corner and with the same
//!    attributes, is locked: it keeps its light and its rooms and takes no part
//!    in the rest.
//! 2. At Night the lamp of a room is hashed from the world normal, and simplifying
//!    turns it by a hair. A face that goes is given the direction of the face
//!    that comes and lies over it, and goes over to its rooms before the switch.
//!    The one that comes never leaves its own rooms.
//! 3. What is not locked shines on the richer side with what the poorer side has
//!    in the same place, and returns to the authored light within REACH of the
//!    switch distance.
//! Needs the K14 stream (attributes of the first corner). At Dusk and Sunset the
//! table lies behind the A3T ownership mask. At Night A3T stays off and every
//! window is in the clusters, so the table has a buffer and a vertex entry of its
//! own. Without a kind nothing here runs. No dependencies, so check/ can test this
//! very file alone.
use std::collections::HashMap;
use std::hash::{BuildHasherDefault, Hasher};

pub(crate) const STRIDE: usize = 24;
/// Part of the switch distance in which the light goes over, on either side.
pub(crate) const REACH: f64 = 0.15;
/// A cell is this many errors wide: about 8 px at the switch with 10 px errors.
const CELL: f64 = 0.8;
/// Directions of the plane of a pane, to the half turn. The winding is kept apart:
/// the city is drawn from both sides, and simplifying can turn a pane round.
const AXES: i64 = 8;
/// Rows, and points in a row, that one face can have. No face of the city needs as
/// many for points half a cell apart, so none has gaps.
const MOST: f64 = 256.;
/// The same for the points that look for the face above.
const FEW: f64 = 24.;
/// Window grids that differ by less, in metres, are left as they are.
const SLACK: f64 = 0.05;
/// Steps of the direction a face turns to. 0: it stays.
const TURNS: u32 = 1 << 21;
/// Six bits for each of the two shares, above the ten bits of green and blue.
const LEVELS: f64 = 63.;
const COLOUR: u16 = 1023;
const SLOTS: usize = 1 << 14;
/// No quantised unit normal reaches it. It marks a row of this file.
pub(crate) const MARK: u8 = 0x80;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub(crate) enum Kind {
    /// Warm k37 only, the sole district windows that shine at dusk and sunset.
    Dusk,
    /// room_light() of k32, k37 and k49.
    Night,
}
/// first triangle, count, own sphere, own error, parent sphere, parent error.
pub(crate) type Span = (u32, u32, [f32; 4], f32, [f32; 4], f32);

#[derive(Default)]
pub(crate) struct Mix(u64);
impl Hasher for Mix {
    fn finish(&self) -> u64 {
        self.0 ^ (self.0 >> 29)
    }
    fn write(&mut self, bytes: &[u8]) {
        for part in bytes.chunks(8) {
            let mut word = [0; 8];
            word[..part.len()].copy_from_slice(part);
            self.write_u64(u64::from_le_bytes(word));
        }
    }
    fn write_u64(&mut self, v: u64) {
        self.0 = (self.0.rotate_left(23) ^ v).wrapping_mul(0x9e37_79b9_7f4a_7c15);
    }
    fn write_u32(&mut self, v: u32) {
        self.write_u64(v as u64);
    }
    fn write_i32(&mut self, v: i32) {
        self.write_u64(v as u32 as u64);
    }
    fn write_u8(&mut self, v: u8) {
        self.write_u64(v as u64);
    }
    fn write_usize(&mut self, v: usize) {
        self.write_u64(v as u64);
    }
}
type Map<K, V> = HashMap<K, V, BuildHasherDefault<Mix>>;

/// own | parent << 14 per record, and sphere and error of each group.
/// Slot 0 of the groups is "none": leaves have no own group, roots no parent.
#[derive(Clone, Debug)]
pub(crate) struct Table {
    pub(crate) records: Vec<u32>,
    pub(crate) groups: Vec<[f32; 5]>,
}
impl Default for Table {
    fn default() -> Self {
        Self { records: vec![], groups: vec![[0.; 5]] }
    }
}
impl Table {
    /// Appends the table of one more page. Returns what its records move by.
    pub(crate) fn append(&mut self, page: &Table) -> Option<u16> {
        let at = u16::try_from(self.records.len()).ok()?;
        let shift = (self.groups.len() - 1) as u32;
        if self.records.len() + page.records.len() > 65536
            || self.groups.len() + page.groups.len() > SLOTS
        {
            return None;
        }
        let slot = |g: u32| if g == 0 { 0 } else { g + shift };
        self.records
            .extend(page.records.iter().map(|r| slot(r & 16383) | slot(r >> 14) << 14));
        self.groups.extend_from_slice(&page.groups[1..]);
        Some(at)
    }
    /// Behind an ownership mask that covers every vertex of the batch. The last
    /// two words say where the groups and the records begin.
    pub(crate) fn seal(&self, mask: &mut Vec<u32>, vertices: usize) -> Option<()> {
        let first = *mask.first()? as usize;
        let words = vertices.div_ceil(32).checked_sub(first)?;
        if mask.len() > 1 + words {
            return None;
        }
        mask.resize(1 + words, 0);
        let records = u32::try_from(mask.len()).ok()?;
        mask.extend_from_slice(&self.records);
        let groups = u32::try_from(mask.len()).ok()?;
        mask.extend(self.groups.iter().flatten().map(|x| x.to_bits()));
        mask.extend([groups, records]);
        Some(())
    }
}
/// One vertex buffer of the clusters: the page that owns its draw, all its rows
/// and the tables of its pages.
pub(crate) struct Pool {
    pub(crate) owner: usize,
    pub(crate) vertices: usize,
    pub(crate) table: Table,
}
pub(crate) struct Page {
    pub(crate) table: Table,
    /// The private rows are the tail of the page from here on.
    pub(crate) first: usize,
}

fn word(row: &[u8], at: usize) -> f32 {
    f32::from_le_bytes([row[at], row[at + 1], row[at + 2], row[at + 3]])
}
fn colour(row: &[u8], at: usize) -> i16 {
    i16::from_le_bytes([row[at], row[at + 1]])
}
fn point(row: &[u8]) -> [f64; 3] {
    [word(row, 0) as f64, word(row, 4) as f64, word(row, 8) as f64]
}
fn sub(a: [f64; 3], b: [f64; 3]) -> [f64; 3] {
    [a[0] - b[0], a[1] - b[1], a[2] - b[2]]
}
fn length(a: [f64; 3]) -> f64 {
    (a[0] * a[0] + a[1] * a[1] + a[2] * a[2]).sqrt()
}
/// Relative light of a pane as the shader sees it. `owned`: A3T draws the warm
/// panes of this page from the source, the clusters must not count them.
fn light(row: &[u8], kind: Kind, owned: bool) -> f64 {
    let (k, red) = (row[15], word(row, 16) as f64);
    let plain = row[12..15] == [0; 3]
        && (0..=COLOUR as i16).contains(&colour(row, 20))
        && (0..=COLOUR as i16).contains(&colour(row, 22))
        && (0. ..1.).contains(&red);
    if !plain || (owned && k == 37 && red > 0.103) {
        return 0.;
    }
    match kind {
        Kind::Night if matches!(k, 32 | 37 | 49) => 1.,
        Kind::Dusk if k == 37 => {
            let t = ((red - 0.103) / 0.028).clamp(0., 1.);
            t * t * (3. - 2. * t)
        }
        _ => 0.,
    }
}
struct Face {
    slot: usize,
    side: [u32; 2], // replaced with this group (parent), made by this group (own)
    lock: [bool; 2],
    light: f64, // per square metre
    area: f64,
    n: [f64; 3], // unit
    angle: f64,  // of the plane, in the half turn
    /// Axis and winding, per side: one that goes has those of its partner.
    bin: [(u8, usize); 2],
    q: [[f64; 3]; 3],
    turn: u32,
}
type Cell = (u32, u8, [i32; 3]);
fn dot(a: [f64; 3], b: [f64; 3]) -> f64 {
    a[0] * b[0] + a[1] * b[1] + a[2] * b[2]
}
fn cross(a: [f64; 3], b: [f64; 3]) -> [f64; 3] {
    [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]
}
fn apart(a: f64, b: f64) -> f64 {
    let d = (a - b).abs();
    d.min(std::f64::consts::PI - d)
}
/// Points at most a step apart, in rows along the longest edge, with the part of
/// the face that each stands for.
fn points(q: &[[f64; 3]; 3], step: f64, most: f64, mut each: impl FnMut([f64; 3], f64)) {
    let edge: [f64; 3] = std::array::from_fn(|k| length(sub(q[(k + 1) % 3], q[k])));
    let mut j = 0;
    for k in 1..3 {
        if edge[k] > edge[j] {
            j = k;
        }
    }
    let (a, along, up) = (q[j], sub(q[(j + 1) % 3], q[j]), sub(q[(j + 2) % 3], q[j]));
    let high = length(cross(along, up)) / edge[j];
    let rows = (high / step).ceil().clamp(1., most);
    for i in 0..rows as u32 {
        // Distance to the tip, of the two ends of the row and of its centre.
        let (u, v) = (1. - i as f64 / rows, 1. - (i + 1) as f64 / rows);
        let s = 2. / 3. * (u * u + u * v + v * v) / (u + v);
        let count = (edge[j] * s / step).ceil().clamp(1., most);
        for h in 0..count as u32 {
            let t = s * (h as f64 + 0.5) / count;
            let at = std::array::from_fn(|k| a[k] + up[k] * (1. - s) + along[k] * t);
            each(at, (u * u - v * v) / count);
        }
    }
}
impl Face {
    /// Points of its light on one side, at most half a cell apart.
    fn cells(&self, side: usize, error: f32, mut each: impl FnMut(Cell, f64)) {
        let size = CELL * error as f64;
        points(&self.q, size * 0.5, MOST, |at, part| {
            let at = at.map(|x| (x / size).floor() as i32);
            let cell = (self.side[side], self.bin[side].0, at);
            each(cell, part * self.light * self.area);
        });
    }
}

/// Along a wall of this direction, as room_light() has it.
fn tangent(angle: f64) -> [f64; 2] {
    let t = [angle.sin() + 1e-4, -angle.cos() + 1e-4];
    let l = t[0].hypot(t[1]);
    [t[0] / l, t[1] / l]
}
/// The end of b that looks the way of a.
fn beside(a: f64, b: f64) -> f64 {
    b + std::f64::consts::PI * ((a - b) / std::f64::consts::PI).round()
}
/// The two keys of room_light().
fn room(p: [f64; 3], angle: f64) -> [f64; 4] {
    let t = tangent(angle);
    let (u, v) = ((p[0] * t[0] + p[2] * t[1]) / 3.04, p[1] / 3.48);
    let block = |x: f64| (x * 0.012).floor();
    [u.floor(), v.floor(), (u * 0.333).floor() + block(p[0]), v.floor() + block(p[2])]
}

/// The same triangle with the same look, once for each time it is there on both
/// sides of a group. The winding does not count: the city is drawn from both.
fn lock(faces: &mut [Face], heads: &[[u8; 12]]) {
    type Same = (u32, [[u32; 3]; 3], [u8; 12]);
    let key = |f: &Face, head: &[u8; 12], g: u32| -> Same {
        // + 0. makes one zero of the two.
        let mut q = f.q.map(|p| p.map(|x| (x as f32 + 0.).to_bits()));
        q.sort_unstable();
        (g, q, *head)
    };
    let mut have = Map::<Same, [u32; 2]>::default();
    for (f, head) in faces.iter().zip(heads) {
        for k in (0..2usize).filter(|k| f.side[*k] != 0) {
            have.entry(key(f, head, f.side[k])).or_default()[k] += 1;
        }
    }
    let mut left = Map::<Same, [u32; 2]>::default();
    for (same, n) in have {
        let both = n[0].min(n[1]);
        if both > 0 {
            left.insert(same, [both; 2]);
        }
    }
    for (f, head) in faces.iter_mut().zip(heads) {
        for k in 0..2usize {
            let same = key(f, head, f.side[k]);
            if let Some(n) = left.get_mut(&same).filter(|_| f.side[k] != 0) {
                f.lock[k] = n[k] > 0;
                n[k] = n[k].saturating_sub(1);
            }
        }
    }
}

/// A face of the coming side, ready to be looked at from many points.
struct Over {
    face: usize,
    n: [f64; 3],
    angle: f64,
    base: f64,
    edge: [[f64; 3]; 3],
    off: [f64; 3],
}
/// Finds for every face that goes the face that comes over most of it, takes its
/// axis, and at Night its direction.
fn partners(faces: &mut [Face], groups: &[[f32; 5]], kind: Kind) {
    let mut sides = vec![[Vec::<usize>::new(), Vec::new()]; groups.len()];
    for (i, f) in faces.iter().enumerate() {
        for k in (0..2usize).filter(|k| f.side[*k] != 0 && !f.lock[*k]) {
            sides[f.side[k] as usize][k].push(i);
        }
    }
    let mut found = Vec::<(usize, usize, u32)>::new();
    let mut seen = Vec::<([f64; 3], usize, f64)>::new();
    let mut votes = Vec::<(usize, f64)>::new();
    for ([going, coming], law) in sides.iter().zip(groups) {
        if going.is_empty() || coming.is_empty() {
            continue;
        }
        let error = law[4] as f64;
        let over: Vec<Over> = coming
            .iter()
            .map(|&face| {
                let c = &faces[face];
                let edge: [[f64; 3]; 3] =
                    std::array::from_fn(|k| cross(c.n, sub(c.q[(k + 1) % 3], c.q[k])));
                let off = std::array::from_fn(|k| dot(edge[k], c.q[k]) - 2e-3 * c.area);
                Over { face, n: c.n, angle: c.angle, base: dot(c.n, c.q[0]), edge, off }
            })
            .collect();
        for &i in going {
            let f = &faces[i];
            seen.clear();
            votes.clear();
            points(&f.q, error * 0.25, FEW, |p, part| {
                let mut best = (1.5 * error, usize::MAX);
                for c in &over {
                    let away = (dot(c.n, p) - c.base).abs();
                    if away < best.0
                        && apart(c.angle, f.angle) <= std::f64::consts::PI / AXES as f64
                        && (0..3).all(|k| dot(c.edge[k], p) >= c.off[k])
                    {
                        best = (away, c.face);
                    }
                }
                if best.1 != usize::MAX {
                    seen.push((p, best.1, part));
                    match votes.iter_mut().find(|v| v.0 == best.1) {
                        Some(v) => v.1 += part,
                        None => votes.push((best.1, part)),
                    }
                }
            });
            votes.sort_unstable_by(|a, b| b.1.total_cmp(&a.1).then(a.0.cmp(&b.0)));
            let Some(&(to, _)) = votes.first() else {
                continue;
            };
            let mut turn = 0;
            if kind == Kind::Night {
                let goal = faces[to].angle;
                // The new rooms must fit at least as well as those it has.
                let mut fits = [0.; 2];
                for &(p, c, part) in &seen {
                    let c = faces[c].angle;
                    let new = room(p, c);
                    for (fit, angle) in fits.iter_mut().zip([f.angle, goal]) {
                        if room(p, beside(c, angle)) == new {
                            *fit += part;
                        }
                    }
                }
                let (from, to) = (tangent(f.angle), tangent(beside(f.angle, goal)));
                let shift = |p: &[f64; 3]| (p[0] * (to[0] - from[0]) + p[2] * (to[1] - from[1])).abs();
                if fits[0] <= fits[1] && f.q.iter().any(|p| shift(p) >= SLACK) {
                    turn = bend(goal);
                }
            }
            found.push((i, to, turn));
        }
    }
    for (i, to, turn) in found {
        let facing = faces[i].n[0] * faces[to].n[0] + faces[i].n[2] * faces[to].n[2] >= 0.;
        let (axis, wind) = faces[to].bin[1];
        faces[i].turn = turn;
        faces[i].bin[0] = (axis, if facing { wind } else { 1 - wind });
    }
}
/// A direction of the half turn as the tangent of half its angle from +z, so that
/// the shader needs no sine: Metal may be off by 1e-4 there, half a metre in u.
fn bend(angle: f64) -> u32 {
    let m = ((angle - std::f64::consts::FRAC_PI_2) * 0.5).tan();
    let steps = (TURNS - 1) as f64;
    1 + ((m + 1.) * 0.5 * steps).floor().clamp(0., steps - 1.) as u32
}
/// Red as fine as green and blue, and the turn, in the bits of an ordinary f32: the
/// exponent stays off both ends, so no vertex fetch can change it.
fn tint(red: f32, turn: u32) -> f32 {
    let red = (red * 1024.).round().clamp(0., COLOUR as f32) as u32;
    let v = red | turn << 10;
    f32::from_bits(v & 0x7f_ffff | (64 + (v >> 23 & 127)) << 23 | (v >> 30) << 31)
}

/// Share of the light of this side and winding that the other side has too. The
/// same winding is matched first, what is left of it with what is left of the
/// other winding over there. Both sides then keep the same sum.
fn keep(cell: &[[f64; 2]; 2], side: usize, wind: usize) -> f64 {
    let here = cell[side][wind];
    let same = here.min(cell[1 - side][wind]);
    let turned = cell[1 - side][1 - wind] - cell[side][1 - wind];
    ((same + (here - same).min(turned.max(0.))) / here).min(1.)
}

/// Gives lit faces that need it a first corner of their own. Positions, winding,
/// clusters and every row that existed stay as they are. Call it last, on a page
/// that is not published. After an error the page must be dropped.
pub(crate) fn split(
    vertices: &mut Vec<u8>,
    indices: &mut [u32],
    spans: &[Span],
    kind: Kind,
    owned: bool,
) -> Result<Option<Page>, &'static str> {
    if vertices.len() % STRIDE != 0 || indices.len() % 3 != 0 {
        return Err("B6 invalid page");
    }
    let first = vertices.len() / STRIDE;
    if vertices.chunks_exact(STRIDE).any(|r| r[13] == MARK) {
        return Err("B6 mark already in use");
    }
    let mut table = Table::default();
    let mut slots = Map::<[u32; 5], u32>::default();
    let (mut faces, mut heads) = (Vec::<Face>::new(), Vec::<[u8; 12]>::new());
    let mut end = 0usize;
    for &(start, count, own, error, up, parent) in spans {
        if start as usize != end {
            return Err("B6 cluster extent");
        }
        end += count as usize;
        let mut slot = |s: [f32; 4], e: f32| -> Result<u32, &'static str> {
            let law = [s[0], s[1], s[2], s[3], e];
            if !law.iter().all(|x| x.is_finite()) || e <= 0. {
                return Err("B6 invalid group");
            }
            Ok(*slots.entry(law.map(f32::to_bits)).or_insert_with(|| {
                table.groups.push(law);
                table.groups.len() as u32 - 1
            }))
        };
        let side = [
            if parent < 1e29 { slot(up, parent)? } else { 0 },
            if error > 0. { slot(own, error)? } else { 0 },
        ];
        if side == [0; 2] {
            continue;
        }
        for t in start as usize..end {
            let ids = indices.get(3 * t..3 * t + 3).ok_or("B6 cluster overrun")?;
            let row = |i: u32| {
                let at = i as usize * STRIDE;
                vertices.get(at..at + STRIDE).ok_or("B6 corner outside page")
            };
            let head = row(ids[0])?;
            let shine = light(head, kind, owned);
            if shine == 0. {
                continue;
            }
            let q = [point(head), point(row(ids[1])?), point(row(ids[2])?)];
            let n = cross(sub(q[1], q[0]), sub(q[2], q[0]));
            let area = length(n) * 0.5;
            // night_scene() lights upright faces only.
            if !(area > 0. && area.is_finite()) || (kind == Kind::Night && n[1].abs() >= 1.34 * area) {
                continue;
            }
            let angle = n[2].atan2(n[0]);
            let bin = (angle / std::f64::consts::PI * AXES as f64 + 0.5).floor() as i64;
            let bin = bin.rem_euclid(2 * AXES);
            heads.push(head[12..].try_into().unwrap());
            faces.push(Face {
                slot: t,
                side,
                lock: [false; 2],
                light: shine,
                area,
                n: n.map(|x| x / (2. * area)),
                angle: angle.rem_euclid(std::f64::consts::PI),
                bin: [((bin % AXES) as u8, (bin / AXES) as usize); 2],
                q,
                turn: 0,
            });
        }
    }
    if end * 3 != indices.len() || table.groups.len() > SLOTS {
        return Err("B6 incomplete page");
    }
    lock(&mut faces, &heads);
    partners(&mut faces, &table.groups, kind);
    // [side][winding]
    let mut sums = Map::<Cell, [[f64; 2]; 2]>::default();
    for f in &faces {
        for k in (0..2usize).filter(|k| f.side[*k] != 0 && !f.lock[*k]) {
            let error = table.groups[f.side[k] as usize][4];
            f.cells(k, error, |c, w| sums.entry(c).or_default()[k][f.bin[k].1] += w);
        }
    }
    let mut records = Map::<u32, u32>::default();
    let mut rows = Map::<(u32, u32, [u8; 2], u32), u32>::default();
    for f in &faces {
        let share: [u8; 2] = std::array::from_fn(|k| {
            if f.side[k] == 0 || f.lock[k] {
                return LEVELS as u8;
            }
            let mut kept = 0.;
            f.cells(k, table.groups[f.side[k] as usize][4], |c, w| {
                kept += w * keep(&sums[&c], k, f.bin[k].1);
            });
            (kept / (f.light * f.area) * LEVELS).round().clamp(0., LEVELS) as u8
        });
        if share == [LEVELS as u8; 2] && f.turn == 0 {
            continue;
        }
        let pair = f.side[1] | f.side[0] << 14;
        let next = records.len() as u32;
        let record = *records.entry(pair).or_insert_with(|| {
            table.records.push(pair);
            next
        });
        if record > 65535 {
            return Err("B6 record range");
        }
        let old = indices[3 * f.slot];
        let id = *rows.entry((old, record, share, f.turn)).or_insert_with(|| {
            let at = old as usize * STRIDE;
            let mut row: [u8; STRIDE] = vertices[at..at + STRIDE].try_into().unwrap();
            [row[12], row[14]] = (record as u16).to_le_bytes();
            row[13] = MARK;
            if kind == Kind::Night {
                let v = tint(word(&row, 16), f.turn);
                row[16..20].copy_from_slice(&v.to_le_bytes());
            }
            for (k, at) in [20usize, 22].into_iter().enumerate() {
                let v = colour(&row, at) as u16 | (share[k] as u16) << 10;
                row[at..at + 2].copy_from_slice(&v.to_le_bytes());
            }
            vertices.extend_from_slice(&row);
            (vertices.len() / STRIDE) as u32 - 1
        });
        indices[3 * f.slot] = id;
    }
    if vertices.len() / STRIDE > 1 << 21 {
        return Err("B6 page vertex range");
    }
    Ok((!table.records.is_empty()).then_some(Page { table, first }))
}

/// The records of a page follow those of the pages before it in the batch.
pub(crate) fn rebase(vertices: &mut [u8], first: usize, by: u16) -> Result<(), &'static str> {
    for row in vertices[first * STRIDE..].chunks_exact_mut(STRIDE) {
        if row[13] != MARK {
            return Err("B6 foreign row in the private tail");
        }
        let id = u16::from_le_bytes([row[12], row[14]]);
        [row[12], row[14]] = id.checked_add(by).ok_or("B6 record range")?.to_le_bytes();
    }
    Ok(())
}

/// A shader that has these lines and the private rows belong together.
pub(crate) const NEEDLE: &str = "fn b6_paint(";
/// Night only: entry for the cluster draws, in place of k14_vs.
pub(crate) const NIGHT_VS: &str = "b6_vs";
const NIGHT_TEXT: &str = "
@group(2) @binding(1) var<storage, read> b6_table:array<u32>;
@vertex fn b6_vs(a:Facade)->K14Out{
 let packed=Survey(a.p,vec4i(a.normal_material.xyz,127),a.u,a.vw,f32(a.normal_material.w));
 var s=place(unpack_survey(packed));
 if a.normal_material.y==-128 {
  let bits=bitcast<u32>(a.u);
  let word=(bits&0x7fffffu)|((((bits>>23u)&255u)-64u)<<23u)|((bits>>31u)<<30u);
  s.paint=b6_paint(a,s.paint);s.paint.x=f32(word&1023u)/1024.;
  s.n=vec3f(.6,-.8,f32(word>>10u)/34359738368.);
 }
 return k14_pack(s);
}
";
const EDITS: [(&str, &str); 3] = [
    (
        "return glass+vec3f(.63,.34,.14)*occupied*(1.-fresnel);",
        "return glass+vec3f(.63,.34,.14)*(occupied*b6_room)*(1.-fresnel);",
    ),
    (
        "return tonemap(fog(facade_glass(p,n,c,light*vis,footprint,material==37.),s.p));",
        "b6_room=b6_weight(s.paint.w);return tonemap(fog(facade_glass(p,n,c,light*vis,footprint,material==37.),s.p));",
    ),
    (
        "return room_light(p,n,fp,glass||terminal,terminal,ordinary)*select(1.,.39,airport)+c*lit*.64;",
        "return b6_rooms(p,n,fp,glass||terminal,terminal,ordinary,s.paint.w,s.n.z)*select(1.,.39,airport)+c*lit*.64;",
    ),
];
/// The material number carries the state: k less code / 2^18, at most an eighth,
/// exact in f32 below 64. Bits 0..7 light taken away, 7..15 how far the rooms have
/// gone over. All readers of k32 and k37 round it. Page 00 adds fractions, never
/// takes them away. The direction rides in z of the stand-in normal (.6,-.8,0), at
/// most 2^-14: district_normal() takes anything below 1e-4 for zero.
/// Near two switches at once a face follows one only as far as the other is not
/// switching itself. So a locked pair is untouched by any other group just then.
const TEXT: &str = "
var<private> b6_room:f32=1.;
fn b6_code(k:f32)->u32{return u32(clamp(round((round(k)-k)*262144.),0.,32767.));}
fn b6_weight(k:f32)->f32{return 1.-f32(b6_code(k)&127u)/127.;}
fn b6_rooms(p:vec3f,n:vec3f,fp:f32,glass:bool,terminal:bool,ordinary:bool,k:f32,goal:f32)->vec3f{
 let part=f32(b6_code(k)>>7u)/255.;
 let own=room_light(p,n,fp,glass,terminal,ordinary);
 if part==0.||goal==0. {return own*b6_weight(k);}
 let m=(goal*34359738368.-.5)*B6_STEP-1.;
 var to=vec2f(-2.*m,1.-m*m)/(1.+m*m);
 to*=select(-1.,1.,dot(to,n.xz)>=0.)*sqrt(max(0.,1.-n.y*n.y));
 return mix(own,room_light(p,vec3f(to.x,n.y,to.y),fp,glass,terminal,ordinary),part)*b6_weight(k);
}
fn b6_near(slot:u32,gain:f32,near:f32)->f32{
 if slot==0u {return 0.;}
 let n=arrayLength(&B6_TABLE);
 let at=B6_TABLE[n-2u]+5u*slot;
 let c=vec3f(bitcast<f32>(B6_TABLE[at]),bitcast<f32>(B6_TABLE[at+1u]),bitcast<f32>(B6_TABLE[at+2u]));
 let away=max(length(c-(g.origin.xyz+g.eye.xyz))-bitcast<f32>(B6_TABLE[at+3u]),near);
 return 1.-smoothstep(0.,B6_REACH,abs(away/(bitcast<f32>(B6_TABLE[at+4u])*gain)-1.));
}
fn b6_paint(a:Facade,paint:vec4f)->vec4f{
 let id=(u32(a.normal_material.x)&255u)|((u32(a.normal_material.z)&255u)<<8u);
 let pair=B6_TABLE[B6_TABLE[arrayLength(&B6_TABLE)-1u]+id];
 let raw=vec2u(a.vw);
 let share=vec2f((raw>>vec2u(10u))&vec2u(63u))/63.;
 let unit=1./length(vec3f(g.vp[0].w,g.vp[1].w,g.vp[2].w));
 let gain=.5*g.size.y*length(vec3f(g.vp[0].y,g.vp[1].y,g.vp[2].y))*unit/B6_TAU;
 let near=g.vp[3].z*unit;
 let at=vec2f(b6_near((pair>>14u)&16383u,gain,near),b6_near(pair&16383u,gain,near));
 let rest=1.-at.x*at.y;
 let part=select(vec2f(0.),at*(1.-at.yx)/max(rest,1e-4),rest>1e-4);
 let light=(1.-(1.-share.x)*part.x)*(1.-(1.-share.y)*part.y);
 let code=u32(round((1.-light)*127.))|(u32(round(part.x*255.*B6_KEYS))<<7u);
 return vec4f(paint.x,vec2f(raw&vec2u(1023u))/1024.,paint.w-f32(code)/262144.);
}
";
/// The scene for one kind. Dusk goes on a scene that has the A3T owner entry,
/// Night on one that does not.
pub(crate) fn shade(source: &str, kind: Kind, tau: f32) -> Option<String> {
    let owner = source.contains("var<storage, read> a3t_mask:array<u32>;");
    if source.contains("b6_") || !(tau > 0.) || !tau.is_finite() || owner != (kind == Kind::Dusk) {
        return None;
    }
    let mut out = source.to_owned();
    for (from, to) in EDITS {
        if out.matches(from).count() != 1 {
            return None;
        }
        out = out.replacen(from, to, 1);
    }
    let table = if kind == Kind::Dusk { "a3t_mask" } else { "b6_table" };
    let text = TEXT
        .replace("B6_TABLE", table)
        .replace("B6_KEYS", if kind == Kind::Night { "1." } else { "0." })
        .replace("B6_STEP", &format!("{:?}", (2. / (TURNS - 1) as f64) as f32))
        .replace("B6_REACH", &format!("{REACH:?}"))
        .replace("B6_TAU", &format!("{tau:?}"));
    out.push_str(&text);
    if kind == Kind::Night {
        out.push_str(NIGHT_TEXT);
    }
    Some(out)
}
