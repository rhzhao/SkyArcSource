use crate::gpu::*;
use crate::session::Session;
use std::{
    fs::File,
    io::{BufWriter, Write},
    path::Path,
};
use wgpu as w;
pub struct Capture {
    pub gpu: Gpu,
    pub renderer: Renderer,
    target: w::Texture,
    buffer: w::Buffer,
    stride: u32,
    dim: [u32; 2],
}
impl Capture {
    pub fn new(dim: [u32; 2], msaa: u32) -> Self {
        let gpu = pollster::block_on(Gpu::open(None, dim));
        let renderer = Renderer::new(&gpu, dim, msaa);
        let stride = (dim[0] * 4).div_ceil(256) * 256;
        let buffer = gpu.device.create_buffer(&w::BufferDescriptor {
            label: Some("pixel transfer"),
            size: (stride * dim[1]) as u64,
            usage: w::BufferUsages::COPY_DST | w::BufferUsages::MAP_READ,
            mapped_at_creation: false,
        });
        let target = attachment(&gpu.device, dim, OUTPUT, 1, w::TextureUsages::COPY_SRC);
        Self {
            gpu,
            renderer,
            target,
            buffer,
            stride,
            dim,
        }
    }
    pub fn render(&self, s: &Session, opt: Settings) -> Vec<u8> {
        self.readback(s, opt, false)
    }
    fn readback(&self, s: &Session, opt: Settings, hud: bool) -> Vec<u8> {
        self.renderer.prime(&self.gpu, s);
        let d = &self.gpu.device;
        let mut enc = d.create_command_encoder(&Default::default());
        let color = self.target.create_view(&Default::default());
        let overlay = hud.then(|| crate::hud::Hud::new(&self.gpu));
        self.renderer.draw(
            &self.gpu,
            &mut enc,
            &color,
            s,
            opt,
            overlay
                .as_ref()
                .map(|h| h.prepare(&self.gpu, s, opt, (self.dim, 0))),
        );
        enc.copy_texture_to_buffer(
            self.target.as_image_copy(),
            w::TexelCopyBufferInfo {
                buffer: &self.buffer,
                layout: w::TexelCopyBufferLayout {
                    offset: 0,
                    bytes_per_row: Some(self.stride),
                    rows_per_image: None,
                },
            },
            self.target.size(),
        );
        self.gpu.queue.submit(Some(enc.finish()));
        let slice = self.buffer.slice(..);
        let (tx, rx) = std::sync::mpsc::channel();
        slice.map_async(w::MapMode::Read, move |r| {
            let _ = tx.send(r);
        });
        let _ = d.poll(w::Maintain::Wait);
        rx.recv().unwrap().unwrap();
        let mut bytes = Vec::with_capacity((self.dim[0] * self.dim[1] * 4) as usize);
        for row in slice.get_mapped_range().chunks_exact(self.stride as usize) {
            bytes.extend_from_slice(&row[..self.dim[0] as usize * 4])
        }
        self.buffer.unmap();
        bytes
    }
    pub fn shot(&self, s: &Session, opt: Settings, p: &Path) {
        let bytes = self.readback(s, opt, p.ends_with("250-instruments.png"));
        if p.ends_with("257-runway.png") {
            // A mirrored open skin vanished with unconditional back-face culling.
            let [w, h] = self.dim;
            let mut white = [0usize; 2];
            for (i, pixel) in bytes.chunks_exact(4).enumerate() {
                let x = ((i as u32 % w) as f32 / w as f32) - 0.5;
                let y = (i as u32 / w) as f32 / h as f32;
                if (0.075..0.19).contains(&x.abs())
                    && (0.493..0.583).contains(&y)
                    && pixel[0] > 163
                    && pixel[1] > 163
                    && pixel[2] > 163
                {
                    white[usize::from(x > 0.)] += 1;
                }
            }
            assert!(
                white.iter().all(|&v| v > (w * h / 2800) as usize),
                "wing coverage {white:?}"
            );
            std::fs::write(
                p.with_file_name("wings.txt"),
                format!(
                    "left={},right={},width={w},height={h}\n",
                    white[0], white[1]
                ),
            )
            .unwrap();
        }
        let mut enc = png::Encoder::new(
            BufWriter::new(File::create(p).unwrap()),
            self.dim[0],
            self.dim[1],
        );
        enc.set_color(png::ColorType::Rgba);
        enc.set_depth(png::BitDepth::Eight);
        enc.set_compression(png::Compression::Fast);
        enc.write_header()
            .unwrap()
            .write_image_data(&bytes)
            .unwrap();
        eprintln!(
            "{} tick {} height {:.3}",
            p.display(),
            s.cur().tick,
            s.cur().state[1]
        );
    }
}
pub fn run(a: &[String]) {
    let w: u32 = a.get(2).map_or(1280, |v| v.parse().unwrap());
    let dim = [
        w,
        if a.iter().any(|q| q == "--phone") {
            w * 706 / 1536
        } else if a.iter().any(|q| q == "--web") {
            w * 3 / 5
        } else {
            w * 9 / 16
        },
    ];
    let cap = Capture::new(
        dim,
        if a.iter().any(|q| q == "--quality") {
            4
        } else {
            1
        },
    );
    let base = a.get(1).expect("output directory or --video - width");
    let root = Path::new(base);
    if a[0] != "--video" {
        std::fs::create_dir_all(root).unwrap();
    }
    if a[0] == "--video" && a.iter().any(|v| v == "--showcase") {
        let mut out = BufWriter::new(std::io::stdout().lock());
        let mut s = Session::new(0, false);
        // A camera reel, independent from the unchanged 30 s parity replay.
        // Only the second view of the condensation is at quarter speed.
        for i in 0..900u32 {
            let t = i as f32;
            let (demo, tick, camera, day, orbit, look) = match i {
                0..130 => (0, 156 + i * 4, 7, true, -0.025 + 0.00049 * t, 0.),
                130..250 => {
                    let a = ((t - 130.) / 119. * std::f32::consts::PI).sin();
                    (4, 40 + (i - 130) * 4, 7, false, 0.17 * a, -0.405 * a)
                }
                250..400 => (
                    12,
                    4 + (i - 250) * 4,
                    1,
                    true,
                    -0.26 + (t - 250.) * 0.0041,
                    0.,
                ),
                400..535 => (
                    11,
                    8 + (i - 400) * 4,
                    2,
                    true,
                    0.37 - (t - 400.) * 0.0041,
                    0.,
                ),
                535..648 => (11, 211 + i - 535, 1, true, -0.13 + (t - 535.) * 0.0039, 0.),
                648..750 => (
                    1,
                    670 + (i - 648) * 4,
                    0,
                    true,
                    -0.31 + (t - 648.) * 0.0061,
                    0.,
                ),
                _ => (
                    0,
                    2175 + (i - 750) * 4,
                    0,
                    false,
                    0.22 - (t - 750.) * 0.0022,
                    0.,
                ),
            };
            if s.demo != demo {
                s = Session::new(demo, false);
            }
            s.seek(tick);
            let mut opt = Settings {
                camera,
                day,
                orbit,
                look,
                ..Default::default()
            };
            if (153..238).contains(&i) {
                opt.panel.select(1);
            }
            if (169..231).contains(&i) {
                opt.panel.select(2);
            }
            if (183..220).contains(&i) {
                opt.panel.select(0);
            }
            out.write_all(&cap.render(&s, opt)).unwrap();
        }
        return;
    }
    if a[0] == "--video" {
        let mut s = Session::new(0, false);
        let mut out = BufWriter::new(std::io::stdout().lock());
        for i in 0..900 {
            s.seek((i + 1) * 4);
            // Fixed camera cuts only. Each image comes from its real fourth physics tick.
            let x = i as f32;
            let (camera, orbit) = match i {
                0..=145 if a.iter().any(|q| q == "--deck") => (7, -0.086 + 0.001 * x),
                569..=710 if a.iter().any(|q| q == "--deck") => {
                    (7, 0.085 * ((x - 569.) * 0.041).sin())
                }
                0..=208 => (0, -0.11 + x * 0.0014),
                209..=341 => (1, -0.42 + (x - 209.) * 0.005),
                342..=470 => (3, -0.29 + (x - 342.) * 0.0039),
                471..=568 => (2, -0.25 + (x - 471.) * 0.0047),
                569..=742 => (0, 0.12 - (x - 569.) * 0.0018),
                _ => (1, -0.42 + (x - 743.) * 0.004),
            };
            let opt = Settings {
                orbit,
                camera,
                ..Default::default()
            };
            out.write_all(&cap.render(&s, opt)).unwrap();
        }
        return;
    }
    if a.iter().any(|v| v == "--places") {
        for (name, demo, tick, camera, orbit) in [
            ("288-terminal", 1, 1613, 0, 0.49),
            ("289-waterfront", 13, 821, 3, 0.65),
        ] {
            let mut sim = Session::new(demo, false);
            sim.seek(tick);
            eprintln!("{name} {:?}", sim.sample().p);
            cap.shot(
                &sim,
                Settings {
                    camera,
                    orbit,
                    day: true,
                    ..Default::default()
                },
                &root.join(format!("{name}.png")),
            );
        }
        return;
    }
    if a.iter().any(|v| v == "--review") {
        cap.review(root, a.iter().any(|v| v == "--measure"));
        return;
    }
    if a.iter().any(|q| q == "--check") {
        crate::probes::waves(&cap.gpu, root);
        crate::probes::spray(&cap, root, w);
        crate::probes::stereo(&cap, root, dim);
        crate::probes::visual_effects(&cap, root, dim);
    }
    if a.iter().any(|q| q == "--bench") {
        cap.bench(root);
    }
    if a.iter().any(|v| v == "--gallery") {
        for (name, index, tick, camera, day, orbit, look) in [
            ("261-cockpit", 0, 488, 7, true, 0., 0.),
            ("262-console", 4, 175, 7, false, 0.156, -0.37),
            ("263-vortex", 12, 265, 1, true, -0.09, 0.),
            ("264-transonic", 11, 251, 2, true, 0.15, 0.),
            ("265-dissipation", 11, 310, 1, true, 0.13, 0.),
            ("266-sea", 0, 2546, 0, false, -0.25, 0.),
        ] {
            let mut s = Session::new(index, false);
            s.seek(tick);
            let mut opt = Settings {
                camera,
                day,
                orbit,
                look,
                ..Default::default()
            };
            if name.starts_with("262") {
                opt.panel.select(1);
                opt.panel.select(2);
            }
            cap.shot(&s, opt, &root.join(format!("{name}.png")));
        }
        return;
    }
    if a.iter().any(|v| v == "--tour") {
        for (name, index, tick, camera, day, orbit, look) in [
            ("252-approach", 2, 110, 7, true, 0., 0.),
            ("253-bay", 0, 510, 7, true, 0., 0.),
            ("254-skimming", 0, 2546, 0, false, 0., 0.),
            ("255-ridge", 5, 301, 1, true, 0., 0.),
            ("256-cloud", 10, 450, 7, true, 0., 0.11),
            ("257-runway", 1, 908, 0, true, 0., 0.),
            ("258-coast", 4, 440, 2, true, 0., 0.),
            ("259-panel", 4, 174, 7, true, -0.33, -0.29),
        ] {
            let mut s = if matches!(index, 1 | 2) {
                Session::with_profile(index, false, sky_sim::Profile::Arcade)
            } else {
                Session::new(index, false)
            };
            s.seek(tick);
            cap.shot(
                &s,
                Settings {
                    camera,
                    orbit,
                    look,
                    day,
                    ..Default::default()
                },
                &root.join(format!("{name}.png")),
            );
        }
        return;
    }
    let options = [
        ("245-skimming", 0, 2546, 0, false),
        ("246-bank", 0, 1620, 1, false),
        ("247-coast", 4, 440, 2, true),
        ("248-runway", 1, 908, 0, true),
        ("249-match", 6, 510, 5, true),
        ("250-instruments", 0, 602, 0, true),
    ];
    for (name, demo, tick, camera, day) in options {
        if a.iter().any(|q| q == "--web") && name != "249-match" {
            continue;
        }
        let mut s = Session::new(demo, false);
        s.seek(tick);
        let opt = Settings {
            camera,
            day,
            ..Default::default()
        };
        cap.shot(&s, opt, &root.join(format!("{name}.png")));
    }
}
impl Capture {
    // One harness for both revisions. Capture and disk writes are outside
    // the timed interval. One fence per frame measures completed work.
    fn review(&self, root: &Path, measure: bool) {
        let view = self.target.create_view(&Default::default());
        let mut rows = String::from("scene,tick,submit_us,completed_us\n");
        for (name, demo, tick, camera, day, orbit, look) in [
            ("280-flightdeck", 0, 488, 7, true, 0., 0.),
            ("281-controls", 4, 175, 7, false, 0.07, -0.42),
            ("282-airframe", 12, 265, 1, true, -0.14, 0.),
            ("283-airfield", 1, 908, 0, true, 0.12, 0.),
            ("284-harbour", 4, 440, 2, true, 0., 0.),
        ] {
            let mut sim = Session::new(demo, false);
            sim.seek(tick);
            let opt = Settings {
                camera,
                day,
                orbit,
                look,
                ..Default::default()
            };
            self.shot(&sim, opt, &root.join(format!("{name}.png")));
            if !measure {
                continue;
            }
            let mut samples = Vec::new();
            for n in 0..108 {
                sim.seek(tick + n * 2);
                let t = std::time::Instant::now();
                let mut encoder = self.gpu.device.create_command_encoder(&Default::default());
                self.renderer
                    .draw(&self.gpu, &mut encoder, &view, &sim, opt, None);
                self.gpu.queue.submit(Some(encoder.finish()));
                let cpu = t.elapsed().as_micros();
                let _ = self.gpu.device.poll(w::Maintain::Wait);
                let elapsed = t.elapsed().as_micros();
                if n >= 12 {
                    samples.push(elapsed);
                    rows.push_str(&format!("{name},{},{cpu},{elapsed}\n", sim.cur().tick));
                }
            }
            samples.sort_unstable();
            eprintln!(
                "{name} {:?} P50 {} us P95 {} us",
                self.dim, samples[47], samples[91]
            );
        }
        if measure {
            std::fs::write(root.join("review.csv"), rows).unwrap();
        }
    }
    fn bench(&self, root: &Path) {
        let mut samples = Vec::new();
        let mut s = Session::new(0, false);
        let hud = crate::hud::Hud::new(&self.gpu);
        let view = self.target.create_view(&Default::default());
        self.renderer.prime(&self.gpu, &s);
        let mut csv = String::from("tick,submit_us,completed_us\n");
        for i in 0..=240 {
            s.seek((i * 15).max(1));
            let t = std::time::Instant::now();
            let mut enc = self.gpu.device.create_command_encoder(&Default::default());
            let opt = Settings::default();
            self.renderer.draw(
                &self.gpu,
                &mut enc,
                &view,
                &s,
                opt,
                Some(hud.prepare(&self.gpu, &s, opt, (self.dim, 0))),
            );
            self.gpu.queue.submit(Some(enc.finish()));
            let cpu = t.elapsed().as_micros();
            let _ = self.gpu.device.poll(w::Maintain::Wait);
            let lat = t.elapsed().as_micros();
            if i > 0 {
                samples.push(lat);
                csv.push_str(&format!("{},{cpu},{lat}\n", s.cur().tick));
            }
        }
        samples.sort_unstable();
        std::fs::write(root.join("stream.txt"), self.renderer.stats()).unwrap();
        let summary = format!(
            "{} {:?} n={} P50={} P95={} max={} us",
            self.gpu.name,
            self.dim,
            samples.len(),
            samples[119],
            samples[227],
            samples[239]
        );
        eprintln!("{summary}");
        std::fs::write(root.join("frames.csv"), csv).unwrap();
        std::fs::write(root.join("frames.txt"), summary).unwrap();
    }
}
