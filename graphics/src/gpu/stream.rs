//! Dev and A1 share the worker, priority order, budget and admission logic.
use super::{w, world, Geometry, Mesh};
pub(super) use world::stream::{DETAIL, SLOTS};
pub(super) type Stream = world::stream::Stream<Geometry>;

impl world::stream::Page for Geometry {
    type Device = w::Device;
    fn load(d: &w::Device, m: Mesh) -> Result<Self, String> {
        Ok(Self::upload(d, m))
    }
    fn bytes(&self) -> u64 {
        self.i.size() + self.v.size() + (self.stems.len() * 16) as u64
    }
}

/// D03, both off by default. See `world::stream::Stream::helped`.
/// `copy` runs `Geometry::upload` on the terrain worker. wgpu clears and then
/// fills a staging buffer for each new buffer. Its copy command joins the
/// next submission, so a page received by this frame is ready for this frame.
#[derive(Clone, Copy, Default)]
pub(super) struct Helpers {
    pub(super) copy: bool,
    pub(super) retire: bool,
}
impl Helpers {
    /// Read once for each renderer, never during a frame.
    pub(super) fn from_env() -> Self {
        let on = |name| std::env::var_os(name).is_some();
        let h = Self { copy: on("SKY259_D03"), retire: on("SKY259_D03R") };
        if h.copy || h.retire {
            eprintln!("D03 terrain helpers: copy={} retire={}", h.copy, h.retire);
        }
        h
    }
}
pub(super) fn open(
    d: &w::Device,
    bake: world::lighting::Bake,
    atlas: Option<u8>,
    h: Helpers,
) -> Stream {
    if !h.copy && !h.retire {
        return Stream::new(bake, atlas);
    }
    let device = d.clone();
    let load: world::stream::Load<Geometry> = Box::new(move |m| Ok(Geometry::upload(&device, m)));
    Stream::helped(bake, atlas, h.copy.then_some(load), h.retire)
}

#[cfg(all(test, target_os = "macos"))]
mod d03 {
    use super::*;
    use glam::Vec3;
    use std::{
        fmt::Write,
        time::{Duration, Instant},
    };

    /// CPU time of terrain calls on the render thread, without a scene. The
    /// submit is empty but for the terrain copies. Nothing draws the pages, so
    /// releases that wait for frames in flight must be measured in flight.
    #[test]
    #[ignore = "Requires a desktop GPU. Set SKYARC_D03_OUT to an existing directory."]
    fn d03_stream_cpu() {
        let dir = std::path::PathBuf::from(std::env::var_os("SKYARC_D03_OUT").unwrap());
        let gpu = pollster::block_on(super::super::Gpu::open(None, [64, 64]));
        let bake = crate::period::TimeOfDay::Dusk.bake();
        let tiles = world::terrain_for(bake).0.tiles;
        let home = Vec3::new(-825., 534., -2490.);
        let at = |path: &str, t: f32| -> (Vec3, Vec3) {
            let along = |speed: f32, t: f32| (home + Vec3::X * speed * t, Vec3::X * speed);
            match path {
                // Turning the camera does not reach the terrain queue at all.
                "still" => (home, Vec3::ZERO),
                "straight" => along(300., t),
                // Out for 4 s, back for 4 s.
                "reverse" => {
                    let u = t % 8.;
                    if u < 4. { along(400., u) } else { (along(400., 8. - u).0, Vec3::X * -400.) }
                }
                "fast" => along(1500., t),
                "cut" => (home + Vec3::X * if t as u32 % 2 == 0 { 0. } else { 9000. }, Vec3::ZERO),
                _ => unreachable!(),
            }
        };
        let ms = |a: Instant, b: Instant| (b - a).as_secs_f64() * 1e3;
        let mut csv = String::from(
            "run,copy,retire,path,frame,late_ms,advance_ms,submit_ms,poll_ms,uploads,evictions,charge,pending\n",
        );
        let mut land = std::collections::HashMap::<&str, Vec<_>>::new();
        // Mirrored, so that every variant has an A/A pair and drift cancels.
        let order = [(0, 0), (1, 0), (0, 1), (1, 1), (1, 1), (0, 1), (1, 0), (0, 0)];
        for (run, (copy, retire)) in order.into_iter().enumerate() {
            let h = Helpers { copy: copy == 1, retire: retire == 1 };
            for path in ["still", "straight", "reverse", "fast", "cut"] {
                let mut s = open(&gpu.device, bake, Some(127), h);
                s.advance(&gpu.device, &tiles, home, Vec3::ZERO, true);
                gpu.queue.submit(None);
                let _ = gpu.device.poll(w::Maintain::Wait);
                let frames = if path == "still" { 120 } else { 480 };
                let start = Instant::now();
                let mut evicted = s.evictions();
                for n in 0..frames {
                    let due = start + Duration::from_secs_f64(n as f64 / 60.);
                    std::thread::sleep(due.saturating_duration_since(Instant::now()));
                    // Poses depend on the frame alone, not on its timing.
                    let (p, v) = at(path, n as f32 / 60.);
                    let a = Instant::now();
                    s.advance(&gpu.device, &tiles, p, v, false);
                    let b = Instant::now();
                    gpu.queue.submit(None);
                    let c = Instant::now();
                    let _ = gpu.device.poll(w::Maintain::Poll);
                    let e = Instant::now();
                    let gone = s.evictions() - evicted;
                    evicted += gone;
                    writeln!(
                        csv,
                        "{run},{copy},{retire},{path},{n},{:.4},{:.4},{:.4},{:.4},{},{gone},{},{}",
                        ms(due.min(a), a), ms(a, b), ms(b, c), ms(c, e),
                        s.uploaded.0, s.uploaded.1, s.pending() as u8,
                    )
                    .unwrap();
                }
                eprintln!("{run} copy={copy} retire={retire} {path} {}", s.stats());
                let end = at(path, (frames - 1) as f32 / 60.).0;
                s.advance(&gpu.device, &tiles, end, Vec3::ZERO, true);
                let mut ids: Vec<_> = tiles
                    .iter()
                    .filter(|t| (t.center - end).length() < DETAIL)
                    .filter_map(|t| s.active.get(&t.id).map(|g| (t.id, g.v.size(), g.i.size(), g.cut)))
                    .collect();
                ids.sort_unstable();
                assert_eq!(&ids, land.entry(path).or_insert_with(|| ids.clone()), "{path}");
                drop(s);
                gpu.queue.submit(None);
                let _ = gpu.device.poll(w::Maintain::Wait);
            }
        }
        std::fs::write(dir.join("d03.csv"), csv).unwrap();
    }
}
