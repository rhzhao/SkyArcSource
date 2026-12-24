//! Vector layer below the instrument glyphs. One instanced draw, no texture.
use super::Color;
use crate::gpu::Gpu;
use std::cell::Cell;
use wgpu as w;

pub const LIMIT: usize = 2048;
const HALO: Color = [0., 0.012, 0.025, 0.42];
type Stroke = [f32; 14]; // shape, color, style, canvas

/// Everything uses the same 1440-unit canvas as the text.
pub struct Ink {
    canvas: [f32; 2],
    pub items: Vec<Stroke>,
}
impl Ink {
    pub fn new(w: f32, h: f32) -> Self {
        Self {
            canvas: [w, h],
            items: Vec::new(),
        }
    }
    fn push(&mut self, s: [f32; 4], c: Color, style: [f32; 4]) {
        // A track can be projected from any attitude. Never hand NaN to the GPU.
        if s.iter().chain(&style).all(|v| v.is_finite()) {
            let [w, h] = self.canvas;
            self.items.push([
                s[0], s[1], s[2], s[3], c[0], c[1], c[2], c[3], style[0], style[1], style[2],
                style[3], w, h,
            ]);
        }
    }
    /// Plain line for panels, which already have a dark background.
    pub fn rule(&mut self, a: [f32; 2], b: [f32; 2], width: f32, c: Color) {
        self.push([a[0], a[1], b[0], b[1]], c, [0., width, 0., 0.]);
    }
    /// Line over the open scene, with a dark edge for bright cloud and water.
    pub fn line(&mut self, a: [f32; 2], b: [f32; 2], width: f32, c: Color) {
        self.rule(a, b, width + 2.6, HALO);
        self.rule(a, b, width, c);
    }
    pub fn ring(&mut self, at: [f32; 2], r: f32, width: f32, c: Color) {
        self.arc(at, r, width, 0., 4., c);
    }
    pub fn halo_ring(&mut self, at: [f32; 2], r: f32, width: f32, c: Color) {
        self.ring(at, r, width + 2.6, HALO);
        self.ring(at, r, width, c);
    }
    /// `mid` is clockwise from up, `half` is half of the covered angle.
    pub fn arc(&mut self, at: [f32; 2], r: f32, width: f32, mid: f32, half: f32, c: Color) {
        self.push([at[0], at[1], r, 0.], c, [1., width, mid, half]);
    }
    pub fn disc(&mut self, at: [f32; 2], r: f32, c: Color) {
        self.panel([at[0] - r, at[1] - r, 2. * r, 2. * r], r, c);
    }
    /// x, y, width, height
    pub fn panel(&mut self, r: [f32; 4], radius: f32, c: Color) {
        self.push(
            [r[0], r[1], r[0] + r[2], r[1] + r[3]],
            c,
            [2., radius, 0., 0.],
        );
    }
    pub fn frame(&mut self, r: [f32; 4], radius: f32, width: f32, c: Color) {
        self.push(
            [r[0], r[1], r[0] + r[2], r[1] + r[3]],
            c,
            [2., radius, width, 0.],
        );
    }
    pub fn dart(&mut self, at: [f32; 2], size: f32, angle: f32, c: Color) {
        self.push([at[0], at[1], size, 0.], c, [3., angle, 0., 0.]);
    }
    pub fn halo_dart(&mut self, at: [f32; 2], size: f32, angle: f32, c: Color) {
        self.dart(at, size + 2.4, angle, HALO);
        self.dart(at, size, angle, c);
    }
    pub fn diamond(&mut self, [x, y]: [f32; 2], r: f32, width: f32, c: Color) {
        let p = [[x, y - r], [x + r, y], [x, y + r], [x - r, y]];
        for color in [HALO, c] {
            let extra = if color == HALO { 2.6 } else { 0. };
            for i in 0..4 {
                self.rule(p[i], p[(i + 1) % 4], width + extra, color);
            }
        }
    }
    /// Four corners of a target box.
    pub fn corners(&mut self, [x, y]: [f32; 2], r: f32, width: f32, c: Color) {
        let leg = r * 0.45;
        for (sx, sy) in [(-1., -1.), (1., -1.), (1., 1.), (-1., 1.)] {
            let p = [x + sx * r, y + sy * r];
            self.line(p, [p[0] - sx * leg, p[1]], width, c);
            self.line(p, [p[0], p[1] - sy * leg], width, c);
        }
    }
}

pub struct Layer {
    pipe: w::RenderPipeline,
    items: w::Buffer,
    count: Cell<u32>,
}
impl Layer {
    pub fn new(gpu: &Gpu) -> Self {
        let d = &gpu.device;
        let shader = d.create_shader_module(w::ShaderModuleDescriptor {
            label: Some("tactical strokes"),
            source: w::ShaderSource::Wgsl(include_str!("strokes.wgsl").into()),
        });
        let layout = d.create_pipeline_layout(&w::PipelineLayoutDescriptor {
            label: Some("tactical strokes"),
            bind_group_layouts: &[],
            push_constant_ranges: &[],
        });
        let pipe = d.create_render_pipeline(&w::RenderPipelineDescriptor {
            label: Some("tactical strokes"),
            layout: Some(&layout),
            vertex: w::VertexState {
                module: &shader,
                entry_point: Some("stroke_vs"),
                buffers: &[w::VertexBufferLayout {
                    array_stride: 56,
                    step_mode: w::VertexStepMode::Instance,
                    attributes: &w::vertex_attr_array![
                        0=>Float32x4,1=>Float32x4,2=>Float32x4,3=>Float32x2],
                }],
                compilation_options: Default::default(),
            },
            fragment: Some(w::FragmentState {
                module: &shader,
                entry_point: Some("stroke_fs"),
                targets: &[Some(w::ColorTargetState {
                    format: gpu.format,
                    blend: Some(w::BlendState::ALPHA_BLENDING),
                    write_mask: w::ColorWrites::ALL,
                })],
                compilation_options: Default::default(),
            }),
            primitive: Default::default(),
            depth_stencil: None,
            multisample: Default::default(),
            multiview: None,
            cache: None,
        });
        let items = d.create_buffer(&w::BufferDescriptor {
            label: Some("tactical strokes"),
            size: 56 * LIMIT as u64,
            usage: w::BufferUsages::VERTEX | w::BufferUsages::COPY_DST,
            mapped_at_creation: false,
        });
        Self {
            pipe,
            items,
            count: Cell::new(0),
        }
    }
    pub fn upload(&self, gpu: &Gpu, items: &[Stroke]) {
        let items = &items[..items.len().min(LIMIT)];
        self.count.set(items.len() as u32);
        if !items.is_empty() {
            gpu.queue
                .write_buffer(&self.items, 0, bytemuck::cast_slice(items));
        }
    }
    pub fn draw(&self, p: &mut w::RenderPass) {
        if self.count.get() > 0 {
            p.set_pipeline(&self.pipe);
            p.set_vertex_buffer(0, self.items.slice(..));
            p.draw(0..6, 0..self.count.get());
        }
    }
}

#[cfg(test)]
#[test]
fn stroke_shader_is_valid() {
    let module = naga::front::wgsl::parse_str(include_str!("strokes.wgsl")).unwrap();
    naga::valid::Validator::new(
        naga::valid::ValidationFlags::all(),
        naga::valid::Capabilities::empty(),
    )
    .validate(&module)
    .unwrap();
}
