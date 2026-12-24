// Stand-alone CPU model of immutable whole-page admission. No V imports.
// The issuer has a single owner. Workers may only build a Ready value.
use std::{
    num::NonZeroU64,
    sync::{
        atomic::{AtomicU64, Ordering},
        Arc,
    },
};
// Process-local allocation survives scene-owner replacement. Epoch is never
// persisted, and the unique Arc ticket is also checked at publication.
static NEXT_UPLOAD: AtomicU64 = AtomicU64::new(0);
fn reserve(clock: &AtomicU64) -> Option<NonZeroU64> {
    let prior = clock
        .try_update(Ordering::Relaxed, Ordering::Relaxed, |n| n.checked_add(1))
        .ok()?;
    NonZeroU64::new(prior.checked_add(1)?)
}
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
#[repr(u8)]
enum Key {
    F,
    Six,
    Nine,
}
#[derive(Clone)]
struct Inputs {
    // These tokens model immutable objects, not real driver buffers.
    generation: NonZeroU64,
    geometry: Arc<Page>,
    vertex: Arc<()>,
    index: Arc<()>,
    material: Arc<()>,
    tiles: Arc<()>,
}
#[derive(Clone)]
struct Pipeline {
    period: u8,
    frozen: &'static str,
    candidate: &'static str,
    entry: [Option<&'static str>; 3],
}
const LIBS: [(&str, &str); 2] = [
    (
        "d9148967f64ce605b3cbac2dcfeda91934b2ad2a6ac4b8209141c321d0a47378",
        "a032a5f30f7a474c362fa30228bf74a83eba2b7948996c470684ea3ecf71c308",
    ),
    (
        "01fbce1ec3ab591e1ca28dbb06c6e46411f6638687c8a4c2bae5d0ae5bff2fdc",
        "e32005b152c1ba09e3a4b0ed95d9d9a10eccb22dea075e4150f761c053c7e464",
    ),
];
const NAMES: [Option<&str>; 3] = [Some("facade_fs"), Some("d1_six_fs"), Some("d1_nine_fs")];
impl Pipeline {
    fn model(period: u8) -> Self {
        let (frozen, candidate) = LIBS[period as usize];
        Pipeline {
            period,
            frozen,
            candidate,
            entry: NAMES,
        }
    }
    fn complete(&self, period: u8) -> bool {
        self.period == period
            && LIBS.get(period as usize) == Some(&(self.frozen, self.candidate))
            && self.entry == NAMES
    }
}
#[derive(Clone)]
struct Scene {
    epoch: NonZeroU64,
    pages: Vec<Arc<Inputs>>,
    // Material resources, baked light + shadows, reflection, indirect light,
    // RT scene and its hit table. Every dependency belongs to this publication.
    domains: [Arc<NonZeroU64>; 6],
    pipes: [Arc<Pipeline>; 2],
}
#[derive(Clone, Copy)]
enum Pass {
    Main,
    Map,
    Preview,
    Reflection,
    Shadow,
    Init,
    GP,
}
#[derive(Clone, Copy)]
struct Frame {
    pass: Pass,
    period: u8,
    arc07: bool,
    quality: u8,
    weather: u8,
    hardware_rt: bool,
    spatial: bool,
    alternate_geometry: bool,
    edit_pending: bool,
    enabled: bool,
}
impl Default for Frame {
    fn default() -> Self {
        Self {
            pass: Pass::Main,
            period: 0,
            arc07: true,
            quality: 1,
            weather: 0,
            hardware_rt: true,
            spatial: true,
            alternate_geometry: false,
            edit_pending: false,
            enabled: false,
        }
    }
}
impl Scene {
    fn consistent(&self) -> bool {
        !self.pages.is_empty()
            && self.domains.iter().all(|x| **x == self.epoch)
            && self
                .pipes
                .iter()
                .enumerate()
                .all(|(j, p)| p.complete(j as u8))
            && self.pages.iter().enumerate().all(|(j, p)| {
                let g = &p.geometry;
                p.generation == self.epoch
                    && g.id.page == j + 1
                    && g.id.n > 0
                    && matches!(g.id.w, 2 | 4)
                    && g.mats.len() == g.id.n as usize
                    && g.ends.len() == g.tiles.len()
                    && g.ends.last().copied() == Some(g.id.n)
            })
    }
    fn same_resources(&self, live: &Self) -> bool {
        self.epoch == live.epoch
            && self.pages.len() == live.pages.len()
            && self
                .domains
                .iter()
                .zip(&live.domains)
                .all(|(a, b)| Arc::ptr_eq(a, b))
            && self
                .pipes
                .iter()
                .zip(&live.pipes)
                .all(|(a, b)| Arc::ptr_eq(a, b))
            && self.pages.iter().zip(&live.pages).all(|(a, b)| {
                a.generation == b.generation
                    && Arc::ptr_eq(&a.geometry, &b.geometry)
                    && Arc::ptr_eq(&a.vertex, &b.vertex)
                    && Arc::ptr_eq(&a.index, &b.index)
                    && Arc::ptr_eq(&a.material, &b.material)
                    && Arc::ptr_eq(&a.tiles, &b.tiles)
            })
    }
}
#[derive(Clone)]
struct Ticket(Arc<Scene>);
#[derive(Clone)]
struct Ready {
    ticket: Ticket,
    keys: Box<[Key]>,
}
impl Ticket {
    fn build(self) -> Option<Ready> {
        if !self.0.consistent() {
            return None;
        }
        let keys = self.0.pages.iter().map(|p| p.geometry.classify()).collect();
        Some(Ready { ticket: self, keys })
    }
}
#[derive(Default)]
struct Issuer {
    high: u64,
    pending: Option<Ticket>,
    published: Option<Ready>,
    poisoned: bool,
}
impl Issuer {
    fn begin(&mut self, geometry: &[Arc<Page>]) -> Option<Ticket> {
        self.start(geometry, reserve(&NEXT_UPLOAD))
    }
    fn start(&mut self, geometry: &[Arc<Page>], reserved: Option<NonZeroU64>) -> Option<Ticket> {
        if self.poisoned {
            return None;
        }
        self.pending = None;
        let Some(epoch) = reserved.filter(|e| e.get() > self.high) else {
            self.poisoned = true;
            return None;
        };
        self.high = epoch.get();
        let pages = geometry
            .iter()
            .map(|g| {
                Arc::new(Inputs {
                    generation: epoch,
                    geometry: Arc::clone(g),
                    vertex: Arc::new(()),
                    index: Arc::new(()),
                    material: Arc::new(()),
                    tiles: Arc::new(()),
                })
            })
            .collect();
        let ticket = Ticket(Arc::new(Scene {
            epoch,
            pages,
            domains: std::array::from_fn(|_| Arc::new(epoch)),
            pipes: std::array::from_fn(|j| Arc::new(Pipeline::model(j as u8))),
        }));
        self.pending = Some(ticket.clone());
        Some(ticket)
    }
    fn commit(&mut self, ready: Ready, live: &Scene) -> bool {
        let source = &ready.ticket.0;
        if self.poisoned
            || self
                .pending
                .as_ref()
                .is_none_or(|x| !Arc::ptr_eq(&x.0, source))
            || source.epoch.get() != self.high
            || self
                .published
                .as_ref()
                .is_some_and(|q| q.ticket.0.epoch >= source.epoch)
            || !live.consistent()
            || !source.same_resources(live)
            || ready.keys.len() != source.pages.len()
            || ready
                .keys
                .iter()
                .zip(&source.pages)
                .any(|(k, p)| *k != p.geometry.classify())
        {
            return false;
        }
        self.published = Some(ready);
        self.pending = None;
        true
    }
    // The immutable borrow spans the complete submit callback. It prevents
    // a concurrent begin/commit on this issuer between preflight and emission.
    // A retained scene models release after the last in-flight frame completes.
    fn issue(&self, live: &Scene, f: Frame, emit: impl FnOnce(&[Key])) -> Option<Arc<Scene>> {
        if self.poisoned
            || self.pending.is_some()
            || !f.enabled
            || !matches!(f.pass, Pass::Main)
            || !f.arc07
            || f.quality != 1
            || f.weather != 0
            || !f.hardware_rt
            || !f.spatial
            || f.alternate_geometry
            || f.edit_pending
            || f.period > 1
        {
            return None;
        }
        let r = self.published.as_ref()?;
        let s = &r.ticket.0;
        if self.high != s.epoch.get()
            || !live.consistent()
            || !s.same_resources(live)
            || !live.pipes[f.period as usize].complete(f.period)
            || r.keys.len() != live.pages.len()
        {
            return None;
        }
        emit(&r.keys);
        Some(Arc::clone(s))
    }
}
impl Issuer {
    // Exactly one callback. The existing pass owns its own snapshot and
    // fallback policy (including the previous complete scene while editing).
    // Never call the new entry points and then replay the same draws in F.
    fn dispatch(
        &self,
        live: &Scene,
        frame: Frame,
        custom: impl FnOnce(&[Key]),
        baseline: impl FnOnce(),
    ) -> Option<Arc<Scene>> {
        let result = self.issue(live, frame, custom);
        if result.is_none() {
            baseline()
        }
        result
    }
}
