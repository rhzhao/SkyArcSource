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
        map_cut219::init();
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
                            let _ = tx.send((scene, map_cut219::built()));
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
                    map_cut219::ready();
                    #[cfg(target_os = "ios")]
                    if let Some(scene) = &mut self.scene {
                        scene.display_queue(&self.q);
                        map_cut219::installed(_build219);
                    }
                    changed = true
                }
                Err(mpsc::TryRecvError::Disconnected) => {
                    map_cut219::invalid("scene failed");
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
        let map_start = map_cut219::draw(v.map && trial.is_none() && session.is_none(),
            !v.map && trial.is_none() && session.is_some_and(|s|s.live && s.demo==0 && !s.is_quad() && !s.is_arc49()));
        let mut map_seed = None;
        let mut map_encode_ms = 0.;
        if self.submitted.len() >= IN_FLIGHT {
            if map_start.is_some() { map_cut219::event(map_cut219::Event::Skip{reason:"in_flight"}); }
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
                map_cut219::invalid("target allocation failed");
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
            if map_start.is_some() {
                map_encode_ms=before.elapsed().as_secs_f64()*1000.;
                let p = scene.experiment218;
                map_seed = map_cut219::encoded(v.map,p.gen,p.seq,p.library);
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
            if map_start.is_some() { map_cut219::event(map_cut219::Event::Skip{reason:"drawable"}); }
            if let Some(scene) = &mut self.scene {
                scene.cancel_uploads(cmd);
                scene.invalidate_shadows();
            }
            return false;
        };
        if let Some(t) = trial.as_mut() {
            t.wait = acquire.elapsed().as_secs_f64() * 1e3;
        }
        let map_wait = map_start.map(|_|acquire.elapsed().as_secs_f64()*1000.);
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
        let mut map_row = map_start.and_then(|start|map_cut219::capture(start,map_seed,self.scene.as_ref(),
            cmd,drawable,&v,input,out,fx.is_some(),self.d.current_allocated_size(),map_encode_ms,map_wait.unwrap_or_default()));
        map_cut219::stamp(&mut map_row);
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
        // Track only committed work; a frame dropped for lack of a drawable
        // never reaches the GPU and must not pin the HUD texture.
        self.ui.used_by(cmd);
        map_cut219::submitted(map_row);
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

// I2 R5 A-only map diagnostic. Independent files only after recorder closure.
pub(super) mod map_cut219 {
    use super::super::{lab218, Action, Client};
    use super::{CommandBufferRef, MetalDrawableRef, Object, Scene, View};
    use block2::RcBlock;
    use objc::{msg_send, sel, sel_impl};
    use serde::Serialize;
    use serde_json::{json, Value};
    use std::sync::{
        atomic::{
            AtomicBool, AtomicUsize,
            Ordering::{AcqRel, Acquire, Release},
        },
        OnceLock,
    };

    #[link(name = "QuartzCore", kind = "framework")]
    extern "C" {
        fn CACurrentMediaTime() -> f64;
    }
    fn now() -> f64 {
        unsafe { CACurrentMediaTime() }
    }

    const LIMIT: usize = 4096;
    const SLOTS: usize = super::super::geometry::SLOTS;
    static RUN: OnceLock<Recorder> = OnceLock::new();
    static READ_ONLY: AtomicBool = AtomicBool::new(false);
    static OPEN: AtomicBool = AtomicBool::new(false);
    static FLIGHT: AtomicUsize = AtomicUsize::new(0);
    static SWITCH: AtomicBool = AtomicBool::new(false);
    static MAP: AtomicBool = AtomicBool::new(false);
    static FRAMES: AtomicUsize = AtomicUsize::new(0);

    // I2 R8. Private map-load recorder only. All edges are created at source.
    fn startup_id() -> String {
        extern "C" { fn arc4random_buf(p: *mut std::ffi::c_void, n: usize); }
        let mut id = [0u8; 16];
        unsafe { arc4random_buf(id.as_mut_ptr().cast(), id.len()); }
        format!("{:032x}", u128::from_be_bytes(id))
    }

    #[derive(Clone,Copy,Serialize)]
    pub(super) struct Seed {
        launch: &'static str,
        gen: u64,
        program: u64,
        library: u8,
        map: bool,
        id: u8,
        parent: u8,
    }
    #[derive(Clone,Copy,Serialize)]
    pub(super) struct Edge {
        #[serde(flatten)]
        seed: Seed,
        epoch: usize,
        drawable_id: u64,
        settle_epoch: u64,
        serial: usize,
    }
    impl Edge {
        fn child(mut self, id: u8) -> Self {
            self.seed.parent = self.seed.id;
            self.seed.id = id;
            self
        }
    }
    static BUILD: OnceLock<Value> = OnceLock::new();
    static INSTALLED: OnceLock<Value> = OnceLock::new();
    static ENCODED: OnceLock<Edge> = OnceLock::new();
    static FIRST: OnceLock<Edge> = OnceLock::new();
    static COMMIT: OnceLock<Edge> = OnceLock::new();
    static GPU: OnceLock<Edge> = OnceLock::new();
    static SHOW: OnceLock<Edge> = OnceLock::new();
    static BAD: AtomicBool = AtomicBool::new(false);
    static MAP_TRIED: AtomicBool = AtomicBool::new(false);
    fn keep<T>(slot: &OnceLock<T>, value: T) {
        if slot.set(value).is_err() {
            BAD.store(true, Release);
            invalid("duplicate cause");
        }
    }
    pub(super) fn built() -> u64 {
        let Some(r) = RUN.get() else { return 0 };
        let g = lab218::build_gen(); // The worker that just dropped BuildScope.
        if g != 1 || lab218::building_gen() != 0 || lab218::latest_started() != g {
            BAD.store(true, Release);
        }
        let roster = serde_json::from_str::<Value>(&lab218::roster_json(g)).unwrap_or_default();
        keep(&BUILD,json!({"launch":r.launch,"run":r.run,"entry":if r.flight {"flight"} else {"cold"},
             "build":r.build,"id":1,"parent":null,"gen":g,"seal":lab218::seal(),"roster":roster}));
        g
    }
    pub(super) fn installed(g: u64) {
        let Some(r) = RUN.get() else { return };
        if BUILD.get().and_then(|b|b["gen"].as_u64()) != Some(g) || g != 1 {
            BAD.store(true, Release);
        }
        keep(&INSTALLED,json!({"launch":r.launch,"gen":g,"id":2,"parent":1,
                              "clock":"ca_mach_seconds","installed_s":now()}));
    }
    pub(super) fn encoded(map: bool, gen: u64, program: u64, library: u8) -> Option<Seed> {
        let r = RUN.get()?;
        if map {
            if FRAMES.load(Acquire) != 0 || MAP_TRIED.swap(true,AcqRel) { return None; }
        } else if FIRST.get().is_some() { return None; }
        if INSTALLED.get().and_then(|i|i["gen"].as_u64()) != Some(gen) || program == 0 {
            BAD.store(true, Release);
        }
        Some(Seed{launch:&r.launch,gen,program,library,map,id:if map {3} else {7},parent:2})
    }
    fn bind(seed: Option<Seed>, map: bool, serial: usize, epoch: usize,
            drawable_id: u64, settle_epoch: u64) -> Option<Edge> {
        if serial != 1 { return None; }
        let Some(seed) = seed.filter(|s|s.map == map) else {
            BAD.store(true, Release);
            return None;
        };
        let e = Edge{seed,epoch,drawable_id,settle_epoch,serial};
        if map { keep(&ENCODED,e); }
        Some(e)
    }
    fn committed(e: Edge, flight: bool) {
        if e.seed.map { keep(&COMMIT,e.child(4)); }
        if e.seed.map != flight {
            let mut first = e;
            first.seed.id = 7;
            first.seed.parent = 2;
            keep(&FIRST,first);
        }
    }
    fn annotate(r: &Recorder,e: &Event,v: &mut Value) {
        v["launch"] = r.launch.as_str().into();
        match e {
            Event::Ready => {
                v["cause_build"] = json!(BUILD.get());
                v["cause_installed"] = json!(INSTALLED.get());
            }
            Event::Frame(row) if row.serial == 1 => {
                if row.map != r.flight { v["cause_first"] = json!(FIRST.get()); }
                if row.map {
                    v["cause_encoded"] = json!(ENCODED.get());
                    v["cause_committed"] = json!(COMMIT.get());
                }
            }
            Event::Complete{map:true,serial:1,..} => v["cause_complete"] = json!(GPU.get()),
            Event::Present{map:true,serial:1,..} => v["cause_present"] = json!(SHOW.get()),
            _ => {}
        }
    }

    struct Recorder {
        launch: String,
        build: u64,
        run: String,
        flight: bool,
        next: AtomicUsize,
        slots: Box<[OnceLock<(f64, Event)>]>,
    }
    pub(in super::super) struct Missing {
        ids: [u16; SLOTS],
        count: usize,
    }
    impl Missing {
        pub(in super::super) fn collect(iter: impl Iterator<Item = usize>) -> Self {
            let mut out = Self {
                ids: [0; SLOTS],
                count: 0,
            };
            for id in iter {
                if out.count >= SLOTS || id > u16::MAX as usize {
                    invalid("invalid tile id");
                    break;
                }
                out.ids[out.count] = id as u16;
                out.count += 1;
            }
            out
        }
    }
    impl Serialize for Missing {
        fn serialize<S: serde::Serializer>(&self, s: S) -> Result<S::Ok, S::Error> {
            self.ids[..self.count].serialize(s)
        }
    }
    #[derive(Serialize)]
    pub(in super::super) struct Row {
        epoch: usize,
        settle_epoch: u64,
        drawable_id: u64,
        serial: usize,
        start_s: f64,
        submit_s: f64,
        map: bool,
        quality: u8,
        period: u8,
        rt: bool,
        fx: bool,
        preview: bool,
        w: u32,
        h: u32,
        out_w: u32,
        out_h: u32,
        library: u8,
        allocated_bytes: u64,
        encode_ms: f64,
        drawable_ms: f64,
        uploads: u32,
        charged_bytes: u64,
        streaming: bool,
        camera: u8,
        vp: [f32; 16],
        x: f32,
        y: f32,
        z: f32,
    }
    #[derive(Serialize)]
    #[serde(tag = "event", rename_all = "snake_case")]
    pub(in super::super) enum Event {
        Renderer {
            entry: &'static str,
            build: u64,
        },
        Ready,
        Load,
        Cut {
            flight_frames: usize,
        },
        Shell {
            start_s: f64,
            quality: u8,
            period: u8,
        },
        Skip {
            reason: &'static str,
        },
        Invalid {
            reason: &'static str,
        },
        Frame(Row),
        Present {
            epoch: usize,
            settle_epoch: u64,
            drawable_id: u64,
            map: bool,
            serial: usize,
            present_s: f64,
        },
        Complete {
            epoch: usize,
            map: bool,
            serial: usize,
            gpu_start_s: f64,
            gpu_end_s: f64,
            status: isize,
        },
        Notes {
            phase: &'static str,
            start_s: f64,
            bytes: usize,
            ok: bool,
        },
        Texture {
            start_s: f64,
            name: &'static str,
            bytes: usize,
            w: u32,
            h: u32,
        },
        Discard {
            tile: usize,
            reason: &'static str,
            charged_bytes: u64,
        },
        Request {
            tile: usize,
        },
        Expand {
            tile: usize,
            start_s: f64,
            charged_bytes: u64,
        },
        Upload {
            tile: usize,
            start_s: f64,
            charged_bytes: u64,
            ok: bool,
        },
        Stream {
            start_s: f64,
            jobs: usize,
            missing: Missing,
            active: usize,
            wanted: usize,
            pending: bool,
            uploads: u32,
            charged_bytes: u64,
            resident_bytes: u64,
            settle: bool,
            stopped: bool,
        },
    }
    pub(in super::super) fn read_only() -> bool {
        READ_ONLY.load(Acquire)
    }
    pub(in super::super) fn begin() -> Option<f64> {
        (OPEN.load(Acquire) && RUN.get().is_some_and(|r| {
            r.next.load(Acquire) & (FROZEN | CLOSED | OVERFLOW) == 0
        })).then(now)
    }
    // One atomic state linearizes slot reservation, frame 60 and end of capture.
    const CLOSED: usize = 1 << (usize::BITS - 1);
    const FROZEN: usize = CLOSED >> 1;
    const OVERFLOW: usize = CLOSED >> 2;
    const COUNT: usize = OVERFLOW - 1;

    fn reserve(next: &AtomicUsize, e: &Event) -> Option<usize> {
        let late = matches!(e, Event::Complete { .. } | Event::Present { .. } | Event::Invalid { .. });
        claim(next,late,matches!(e,Event::Invalid { .. }))
    }
    fn claim(next: &AtomicUsize, late: bool, freeze: bool) -> Option<usize> {
        let mut old = next.load(Acquire);
        loop {
            if old & (CLOSED | OVERFLOW) != 0 || (old & FROZEN != 0 && !late) {
                return None;
            }
            let index = old & COUNT;
            let new = if index == LIMIT {
                old | OVERFLOW
            } else {
                (old + 1) | if freeze { FROZEN } else { 0 }
            };
            match next.compare_exchange_weak(old, new, AcqRel, Acquire) {
                Ok(_) => return (index < LIMIT).then_some(index),
                Err(current) => old = current,
            }
        }
    }
    fn seal_slots(next: &AtomicUsize, state: usize, drained: usize, timeout: bool) -> bool {
        if state & CLOSED != 0 || (!timeout && drained != (state & COUNT)) {
            return false;
        }
        next.compare_exchange(state, state | CLOSED, AcqRel, Acquire).is_ok()
    }
    pub(in super::super) fn event(e: Event) {
        if !OPEN.load(Acquire) {
            return;
        }
        let Some(r) = RUN.get() else { return };
        if let Some(i) = reserve(&r.next, &e) {
            let _ = r.slots[i].set((now(), e));
        }
    }
    pub(in super::super) fn invalid(reason: &'static str) {
        event(Event::Invalid { reason });
    }

    // Only the recorder worker reads this table. A callback can be delivered
    // before submitted(), but its slot always follows the frame reservation.
    #[derive(Clone, Copy, Default)]
    struct Receipt {
        epoch: usize,
        drawable: u64,
        settle: u64,
        late: bool,
        submit: f64,
        gpu: Option<(f64, f64, isize)>,
        present: Option<f64>,
    }

    struct Handoff {
        receipts: [Receipt; 61], // index 0 is flight-60
        frames: usize,
        settled: bool,
        current: bool,
        bad: bool,
        last: f64,
    }
    impl Handoff {
        fn new(start: f64) -> Self {
            Self {
                receipts: [Receipt::default(); 61],
                frames: 0, settled: false, current: false, bad: false, last: start,
            }
        }
        fn observe(&mut self, seq: usize, s: f64, e: &Event) {
            self.last = self.last.max(s);
            match e {
                Event::Invalid { .. } => self.bad = true,
                Event::Cut { .. } | Event::Request { .. } | Event::Upload { .. }
                | Event::Discard { .. } | Event::Expand { .. } | Event::Skip { .. } => {
                    self.current = false;
                    self.settled = false;
                }
                Event::Stream { pending, stopped, missing, jobs, settle, .. } => {
                    self.current = false;
                    self.settled = !*settle && !*pending && !*stopped && missing.count == 0 && *jobs == 0;
                }
                Event::Frame(row) if row.map || row.serial == 60 => {
                    if row.map {
                        if self.frames >= 60 {
                            self.bad = true;
                            return;
                        }
                        self.bad |= row.settle_epoch <= self.receipts[self.frames].settle;
                        self.frames += 1;
                        self.bad |= self.frames != row.serial;
                        self.current = self.settled && !row.streaming && !row.preview;
                    }
                    let i = if row.map {row.serial} else {0};
                    if i > 60 || row.epoch != seq + 1 || self.receipts[i].epoch != 0 {
                        self.bad = true;
                        return;
                    }
                    self.receipts[i] = Receipt {
                        epoch: row.epoch, settle: row.settle_epoch, drawable: row.drawable_id, submit: row.submit_s,
                        ..Receipt::default()
                    };
                }
                Event::Present {map, serial, epoch, settle_epoch, drawable_id, present_s} => {
                    if let Some(r) = self.callback(*map, *serial, *epoch) {
                        let duplicate = r.present.replace(*present_s).is_some();
                        let wrong = r.drawable != *drawable_id || r.settle != *settle_epoch;
                        r.late |= s < *present_s || s < r.submit || s - r.submit >= 5.;
                        self.bad |= wrong || duplicate;
                    }
                }
                Event::Complete {map,serial,epoch,gpu_start_s,gpu_end_s,status} => {
                    if let Some(r) = self.callback(*map, *serial, *epoch) {
                        r.late |= s < *gpu_end_s || s - r.submit >= 5.;
                        let duplicate = r.gpu.replace((*gpu_start_s,*gpu_end_s,*status)).is_some();
                        self.bad |= duplicate;
                    }
                }
                _ => {}
            }
        }
        fn callback(&mut self, map: bool, serial: usize, epoch: usize) -> Option<&mut Receipt> {
            let i = match (map,serial) {
                (false,60) => 0,
                (true,1..=60) => serial,
                _ => { self.bad = true; return None; }
            };
            if epoch == 0 || self.receipts[i].epoch != epoch {
                self.bad = true;
                return None;
            }
            Some(&mut self.receipts[i])
        }
        fn tracked(&self) -> impl Iterator<Item=&Receipt> {
            self.receipts.iter().filter(|r| r.epoch != 0)
        }
        fn verdict(&self, flight: bool, quiet: f64) -> Option<&'static str> {
            let all = self.tracked().all(|r| r.gpu.is_some() && r.present.is_some());
            if self.bad {
                return (all || quiet >= 5.).then_some("invalid");
            }
            if self.frames == 0 || (self.frames < 60 && quiet < 2.5) {
                return None;
            }
            if !all {
                return (quiet >= 5.).then_some("missing");
            }
            if (self.receipts[0].epoch != 0) != flight {
                return Some("invalid");
            }
            // Preserve callbacks independently of whether they prove display.
            // A zero received while streaming must not cut off the final draw.
            if !self.current && self.frames < 60 && quiet < 5. {
                return None;
            }
            let (mut start,mut show)=(0.,0.);
            for r in self.tracked() {
                let (a,b,status)=r.gpu?;
                let t=r.present?;
                if status != 4 || !a.is_finite() || !b.is_finite()
                    || !(r.submit > 0. && r.submit <= a && a > start && b > a) {
                    return Some("invalid");
                }
                if r.late || !t.is_finite() || t <= show || t < b {
                    return Some("unconfirmed");
                }
                start=a;
                show=t;
            }
            if self.current && lab218::settle_state(5000) != "confirmed" {
                return Some("unconfirmed");
            }
            Some(if !self.current { "unsettled" } else if self.frames == 60 { "observed" } else { "idle" })
        }
        fn summary(&self, stop: &str) -> Value {
            json!({"schema":2,"map_frames":self.frames,
                "final_epoch":if self.frames>0 && self.frames<=60 {self.receipts[self.frames].epoch} else {0},
                "gpu_callbacks":self.tracked().filter(|r|r.gpu.is_some()).count(),
                "present_callbacks":self.tracked().filter(|r|r.present.is_some()).count(),
                "zero_present":self.tracked().filter(|r|r.present==Some(0.)).count(),
                "settle_epoch":self.receipts.get(self.frames).map_or(0, |r|r.settle),
                "settled":self.current,"confirmed":matches!(stop,"observed"|"idle")})
        }
    }

    fn export(r: &Recorder) {
        let started = now();
        let mut index = 0;
        let mut state = Handoff::new(started);
        let (count, stop) = loop {
            while let Some((s,e)) = r.slots.get(index).and_then(OnceLock::get) {
                state.observe(index, *s, e);
                index += 1;
            }
            let observed = r.next.load(Acquire);
            let current = now();
            let timeout = current - started >= 145.;
            let reason = if observed & OVERFLOW != 0 {
                Some("overflow")
            } else if timeout {
                Some("timeout")
            } else {
                state.verdict(r.flight, current - state.last)
            };
            if let Some(reason) = reason {
                if seal_slots(&r.next, observed, index, timeout) {
                    break (observed & COUNT, reason);
                }
                if r.slots.get(index).and_then(OnceLock::get).is_some() {
                    continue;
                }
            }
            std::thread::sleep(std::time::Duration::from_millis(50));
        };
        OPEN.store(false, Release);
        finish_export(r, index, count, stop, &state);
    }

    // Only reached on the existing diagnostic worker after capture has closed.
    // Produce one encoding for both transports. Keep original slot numbers even
    // on incomplete reservations. The end record must never certify a gap.
    fn finish_export(r: &Recorder, scanned: usize, count: usize, stop: &str, handoff: &Handoff) {
        let mut body = Vec::new();
        let mut complete = true;
        let mut lines = 0usize;
        let mut build = 0;
        for (i, slot) in r.slots.iter().take(count).enumerate() {
            let Some((s, e)) = slot.get() else {
                complete = false;
                continue;
            };
            let Ok(mut v) = serde_json::to_value(e) else {
                complete = false;
                continue;
            };
            match e {
                Event::Renderer { build: n, .. } if i == 0 => build = *n,
                Event::Ready => {
                    v["lab"] =
                        serde_json::from_str::<Value>(&lab218::meta_json()).unwrap_or_default()
                }
                Event::Load => {
                    v["detail"] =
                        serde_json::from_str::<Value>(&lab218::load_json()).unwrap_or_default()
                }
                _ => {}
            }
            annotate(r,e,&mut v);
            v["s"] = (*s).into();
            v["seq"] = i.into();
            v["run"] = r.run.as_str().into();
            body.extend_from_slice(v.to_string().as_bytes());
            body.push(b'\n');
            lines += 1;
        }
        let stop = if matches!(stop, "overflow" | "timeout") {
            stop
        } else if !complete || scanned != count || build == 0 {
            "invalid"
        } else {
            stop
        };
        let end = json!({"s":now(),"event":"end","run":r.run,"launch":r.launch,"build_count":lab218::latest_started(),"cause_bad":BAD.load(Acquire),"seq":count.min(LIMIT),
                         "reserved":count,"stop":stop,"handoff":handoff.summary(stop)});
        body.extend_from_slice(end.to_string().as_bytes());
        body.push(b'\n');
        let mut crc = flate2::Crc::new();
        crc.update(&body);
        let commit = json!({
            "schema":3,"run":r.run,"build":build,"launch":r.launch,
            "entry":if r.flight { "flight" } else { "cold" },
            "bytes":body.len(),"lines":lines+1,"crc32":format!("{:08x}",crc.sum()),
            "stop":stop,"reserved":count
        });
        if let Err(e) = publish_files(&r.run, &body, commit.to_string().as_bytes()) {
            eprintln!("DuoMapFile219 error run={} kind={:?}", r.run, e.kind());
        }
        // The old reader may terminate the process on 'end' or 'invalid'.
        // Publish the private file pair before the first console event.
        if let Ok(text) = std::str::from_utf8(&body) {
            for line in text.lines() {
                eprintln!("DuoMap219 {line}");
            }
        }
    }

    fn publish_files(run: &str, body: &[u8], marker: &[u8]) -> std::io::Result<()> {
        use std::fs;
        use std::io::{Error, ErrorKind, Write};
        use std::path::PathBuf;
        // init() admits only map-[A-Za-z0-9-]{1,44}. No user path or fallback.
        let home = std::env::var_os("HOME")
            .map(PathBuf::from)
            .filter(|p| p.is_absolute())
            .ok_or_else(|| Error::from(ErrorKind::NotFound))?;
        let docs = home.join("Documents");
        if !fs::symlink_metadata(&docs)?.is_dir() {
            return Err(ErrorKind::InvalidInput.into());
        }
        let parent = docs.join("SkyTrials");
        match fs::create_dir(&parent) {
            Ok(()) => {}
            Err(e) if e.kind() == ErrorKind::AlreadyExists => {}
            Err(e) => return Err(e),
        }
        if !fs::symlink_metadata(&parent)?.is_dir() {
            return Err(ErrorKind::InvalidInput.into());
        }
        let dir = parent.join(run);
        fs::create_dir(&dir)?;
        let write = |name: &str, data: &[u8]| -> std::io::Result<()> {
            let tmp = dir.join(format!("{name}.part"));
            let mut file = fs::OpenOptions::new().create_new(true).write(true).open(&tmp)?;
            let written = file.write_all(data).and_then(|_| file.sync_all());
            drop(file);
            let result = written.and_then(|_| fs::rename(&tmp, dir.join(name)));
            if result.is_err() {
                let _ = fs::remove_file(&tmp);
            }
            result
        };
        write("map219.jsonl", body)?;
        write("map219.commit.json", marker)
    }
    fn bundle_build() -> u64 {
        use objc::class;
        // Read on the main thread. No borrowed Foundation object escapes.
        unsafe {
            let bundle: *mut Object = msg_send![class!(NSBundle), mainBundle];
            let key: *mut Object =
                msg_send![class!(NSString),stringWithUTF8String:c"CFBundleVersion".as_ptr()];
            let version: *mut Object = msg_send![bundle,objectForInfoDictionaryKey:key];
            if version.is_null() {
                return 0;
            }
            let n: i64 = msg_send![version, longLongValue];
            n.max(0) as u64
        }
    }
    pub(super) fn init() {
        let args: Vec<_> = std::env::args().collect();
        if !args.iter().any(|a| a == "--map-cut219") {
            return;
        }
        READ_ONLY.store(true, Release);
        if !lab218::diag_on() {
            return;
        }
        let count = |k: &str| args.iter().filter(|s| s.as_str() == k).count();
        let arg = |k: &str| args.windows(2).find(|p| p[0] == k).map(|p| p[1].as_str());
        let flight = count("--fly") == 1;
        if count("--map") + count("--fly") != 1
            || !["--run", "--diag219", "--map-cut219"]
                .iter()
                .all(|k| count(k) == 1)
            || !["--period", "--quality"]
                .iter()
                .all(|k| count(k) == 0 || (count(k) == 1 && arg(k).is_some()))
            || arg("--diag219") != Some("load")
            || !matches!(arg("--period").unwrap_or("0"), "0" | "1")
            || !matches!(arg("--quality").unwrap_or("1"), "1" | "2")
            || args.iter().any(|a| {
                a.starts_with("--")
                    && !matches!(
                        a.as_str(),
                        "--map"
                            | "--fly"
                            | "--map-cut219"
                            | "--run"
                            | "--diag219"
                            | "--quality"
                            | "--period"
                    )
            })
        {
            return;
        }
        let Some(run) = arg("--run") else { return };
        if !run.starts_with("map-")
            || !(5..=48).contains(&run.len())
            || !run.bytes().all(|c| c.is_ascii_alphanumeric() || c == b'-')
        {
            return;
        }
        let build = bundle_build();
        let recorder = Recorder {
            launch: startup_id(), build,
            run: run.into(),
            flight,
            next: AtomicUsize::new(0),
            slots: (0..LIMIT)
                .map(|_| OnceLock::new())
                .collect::<Vec<_>>()
                .into_boxed_slice(),
        };
        if RUN.set(recorder).is_err() {
            invalid("renderer restarted");
            return;
        }
        MAP.store(!flight, Release);
        OPEN.store(true, Release);
        event(Event::Renderer {
            build,
            entry: if flight { "flight" } else { "cold" },
        });
        if !flight {
            event(Event::Cut { flight_frames: 0 });
        }
        let worker = std::thread::Builder::new()
            .name("map219-export".into())
            .spawn(|| {
                if let Some(r) = RUN.get() {
                    export(r);
                }
            });
        if worker.is_err() {
            OPEN.store(false, Release);
            let r = RUN.get().expect("recorder installed");
            let count = r.next.fetch_or(CLOSED, AcqRel) & COUNT;
            eprintln!("DuoMapFile219 error run={} kind=worker_unavailable", r.run);
            // No recorder started. Retain startup rows and terminate with failure.
            finish_export(r, 0, count, "invalid", &Handoff::new(now()));
        }
    }
    pub(in super::super) fn before_tick(c: &mut Client) {
        if !OPEN.load(Acquire) || !SWITCH.swap(false, AcqRel) {
            return;
        }
        if c.trial.is_some() || c.ui.mode != 2 || c.session.is_none() || !c.active {
            invalid("lost flight");
            return;
        }
        event(Event::Cut {
            flight_frames: FLIGHT.load(Acquire),
        });
        c.action(Action::Map);
        MAP.store(true, Release);
    }
    pub(super) fn ready() {
        if OPEN.load(Acquire) {
            event(Event::Ready);
            event(Event::Load);
        }
    }
    pub(super) fn draw(map: bool, flight: bool) -> Option<f64> {
        let t = begin()?;
        if map != MAP.load(Acquire) || map == flight {
            invalid("unexpected scene");
            return None;
        }
        Some(t)
    }
    pub(super) fn capture(
        start: f64,
        seed: Option<Seed>,
        scene: Option<&Scene>,
        cmd: &CommandBufferRef,
        drawable: &MetalDrawableRef,
        v: &View,
        input: [u32; 2],
        out: [u32; 2],
        fx: bool,
        allocated: u64,
        encode_ms: f64,
        drawable_ms: f64,
    ) -> Option<(Row, Option<Edge>)> {
        let Some(scene) = scene else {
            event(Event::Shell {
                start_s: start,
                quality: v.quality,
                period: v.period,
            });
            return None;
        };
        let map = v.map;
        let serial = if map {
            FRAMES.load(Acquire)
        } else {
            FLIGHT.load(Acquire)
        } + 1;
        if serial > 60 {
            return None;
        }
        // Reserve before arming either callback. FROZEN cannot abandon this
        // slot, and ordinary closure cannot pass an unfilled reservation.
        let epoch = claim(&RUN.get()?.next, false, map && serial == 60)? + 1;
        let settle_epoch = if map { lab218::settle_begin() } else { 0 };
        let drawable_id: u64 = unsafe { msg_send![drawable, drawableID] };
        let edge = bind(seed,map,serial,epoch,drawable_id,settle_epoch);
        if map || serial == 60 {
            let shown = RcBlock::new(move |raw: *mut std::ffi::c_void| {
                let obj = raw.cast::<Object>();
                let t: f64 = unsafe { msg_send![obj, presentedTime] };
                let drawable_id: u64 = unsafe { msg_send![obj, drawableID] };
                if map { lab218::settle_presented(settle_epoch,t); }
                if let Some(e) = edge { keep(&SHOW,e.child(6)); }
                event(Event::Present {
                    epoch, settle_epoch, drawable_id,
                    map,
                    serial,
                    present_s: t,
                });
            });
            let complete = RcBlock::new(move |raw: *mut std::ffi::c_void| {
                let obj = raw.cast::<Object>();
                let a: f64 = unsafe { msg_send![obj, GPUStartTime] };
                let b: f64 = unsafe { msg_send![obj, GPUEndTime] };
                let status: isize = unsafe { msg_send![obj, status] };
                if let Some(e) = edge { keep(&GPU,e.child(5)); }
                event(Event::Complete {
                    epoch,
                    map,
                    serial,
                    gpu_start_s: a,
                    gpu_end_s: b,
                    status,
                });
            });
            unsafe {
                let p: *mut Object = std::ptr::from_ref(&*shown).cast_mut().cast();
                let c: *mut Object = std::ptr::from_ref(&*complete).cast_mut().cast();
                let _: () = msg_send![drawable,addPresentedHandler:p];
                let _: () = msg_send![cmd,addCompletedHandler:c];
            }
        }
        let (uploads, charged_bytes) = scene.uploaded();
        Some((Row {
            epoch, settle_epoch, drawable_id,
            serial,
            start_s: start,
            submit_s: 0.,
            map,
            quality: v.quality,
            period: v.period,
            rt: v.rays,
            fx,
            preview: v.preview,
            w: input[0],
            h: input[1],
            out_w: out[0],
            out_h: out[1],
            library: scene.experiment218.library,
            allocated_bytes: allocated,
            encode_ms,
            drawable_ms,
            uploads,
            charged_bytes,
            streaming: scene.streaming(),
            camera: v.camera,
            vp: v.vp.to_cols_array(),
            x: v.pose.p.x,
            y: v.pose.p.y,
            z: v.pose.p.z,
        },edge))
    }
    pub(super) fn stamp(row: &mut Option<(Row, Option<Edge>)>) {
        if let Some((row,_)) = row { row.submit_s = now(); }
    }
    pub(super) fn submitted(row: Option<(Row, Option<Edge>)>) {
        if let Some((row,edge)) = row {
            let (map, i) = (row.map, row.serial);
            let Some(rec) = RUN.get() else { return };
            if let Some(e) = edge { committed(e,rec.flight); }
            let slot = &rec.slots[row.epoch - 1];
            if slot.set((now(),Event::Frame(row))).is_err() {
                invalid("duplicate frame ticket");
                return;
            }
            if map {
                FRAMES.store(i, Release);
            } else {
                FLIGHT.store(i, Release);
                if i == 60 {
                    SWITCH.store(true, Release);
                }
            }
        }
    }
}
