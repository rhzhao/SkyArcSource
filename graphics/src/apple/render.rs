//! Direct Metal path. No Dev renderer, software tracing or Swift trampoline.
use super::{fx::Scaler, ray::Rays};
use crate::{
    period::TimeOfDay,
    world::{self, Mesh, Vertex},
};
use core_graphics_types::geometry::CGSize;
use foreign_types::ForeignType;
use glam::{Mat4, Vec3, Vec4};
use metal::*;
use objc::{msg_send, runtime::Object, sel, sel_impl};
use std::sync::{Arc, Condvar, Mutex};
type Gate = Arc<(Mutex<bool>, Condvar)>;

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

#[repr(C)]
#[derive(Copy, Clone, bytemuck::Pod, bytemuck::Zeroable)]
pub(crate) struct Packed {
    p: [f32; 3],
    n: [i8; 4],
    paint: [u8; 4],
    part: f32,
}
const _: () = assert!(std::mem::size_of::<Packed>() == 24);
impl From<&Vertex> for Packed {
    fn from(v: &Vertex) -> Self {
        let [x, y, z] = v.n.map(|c| (c.clamp(-1., 1.) * 127.).round() as i8);
        let [r, g, b, k] = v.paint;
        let [r, g, b] = [r, g, b].map(|c| (c.clamp(0., 1.).sqrt() * 255.).round() as u8);
        Self {
            p: v.p,
            n: [x, y, z, 0],
            paint: [r, g, b, k.round() as u8],
            part: v.part,
        }
    }
}

use std::{
    collections::VecDeque,
    sync::mpsc::{self, Receiver},
    time::Instant,
};

const COLOR: MTLPixelFormat = MTLPixelFormat::BGRA8Unorm_sRGB;
const DEPTH: MTLPixelFormat = MTLPixelFormat::Depth32Float;
type Pipe = RenderPipelineState;
pub(super) struct View {
    pub rig: [Vec4; 3],
    pub vp: Mat4,
    pub eye: Vec3,
    pub model: Option<Mat4>,
    pub gear: bool,
    pub drone: bool,
    pub time: f32,
    pub period: u8,
    pub quality: u8,
    pub preview: bool,
    pub map: bool,
    pub rays: bool,
}
#[repr(C)]
struct Globals {
    vp: Mat4,
    inv: Mat4,
    model: Mat4,
    eye: Vec4,
    sun: Vec4,
    params: Vec4,
    screen: Vec4,
    rig: [Vec4; 3],
}
fn pipeline(d: &DeviceRef, l: &LibraryRef, name: &str, depth: bool) -> Result<Pipe, String> {
    let p = RenderPipelineDescriptor::new();
    p.set_label(name);
    let vs = l.get_function(&format!("{name}_vs"), None)?;
    let fs = l.get_function(&format!("{name}_fs"), None)?;
    p.set_vertex_function(Some(&vs));
    p.set_fragment_function(Some(&fs));
    p.color_attachments()
        .object_at(0)
        .unwrap()
        .set_pixel_format(COLOR);
    if depth {
        p.set_depth_attachment_pixel_format(DEPTH)
    }
    d.new_render_pipeline_state(&p)
}
fn library(d: &DeviceRef, rt: bool) -> Result<Library, String> {
    let source = format!(
        "#define SKY_RT {}\n{}",
        u8::from(rt),
        include_str!("scene.metal")
    );
    d.new_library_with_source(&source, &CompileOptions::new())
}
struct Page {
    v: Buffer,
    i: Buffer,
    count: u64,
    cut: u64,
    kind: u32,
    lo: Vec3,
    hi: Vec3,
}
impl Page {
    fn upload(d: &DeviceRef, m: &Mesh, kind: u32) -> Option<Self> {
        let mut lo = Vec3::splat(f32::INFINITY);
        let mut hi = -lo;
        for v in &m.vertices {
            let p = Vec3::from_array(v.p);
            lo = lo.min(p);
            hi = hi.max(p);
        }
        let packed: Vec<_> = m.vertices.iter().map(Packed::from).collect();
        Some(Self {
            v: buffer(d, bytemuck::cast_slice(&packed))?,
            i: buffer(d, bytemuck::cast_slice(&m.indices))?,
            count: m.indices.len() as u64,
            cut: m.cut as u64,
            kind,
            lo,
            hi,
        })
    }
    fn visible(&self, planes: &[Vec4; 5]) -> bool {
        planes.iter().all(|p| {
            p.truncate().dot(Vec3::select(
                p.truncate().cmpgt(Vec3::ZERO),
                self.hi,
                self.lo,
            )) + p.w
                >= -0.01
        })
    }
    fn draw(&self, enc: &RenderCommandEncoderRef, gear: bool) {
        enc.set_vertex_buffer(0, Some(&self.v), 0);
        let count = if !gear && self.cut > 0 {
            self.cut
        } else {
            self.count
        };
        enc.draw_indexed_primitives(
            MTLPrimitiveType::Triangle,
            count,
            MTLIndexType::UInt32,
            &self.i,
            0,
        );
    }
}
struct Scene {
    pages: Vec<Page>,
    jet: Page,
    outfit: Page,
    drone: Page,
    rt: Option<(Pipe, Rays)>,
}
impl Scene {
    fn build(d: &DeviceRef, q: &CommandQueueRef, gate: Gate) -> Option<Self> {
        let mut oom = false;
        let t = Instant::now();
        let mut pages = vec![];
        let mut tris = vec![];
        world::apple::build(
            |m, kind| {
                if !oom && !m.indices.is_empty() {
                    if let Some(p) = Page::upload(d, m, kind) {
                        pages.push(p)
                    } else {
                        oom = true;
                    }
                }
            },
            |p| tris.push(p),
        );
        if oom {
            return None;
        }
        let mut ocean = Mesh::default();
        for (x, z) in [(-1., -1.), (-1., 1.), (1., 1.), (1., -1.)] {
            ocean.vertices.push(Vertex {
                p: [80000. * x, 0., 80000. * z],
                n: [0., 1., 0.],
                paint: [0.02, 0.1, 0.18, 0.],
                part: 0.,
            });
        }
        ocean.indices = vec![0, 1, 2, 0, 2, 3];
        pages.push(Page::upload(d, &ocean, 4)?);
        let jet = Page::upload(d, &world::aircraft(), 3)?;
        let outfit = Page::upload(d, &world::outfit(), 3)?;
        let drone = Page::upload(d, &world::quad::model(), 3)?;
        // Do not submit acceleration-structure work while UIKit is suspended.
        let guard = gate
            .1
            .wait_while(gate.0.lock().unwrap(), |active| !*active)
            .unwrap();
        let rt = Rays::build(d, q, &tris)
            .and_then(|r| Ok((pipeline(d, &*library(d, true)?, "world", true)?, r)));
        drop(guard);
        match &rt {
            Ok((_, r)) => eprintln!("Metal HW RT • {} triangles", r.triangles()),
            Err(e) => eprintln!("RT OFF • {e}"),
        }
        eprintln!(
            "Metal scene {:?}, {} pages, {} triangles, {} MiB",
            t.elapsed(),
            pages.len(),
            pages.iter().map(|p| p.count / 3).sum::<u64>(),
            pages
                .iter()
                .map(|p| p.v.length() + p.i.length())
                .sum::<u64>()
                >> 20
        );
        Some(Self {
            pages,
            jet,
            outfit,
            drone,
            rt: rt.ok(),
        })
    }
}
fn texture(d: &DeviceRef, size: [u32; 2], fmt: MTLPixelFormat, shared: bool) -> Option<Texture> {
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
    } else if fmt == DEPTH {
        MTLTextureUsage::RenderTarget
    } else {
        MTLTextureUsage::RenderTarget | MTLTextureUsage::ShaderRead
    });
    allocate_texture(d, &t)
}
struct Surface {
    wants_fx: bool,
    output: [u32; 2],
    input: [u32; 2],
    color: Texture,
    depth: Texture,
    fx: Option<Scaler>,
}
pub(super) struct Renderer {
    layer: MetalLayer,
    d: Device,
    q: CommandQueue,
    sky: Pipe,
    world: Pipe,
    overlay: Pipe,
    z: DepthStencilState,
    surface: Option<Surface>,
    ui: Option<Texture>,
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
        let lib = library(&d, false)?;
        let sky = pipeline(&d, &lib, "sky", true)?;
        let world = pipeline(&d, &lib, "world", true)?;
        let overlay = pipeline(
            &d,
            &*d.new_library_with_source(include_str!("composite.metal"), &CompileOptions::new())?,
            "compose",
            false,
        )?;
        let z = DepthStencilDescriptor::new();
        z.set_depth_compare_function(MTLCompareFunction::GreaterEqual);
        z.set_depth_write_enabled(true);
        let z = d.new_depth_stencil_state(&z);
        let (tx, pending) = mpsc::channel();
        let gate = Arc::new((Mutex::new(true), Condvar::new()));
        let init_gate = gate.clone();
        let worker = d.clone();
        std::thread::Builder::new()
            .name("SkyArc Metal scene".into())
            .spawn(move || {
                objc::rc::autoreleasepool(|| {
                    if let Some(scene) =
                        Scene::build(&worker, &worker.new_command_queue(), init_gate)
                    {
                        let _ = tx.send(scene);
                    }
                })
            })
            .map_err(|e| e.to_string())?;
        Ok(Self {
            layer,
            d,
            q,
            sky,
            world,
            overlay,
            z,
            surface: None,
            ui: None,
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
        *self.gate.0.lock().unwrap() = active;
        if active {
            self.gate.1.notify_all();
        } else {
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
    pub fn ready(&self) -> bool {
        self.scene.is_some()
    }
    pub fn supports_rt(&self) -> bool {
        !self.disable_rt && self.scene.as_ref().is_some_and(|s| s.rt.is_some())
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
        self.ui = Some(tex);
    }
    pub fn draw(&mut self, out: [u32; 2], v: View, verify: bool) -> bool {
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
            let (Some(color), Some(depth)) = (
                texture(&self.d, input, COLOR, false),
                texture(&self.d, input, DEPTH, false),
            ) else {
                eprintln!("Metal render target allocation failed {input:?}");
                self.failed = true;
                return false;
            };
            self.surface = Some(Surface {
                wants_fx,
                output: out,
                input,
                color,
                depth,
                fx,
            });
        }
        let s = self.surface.as_ref().unwrap();
        let Some(drawable) = self.layer.next_drawable() else {
            return false;
        };
        let cmd = self.q.new_command_buffer();
        let pass = RenderPassDescriptor::new();
        let color = pass.color_attachments().object_at(0).unwrap();
        color.set_texture(Some(&s.color));
        color.set_load_action(MTLLoadAction::Clear);
        color.set_store_action(MTLStoreAction::Store);
        let depth = pass.depth_attachment().unwrap();
        depth.set_texture(Some(&s.depth));
        depth.set_clear_depth(0.);
        depth.set_load_action(MTLLoadAction::Clear);
        depth.set_store_action(MTLStoreAction::DontCare);
        let enc = cmd.new_render_command_encoder(pass);
        let period = [
            TimeOfDay::Day,
            TimeOfDay::Dusk,
            TimeOfDay::Sunset,
            TimeOfDay::Night,
        ][v.period as usize];
        let mut g = Globals {
            vp: v.vp,
            inv: v.vp.inverse(),
            model: Mat4::IDENTITY,
            eye: v.eye.extend(v.time),
            sun: period.sun().extend(period.look().intensity),
            params: Vec4::new(v.period as f32, 0., v.quality as f32, 0.),
            screen: Vec4::new(input[0] as f32, input[1] as f32, v.drone as u8 as f32, 0.),
            rig: v.rig,
        };
        let send = |g: &Globals| {
            let ptr = std::ptr::from_ref(g).cast();
            let bytes = std::mem::size_of::<Globals>() as u64;
            enc.set_vertex_bytes(1, bytes, ptr);
            enc.set_fragment_bytes(1, bytes, ptr);
        };
        enc.set_render_pipeline_state(&self.sky);
        send(&g);
        enc.draw_primitives(MTLPrimitiveType::Triangle, 0, 3);
        if let Some(scene) = &self.scene {
            enc.set_depth_stencil_state(&self.z);
            if let Some((pipe, rays)) = scene.rt.as_ref().filter(|_| v.rays && !self.disable_rt) {
                enc.set_render_pipeline_state(pipe);
                rays.bind(enc);
            } else {
                enc.set_render_pipeline_state(&self.world)
            }
            let m = v.vp.transpose();
            let w = m.w_axis;
            let planes = [
                w + m.x_axis,
                w - m.x_axis,
                w + m.y_axis,
                w - m.y_axis,
                w - m.z_axis,
            ];
            let mut last = u32::MAX;
            for page in &scene.pages {
                if !page.visible(&planes) {
                    continue;
                }
                if page.kind != last {
                    g.params.y = page.kind as f32;
                    send(&g);
                    last = page.kind
                }
                page.draw(enc, true);
            }
            if let Some(model) = v.model {
                g.model = model;
                g.params.y = 3.;
                send(&g);
                if v.drone {
                    scene.drone.draw(enc, true)
                } else {
                    scene.jet.draw(enc, v.gear);
                    scene.outfit.draw(enc, true);
                }
            }
        }
        enc.end_encoding();
        let fx =
            s.fx.as_ref()
                .filter(|_| v.quality == 1 || (v.map && v.quality == 0 && !v.preview));
        let base = fx.map_or(&*s.color, |f| f.encode(cmd, &s.color));
        let pass = RenderPassDescriptor::new();
        let dst = pass.color_attachments().object_at(0).unwrap();
        dst.set_texture(Some(drawable.texture()));
        dst.set_load_action(MTLLoadAction::DontCare);
        dst.set_store_action(MTLStoreAction::Store);
        let enc = cmd.new_render_command_encoder(pass);
        enc.set_render_pipeline_state(&self.overlay);
        enc.set_fragment_texture(0, Some(base));
        enc.set_fragment_texture(1, self.ui.as_deref());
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

#[cfg(test)]
mod tests {
    #[test]
    #[ignore = "native Metal device"]
    fn validate_apple_programs() {
        objc::rc::autoreleasepool(|| {
            let d = metal::Device::system_default().unwrap();
            for rt in [false, true] {
                let lib = super::library(&d, rt).expect("MSL");
                for name in ["sky", "world"] {
                    super::pipeline(&d, &lib, name, true).expect("pipeline");
                }
            }
        });
    }
}
