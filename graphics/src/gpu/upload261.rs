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
    protect: bool,
    mirror: Option<bool>,
    kept: [u64; 2],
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
type Session = (w::Device, Counts);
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
            .then(|| (device.clone(), Counts::default()));
        let previous = ACTIVE.with(|slot| slot.replace(next));
        Self { previous, local: PhantomData }
    }
    pub(super) fn finish(self, published: bool) {
        let current = ACTIVE.with(|slot| slot.take());
        drop(self);
        let Some((_, c)) = current else {
            eprintln!("[UPLOAD261] mode=Ordinary admitted=false published={published} reason=default-device");
            return;
        };
        let valid = published && match c.mirror {
            Some(ok) => ok && !c.protect && c.kept.iter().all(|&n| n > 0)
                && c.b_bytes[..2] == [0, 0] && c.b_bytes[2] > 0 && c.bytes[2] > c.b_bytes[2]
                && c.bytes[0] > 0 && c.bytes[1] > 0,
            None => c.b_bytes.iter().zip(c.bytes).all(|(&b, total)| b > 0 && total > b),
        };
        eprintln!("[UPLOAD261 mirror] requested={} active={} private_v={} private_i={}",
                  c.mirror.is_some(), c.mirror.unwrap_or(false), c.kept[0], c.kept[1]);
        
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
// Only a synchronous E2 geometry build marks the land and places V/I.
// This includes provisional B bindings and the ordinary replay on rejection.
// Street canopies and read-only storage are not returned by E2 buffers().
pub(super) fn begin_mirror(device: &w::Device, enabled: bool) {
    ACTIVE.with(|slot| {
        if let Some((d, c)) = slot.borrow_mut().as_mut() {
            if &*d == device && enabled {
                c.protect = true;
                c.mirror = Some(false);
            }
        }
    });
}
pub(super) fn end_mirror(device: &w::Device, accepted: bool) {
    ACTIVE.with(|slot| {
        if let Some((d, c)) = slot.borrow_mut().as_mut() {
            if &*d == device && c.protect {
                c.protect = false;
                c.mirror = Some(accepted);
            }
        }
    });
}
pub(super) fn usage(device: &w::Device, label: &str, bytes: u64, usage: U) -> U {
    let Some(i) = stream(label, bytes, usage) else { return usage };
    ACTIVE.with(|slot| {
        let mut session = slot.borrow_mut();
        let Some((active, c)) = session.as_mut() else { return usage };
        if &*active != device {
            return usage;
        }
        if c.protect && i < 2 && label != "Street canopies" {
            c.kept[i] += bytes;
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
