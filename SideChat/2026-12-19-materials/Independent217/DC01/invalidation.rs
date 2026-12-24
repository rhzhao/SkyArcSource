// DC01 • Rust 2021 library sketch. No external crates or renderer calls.
// Set-valued footprints are supplied by a conservative scene adapter (see report).
use std::collections::{BTreeMap as Map, BTreeSet as Set, VecDeque};

pub type Id = u64; // stable, never recycled, also for tiles, views and shared outputs
pub type Revision = u64; // unique immutable revision, never a truncated hash
pub type Cell = (i32, i32); // world XZ, closed coverage, one grid in both snapshots
pub type Cells = Set<Cell>;

#[derive(Clone, Copy, Debug, Eq, PartialEq, Ord, PartialOrd)]
pub enum Effect {
    Base, Geometry, Collision, Instance, Hit, Grid, Cover, Visibility,
    Shadow, Direct, Indirect, Bake, Planar, Glass, Water, Main, MapFrame,
}
#[derive(Clone, Copy, Debug, Eq, PartialEq, Ord, PartialOrd)]
pub struct Item {
    pub owner: Id,
    pub effect: Effect,
    pub variant: Id, // distinct light, view, tile, period, cascade or shared pass
}
#[derive(Clone, Debug, Eq, PartialEq)]
pub struct Material {
    pub paint: Revision, // RGB, emitted light, texture, BRDF etc.
    pub coverage: Revision, // alpha, displacement, cast flags, RT admission, masks
}
#[derive(Clone, Debug)]
pub struct Object {
    pub shape_pose: Revision, // includes mesh/UV, transforms and visibility masks
    pub cells: Cells,
    pub binding: Revision, // slot assignment, even when the resource set stays fixed
    pub materials: Set<Id>, // transitive leaf sources, including shared textures
}
#[derive(Clone, Debug, Eq, PartialEq)]
pub struct Product {
    pub local: Revision, // all non-edge inputs, algorithm, quality, lights, view etc.
    pub reads: Set<Item>, // includes offscreen suppliers and potential background
    pub watches: Cells, // all potential source cells; includes empty space past first hit
}
#[derive(Clone, Debug)]
pub struct Snapshot {
    pub serial: Revision,
    pub grid: Revision,
    pub objects: Map<Id, Object>,
    pub materials: Map<Id, Material>,
    pub products: Map<Item, Product>,
    // Supplied only after checking independent inventories, support bounds,
    // per-light coverage, proxy admission/order and all cross-pass dependencies.
    pub certified: bool,
}
pub struct Edit {
    pub id: Id,
    pub from: Revision,
    pub to: Revision,
    pub swept: Map<Id, Cells>, // continuous envelope, including pivot/rotation and endpoints
    pub complete: bool, // no lost intermediate edits, unresolved transforms or ID reuse
}

#[derive(Clone, Copy, Debug, Eq, PartialEq, Ord, PartialOrd)]
pub enum Why {
    Contract, Shape(Id), Binding(Id), Material(Id, Id), Sweep(Id),
    Footprint(Cell), Upstream(Item),
}
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Action { Retire, Recompute }
#[derive(Debug)]
pub struct Row {
    pub action: Action,
    pub reasons: Set<Why>,
}
#[derive(Debug)]
pub struct Manifest {
    pub edit: Id,
    pub from: Revision,
    pub to: Revision,
    pub sources: Map<Id, Set<Why>>,
    pub touched: Map<Cell, Set<Id>>, // source provenance even for overlapping edits
    pub rows: Map<Item, Row>,
}
#[derive(Debug)]
pub enum Plan {
    Local(Manifest),
    // Discard partial work. Re-enumerate from authoritative world, not this graph.
    Full { edit: Id, from: Revision, to: Revision, reason: &'static str },
}
#[derive(Default)]
struct Reverse {
    users: Map<Id, Set<Id>>,
    owned: Map<Id, Set<Item>>,
    watching: Map<Cell, Set<Item>>,
    readers: Map<Item, Set<Item>>,
}
impl Reverse {
    fn add(&mut self, s: &Snapshot) -> Result<(), &'static str> {
        let mut owners = Set::new();
        for (&item, p) in &s.products {
            owners.insert(item.owner);
            self.owned.entry(item.owner).or_default().insert(item);
            for &up in &p.reads {
                if !s.products.contains_key(&up) { return Err("dangling supplier"); }
                self.readers.entry(up).or_default().insert(item);
            }
            for &cell in &p.watches {
                self.watching.entry(cell).or_default().insert(item);
            }
        }
        for (&id, obj) in &s.objects {
            if obj.cells.is_empty() || !owners.contains(&id) {
                return Err("missing source extent or products");
            }
            for &mat in &obj.materials {
                if !s.materials.contains_key(&mat) { return Err("unknown resource"); }
                self.users.entry(mat).or_default().insert(id);
            }
        }
        Ok(())
    }
}

fn mark(rows: &mut Map<Item, Row>, q: &mut VecDeque<Item>, new: &Snapshot, item: Item, why: Why) {
    let row = rows.entry(item).or_insert_with(|| {
        q.push_back(item);
        Row {
            action: if new.products.contains_key(&item) { Action::Recompute }
                    else { Action::Retire },
            reasons: Set::new(),
        }
    });
    row.reasons.insert(why);
}

pub fn plan(old: &Snapshot, new: &Snapshot, edit: &Edit) -> Plan {
    match derive(old, new, edit) {
        Ok(m) => Plan::Local(m),
        Err(reason) => Plan::Full { edit: edit.id, from: old.serial, to: new.serial, reason },
    }
}
fn derive(a: &Snapshot, b: &Snapshot, e: &Edit) -> Result<Manifest, &'static str> {
    if a.serial != e.from || b.serial != e.to || a.serial >= b.serial {
        return Err("stale/non-monotonic transaction; rebase first");
    }
    if !(a.certified && b.certified && e.complete) || a.grid != b.grid {
        return Err("uncertified input or grid change");
    }
    let mut rev = Reverse::default();
    rev.add(a)?;
    rev.add(b)?; // union, including obsolete bindings and deleted receivers
    let mut m = Manifest {
        edit: e.id, from: e.from, to: e.to, sources: Map::new(),
        touched: Map::new(), rows: Map::new(),
    };
    let mut q = VecDeque::new();
    // A new, removed, rerouted or re-keyed product is dirty even with no changed object.
    for &item in a.products.keys().chain(b.products.keys()) {
        if a.products.get(&item) != b.products.get(&item) {
            mark(&mut m.rows, &mut q, b, item, Why::Contract);
        }
    }
    let mut blockers = Set::new();
    for (&mat, users) in &rev.users {
        let before = a.materials.get(&mat);
        let after = b.materials.get(&mat);
        if before == after { continue; }
        for &id in users {
            m.sources.entry(id).or_default().insert(Why::Material(id, mat));
            if before.map(|v| v.coverage) != after.map(|v| v.coverage) {
                blockers.insert(id);
            }
        }
    }
    for &id in a.objects.keys().chain(b.objects.keys()) {
        match (a.objects.get(&id), b.objects.get(&id)) {
            (Some(x), Some(y)) => {
                if x.shape_pose != y.shape_pose || x.cells != y.cells {
                    if !e.swept.contains_key(&id) { return Err("missing motion envelope"); }
                    m.sources.entry(id).or_default().insert(Why::Shape(id));
                    blockers.insert(id);
                }
                if x.binding != y.binding || x.materials != y.materials {
                    m.sources.entry(id).or_default().insert(Why::Binding(id));
                    blockers.insert(id); // no proof of identical coverage
                }
            }
            _ => {
                m.sources.entry(id).or_default().insert(Why::Shape(id));
                blockers.insert(id);
            }
        }
    }
    for (&id, path) in &e.swept {
        if !a.objects.contains_key(&id) && !b.objects.contains_key(&id) {
            return Err("transient object requires complete rebuild");
        }
        if path.is_empty() || [a, b].iter().any(|s| {
            s.objects.get(&id).is_some_and(|o| !o.cells.is_subset(path))
        }) { return Err("incomplete sweep"); }
        m.sources.entry(id).or_default().insert(Why::Sweep(id));
        blockers.insert(id);
    }
    let mut opaque_cells = Cells::new();
    // Skip only the effects proven independent of pure paint. Edge propagation
    // may still invalidate them, e.g. a prelit atlas with a paint dependency.
    for (&id, reasons) in &m.sources {
        let blocking = blockers.contains(&id);
        for s in [a, b] {
            if let Some(obj) = s.objects.get(&id) {
                for &c in &obj.cells { m.touched.entry(c).or_default().insert(id); }
                if blocking { opaque_cells.extend(obj.cells.iter().copied()); }
            }
        }
        if let Some(path) = e.swept.get(&id) {
            for &c in path { m.touched.entry(c).or_default().insert(id); }
            opaque_cells.extend(path.iter().copied());
        }
        for &item in rev.owned.get(&id).ok_or("owner missing")? {
            if !blocking && paint_independent(item.effect) { continue; }
            for &cause in reasons {
                mark(&mut m.rows, &mut q, b, item, cause);
            }
        }
    }
    for &cell in m.touched.keys() {
        if let Some(items) = rev.watching.get(&cell) {
            for &item in items {
                if !opaque_cells.contains(&cell) && paint_independent(item.effect) { continue; }
                mark(&mut m.rows, &mut q, b, item, Why::Footprint(cell));
            }
        }
    }
    while let Some(up) = q.pop_front() {
        if let Some(items) = rev.readers.get(&up) {
            for &item in items { mark(&mut m.rows, &mut q, b, item, Why::Upstream(up)); }
        }
    }
    Ok(m)
}
fn paint_independent(effect: Effect) -> bool {
    use Effect::*;
    matches!(effect, Geometry | Collision | Instance | Cover | Visibility | Shadow)
}

// Optional adapter primitive. Enclose a continuous path of the pivot in a box,
// then pad by the maximum distance of ANY transformed vertex from the pivot,
// including deformation and numerical uncertainty. Use per-segment boxes for
// tightness. For receivers pass the entire ray/frustum support plus filter halo.
// Bounds are outward-rounded GLOBAL CELL coordinates from the scene adapter.
// One extra cell on every side includes exact boundary contacts. Never truncate.
pub fn cover_box(out: &mut Cells, lo: Cell, hi: Cell, limit: usize) -> Option<()> {
    if lo.0 > hi.0 || lo.1 > hi.1 { return None; }
    let x0 = lo.0.checked_sub(1)?;
    let x1 = hi.0.checked_add(1)?;
    let z0 = lo.1.checked_sub(1)?;
    let z1 = hi.1.checked_add(1)?;
    let nx = usize::try_from(i64::from(x1) - i64::from(x0) + 1).ok()?;
    let nz = usize::try_from(i64::from(z1) - i64::from(z0) + 1).ok()?;
    if out.len().checked_add(nx.checked_mul(nz)?)? > limit { return None; }
    for x in x0..=x1 {
        for z in z0..=z1 { out.insert((x, z)); }
    }
    Some(())
}

// One serial frame coordinator. Snapshot serials are globally unique; a retry,
// undo, revised input or switch-back always receives a new generation ticket.
// Workers produce immutable private bundles, never write into live resources.
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub struct Ticket { base: Revision, target: Revision, generation: u64 }
pub struct Gate<B> {
    live: (Revision, B),
    pending: Option<Ticket>,
    generation: u64,
}
impl<B> Gate<B> {
    pub fn new(serial: Revision, initial: B) -> Self {
        Self { live: (serial, initial), pending: None, generation: 0 }
    }
    pub fn current(&self) -> (Revision, &B) { (self.live.0, &self.live.1) }
    // Called synchronously on accepted edit, BEFORE scheduling new work.
    // On None keep the prior live bundle and rebase or reset exhausted epochs.
    pub fn supersede(&mut self, base: Revision, target: Revision) -> Option<Ticket> {
        self.pending = None;
        if base != self.live.0 || target < base { return None; }
        self.generation = self.generation.checked_add(1)?;
        let t = Ticket { base, target, generation: self.generation };
        self.pending = Some(t);
        Some(t)
    }
    // Caller attests entire bundle including manifest/reuse ledger and fences.
    // Return the old bundle for deferred retirement, or the rejected candidate.
    pub fn at_boundary(&mut self, t: Ticket, built_for: Revision, candidate: B,
                       verified: bool) -> Result<B, B> {
        if self.pending != Some(t) || self.live.0 != t.base ||
           built_for != t.target || !verified { return Err(candidate); }
        self.pending = None;
        Ok(std::mem::replace(&mut self.live, (built_for, candidate)).1)
    }
}
