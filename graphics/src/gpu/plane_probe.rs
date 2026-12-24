//! DIAGNOSTIC ONLY. Test-harness probe, never part of a delivered binary.
//! One plane is drawn over the same pixels with the renderer's own land_pipe
//! (land_vs + land_fs) and its live bind groups. Only the triangulation, the
//! number of hidden layers, their order and the sample count change.
//! The control pipeline keeps land_vs and swaps in a trivial fragment.

use super::*;

const SIZE: [u32; 2] = [1024, 640];
const RECT: [u32; 2] = [512, 128];
/// Off the pixel grid, so cell borders cross pixels as real terrain does.
const SHIFT: [f32; 2] = [0.37, 0.41];
const CONTROL: &str = "
struct Surface{
 @builtin(position) clip:vec4f,@location(0) p:vec3f,@location(1) n:vec3f,
 @location(2) paint:vec4f,@location(3) local:vec3f,@location(4) @interpolate(flat) part:f32,@location(5) occlusion:vec2f
}
// Reads every varying, so land_vs keeps its full output.
@fragment fn control_fs(s:Surface)->@location(0) vec4f{
 let k=s.p+s.local+s.n+s.paint.xyz+vec3f(s.part+s.paint.w+s.occlusion.x+s.occlusion.y);
 return vec4f(fract(k*.001),1.);
}";

#[derive(Clone, Copy, Debug)]
struct Arm {
    name: &'static str,
    /// Cell in pixels, two triangles each. None: one triangle for all pixels.
    cell: Option<[f32; 2]>,
    layers: u32,
    near_first: bool,
}
const fn arm(name: &'static str, cell: Option<[f32; 2]>, layers: u32, near_first: bool) -> Arm {
    Arm { name, cell, layers, near_first }
}
const ARMS: [Arm; 16] = [
    arm("empty", None, 0, true),
    arm("big", None, 1, true),
    arm("c64", Some([64., 64.]), 1, true),
    arm("c16", Some([16., 16.]), 1, true),
    arm("c4", Some([4., 4.]), 1, true),
    arm("c2", Some([2., 2.]), 1, true),
    arm("c1", Some([1., 1.]), 1, true),
    arm("c0.5", Some([0.5, 0.5]), 1, true),
    arm("flat16x1", Some([16., 1.]), 1, true),
    arm("flat16x0.5", Some([16., 0.5]), 1, true),
    arm("big_4far_first", None, 4, false),
    arm("big_4near_first", None, 4, true),
    arm("c2_4far_first", Some([2., 2.]), 4, false),
    arm("c2_4near_first", Some([2., 2.]), 4, true),
    arm("flat16x0.5_4far_first", Some([16., 0.5]), 4, false),
    arm("flat16x0.5_4near_first", Some([16., 0.5]), 4, true),
];

/// Screen positions (pixels inside RECT) and indices of one layer.
fn grid(cell: Option<[f32; 2]>) -> (Vec<[f32; 2]>, Vec<u32>) {
    let [w, h] = RECT.map(|v| v as f32);
    let Some([cw, ch]) = cell else {
        return (vec![[-1., -1.], [2. * w + 2., -1.], [-1., 2. * h + 2.]], vec![0, 1, 2]);
    };
    let nx = (w / cw).ceil() as u32 + 1;
    let ny = (h / ch).ceil() as u32 + 1;
    let mut points = Vec::new();
    let mut indices = Vec::new();
    for y in 0..=ny {
        for x in 0..=nx {
            points.push([(x as f32 - SHIFT[0]) * cw, (y as f32 - SHIFT[1]) * ch]);
        }
    }
    for y in 0..ny {
        for x in 0..nx {
            let a = y * (nx + 1) + x;
            let b = a + nx + 1;
            indices.extend([a, a + 1, b + 1, a, b + 1, b]);
        }
    }
    (points, indices)
}

/// Ideal work of ONE visible layer: (triangle, pixel) pairs that own at least
/// one sample, and lanes when every touched 2x2 quad runs four of them.
fn ideal(cell: Option<[f32; 2]>, samples: u32) -> (u64, u64) {
    let spots: &[[f32; 2]] = if samples == 1 {
        &[[0.5, 0.5]]
    } else {
        &[[0.375, 0.125], [0.875, 0.375], [0.125, 0.625], [0.625, 0.875]]
    };
    let id = |x: f32, y: f32| match cell {
        None => (0, 0, false),
        Some([cw, ch]) => {
            let (u, v) = (x / cw + SHIFT[0], y / ch + SHIFT[1]);
            (u.floor() as i32, v.floor() as i32, v.fract() > u.fract())
        }
    };
    let (mut pairs, mut quads) = (0, 0);
    for qy in 0..RECT[1] / 2 {
        for qx in 0..RECT[0] / 2 {
            let mut quad = Vec::with_capacity(16);
            for k in 0..4 {
                let (x, y) = ((qx * 2 + k % 2) as f32, (qy * 2 + k / 2) as f32);
                let mut pixel: Vec<_> = spots.iter().map(|s| id(x + s[0], y + s[1])).collect();
                pixel.sort_unstable();
                pixel.dedup();
                pairs += pixel.len() as u64;
                quad.extend(pixel);
            }
            quad.sort_unstable();
            quad.dedup();
            quads += quad.len() as u64;
        }
    }
    (pairs, quads * 4)
}

fn median(values: &[f64]) -> f64 {
    let mut v = values.to_vec();
    v.sort_by(f64::total_cmp);
    v[v.len() / 2]
}

/// Fully covered pixels, from an alpha clear of 0. Outside every timing.
fn covered(gpu: &Gpu, target: &w::Texture) -> usize {
    let bytes = u64::from(SIZE[0] * SIZE[1] * 4);
    let buf = gpu.device.create_buffer(&w::BufferDescriptor {
        label: Some("Plane coverage"),
        size: bytes,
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
    let data = buf.slice(..).get_mapped_range();
    data.chunks_exact(4).filter(|p| p[3] == 255).count()
}

struct Shape {
    arm: Arm,
    vertices: w::Buffer,
    indices: w::Buffer,
    per_layer: u32,
    pairs: u64,
    lanes: u64,
}

#[test]
#[ignore = "Diagnostic GPU probe. Set SKYARC_DEV_OUT to the output directory."]
fn dev_plane_probe() {
    let dir = std::path::PathBuf::from(std::env::var_os("SKYARC_DEV_OUT").unwrap());
    fs::create_dir_all(&dir).unwrap();
    let list = |key: &str, default: &str| -> Vec<u32> {
        std::env::var(key)
            .unwrap_or_else(|_| default.into())
            .split(',')
            .map(|v| v.parse().unwrap())
            .collect()
    };
    let views = list("SKYARC_VIEWS", "33");
    let counts = list("SKYARC_DEV_MSAA", "1,4");
    let distances = list("SKYARC_DEV_PLANE_DIST", "2600");
    let repeats = list("SKYARC_DEV_PLANE_REPEATS", "3")[0].max(1);
    assert!(views.iter().all(|v| matches!(v, 33 | 34 | 35 | 36 | 39 | 40)));
    assert!(counts.iter().all(|v| matches!(v, 1 | 4)));
    let png = std::env::var_os("SKYARC_DEV_PLANE_PNG").is_some();
    let mut csv = fs::File::create(dir.join("plane.csv")).unwrap();
    writeln!(csv, "view,samples,dist,arm,fs,layers,near_first,tris,pixels,visible_pairs,visible_lanes,repeat,passes,ms_per_pass").unwrap();
    let gpu = pollster::block_on(Gpu::open(None, SIZE));
    let target = attachment(&gpu.device, SIZE, gpu.format, 1, w::TextureUsages::COPY_SRC);
    let output = target.create_view(&Default::default());
    for &id in &views {
        for &samples in &counts {
            let period = [TimeOfDay::Day, TimeOfDay::Dusk, TimeOfDay::Sunset, TimeOfDay::Night]
                [(id as usize - 33) / 2];
            let scene = Renderer::for_period(&gpu, SIZE, samples, period);
            let mut flight = Session::new(0, true);
            flight.rays = true;
            assert!(!flight.is_arc49(), "Arc07 only");
            let camera = if id % 2 == 0 { 7 } else { 0 };
            let settings = Settings { camera, time_of_day: period, ..Default::default() };
            let s = flight.sample();
            let start = Instant::now();
            loop {
                let (focus, velocity) = s.streaming_focus(camera, Vec3::ZERO);
                scene.terrain.borrow_mut().advance(
                    &gpu.device, &scene.land.tiles, focus, velocity, true,
                );
                if !scene.map_pending() {
                    break;
                }
                assert!(start.elapsed().as_secs() < 30, "settle timeout");
            }
            // One ordinary frame fills the uniforms, shadow maps and weather
            // that the plane then reads through the same bind groups.
            for _ in 0..2 {
                let mut enc = gpu.device.create_command_encoder(&Default::default());
                scene.draw(&gpu, &mut enc, &output, &flight, settings, None);
                gpu.queue.submit(Some(enc.finish()));
                gpu.device.poll(w::Maintain::Wait);
            }
            let (eye, vp) = Renderer::camera_frame(&s, settings, SIZE[0] as f32 / SIZE[1] as f32);
            let inverse = vp.inverse();
            let ray = |px: f32, py: f32| {
                let ndc = Vec3::new(px / SIZE[0] as f32 * 2. - 1., 1. - py / SIZE[1] as f32 * 2., 0.5);
                (inverse.project_point3(ndc) - eye).normalize()
            };
            let mid = ray(512., 320.);
            let ahead = Vec3::new(mid.x, 0., mid.z).normalize();
            let horizon = (0.5 - 0.5 * vp.project_point3(eye + ahead * 1000.).y) * SIZE[1] as f32;
            // The left half stays west of the airport, whose paving is another path.
            let left = 0u32;
            assert!(horizon > RECT[1] as f32 + 3. && horizon < SIZE[1] as f32, "horizon row {horizon}");
            let top = horizon as u32 - 2 - RECT[1];
            // A 45 degree slope that faces the camera and starts at eye level.
            let normal = (Vec3::Y - ahead).normalize();
            let land = scene.land_pipe.get_bind_group_layout(0);
            let light = scene.land_pipe.get_bind_group_layout(1);
            let layout = gpu.device.create_pipeline_layout(&w::PipelineLayoutDescriptor {
                label: None,
                bind_group_layouts: &[&land, &light],
                push_constant_ranges: &[],
            });
            let module = |text: String| {
                gpu.device.create_shader_module(w::ShaderModuleDescriptor {
                    label: Some("Plane control"),
                    source: w::ShaderSource::Wgsl(text.into()),
                })
            };
            let (vs, fs_module) = (module(scene_source().into_owned()), module(CONTROL.into()));
            let control = gpu.device.create_render_pipeline(&w::RenderPipelineDescriptor {
                label: Some("Plane control"),
                layout: Some(&layout),
                vertex: w::VertexState {
                    module: &vs,
                    entry_point: Some("land_vs"),
                    buffers: &[w::VertexBufferLayout {
                        array_stride: std::mem::size_of::<Vertex>() as u64,
                        step_mode: w::VertexStepMode::Vertex,
                        attributes: &w::vertex_attr_array![0=>Float32x3,1=>Float32x3,2=>Float32x4,3=>Float32],
                    }],
                    compilation_options: Default::default(),
                },
                fragment: Some(w::FragmentState {
                    module: &fs_module,
                    entry_point: Some("control_fs"),
                    targets: &[Some(gpu.format.into())],
                    compilation_options: Default::default(),
                }),
                primitive: Default::default(),
                depth_stencil: Some(w::DepthStencilState {
                    format: DEPTH,
                    depth_write_enabled: true,
                    depth_compare: w::CompareFunction::GreaterEqual,
                    stencil: Default::default(),
                    bias: Default::default(),
                }),
                multisample: w::MultisampleState { count: samples, ..Default::default() },
                multiview: None,
                cache: None,
            });
            let model = Model::for_frame(Some(&flight), &s);
            let vehicle = scene.vehicles.iter().find(|v| v.model == model).unwrap();
            for &dist in &distances {
                let (mut low, mut high) = (Vec3::INFINITY, Vec3::NEG_INFINITY);
                let mut reach = [f32::MAX, 0f32];
                let shapes: Vec<Shape> = ARMS
                    .iter()
                    .map(|&arm| {
                        let (points, triangles) = grid(arm.cell);
                        let mut vertices = Vec::with_capacity(points.len() * arm.layers as usize);
                        let mut indices = Vec::with_capacity(triangles.len() * arm.layers as usize);
                        for n in 0..arm.layers {
                            // Hidden layers sit 0.2% farther along the same rays.
                            let depth = if arm.near_first { n } else { arm.layers - 1 - n };
                            let base = vertices.len() as u32;
                            indices.extend(triangles.iter().map(|i| i + base));
                            for p in &points {
                                let r = ray(left as f32 + p[0], top as f32 + p[1]);
                                let t = dist as f32 * ahead.dot(normal) / r.dot(normal);
                                assert!(t > 0., "plane behind the camera");
                                let local = eye + r * t * (1. + 0.002 * depth as f32);
                                let world = s.p + local;
                                if arm.cell.is_some() {
                                    low = low.min(world);
                                    high = high.max(world);
                                    let d = (local - eye).length();
                                    reach = [reach[0].min(d), reach[1].max(d)];
                                }
                                vertices.push(Vertex {
                                    p: world.to_array(),
                                    n: normal.to_array(),
                                    paint: [0.; 4],
                                    part: 0.,
                                });
                            }
                        }
                        if arm.layers == 0 {
                            vertices.push(Vertex::zeroed());
                            indices.push(0);
                        }
                        let (pairs, lanes) = if arm.layers == 0 { (0, 0) } else { ideal(arm.cell, samples) };
                        Shape {
                            arm,
                            vertices: array(&gpu.device, "plane", &vertices, w::BufferUsages::VERTEX),
                            indices: array(&gpu.device, "plane", &indices, w::BufferUsages::INDEX),
                            per_layer: triangles.len() as u32,
                            pairs,
                            lanes,
                        }
                    })
                    .collect();
                // land_fs leaves for hills_lit() alone at 5180 m.
                assert!(reach[1] < 5180., "plane reaches {} m", reach[1]);
                let field = sky_world::FIELD[0];
                let airport = low.x - field[0] < 560. && high.x - field[0] > -860.
                    && low.z - field[1] < 2210. && high.z - field[1] > -2210.;
                eprintln!("plane[DIAG-ONLY] view={id} {period:?} samples={samples} rect={left},{top}+{RECT:?} range={reach:?} world={low}..{high} overlaps_airport_box={airport}");
                let run = |shape: &Shape, real: bool, passes: u32| {
                    let mut enc = gpu.device.create_command_encoder(&Default::default());
                    for _ in 0..passes {
                        let mut p = enc.begin_render_pass(&w::RenderPassDescriptor {
                            label: Some("plane probe"),
                            color_attachments: &[Some(w::RenderPassColorAttachment {
                                view: scene.msaa.as_ref().unwrap_or(&output),
                                resolve_target: scene.msaa.as_ref().map(|_| &output),
                                ops: w::Operations {
                                    load: w::LoadOp::Clear(w::Color::TRANSPARENT),
                                    store: if scene.msaa.is_none() { w::StoreOp::Store } else { w::StoreOp::Discard },
                                },
                            })],
                            depth_stencil_attachment: Some(w::RenderPassDepthStencilAttachment {
                                view: &scene.depth,
                                depth_ops: Some(w::Operations {
                                    load: w::LoadOp::Clear(0.),
                                    store: w::StoreOp::Discard,
                                }),
                                stencil_ops: None,
                            }),
                            timestamp_writes: None,
                            occlusion_query_set: None,
                        });
                        p.set_scissor_rect(left, top, RECT[0], RECT[1]);
                        p.set_pipeline(if real { &scene.land_pipe } else { &control });
                        p.set_bind_group(0, &vehicle.group, &[]);
                        p.set_bind_group(1, &scene.shadow_group, &[]);
                        p.set_vertex_buffer(0, shape.vertices.slice(..));
                        p.set_index_buffer(shape.indices.slice(..), w::IndexFormat::Uint32);
                        for n in 0..shape.arm.layers {
                            p.draw_indexed(n * shape.per_layer..(n + 1) * shape.per_layer, 0, 0..1);
                        }
                    }
                    let t = Instant::now();
                    gpu.queue.submit(Some(enc.finish()));
                    gpu.device.poll(w::Maintain::Wait);
                    t.elapsed().as_secs_f64() * 1e3
                };
                // Warm every pipeline and pick passes so a submission lasts
                // about 30 ms. Completion is only seen in steps near 1.5 ms.
                let jobs: Vec<(usize, bool, u32)> = (0..shapes.len())
                    .flat_map(|i| [(i, true), (i, false)])
                    .map(|(i, real)| {
                        run(&shapes[i], real, 1);
                        if shapes[i].arm.layers > 0 {
                            let n = covered(&gpu, &target);
                            assert_eq!(n, (RECT[0] * RECT[1]) as usize, "{} real={real}", shapes[i].arm.name);
                        }
                        if png && real {
                            save(&gpu, &target, &dir.join(format!("{id}-{samples}x-{dist}-{}.png", shapes[i].arm.name)));
                        }
                        let ms = run(&shapes[i], real, 4) / 4.;
                        (i, real, ((30. / ms.max(0.01)).ceil() as u32).clamp(1, 64))
                    })
                    .collect();
                let mut times = vec![Vec::new(); jobs.len()];
                for repeat in 0..repeats {
                    for k in 0..jobs.len() {
                        let k = if repeat % 2 == 0 { k } else { jobs.len() - 1 - k };
                        let (i, real, passes) = jobs[k];
                        let shape = &shapes[i];
                        let ms = run(shape, real, passes) / f64::from(passes);
                        times[k].push(ms);
                        writeln!(
                            csv,
                            "{id},{samples},{dist},{},{},{},{},{},{},{},{},{repeat},{passes},{ms:.5}",
                            shape.arm.name,
                            if real { "land_fs" } else { "control" },
                            shape.arm.layers,
                            shape.arm.near_first,
                            shape.per_layer / 3 * shape.arm.layers,
                            RECT[0] * RECT[1],
                            shape.pairs,
                            shape.lanes,
                        )
                        .unwrap();
                    }
                }
                for (k, &(i, real, _)) in jobs.iter().enumerate().skip(2) {
                    let net = median(&times[k]) - median(&times[usize::from(!real)]);
                    let shape = &shapes[i];
                    eprintln!(
                        "plane {id} {samples}x {dist} {:<24} {:<7} net={net:8.3}ms per_pair={:8.2}ns per_lane={:8.2}ns",
                        shape.arm.name,
                        if real { "land_fs" } else { "control" },
                        net * 1e6 / shape.pairs as f64,
                        net * 1e6 / shape.lanes as f64,
                    );
                }
            }
            drop(scene);
            gpu.device.poll(w::Maintain::Wait);
        }
    }
}

#[test]
fn plane_probe_counts_and_control_shader() {
    let pixels = u64::from(RECT[0] * RECT[1]);
    for samples in [1, 4] {
        assert_eq!(ideal(None, samples), (pixels, pixels));
        let mut last = pixels;
        for cell in [64., 16., 4., 2., 1.] {
            let (pairs, lanes) = ideal(Some([cell; 2]), samples);
            assert!(pairs >= last && lanes >= pairs && pairs <= pixels * u64::from(samples));
            last = pairs;
        }
    }
    // With one sample there is one owner per pixel, whatever the mesh.
    assert_eq!(ideal(Some([0.5; 2]), 1).0, pixels);
    for arm in ARMS {
        let (points, indices) = grid(arm.cell);
        assert!(indices.iter().all(|&i| (i as usize) < points.len()));
        let max = |k: usize| points.iter().map(|p| p[k]).fold(0., f32::max);
        assert!(points[0][0] < 0. && points[0][1] < 0.);
        assert!(max(0) > RECT[0] as f32 && max(1) > RECT[1] as f32);
    }
    let module = naga::front::wgsl::parse_str(CONTROL).unwrap();
    naga::valid::Validator::new(
        naga::valid::ValidationFlags::all(),
        naga::valid::Capabilities::empty(),
    )
    .validate(&module)
    .unwrap();
}
