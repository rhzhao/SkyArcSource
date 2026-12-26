// Mac Dev flight geometry, including KeyL reconstruction on the renderer thread.
use std::{cell::RefCell, marker::PhantomData, rc::Rc};
use wgpu::{self as w, BufferUsages as U, Features as F};
const MIN: u64 = 256 * 1024;

fn supported(backend: w::Backend, kind: w::DeviceType, available: F) -> bool {
    backend == w::Backend::Metal
        && kind == w::DeviceType::IntegratedGpu
        && available.contains(F::MAPPABLE_PRIMARY_BUFFERS)
}

pub(super) async fn request(
    instance: &w::Instance,
    surface: Option<&w::Surface<'static>>,
) -> (w::Adapter, w::Device, w::Queue) {
    let options = w::RequestAdapterOptions {
        compatible_surface: surface,
        power_preference: w::PowerPreference::HighPerformance,
        force_fallback_adapter: false,
    };
    let adapter = instance.request_adapter(&options).await.expect("No compatible native GPU found");
    let info = adapter.get_info();
    let available = adapter.features();
    let adapter = if supported(info.backend, info.device_type, available) {
        let desc = w::DeviceDescriptor {
            required_features: F::MAPPABLE_PRIMARY_BUFFERS,
            ..w::DeviceDescriptor::default()
        };
        match adapter.request_device(&desc, None).await {
            Ok((device, queue)) => return (adapter, device, queue),
            Err(error) => {
                // Adapter::request_device is single use. Recover only before
                // any resource creation, priming or queue submission.
                eprintln!("[UPLOAD261] mode=Ordinary reason=optional-request-error error={error}");
                drop(adapter);
                instance.request_adapter(&options).await.expect("No compatible native GPU found")
            }
        }
    } else {
        eprintln!("[UPLOAD261] mode=Ordinary reason=unsupported backend={:?} kind={:?} mappable={}",
                  info.backend, info.device_type, available.contains(F::MAPPABLE_PRIMARY_BUFFERS));
        adapter
    };
    let (device, queue) = adapter.request_device(&w::DeviceDescriptor::default(), None).await.unwrap();
    (adapter, device, queue)
}

#[derive(Clone, Copy, Default, Debug)]
struct Counts {
    bytes: [u64; 3],
    b_bytes: [u64; 3],
    count: usize,
}
fn stream(label: &str, bytes: u64, usage: U) -> Option<usize> {
    if bytes < MIN {
        return None;
    }
    // Exact masks. Exclude uniforms, frame history, queue updates, indirect
    // commands, writable storage, recovery state, readback and output buffers.
    match label {
        "B261 facades" | "World survey" | "Facade" | "vertices" | "Street canopies"
            if usage == U::VERTEX => Some(0),
        "B261 original indices" | "B261 batched original" | "local indices" | "indices"
            if usage == U::INDEX => Some(1),
        "B261 cluster indices" | "B261 clusters" | "B261 leaf recovery" | "B261 cut groups"
        | "City reflection grid" | "Aircraft reflection trees" if usage == U::STORAGE => Some(2),
        _ => None,
    }
}

// Scope the decision to the *synchronous constructor* on the current thread.
// Nested constructors restore the caller's device even on early return.
type Session = (w::Device, Counts, Ledger);
thread_local! {
    static ACTIVE: RefCell<Option<Session>> = const { RefCell::new(None) };
}
#[must_use]
pub(super) struct Build {
    generation: Option<Arc<()>>,
    previous: Option<Session>,
    local: PhantomData<Rc<()>>,
}
impl Build {
    pub(super) fn begin(device: &w::Device) -> Self {
        let next = device.features().contains(F::MAPPABLE_PRIMARY_BUFFERS)
            .then(|| (device.clone(), Counts::default(), Ledger::default()));
        let generation = next.as_ref().map(|(_, _, ledger)| ledger.generation.clone());
        let previous = ACTIVE.with(|slot| slot.replace(next));
        Self { generation, previous, local: PhantomData }
    }
    pub(super) fn finish(self, renderer: &mut super::Renderer, requested: bool) {
        let mut current = ACTIVE.with(|slot| slot.take());
        if super::k22_fault("seal") {
            if let Some((_, _, ledger)) = current.as_mut() { ledger.generation = Arc::new(()); }
        }
        let generation_ok = match (&self.generation, &current) {
            (Some(id), Some((_, _, ledger))) => Arc::ptr_eq(id, &ledger.generation),
            (None, None) => true,
            _ => false,
        };
        drop(self);
        let published = renderer.b261.is_some();
        let (valid, ledger) = match current {
            Some((_, c, book)) => {
                let valid = generation_ok && published
                    && c.b_bytes.iter().zip(c.bytes).all(|(&b, total)| b > 0 && total > b);
                eprintln!("[UPLOAD261] mode=Shared admitted={valid} published={published} count={} v={} i={} s={} bv={} bi={} bs={}",
                          c.count,c.bytes[0],c.bytes[1],c.bytes[2],c.b_bytes[0],c.b_bytes[1],c.b_bytes[2]);
                (valid, book)
            }
            None => {
                eprintln!("[UPLOAD261] mode=Ordinary admitted=false published={published} reason=default-device");
                (false, Ledger::default())
            }
        };
        let result = if !requested {
            Err("not_requested")
        } else if !generation_ok {
            Err("binding_mismatch")
        } else if let Some(candidate) = renderer.e2_filter.as_ref() {
            if candidate.bound(&renderer.land, &renderer.places) {
                ledger.activate(candidate.seal(), published, valid)
            } else { Err("binding_mismatch") }
        } else { Err("filter_failed") };
        let (route, reason) = match result {
            Ok(path) => (path, "ok"),
            Err(why) => {
                // Both the Filter and its optional depth pipeline must leave
                // together before this Renderer can be observed by any draw.
                renderer.invalidate_e2_world();
                ("off", why)
            }
        };
        eprintln!("[E2_SEALED_R12] route={route} b261={published} published={} reason={reason}",
                  renderer.e2_filter.is_some());
        #[cfg(all(test, target_os = "macos"))]
        if let Some(f) = renderer.e2_filter.as_ref() { f.ready(renderer.places.len()); }
    }
}
impl Drop for Build {
    fn drop(&mut self) {
        ACTIVE.with(|slot| slot.replace(self.previous.take()));
    }
}
pub(super) fn usage(device: &w::Device, label: &str, bytes: u64, usage: U) -> U {
    let Some(i) = stream(label, bytes, usage) else { return usage };
    ACTIVE.with(|slot| {
        let mut session = slot.borrow_mut();
        let Some((active, c, _)) = session.as_mut() else { return usage };
        if &*active != device {
            return usage;
        }
        c.bytes[i] += bytes;
        if label.starts_with("B261 ") {
            c.b_bytes[i] += bytes;
        }
        c.count += 1;
        usage | U::MAP_WRITE
    })
}

// E2_SEALED_R12. One build, one device, one use. Only the two constructors
// below can enter this private ledger. No imported buffer can be registered.
use std::sync::{Arc, atomic::{AtomicBool, Ordering}};

#[derive(Clone, Copy, PartialEq, Eq)]
enum Origin { Survey, Original, District, Batch, BaseIndex, PageIndex }

struct Entry {
    handle: w::Buffer,
    origin: Origin,
    usage: U,
    bytes: u64,
}

#[derive(Default)]
struct Ledger {
    entries: Vec<Entry>,
    closed: bool,
    generation: Arc<()>,
    pending: Option<(bool, std::sync::Weak<AtomicBool>)>,
}

pub(super) struct Seal(Arc<AtomicBool>);
impl Seal {
    pub(super) fn live(&self) -> bool { self.0.load(Ordering::Acquire) }
}

impl Ledger {
    fn activate(
        self, key: Option<&Seal>, b261: bool, admitted: bool,
    ) -> Result<&'static str, &'static str> {
        // A weak receipt cannot keep an abandoned candidate alive. Successful
        // publication requires the exact token held by this renderer's Filter.
        let Some(key) = key else {
            return if self.pending.is_none() && !self.closed { Ok("immutable") }
                else { Err("binding_mismatch") };
        };
        let (expected, reference) = self.pending.ok_or("binding_mismatch")?;
        let flag = reference.upgrade().ok_or("binding_mismatch")?;
        if !self.closed || expected != b261 || !Arc::ptr_eq(&flag, &key.0) || key.live() {
            return Err("binding_mismatch");
        }
        if b261 && !admitted { return Err("not_admitted"); }
        // Original city admission has its own complete proof; the B261
        // aggregate upload counts cannot certify the original city or vice versa.
        flag.store(true, Ordering::Release);
        Ok(if b261 { "shared" } else { "original" })
    }

    fn member(&self, h: &w::Buffer, role: Origin, basic: U) -> bool {
        if h.usage() != basic && h.usage() != (basic | U::MAP_WRITE) { return false; }
        self.entries.iter().any(|e| {
            &e.handle == h && e.origin == role && e.usage == basic && e.bytes == h.size()
        })
    }
}

fn completed(d: &w::Device, label: &str, bytes: u64, base: U, handle: &w::Buffer) {
    let expected = if bytes < MIN { base } else { base | U::MAP_WRITE };
    if handle.usage() != expected || bytes == 0
        || bytes.next_multiple_of(w::COPY_BUFFER_ALIGNMENT) != handle.size() { return; }
    let origin = match (label, stream(label, bytes.max(MIN), base)) {
        ("World survey", Some(0)) => Origin::Survey,
        ("Facade", Some(0)) => Origin::District,
        ("indices" | "local indices", Some(1)) => Origin::Original,
        ("B261 facades", Some(0)) => Origin::Batch,
        ("B261 original indices", Some(1)) => Origin::BaseIndex,
        ("B261 batched original", Some(1)) => Origin::PageIndex,
        _ => return,
    };
    ACTIVE.with(|slot| {
        let mut active = slot.borrow_mut();
        let Some((device, _, book)) = active.as_mut() else { return; };
        if &*device == d && !book.closed {
            book.entries.push(Entry { handle: handle.clone(), origin, usage: base, bytes: handle.size() });
        }
    });
}

// Only synchronous initialization. The returned buffer has no outstanding
// mapping. Private completed() is called before any handle escapes.
pub(super) fn initial_array<T: bytemuck::Pod>(
    d: &w::Device, label: &str, data: &[T], base: U,
) -> w::Buffer {
    use wgpu::util::DeviceExt;
    let bytes = std::mem::size_of_val(data) as u64;
    let usage = usage(d, label, bytes, base);
    let buffer = d.create_buffer_init(&w::util::BufferInitDescriptor {
        label: Some(label),
        contents: bytemuck::cast_slice(data),
        usage,
    });
    completed(d, label, bytes, base, &buffer);
    buffer
}

pub(super) fn initial_packed<S, T: bytemuck::Pod>(
    d: &w::Device, label: &str, base: U, src: &[S], encode: impl Fn(&S) -> T,
) -> w::Buffer {
    let bytes = (src.len() * std::mem::size_of::<T>()) as u64;
    let size = bytes.next_multiple_of(w::COPY_BUFFER_ALIGNMENT);
    let usage = usage(d, label, size, base);
    let buffer = d.create_buffer(&w::BufferDescriptor {
        size, label: Some(label), usage, mapped_at_creation: size > 0,
    });
    if size > 0 {
        let mut mapped = buffer.slice(..).get_mapped_range_mut();
        let (payload, padding) = mapped.split_at_mut(bytes as usize);
        for (target, item) in bytemuck::cast_slice_mut::<u8, T>(payload).iter_mut().zip(src) {
            *target = encode(item);
        }
        padding.fill(0);
        drop(mapped);
        buffer.unmap();
        completed(d, label, size, base, &buffer);
    }
    buffer
}


// Release tentative B geometry before startup::settle allocates replay pages.
pub(super) fn discard_plan(d: &w::Device) {
    ACTIVE.with(|slot| {
        let mut active = slot.borrow_mut();
        let Some((device, _, book)) = active.as_mut() else { return; };
        if &*device == d && !book.closed {
            book.entries.retain(|e| matches!(e.origin, Origin::Survey | Origin::District | Origin::Original));
        }
    });
}

// E2_SEALED_R12. Capture only ordinary geometry at the typed call sites.
// A completed upload label by itself cannot establish page order or ownership.
struct Original {
    v: w::Buffer,
    i: w::Buffer,
    format: w::IndexFormat,
    len: u32,
}
impl Original {
    fn copy(g: &super::Geometry) -> Self {
        Self { v: g.v.clone(), i: g.i.clone(), format: g.index_format, len: g.len }
    }
    fn matches(&self, g: &super::Geometry) -> bool {
        self.v == g.v && self.i == g.i && self.format == g.index_format && self.len == g.len
    }
}
#[derive(Default)]
pub(super) struct Originals {
    ground: Option<Original>,
    base: Option<Original>,
    districts: Vec<Original>,
    invalid: bool,
}
impl Originals {
    pub(super) fn ground(&mut self, g: &super::Geometry) {
        self.invalid |= self.ground.replace(Original::copy(g)).is_some() || g.facade || g.tiles.is_empty();
    }
    pub(super) fn base(&mut self, g: &super::Geometry) {
        self.invalid |= self.base.replace(Original::copy(g)).is_some() || g.facade || !g.tiles.is_empty();
    }
    pub(super) fn district(&mut self, id: usize, g: &super::Geometry) {
        if id != self.districts.len() + 1 || id > 22 || !g.facade {
            self.invalid = true;
            return;
        }
        self.districts.push(Original::copy(g));
    }
    fn matches(&self, land: &super::Geometry, places: &[super::Geometry]) -> bool {
        !self.invalid && self.districts.len() == 22 && places.len() == 23
            && self.ground.as_ref().is_some_and(|g| g.matches(land))
            && self.base.as_ref().is_some_and(|g| g.matches(&places[0]))
            && self.districts.iter().zip(&places[1..]).all(|(p, g)| p.matches(g))
    }
}

pub(super) type Owners = (bool, Vec<(w::Buffer, w::Buffer)>);
pub(super) fn certify(
    d: &w::Device,
    published: bool,
    owners: Option<&Owners>,
    original: &Originals,
    land: &super::Geometry,
    places: &[super::Geometry],
) -> Option<Seal> {
    ACTIVE.with(|slot| {
        let mut active = slot.borrow_mut();
        let (device, _, book) = active.as_mut()?;
        if book.closed || &*device != d { return None; }
        book.closed = true;
        if places.len() != 23 || land.facade || land.tiles.is_empty()
            || places[0].scenery.len() != 628 || !places[0].tiles.is_empty() { return None; }
        let mixed = if published {
            let (mixed, frozen) = owners?;
            if frozen.len() != 24 || !std::iter::once(land).chain(places.iter())
                .map(|g| (&g.v, &g.i)).eq(frozen.iter().map(|(v, i)| (v, i))) {
                return None;
            }
            *mixed
        } else {
            if owners.is_some() || !original.matches(land, places) { return None; }
            false
        };
        for (pos, g) in std::iter::once(land).chain(places.iter()).enumerate() {
            if g.facade != (pos >= 2) { return None; }
            let (vr, ir) = match pos {
                0 => (Origin::Survey, Origin::Original),
                1 if !mixed => (Origin::Survey, Origin::Original),
                1 => (Origin::Batch, Origin::BaseIndex),
                _ if published => (Origin::Batch, Origin::PageIndex),
                _ => (Origin::District, Origin::Original),
            };
            let step = if g.index_format == w::IndexFormat::Uint32 { 4 } else { 2 };
            if g.len == 0 || g.v.size() == 0
                || (u64::from(g.len) * step).next_multiple_of(w::COPY_BUFFER_ALIGNMENT) != g.i.size()
                || !book.member(&g.v, vr, U::VERTEX) || !book.member(&g.i, ir, U::INDEX) {
                return None;
            }
        }
        book.entries.clear();
        let live = Arc::new(AtomicBool::new(false));
        book.pending = Some((published, Arc::downgrade(&live)));
        Some(Seal(live))
    })
}
