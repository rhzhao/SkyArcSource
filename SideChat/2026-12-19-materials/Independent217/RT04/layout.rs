// RT04 | independent library sketch. Input = final accepted single-AS stream.
// No Metal bindings, world reader, device queries or executable entry point.
use std::collections::BTreeMap;
use std::convert::TryFrom;

type Check<T> = Result<T, &'static str>;
const LIMIT: usize = 1 << 24;

#[derive(Clone, Copy, Debug, Eq, PartialEq, Ord, PartialOrd)]
pub struct Object(pub u64, pub u64); // stable ID, incarnation (never recycled)
#[derive(Clone, Copy, Debug, Eq, PartialEq, Ord, PartialOrd)]
pub enum Owner {
    Page(u64, u32), // immutable home page and shard, includes residual/rock pages
    Rigid(Object),
}
#[derive(Clone, Copy, Debug, Eq, PartialEq, Ord, PartialOrd)]
pub struct Source {
    pub object: Object,
    pub mesh: u64, // source mesh occurrence, not shared asset ID
    pub triangle: u32,
}
pub struct Face {
    pub owner: Owner,
    pub source: Source,
    pub surface: [f32; 4],
    // Packed vertex data lives in the caller's immutable accepted stream.
}
pub struct Layout {
    pub owners: Vec<Owner>, // descriptor order; accelerationStructureIndex may differ
    pub words: Vec<u32>,    // [first, count, mode, 0] per instance, then scatter words
    pub colors: Vec<[f32; 4]>,
    pub origins: Vec<Source>, // CPU diagnostic reverse mapping only
}
impl Layout {
    pub fn global(&self, slot: u32, local: u32) -> Option<u32> {
        if slot as usize >= self.owners.len() { return None; }
        let start = (slot as usize).checked_mul(4)?;
        let row = self.words.get(start..start.checked_add(4)?)?;
        if local >= row[1] { return None; }
        let pos = row[0].checked_add(local)?;
        let g = match row[2] {
            0 => pos,
            1 => *self.words.get(pos as usize)?,
            _ => return None,
        };
        ((g as usize) < self.colors.len()).then_some(g)
    }
}

// emit must keep exactly this local order for a single triangle geometry.
// It may record a recipe instead of building anything. No callback publishes.
pub fn pack(faces: &[Face], mut emit: impl FnMut(Owner, &[u32]) -> Check<()>) -> Check<Layout> {
    if faces.is_empty() || faces.len() > LIMIT { return Err("invalid original surface count"); }
    let mut by_owner = BTreeMap::<Owner, Vec<u32>>::new();
    for (g, f) in faces.iter().enumerate() {
        if let Owner::Rigid(id) = f.owner {
            if id != f.source.object { return Err("wrong rigid owner"); }
        }
        by_owner.entry(f.owner).or_default().push(g as u32);
    }
    let mut out = Layout {
        owners: Vec::with_capacity(by_owner.len()),
        words: vec![0; by_owner.len().checked_mul(4).ok_or("row overflow")?],
        colors: faces.iter().map(|f| f.surface).collect(),
        origins: faces.iter().map(|f| f.source).collect(),
    };
    for (owner, ids) in by_owner {
        let slot = out.owners.len();
        let count = ids.len() as u32;
        let linear = ids.windows(2).all(|w| w[1] == w[0] + 1);
        let (first, mode) = if linear { (ids[0], 0) } else {
            let first = u32::try_from(out.words.len()).map_err(|_| "scatter offset")?;
            first.checked_add(count).ok_or("scatter end")?;
            out.words.extend_from_slice(&ids);
            (first, 1)
        };
        out.words[4*slot..4*slot+4].copy_from_slice(&[first, count, mode, 0]);
        out.owners.push(owner);
        for (p, &g) in ids.iter().enumerate() {
            if out.global(slot as u32, p as u32) != Some(g) { return Err("mapping"); }
        }
        emit(owner, &ids)?;
    }
    Ok(out)
}

// The revision source must compare exact ordered BLAS inputs, including
// vertex bits, flags, primitive order and device generation. Not a short hash.
#[derive(Clone, Copy, PartialEq, Eq)]
pub struct Instance {
    pub owner: Owner,
    pub mesh_revision: u64,
    pub blas_handle_generation: u64,
    pub child_index: u32,
    pub descriptor_flags_and_mask: [u32; 3],
    pub transform_bits: [u32; 12], // packed columns, 3 rows per column
}
#[derive(Debug, PartialEq, Eq)]
pub enum Top { Reuse, RefitToNew, BuildNew }
pub fn plan(old: &[Instance], new: &[Instance], refit_qualified: bool)
    -> Check<(Vec<Owner>, Top)> {
    let ordered = |s: &[Instance]| s.windows(2).all(|p| p[0].owner < p[1].owner);
    if new.is_empty() || !ordered(old) || !ordered(new) { return Err("descriptor order"); }
    let mut dirty = Vec::new();
    for n in new {
        let prior = old.binary_search_by_key(&n.owner, |r| r.owner).ok().map(|i| old[i]);
        if prior.map(|r| r.mesh_revision) != Some(n.mesh_revision) {
            if prior.map(|r| r.blas_handle_generation) == Some(n.blas_handle_generation) {
                return Err("new geometry requires fresh handle");
            }
            dirty.push(n.owner);
        }
    }
    let only_pose = old.len() == new.len() && old.iter().zip(new).all(|(a, b)| {
        *a == Instance { transform_bits: a.transform_bits, ..*b }
    });
    let top = if old == new { Top::Reuse }
        else if only_pose && refit_qualified { Top::RefitToNew }
        else { Top::BuildNew };
    Ok((dirty, top))
}

// Serial build. Byte figures include alignment. All long-lived non-job costs
// (including BOTH versions of the maps, pinned generations and headroom) go
// in fixed. For no compaction, keep == full. Use full before sizes are known.
pub struct Job {
    pub input: u64, pub scratch: u64, pub full: u64, pub keep: u64,
    pub transient: u64, // command refs, size query, allocator slack across both phases
}
pub fn peak(fixed: u64, jobs_including_top: &[Job]) -> Check<u64> {
    let mut live = fixed;
    let mut high = live;
    for j in jobs_including_top {
        if j.keep == 0 || j.keep > j.full { return Err("AS capacity"); }
        let build = j.input.checked_add(j.scratch).ok_or("build overflow")?;
        let copy = if j.keep < j.full { j.keep } else { 0 };
        let current = [j.transient, j.full, build.max(copy)].iter()
            .try_fold(live, |a, &b| a.checked_add(b)).ok_or("peak overflow")?;
        high = high.max(current);
        live = live.checked_add(j.keep).ok_or("live overflow")?;
    }
    Ok(high)
}

// One transaction token per attempt, including undo and retry. Called under
// the same exclusive lock as invalidation, after successful GPU completion.
#[derive(Clone, Copy, PartialEq, Eq)]
pub struct Ticket { pub base: u64, pub target: u64, pub attempt: u64 }
pub struct Store<T> {
    pub current: (u64, T),
    pub wanted: Option<Ticket>,
}
impl<T> Store<T> {
    // T is an entire validated frame bundle. Caller pins retired T to last use.
    pub fn swap_at_frame(&mut self, job: Ticket, ready: T) -> Result<T, T> {
        if self.wanted != Some(job) || job.base != self.current.0 || job.target <= job.base {
            return Err(ready);
        }
        self.wanted = None;
        let (_, retired) = std::mem::replace(&mut self.current, (job.target, ready));
        Ok(retired)
    }
}
