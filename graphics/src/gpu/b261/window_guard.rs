//! Per-generation protection of disappearing ordered source faces in the
//! mixed page. District batches, visibility and cluster draw order stay in B.
use super::{rescue, Data, Mesh};
use glam::{Vec3, Vec4};
use std::{
    ops::Range,
    sync::{Mutex, OnceLock},
};
use wgpu as w;
#[allow(dead_code)]
mod source {
    include!("window_source.rs");
}
#[derive(Clone, Copy, Debug, PartialEq)]
enum Style {
    Whole,
    Stable,
    Frames,
    Far,
}
#[derive(Clone, Copy, Debug)]
pub(super) struct Choice {
    revised: bool,
    style: Style,
}
pub(super) fn choice() -> Result<Option<Choice>, String> {
    let choice = match std::env::var("SKY261_B_WINDOW").as_deref() {
        Ok("") | Ok("0") | Err(&std::env::VarError::NotPresent) => return Ok(None),
        Ok(
            v @ ("bounded" | "anchored" | "bounded-stable" | "anchored-stable" | "bounded-far"
            | "anchored-far" | "bounded-frames" | "anchored-frames"),
        ) => Choice {
            revised: v.starts_with("anchored"),
            style: if v.ends_with("-stable") {
                Style::Stable
            } else if v.ends_with("-frames") {
                Style::Frames
            } else if v.ends_with("-far") {
                Style::Far
            } else {
                Style::Whole
            },
        },
        _ => return Err("unknown SKY261_B_WINDOW".into()),
    };
    let mut blocked = Vec::new();
    for key in [
        "SKY261_WINDOW",
        "SKY261_HOUSE",
        "SKY261_A",
        "SKY261_A1",
        "SKY261_A2",
        "SKY261_A5",
        "SKY261_A6",
        "SKY261_A6R2",
        "SKY261_A6R3",
        "SKY261_A6R4",
        "SKY261_A6R5",
        "SKY261_D2",
        "SKY261_C_SURVEY",
        "SKY261_C",
        "SKY261_C4",
        "SKY261_C4_IO",
        "SKY261_C5",
        "SKY261_C6",
        "SKY261_C6_PAGE",
        "SKY261_C6_KEY",
    ] {
        let Ok(value) = std::env::var(key) else {
            continue;
        };
        let v = value.trim().to_ascii_lowercase();
        if matches!(v.as_str(), "" | "0" | "off")
            || (!key.starts_with("SKY261_A6") && matches!(v.as_str(), "base" | "false"))
        {
            continue;
        }
        let h = v.split(':').next().unwrap_or("");
        if key.starts_with("SKY261_C")
            && key != "SKY261_C_SURVEY"
            && !h.ends_with("_all")
            && !h.ends_with("-all")
            && !h.contains("survey")
            && h != "all"
        {
            continue;
        }
        blocked.push(format!("{key}={value}"));
    }
    if !std::env::var("SKY261_B").is_ok_and(|v| v == "1" || v.starts_with('g')) {
        blocked.push("requires SKY261_B=g…".to_owned());
    }
    for (key, want) in [
        ("SKY261_B_BASE", "1"),
        ("SKY261_B_GUARD", "1"),
        ("SKY261_B_MEMORY", "both"),
        ("SKY261_B_PACK", "1"),
    ] {
        if std::env::var(key).as_deref() != Ok(want) {
            blocked.push(format!("requires {key}={want}"));
        }
    }
    if !blocked.is_empty() {
        return Err(format!("window guard refused: {}", blocked.join(", ")));
    }
    if choice.style == Style::Far {
        eprintln!(
            "[B windows] comparison only: far mode may jump while crossing original tile range"
        );
    }
    Ok(Some(choice))
}

struct Band {
    gate: Vec3,
    limit2: f32,
    tile: Vec3,
    radius: f32,
}
#[derive(Clone, Copy)]
struct Link {
    witness: usize,
    slot: usize,
    center: Vec3,
    extent: Vec3,
    frames: u32,
    losses: u32,
}
struct Book {
    bands: Vec<Band>,
    direct: Vec<Link>,
    faces: usize,
    losses: usize,
}
pub(super) struct Source {
    choice: Choice,
    book: Book,
    bound: OnceLock<Bound>,
}
struct Program {
    rules: usize,
    direct: Vec<usize>,
    edges: Vec<(usize, usize)>,
}
struct Work {
    slots: Vec<bool>,
    current: Vec<u32>,
    last: Vec<u32>,
    valid: bool,
}
struct Bound {
    program: Program,
    buffer: w::Buffer,
    start: u64,
    work: Mutex<Work>,
}
// Match ordered source triangles, counting repeated occurrences. Only
// identities within this archive generation and this exact page are reused.
fn derive(
    m: &Mesh,
    span: Range<usize>,
    revised: bool,
    d: &Data,
    ix: &[u32],
) -> Result<Book, String> {
    use std::collections::{BTreeMap, HashMap};
    if d.vertices.len() % 28 != 0 || ix.len() != m.indices.len() {
        return Err("invalid source mapping".into());
    }
    let nv = u32::try_from(d.vertices.len() / 28).map_err(|_| "too many vertices")?;
    if nv == u32::MAX || ix.iter().any(|&i| i >= nv) {
        return Err("source vertex outside mixed page".into());
    }
    let (bands, faces) = source::scope(m, span, revised).ok_or("window ownership changed")?;
    let plan = rescue::Plan::build(&d.clusters, d.indices.len(), false, nv);
    if !plan.certified || plan.records.len() != d.clusters.len() {
        return Err("mixed window source not certified".into());
    }
    let vert = |i: u32| -> [u32; 7] {
        let x = i as usize * 28;
        bytemuck::pod_read_unaligned(&d.vertices[x..x + 28])
    };
    let mut ids = HashMap::with_capacity(faces.len() * 2);
    for &(j, _) in &faces {
        for &i in &ix[j as usize..j as usize + 3] {
            ids.entry(vert(i)).or_insert(i);
        }
    }
    let remap = (0..nv)
        .map(|i| ids.get(&vert(i)).copied().unwrap_or(u32::MAX))
        .collect::<Vec<_>>();
    drop(ids);
    let key = |tri: &[u32]| {
        [
            remap[tri[0] as usize],
            remap[tri[1] as usize],
            remap[tri[2] as usize],
        ]
    };
    let mut source = Vec::new();
    let mut table = HashMap::with_capacity(faces.len());
    for &(first, slot) in &faces {
        let k = key(&ix[first as usize..first as usize + 3]);
        let id = *table.entry(k).or_insert_with(|| {
            let id = source.len() as u32;
            source.push((slot, first, 0u32, 0u32));
            id
        });
        let row = &mut source[id as usize];
        if row.0 != slot {
            return Err("ambiguous source face has multiple gates".into());
        }
        row.2 += 1;
    }
    let mut diff = HashMap::<(u32, u32), i64>::new();
    let mut witness = vec![usize::MAX; plan.rules.len()];
    for (row, (c, record)) in d.clusters.iter().zip(&plan.records).enumerate() {
        let first = c.first as usize * 3;
        let group = d
            .indices
            .get(first..first + c.count as usize * 3)
            .ok_or("cluster range outside stream")?;
        if record.parent >= 2 {
            witness[record.parent as usize] = witness[record.parent as usize].min(row);
        }
        for tri in group.chunks_exact(3) {
            if tri.iter().any(|&i| i >= nv) {
                return Err("cluster references unavailable vertex".into());
            }
            let k = key(tri);
            if k.contains(&u32::MAX) {
                continue;
            }
            let Some(&id) = table.get(&k) else { continue };
            if record.own == 0 {
                source[id as usize].3 += 1;
            } else {
                *diff.entry((record.own, id)).or_default() += 1;
            }
            if record.parent >= 2 {
                *diff.entry((record.parent, id)).or_default() -= 1;
            }
        }
    }
    if source.iter().any(|row| row.2 != row.3) {
        return Err("ordered mixed leaf multiplicity mismatch".into());
    }
    drop(table);
    drop(remap);
    let mut bounds = BTreeMap::<(usize, u32), (Vec3, Vec3, u32, u32)>::new();
    let mut losses = 0;
    for ((g, id), delta) in diff {
        if delta == 0 {
            continue;
        }
        let (slot, first, count, _) = source[id as usize];
        if delta != -1 || count != 1 || witness[g as usize] == usize::MAX {
            return Err("ambiguous replacement geometry".into());
        }
        let bounds = bounds.entry((witness[g as usize], slot)).or_insert((
            Vec3::splat(f32::INFINITY),
            Vec3::splat(f32::NEG_INFINITY),
            0,
            0,
        ));
        for &i in &m.indices[first as usize..first as usize + 3] {
            let v = Vec3::from(
                m.vertices
                    .get(i as usize)
                    .ok_or("missing original vertex")?
                    .p,
            );
            if !v.is_finite() {
                return Err("nonfinite face bound".into());
            }
            bounds.0 = bounds.0.min(v);
            bounds.1 = bounds.1.max(v);
        }
        let k = m.vertices[m.indices[first as usize] as usize].paint[3];
        // Native GUARD normally fixes all glazing. Include it explicitly
        // if a new verified geometry generation exposes a pane to a cut.
        bounds.2 += u32::from(matches!(
            k,
            0. | 32. | 32.25 | 33. | 34. | 35. | 37. | 37.25 | 49. | 59. | 63.
        ));
        bounds.3 += 1;
        losses += 1;
    }
    let direct = bounds
        .into_iter()
        .map(|((witness, slot), (lo, hi, frames, losses))| Link {
            frames,
            losses,
            witness,
            slot: slot as usize,
            center: (lo + hi) * 0.5,
            extent: (hi - lo) * 0.5,
        })
        .collect();
    Ok(Book {
        bands,
        direct,
        faces: faces.len(),
        losses,
    })
}

impl Link {
    // Conservative support of the removed source triangle bounds in the
    // same coordinate system as the original tile. Keep 16 m outside each
    // side for motion and a small allowance for world-space f32 rounding.
    fn visible(&self, planes: &[Vec4; 4], origin: Vec3, offset: Vec3, cutoff: f32) -> bool {
        let local = self.center - origin;
        let margin = 16.25;
        if ((local - offset).abs() - self.extent)
            .max(Vec3::ZERO)
            .length_squared()
            > (cutoff + margin).powi(2)
        {
            return false;
        }
        let point = local.extend(1.);
        planes
            .iter()
            .all(|p| p.dot(point) + p.truncate().abs().dot(self.extent) >= -margin)
    }
}
impl Program {
    fn compile(book: &Book, plan: &rescue::Plan) -> Result<Self, String> {
        let rules = plan.rules.len();
        if !plan.certified || rules < 2 {
            return Err("window rule topology is not certified".into());
        }
        let mut direct = Vec::with_capacity(book.direct.len());
        for link in &book.direct {
            let parent = plan
                .records
                .get(link.witness)
                .ok_or("lost window witness")?
                .parent as usize;
            if !(2..rules).contains(&parent)
                || link.slot >= book.bands.len()
                || link.losses == 0
                || link.frames > link.losses
                || !link.center.is_finite()
                || !link.extent.is_finite()
                || link.extent.min_element() < 0.
            {
                return Err("window schedule is out of range".into());
            }
            direct.push(parent);
        }
        let mut edges = Vec::new();
        for r in &plan.records {
            if r.own < 2 || r.parent < 2 {
                continue;
            }
            let (a, b) = (r.own as usize, r.parent as usize);
            if b >= rules || a >= rules || !(plan.rules[b][4] > plan.rules[a][4]) {
                return Err("window parent order violation".into());
            }
            edges.push((a, b));
        }
        edges.sort_unstable_by_key(|&(i, k)| (plan.rules[i][4].to_bits(), i, k));
        edges.dedup();
        Ok(Self {
            rules,
            direct,
            edges,
        })
    }
    fn scratch(&self, book: &Book) -> Work {
        let n = self.rules.div_ceil(32);
        Work {
            slots: vec![false; book.bands.len()],
            current: vec![0; n],
            last: vec![0; n],
            valid: false,
        }
    }
}
fn held(words: &[u32], i: usize) -> bool {
    words[i / 32] & (1u32 << (i % 32)) != 0
}
fn hold(words: &mut [u32], i: usize) {
    words[i / 32] |= 1u32 << (i % 32);
}
impl Book {
    fn evaluate(
        &self,
        program: &Program,
        work: &mut Work,
        choice: Choice,
        planes: [Vec4; 4],
        origin: Vec3,
        offset: Vec3,
        cutoff: f32,
    ) -> bool {
        let visible = &mut work.slots;
        for (flag, b) in visible.iter_mut().zip(&self.bands) {
            let local = b.tile - origin;
            let d2 = (local - offset).length_squared();
            let gate = if choice.revised {
                b.gate - origin - offset
            } else {
                b.gate - (origin + offset)
            };
            *flag = d2 <= (cutoff + b.radius).powi(2)
                && (choice.style != Style::Far || d2 > (2500. + b.radius).powi(2))
                && gate.length_squared() <= b.limit2
                && planes.iter().all(|p| p.dot(local.extend(1.)) >= -b.radius);
        }
        let words = &mut work.current;
        words.fill(0);
        for (link, &id) in self.direct.iter().zip(&program.direct) {
            if visible[link.slot]
                && (choice.style != Style::Frames || link.frames > 0)
                && (choice.style != Style::Stable || link.visible(&planes, origin, offset, cutoff))
            {
                hold(words, id);
            }
        }
        for &(i, k) in &program.edges {
            if held(words, i) {
                hold(words, k);
            }
        }
        !work.valid || *words != work.last
    }
}
impl Source {
    pub(super) fn read(
        m: &Mesh,
        span: Range<usize>,
        choice: Choice,
        data: &Data,
        map: Option<&[u32]>,
    ) -> Result<Self, String> {
        let ix = map.ok_or("mixed window protection needs the original mapping")?;
        let book = derive(m, span, choice.revised, data, ix)?;
        Ok(Self {
            choice,
            book,
            bound: OnceLock::new(),
        })
    }
    fn extent(plan: &rescue::Plan) -> (u64, u64) {
        let start = 4 * (plan.records.len() as u64 + 1 + plan.rules.len() as u64);
        (start, start + 4 * plan.rules.len().div_ceil(32) as u64)
    }
    pub(super) fn publish(
        &self,
        plan: &rescue::Plan,
        offsets: &w::Buffer,
        start: u64,
    ) -> Result<(), String> {
        if (start, offsets.size()) != Self::extent(plan) {
            return Err("window control prefix or tail extent mismatch".into());
        }
        let program = Program::compile(&self.book, plan)?;
        let work = Mutex::new(program.scratch(&self.book));
        if cfg!(all(test, target_os = "macos")) {
            eprintln!("[B windows] {:?}, {} source faces, {} possible losses, {} dependencies, {} B control tail",
                self.choice,self.book.faces,self.book.losses,self.book.direct.len(),offsets.size()-start);
        }
        self.bound
            .set(Bound {
                program,
                buffer: offsets.clone(),
                start,
                work,
            })
            .map_err(|_| "window schedule already bound".to_owned())
    }
    pub(super) fn ready(&self) -> bool {
        self.bound.get().is_some()
    }
    pub(super) fn update(
        &self,
        queue: &w::Queue,
        planes: [Vec4; 4],
        origin: Vec3,
        offset: Vec3,
        cutoff: f32,
    ) {
        let b = self
            .bound
            .get()
            .expect("window binding checked before publication");
        let mut work = b.work.lock().unwrap_or_else(|e| e.into_inner());
        if self.book.evaluate(
            &b.program,
            &mut work,
            self.choice,
            planes,
            origin,
            offset,
            cutoff,
        ) {
            queue.write_buffer(&b.buffer, b.start, bytemuck::cast_slice(&work.current));
            let work = &mut *work;
            work.last.copy_from_slice(&work.current);
            work.valid = true;
        }
    }
}
