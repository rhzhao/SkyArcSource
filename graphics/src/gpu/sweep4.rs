//! DIAGNOSTIC ONLY, test harness. Four single-sample frames at the standard 4x
//! sample positions, averaged in linear light before post, against native 4x.
//! Whole frames are repeated, so sweep4 is an upper bound on its cost.

//! SKYARC_SWEEP_REVERSE=1 runs 4x before 1x, and sweep4 before single1.
//! SKYARC_SWEEP_MOTION=1 replaces the static protocol by 24 flown moments. Every
//! draw of a moment shares one pose, simulation time and set of resident tiles.

use super::*;
use std::{collections::BTreeMap, time::Duration};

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

const MOMENTS: usize = 24;
const WARM: usize = 150;

fn flag(name: &str) -> bool {
    std::env::var(name).is_ok_and(|v| v == "1")
}

fn bank(s: &Session) -> f32 {
    let q = s.sample().q;
    (-(q * Vec3::X).y).atan2((q * Vec3::Y).y)
}

/// One 60 Hz display step: climb off the sea run, then hold a right turn.
fn steer(s: &mut Session, n: usize) {
    let (pull, target) = if n < 60 { (0.3, 0.) } else { (0.6, 0.8) };
    let roll = ((target - bank(s)) * 1.5).clamp(-0.6, 0.6);
    let input = sky_sim::PilotInput { axes: [pull, f64::from(roll), 0.], ..Default::default() };
    s.update(Duration::from_nanos(16_666_667), input);
}

fn airborne() -> Session {
    let mut s = Session::new(0, true);
    s.rays = true;
    for n in 0..WARM {
        steer(&mut s, n);
    }
    s
}

/// Tick, time, position, bank and heading in degrees.
fn pose_row(s: &Session) -> String {
    let p = s.sample();
    format!("{},{:.6},{:.4},{:.4},{:.4},{:.3},{:.3}", s.cur().tick, p.time, p.p.x, p.p.y, p.p.z,
        bank(s).to_degrees(), p.v.x.atan2(-p.v.z).to_degrees())
}

fn rms(len: usize, f: impl Fn(usize) -> f64) -> f64 {
    ((0..len).map(|i| f(i).powi(2)).sum::<f64>() / (len / 4 * 3) as f64).sqrt()
}

/// step: change per moment, mostly real motion. jerk: second difference.
/// error_step: change of the error against ref16, the shimmer measure.
fn motion_metrics(csv: &mut fs::File, id: u8, shots: &BTreeMap<&str, Vec<Vec<u8>>>) {
    let (truth, native) = (&shots["ref16"], &shots["native4"]);
    for (arm, a) in shots {
        let mut sums = [0f64; 5];
        let mut worst = 0f64;
        for n in 0..a.len() {
            let at = |s: &[Vec<u8>], back: usize, i: usize| f64::from(s[n - back][i]);
            let len = a[n].len();
            let row = [
                rmse(&a[n], &truth[n]),
                rmse(&a[n], &native[n]),
                if n > 0 { rmse(&a[n], &a[n - 1]) } else { 0. },
                if n > 1 { rms(len, |i| at(a, 0, i) - 2. * at(a, 1, i) + at(a, 2, i)) } else { 0. },
                if n > 0 {
                    rms(len, |i| at(a, 0, i) - at(truth, 0, i) - at(a, 1, i) + at(truth, 1, i))
                } else {
                    0.
                },
            ];
            writeln!(csv, "{id},{arm},{n},{:.4},{:.4},{:.4},{:.4},{:.4}",
                row[0], row[1], row[2], row[3], row[4]).unwrap();
            for (sum, v) in sums.iter_mut().zip(row) {
                *sum += v;
            }
            worst = worst.max(row[4]);
        }
        let n = a.len() as f64;
        eprintln!("sweep-motion[DIAG-ONLY] view={id} {arm} mean rmse_to_ref16={:.4} rmse_to_native4={:.4} step={:.4} jerk={:.4} error_step={:.4} worst_error_step={worst:.4}",
            sums[0] / n, sums[1] / n, sums[2] / (n - 1.), sums[3] / (n - 2.), sums[4] / (n - 1.));
    }
}

#[test]
#[ignore = "Diagnostic GPU probe. Set SKYARC_DEV_OUT to the output directory."]
fn dev_sweep4() {
    let dir = std::path::PathBuf::from(std::env::var_os("SKYARC_DEV_OUT").unwrap());
    fs::create_dir_all(&dir).unwrap();
    let (reverse, motion) = (flag("SKYARC_SWEEP_REVERSE"), flag("SKYARC_SWEEP_MOTION"));
    if reverse || motion {
        assert!(!dir.join("sweep.csv").exists(), "use a new output directory");
    }
    let views: Vec<u8> = std::env::var("SKYARC_VIEWS")
        .unwrap_or_else(|_| if motion { "33,40" } else { "33" }.into())
        .split(',')
        .map(|v| v.parse().unwrap())
        .collect();
    assert!(views.iter().all(|v| (33..=40).contains(v)));
    assert!(!motion || views.len() <= 2, "motion takes at most two views");
    let mut motion_csv = motion.then(|| {
        let mut poses = fs::File::create(dir.join("motion-poses.csv")).unwrap();
        writeln!(poses, "view,samples,frame,tick,time,x,y,z,bank_deg,heading_deg").unwrap();
        let mut metrics = fs::File::create(dir.join("motion-metrics.csv")).unwrap();
        writeln!(metrics, "view,arm,frame,rmse_to_ref16,rmse_to_native4,step,jerk,error_step").unwrap();
        (poses, metrics)
    });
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
        let mut shots: BTreeMap<&str, Vec<Vec<u8>>> = BTreeMap::new();
        let mut flown: Vec<Vec<String>> = Vec::new();
        for samples in if reverse { [4, 1] } else { [1, 4] } {
            let scene = Renderer::for_period(&gpu, SIZE, samples, period);
            let mut flight = if motion { airborne() } else { Session::new(0, true) };
            flight.rays = true;
            assert!(!flight.is_arc49(), "Arc07 only");
            let settle = |flight: &Session| {
                let start = Instant::now();
                loop {
                    let (focus, velocity) = flight.sample().streaming_focus(camera, Vec3::ZERO);
                    scene.terrain.borrow_mut().advance(d, &scene.land.tiles, focus, velocity, true);
                    if !scene.map_pending() {
                        break;
                    }
                    assert!(start.elapsed().as_secs() < 30, "settle timeout");
                }
            };
            settle(&flight);
            let one = |flight: &Session, shift: [f32; 2]| {
                // Sampling at centre+shift moves the picture the other way.
                TEST_JITTER.set([-2. * shift[0] / SIZE[0] as f32, 2. * shift[1] / SIZE[1] as f32]);
                let mut enc = d.create_command_encoder(&Default::default());
                // As draw(), except that motion never streams tiles between draws.
                scene.draw_to(&gpu, &mut enc, (&output, None, !motion), flight, settings, None);
                TEST_JITTER.set([0.; 2]);
                enc
            };
            let sweep = |flight: &Session, spots: &[[f32; 2]]| {
                for (i, &spot) in spots.iter().enumerate() {
                    let mut enc = one(flight, spot);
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
            let single = |flight: &Session| {
                gpu.queue.submit(Some(one(flight, [0.; 2]).finish()));
                d.poll(w::Maintain::Wait);
            };
            let arms: &[&str] = match (samples, reverse) {
                (1, false) => &["single1", "sweep4"],
                (1, true) => &["sweep4", "single1"],
                _ => &["native4"],
            };
            if let Some((poses, _)) = &mut motion_csv {
                let mut track = Vec::new();
                for n in 0..MOMENTS {
                    // The only place where simulation time moves.
                    if n > 0 {
                        steer(&mut flight, WARM + n);
                    }
                    track.push(pose_row(&flight));
                    writeln!(poses, "{id},{samples},{n},{}", track[n]).unwrap();
                    let t = Instant::now();
                    settle(&flight);
                    writeln!(csv, "{id},settle{samples},{n},{:.4}", t.elapsed().as_secs_f64() * 1e3).unwrap();
                    // Pays for the tree-shadow index and spray of this pose, so
                    // that the timed draws below all find them current.
                    let t = Instant::now();
                    single(&flight);
                    writeln!(csv, "{id},prime{samples},{n},{:.4}", t.elapsed().as_secs_f64() * 1e3).unwrap();
                    for &arm in arms {
                        let t = Instant::now();
                        if arm == "sweep4" { sweep(&flight, &FOUR) } else { single(&flight) }
                        writeln!(csv, "{id},{arm},{n},{:.4}", t.elapsed().as_secs_f64() * 1e3).unwrap();
                    }
                    let extra: &[&str] = if samples == 1 { &["ref16"] } else { &[] };
                    for &arm in arms.iter().chain(extra) {
                        match arm {
                            "sweep4" => sweep(&flight, &FOUR),
                            "ref16" => sweep(&flight, &sixteen()),
                            "single1" => single(&flight),
                            _ => {} // native4 is still in the target.
                        }
                        save(&gpu, &target, &dir.join(format!("{id}-{arm}-{n:02}.png")));
                        shots.entry(arm).or_default().push(read(&gpu, &target));
                    }
                }
                flown.push(track);
                drop(scene);
                d.poll(w::Maintain::Wait);
                continue;
            }
            for n in 0..7 {
                for &arm in arms {
                    let t = Instant::now();
                    if arm == "sweep4" { sweep(&flight, &FOUR) } else { single(&flight) }
                    writeln!(csv, "{id},{arm},{n},{:.4}", t.elapsed().as_secs_f64() * 1e3).unwrap();
                }
            }
            for &arm in arms {
                if arm == "sweep4" { sweep(&flight, &FOUR) } else { single(&flight) }
                save(&gpu, &target, &dir.join(format!("{id}-{arm}.png")));
                images.push((arm, read(&gpu, &target)));
            }
            if samples == 1 {
                sweep(&flight, &sixteen());
                save(&gpu, &target, &dir.join(format!("{id}-ref16.png")));
                images.push(("ref16", read(&gpu, &target)));
            }
            drop(scene);
            d.poll(w::Maintain::Wait);
        }
        if let Some((_, metrics)) = &mut motion_csv {
            assert_eq!(flown[0], flown[1], "1x and 4x must see the same moments");
            motion_metrics(metrics, id, &shots);
            continue;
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

#[test]
fn sweep4_motion_turns_and_repeats() {
    let fly = || {
        let mut s = airborne();
        let first = s.sample();
        let mut rows = vec![pose_row(&s)];
        for n in 1..MOMENTS {
            steer(&mut s, WARM + n);
            let p = s.sample();
            let ground = sky_world::relief::surface(p.p.x.into(), p.p.z.into()) as f32;
            assert!(!s.paused && !s.finished() && p.p.y > ground + 5., "moment {n}: {}", pose_row(&s));
            rows.push(pose_row(&s));
        }
        let last = s.sample();
        let turn = first.v.normalize().angle_between(last.v.normalize()).to_degrees();
        eprintln!("first {} last {} turn {turn:.2}", rows[0], rows[MOMENTS - 1]);
        assert!(last.p.distance(first.p) > 20. && turn > 0.5 && bank(&s) > 0.3);
        assert!(last.time - first.time > 0.37 && last.time - first.time < 0.40);
        rows
    };
    assert_eq!(fly(), fly());
}
