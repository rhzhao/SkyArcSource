//! Repeatable wgpu workload. Only built into the desktop test harness.
//! Measurements exclude readback, display and presentation. Use the same
//! binary and separate output directories for timing and screenshots.
use super::*;
use std::{fs, io::Write, path::Path, time::Instant};

fn pose(id: u8) -> (Vec3, f32, f32) {
    // 49 is an upward tilt from 03. No sea patch reaches the frustum.
    if id == 49 {
        let (p, orbit, _) = pose(3);
        return (p, orbit, 65f32.to_radians());
    }
    // 50 is a low sunset waterline, looking along the skimming run.
    if id == 50 {
        return (Vec3::new(137., 4., 9380.), 0., 0.);
    }
    let text = if id >= 45 {
        include_str!("../../../reports/apple163/extra.txt")
    } else {
        include_str!("../../../reports/apple163/poses.txt")
    };
    let key = if id >= 45 { id } else { (id - 1) % 8 + 1 };
    let row = text
        .lines()
        .map(|l| {
            l.split_whitespace()
                .map(|s| s.parse::<f32>().unwrap())
                .collect::<Vec<_>>()
        })
        .find(|row| row[0] == f32::from(key))
        .unwrap();
    (
        Vec3::new(row[1], row[2], row[3]),
        row[4].to_radians(),
        row[5].to_radians(),
    )
}

fn save(gpu: &Gpu, target: &w::Texture, path: &Path) {
    let size = target.size();
    let bytes = u64::from(size.width * size.height * 4);
    let buf = gpu.device.create_buffer(&w::BufferDescriptor {
        label: Some("Review RGBA"),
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
                bytes_per_row: Some(4 * size.width),
                rows_per_image: None,
            },
        },
        size,
    );
    gpu.queue.submit(Some(enc.finish()));
    let slice = buf.slice(..);
    let (tx, rx) = std::sync::mpsc::channel();
    slice.map_async(w::MapMode::Read, move |x| tx.send(x).unwrap());
    gpu.device.poll(w::Maintain::Wait);
    rx.recv().unwrap().unwrap();
    let mut enc = png::Encoder::new(fs::File::create(path).unwrap(), size.width, size.height);
    enc.set_color(png::ColorType::Rgba);
    enc.set_depth(png::BitDepth::Eight);
    enc.write_header()
        .unwrap()
        .write_image_data(&slice.get_mapped_range())
        .unwrap();
    buf.unmap();
}

#[test]
#[ignore = "Requires a desktop GPU. Set SKYARC_DEV_OUT to the output directory."]
fn dev_render_review() {
    let dir = std::path::PathBuf::from(std::env::var_os("SKYARC_DEV_OUT").unwrap());
    fs::create_dir_all(&dir).unwrap();
    let selected = std::env::var("SKYARC_VIEWS").ok().map(|s| {
        s.split(',')
            .map(|v| v.parse::<u8>().unwrap())
            .collect::<Vec<_>>()
    });
    let frames = std::env::var("SKYARC_DEV_FRAMES")
        .map(|x| x.parse::<u32>().unwrap())
        .unwrap_or(0);
    let msaa = std::env::var("SKYARC_DEV_MSAA")
        .map(|x| x.parse::<u32>().unwrap())
        .unwrap_or(1);
    let profile = std::env::var("SKYARC_DEV_PROFILE").unwrap_or_else(|_| "full".into());
    assert!(matches!(
        profile.as_str(),
        "full" | "eco" | "preview" | "raster"
    ));
    let moving = std::env::var_os("SKYARC_DEV_MOVE").is_some();
    let quadcut = match std::env::var("SKYARC_DEV_QUADCUT") {
        Ok(v) if matches!(v.trim(), "" | "0" | "false" | "FALSE" | "off") => false,
        Ok(v) if matches!(v.trim(), "1" | "true" | "TRUE" | "yes" | "on" | "sweep") => true,
        Ok(v) => panic!("invalid SKYARC_DEV_QUADCUT value: {v:?}"),
        Err(std::env::VarError::NotPresent) => false,
        Err(e) => panic!("SKYARC_DEV_QUADCUT: {e}"),
    };
    let quadperf2 = match std::env::var("SKYARC_DEV_QUADPERF2") {
        Ok(v) if matches!(v.trim(), "" | "0" | "false" | "FALSE" | "off") => false,
        Ok(v) if matches!(v.trim(), "1" | "true" | "TRUE" | "yes" | "on" | "sweep") => true,
        Ok(v) => panic!("invalid SKYARC_DEV_QUADPERF2 value: {v:?}"),
        Err(std::env::VarError::NotPresent) => false,
        Err(e) => panic!("SKYARC_DEV_QUADPERF2: {e}"),
    };
    assert!(
        !(quadcut && quadperf2),
        "set either SKYARC_DEV_QUADCUT or SKYARC_DEV_QUADPERF2, not both"
    );
    let quadcut_repeats = std::env::var("SKYARC_DEV_QUADCUT_REPEATS")
        .map(|x| x.parse::<u32>().unwrap())
        .unwrap_or(3);
    let quadcut_png = std::env::var("SKYARC_DEV_QUADCUT_PNG")
        .map(|v| matches!(v.trim(), "1" | "true" | "TRUE" | "yes" | "on"))
        .unwrap_or(false);
    let selected = selected
        .or_else(|| quadperf2.then(|| vec![33, 34, 40]))
        .or_else(|| quadcut.then(|| vec![33, 34, 35, 39, 40]));
    assert!(!moving || frames > 0);
    assert!(matches!(msaa, 1 | 4));
    if quadcut || quadperf2 {
        assert!(!moving, "diag sweep requires fixed pose");
        assert_eq!(
            profile, "full",
            "diag sweep requires full RT/lighting profile"
        );
        assert!(
            quadcut_repeats >= 1,
            "SKYARC_DEV_QUADCUT_REPEATS must be >= 1"
        );
    }
    if let Some(ids) = &selected {
        assert!(!ids.is_empty() && ids.iter().all(|v| matches!(v, 1..=40 | 45..=50)));
    }
    let mut times = (!(quadcut || quadperf2)).then(|| {
        let mut f = fs::File::create(dir.join("frames.csv")).unwrap();
        writeln!(f, "view,frame,encode_ms,total_ms").unwrap();
        f
    });
    let mut cut_csv = quadcut.then(|| {
        let mut f = fs::File::create(dir.join("quadcut.csv")).unwrap();
        writeln!(
            f,
            "msaa,view,period,camera,step,phase,group,mask,frame,encode_ms,total_ms"
        )
        .unwrap();
        f
    });
    let mut qp2_csv = quadperf2.then(|| {
        let mut f = fs::File::create(dir.join("quadperf2.csv")).unwrap();
        writeln!(
            f,
            "msaa,view,period,camera,step,phase,group,coast_mask,sub_mask,fs_mode,frame,encode_ms,total_ms,city0_draws,city0_tris,cityf_draws,cityf_tris,traffic_tris,ridge_scenery_draws,ridge_scenery_tris,ridge_far_draws,ridge_far_tris,near_tiles,near_tris"
        )
        .unwrap();
        f
    });
    let mut pages = fs::File::create(dir.join("geometry.csv")).unwrap();
    writeln!(
        pages,
        "view,pages,indices,vertex_bytes,index_bytes,land_vertex_bytes"
    )
    .unwrap();
    let size = [1024, 640];
    let gpu = pollster::block_on(Gpu::open(None, size));
    assert_eq!(gpu.format, OUTPUT);
    let target = attachment(&gpu.device, size, gpu.format, 1, w::TextureUsages::COPY_SRC);
    let view = target.create_view(&Default::default());
    let mut last = None;
    let mut renderer = None;
    let tw = std::env::var_os("SKYARC_TWILIGHT_REVIEW").is_some();
    assert!(
        !(quadcut || quadperf2) || !tw,
        "diag sweep does not support SKYARC_TWILIGHT_REVIEW"
    );
    for id in (1..=40u8).chain(45..=50) {
        if tw && id>7 { continue; }
        if selected.as_ref().is_some_and(|s| !s.contains(&id)) {
            continue;
        }
        let map = !(33..=40).contains(&id);
        assert!(map || profile != "preview");
        let slot = match id {
            _ if tw => 2,
            1..=32 => (id - 1) / 8,
            33..=40 => (id - 33) / 2,
            45 | 47 => 1,
            46 | 48 | 50 => 2,
            49 => 0,
            _ => unreachable!(),
        };
        let period = [
            TimeOfDay::Day,
            TimeOfDay::Dusk,
            TimeOfDay::Sunset,
            TimeOfDay::Night,
        ][slot as usize];
        if last != Some((period, map)) {
            drop(renderer.take());
            gpu.device.poll(w::Maintain::Wait);
            renderer = Some(if map {
                let mut atlas = Renderer::build(&gpu, size, msaa, period.bake(), false, Some(127));
                atlas.test_map_raster = profile == "raster";
                atlas
            } else {
                Renderer::for_period(&gpu, size, msaa, period)
            });
            last = Some((period, map));
        }
        let scene = renderer.as_ref().unwrap();
        let mut flight = Session::new(0, true);
        flight.rays = profile != "raster";
        let camera = if !map && id % 2 == 0 { 7 } else { 0 };
        let (p, orbit, look) = if tw {crate::period::twilight_camera(id)} else if map {
            pose(id)
        } else {
            (flight.sample().p, 0., 0.)
        };
        let settings = Settings {
            camera,
            orbit,
            look,
            time_of_day: period,
            map_fov: if tw {43f32} else {60f32}.to_radians(),
            economy: profile == "eco",
            fx: profile != "preview",
            ..Default::default()
        };
        let start = Instant::now();
        loop {
            let (focus, velocity) = if map {
                (p, Vec3::ZERO)
            } else {
                flight.sample().streaming_focus(camera, Vec3::ZERO)
            };
            scene.terrain.borrow_mut().advance(
                &gpu.device,
                &scene.land.tiles,
                focus,
                velocity,
                true,
            );
            if !scene.map_pending() {
                break;
            }
            assert!(start.elapsed().as_secs() < 30, "settle timeout {id}");
        }
        let sum = |f: fn(&Geometry) -> u64| scene.places.iter().map(f).sum::<u64>();
        writeln!(
            pages,
            "{id:02},{},{},{},{},{}",
            scene.places.len(),
            sum(|g| g.len as u64),
            sum(|g| g.v.size()),
            sum(|g| g.i.size()),
            scene.land.v.size()
        )
        .unwrap();
        if let Some(qp2) = qp2_csv.as_mut() {
            if !map {
                assert!(
                    !flight.is_arc49() && !flight.is_quad(),
                    "SKYARC_DEV_QUADPERF2 requires fixed Arc07"
                );
            }
            let period_name = match period {
                TimeOfDay::Day => "day",
                TimeOfDay::Dusk => "dusk",
                TimeOfDay::Sunset => "sunset",
                TimeOfDay::Night => "night",
            };
            let camera_name = if map {
                "map"
            } else if camera == 7 {
                "cabin"
            } else {
                "ext"
            };
            let mut head_sum = 0.0f64;
            let mut tail_sum = 0.0f64;
            for (step_idx, &(phase, group, cfg)) in QUADPERF2_STEPS.iter().enumerate() {
                scene.test_coast_mask.set(cfg.coast_mask);
                scene.test_quadperf2_sub.set(cfg.sub_mask);
                scene.test_quadperf2_fs.set(cfg.fs);
                let reps = if phase == "warmup" { 1 } else { quadcut_repeats };
                for n in 0..reps {
                    let t = Instant::now();
                    let mut enc = gpu.device.create_command_encoder(&Default::default());
                    if map {
                        scene.draw_map(&gpu, &mut enc, &view, Sample::map(p, 1.), settings, None);
                    } else {
                        scene.draw(&gpu, &mut enc, &view, &flight, settings, None);
                    }
                    let cmd = enc.finish();
                    let encode = t.elapsed().as_secs_f64() * 1e3;
                    gpu.queue.submit(Some(cmd));
                    gpu.device.poll(w::Maintain::Wait);
                    let total = t.elapsed().as_secs_f64() * 1e3;
                    let st = scene.test_quadperf2_stats.get();
                    writeln!(
                        qp2,
                        "{msaa},{id:02},{period_name},{camera_name},{step_idx:02},{phase},{group},0x{:02x},0x{:02x},{},{n},{encode:.5},{total:.5},{},{},{},{},{},{},{},{},{},{},{}",
                        cfg.coast_mask,
                        cfg.sub_mask,
                        cfg.fs.as_str(),
                        st.city0_draws,
                        st.city0_tris,
                        st.cityf_draws,
                        st.cityf_tris,
                        st.traffic_tris,
                        st.ridge_scenery_draws,
                        st.ridge_scenery_tris,
                        st.ridge_far_draws,
                        st.ridge_far_tris,
                        st.near_tiles,
                        st.near_tris
                    )
                    .unwrap();
                    match group {
                        "full_head" => head_sum += total,
                        "full_tail" => tail_sum += total,
                        _ => {}
                    }
                }
                if phase == "warmup" {
                    let settle = Instant::now();
                    while scene.map_pending() {
                        let (focus, velocity) = if map {
                            (p, Vec3::ZERO)
                        } else {
                            flight.sample().streaming_focus(camera, Vec3::ZERO)
                        };
                        scene.terrain.borrow_mut().advance(
                            &gpu.device,
                            &scene.land.tiles,
                            focus,
                            velocity,
                            true,
                        );
                        assert!(
                            settle.elapsed().as_secs() < 30,
                            "post-warmup settle timeout {id}"
                        );
                    }
                }
                if quadcut_png && phase != "warmup" {
                    save(
                        &gpu,
                        &target,
                        &dir.join(format!("{id:02}-{step_idx:02}-{group}.png")),
                    );
                }
            }
            scene.test_coast_mask.set(COAST_ALL);
            scene.test_quadperf2_sub.set(SUB_ALL);
            scene.test_quadperf2_fs.set(QuadPerf2Fs::Real);
            qp2.flush().unwrap();
            let denom = f64::from(quadcut_repeats);
            eprintln!(
                "quadperf2[DIAG-ONLY] view {id:02} ({period_name}/{camera_name}) samples={msaa} full_head={:.2}ms full_tail={:.2}ms {}",
                head_sum / denom,
                tail_sum / denom,
                scene.stats()
            );
        } else if let Some(cut) = cut_csv.as_mut() {
            if !map {
                assert!(
                    !flight.is_arc49() && !flight.is_quad(),
                    "SKYARC_DEV_QUADCUT requires fixed Arc07"
                );
            }
            let period_name = match period {
                TimeOfDay::Day => "day",
                TimeOfDay::Dusk => "dusk",
                TimeOfDay::Sunset => "sunset",
                TimeOfDay::Night => "night",
            };
            let camera_name = if map {
                "map"
            } else if camera == 7 {
                "cabin"
            } else {
                "ext"
            };
            let mut head_sum = 0.0f64;
            let mut tail_sum = 0.0f64;
            let mut clear_sum = 0.0f64;
            for (step_idx, &(phase, group, mask)) in QUADCUT_STEPS.iter().enumerate() {
                scene.test_coast_mask.set(mask);
                let reps = if phase == "warmup" { 1 } else { quadcut_repeats };
                for n in 0..reps {
                    let t = Instant::now();
                    let mut enc = gpu.device.create_command_encoder(&Default::default());
                    if map {
                        scene.draw_map(&gpu, &mut enc, &view, Sample::map(p, 1.), settings, None);
                    } else {
                        scene.draw(&gpu, &mut enc, &view, &flight, settings, None);
                    }
                    let cmd = enc.finish();
                    let encode = t.elapsed().as_secs_f64() * 1e3;
                    gpu.queue.submit(Some(cmd));
                    gpu.device.poll(w::Maintain::Wait);
                    let total = t.elapsed().as_secs_f64() * 1e3;
                    writeln!(
                        cut,
                        "{msaa},{id:02},{period_name},{camera_name},{step_idx:02},{phase},{group},0x{mask:02x},{n},{encode:.5},{total:.5}"
                    )
                    .unwrap();
                    match group {
                        "full_head" => head_sum += total,
                        "full_tail" => tail_sum += total,
                        "clear" => clear_sum += total,
                        _ => {}
                    }
                }
                if phase == "warmup" {
                    let settle = Instant::now();
                    while scene.map_pending() {
                        let (focus, velocity) = if map {
                            (p, Vec3::ZERO)
                        } else {
                            flight.sample().streaming_focus(camera, Vec3::ZERO)
                        };
                        scene.terrain.borrow_mut().advance(
                            &gpu.device,
                            &scene.land.tiles,
                            focus,
                            velocity,
                            true,
                        );
                        assert!(
                            settle.elapsed().as_secs() < 30,
                            "post-warmup settle timeout {id}"
                        );
                    }
                }
                if quadcut_png && phase != "warmup" {
                    save(
                        &gpu,
                        &target,
                        &dir.join(format!("{id:02}-{step_idx:02}-{group}.png")),
                    );
                }
            }
            scene.test_coast_mask.set(COAST_ALL);
            cut.flush().unwrap();
            let denom = f64::from(quadcut_repeats);
            eprintln!(
                "quadcut[DIAG-ONLY] view {id:02} ({period_name}/{camera_name}) samples={msaa} full_head={:.2}ms clear={:.2}ms full_tail={:.2}ms {}",
                head_sum / denom,
                clear_sum / denom,
                tail_sum / denom,
                scene.stats()
            );
        } else {
            let times = times.as_mut().unwrap();
            for n in 0..=frames {
                if moving && !map && n > 0 {
                    flight.update(
                        std::time::Duration::from_secs_f64(1. / 60.),
                        Default::default(),
                    );
                }
                let settings = if map && moving {
                    Settings {
                        orbit: orbit
                            + 24f32.to_radians() * (n as f32 * std::f32::consts::TAU / 240.).sin(),
                        ..settings
                    }
                } else {
                    settings
                };
                let t = Instant::now();
                let mut enc = gpu.device.create_command_encoder(&Default::default());
                if map {
                    scene.draw_map(&gpu, &mut enc, &view, Sample::map(p, 1.), settings, None);
                } else {
                    scene.draw(&gpu, &mut enc, &view, &flight, settings, None);
                }
                let cmd = enc.finish();
                let encode = t.elapsed().as_secs_f64() * 1e3;
                gpu.queue.submit(Some(cmd));
                gpu.device.poll(w::Maintain::Wait);
                let total = t.elapsed().as_secs_f64() * 1e3;
                writeln!(times, "{id:02},{n},{encode:.5},{total:.5}").unwrap();
                if frames == 0
                    || (moving && n % 30 == 0 && std::env::var_os("SKYARC_DEV_SAMPLES").is_some())
                {
                    let name = if moving {
                        format!("{id:02}-{n:04}.png")
                    } else {
                        format!("{}{id:02}.png", if tw {"TW"} else {""})
                    };
                    save(&gpu, &target, &dir.join(name));
                }
            }
            eprintln!("view {id:02} {profile} samples={msaa} {}", scene.stats());
        }
    }
}
