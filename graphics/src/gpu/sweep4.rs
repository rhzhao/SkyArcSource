//! DIAGNOSTIC ONLY, test harness. Four single-sample frames at the standard 4x
//! sample positions, averaged in linear light before post, against native 4x.
//! Whole frames are repeated, so sweep4 is an upper bound on its cost.

use super::*;

const SIZE: [u32; 2] = [1024, 640];
/// Offsets from the pixel centre in pixels, y down.
const FOUR: [[f32; 2]; 4] = [[-0.125, -0.375], [0.375, -0.125], [-0.375, 0.125], [0.125, 0.375]];
const COPY: &str = "
@group(0) @binding(0) var source:texture_2d<f32>;
@vertex fn vs(@builtin(vertex_index) i:u32)->@builtin(position) vec4f{
 return vec4f(vec2f(f32((i<<1u)&2u),f32(i&2u))*2.-1.,0.,1.);
}
@fragment fn fs(@builtin(position) p:vec4f)->@location(0) vec4f{
 return textureLoad(source,vec2i(p.xy),0);
}";

fn sixteen() -> Vec<[f32; 2]> {
    (0..16).map(|i| [(i % 4) as f32 / 4. - 0.375, (i / 4) as f32 / 4. - 0.375]).collect()
}

fn read(gpu: &Gpu, target: &w::Texture) -> Vec<u8> {
    let buf = gpu.device.create_buffer(&w::BufferDescriptor {
        label: Some("Sweep readback"),
        size: u64::from(SIZE[0] * SIZE[1] * 4),
        usage: w::BufferUsages::MAP_READ | w::BufferUsages::COPY_DST,
        mapped_at_creation: false,
    });
    let mut enc = gpu.device.create_command_encoder(&Default::default());
    enc.copy_texture_to_buffer(
        target.as_image_copy(),
        w::TexelCopyBufferInfo {
            buffer: &buf,
            layout: w::TexelCopyBufferLayout {
                offset: 0,
                bytes_per_row: Some(4 * SIZE[0]),
                rows_per_image: None,
            },
        },
        target.size(),
    );
    gpu.queue.submit(Some(enc.finish()));
    buf.slice(..).map_async(w::MapMode::Read, |r| r.unwrap());
    gpu.device.poll(w::Maintain::Wait);
    let bytes = buf.slice(..).get_mapped_range().to_vec();
    bytes
}

fn rmse(a: &[u8], b: &[u8]) -> f64 {
    let sum: f64 = a.iter().zip(b).map(|(&x, &y)| (f64::from(x) - f64::from(y)).powi(2)).sum();
    (sum / (a.len() / 4 * 3) as f64).sqrt()
}

#[test]
#[ignore = "Diagnostic GPU probe. Set SKYARC_DEV_OUT to the output directory."]
fn dev_sweep4() {
    let dir = std::path::PathBuf::from(std::env::var_os("SKYARC_DEV_OUT").unwrap());
    fs::create_dir_all(&dir).unwrap();
    let views: Vec<u8> = std::env::var("SKYARC_VIEWS")
        .unwrap_or_else(|_| "33".into())
        .split(',')
        .map(|v| v.parse().unwrap())
        .collect();
    assert!(views.iter().all(|v| (33..=40).contains(v)));
    let mut csv = fs::File::create(dir.join("sweep.csv")).unwrap();
    writeln!(csv, "view,arm,frame,total_ms").unwrap();
    let gpu = pollster::block_on(Gpu::open(None, SIZE));
    let d = &gpu.device;
    let target = attachment(d, SIZE, gpu.format, 1, w::TextureUsages::COPY_SRC);
    let output = target.create_view(&Default::default());
    let accum = view(&attachment(
        d, SIZE, w::TextureFormat::Rgba16Float, 1, w::TextureUsages::TEXTURE_BINDING,
    ));
    let module = d.create_shader_module(w::ShaderModuleDescriptor {
        label: Some("Sweep copy"),
        source: w::ShaderSource::Wgsl(COPY.into()),
    });
    let copy = |format: w::TextureFormat, add: bool| {
        let sum = w::BlendComponent {
            src_factor: w::BlendFactor::Constant,
            dst_factor: w::BlendFactor::One,
            operation: w::BlendOperation::Add,
        };
        d.create_render_pipeline(&w::RenderPipelineDescriptor {
            label: Some("Sweep copy"),
            layout: None,
            vertex: w::VertexState {
                module: &module,
                entry_point: Some("vs"),
                buffers: &[],
                compilation_options: Default::default(),
            },
            fragment: Some(w::FragmentState {
                module: &module,
                entry_point: Some("fs"),
                targets: &[Some(w::ColorTargetState {
                    format,
                    blend: add.then_some(w::BlendState { color: sum, alpha: sum }),
                    write_mask: w::ColorWrites::ALL,
                })],
                compilation_options: Default::default(),
            }),
            primitive: Default::default(),
            depth_stencil: None,
            multisample: Default::default(),
            multiview: None,
            cache: None,
        })
    };
    let (gather, publish) = (copy(w::TextureFormat::Rgba16Float, true), copy(gpu.format, false));
    let pass = |enc: &mut w::CommandEncoder, pipe: &w::RenderPipeline, from: &w::TextureView,
                to: &w::TextureView, clear: bool, weight: f64| {
        let group = d.create_bind_group(&w::BindGroupDescriptor {
            label: None,
            layout: &pipe.get_bind_group_layout(0),
            entries: &[w::BindGroupEntry { binding: 0, resource: w::BindingResource::TextureView(from) }],
        });
        let mut p = enc.begin_render_pass(&w::RenderPassDescriptor {
            label: Some("Sweep copy"),
            color_attachments: &[Some(w::RenderPassColorAttachment {
                view: to,
                resolve_target: None,
                ops: w::Operations {
                    load: if clear { w::LoadOp::Clear(w::Color::TRANSPARENT) } else { w::LoadOp::Load },
                    store: w::StoreOp::Store,
                },
            })],
            depth_stencil_attachment: None,
            timestamp_writes: None,
            occlusion_query_set: None,
        });
        p.set_pipeline(pipe);
        p.set_bind_group(0, &group, &[]);
        p.set_blend_constant(w::Color { r: weight, g: weight, b: weight, a: weight });
        p.draw(0..3, 0..1);
    };
    for &id in &views {
        let period = [TimeOfDay::Day, TimeOfDay::Dusk, TimeOfDay::Sunset, TimeOfDay::Night]
            [(id as usize - 33) / 2];
        let camera = if id % 2 == 0 { 7 } else { 0 };
        let settings = Settings { camera, time_of_day: period, ..Default::default() };
        let mut images: Vec<(&str, Vec<u8>)> = Vec::new();
        for samples in [1, 4] {
            let scene = Renderer::for_period(&gpu, SIZE, samples, period);
            let mut flight = Session::new(0, true);
            flight.rays = true;
            assert!(!flight.is_arc49(), "Arc07 only");
            let start = Instant::now();
            loop {
                let (focus, velocity) = flight.sample().streaming_focus(camera, Vec3::ZERO);
                scene.terrain.borrow_mut().advance(d, &scene.land.tiles, focus, velocity, true);
                if !scene.map_pending() {
                    break;
                }
                assert!(start.elapsed().as_secs() < 30, "settle timeout");
            }
            let one = |shift: [f32; 2]| {
                // Sampling at centre+shift moves the picture the other way.
                TEST_JITTER.set([-2. * shift[0] / SIZE[0] as f32, 2. * shift[1] / SIZE[1] as f32]);
                let mut enc = d.create_command_encoder(&Default::default());
                scene.draw(&gpu, &mut enc, &output, &flight, settings, None);
                TEST_JITTER.set([0.; 2]);
                enc
            };
            let sweep = |spots: &[[f32; 2]]| {
                for (i, &spot) in spots.iter().enumerate() {
                    let mut enc = one(spot);
                    pass(&mut enc, &gather, &scene.post.target, &accum, i == 0, 1. / spots.len() as f64);
                    if i + 1 == spots.len() {
                        pass(&mut enc, &publish, &accum, &scene.post.target, true, 1.);
                        scene.post.finish(&mut enc, &output, None);
                    }
                    // The uniforms are written per frame, so submit per frame.
                    gpu.queue.submit(Some(enc.finish()));
                }
                d.poll(w::Maintain::Wait);
            };
            let single = || {
                gpu.queue.submit(Some(one([0.; 2]).finish()));
                d.poll(w::Maintain::Wait);
            };
            let arms: &[&str] = if samples == 1 { &["single1", "sweep4"] } else { &["native4"] };
            for n in 0..7 {
                for &arm in arms {
                    let t = Instant::now();
                    if arm == "sweep4" { sweep(&FOUR) } else { single() }
                    writeln!(csv, "{id},{arm},{n},{:.4}", t.elapsed().as_secs_f64() * 1e3).unwrap();
                }
            }
            for &arm in arms {
                if arm == "sweep4" { sweep(&FOUR) } else { single() }
                save(&gpu, &target, &dir.join(format!("{id}-{arm}.png")));
                images.push((arm, read(&gpu, &target)));
            }
            if samples == 1 {
                sweep(&sixteen());
                save(&gpu, &target, &dir.join(format!("{id}-ref16.png")));
                images.push(("ref16", read(&gpu, &target)));
            }
            drop(scene);
            d.poll(w::Maintain::Wait);
        }
        let find = |name: &str| &images.iter().find(|i| i.0 == name).unwrap().1;
        for arm in ["single1", "native4", "sweep4"] {
            eprintln!("sweep[DIAG-ONLY] view={id} {arm} rmse_to_ref16={:.4} rmse_to_native4={:.4}",
                rmse(find(arm), find("ref16")), rmse(find(arm), find("native4")));
        }
    }
}

#[test]
fn sweep4_positions_are_centred() {
    for spots in [FOUR.to_vec(), sixteen()] {
        for k in 0..2 {
            assert_eq!(spots.iter().map(|s| s[k]).sum::<f32>(), 0.);
            assert!(spots.iter().all(|s| s[k].abs() < 0.5));
        }
    }
    let module = naga::front::wgsl::parse_str(COPY).unwrap();
    naga::valid::Validator::new(naga::valid::ValidationFlags::all(), naga::valid::Capabilities::empty())
        .validate(&module)
        .unwrap();
}
