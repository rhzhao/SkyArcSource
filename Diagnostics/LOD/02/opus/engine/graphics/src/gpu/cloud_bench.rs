//! Opt-in isolated measurement, including submit and completion divided by
//! passes per batch. No scene rendering, readback, presentation or VSync.
use super::*;
#[test]
#[ignore = "isolated Metal benchmark, run with --ignored --nocapture"]
fn cloud_sampling_ab() {
    let gpu = pollster::block_on(Gpu::open(None, [1536, 1080]));
    let d = &gpu.device;
    let target = view(&attachment(
        d,
        [768, 540],
        w::TextureFormat::Rgba16Float,
        1,
        w::TextureUsages::empty(),
    ));
    let seed = crate::vapour::seed();
    let noise: Vec<u8> = (0..65536)
        .flat_map(|i| [seed[i], seed[((i / 256 + 17) % 256) * 256 + (i + 37) % 256]])
        .collect();
    let map = bytes_map(&gpu, 256, w::TextureFormat::Rg8Unorm, &noise);
    let sampler = d.create_sampler(&w::SamplerDescriptor {
        address_mode_u: w::AddressMode::Repeat,
        address_mode_v: w::AddressMode::Repeat,
        mag_filter: w::FilterMode::Linear,
        min_filter: w::FilterMode::Linear,
        ..Default::default()
    });
    let buffer = array(
        d,
        "weather A/B",
        &[Uniforms::zeroed()],
        w::BufferUsages::UNIFORM | w::BufferUsages::COPY_DST,
    );
    let reference = SCENE
        .replace(
            "let budget=1.-.21*smoothstep(1800.,6200.,span.y-span.x);",
            "let budget=1.;",
        )
        .replace("cloud_density(pl,b-a)", "cloud_density(pl,0.)")
        .replace(
            "density_color(pl,den,sun,b-a)",
            "density_color(pl,den,sun,0.)",
        );
    assert!(
        reference.contains("let budget=1.;")
            && reference.contains("cloud_density(pl,0.)")
            && reference.contains("density_color(pl,den,sun,0.)")
    );
    let pipelines = [reference.as_str(), SCENE].map(|source| {
        let module = d.create_shader_module(w::ShaderModuleDescriptor {
            label: None,
            source: w::ShaderSource::Wgsl(source.into()),
        });
        let pipe = d.create_render_pipeline(&w::RenderPipelineDescriptor {
            label: None,
            layout: None,
            vertex: w::VertexState {
                module: &module,
                entry_point: Some("sky_vs"),
                buffers: &[],
                compilation_options: Default::default(),
            },
            fragment: Some(w::FragmentState {
                module: &module,
                entry_point: Some("cloud_fs"),
                targets: &[Some(w::TextureFormat::Rgba16Float.into())],
                compilation_options: Default::default(),
            }),
            depth_stencil: None,
            primitive: Default::default(),
            multisample: Default::default(),
            multiview: None,
            cache: None,
        });
        let group = bind(
            d,
            &pipe.get_bind_group_layout(0),
            &[
                buffer.as_entire_binding(),
                w::BindingResource::TextureView(&map),
                w::BindingResource::Sampler(&sampler),
            ],
        );
        (pipe, group)
    });
    for (alt, pitch) in [(345., 0.34), (2400., 0.08)] {
        let mut results = [vec![], vec![]];
        let mut u = Uniforms::zeroed();
        u.optics[1] = 1.;
        u.climate[0] = 1.;
        u.origin = [1420., alt, 2360., 0.];
        u.sun = world::lighting::light(true).extend(1.).to_array();
        let vp = Mat4::perspective_infinite_reverse_rh(0.94, 1536. / 1080., 0.1)
            * Mat4::look_to_rh(Vec3::ZERO, Vec3::new(0., pitch, -1.).normalize(), Vec3::Y);
        u.inv = vp.inverse().to_cols_array();
        for i in 0..44 {
            u.eye[3] = i as f32 / 4.;
            gpu.queue.write_buffer(&buffer, 0, bytemuck::bytes_of(&u));
            for j in [i % 2, 1 - i % 2] {
                let (pipe, group) = &pipelines[j];
                let mut enc = d.create_command_encoder(&Default::default());
                for _ in 0..12 {
                    let mut pass = enc.begin_render_pass(&w::RenderPassDescriptor {
                        color_attachments: &[Some(w::RenderPassColorAttachment {
                            view: &target,
                            resolve_target: None,
                            ops: w::Operations {
                                load: w::LoadOp::Clear(w::Color::BLACK),
                                store: w::StoreOp::Store,
                            },
                        })],
                        ..Default::default()
                    });
                    pass.set_pipeline(pipe);
                    pass.set_bind_group(0, group, &[]);
                    pass.draw(0..3, 0..1);
                }
                let cmd = enc.finish();
                let t = std::time::Instant::now();
                gpu.queue.submit(Some(cmd));
                let _ = d.poll(w::Maintain::Wait);
                if i >= 4 {
                    results[j].push(t.elapsed().as_nanos() / 12000);
                }
            }
        }
        for (index, list) in results.iter_mut().enumerate() {
            list.sort_unstable();
            eprintln!(
                "Cloud AB {alt}m adaptive={index} n=40 batch=12 P50={}us P95={}us",
                list[19], list[37]
            );
        }
    }
}
