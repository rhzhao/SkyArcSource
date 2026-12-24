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
    ui: Texture,
    scene: Option<Scene>,
    pending: Receiver<Scene>,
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
                            let _ = tx.send(scene);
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
            ui,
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
        }
        if self.scene.is_none() && !self.failed {
            match self.pending.try_recv() {
                Ok(s) => {
                    self.scene = Some(s);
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
    pub fn overlay(&mut self, size: [u32; 2], data: &[u8]) {
        let Some(tex) = texture(&self.d, size, MTLPixelFormat::BGRA8Unorm, true) else {
            eprintln!("HUD allocation failed");
            return;
        };
        let [w, h] = size.map(u64::from);
        assert_eq!(data.len(), (w * h * 4) as usize);
        tex.replace_region(
            MTLRegion::new_2d(0, 0, w, h),
            0,
            data.as_ptr().cast(),
            4 * w,
        );
        self.ui = tex;
    }
    pub fn draw(
        &mut self,
        out: [u32; 2],
        mut v: View,
        session: Option<&Session>,
        verify: bool,
    ) -> bool {
        if self.submitted.len() >= 3 {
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

        let cmd = self.q.new_command_buffer();
        if let Some(scene) = &mut self.scene {
            v.rays &= !self.disable_rt;
            scene.encode(&self.d, cmd, &s.targets, &v, session, false);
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
        let Some(drawable) = self.layer.next_drawable() else {
            if let Some(scene) = &mut self.scene {
                scene.invalidate_shadows();
            }
            return false;
        };
        let base = fx.map_or(&*s.targets.color, |f| f.encode(cmd, &s.targets.color));
        let pass = RenderPassDescriptor::new();
        let dst = pass.color_attachments().object_at(0).unwrap();
        dst.set_texture(Some(drawable.texture()));
        dst.set_load_action(MTLLoadAction::DontCare);
        dst.set_store_action(MTLStoreAction::Store);
        let enc = cmd.new_render_command_encoder(pass);
        enc.set_render_pipeline_state(&self.overlay);
        enc.set_fragment_texture(0, Some(base));
        enc.set_fragment_texture(1, Some(&self.ui));
        enc.draw_primitives(MTLPrimitiveType::Triangle, 0, 3);
        enc.end_encoding();
        cmd.present_drawable(drawable);
        cmd.commit();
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
