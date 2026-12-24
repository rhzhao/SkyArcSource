use crate::gpu::{self, Gpu};
use wgpu as w;
pub struct Post {
    pub target: w::TextureView,
    layout: w::BindGroupLayout,
    group: w::BindGroup,
    pipe: w::RenderPipeline,
}
impl Post {
    fn image(
        gpu: &Gpu,
        dim: [u32; 2],
        layout: &w::BindGroupLayout,
    ) -> (w::TextureView, w::BindGroup) {
        let d = &gpu.device;
        let t = gpu::attachment(d, dim, gpu.format, 1, w::TextureUsages::TEXTURE_BINDING);
        let target = t.create_view(&Default::default());
        let s = d.create_sampler(&w::SamplerDescriptor {
            min_filter: w::FilterMode::Linear,
            mag_filter: w::FilterMode::Linear,
            ..Default::default()
        });
        let group = gpu::bind(
            d,
            layout,
            &[
                w::BindingResource::TextureView(&target),
                w::BindingResource::Sampler(&s),
            ],
        );
        (target, group)
    }
    pub fn new(gpu: &Gpu, dim: [u32; 2]) -> Self {
        let d = &gpu.device;
        let layout = gpu::group_layout(
            d,
            &[
                gpu::tex(w::TextureSampleType::Float { filterable: true }),
                w::BindingType::Sampler(w::SamplerBindingType::Filtering),
            ],
        );
        let (target, group) = Self::image(gpu, dim, &layout);
        let shader = d.create_shader_module(w::ShaderModuleDescriptor {
            label: Some("edge AA"),
            source: w::ShaderSource::Wgsl(include_str!("../shaders/post.wgsl").into()),
        });
        let pipeline = d.create_pipeline_layout(&w::PipelineLayoutDescriptor {
            label: None,
            bind_group_layouts: &[&layout],
            push_constant_ranges: &[],
        });
        let pipe = d.create_render_pipeline(&w::RenderPipelineDescriptor {
            label: Some("post"),
            layout: Some(&pipeline),
            vertex: w::VertexState {
                module: &shader,
                entry_point: Some("vs"),
                buffers: &[],
                compilation_options: Default::default(),
            },
            fragment: Some(w::FragmentState {
                module: &shader,
                entry_point: Some("fs"),
                targets: &[Some(gpu.format.into())],
                compilation_options: Default::default(),
            }),
            primitive: Default::default(),
            depth_stencil: None,
            multisample: Default::default(),
            multiview: None,
            cache: None,
        });
        Self {
            target,
            layout,
            group,
            pipe,
        }
    }
    pub fn resize(&mut self, gpu: &Gpu, dim: [u32; 2]) {
        (self.target, self.group) = Self::image(gpu, dim, &self.layout);
    }
    pub fn finish(
        &self,
        e: &mut w::CommandEncoder,
        output: &w::TextureView,
        overlay: Option<(&crate::hud::Hud, u32)>,
    ) {
        let mut r = e.begin_render_pass(&w::RenderPassDescriptor {
            label: Some("final AA"),
            color_attachments: &[Some(w::RenderPassColorAttachment {
                view: output,
                resolve_target: None,
                ops: w::Operations {
                    load: w::LoadOp::Clear(w::Color::BLACK),
                    store: w::StoreOp::Store,
                },
            })],
            ..Default::default()
        });
        r.set_pipeline(&self.pipe);
        r.set_bind_group(0, &self.group, &[]);
        r.draw(0..3, 0..1);
        if let Some((hud, n)) = overlay {
            hud.overlay(&mut r, n);
        }
    }
}
