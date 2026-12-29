//! Rust presentation on CAMetalLayer. All scene passes go directly to Metal.
use super::{
    fx::Scaler,
    pipeline::{self, COLOR},
    scene::{Scene, Targets},
};
use crate::session::{Sample, Session};
use core_graphics_types::geometry::CGSize;
use foreign_types::ForeignType;
use glam::{Mat4, Vec3};
use metal::*;
use objc::{msg_send, runtime::Object, sel, sel_impl};
use std::collections::VecDeque;
use std::sync::{
    atomic::{AtomicU64, Ordering},
    mpsc::{self, Receiver},
    Arc, Condvar, Mutex,
};
/// Serializes a single BLAS submission with the foreground transition.
/// Never hold the lifecycle lock across GPU work, allocation or compaction.
#[derive(Default)]
struct BuildState {
    suspended: bool,
    closed: bool,
    submitted: Option<CommandBuffer>,
}
#[derive(Clone, Default)]
pub(super) struct Gate(Arc<(Mutex<BuildState>, Condvar)>);
impl Gate {
    #[cfg(skyarc_t2)]
    // Only a check or a single CPU publication belongs in this critical
    // section. No pipeline creation, object release or GPU work under lock.
    // A weak destination can disappear even without a foreground signal.
    pub(super) fn while_active<T>(
        &self,
        alive: impl Fn() -> bool,
        apply: impl FnOnce() -> T,
    ) -> Option<T> {
        let (lock, wake) = &*self.0;
        let mut state = lock.lock().unwrap();
        while !state.closed && alive() {
            if !state.suspended {
                return Some(apply());
            }
            state = wake
                .wait_timeout(state, std::time::Duration::from_millis(200))
                .unwrap()
                .0;
        }
        None
    }
    pub fn commit(&self, cmd: &CommandBufferRef) -> Result<(), String> {
        let (lock, wake) = &*self.0;
        let mut state = wake
            .wait_while(lock.lock().unwrap(), |s| s.suspended && !s.closed)
            .unwrap();
        if state.closed {
            return Err("renderer closed".into());
        }
        state.submitted = Some(cmd.to_owned());
        cmd.commit();
        drop(state);
        cmd.wait_until_completed();
        lock.lock().unwrap().submitted = None;
        Ok(())
    }
    pub(super) fn set_active(&self, active: bool) {
        let (lock, wake) = &*self.0;
        let mut state = lock.lock().unwrap();
        state.suspended = !active;
        let last = state.submitted.clone();
        drop(state);
        if active {
            wake.notify_all();
        } else if let Some(cmd) = last {
            // iOS requires submissions to be scheduled before suspension,
            // not completed. The build worker owns the completion wait.
            cmd.wait_until_scheduled();
        }
    }
    pub(super) fn close(&self) {
        let (lock, wake) = &*self.0;
        lock.lock().unwrap().closed = true;
        wake.notify_all();
    }
}
#[cfg(all(test, skyarc_t2))]
#[test]
fn clear_publication_obeys_suspend_close_and_scene_retirement() {
    use std::time::Duration;
    enum Exit { Resume, Close, Retire }
    for reason in [Exit::Resume, Exit::Close, Exit::Retire] {
        let gate = Gate::default();
        gate.set_active(false);
        let slot = Arc::new(std::sync::OnceLock::<u32>::new());
        let target = Arc::downgrade(&slot);
        let other = gate.clone();
        let (tx, rx) = mpsc::channel();
        let job = std::thread::spawn(move || {
            other.while_active(
                || { let _ = tx.send(()); target.strong_count() > 0 },
                || target.upgrade().unwrap().set(305).unwrap(),
            )
        });
        rx.recv_timeout(Duration::from_secs(3)).unwrap();
        assert!(slot.get().is_none());
        let publish = matches!(reason, Exit::Resume);
        match reason {
            Exit::Resume => gate.set_active(true),
            Exit::Close => gate.close(),
            Exit::Retire => drop(slot),
        }
        assert_eq!(job.join().unwrap().is_some(), publish);
    }
}

impl Drop for Renderer {
    fn drop(&mut self) {
        #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
        self.abort_labs("renderer_drop");
        self.gate.close();
    }
}
pub(super) fn shared(d: &DeviceRef, bytes: u64) -> Result<Buffer, String> {
    unsafe {
        let raw: *mut Object = msg_send![d, newBufferWithLength:bytes options:MTLResourceOptions::StorageModeShared.bits()];
        if raw.is_null() {
            Err(format!("Metal shared allocation of {bytes} bytes failed"))
        } else {
            Ok(Buffer::from_ptr(raw.cast()))
        }
    }
}

pub(super) fn buffer(d: &DeviceRef, bytes: &[u8]) -> Option<Buffer> {
    if bytes.is_empty() {
        return None;
    }
    unsafe {
        let raw: *mut Object = msg_send![d,newBufferWithBytes:bytes.as_ptr() length:bytes.len() options:MTLResourceOptions::StorageModeShared.bits()];
        (!raw.is_null()).then(|| Buffer::from_ptr(raw.cast()))
    }
}
pub(super) fn allocate_texture(d: &DeviceRef, td: &TextureDescriptorRef) -> Option<Texture> {
    unsafe {
        let raw: *mut Object = msg_send![d,newTextureWithDescriptor:td];
        (!raw.is_null()).then(|| Texture::from_ptr(raw.cast()))
    }
}

/// One stream writes once per encoded frame. A slot belongs to the exact
/// command reading it. Keep at most three buffers, including during resize.
#[derive(Default)]
pub(super) struct Uploads(Vec<(Buffer, CommandBuffer)>);
impl Uploads {
    pub fn write(&mut self, d: &DeviceRef, cmd: &CommandBufferRef, bytes: &[u8]) -> Option<Buffer> {
        if bytes.is_empty() {
            return None;
        }
        let idle = self.0.iter().position(|(_, user)| {
            matches!(
                user.status(),
                MTLCommandBufferStatus::Completed | MTLCommandBufferStatus::Error
            )
        });
        let size = bytes.len() as u64;
        if let Some(i) = idle {
            let (dst, user) = &mut self.0[i];
            if dst.length() < size {
                *dst = shared(d, size.next_multiple_of(4096)).ok()?;
            }
            // SAFETY: the sole previous reader retired, and the new buffer
            // owns at least bytes.len() bytes. The CPU source is separate.
            unsafe {
                std::ptr::copy_nonoverlapping(bytes.as_ptr(), dst.contents().cast(), bytes.len());
            }
            *user = cmd.to_owned();
            Some(dst.clone())
        } else if self.0.len() < IN_FLIGHT {
            let dst = shared(d, size.next_multiple_of(4096)).ok()?;
            unsafe {
                std::ptr::copy_nonoverlapping(bytes.as_ptr(), dst.contents().cast(), bytes.len());
            }
            self.0.push((dst.clone(), cmd.to_owned()));
            Some(dst)
        } else {
            // A nonstandard caller with more frames in flight remains safe.
            buffer(d, bytes)
        }
    }
    pub fn cancel(&mut self, cmd: &CommandBufferRef) {
        self.0.retain(|(_, user)| !std::ptr::eq(&**user, cmd));
    }
}

pub(super) struct View {
    pub vp: Mat4,
    pub eye: Vec3,
    pub pose: Sample,
    pub camera: u8,
    pub period: u8,
    pub quality: u8,
    pub preview: bool,
    pub map: bool,
    pub rays: bool,
}
pub(super) fn texture(
    d: &DeviceRef,
    size: [u32; 2],
    fmt: MTLPixelFormat,
    shared: bool,
) -> Option<Texture> {
    let t = TextureDescriptor::new();
    t.set_pixel_format(fmt);
    t.set_width(size[0] as u64);
    t.set_height(size[1] as u64);
    t.set_storage_mode(if shared {
        MTLStorageMode::Shared
    } else {
        MTLStorageMode::Private
    });
    t.set_usage(if shared {
        MTLTextureUsage::ShaderRead
    } else {
        MTLTextureUsage::RenderTarget | MTLTextureUsage::ShaderRead
    });
    allocate_texture(d, &t)
}
/// Most HUD textures alive at once: one per in-flight frame plus the one
/// being written. Bounded so a fast-changing HUD cannot grow memory.
const IN_FLIGHT: usize = 3;
const HUD_SLOTS: usize = IN_FLIGHT + 1;
#[derive(Debug, PartialEq, Eq)]
enum HudPick {
    /// Overwrite this idle slot in place (same size).
    Reuse(usize),
    /// Allocate a new slot.
    Grow,
    /// Reallocate this idle slot at the new size.
    Replace(usize),
    /// Everything is in flight: keep showing the last HUD, retry later.
    Defer,
}
/// Pure slot policy. `slots` is (size, idle) per slot. The current slot is
/// preferred so a static HUD keeps updating one texture.
fn hud_pick(slots: &[([u32; 2], bool)], current: usize, want: [u32; 2]) -> HudPick {
    let fits = |i: &usize| slots[*i] == (want, true);
    if fits(&current) {
        return HudPick::Reuse(current);
    }
    if let Some(i) = (0..slots.len()).find(fits) {
        return HudPick::Reuse(i);
    }
    // Resizing a window must not fill the pool with stale large images.
    if let Some(i) = (0..slots.len()).find(|&i| slots[i].1 && i != current) {
        return HudPick::Replace(i);
    }
    if slots.len() < HUD_SLOTS {
        return HudPick::Grow;
    }
    // Prefer keeping the visible texture; it is replaced only when idle.
    (0..slots.len())
        .filter(|&i| i != current)
        .chain([current])
        .find(|&i| slots[i].1)
        .map_or(HudPick::Defer, HudPick::Replace)
}
struct HudSlot {
    tex: Texture,
    size: [u32; 2],
    /// Committed command buffers that sample `tex` and have not finished.
    users: Vec<CommandBuffer>,
}
impl HudSlot {
    fn idle(&mut self) -> bool {
        self.users.retain(|c| {
            !matches!(
                c.status(),
                MTLCommandBufferStatus::Completed | MTLCommandBufferStatus::Error
            )
        });
        self.users.is_empty()
    }
    fn write(&self, data: &[u8]) {
        let [w, h] = self.size.map(u64::from);
        // Only called on idle slots: no committed GPU work reads `tex`.
        self.tex.replace_region(
            MTLRegion::new_2d(0, 0, w, h),
            0,
            data.as_ptr().cast(),
            4 * w,
        );
    }
}
/// Bounded HUD texture pool. A texture is written by the CPU only when no
/// committed, unfinished command buffer references it.
struct Hud {
    slots: Vec<HudSlot>,
    current: usize,
    /// Latest HUD that could not be uploaded yet (all slots busy or
    /// allocation failed). Only the newest image is kept.
    pending: Option<([u32; 2], Vec<u8>)>,
}
impl Hud {
    fn texture(&self) -> &TextureRef {
        &self.slots[self.current].tex
    }
    fn used_by(&mut self, cmd: &CommandBufferRef) {
        let slot = &mut self.slots[self.current];
        // A flight can submit many frames between two changes of the HUD.
        // Release completed buffers even if the bitmap has not changed.
        slot.idle();
        slot.users.push(cmd.to_owned());
        debug_assert!(slot.users.len() < HUD_SLOTS);
    }
    fn upload(&mut self, d: &DeviceRef, size: [u32; 2], data: &[u8]) -> bool {
        let state: Vec<_> = self.slots.iter_mut().map(|s| (s.size, s.idle())).collect();
        let new = |size| texture(d, size, MTLPixelFormat::BGRA8Unorm, true);
        let i = match hud_pick(&state, self.current, size) {
            HudPick::Reuse(i) => i,
            HudPick::Grow => {
                let Some(tex) = new(size) else { return false };
                self.slots.push(HudSlot {
                    tex,
                    size,
                    users: Vec::new(),
                });
                self.slots.len() - 1
            }
            HudPick::Replace(i) => {
                let Some(tex) = new(size) else { return false };
                self.slots[i] = HudSlot {
                    tex,
                    size,
                    users: Vec::new(),
                };
                i
            }
            HudPick::Defer => return false,
        };
        self.slots[i].write(data);
        self.current = i;
        true
    }
    /// Retries a deferred HUD. Returns true when the visible HUD changed.
    fn retry(&mut self, d: &DeviceRef) -> bool {
        let Some((size, data)) = self.pending.take() else {
            return false;
        };
        if self.upload(d, size, &data) {
            return true;
        }
        self.pending = Some((size, data));
        false
    }
}
// Keep the provenance with the actual submission. A late error may
// belong to a surface that has already been replaced after a resize.
struct Submitted {
    cmd: CommandBuffer,
    #[cfg(skyarc_day_proof)]
    day: super::lab218::DayReceipt,
    #[cfg(skyarc_day_proof)]
    day_readback: Option<super::city294::DayReadback>,
    #[cfg(skyarc_t2)]
    temporal: bool,
    // Queued before the first failed Temporal command was retired. It
    // cannot be counted as a failed retry on the new Spatial surface.
    #[cfg(skyarc_t2)]
    predates_fallback: bool,
}
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
enum Recovery {
    Stop,
    Invalidate,
    #[cfg(skyarc_t2)]
    Spatial,
    Raster,
}
fn recover(code: isize, temporal: bool, predates_fallback: bool) -> Recovery {
    match code {
        4 => Recovery::Stop,
        7 => Recovery::Invalidate,
        _ if predates_fallback => Recovery::Invalidate,
        #[cfg(skyarc_t2)]
        _ if temporal => Recovery::Spatial,
        _ => {
            let _ = temporal;
            Recovery::Raster
        }
    }
}
struct Surface {
    #[cfg(skyarc_t2)]
    wants_t2: bool,
    wants_fx: bool,
    output: [u32; 2],
    input: [u32; 2],
    targets: Targets,
    fx: Option<Scaler>,
}
pub(super) struct Renderer {
    #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
    pub(super) ga3: Option<super::ga3::Run>,
    #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
    pub(super) townleaf: Option<super::scene::TownLeafRun>,
    layer: MetalLayer,
    d: Device,
    q: CommandQueue,
    overlay: RenderPipelineState,
    surface: Option<Surface>,
    ui: Hud,
    scene: Option<Scene>,
    #[cfg(all(feature = "jitter-lab", skyarc_t2))]
    pub(super) pending_leaf_snap: Option<super::j_leaf_snap::Run>,
    pending: Receiver<Scene>,
    gate: Gate,
    pub failed: bool,
    pub disable_rt: bool,
    submitted: VecDeque<Submitted>,
    #[cfg(skyarc_day_proof)]
    last_day_job: super::lab218::DayProgress,
    #[cfg(skyarc_day_proof)]
    day_readback: Option<super::city294::DayReadback>,
    #[cfg(skyarc_day_proof)]
    changed_on_drain: bool,
    #[cfg(skyarc_t2)]
    t2_rejected: bool,
    // Submitted Temporal frames and history resets within the current
    // --check-reflight step. The flight recorder has its own receipts.
    #[cfg(skyarc_t2)]
    pub(super) reflight_temporal: (u64, u64),
    completed: u64,
    errors: u64,
    revoked: bool,
    // Only the explicit re-flight check attaches a presentation counter.
    presented: Option<Arc<AtomicU64>>,
    no_fx: bool,
}
impl Renderer {
    #[cfg(all(feature = "jitter-lab", skyarc_t2))]
    pub(super) fn finish_leaf_snap(&mut self, reason: &str) {
        if let Some(run) = self.pending_leaf_snap.take() { run.finish(reason); }
        if let Some(scene) = &mut self.scene {
            if let Some(run) = scene.leaf_snap.take() {
                scene.invalidate_shadows();
                run.finish(reason);
            }
        }
    }
    #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
    pub(super) fn finish_ga3(&mut self, reason: &str) {
        if let Some(run) = self.ga3.take() {
            run.finish(reason, self.scene.iter().flat_map(Scene::ga3_pages));
        }
        self.finish_townleaf(reason);
    }
    #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
    pub(super) fn finish_townleaf(&mut self, reason: &str) {
        if let Some(run) = self.townleaf.take() { run.finish(reason); }
    }
    pub fn new(
        layer: MetalLayer, observe_present: bool,
        #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
        ga3: Option<super::ga3::Run>,
    ) -> Result<Self, String> {
        let d = Device::system_default().ok_or("Metal unavailable")?;
        let q = d.new_command_queue();
        eprintln!("SkyArc Apple • native Metal • {}", d.name());
        layer.set_device(&d);
        layer.set_pixel_format(COLOR);
        let overlay = pipeline::compose(&d)?;
        let (tx, pending) = mpsc::channel();
        let gate = Gate::default();
        let ui = texture(&d, [1, 1], MTLPixelFormat::BGRA8Unorm, true)
            .ok_or("Cannot allocate blank overlay")?;
        ui.replace_region(
            MTLRegion::new_2d(0, 0, 1, 1),
            0,
            [0u8; 4].as_ptr().cast(),
            4,
        );
        #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
        let capture = ga3.is_some() && super::t2::supported(&d);
        let init_gate = gate.clone();
        let worker = d.clone();
        std::thread::Builder::new()
            .name("SkyArc Metal scene".into())
            .spawn(move || {
                objc::rc::autoreleasepool(|| {
                    match Scene::build_for_renderer(
                        &worker, &worker.new_command_queue(), init_gate,
                        #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
                        capture,
                    ) {
                        Ok(scene) => {
                            let _ = tx.send(scene);
                        }
                        Err(e) => eprintln!("A1 scene error: {e}"),
                    }
                })
            })
            .map_err(|e| e.to_string())?;
        #[cfg(skyarc_day_proof)]
        let day_readback = super::city294::DayReadback::new(&d);
        #[cfg(skyarc_day_proof)]
        if day_readback.is_none() { eprintln!("SkyArc A1 Day proof unavailable"); }
        Ok(Self {
            layer,
            d,
            q,
            overlay,
            surface: None,
            ui: Hud {
                slots: vec![HudSlot {
                    tex: ui,
                    size: [1, 1],
                    users: Vec::new(),
                }],
                current: 0,
                pending: None,
            },
            scene: None,
            #[cfg(all(feature = "jitter-lab", skyarc_t2))]
            pending_leaf_snap: None,
            #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
            ga3,
            pending,
            #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
            townleaf: pipeline::Programs::townleaf_requested().then(Default::default),
            gate,
            failed: false,
            disable_rt: false,
            submitted: VecDeque::new(),
            #[cfg(skyarc_day_proof)]
            last_day_job: Default::default(),
            #[cfg(skyarc_day_proof)]
            day_readback,
            #[cfg(skyarc_day_proof)]
            changed_on_drain: false,
            #[cfg(skyarc_t2)]
            t2_rejected: false,
            #[cfg(skyarc_t2)]
            reflight_temporal: (0, 0),
            completed: 0,
            errors: 0,
            revoked: false,
            presented: observe_present.then(|| Arc::new(AtomicU64::new(0))),
            no_fx: false,
        })
    }
    #[cfg(all(test, feature = "moire-dev", target_os = "macos", skyarc_t2))]
    pub(super) fn checked_temporal(&self) -> Option<bool> {
        let frame = self.submitted.back()?;
        frame.temporal.then(|| {
            self.surface.as_ref().unwrap().targets.t2.as_ref().unwrap().resolved_with_reset()
        })
    }
    pub(super) fn completed_frames(&self) -> u64 {
        self.completed
    }
    pub(super) fn pending_frames(&self) -> u64 {
        self.submitted.len() as u64
    }
    pub(super) fn presented_frames(&self) -> u64 {
        self.presented.as_ref().map_or(0, |n| n.load(Ordering::Relaxed))
    }
    pub(super) fn submission_errors(&self) -> u64 {
        self.errors
    }
    pub(super) fn access_revoked(&self) -> bool {
        self.revoked
    }
    #[cfg(skyarc_t2)]
    pub(super) fn restart_t2(&self) {
        if let Some(t) = self.surface.as_ref().and_then(|s| s.targets.t2.as_ref()) {
            t.restart();
        }
    }
    pub(super) fn reset_history(&mut self) {
        #[cfg(skyarc_t2)]
        self.restart_t2();
        #[cfg(feature = "facade-history")]
        if let Some(scene) = &mut self.scene {
            scene.windows.clear();
        }
    }
    pub fn foreground(&mut self, active: bool) {
        self.gate.set_active(active);
        if !active {
            self.reset_history();
            if let Some(scene) = &self.scene {
                scene.stop_early_uploads();
            }
            self.drain();
            #[cfg(all(feature = "jitter-lab", skyarc_t2))]
            if let Some(scene) = self.scene.as_mut().filter(|s| s.leaf_snap.is_some()) {
                scene.invalidate_shadows();
            }
        }
    }
    pub fn drain(&mut self) {
        for frame in &self.submitted {
            frame.cmd.wait_until_completed();
        }
        // Reap completed commands after the existing foreground/exit wait.
        // Do not retry UI work or start a new scene while suspended.
        #[cfg(skyarc_day_proof)]
        {
            let changed = self.retire_submitted();
            self.changed_on_drain |= changed;
        }
    }
    fn retire_submitted(&mut self) -> bool {
        let mut changed = false;
        while let Some(frame) = self.submitted.front() {
            let c = &frame.cmd;
            match c.status() {
                MTLCommandBufferStatus::Error => {
                    let code: isize = unsafe {
                        let err: *mut Object = msg_send![&**c, error];
                        if err.is_null() {
                            0
                        } else {
                            msg_send![err, code]
                        }
                    };
                    self.errors += 1;
                    #[cfg(skyarc_day_proof)]
                    frame.day.retire(false, None, &mut self.last_day_job);
                    eprintln!("Metal submission error {code}");
                    #[cfg(skyarc_t2)]
                    let recovery = recover(code, frame.temporal, frame.predates_fallback);
                    #[cfg(not(skyarc_t2))]
                    let recovery = recover(code, false, false);
                    match recovery {
                        Recovery::Stop => {
                            // Access revoked is terminal for the process.
                            self.failed = true;
                            self.revoked = true;
                        }
                        Recovery::Invalidate => {}
                        #[cfg(skyarc_t2)]
                        Recovery::Spatial => {
                            self.t2_rejected = true;
                            for queued in self.submitted.iter_mut().skip(1) {
                                queued.predates_fallback = true;
                            }
                            eprintln!("Temporal submission failed. Reverting to Spatial");
                        }
                        Recovery::Raster => {
                            self.no_fx = true;
                            self.disable_rt = true;
                        }
                    }
                    // No queued successor can prove a valid result after an
                    // earlier failure, even if its own status is Completed.
                    #[cfg(skyarc_day_proof)]
                    for next in self.submitted.iter_mut().skip(1) {
                        next.day = Default::default();
                    }
                    // Up to two successors may already have consumed the failed store.
                    // Invalidate the entire run, including those submissions.
                    #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
                    self.abort_labs("gpu_error");
                    if let Some(scene) = &mut self.scene {
                        scene.invalidate_shadows();
                    }
                    self.surface = None;
                    changed = true;
                }
                MTLCommandBufferStatus::Completed => {
                    #[cfg(skyarc_day_proof)]
                    if !frame.predates_fallback && frame.day.job != 0 {
                        let counts = frame.day_readback.as_ref().map(|b| b.counts());
                        frame.day.retire(true, counts, &mut self.last_day_job);
                    }
                    self.completed += 1;
                }
                _ => break,
            }
            let _retired = self.submitted.pop_front();
            #[cfg(skyarc_day_proof)]
            if let Some(slot) = _retired.and_then(|s| s.day_readback) {
                self.day_readback = Some(slot);
            }
            for slot in &mut self.ui.slots {
                slot.idle();
            }
        }
        changed
    }
    pub fn poll(&mut self) -> bool {
        let mut changed = self.retire_submitted();
        #[cfg(skyarc_day_proof)]
        { changed |= std::mem::take(&mut self.changed_on_drain); }
        if self.revoked { return changed; }
        changed |= self.ui.retry(&self.d);
        if self.scene.is_none() && !self.failed {
            match self.pending.try_recv() {
                Ok(s) => {
                    self.scene = Some(s);
                    #[cfg(all(feature = "jitter-lab", skyarc_t2))]
                    if let Some(scene) = &mut self.scene {
                        // A stopped lab can still arrive inside a background Scene.
                        if !super::j_leaf::enabled() { scene.finish_leaf_lab(); }
                        if !super::j_still::enabled() { scene.finish_still(); }
                        scene.leaf_snap = self.pending_leaf_snap.take();
                    }
                    #[cfg(target_os = "ios")]
                    if let Some(scene) = &mut self.scene {
                        scene.display_queue(&self.q);
                    }
                    changed = true
                }
                Err(mpsc::TryRecvError::Disconnected) => {
                    self.failed = true;
                    changed = true
                }
                _ => {}
            }
        }
        changed
    }
    pub fn pump(&mut self) -> bool {
        self.scene.as_mut().is_some_and(|scene| scene.pump(&self.d))
    }
    pub fn ready(&self) -> bool {
        self.scene.is_some()
    }
    #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
    pub(super) fn abort_labs(&mut self, reason: &str) {
        // Report a failed strips run before stopping either foliage lab.
        // All reports take their state once. finish_ga3 also retires TownLeaf.
        self.abort_still(reason);
        self.finish_leaf_snap(reason);
        self.finish_leaf_lab();
        self.finish_ga3(reason);
    }
    #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
    fn abort_still(&mut self, reason: &str) {
        if super::j_still::enabled() {
            eprintln!("SkyArc j-still invalid run reason={reason}");
            super::j_still::stop();
            if let Some(scene) = self.scene.as_mut() { scene.finish_still(); }
        }
    }
    #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
    pub(super) fn finish_leaf_lab(&mut self) {
        super::j_leaf::stop();
        super::j_still::stop();
        if let Some(scene) = self.scene.as_mut() { scene.finish_leaf_lab(); scene.finish_still(); }
    }
    pub fn supports_rt(&self) -> bool {
        !self.disable_rt && self.scene.as_ref().is_some_and(|s| s.supports_rt())
    }
    /// Uploads the HUD. If every bounded texture is still read by in-flight
    /// frames, or allocation fails, the previous HUD stays visible and the
    /// newest image is retried from `poll`.
    pub fn overlay(&mut self, size: [u32; 2], data: &[u8]) {
        let [w, h] = size.map(u64::from);
        assert_eq!(data.len(), (w * h * 4) as usize);
        if self.ui.upload(&self.d, size, data) {
            self.ui.pending = None;
            return;
        }
        if self.ui.pending.is_none() {
            eprintln!("HUD upload deferred {size:?}");
        }
        // Reuse the deferred buffer's capacity when possible.
        let mut buf = self.ui.pending.take().map(|p| p.1).unwrap_or_default();
        buf.clear();
        buf.extend_from_slice(data);
        self.ui.pending = Some((size, buf));
    }
    #[cfg(all(target_os = "ios", feature = "jitter-lab", skyarc_t2))]
    pub(super) fn aq_bootstrap(&self) -> bool {
        self.supports_rt() && !self.t2_rejected && !self.no_fx && !self.revoked && self.errors == 0
    }
    #[cfg(all(target_os = "ios", feature = "jitter-lab", skyarc_t2))]
    pub(super) fn aq_ready(&self) -> bool {
        self.aq_bootstrap() && self.surface.as_ref().is_some_and(|s| s.wants_t2 && s.targets.t2.is_some())
    }
    #[cfg(skyarc_autolink)]
    pub(super) fn autolink_ready(&self) -> bool {
        self.supports_rt() && !self.t2_rejected && !self.no_fx && !self.revoked
            && self.surface.as_ref().is_some_and(|s| s.wants_t2 && s.targets.t2.is_some())
    }
    pub(super) fn has_frame_slot(&self) -> bool {
        // Do not mix retries with the tail of a failed Temporal batch.
        // poll() retires the old commands on later ticks without making
        // the display-link handler wait for the GPU.
        #[cfg(skyarc_t2)]
        if self.t2_rejected && self.submitted.iter().any(|frame| frame.predates_fallback) {
            return false;
        }
        !self.revoked && self.submitted.len() < IN_FLIGHT
    }
    pub fn draw(
        &mut self,
        out: [u32; 2],
        mut v: View,
        session: Option<&Session>,
        verify: bool,
        mut trial: Option<&mut super::trial::Trial>,
        linked: Option<&MetalDrawableRef>,
        mut trace: Option<&mut super::cadence::Frame>,
        #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
        lab_marker: Option<u8>,
        #[cfg(skyarc_day_proof)]
        day_view: super::lab218::DayView,
    ) -> bool {
        #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
        let ga3_marker = lab_marker.filter(|_| self.ga3.is_some());
        #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
        // A stalled or missing cadence writer must never hide GPU submissions.
        let townleaf_sample = self.townleaf.is_some() && lab_marker.is_some();
        if !self.has_frame_slot() {
            if let Some(f) = &mut trace { f.event = "slot_after_step"; }
            return false;
        }
        let max = if v.quality == 2 {
            out[0].max(out[1]) as f32
        } else {
            1536.
        };
        let ratio = (max / out[0].max(out[1]) as f32).min(1.);
        let input = out.map(|n| ((n as f32 * ratio).round() as u32).max(1));
        let wants_fx = input != out && !self.no_fx && (v.quality == 1 || (v.map && v.quality == 0));
        let rebuild = self.surface.as_ref()
            .is_none_or(|s| s.output != out || s.input != input || s.wants_fx != wants_fx);
        // The Dusk364 capture pass reuses the actual Temporal composite.
        // Older diagnostic photographs still require a BGRA8 base.
        #[cfg(skyarc_t2)]
        let wants_t2 = super::t2::configured() && wants_fx && v.quality == 1
            && trial.as_ref().is_none_or(|t| t.wants_temporal())
            && !self.t2_rejected && !self.disable_rt
            && self.scene.as_ref().is_some_and(Scene::t2_ready);
        #[cfg(skyarc_t2)]
        let rebuild = rebuild || self.surface.as_ref().is_some_and(|s| s.wants_t2 != wants_t2);
        if rebuild {
            if self.surface.as_ref().is_none_or(|s| s.output != out) {
                self.layer
                    .set_drawable_size(CGSize::new(out[0] as f64, out[1] as f64));
            }
            #[cfg(feature = "facade-history")]
            if let Some(scene) = &mut self.scene { scene.windows.clear(); }
            self.surface = None;
            // Resize can overlap the previous generation's in-flight frames.
            // Allocate mandatory targets first. A transient failure must not
            // permanently stop scene delivery or display-link admission.
            let Some(targets) = Targets::new(&self.d, input) else {
                if let Some(f) = &mut trace { f.event="target_alloc"; }
                if !self.no_fx {
                    eprintln!("Retrying Metal target allocation without upscalers {input:?}");
                    self.no_fx = true;
                }
                return false;
            };
            let fx = if wants_fx {
                Scaler::new(&self.d, input, out)
            } else {
                None
            };
            eprintln!(
                "Metal {:?} → {:?} MetalFX available={}",
                input,
                out,
                fx.is_some()
            );
            #[cfg(skyarc_t2)]
            let targets = {
                let mut t = targets;
                if wants_t2 { t.install_t2(&self.d, out); }
                t
            };
            self.surface = Some(Surface {
                #[cfg(skyarc_t2)]
                wants_t2,
                wants_fx,
                output: out,
                input,
                targets,
                fx,
            });
        }
        // An in-flight display-link update can have the pre-rotation size.
        // Do not mutate the world, encode or acquire a second drawable for it.
        if linked.is_some_and(|d| {
            let t = d.texture();
            t.width() != out[0] as u64 || t.height() != out[1] as u64
        }) {
            if let Some(f) = &mut trace { f.event="linked_size"; }
            return false;
        }
        let s = self.surface.as_mut().unwrap();

        if let Some(t) = trial.as_mut().filter(|t| t.diagnostic) {
            t.start_diagnostic(&self.d);
        }
        let cmd = self.q.new_command_buffer();
        if let Some(f) = &mut trace {
            f.prepare = super::pacing::seconds();
            f.input = input; f.output = out; f.event = "pre_acquire";
        }
        #[cfg(any(feature = "jitter-lab", skyarc_dusk_stages))]
        let _probe = trace.as_ref().and_then(|f| f.probe.as_ref()?.begin(&self.d, cmd));
        if let Some(scene) = &mut self.scene {
            v.rays &= !self.disable_rt;
            let before = std::time::Instant::now();
            #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
            { scene.ga3 = ga3_marker.map(|_| super::ga3::Frame::default()); }
            #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
            { scene.townleaf = townleaf_sample.then(Default::default); }
            #[cfg(skyarc_day_proof)]
            { scene.day_view = day_view; }
            scene.mist_test = trial.as_ref().map(|t| t.mist_test).unwrap_or_default();
            scene.full_mirror = trial.as_ref().is_some_and(|t| t.full_mirror);
            #[cfg(skyarc_dusk_study)]
            { scene.visual = trial.as_ref().filter(|t| t.collect_pages()).map(|_| Default::default()); }
            scene.encode(
                &self.d,
                cmd,
                &s.targets,
                &v,
                session,
                trial.as_ref().is_some_and(|t| t.settle()),
            );
            #[cfg(skyarc_t2)]
            if s.targets.t2.as_ref().is_some_and(super::t2::Trial::failed) {
                // Stabilization is synchronous. This submission has already
                // taken the centered path, so release the failed trial now.
                self.t2_rejected = true;
                s.wants_t2 = false;
                s.targets.t2 = None;
            }
            if let Some(t) = trial.as_mut() {
                t.enc = before.elapsed().as_secs_f64() * 1e3;
                let (n, bytes) = scene.uploaded();
                t.nora_stats.0 += n;
                t.nora_stats.1 += bytes;
                t.nora_stats.2 = scene.planar_encoded;
                t.sample218=scene.experiment218;
            }
        } else {
            let pass = RenderPassDescriptor::new();
            let dst = pass.color_attachments().object_at(0).unwrap();
            dst.set_texture(Some(&s.targets.color));
            dst.set_load_action(MTLLoadAction::Clear);
            dst.set_store_action(MTLStoreAction::Store);
            dst.set_clear_color(MTLClearColor::new(0.012, 0.034, 0.052, 1.));
            cmd.new_render_command_encoder(pass).end_encoding();
        }
        let fx =
            s.fx.as_ref()
                .filter(|_| v.quality == 1 || (v.map && v.quality == 0 && !v.preview));
        // Hold a scarce drawable only for scaling and presentation. If
        // acquisition fails, the encoded shadow update was never submitted.
        if let Some(f) = &mut trace {
            f.rt = v.rays;
            if let Some(scene) = &self.scene {
                (f.uploads, f.bytes) = scene.uploaded();
                f.planar = scene.planar_encoded; f.streaming = scene.streaming();
                let stats = scene.experiment218;
                f.clear = stats.clear_pair; f.triangles = stats.selected; f.batches = stats.batches;
            }
            f.acquire = super::pacing::seconds(); f.event = "no_drawable";
        }
        let acquire = std::time::Instant::now();
        let Some(drawable) = linked.or_else(|| self.layer.next_drawable()) else {
            #[cfg(skyarc_t2)]
            self.restart_t2();
            if let Some(f) = &mut trace { f.acquired = super::pacing::seconds(); }
            if let Some(scene) = &mut self.scene {
                #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
                { scene.ga3 = None; scene.townleaf = None; }
                scene.cancel_uploads(cmd);
                #[cfg(all(feature = "jitter-lab", skyarc_t2))]
                scene.missed_drawable();
                #[cfg(not(all(feature = "jitter-lab", skyarc_t2)))]
                scene.invalidate_shadows();
            }
            return false;
        };
        if let Some(f) = &mut trace { f.acquired = super::pacing::seconds(); }
        if let Some(t) = trial.as_mut() {
            t.wait = acquire.elapsed().as_secs_f64() * 1e3;
        }
        #[cfg(skyarc_t2)]
        let base = if let Some(scene) = &self.scene {
            scene.t2_output(cmd, &s.targets, fx)
        } else {
            fx.map_or(&*s.targets.color, |f| f.encode(cmd, &s.targets.color))
        };
        #[cfg(not(skyarc_t2))]
        let base = fx.map_or(&*s.targets.color, |f| f.encode(cmd, &s.targets.color));
        let pass = RenderPassDescriptor::new();
        let dst = pass.color_attachments().object_at(0).unwrap();
        dst.set_texture(Some(drawable.texture()));
        dst.set_load_action(MTLLoadAction::DontCare);
        dst.set_store_action(MTLStoreAction::Store);
        super::stages::attach(pass, "Composite");
        #[cfg(any(feature = "jitter-lab", skyarc_dusk_stages))]
        super::j_stages::attach(cmd, pass, "Composite");
        let enc = cmd.new_render_command_encoder(pass);
        #[cfg(skyarc_t2)]
        let overlay = s.targets.t2_composite(base, &self.overlay);
        #[cfg(skyarc_t2)]
        let temporal = !std::ptr::eq(overlay, &*self.overlay);
        #[cfg(skyarc_t2)]
        if temporal {
            static ACTIVE: std::sync::Once = std::sync::Once::new();
            ACTIVE.call_once(|| eprintln!("MetalFX Temporal active on drawable"));
        }
        #[cfg(not(skyarc_t2))]
        let overlay = &self.overlay;
        enc.set_render_pipeline_state(overlay);
        enc.set_fragment_texture(0, Some(base));
        enc.set_fragment_texture(1, Some(self.ui.texture()));
        enc.draw_primitives(MTLPrimitiveType::Triangle, 0, 3);
        enc.end_encoding();
        if let Some(t) = trial.as_mut() {
            #[cfg(skyarc_t2)]
            if temporal {
                t.record_temporal(s.targets.t2.as_ref().unwrap().resolved_with_reset());
            }
            #[cfg(skyarc_dusk_study)]
            if let Some(pages) = self.scene.as_mut().and_then(|scene| scene.visual.take()) {
                t.pages.push(pages);
            }
            t.observe(
                cmd,
                drawable,
                &self.d,
                &v,
                base,
                overlay,
                fx.is_some(),
                input,
                out,
                self.scene.as_ref().is_some_and(Scene::streaming),
            );
        }
        // Only after acquiring a drawable and resolving this command. A
        // dropped frame or a warm encoder never consumes the readback slot.
        #[cfg(skyarc_day_proof)]
        let day = self.scene.as_ref().map(|s| super::lab218::DayReceipt {
            resolved: temporal, ..s.experiment218.day
        }).unwrap_or_default();
        #[cfg(skyarc_day_proof)]
        let day_readback = if day.wants_sample(&self.last_day_job) {
            self.scene.as_ref().and_then(|s| s.flight294.as_ref()).and_then(|city| {
                let mut slot = self.day_readback.take()?;
                slot.encode(city, cmd);
                Some(slot)
            })
        } else { None };
        if let Some(presented) = &self.presented {
            let count = presented.clone();
            let shown = block2::RcBlock::new(move |raw: *mut std::ffi::c_void| {
                // The handler runs on Metal's thread, with only an atomic clone.
                let displayed: f64 = unsafe { msg_send![raw.cast::<Object>(), presentedTime] };
                if displayed.is_finite() && displayed > 0. {
                    count.fetch_add(1, Ordering::Relaxed);
                }
            });
            // SAFETY: the drawable copies the block and releases it after display.
            unsafe {
                let block: *mut Object = std::ptr::from_ref(&*shown).cast_mut().cast();
                let _: () = msg_send![drawable, addPresentedHandler: block];
            }
        }
        if let Some(f) = &mut trace {
            f.history = rebuild;
            f.pending=self.ui.pending.is_some();
            #[cfg(skyarc_t2)]
            if temporal {
                f.temporal = true;
                let t = s.targets.t2.as_ref().unwrap();
                f.reset = t.resolved_with_reset();
                f.phase = t.resolved_phase();
            }
            f.allocated = self.d.current_allocated_size();
            #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
            if let Some(scene) = &self.scene {
                f.town = scene.experiment218.town;
                // This is the actual drawable resolve. An encoded T2 primary
                // does not prove that the compositor accepted the same frame.
                f.town.al7.valid &= temporal;
            }
            #[cfg(skyarc_day_townleaf)]
            { f.canopy = day.canopy(&self.last_day_job); }
            f.observe(cmd, drawable);
        }
        // A pre-acquired iOS drawable still uses presentDrawable on the command buffer.
        if cfg!(target_os = "macos") && linked.is_some() {
            // CAMetalDisplayLink requires work committed before present.
            if let Some(f) = trace { f.commit=super::pacing::seconds(); }
            cmd.commit();
            drawable.present();
        } else {
            #[cfg(all(target_os = "ios", feature = "jitter-lab", skyarc_t2))]
            if let Some(f) = trace.as_deref_mut().filter(|f| {
                f.slot.hold() && f.live && f.jet == 7 && f.view == 0 && f.quality == 1
                    && f.weather == 0 && f.rt && f.temporal && matches!(f.source, 2 | 3)
            }) {
                let next: &metal::DrawableRef = drawable;
                // SAFETY: iOS 17+ and the same command buffer/drawable as
                // present_drawable, called exactly once, before commit.
                unsafe {
                    let _: () = msg_send![cmd, presentDrawable: next
                                               afterMinimumDuration: super::slot305::HOLD];
                }
                f.slot.hold_ms = super::slot305::HOLD * 1e3;
            } else {
                cmd.present_drawable(drawable);
            }
            #[cfg(not(all(target_os = "ios", feature = "jitter-lab", skyarc_t2)))]
            cmd.present_drawable(drawable);
            if let Some(f) = trace { f.commit=super::pacing::seconds(); }
            cmd.commit();
        }
        // Track only committed work; a frame dropped for lack of a drawable
        // never reaches the GPU and must not pin the HUD texture.
        self.ui.used_by(cmd);
        #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
        if let Some(scene) = self.scene.as_mut() { scene.submit_leaf_lab(lab_marker, temporal); }
        #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
        if let Some(run) = self.townleaf.as_mut().filter(|_| townleaf_sample) {
            run.submit(self.scene.as_mut().and_then(|s| s.townleaf.take()), temporal);
        }
        #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
        if let (Some(run), Some(marker)) = (&mut self.ga3, ga3_marker) {
            if let Some(frame) = self.scene.as_mut().and_then(|s| s.ga3.take()) {
                run.submit(frame, temporal, marker);
            }
        }
        #[cfg(skyarc_t2)]
        if temporal && self.presented.is_some() {
            self.reflight_temporal.0 += 1;
            self.reflight_temporal.1 += u64::from(s.targets.t2.as_ref().unwrap().resolved_with_reset());
        }
        if let Some(t) = trial.as_mut().filter(|t| t.diagnostic) {
            t.diagnostic_finished(cmd);
        }
        if let Some(t) = trial.filter(|t| t.photos) {
            if let Err(e) = t.save_photo(cmd) {
                t.interrupt();
                eprintln!("Duo photo error {e}");
            }
        }
        if verify {
            cmd.wait_until_completed();
            eprintln!(
                "Apple frame period={} rt={} scale={} status={:?}",
                v.period,
                v.rays,
                fx.is_some(),
                cmd.status()
            );
        }
        self.submitted.push_back(Submitted {
            cmd: cmd.to_owned(),
            #[cfg(skyarc_day_proof)]
            day,
            #[cfg(skyarc_day_proof)]
            day_readback,
            #[cfg(skyarc_t2)]
            temporal,
            #[cfg(skyarc_t2)]
            predates_fallback: false,
        });
        true
    }
}

#[cfg(all(test, skyarc_t2))]
#[test]
fn temporal_failure_only_demotes_a_fresh_spatial_retry() {
    for temporal in [true, false] {
        for stale in [true, false] {
            assert_eq!(recover(4, temporal, stale), Recovery::Stop);
            assert_eq!(recover(7, temporal, stale), Recovery::Invalidate);
        }
        assert_eq!(recover(8, temporal, true), Recovery::Invalidate);
    }
    assert_eq!(recover(8, true, false), Recovery::Spatial);
    assert_eq!(recover(8, false, false), Recovery::Raster);
}
#[test]
#[ignore = "uses an actual Metal queue"]
fn suspend_stops_build_submissions_until_resumed_or_closed() {
    use std::{sync::mpsc, time::Duration};
    for cancel in [false, true] {
        let gate = Gate::default();
        gate.set_active(false);
        let other = gate.clone();
        let (sent, rx) = mpsc::channel();
        let job = std::thread::spawn(move || {
            objc::rc::autoreleasepool(|| {
                let d = Device::system_default().unwrap();
                let q = d.new_command_queue();
                let cmd = q.new_command_buffer();
                sent.send(()).unwrap();
                let result = other.commit(cmd);
                (result, cmd.status())
            })
        });
        rx.recv_timeout(Duration::from_secs(5)).unwrap();
        std::thread::sleep(Duration::from_millis(10));
        assert!(!job.is_finished());
        if cancel {
            gate.close()
        } else {
            gate.set_active(true)
        }
        let (result, status) = job.join().unwrap();
        if cancel {
            assert!(result.is_err());
            assert_eq!(status, MTLCommandBufferStatus::NotEnqueued);
        } else {
            assert!(result.is_ok());
            assert_eq!(status, MTLCommandBufferStatus::Completed);
        }
    }
}

#[test]
fn hud_pool_reuses_idle_and_never_writes_busy_slots() {
    use HudPick::*;
    let a = [8, 4];
    let b = [16, 4];
    // Idle current slot of the same size is updated in place.
    assert_eq!(hud_pick(&[(a, true)], 0, a), Reuse(0));
    // Busy current slot is never written; another idle same-size slot is.
    assert_eq!(hud_pick(&[(a, false), (a, true)], 0, a), Reuse(1));
    // Busy or wrong size with room left grows the pool.
    assert_eq!(hud_pick(&[(a, false)], 0, a), Grow);
    assert_eq!(hud_pick(&[(a, true)], 0, b), Grow);
    // Full pool: reallocate an idle non-current slot, else defer.
    let full = [(a, true), (b, false), (b, false), (b, false)];
    assert_eq!(hud_pick(&full, 1, a), Reuse(0));
    let full = [(a, false), (b, true), (b, false), (b, false)];
    assert_eq!(hud_pick(&full, 0, [1, 1]), Replace(1));
    let busy = [(a, false); HUD_SLOTS];
    assert_eq!(hud_pick(&busy, 0, a), Defer);
    // An idle current slot is reallocated only as a last resort.
    let full = [(a, true), (b, false), (b, false), (b, false)];
    assert_eq!(hud_pick(&full, 0, [1, 1]), Replace(0));
}

#[test]
#[ignore = "uses an actual Metal queue"]
fn streaming_uploads_wait_for_the_actual_reader() {
    objc::rc::autoreleasepool(|| {
        let d = Device::system_default().unwrap();
        let q = d.new_command_queue();
        let mut pool = Uploads::default();
        let first = q.new_command_buffer();
        let second = q.new_command_buffer();
        let a = pool.write(&d, first, &[1; 44]).unwrap();
        let b = pool.write(&d, second, &[2; 44]).unwrap();
        assert_ne!(a.contents(), b.contents());
        assert_eq!(pool.0.len(), 2);
        pool.cancel(first);
        assert_eq!(pool.0.len(), 1);
        // Still holding b for the second command. Only it can release the slot.
        second.commit();
        second.wait_until_completed();
        assert_eq!(second.status(), MTLCommandBufferStatus::Completed);
        let third = q.new_command_buffer();
        let c = pool.write(&d, third, &[3; 88]).unwrap();
        assert_eq!(b.contents(), c.contents());
        // SAFETY: these are shared allocations of at least 44 and 88 bytes,
        // respectively. Neither is submitted to the GPU at this point.
        unsafe {
            assert_eq!(*a.contents().cast::<u8>(), 1);
            assert_eq!(*c.contents().cast::<u8>().add(87), 3);
        }
        pool.cancel(third);
        assert!(pool.0.is_empty());
    });
}
