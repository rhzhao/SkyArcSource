//! Lit windows across a cluster switch (B6/r17). No geometry moves and no cut
//! changes. When a group is replaced, the windows on its richer side shine with
//! what the poorer side has in the same place, and return to the authored light
//! within REACH of the switch distance. At Night the lamp of a room is hashed from
//! the world normal, and simplifying turns it by a hair: both sides then also go
//! over to the rooms of one direction they share.
//! Needs the K14 stream (attributes of the first corner). At Dusk and Sunset the table lies behind the A3T ownership
//! mask. At Night A3T stays off and every window is in the clusters, so the
//! table has a buffer and a vertex entry of its own. Without a kind nothing here
//! runs. No dependencies, so check/ can test this very file alone.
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
const SPLIT: f64 = 8.;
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

/// own | parent << 14 | axis << 28 per record, and sphere and error of each group.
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
        self.records.extend(page.records.iter().map(|r| {
            slot(r & 16383) | slot(r >> 14 & 16383) << 14 | (r >> 28) << 28
        }));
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
        && (0..=COLOUR as i16).contains(&colour(row, 22));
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
    light: f64,
    axis: u8,
    wind: usize,
    q: [[f64; 3]; 3],
}
type Cell = (u32, u8, [i32; 3]);
impl Face {
    /// Points of equal weight, about half a cell apart.
    fn cells(&self, group: u32, size: f64, mut each: impl FnMut(Cell, f64)) {
        let [a, b, c] = self.q;
        let (u, v) = (sub(b, a), sub(c, a));
        let edge = length(u).max(length(v)).max(length(sub(c, b)));
        let m = (edge / (size * 0.5)).ceil().clamp(1., SPLIT) as i32;
        let (share, s) = (self.light / (m * m) as f64, 1. / m as f64);
        for i in 0..m {
            for j in 0..m - i {
                for (extra, off) in [(0, 1. / 3.), (1, 2. / 3.)] {
                    if i + j + extra >= m {
                        continue;
                    }
                    let (x, y) = ((i as f64 + off) * s, (j as f64 + off) * s);
                    let at = std::array::from_fn(|k| {
                        ((a[k] + x * u[k] + y * v[k]) / size).floor() as i32
                    });
                    each((group, self.axis, at), share);
                }
            }
        }
    }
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
    split_bound(vertices,indices,spans,kind,owned,None)
}
pub(crate) mod common { include!("glow_common.rs"); }

pub(crate) fn split_bound(
    vertices: &mut Vec<u8>, indices: &mut [u32], spans: &[Span],
    kind: Kind, owned: bool, bound: Option<(usize,&[u32])>,
) -> Result<Option<Page>, &'static str> {
    let started=bound.map(|_|std::time::Instant::now());
    if bound.is_some_and(|(_,g)|g.len()!=spans.len()) {return Err("B6 common span extent");}
    if vertices.len() % STRIDE != 0 || indices.len() % 3 != 0 {
        return Err("B6 invalid page");
    }
    let first = vertices.len() / STRIDE;
    if vertices.chunks_exact(STRIDE).any(|r| r[13] == MARK) {
        return Err("B6 mark already in use");
    }
    let mut table = Table::default();
    let mut slots = Map::<[u32; 5], u32>::default();
    let mut faces = Vec::<Face>::new();
    let mut end = 0usize;
    for (span,&(start, count, own, error, up, parent)) in spans.iter().enumerate() {
        let pair=bound.map_or(0,|(_,g)|g[span]);
        if bound.is_some() && ((pair&65535!=0)!=(parent<1e29) || (pair>>16!=0)!=(error>0.)
            || !(error>=0. && error<parent) || count==0 || count>128) {
            return Err("B6 common group role");
        }
        if start as usize != end {
            return Err("B6 cluster extent");
        }
        end += count as usize;
        let mut slot = |s: [f32; 4], e: f32, group: u32| -> Result<u32, &'static str> {
            let law = [s[0], s[1], s[2], s[3], e];
            if !law.iter().all(|x| x.is_finite()) || e <= 0. {
                return Err("B6 invalid group");
            }
            if bound.is_some() {
                let i=group as usize;
                if !(1..SLOTS).contains(&i) {return Err("B6 common slot range");}
                if table.groups.len()<=i {table.groups.resize(i+1,[0.;5]);}
                let old=table.groups[i];
                if old[4]!=0. && old.map(f32::to_bits)!=law.map(f32::to_bits) {
                    return Err("B6 common changed law");
                }
                table.groups[i]=law;
                return Ok(group);
            }
            Ok(*slots.entry(law.map(f32::to_bits)).or_insert_with(|| {
                table.groups.push(law);
                table.groups.len() as u32 - 1
            }))
        };
        let side = [
            if parent < 1e29 { slot(up, parent,pair&65535)? } else { 0 },
            if error > 0. { slot(own, error,pair>>16)? } else { 0 },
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
            let (u, v) = (sub(q[1], q[0]), sub(q[2], q[0]));
            let n = [
                u[1] * v[2] - u[2] * v[1],
                u[2] * v[0] - u[0] * v[2],
                u[0] * v[1] - u[1] * v[0],
            ];
            let area = length(n) * 0.5;
            // night_scene() lights upright faces only.
            if !(area > 0.) || (kind == Kind::Night && n[1].abs() >= 1.34 * area) {
                continue;
            }
            if bound.is_some() {
                faces.push(Face { slot: t, side, light: shine * area, axis: 0, wind: 0, q });
                continue;
            }
            let turn = n[2].atan2(n[0]) / std::f64::consts::PI * AXES as f64 + 0.5;
            let bin = (turn.floor() as i64).rem_euclid(2 * AXES);
            let (axis, wind) = ((bin % AXES) as u8, (bin / AXES) as usize);
            faces.push(Face { slot: t, side, light: shine * area, axis, wind, q });
        }
    }
    if end * 3 != indices.len() || table.groups.len() > SLOTS {
        return Err("B6 incomplete page");
    }
    let common=if bound.is_some() {
        Some(common::resolve(&faces,vertices,indices,&table)?)
    } else {None};
    // [side][winding]
    let mut sums = Map::<Cell, [[f64; 2]; 2]>::default();
    if common.is_none() {
    for f in &faces {
        for (k, &g) in f.side.iter().enumerate().filter(|(_, g)| **g != 0) {
            let size = CELL * table.groups[g as usize][4] as f64;
            f.cells(g, size, |c, w| sums.entry(c).or_default()[k][f.wind] += w);
        }
    }
    }
    let mut records = Map::<u32, u32>::default();
    let mut rows = Map::<(u32, u32, [u8; 2]), u32>::default();
    for (i,f) in faces.iter().enumerate() {
        let (side,share) = if let Some((v,_))=&common {
            (v[i].side,v[i].share)
        } else {
        let share: [u8; 2] = std::array::from_fn(|k| {
            let g = f.side[k];
            if g == 0 {
                return LEVELS as u8;
            }
            let mut kept = 0.;
            f.cells(g, CELL * table.groups[g as usize][4] as f64, |c, w| {
                kept += w * keep(&sums[&c], k, f.wind);
            });
            (kept / f.light * LEVELS).round().clamp(0., LEVELS) as u8
        });
            (f.side,share)
        };
        if share == [LEVELS as u8; 2] && (kind == Kind::Dusk || common.is_some()) {
            continue;
        }
        let axis = if kind == Kind::Night { f.axis as u32 } else { 0 };
        let pair = side[1] | side[0] << 14 | axis << 28;
        let next = records.len() as u32;
        let record = *records.entry(pair).or_insert_with(|| {
            table.records.push(pair);
            next
        });
        if record > 65535 {
            return Err("B6 record range");
        }
        let old = indices[3 * f.slot];
        let id = *rows.entry((old, record, share)).or_insert_with(|| {
            let at = old as usize * STRIDE;
            let mut row: [u8; STRIDE] = vertices[at..at + STRIDE].try_into().unwrap();
            [row[12], row[14]] = (record as u16).to_le_bytes();
            row[13] = MARK;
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
    if let (Some((id,_)),Some((_,stats)),Some(clock))=(bound,&common,started) {
        eprintln!("[B6A] page={id:02} kind={kind:?} owned={owned} lit={} rows={} records={} groups={} us={} {stats:?}",
            faces.len(),vertices.len()/STRIDE-first,table.records.len(),table.groups.len()-1,clock.elapsed().as_micros());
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
 if a.normal_material.y==-128 {s.n=vec3f(.6,-.8,0.);s.paint=b6_paint(a,s.paint);}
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
        "return b6_rooms(p,n,fp,glass||terminal,terminal,ordinary,s.paint.w)*select(1.,.39,airport)+c*lit*.64;",
    ),
];
/// The material number carries the state: k less code / 2^18, at most an eighth,
/// exact in f32 below 64. Bits 0..7 light taken away, 7..12 how far the rooms have
/// gone over to the shared direction, 12..15 that direction. All readers of k32
/// and k37 round it. Page 00 adds fractions, never takes them away.
const TEXT: &str = "
var<private> b6_room:f32=1.;
fn b6_code(k:f32)->u32{return u32(clamp(round((round(k)-k)*262144.),0.,32767.));}
fn b6_weight(k:f32)->f32{return 1.-f32(b6_code(k)&127u)/127.;}
fn b6_rooms(p:vec3f,n:vec3f,fp:f32,glass:bool,terminal:bool,ordinary:bool,k:f32)->vec3f{
 let code=b6_code(k);
 let part=f32((code>>7u)&31u)/31.;
 let own=room_light(p,n,fp,glass,terminal,ordinary);
 if part==0. {return own*b6_weight(k);}
 let a=f32(code>>12u)*B6_TURN;
 let shared=room_light(p,vec3f(cos(a),0.,sin(a)),fp,glass,terminal,ordinary);
 return mix(own,shared,part)*b6_weight(k);
}
fn b6_near(slot:u32,replaced:bool,gain:f32,near:f32)->f32{
 if slot==0u {return 0.;}
 let n=arrayLength(&B6_TABLE);
 let at=B6_TABLE[n-2u]+5u*slot;
 let c=vec3f(bitcast<f32>(B6_TABLE[at]),bitcast<f32>(B6_TABLE[at+1u]),bitcast<f32>(B6_TABLE[at+2u]));
 let away=max(length(c-(g.origin.xyz+g.eye.xyz))-bitcast<f32>(B6_TABLE[at+3u]),near);
 let part=away/(bitcast<f32>(B6_TABLE[at+4u])*gain);
 return 1.-smoothstep(0.,B6_REACH,select(part-1.,1.-part,replaced));
}
fn b6_paint(a:Facade,paint:vec4f)->vec4f{
 let id=(u32(a.normal_material.x)&255u)|((u32(a.normal_material.z)&255u)<<8u);
 let pair=B6_TABLE[B6_TABLE[arrayLength(&B6_TABLE)-1u]+id];
 let raw=vec2u(a.vw);
 let share=vec2f((raw>>vec2u(10u))&vec2u(63u))/63.;
 let unit=1./length(vec3f(g.vp[0].w,g.vp[1].w,g.vp[2].w));
 let gain=.5*g.size.y*length(vec3f(g.vp[0].y,g.vp[1].y,g.vp[2].y))*unit/B6_TAU;
 let near=g.vp[3].z*unit;
 let up=b6_near((pair>>14u)&16383u,true,gain,near);
 let own=b6_near(pair&16383u,false,gain,near);
 let light=(1.-(1.-share.x)*up)*(1.-(1.-share.y)*own);
 let turn=B6_KEYS*(1.-(1.-up)*(1.-own));
 let code=u32(round((1.-light)*127.))|(u32(round(turn*31.))<<7u)|((pair>>28u)<<12u);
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
        .replace("B6_TURN", &format!("{:?}", (std::f64::consts::PI / AXES as f64) as f32))
        .replace("B6_REACH", &format!("{REACH:?}"))
        .replace("B6_TAU", &format!("{tau:?}"));
    out.push_str(&text);
    if kind == Kind::Night {
        out.push_str(NIGHT_TEXT);
    }
    Some(out)
}

// Preserve the authored room exactly. No second room lookup, no axis bits,
// no interpolated blend direction. Use the original private weight encoding.
pub(crate) fn shade_common(source: &str, kind: Kind, tau: f32) -> Option<String> {
    let mut text=shade(source,kind,tau)?;
    let body=text.find("fn b6_rooms(")?;
    let next=text.find("fn b6_near(")?;
    if body>=next { return None; }
    text.replace_range(body..next,"");
    let call="b6_rooms(p,n,fp,glass||terminal,terminal,ordinary,s.paint.w)";
    if text.matches(call).count()!=1 { return None; }
    text=text.replacen(call,"room_light(p,n,fp,glass||terminal,terminal,ordinary)*b6_weight(s.paint.w)",1);
    let paint=text.find("fn b6_paint(")?;
    let start=paint+text[paint..].find(" let turn=")?;
    let end=paint+text[paint..].find(" return vec4f(paint.x,")?;
    if start>=end || !text[start..end].contains("let code=u32(round((1.-light)*127.))") {
        return None;
    }
    text.replace_range(start..end," let code=u32(round((1.-light)*127.));\n");
    if text.contains("b6_rooms(") || text.contains("((pair>>28u)<<12u)") {return None;}
    Some(text)
}
