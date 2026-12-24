use crate::gpu::{self, Gpu};
use wgpu as w;
pub struct Post {
    pub target: w::TextureView,
    layout: w::BindGroupLayout,
    group: w::BindGroup,
    pipe: w::RenderPipeline,
    #[cfg(all(target_os = "ios", target_abi = "sim"))]
    probe: Option<(w::RenderPipeline, w::TextureView)>,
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
        let make = |entry| {
            d.create_render_pipeline(&w::RenderPipelineDescriptor {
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
                    entry_point: Some(entry),
                    targets: &[Some(gpu.format.into())],
                    compilation_options: Default::default(),
                }),
                primitive: Default::default(),
                depth_stencil: None,
                multisample: Default::default(),
                multiview: None,
                cache: None,
            })
        };
        let disabled = cfg!(all(target_os = "ios", target_abi = "sim"))
            && std::env::args().any(|a| a == "--no-edge-aa");
        let pipe = make(if disabled || std::env::var("SKYARC_AA").is_ok_and(|v| v == "0") { "color_only" } else { "fs" });
        Self {
            target,
            group,
            pipe,
            #[cfg(all(target_os = "ios", target_abi = "sim"))]
            probe: (!disabled
                && std::env::args().any(|a| a == "--profile-simulator")
                && std::env::args().any(|a| a == "--probe-aa"))
            .then(|| (make("color_only"), Self::image(gpu, dim, &layout).0)),
            layout,
        }
    }
    pub fn resize(&mut self, gpu: &Gpu, dim: [u32; 2]) {
        (self.target, self.group) = Self::image(gpu, dim, &self.layout);
        #[cfg(all(target_os = "ios", target_abi = "sim"))]
        if let Some((_, view)) = &mut self.probe {
            *view = Self::image(gpu, dim, &self.layout).0;
        }
    }
    pub fn finish(
        &self,
        e: &mut w::CommandEncoder,
        output: &w::TextureView,
        overlay: Option<(&crate::hud::Hud, u32)>,
    ) {
        self.filter(e, output, overlay, &self.pipe);
    }
    // Matched post-process pairs use this exact frame as the immutable source.
    // Include the fence in both timings and alternate order to cancel clock drift.
    #[cfg(all(target_os = "ios", target_abi = "sim"))]
    pub fn measure(&self, g: &Gpu, seq: u32) -> [u64; 2] {
        let Some((bypass, target)) = &self.probe else {
            return [0; 2];
        };
        let mut times = [0; 2];
        for i in 0..2 {
            let j = i ^ (seq as usize & 1);
            let pipe = if j == 0 { &self.pipe } else { bypass };
            let mut encoder = g.device.create_command_encoder(&Default::default());
            for _ in 0..32 {
                self.filter(&mut encoder, target, None, pipe);
            }
            let cmd = encoder.finish();
            let now = std::time::Instant::now();
            g.queue.submit(Some(cmd));
            let _ = g.device.poll(w::Maintain::Wait);
            times[j] = (now.elapsed().as_nanos() / 32) as u64;
        }
        times
    }
    fn filter(
        &self,
        e: &mut w::CommandEncoder,
        output: &w::TextureView,
        overlay: Option<(&crate::hud::Hud, u32)>,
        pipe: &w::RenderPipeline,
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
        r.set_pipeline(pipe);
        r.set_bind_group(0, &self.group, &[]);
        r.draw(0..3, 0..1);
        if let Some((hud, n)) = overlay {
            hud.overlay(&mut r, n);
        }
    }
}
