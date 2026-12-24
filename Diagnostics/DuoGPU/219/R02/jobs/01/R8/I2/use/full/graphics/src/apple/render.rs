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
    fn set_active(&self, active: bool) {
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
    fn close(&self) {
        let (lock, wake) = &*self.0;
        lock.lock().unwrap().closed = true;
        wake.notify_all();
    }
}
impl Drop for Renderer {
    fn drop(&mut self) {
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
struct Surface {
    wants_fx: bool,
    output: [u32; 2],
    input: [u32; 2],
    targets: Targets,
    fx: Option<Scaler>,
}
pub(super) struct Renderer {
    layer: MetalLayer,
    d: Device,
    q: CommandQueue,
    overlay: RenderPipelineState,
    surface: Option<Surface>,
    ui: Hud,
    scene: Option<Scene>,
    pending: Receiver<(Scene, u64)>,
    gate: Gate,
    pub failed: bool,
    pub disable_rt: bool,
    submitted: VecDeque<CommandBuffer>,
    no_fx: bool,
}
impl Renderer {
    pub fn new(layer: MetalLayer) -> Result<Self, String> {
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
        let init_gate = gate.clone();
        let worker = d.clone();
        std::thread::Builder::new()
            .name("SkyArc Metal scene".into())
            .spawn(move || {
                objc::rc::autoreleasepool(|| {
                    match Scene::build(&worker, &worker.new_command_queue(), init_gate) {
                        Ok(scene) => {
                            // I2 R8: get the generation on this build's worker, never on the receiver.
                            let build219 = super::lab218::build_gen();
                            let _ = tx.send((scene, build219));
                        }
                        Err(e) => eprintln!("A1 scene error: {e}"),
                    }
                })
            })
            .map_err(|e| e.to_string())?;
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
            pending,
            gate,
            failed: false,
            disable_rt: false,
            submitted: VecDeque::new(),
            no_fx: false,
        })
    }
    pub fn foreground(&mut self, active: bool) {
        self.gate.set_active(active);
        if !active {
            self.drain();
        }
    }
    pub fn drain(&mut self) {
        for cmd in &self.submitted {
            cmd.wait_until_completed();
        }
    }
    pub fn poll(&mut self) -> bool {
        let mut changed = false;
        while let Some(c) = self.submitted.front() {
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
                    eprintln!("Metal submission error {code}");
                    if code != 7 {
                        self.no_fx = true;
                        self.disable_rt = true;
                    }
                    if let Some(scene) = &mut self.scene {
                        scene.invalidate_shadows();
                    }
                    self.surface = None;
                    changed = true;
                }
                MTLCommandBufferStatus::Completed => {}
                _ => break,
            }
            self.submitted.pop_front();
            for slot in &mut self.ui.slots {
                slot.idle();
            }
        }
        changed |= self.ui.retry(&self.d);
        if self.scene.is_none() && !self.failed {
            match self.pending.try_recv() {
                Ok((s, _build219)) => {
                    self.scene = Some(s);
                    #[cfg(target_os = "ios")]
                    if let Some(scene) = &mut self.scene {
                        scene.display_queue(&self.q);
                        if use_ticket219::active() { super::lab218::installed(_build219); }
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
    pub fn draw(
        &mut self,
        out: [u32; 2],
        mut v: View,
        session: Option<&Session>,
        verify: bool,
        mut trial: Option<&mut super::trial::Trial>,
    ) -> bool {
        if self.submitted.len() >= IN_FLIGHT {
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
        if self
            .surface
            .as_ref()
            .is_none_or(|s| s.output != out || s.input != input || s.wants_fx != wants_fx)
        {
            self.layer
                .set_drawable_size(CGSize::new(out[0] as f64, out[1] as f64));
            self.surface = None;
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
            let Some(targets) = Targets::new(&self.d, input) else {
                eprintln!("Metal render target allocation failed {input:?}");
                self.failed = true;
                return false;
            };
            self.surface = Some(Surface {
                wants_fx,
                output: out,
                input,
                targets,
                fx,
            });
        }
        let s = self.surface.as_ref().unwrap();

        if let Some(t) = trial.as_mut().filter(|t| t.diagnostic) {
            t.start_diagnostic(&self.d);
        }
        let cmd = self.q.new_command_buffer();
        if let Some(scene) = &mut self.scene {
            v.rays &= !self.disable_rt;
            let before = std::time::Instant::now();
            scene.mist_test = trial.as_ref().map(|t| t.mist_test).unwrap_or_default();
            scene.full_mirror = trial.as_ref().is_some_and(|t| t.full_mirror);
            scene.encode(
                &self.d,
                cmd,
                &s.targets,
                &v,
                session,
                trial.as_ref().is_some_and(|t| t.settle()),
            );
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
        let acquire = std::time::Instant::now();
        let Some(drawable) = self.layer.next_drawable() else {
            if let Some(scene) = &mut self.scene {
                if use_ticket219::active() { super::lab218::use_dropped(&scene.experiment218); }
                scene.cancel_uploads(cmd);
                scene.invalidate_shadows();
            }
            return false;
        };
        if let Some(t) = trial.as_mut() {
            t.wait = acquire.elapsed().as_secs_f64() * 1e3;
        }
        let base = fx.map_or(&*s.targets.color, |f| f.encode(cmd, &s.targets.color));
        let pass = RenderPassDescriptor::new();
        let dst = pass.color_attachments().object_at(0).unwrap();
        dst.set_texture(Some(drawable.texture()));
        dst.set_load_action(MTLLoadAction::DontCare);
        dst.set_store_action(MTLStoreAction::Store);
        super::stages::attach(pass, "Composite");
        let enc = cmd.new_render_command_encoder(pass);
        enc.set_render_pipeline_state(&self.overlay);
        enc.set_fragment_texture(0, Some(base));
        enc.set_fragment_texture(1, Some(self.ui.texture()));
        enc.draw_primitives(MTLPrimitiveType::Triangle, 0, 3);
        enc.end_encoding();
        if let Some(t) = trial.as_mut() {
            t.observe(
                cmd,
                drawable,
                &self.d,
                &v,
                base,
                fx.is_some(),
                input,
                out,
                self.scene.as_ref().is_some_and(Scene::streaming),
            );
        }
        let ticket219 = self.scene.as_ref().filter(|_| use_ticket219::active())
            .map(|scene| use_ticket219::arm(cmd,drawable,scene.experiment218));
        cmd.present_drawable(drawable);
        // I2-219 submission
        if let Some(t) = trial.as_mut() {
            t.submitting(&self.submitted);
        }
        cmd.commit();
        // I2-220 postcommit
        if let Some(t) = trial.as_mut() {
            t.committed219();
        }
        if let Some(ticket) = ticket219 { ticket.submitted(); }
        // Track only committed work; a frame dropped for lack of a drawable
        // never reaches the GPU and must not pin the HUD texture.
        self.ui.used_by(cmd);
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
        self.submitted.push_back(cmd.to_owned());
        true
    }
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

// I2 R8: this module exists only in the isolated use build.
mod use_ticket219 {
    use super::super::lab218::{self, Stats};
    use super::{CommandBufferRef, MetalDrawableRef, Object};
    use block2::RcBlock;
    use objc::{msg_send, sel, sel_impl};
    use std::sync::{OnceLock, atomic::{AtomicU64, Ordering}};

    static ACTIVE: OnceLock<bool> = OnceLock::new();
    static NEXT: AtomicU64 = AtomicU64::new(1);
    pub(super) fn active() -> bool {
        *ACTIVE.get_or_init(|| {
            let args = std::env::args().collect::<Vec<_>>();
            args.iter().filter(|s| *s == "--diag219").count() == 1
                && args.windows(2).any(|w| w[0] == "--diag219" && w[1] == "use")
                && args.iter().filter(|s| s.starts_with("--")).all(|s|
                    matches!(s.as_str(), "--diag219"|"--run"|"--map"|"--fly"|"--period"|"--quality"))
        })
    }
    #[derive(Clone, Copy)]
    pub(super) struct Ticket { epoch: u64, drawable: u64, stats: Stats }
    impl Ticket {
        fn row(self, phase: &str, value: f64, observed: u64) {
            let value = if value.is_finite() { value } else { -1. };
            eprintln!(r#"Duo219 ticket {{"epoch":{},"drawable_id":{},"observed":{},"gen":{},"seq":{},"library":{},"phase":"{}","value":{}}}"#,
                      self.epoch,self.drawable,observed,self.stats.gen,self.stats.seq,self.stats.library,phase,value);
        }
        pub(super) fn submitted(self) {
            self.row("submitted",1.,self.drawable);
            lab218::use_submitted(&self.stats);
        }
        fn complete(self, status: isize) {
            self.row("completed",status as f64,self.drawable);
            lab218::use_completed(&self.stats,status == 4);
        }
        fn presented(self, id: u64, t: f64) {
            self.row("presented",t,id);
            lab218::use_presented(&self.stats,if id == self.drawable && id != 0 { t } else { 0. });
        }
    }
    pub(super) fn arm(cmd: &CommandBufferRef, drawable: &MetalDrawableRef, stats: Stats) -> Ticket {
        let ticket = Ticket { epoch:NEXT.fetch_add(1,Ordering::Relaxed),
            drawable:unsafe { msg_send![drawable,drawableID] }, stats };
        let shown = RcBlock::new(move |raw: *mut std::ffi::c_void| {
            let obj = raw.cast::<Object>();
            let t: f64 = unsafe { msg_send![obj,presentedTime] };
            let id: u64 = unsafe { msg_send![obj,drawableID] };
            ticket.presented(id,t);
        });
        let done = RcBlock::new(move |raw: *mut std::ffi::c_void| {
            let obj = raw.cast::<Object>();
            let status: isize = unsafe { msg_send![obj,status] };
            ticket.complete(status);
        });
        unsafe {
            let p: *mut Object = std::ptr::from_ref(&*shown).cast_mut().cast();
            let c: *mut Object = std::ptr::from_ref(&*done).cast_mut().cast();
            let _: () = msg_send![drawable,addPresentedHandler:p];
            let _: () = msg_send![cmd,addCompletedHandler:c];
        }
        ticket
    }
}
