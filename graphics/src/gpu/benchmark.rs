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

pub(super) fn save(gpu: &Gpu, target: &w::Texture, path: &Path) {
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
    #[cfg(all(test, feature = "dev", target_os = "macos", not(feature = "survey143")))]
    if path.extension().is_some_and(|x|x=="flight") {
        { let bytes=slice.get_mapped_range(); super::duo259::video_output(&bytes, size.width, size.height, path); }
        buf.unmap();
        return;
    }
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
    assert!(!moving || frames > 0);
    assert!(matches!(msaa, 1 | 4));
    if let Some(ids) = &selected {
        assert!(!ids.is_empty() && ids.iter().all(|v| matches!(v, 1..=40 | 45..=50)));
    }
    let mut times = fs::File::create(dir.join("frames.csv")).unwrap();
    writeln!(times, "view,frame,encode_ms,total_ms").unwrap();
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
