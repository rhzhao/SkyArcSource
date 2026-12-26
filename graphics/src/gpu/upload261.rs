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
    previous: Option<Session>,
    local: PhantomData<Rc<()>>,
}
impl Build {
    pub(super) fn begin(device: &w::Device) -> Self {
        let next = device.features().contains(F::MAPPABLE_PRIMARY_BUFFERS)
            .then(|| (device.clone(), Counts::default(), Ledger::default()));
        let previous = ACTIVE.with(|slot| slot.replace(next));
        Self { previous, local: PhantomData }
    }
    pub(super) fn finish(self, published: bool) {
        let current = ACTIVE.with(|slot| slot.take());
        drop(self);
        let Some((_, c, ledger)) = current else {
            eprintln!("[UPLOAD261] mode=Ordinary admitted=false published={published} reason=default-device");
            return;
        };
        let valid = published && c.b_bytes.iter().zip(c.bytes).all(|(&b, total)| b > 0 && total > b);
        ledger.finish(valid);
        
    #[cfg(all(test,feature="dev",target_os="macos",not(any(feature="survey143",feature="apple-native"))))] crate::gpu::mem261::sizes("upload.direct",c.bytes[0],c.bytes[1],c.bytes[2]);

    #[cfg(all(test,feature="dev",target_os="macos",not(any(feature="survey143",feature="apple-native"))))] crate::gpu::mem261::sizes("upload.b261",c.b_bytes[0],c.b_bytes[1],c.b_bytes[2]);

    #[cfg(all(test,feature="dev",target_os="macos",not(any(feature="survey143",feature="apple-native"))))] crate::gpu::mem261::sizes("upload.settled",c.count as u64,u64::from(published),u64::from(valid));
eprintln!("[UPLOAD261] mode=Shared admitted={valid} published={published} count={} v={} i={} s={} bv={} bi={} bs={}",
                  c.count,c.bytes[0],c.bytes[1],c.bytes[2],c.b_bytes[0],c.b_bytes[1],c.b_bytes[2]);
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

// E2_SEALED_R11. One build, one device, one use. Only the two constructors
// below can enter this private ledger. No imported buffer can be registered.
use std::sync::{Arc, atomic::{AtomicBool, Ordering}};

#[derive(Clone, Copy, PartialEq, Eq)]
enum Origin { Survey, Original, Batch, BaseIndex, PageIndex }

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
    pending: Option<Arc<AtomicBool>>,
}

pub(super) struct Seal(Arc<AtomicBool>);
impl Seal {
    pub(super) fn live(&self) -> bool { self.0.load(Ordering::Acquire) }
}

impl Ledger {
    fn finish(self, admitted: bool) {
        if let Some(flag) = self.pending {
            // A dropped or failed constructor never turns a provisional
            // certificate into a live one. No renderer is visible before finish.
            if admitted { flag.store(true, Ordering::Release); }
            #[cfg(test)]
            eprintln!("[E2_SEALED_R11] published={admitted}");
        }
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

pub(super) type Owners = (bool, Vec<(w::Buffer, w::Buffer)>);

pub(super) fn certify(
    d: &w::Device,
    published: bool,
    owners: Option<&Owners>,
    land: &super::Geometry,
    places: &[super::Geometry],
) -> Option<Seal> {
    ACTIVE.with(|slot| {
        let mut active = slot.borrow_mut();
        let (device, _, book) = active.as_mut()?;
        if book.closed || &*device != d { return None; }
        book.closed = true;
        let (mixed, frozen) = owners?;
        let mixed = *mixed;
        if !published || frozen.len() != 24 || places.len() != 23
            || !std::iter::once(land).chain(places.iter()).map(|g| (&g.v, &g.i))
                .eq(frozen.iter().map(|(v, i)| (v, i))) { return None; }
        if land.facade || land.tiles.is_empty() || places[0].scenery.len() != 628 || !places[0].tiles.is_empty() { return None; }
        for (pos, g) in std::iter::once(land).chain(places.iter()).enumerate() {
            let (vr, ir) = match pos {
                0 => (Origin::Survey, Origin::Original),
                1 if !mixed => (Origin::Survey, Origin::Original),
                1 => (Origin::Batch, Origin::BaseIndex),
                _ => (Origin::Batch, Origin::PageIndex),
            };
            let step = if g.index_format == w::IndexFormat::Uint32 { 4 } else { 2 };
            if g.len == 0 || g.v.size() == 0
                || (u64::from(g.len) * step).next_multiple_of(w::COPY_BUFFER_ALIGNMENT) != g.i.size()
                || !book.member(&g.v, vr, U::VERTEX) || !book.member(&g.i, ir, U::INDEX) {
                return None;
            }
        }
        // Filter::uploads takes its own strong references to these exact
        // bindings. Batch vertex aliases are expected, original indices are
        // checked against the published B261 page at their specific ordinal.
        book.entries.clear();
        let live = Arc::new(AtomicBool::new(false));
        book.pending = Some(live.clone());
        Some(Seal(live))
    })
}
